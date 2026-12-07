"""Isolated temporary sandbox for executing real Linux & Git commands.

Commands run inside an isolated temporary directory with sanitized environment
variables, path-escape guardrails, persistent ``cd`` tracking, and live
filesystem + Git state snapshotting for both the TUI file tree and AI tutor.
"""

from __future__ import annotations

import asyncio
import os
import platform
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


_PWD_MARKER = "__TUI_TUTOR_PWD__="

_FORBIDDEN_COMMANDS: frozenset[str] = frozenset(
    {
        "sudo",
        "su",
        "doas",
        "mkfs",
        "fdisk",
        "parted",
        "dd",
        "mount",
        "umount",
        "shutdown",
        "reboot",
        "poweroff",
        "halt",
        "systemctl",
        "killall",
        "pkill",
        "chroot",
        "passwd",
        "useradd",
        "userdel",
        "usermod",
        "chown",
    }
)

_SHELL_SEPARATORS = re.compile(r"(&&|\|\||;|\|)")
_REDIR_PREFIX = re.compile(r"^(?:\d?>>?|&>>?|<)(.+)$")


@dataclass
class CommandResult:
    """Structured output of a single sandbox command execution."""

    command: str
    stdout: str
    stderr: str
    return_code: int
    cwd_relative: str
    blocked: bool = False
    timed_out: bool = False
    duration_ms: float = 0.0


@dataclass
class FileNode:
    """Recursive representation of a file or directory inside the sandbox."""

    name: str
    rel_path: str
    is_dir: bool
    is_executable: bool = False
    is_readonly: bool = False
    is_symlink: bool = False
    size: int = 0
    git_status: Optional[str] = None
    children: list["FileNode"] = field(default_factory=list)


@dataclass
class SandboxSnapshot:
    """Point-in-time snapshot of sandbox filesystem, cwd, and Git state."""

    root: str
    cwd: str
    cwd_display: str
    git_branch: Optional[str]
    git_status_map: dict[str, str]
    git_dirty: bool
    git_log_oneline: list[str]
    tree: FileNode
    recent_commands: list[dict[str, Any]] = field(default_factory=list)

    def format_tree_text(self, max_lines: int = 40) -> str:
        """Render a compact text tree for LLM prompts and diagnostics."""
        lines: list[str] = []

        def _walk(node: FileNode, prefix: str = "") -> None:
            if len(lines) >= max_lines:
                return
            for idx, child in enumerate(node.children):
                if len(lines) >= max_lines:
                    lines.append("... (truncated)")
                    return
                connector = "└── " if idx == len(node.children) - 1 else "├── "
                badges: list[str] = []
                if child.is_dir:
                    suffix = "/"
                else:
                    suffix = ""
                    if child.is_executable:
                        badges.append("+x")
                    if child.is_readonly:
                        badges.append("ro")
                if child.git_status:
                    badges.append(f"[{child.git_status}]")
                badge_str = (" " + " ".join(badges)) if badges else ""
                lines.append(f"{prefix}{connector}{child.name}{suffix}{badge_str}")
                if child.is_dir:
                    ext = "    " if idx == len(node.children) - 1 else "│   "
                    _walk(child, prefix + ext)

        lines.append("~/sandbox/")
        _walk(self.tree)
        return "\n".join(lines)

    def to_ai_context(self) -> str:
        """Build a concise, high-signal context block for the AI Tutor."""
        branch_line = self.git_branch or "(not in a git repo)"
        if self.git_branch and self.git_dirty:
            branch_line += " (dirty)"
        parts = [
            f"CWD: {self.cwd_display}",
            f"Git Branch: {branch_line}",
        ]
        if self.git_status_map:
            status_items = ", ".join(
                f"{path} [{code}]"
                for path, code in sorted(self.git_status_map.items())[:15]
            )
            parts.append(f"Git Status: {status_items}")
        if self.git_log_oneline:
            parts.append("Recent Commits:\n  " + "\n  ".join(self.git_log_oneline[:5]))
        parts.append("Sandbox Files:\n" + self.format_tree_text(max_lines=35))
        return "\n".join(parts)


