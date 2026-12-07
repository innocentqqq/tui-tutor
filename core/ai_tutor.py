"""Async always-watching AI tutor powered by OpenCode CLI (with Gemini & offline fallbacks).

Features token-saving smart observation, automatic session rolling to prevent
context bloat, and a quota/rate-limit circuit breaker that seamlessly falls
back to the built-in local offline coach if OpenCode runs out of tokens.

Environment variables:
    TUI_TUTOR_AI       Backend override: ``opencode`` (default), ``gemini``, or ``offline``.
    TUI_TUTOR_AI_MODE  Observation mode: ``smart`` (default), ``all``, ``chat``, or ``off``.
    OPENCODE_BIN       Path to the ``opencode`` executable (auto-detected via PATH).
    OPENCODE_MODEL     Model spec passed to ``opencode run -m`` (default: ``default``).
    OPENCODE_AGENT     Optional OpenCode agent name passed to ``--agent``.
"""

from __future__ import annotations

import asyncio
import json
import os
import shlex
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Optional

from .lessons import Lesson, ValidationResult
from .sandbox import CommandResult, SandboxSnapshot

try:
    from google import genai
    from google.genai import types as genai_types

    _GENAI_AVAILABLE = True
except ImportError:  # pragma: no cover - optional when using OpenCode
    genai = None  # type: ignore[assignment]
    genai_types = None  # type: ignore[assignment]
    _GENAI_AVAILABLE = False


MessageKind = Literal["observation", "answer", "user", "system", "pass", "hint"]
ObserveMode = Literal["smart", "all", "chat", "off"]

VALID_OBSERVE_MODES: tuple[str, ...] = ("smart", "all", "chat", "off")

DEFAULT_OPENCODE_MODEL = "default"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
MAX_SESSION_TURNS = 8

# Pure inspection commands skipped in `smart` mode (0 tokens spent exploring).
_READONLY_COMMANDS: frozenset[str] = frozenset(
    {
        "ls",
        "ll",
        "la",
        "pwd",
        "cd",
        "cat",
        "less",
        "more",
        "head",
        "tail",
        "stat",
        "file",
        "wc",
        "du",
        "df",
        "tree",
        "which",
        "type",
        "whoami",
        "id",
        "env",
        "printenv",
        "history",
        "clear",
        "man",
        "help",
        "readlink",
        "realpath",
        "basename",
        "dirname",
        "date",
        "uname",
        "true",
    }
)

_READONLY_GIT_SUBCOMMANDS: frozenset[str] = frozenset(
    {
        "status",
        "log",
        "diff",
        "show",
        "branch",
        "reflog",
        "rev-parse",
        "ls-files",
        "ls-tree",
        "blame",
        "tag",
    }
)

_QUOTA_ERROR_MARKERS: tuple[str, ...] = (
    "429",
    "rate limit",
    "ratelimit",
    "rate_limit",
    "too many requests",
    "quota",
    "insufficient",
    "credit",
    "billing",
    "limit exceeded",
    "usage limit",
    "token limit",
    "payment required",
    "exhausted",
)

_CONTEXT_ERROR_MARKERS: tuple[str, ...] = (
    "context length",
    "context window",
    "maximum context",
    "prompt is too long",
    "too many tokens",
    "token count exceeds",
)

_SYSTEM_INSTRUCTION = """\
You are an eagle-eyed, encouraging senior Linux & Git mentor embedded inside a
Vim-style interactive Terminal User Interface (TUI Tutor).

CRITICAL RULES:
- DO NOT invoke any tools, DO NOT read files from disk, and DO NOT run shell commands.
  All context you need is already included in the Sandbox Snapshot below.
- Respond directly in crisp, concise Markdown (2 to 4 short sentences or a compact list).
- Format commands, paths, and flags with inline backticks (e.g. `git switch -c feature/login`).
- When observing a command:
  - If the user hit an error or typo, pinpoint *why* it failed and give a gentle nudge.
  - If they made real progress, reinforce *why* it worked and hint at the next step
    without dumping the entire solution unless asked.
  - If all checks passed, congratulate them concisely and note the key takeaway.
- When answering a direct question in Chat:
  - Ground your answer strictly in the learner's live working directory, files, Git state,
    and active lesson objectives shown below.
"""


def _config_file_path() -> Path:
    """Return XDG-compliant path for optional user preferences."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else (Path.home() / ".config")
    return base / "tuitutor" / "config.json"


def _load_config() -> dict[str, Any]:
    cfg = _config_file_path()
    if not cfg.is_file():
        return {}
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_config_keys(updates: dict[str, Any]) -> None:
    cfg = _config_file_path()
    try:
        cfg.parent.mkdir(parents=True, exist_ok=True)
        existing = _load_config()
        existing.update(updates)
        cfg.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def is_quota_error(error_text: str) -> bool:
    """Return True if *error_text* looks like a token/quota/rate-limit failure."""
    lower = error_text.lower()
    return any(marker in lower for marker in _QUOTA_ERROR_MARKERS)


def is_context_limit_error(error_text: str) -> bool:
    """Return True if *error_text* indicates the session context window overflowed."""
    lower = error_text.lower()
    return any(marker in lower for marker in _CONTEXT_ERROR_MARKERS)


def is_readonly_inspection_command(command: str) -> bool:
    """Return True if *command* is a simple read-only exploration command.

    Used by ``smart`` observation mode to avoid spending AI tokens on routine
    ``ls``, ``pwd``, ``cat``, ``cd``, ``git status``, etc.
    """
    stripped = command.strip()
    if not stripped:
        return True
    # Any output redirection or compound chain may mutate files -> not purely read-only.
    if any(op in stripped for op in (">", "&&", "||", ";")):
        return False

    try:
        tokens = shlex.split(stripped, posix=True)
    except ValueError:
        return False
    if not tokens:
        return True

    head = os.path.basename(tokens[0])
    if head in _READONLY_COMMANDS:
        return True
    if head == "git" and len(tokens) >= 2:
        sub = tokens[1]
        if sub in _READONLY_GIT_SUBCOMMANDS:
            # `git branch <new-name>` creates a branch, whereas `git branch` / `-a` / `-v` reads.
            if sub == "branch" and any(not t.startswith("-") for t in tokens[2:]):
                return False
            return True
    return False


@dataclass(frozen=True)
class TutorMessage:
    """Structured message rendered in the AI Trainer feed."""

    kind: MessageKind
    title: str
    body: str
    provider: str = "opencode"
    is_offline_fallback: bool = False


def _truncate(text: str, limit: int = 800) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit] + "\n... (output truncated)"


def parse_opencode_json_output(stdout: str) -> tuple[str, Optional[str]]:
    """Extract concatenated assistant text and sessionID from OpenCode NDJSON output.

    Falls back gracefully to plain stdout text if OpenCode returns non-JSON output.
    """
    text_chunks: list[str] = []
    session_id: Optional[str] = None
    parsed_any_json = False

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue

        if not isinstance(event, dict):
            continue
        parsed_any_json = True

        sid = event.get("sessionID") or event.get("session_id")
        if isinstance(sid, str) and sid:
            session_id = sid

        if event.get("type") == "text":
            part = event.get("part")
            if isinstance(part, dict):
                txt = part.get("text")
                if isinstance(txt, str) and txt:
                    text_chunks.append(txt)
            elif isinstance(event.get("text"), str):
                text_chunks.append(event["text"])

    if text_chunks:
        return "".join(text_chunks).strip(), session_id

    if parsed_any_json:
        return "", session_id

    return stdout.strip(), None


class AITutor:
    """Async AI observer & conversational mentor powered by OpenCode CLI."""

    def __init__(
        self,
        backend: Optional[str] = None,
        model: Optional[str] = None,
        observe_mode: Optional[str] = None,
        opencode_bin: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout_seconds: float = 45.0,
        max_session_turns: int = MAX_SESSION_TURNS,
    ) -> None:
        saved_cfg = _load_config()
        requested_backend = (backend or os.environ.get("TUI_TUTOR_AI") or "opencode").strip().lower()

        raw_mode = (
            observe_mode
            or os.environ.get("TUI_TUTOR_AI_MODE")
            or str(saved_cfg.get("ai_mode", "smart"))
        ).strip().lower()
        self.observe_mode: ObserveMode = (
            raw_mode if raw_mode in VALID_OBSERVE_MODES else "smart"  # type: ignore[assignment]
        )

        self.timeout_seconds: float = timeout_seconds
        self.max_session_turns: int = max(1, max_session_turns)

        self.opencode_bin: Optional[str] = (
            opencode_bin
            or os.environ.get("OPENCODE_BIN")
            or shutil.which("opencode")
        )
        self.opencode_agent: Optional[str] = os.environ.get("OPENCODE_AGENT") or None

        self.api_key: Optional[str] = (
            api_key
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
        )
        self._genai_client: Any = None
        self._session_id: Optional[str] = None
        self._session_turns: int = 0
        self._quota_exhausted: bool = False
        self._chat_history: list[tuple[str, str]] = []

        # Dedicated empty working directory for OpenCode subprocesses so it never
        # scans host repositories or touches the learner's sandbox files.
        self._scratch_dir: Path = Path(tempfile.mkdtemp(prefix="tui_tutor_ai_")).resolve()

        saved_model = saved_cfg.get("model") if isinstance(saved_cfg.get("model"), str) else None

        if requested_backend == "offline":
            self.backend: str = "offline"
            self.model: str = "local"
        elif requested_backend == "gemini":
            self.backend = "gemini"
            self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
            self._init_gemini()
            if self._genai_client is None:
                self.backend = "offline"
        else:
            self.model = (
                model
                or os.environ.get("OPENCODE_MODEL")
                or saved_model
                or DEFAULT_OPENCODE_MODEL
            )
            if self.opencode_bin:
                self.backend = "opencode"
            elif _GENAI_AVAILABLE and self.api_key:
                self.backend = "gemini"
                self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
                self._init_gemini()
            else:
                self.backend = "offline"

    def _init_gemini(self) -> None:
        if _GENAI_AVAILABLE and self.api_key:
            try:
                self._genai_client = genai.Client(api_key=self.api_key)
            except Exception:
                self._genai_client = None

    def cleanup(self) -> None:
        """Remove temporary AI scratch directory."""
        if self._scratch_dir.exists():
            shutil.rmtree(self._scratch_dir, ignore_errors=True)

    @property
    def is_live(self) -> bool:
        """True when a live AI backend is active, enabled, and not quota-paused."""
        if self.observe_mode == "off" or self._quota_exhausted:
            return False
        if self.backend == "opencode":
            return bool(self.opencode_bin)
        if self.backend == "gemini":
            return self._genai_client is not None
        return False

    @property
    def quota_exhausted(self) -> bool:
        return self._quota_exhausted

    @property
    def display_model(self) -> str:
        """Compact human-readable model label for UI badges."""
        if self.model == "default":
            return "default"
        if "/" in self.model:
            return self.model.split("/", 1)[1]
        return self.model

    @property
    def status_summary(self) -> str:
        """Short status string describing active AI backend, model, and mode."""
        if self.observe_mode == "off":
            return "AI off (local coach)"
        if self._quota_exhausted:
            return "Quota limit • local coach (:model to switch)"
        if self.backend == "opencode" and self.opencode_bin:
            return f"OpenCode ({self.display_model}) • {self.observe_mode}"
        if self.backend == "gemini" and self._genai_client is not None:
            return f"Gemini ({self.model}) • {self.observe_mode}"
        return "Offline coach"

    def set_model(self, new_model: str, persist: bool = False) -> None:
        """Switch model dynamically, reset session, and clear any quota pause."""
        self.model = new_model.strip() or DEFAULT_OPENCODE_MODEL
        self._session_id = None
        self._session_turns = 0
        self._quota_exhausted = False
        if persist:
            _save_config_keys({"model": self.model})

    def set_observe_mode(self, mode: str, persist: bool = False) -> None:
        """Switch observation mode (``smart``, ``all``, ``chat``, or ``off``)."""
        cleaned = mode.strip().lower()
        if cleaned not in VALID_OBSERVE_MODES:
            raise ValueError(f"Invalid AI mode: {mode}")
        self.observe_mode = cleaned  # type: ignore[assignment]
        if cleaned != "off":
            self._quota_exhausted = False
        if persist:
            _save_config_keys({"ai_mode": cleaned})

    def reset_history(self) -> None:
        """Clear conversational context & OpenCode session (on lesson switch)."""
        self._chat_history.clear()
        self._session_id = None
        self._session_turns = 0

    def should_auto_observe(
        self,
        result: CommandResult,
        validation: ValidationResult,
        prev_completed_count: int = 0,
    ) -> bool:
        """Decide whether a shell command warrants an automatic AI observation."""
        if self.observe_mode in ("off", "chat"):
            return False
        if self.observe_mode == "all":
            return True

        # `smart` mode: trigger on errors, sandbox blocks, timeouts, new check passes,
        # or mutating commands; skip routine read-only inspection (`ls`, `pwd`, `cat`, etc.).
        if result.return_code != 0 or result.blocked or result.timed_out:
            return True
        if validation.passed or validation.completed_count > prev_completed_count:
            return True
        return not is_readonly_inspection_command(result.command)

    async def _run_opencode(self, prompt: str, use_session: bool = True) -> str:
        """Invoke ``opencode run --format json`` asynchronously with session rolling."""
        assert self.opencode_bin is not None

        # Roll to a fresh session periodically so context tokens don't snowball.
        if self._session_id and self._session_turns >= self.max_session_turns:
            self._session_id = None
            self._session_turns = 0

        cmd: list[str] = [self.opencode_bin, "run", "--format", "json"]

        if self.model and self.model.lower() != "default":
            cmd.extend(["-m", self.model])
        if self.opencode_agent:
            cmd.extend(["--agent", self.opencode_agent])
        if use_session and self._session_id:
            cmd.extend(["--session", self._session_id])
        else:
            cmd.extend(["--title", "TUI Tutor"])

        cmd.append(prompt)

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(self._scratch_dir),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(),
                timeout=self.timeout_seconds,
            )
        except asyncio.CancelledError:
            proc.kill()
            await proc.wait()
            raise
        except asyncio.TimeoutError as exc:
            proc.kill()
            await proc.wait()
            raise TimeoutError(
                f"OpenCode timed out after {self.timeout_seconds:.0f}s"
            ) from exc

        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace").strip()

        if proc.returncode != 0:
            combined_err = f"{stderr}\n{stdout}".strip()
            # If session context overflowed or session became stale, roll once cleanly.
            if use_session and self._session_id and (
                is_context_limit_error(combined_err) or not is_quota_error(combined_err)
            ):
                self._session_id = None
                self._session_turns = 0
                return await self._run_opencode(prompt, use_session=False)
            detail = stderr.splitlines()[-1] if stderr else f"exit code {proc.returncode}"
            raise RuntimeError(f"opencode run failed: {detail}")

        reply, sid = parse_opencode_json_output(stdout)
        if sid:
            self._session_id = sid
        self._session_turns += 1
        if not reply:
            raise RuntimeError("OpenCode returned an empty response")
        return reply

    async def _run_gemini(self, prompt: str) -> str:
        """Call ``google-genai`` asynchronously using ``client.aio``."""
        config = genai_types.GenerateContentConfig(
            system_instruction=_SYSTEM_INSTRUCTION,
            temperature=0.35,
            max_output_tokens=320,
        )
        response = await self._genai_client.aio.models.generate_content(
            model=self.model,
            contents=prompt,
            config=config,
        )
        text = getattr(response, "text", None)
        if not text:
            return "I observed your action—keep going! Type `:hint` if you want a nudge."
        return text.strip()

    async def _generate(self, prompt: str) -> str:
        if self.backend == "opencode" and self.opencode_bin:
            full_prompt = f"{_SYSTEM_INSTRUCTION}\n\n---\n\n{prompt}"
            return await self._run_opencode(full_prompt)
        if self.backend == "gemini" and self._genai_client is not None:
            return await self._run_gemini(prompt)
        raise RuntimeError("No live AI backend configured")

    def _format_lesson_context(
        self,
        lesson: Lesson,
        snapshot: SandboxSnapshot,
        validation: ValidationResult,
    ) -> str:
        checks_text = "\n".join(
            f"  - [{'PASS' if c.passed else 'TODO'}] {c.label}"
            for c in validation.checks
        )
        return (
            f"Active Lesson #{lesson.number}: {lesson.title} ({lesson.category} / {lesson.difficulty})\n"
            f"Objectives Progress ({validation.completed_count}/{validation.total_count}):\n"
            f"{checks_text}\n\n"
            f"Live Sandbox State:\n"
            f"{snapshot.to_ai_context()}"
        )

    def _handle_provider_exception(self, exc: Exception, fallback_body: str) -> str:
        """Trip the quota circuit breaker on 429/credit limits and format a clean notice."""
        err_str = str(exc)
        if is_quota_error(err_str):
            self._quota_exhausted = True
            return (
                f"{fallback_body}\n\n"
                f"_(OpenCode token/rate limit reached — switched automatically to **local offline coach** "
                "so you can keep learning uninterrupted. Run `:model <provider/model>` to switch models "
                "or `:ai smart` later to retry.)_"
            )
        return f"{fallback_body}\n\n_({self.backend} unavailable: `{err_str}`)_"

    async def observe_command(
        self,
        lesson: Lesson,
        result: CommandResult,
        snapshot: SandboxSnapshot,
        validation: ValidationResult,
        prev_completed_count: int = 0,
    ) -> Optional[TutorMessage]:
        """Analyze a shell command and return a proactive coaching note, or None if skipped."""
        if not self.should_auto_observe(result, validation, prev_completed_count):
            return None

        if self.is_live:
            prompt = (
                f"{self._format_lesson_context(lesson, snapshot, validation)}\n\n"
                f"Latest Shell Event:\n"
                f"  Command: `{result.command}`\n"
                f"  Exit Code: {result.return_code}\n"
                f"  Blocked by sandbox: {result.blocked}\n"
                f"  Timed out: {result.timed_out}\n"
                f"  Stdout: {_truncate(result.stdout) or '(empty)'}\n"
                f"  Stderr: {_truncate(result.stderr) or '(empty)'}\n\n"
                "Provide a brief proactive AI observation (2-3 sentences) guiding the learner. "
                "Do not invoke tools."
            )
            try:
                reply = await self._generate(prompt)
                return TutorMessage(
                    kind="observation",
                    title="AI OBSERVATION",
                    body=reply,
                    provider=self.backend,
                    is_offline_fallback=False,
                )
            except Exception as exc:
                fallback = self._offline_observe(lesson, result, snapshot, validation)
                return TutorMessage(
                    kind="observation",
                    title="AI OBSERVATION",
                    body=self._handle_provider_exception(exc, fallback),
                    provider=self.backend,
                    is_offline_fallback=True,
                )

        return TutorMessage(
            kind="observation",
            title="AI OBSERVATION",
            body=self._offline_observe(lesson, result, snapshot, validation),
            provider="offline",
            is_offline_fallback=True,
        )

    async def ask_question(
        self,
        question: str,
        lesson: Lesson,
        snapshot: SandboxSnapshot,
        validation: ValidationResult,
    ) -> TutorMessage:
        """Answer a learner's question with full awareness of the sandbox & lesson."""
        if self.is_live:
            history_block = ""
            if self._chat_history and self.backend != "opencode":
                turns = [
                    f"Learner: {q}\nTutor: {a}"
                    for q, a in self._chat_history[-4:]
                ]
                history_block = "Recent Q&A:\n" + "\n\n".join(turns) + "\n\n"

            prompt = (
                f"{self._format_lesson_context(lesson, snapshot, validation)}\n\n"
                f"{history_block}"
                f"Learner Question: {question}\n\n"
                "Answer concisely in Markdown, grounded in the live sandbox state above. "
                "Do not invoke tools."
            )
            try:
                reply = await self._generate(prompt)
                self._chat_history.append((question, reply))
                return TutorMessage(
                    kind="answer",
                    title="AI TRAINER",
                    body=reply,
                    provider=self.backend,
                    is_offline_fallback=False,
                )
            except Exception as exc:
                fallback = self._offline_answer(question, lesson, snapshot, validation)
                return TutorMessage(
                    kind="answer",
                    title="AI TRAINER",
                    body=self._handle_provider_exception(exc, fallback),
                    provider=self.backend,
                    is_offline_fallback=True,
                )

        reply = self._offline_answer(question, lesson, snapshot, validation)
        self._chat_history.append((question, reply))
        return TutorMessage(
            kind="answer",
            title="AI TRAINER",
            body=reply,
            provider="offline",
            is_offline_fallback=True,
        )

    def _offline_observe(
        self,
        lesson: Lesson,
        result: CommandResult,
        snapshot: SandboxSnapshot,
        validation: ValidationResult,
    ) -> str:
        """Smart local fallback observation when the AI backend is offline or quota-paused."""
        if validation.passed:
            return (
                f"Awesome work! You completed **{lesson.title}** "
                f"({validation.completed_count}/{validation.total_count} checks passed). "
                "Type `:next` to jump into the next lesson!"
            )

        if result.blocked:
            return (
                "That command touched a path or binary outside the isolated `~/sandbox`. "
                "Stay inside `~/sandbox` using relative paths—try `pwd` and `ls -la` to orient yourself."
            )

        if result.timed_out:
            return (
                "That command ran too long and was stopped automatically. "
                "Prefer non-interactive flags (like `cat`, `head`, `grep`, or `git status`)."
            )

        if result.return_code != 0:
            err = (result.stderr or "").lower()
            if "not a git repository" in err:
                return (
                    f"Git couldn't find a `.git` folder in `{snapshot.cwd_display}`. "
                    "Check your directory with `pwd` or initialize one with `git init`."
                )
            if "no such file or directory" in err:
                return (
                    f"That path wasn't found from `{snapshot.cwd_display}`. "
                    "Run `ls -la` (or press `Tab` in NORMAL mode to inspect the Sandbox Tree) to verify exact names."
                )
            if "permission denied" in err:
                return (
                    "Permission denied! Inspect file bits with `ls -l`—scripts need `chmod +x` before running directly."
                )
            if "not found" in err:
                return (
                    f"Shell didn't recognize `{result.command.split()[0]}`. "
                    "Check for a typo or type `:hint` for a suggested command."
                )
            return (
                f"`{result.command}` exited with code `{result.return_code}`. "
                "Read the red stderr output closely, or ask me in **CHAT** mode (`c`) what went wrong."
            )

        remaining = [c.label for c in validation.checks if not c.passed]
        next_step = remaining[0] if remaining else "Review your lesson goals."
        return (
            f"Clean execution in `{snapshot.cwd_display}` "
            f"({validation.completed_count}/{validation.total_count} checks passed). "
            f"Next up: {next_step}"
        )

    def _offline_answer(
        self,
        question: str,
        lesson: Lesson,
        snapshot: SandboxSnapshot,
        validation: ValidationResult,
    ) -> str:
        """Smart local Q&A fallback when the AI backend is offline or quota-paused."""
        q = question.lower()
        remaining = [c.label for c in validation.checks if not c.passed]

        if any(w in q for w in ("hint", "stuck", "help", "what next", "next step")):
            hint_idx = min(validation.completed_count, len(lesson.hints) - 1)
            return (
                f"You're currently in `{snapshot.cwd_display}` with "
                f"**{validation.completed_count}/{validation.total_count}** checks complete.\n\n"
                f"Try this next: {lesson.hints[hint_idx]}"
            )

        if any(w in q for w in ("where", "pwd", "dir", "folder", "files")):
            branch = f" on branch `{snapshot.git_branch}`" if snapshot.git_branch else ""
            return (
                f"You are currently in `{snapshot.cwd_display}`{branch}. "
                "Press `Esc` then `Tab` to inspect the live **Sandbox Tree**!"
            )

        if "conflict" in q:
            return (
                "A Git merge conflict wraps competing edits between `<<<<<<<`, `=======`, and `>>>>>>>` markers. "
                "Rewrite `config.py` with the final clean lines, run `git add config.py`, then `git commit`."
            )

        if "chmod" in q or "permission" in q or "executable" in q:
            return (
                "`chmod +x <file>` adds the execute bit so Linux can run a script directly (`./scripts/deploy.sh`). "
                "Octal `chmod 600` restricts secrets to owner read/write only."
            )

        if "branch" in q or "switch" in q or "checkout" in q:
            return (
                "Use `git switch -c feature/login` (or `git checkout -b feature/login`) to create and jump onto "
                "a new branch in one step. Watch the Powerline status bar confirm your active branch!"
            )

        next_goal = remaining[0] if remaining else "All checks are complete—run `:next`!"
        return (
            f"I'm running in **local offline coach mode**.\n\n"
            f"- **Current directory:** `{snapshot.cwd_display}`\n"
            f"- **Next objective:** {next_goal}\n"
            f"- **Tip:** Run `:hint` in COMMAND mode (`:`) for a step-by-step hint."
        )