class Sandbox:
    """Manages an isolated temporary directory for running Linux & Git lessons."""

    INTERNAL_HIDDEN_FILES: frozenset[str] = frozenset()

    def __init__(self, timeout_seconds: float = 10.0) -> None:
        raw_base = tempfile.mkdtemp(prefix="tui_tutor_")
        self._base_dir: Path = Path(raw_base).resolve()
        self._meta_dir: Path = self._base_dir / ".meta"
        self.root: Path = self._base_dir / "sandbox"
        self._meta_dir.mkdir(parents=True, exist_ok=True)
        self.root.mkdir(parents=True, exist_ok=True)

        self.cwd: Path = self.root
        self.prev_cwd: Path = self.root
        self.timeout_seconds: float = timeout_seconds
        self.command_history: list[CommandResult] = []
        self._cleaned_up: bool = False
        self._write_sandbox_gitconfig()

    def __enter__(self) -> "Sandbox":
        return self

    def __exit__(self, *_: Any) -> None:
        self.cleanup()

    def _write_sandbox_gitconfig(self) -> None:
        """Write an isolated gitconfig outside ``self.root`` so git status stays spotless."""
        self._meta_dir.mkdir(parents=True, exist_ok=True)
        gitconfig = self._meta_dir / "gitconfig"
        gitconfig.write_text(
            "[user]\n"
            "    name = TUI Learner\n"
            "    email = learner@tui-tutor.local\n"
            "[init]\n"
            "    defaultBranch = main\n"
            "[advice]\n"
            "    defaultBranchName = false\n"
            "[core]\n"
            "    pager = cat\n"
            "    editor = true\n",
            encoding="utf-8",
        )

    def build_env(self) -> dict[str, str]:
        """Return a sanitized environment bound strictly to the sandbox."""
        env = {
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": str(self.root),
            "PWD": str(self.cwd),
            "OLDPWD": str(self.prev_cwd),
            "TERM": "dumb",
            "PAGER": "cat",
            "GIT_PAGER": "cat",
            "EDITOR": "true",
            "VISUAL": "true",
            "GIT_EDITOR": "true",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CEILING_DIRECTORIES": str(self._base_dir),
            "GIT_CONFIG_GLOBAL": str(self._meta_dir / "gitconfig"),
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        # Preserve a valid UTF-8 locale without emitting warnings on macOS/BSD.
        lang = os.environ.get("LANG") or os.environ.get("LC_ALL")
        if lang:
            env["LANG"] = lang
        elif platform.system() != "Darwin":
            env["LANG"] = "C.UTF-8"
        return env

    @property
    def cwd_display(self) -> str:
        """Display path relative to sandbox root, e.g. ``~/sandbox/projects``."""
        try:
            rel = self.cwd.resolve().relative_to(self.root)
        except ValueError:
            self.cwd = self.root
            return "~/sandbox"
        if str(rel) == ".":
            return "~/sandbox"
        return f"~/sandbox/{rel.as_posix()}"

    def is_within_sandbox(self, path: Path) -> bool:
        """Return True iff *path* resolves inside (or equal to) ``self.root``."""
        try:
            resolved = path.resolve()
            resolved.relative_to(self.root)
            return True
        except (ValueError, OSError):
            return False

    def resolve_path(self, rel_or_tilde: str) -> Path:
        """Resolve a relative or ``~``-prefixed path safely against sandbox."""
        expanded = rel_or_tilde
        if expanded == "~" or expanded.startswith("~/"):
            expanded = str(self.root) + expanded[1:]
        candidate = Path(expanded)
        if not candidate.is_absolute():
            candidate = self.cwd / candidate
        return candidate.resolve()

    def reset(self) -> None:
        """Wipe all user files inside the sandbox while preserving its root."""
        if self._cleaned_up:
            raw_base = tempfile.mkdtemp(prefix="tui_tutor_")
            self._base_dir = Path(raw_base).resolve()
            self._meta_dir = self._base_dir / ".meta"
            self.root = self._base_dir / "sandbox"
            self._meta_dir.mkdir(parents=True, exist_ok=True)
            self.root.mkdir(parents=True, exist_ok=True)
            self._cleaned_up = False
            self._write_sandbox_gitconfig()
        else:
            # Ensure read-only files created by lessons can be removed cleanly.
            for item in list(self.root.iterdir()):
                self._force_remove(item)

        self.cwd = self.root
        self.prev_cwd = self.root
        self.command_history.clear()

    @staticmethod
    def _force_remove(path: Path) -> None:
        """Remove a file or directory tree even if some files are read-only."""
        def _on_error(func: Any, fpath: str, _exc: Any) -> None:
            try:
                os.chmod(fpath, 0o700)
                parent = os.path.dirname(fpath)
                if parent:
                    os.chmod(parent, 0o700)
                func(fpath)
            except OSError:
                pass

        if path.is_symlink() or path.is_file():
            try:
                path.chmod(0o600)
            except OSError:
                pass
            path.unlink(missing_ok=True)
        elif path.is_dir():
            if sys.version_info >= (3, 12):
                shutil.rmtree(path, onexc=_on_error)
            else:
                shutil.rmtree(path, onerror=_on_error)

    def cleanup(self) -> None:
        """Delete the temporary sandbox directory and metadata completely."""
        if self._cleaned_up:
            return
        self._cleaned_up = True
        if self._base_dir.exists():
            self._force_remove(self._base_dir)

    def _check_command_safety(self, command: str) -> Optional[str]:
        """Return a block reason if *command* violates sandbox boundaries."""
        stripped = command.strip()
        if not stripped:
            return None

        # Fork bomb / dangerous shell patterns
        if ":(){" in stripped.replace(" ", ""):
            return "Sandbox boundary: fork bomb syntax is blocked."

        # Split compound commands by shell operators while respecting quotes.
        try:
            tokens = shlex.split(stripped, posix=True)
        except ValueError:
            # Let bash report unclosed quote syntax errors normally, unless
            # it clearly tries an absolute path escape.
            tokens = stripped.split()

        if not tokens:
            return None

        # Inspect each command segment separated by ; && || |
        segments: list[list[str]] = []
        current: list[str] = []
        for tok in tokens:
            if tok in (";", "&&", "||", "|"):
                if current:
                    segments.append(current)
                    current = []
            else:
                # Handle attached operators like `ls;rm`
                sub_parts = _SHELL_SEPARATORS.split(tok)
                if len(sub_parts) > 1:
                    for part in sub_parts:
                        if part in (";", "&&", "||", "|"):
                            if current:
                                segments.append(current)
                                current = []
                        elif part:
                            current.append(part)
                else:
                    current.append(tok)
        if current:
            segments.append(current)

        simulated_cwd = self.cwd
        for seg in segments:
            if not seg:
                continue
            head = os.path.basename(seg[0])
            if head in _FORBIDDEN_COMMANDS:
                return f"Sandbox boundary: '{head}' is disabled inside the learning sandbox."

            # Track `-m <message>` for git commits so arbitrary message strings aren't flagged.
            skip_next = False
            for idx, raw_tok in enumerate(seg):
                if skip_next:
                    skip_next = False
                    continue
                if head == "git" and raw_tok in ("-m", "--message", "-F"):
                    skip_next = True
                    continue

                tok = raw_tok
                redir_match = _REDIR_PREFIX.match(tok)
                is_redir = False
                if redir_match:
                    tok = redir_match.group(1)
                    is_redir = True

                # Check absolute paths
                if tok.startswith("/"):
                    # Allow /dev/null and executable paths at position 0 (e.g. /usr/bin/env)
                    if tok == "/dev/null":
                        continue
                    if idx == 0 and not is_redir and tok.startswith(("/usr/bin/", "/bin/")):
                        continue
                    candidate = Path(os.path.normpath(tok))
                    if not self._normpath_within_sandbox(candidate):
                        return (
                            f"Sandbox boundary: access to absolute path '{tok}' "
                            "outside ~/sandbox is blocked."
                        )

                # Check parent traversal (`..`)
                if ".." in Path(tok).parts:
                    if tok.startswith("~"):
                        base = self.root
                        rel_part = tok[2:] if tok.startswith("~/") else ""
                        candidate = Path(os.path.normpath(str(base / rel_part)))
                    else:
                        candidate = Path(os.path.normpath(str(simulated_cwd / tok)))
                    if not self._normpath_within_sandbox(candidate):
                        return (
                            f"Sandbox boundary: path '{tok}' escapes ~/sandbox."
                        )

            # Simulate simple `cd` for subsequent segments in compound commands
            if head == "cd":
                target = seg[1] if len(seg) > 1 else "~"
                if target == "-":
                    simulated_cwd = self.prev_cwd
                elif target == "~" or target.startswith("~/"):
                    rel_part = target[2:] if target.startswith("~/") else ""
                    simulated_cwd = Path(os.path.normpath(str(self.root / rel_part)))
                else:
                    simulated_cwd = Path(os.path.normpath(str(simulated_cwd / target)))

        return None

    def _normpath_within_sandbox(self, norm_path: Path) -> bool:
        """Check whether a normalized path stays inside ``self.root``."""
        root_str = str(self.root)
        cand_str = str(norm_path)
        return cand_str == root_str or cand_str.startswith(root_str + os.sep)

    def _handle_builtin_cd(self, command: str, start_time: float) -> Optional[CommandResult]:
        """Handle standalone ``cd`` commands natively with strict boundary checks."""
        stripped = command.strip()
        if any(op in stripped for op in ("&&", "||", ";", "|", ">", "<", "`", "$(")):
            return None
        try:
            parts = shlex.split(stripped, posix=True)
        except ValueError:
            return None
        if not parts or parts[0] != "cd":
            return None

        if len(parts) > 2:
            return CommandResult(
                command=command,
                stdout="",
                stderr="cd: too many arguments",
                return_code=1,
                cwd_relative=self.cwd_display,
                duration_ms=(time.perf_counter() - start_time) * 1000.0,
            )

        target_arg = parts[1] if len(parts) == 2 else "~"
        if target_arg == "-":
            target_path = self.prev_cwd
        else:
            target_path = self.resolve_path(target_arg)

        if not self.is_within_sandbox(target_path):
            return CommandResult(
                command=command,
                stdout="",
                stderr=f"Sandbox boundary: cannot navigate outside ~/sandbox (target: '{target_arg}').",
                return_code=1,
                cwd_relative=self.cwd_display,
                blocked=True,
                duration_ms=(time.perf_counter() - start_time) * 1000.0,
            )

        if not target_path.exists():
            return CommandResult(
                command=command,
                stdout="",
                stderr=f"cd: no such file or directory: {target_arg}",
                return_code=1,
                cwd_relative=self.cwd_display,
                duration_ms=(time.perf_counter() - start_time) * 1000.0,
            )

        if not target_path.is_dir():
            return CommandResult(
                command=command,
                stdout="",
                stderr=f"cd: not a directory: {target_arg}",
                return_code=1,
                cwd_relative=self.cwd_display,
                duration_ms=(time.perf_counter() - start_time) * 1000.0,
            )

        self.prev_cwd = self.cwd
        self.cwd = target_path
        stdout = f"{self.cwd_display}\n" if target_arg == "-" else ""
        return CommandResult(
            command=command,
            stdout=stdout,
            stderr="",
            return_code=0,
            cwd_relative=self.cwd_display,
            duration_ms=(time.perf_counter() - start_time) * 1000.0,
        )

    def execute(self, command: str) -> CommandResult:
        """Execute a shell command inside the isolated sandbox synchronously."""
        start_time = time.perf_counter()
        stripped = command.strip()

        if not stripped:
            return CommandResult(
                command=command,
                stdout="",
                stderr="",
                return_code=0,
                cwd_relative=self.cwd_display,
                duration_ms=0.0,
            )

        # Ensure sandbox root and cwd still exist (e.g. if user deleted their own folder)
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.cwd.exists() or not self.is_within_sandbox(self.cwd):
            self.cwd = self.root

        # Safety boundary check
        block_reason = self._check_command_safety(stripped)
        if block_reason is not None:
            result = CommandResult(
                command=stripped,
                stdout="",
                stderr=block_reason,
                return_code=1,
                cwd_relative=self.cwd_display,
                blocked=True,
                duration_ms=(time.perf_counter() - start_time) * 1000.0,
            )
            self.command_history.append(result)
            return result

        # Fast-path native `cd`
        cd_result = self._handle_builtin_cd(stripped, start_time)
        if cd_result is not None:
            self.command_history.append(cd_result)
            return cd_result

        # Run via bash so pipes, redirects, &&, globs, and git commands work natively.
        wrapped = (
            f"{stripped}\n"
            "__tui_rc=$?\n"
            f'printf "\\n{_PWD_MARKER}%s\\n" "$(pwd -P)"\n'
            "exit $__tui_rc\n"
        )

        shell_bin = shutil.which("bash") or shutil.which("sh") or "/bin/sh"
        try:
            proc = subprocess.run(
                [shell_bin, "-c", wrapped],
                cwd=str(self.cwd),
                env=self.build_env(),
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            result = CommandResult(
                command=stripped,
                stdout="",
                stderr=f"Command timed out after {self.timeout_seconds:.0f}s (interactive or long-running commands are capped).",
                return_code=124,
                cwd_relative=self.cwd_display,
                timed_out=True,
                duration_ms=(time.perf_counter() - start_time) * 1000.0,
            )
            self.command_history.append(result)
            return result
        except OSError as exc:
            result = CommandResult(
                command=stripped,
                stdout="",
                stderr=f"Execution error: {exc}",
                return_code=127,
                cwd_relative=self.cwd_display,
                duration_ms=(time.perf_counter() - start_time) * 1000.0,
            )
            self.command_history.append(result)
            return result

        stdout = proc.stdout
        stderr = proc.stderr
        marker_idx = stdout.rfind(_PWD_MARKER)
        if marker_idx != -1:
            new_pwd_raw = stdout[marker_idx + len(_PWD_MARKER) :].strip().splitlines()
            # Remove the leading newline we added before the marker if present
            cut_idx = marker_idx - 1 if marker_idx > 0 and stdout[marker_idx - 1] == "\n" else marker_idx
            stdout = stdout[:cut_idx]
            if new_pwd_raw:
                candidate = Path(new_pwd_raw[0])
                if candidate.is_dir() and self.is_within_sandbox(candidate):
                    if candidate.resolve() != self.cwd.resolve():
                        self.prev_cwd = self.cwd
                        self.cwd = candidate.resolve()
                else:
                    stderr = (
                        stderr + "\n" if stderr else ""
                    ) + "Sandbox boundary: prevented directory escape; stayed inside ~/sandbox."

        result = CommandResult(
            command=stripped,
            stdout=stdout,
            stderr=stderr,
            return_code=proc.returncode,
            cwd_relative=self.cwd_display,
            duration_ms=(time.perf_counter() - start_time) * 1000.0,
        )
        self.command_history.append(result)
        return result

    async def execute_async(self, command: str) -> CommandResult:
        """Run :meth:`execute` on a worker thread so the TUI remains responsive."""
        return await asyncio.to_thread(self.execute, command)

    def _run_git(self, args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        """Run a read-only git inspection command inside *cwd*."""
        return subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            env=self.build_env(),
            capture_output=True,
            text=True,
            timeout=3.0,
        )

    def _find_git_repos(self) -> list[Path]:
        """Find git repository roots located within the sandbox (root or subdirs)."""
        repos: list[Path] = []
        if (self.root / ".git").exists():
            repos.append(self.root)
        # Check up to depth 2 for nested repos (e.g. ~/sandbox/repo/.git)
        try:
            for child in sorted(self.root.iterdir()):
                if child.is_dir() and child.name != ".git" and (child / ".git").exists():
                    repos.append(child)
        except OSError:
            pass
        return repos

    def _get_git_branch(self, cwd: Path) -> Optional[str]:
        """Return active git branch name for *cwd*, or None if not in a repo."""
        try:
            check = self._run_git(["rev-parse", "--is-inside-work-tree"], cwd)
            if check.returncode != 0 or check.stdout.strip() != "true":
                return None

            # Works even on unborn branches immediately after `git init`.
            sym = self._run_git(["symbolic-ref", "--short", "HEAD"], cwd)
            if sym.returncode == 0 and sym.stdout.strip():
                return sym.stdout.strip()

            detached = self._run_git(["rev-parse", "--short", "HEAD"], cwd)
            if detached.returncode == 0 and detached.stdout.strip():
                return f"detached@{detached.stdout.strip()}"
        except (OSError, subprocess.TimeoutExpired):
            return None
        return None

    @staticmethod
    def _parse_porcelain_code(xy: str) -> Optional[str]:
        """Translate a 2-character git porcelain status code to a clean badge."""
        if xy in ("UU", "AA", "DD", "AU", "UA", "DU", "UD"):
            return "CONFLICT"
        if xy == "??":
            return "??"
        if "R" in xy:
            return "R"
        if "A" in xy:
            return "A"
        if "D" in xy:
            return "D"
        if "M" in xy:
            return "M"
        return None

    def _collect_git_status(self, repo_root: Path) -> dict[str, str]:
        """Collect file status badges relative to ``self.root`` for *repo_root*."""
        status_map: dict[str, str] = {}
        try:
            proc = self._run_git(["status", "--porcelain=v1", "-uall"], repo_root)
            if proc.returncode != 0:
                return status_map
        except (OSError, subprocess.TimeoutExpired):
            return status_map

        repo_prefix = repo_root.relative_to(self.root)
        for line in proc.stdout.splitlines():
            if len(line) < 4:
                continue
            xy = line[:2]
            raw_path = line[3:].strip()
            # Handle rename lines: `old -> new`
            if " -> " in raw_path:
                raw_path = raw_path.split(" -> ", 1)[1].strip()
            raw_path = raw_path.strip('"')
            badge = self._parse_porcelain_code(xy)
            if not badge:
                continue
            rel = (repo_prefix / raw_path).as_posix() if str(repo_prefix) != "." else raw_path
            status_map[rel] = badge
        return status_map

    def _collect_git_log(self, cwd: Path, limit: int = 5) -> list[str]:
        """Return up to *limit* oneline commits for the repo containing *cwd*."""
        try:
            proc = self._run_git(["log", f"-n{limit}", "--oneline"], cwd)
            if proc.returncode == 0:
                return [ln for ln in proc.stdout.splitlines() if ln.strip()]
        except (OSError, subprocess.TimeoutExpired):
            pass
        return []

    def _build_tree(self, directory: Path, git_status_map: dict[str, str]) -> FileNode:
        """Recursively construct a :class:`FileNode` tree for *directory*."""
        rel = directory.relative_to(self.root).as_posix()
        name = "~/sandbox" if rel == "." else directory.name
        node = FileNode(name=name, rel_path="" if rel == "." else rel, is_dir=True)

        try:
            entries = list(directory.iterdir())
        except OSError:
            return node

        entries.sort(key=lambda p: (not p.is_dir(), p.name.lower()))
        for entry in entries:
            if entry.name == ".git":
                continue
            if directory == self.root and entry.name in self.INTERNAL_HIDDEN_FILES:
                continue

            entry_rel = entry.relative_to(self.root).as_posix()
            is_symlink = entry.is_symlink()
            try:
                st = entry.lstat() if is_symlink else entry.stat()
            except OSError:
                continue

            if entry.is_dir() and not is_symlink:
                child = self._build_tree(entry, git_status_map)
                # Surface highest-priority child status badge on directories if helpful?
                # Keep directory badge clean unless directly listed.
                child.is_readonly = not bool(st.st_mode & stat.S_IWUSR)
                node.children.append(child)
            else:
                is_exec = bool(st.st_mode & stat.S_IXUSR) and not is_symlink
                is_ro = not bool(st.st_mode & stat.S_IWUSR)
                node.children.append(
                    FileNode(
                        name=entry.name,
                        rel_path=entry_rel,
                        is_dir=False,
                        is_executable=is_exec,
                        is_readonly=is_ro,
                        is_symlink=is_symlink,
                        size=st.st_size,
                        git_status=git_status_map.get(entry_rel),
                    )
                )

        return node

    def snapshot(self) -> SandboxSnapshot:
        """Capture a complete snapshot of the sandbox filesystem and Git state."""
        branch = self._get_git_branch(self.cwd)
        git_status_map: dict[str, str] = {}
        repos = self._find_git_repos()
        for repo in repos:
            git_status_map.update(self._collect_git_status(repo))

        # If cwd isn't inside a git repo yet, still check if a sub-repo exists for log context
        active_git_dir = self.cwd if branch else (repos[0] if repos else None)
        if branch is None and repos:
            # Show branch only when cwd is inside a git repo; keep status_map populated for tree badges
            pass
        git_log = self._collect_git_log(active_git_dir) if active_git_dir else []
        tree = self._build_tree(self.root, git_status_map)

        recent = [
            {
                "command": r.command,
                "return_code": r.return_code,
                "cwd": r.cwd_relative,
            }
            for r in self.command_history[-8:]
        ]

        return SandboxSnapshot(
            root=str(self.root),
            cwd=str(self.cwd),
            cwd_display=self.cwd_display,
            git_branch=branch,
            git_status_map=git_status_map,
            git_dirty=bool(git_status_map),
            git_log_oneline=git_log,
            tree=tree,
            recent_commands=recent,
        )
