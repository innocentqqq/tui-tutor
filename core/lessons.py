"""Complete 3-Month (12-Week) Interactive Linux & Git Curriculum.

Organized into 3 progressive monthly phases (18 hands-on lessons total):
  - Month 1 (Weeks 1-4): Linux Filesystem, FHS, Inodes/Links, Streams, Permissions, Pipelines, Find & Core Git
  - Month 2 (Weeks 5-8): sed/awk, Safe Bash Scripting, Environment/$PATH, Archives/Diff & Git Branching/Undo/Conflicts
  - Month 3 (Weeks 9-12): systemd/cron/SSH Admin, Git Reflog Recovery & Production Incident Capstone

Each lesson resets the isolated :class:`~core.sandbox.Sandbox`, seeds realistic
files/repositories, and validates progress live after every shell command.
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
import tarfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .sandbox import Sandbox


@dataclass(frozen=True)
class CheckItem:
    """Single objective check displayed live in the lesson panel."""

    label: str
    passed: bool
    detail: str = ""


@dataclass(frozen=True)
class ValidationResult:
    """Aggregate validation state for a lesson."""

    passed: bool
    checks: list[CheckItem] = field(default_factory=list)
    summary: str = ""

    @property
    def completed_count(self) -> int:
        return sum(1 for c in self.checks if c.passed)

    @property
    def total_count(self) -> int:
        return len(self.checks)


@dataclass(frozen=True)
class Lesson:
    """Structured interactive Linux/Git lesson."""

    id: str
    number: int
    title: str
    category: str  # "Linux" | "Git"
    difficulty: str  # "Beginner" | "Intermediate" | "Advanced"
    phase: str  # e.g. "M1·W1"
    summary: str
    objectives: tuple[str, ...]
    instructions_md: str
    hints: tuple[str, ...]
    setup: Callable[[Sandbox], None]
    validate: Callable[[Sandbox], ValidationResult]


def _run_git_setup(sandbox: Sandbox, cwd: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a git command inside *cwd* using the sandbox's isolated environment."""
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        env=sandbox.build_env(),
        capture_output=True,
        text=True,
        timeout=5.0,
    )


def _read_text_safe(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _mode_bits(path: Path) -> int:
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except OSError:
        return 0


# ===========================================================================
# MONTH 1 (Weeks 1-4): Linux Filesystem, Shell & Core Git Foundations
# ===========================================================================

# --- Lesson 1: Filesystem Navigation & Dotfiles ---


def _setup_l01(sandbox: Sandbox) -> None:
    sandbox.reset()
    projects = sandbox.root / "projects"
    logs = sandbox.root / "logs"
    projects.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)

    (projects / "app.py").write_text(
        '"""Starter Python service."""\n\n'
        'def greet(name: str) -> str:\n'
        '    return f"Hello, {name}!"\n',
        encoding="utf-8",
    )
    (projects / "README.md").write_text(
        "# Sandbox Project\n\nExplore this directory with `ls -la`.\n",
        encoding="utf-8",
    )
    (projects / ".secret_note").write_text(
        "Nice find! Dotfiles start with '.' and stay hidden from plain `ls`.\n",
        encoding="utf-8",
    )
    (logs / "server.log").write_text(
        "2026-12-07 10:00:01 INFO Server booted cleanly\n"
        "2026-12-07 10:00:04 INFO Listening on port 8000\n",
        encoding="utf-8",
    )


def _validate_l01(sandbox: Sandbox) -> ValidationResult:
    docs_dir = sandbox.root / "projects" / "docs"
    notes_file = docs_dir / "notes.txt"
    has_docs = docs_dir.is_dir()
    has_notes = notes_file.is_file()
    contains_linux = has_notes and ("linux" in _read_text_safe(notes_file).lower())

    checks = [
        CheckItem("Create directory `projects/docs`", has_docs),
        CheckItem("Create file `projects/docs/notes.txt`", has_notes),
        CheckItem("Write the word `linux` inside `notes.txt`", contains_linux),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Filesystem navigation checks passed!" if passed else "Create `projects/docs/notes.txt` containing `linux`.",
    )


# --- Lesson 2: Linux Filesystem Hierarchy (FHS) & File Operations ---


def _setup_l02(sandbox: Sandbox) -> None:
    sandbox.reset()
    for rel in ("fs/etc", "fs/var/log", "fs/usr/local/bin", "fs/home"):
        (sandbox.root / rel).mkdir(parents=True, exist_ok=True)

    (sandbox.root / "fs/etc/app.conf").write_text(
        "# System-wide configuration (mirrors /etc)\nPORT=8000\nMODE=safe\n",
        encoding="utf-8",
    )
    (sandbox.root / "fs/var/log/old.tmp").write_text("stale cache 1\n", encoding="utf-8")
    (sandbox.root / "fs/var/log/cache.tmp").write_text("stale cache 2\n", encoding="utf-8")
    (sandbox.root / "fs/var/log/system.log").write_text("BOOT OK\n", encoding="utf-8")
    (sandbox.root / "fs/home/draft.txt").write_text("Q1 Linux FHS Notes\n", encoding="utf-8")


def _validate_l02(sandbox: Sandbox) -> ValidationResult:
    orig_conf = sandbox.root / "fs/etc/app.conf"
    bak_conf = sandbox.root / "fs/etc/app.conf.bak"
    backup_ok = (
        orig_conf.is_file()
        and bak_conf.is_file()
        and _read_text_safe(orig_conf) == _read_text_safe(bak_conf)
    )

    draft = sandbox.root / "fs/home/draft.txt"
    report = sandbox.root / "fs/home/report.txt"
    moved_ok = (not draft.exists()) and report.is_file() and ("FHS" in _read_text_safe(report))

    log_dir = sandbox.root / "fs/var/log"
    tmps_gone = (
        log_dir.is_dir()
        and not list(log_dir.glob("*.tmp"))
        and (log_dir / "system.log").is_file()
    )

    checks = [
        CheckItem("Copy `fs/etc/app.conf` to `fs/etc/app.conf.bak` (`cp`)", backup_ok),
        CheckItem("Rename `fs/home/draft.txt` to `fs/home/report.txt` (`mv`)", moved_ok),
        CheckItem("Remove `*.tmp` in `fs/var/log/` while keeping `system.log`", tmps_gone),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="FHS file operations & globbing verified!" if passed else "Use `cp`, `mv`, and `rm` with `*.tmp` globbing.",
    )


# --- Lesson 3: Inodes, Hard Links & Symbolic Links ---


def _setup_l03(sandbox: Sandbox) -> None:
    sandbox.reset()
    (sandbox.root / "data").mkdir(parents=True, exist_ok=True)
    (sandbox.root / "releases/v1").mkdir(parents=True, exist_ok=True)
    (sandbox.root / "releases/v2").mkdir(parents=True, exist_ok=True)

    (sandbox.root / "data/master.txt").write_text(
        "Inodes store metadata + data blocks; filenames are pointers to inodes.\n",
        encoding="utf-8",
    )
    (sandbox.root / "releases/v1/version.txt").write_text("v1.0.0\n", encoding="utf-8")
    (sandbox.root / "releases/v2/version.txt").write_text("v2.0.0\n", encoding="utf-8")


def _validate_l03(sandbox: Sandbox) -> ValidationResult:
    master = sandbox.root / "data/master.txt"
    hard = sandbox.root / "data/hardcopy.txt"
    hard_ok = False
    if master.is_file() and hard.is_file() and not hard.is_symlink():
        try:
            hard_ok = master.stat().st_ino == hard.stat().st_ino
        except OSError:
            hard_ok = False

    sym = sandbox.root / "current"
    v2 = (sandbox.root / "releases/v2").resolve()
    sym_ok = sym.is_symlink() and sym.exists() and (sym.resolve() == v2)

    checks = [
        CheckItem("Create hard link `data/hardcopy.txt` sharing `data/master.txt`'s inode (`ln`)", hard_ok),
        CheckItem("Create symlink `current` -> `releases/v2` (`ln -s`)", sym_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Hard link inode & symlink pointer verified!" if passed else "Use `ln` for a hard link and `ln -s` for a symbolic link.",
    )


# --- Lesson 4: Streams, File Descriptors (0/1/2) & Redirection ---


def _setup_l04(sandbox: Sandbox) -> None:
    sandbox.reset()
    bin_dir = sandbox.root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    probe = bin_dir / "probe.sh"
    probe.write_text(
        "#!/usr/bin/env bash\n"
        'echo "STATUS: disk_ok"\n'
        'echo "STATUS: memory_ok"\n'
        'echo "WARN: high_latency" >&2\n'
        'echo "ERROR: worker_retry" >&2\n',
        encoding="utf-8",
    )
    os.chmod(probe, 0o755)


def _validate_l04(sandbox: Sandbox) -> ValidationResult:
    out_text = _read_text_safe(sandbox.root / "out.log")
    err_text = _read_text_safe(sandbox.root / "err.log")
    comb_text = _read_text_safe(sandbox.root / "combined.log")
    count_text = _read_text_safe(sandbox.root / "line_count.txt").strip()

    split_ok = (
        "disk_ok" in out_text
        and "memory_ok" in out_text
        and "ERROR" not in out_text
        and "high_latency" in err_text
        and "worker_retry" in err_text
        and "disk_ok" not in err_text
    )
    combined_ok = (
        "disk_ok" in comb_text
        and "memory_ok" in comb_text
        and "high_latency" in comb_text
        and "worker_retry" in comb_text
    )
    count_ok = bool(re.search(r"\b4\b", count_text))

    checks = [
        CheckItem("Split stdout to `out.log` and stderr to `err.log` (`>` & `2>`)", split_ok),
        CheckItem("Merge stdout + stderr into `combined.log` (`2>&1`)", combined_ok),
        CheckItem("Write total line count (`4`) of `combined.log` to `line_count.txt`", count_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Standard streams (FD 0/1/2) mastered!" if passed else "Redirect stdout (`>`), stderr (`2>`), and combined (`2>&1`).",
    )


# --- Lesson 5: Permissions, Octal Modes & grep ---


def _setup_l05(sandbox: Sandbox) -> None:
    sandbox.reset()
    for rel in ("scripts", "config", "logs"):
        (sandbox.root / rel).mkdir(parents=True, exist_ok=True)

    deploy = sandbox.root / "scripts/deploy.sh"
    deploy.write_text("#!/usr/bin/env bash\necho 'Deployment checks passed!'\n", encoding="utf-8")
    os.chmod(deploy, 0o644)

    locked = sandbox.root / "config/locked.conf"
    locked.write_text("# Read-only production configuration\nENV=production\nMAX_WORKERS=4\n", encoding="utf-8")
    os.chmod(locked, 0o444)

    api_key = sandbox.root / "config/api.key"
    api_key.write_text("SECRET_API_KEY=demo-key-do-not-share\n", encoding="utf-8")
    os.chmod(api_key, 0o644)

    (sandbox.root / "logs/access.log").write_text(
        "2026-12-07 09:00:01 INFO  GET /health 200\n"
        "2026-12-07 09:01:12 ERROR Database connection timeout\n"
        "2026-12-07 09:02:05 INFO  POST /api/login 200\n"
        "2026-12-07 09:03:44 WARN  Cache miss for user_42\n"
        "2026-12-07 09:04:19 ERROR Upstream gateway 502\n"
        "2026-12-07 09:05:30 INFO  GET /dashboard 200\n"
        "2026-12-07 09:06:08 ERROR Failed to parse JWT signature\n"
        "2026-12-07 09:07:55 INFO  GET /metrics 200\n",
        encoding="utf-8",
    )


def _validate_l05(sandbox: Sandbox) -> ValidationResult:
    deploy = sandbox.root / "scripts/deploy.sh"
    api_key = sandbox.root / "config/api.key"
    errors_file = sandbox.root / "logs/errors.txt"

    is_exec = deploy.is_file() and bool(_mode_bits(deploy) & stat.S_IXUSR)
    key_600 = api_key.is_file() and _mode_bits(api_key) == 0o600
    lines = [ln.strip() for ln in _read_text_safe(errors_file).splitlines() if ln.strip()]
    filtered_ok = errors_file.is_file() and len(lines) == 3 and all("ERROR" in ln for ln in lines)

    checks = [
        CheckItem("Make `scripts/deploy.sh` executable (`chmod +x`)", is_exec),
        CheckItem("Restrict `config/api.key` to owner-only (`chmod 600`)", key_600),
        CheckItem("Filter only the 3 `ERROR` lines into `logs/errors.txt`", filtered_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Permissions, octal modes & grep verified!" if passed else "Set executable bit, `chmod 600 config/api.key`, and grep `ERROR`.",
    )


# --- Lesson 6: Text Processing Pipelines (cut, sort, uniq, tr) ---


def _setup_l06(sandbox: Sandbox) -> None:
    sandbox.reset()
    logs = sandbox.root / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "requests.csv").write_text(
        "timestamp,ip,status,path\n"
        "10:01,10.0.0.5,200,/home\n"
        "10:02,10.0.0.9,500,/checkout\n"
        "10:03,10.0.0.2,200,/docs\n"
        "10:04,10.0.0.9,500,/checkout\n"
        "10:05,10.0.0.5,200,/api\n"
        "10:06,10.0.0.9,404,/admin\n"
        "10:07,10.0.0.9,500,/checkout\n"
        "10:08,10.0.0.2,200,/home\n",
        encoding="utf-8",
    )
    (logs / "status_note.txt").write_text("linux pipelines rock\n", encoding="utf-8")


def _validate_l06(sandbox: Sandbox) -> ValidationResult:
    uniq_lines = [ln.strip() for ln in _read_text_safe(sandbox.root / "unique_ips.txt").splitlines() if ln.strip()]
    uniq_ok = uniq_lines == ["10.0.0.2", "10.0.0.5", "10.0.0.9"]

    top_text = _read_text_safe(sandbox.root / "top_ip.txt")
    top_ok = "10.0.0.9" in top_text and "10.0.0.2" not in top_text and "10.0.0.5" not in top_text

    upper_text = _read_text_safe(sandbox.root / "UPPER.txt").strip()
    upper_ok = upper_text == "LINUX PIPELINES ROCK"

    checks = [
        CheckItem("Save sorted unique IPs (no header) to `unique_ips.txt`", uniq_ok),
        CheckItem("Identify busiest IP (`10.0.0.9`) into `top_ip.txt`", top_ok),
        CheckItem("Uppercase `logs/status_note.txt` into `UPPER.txt` (`tr`)", upper_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Unix text pipelines mastered!" if passed else "Chain `tail`, `cut`, `sort`, `uniq -c`, and `tr`.",
    )


# --- Lesson 7: Mastering find & xargs ---


def _setup_l07(sandbox: Sandbox) -> None:
    sandbox.reset()
    for rel in ("workspace/src", "workspace/src/utils", "workspace/a/b/c", "workspace/tmp"):
        (sandbox.root / rel).mkdir(parents=True, exist_ok=True)

    (sandbox.root / "workspace/src/main.py").write_text("print('main')\n", encoding="utf-8")
    (sandbox.root / "workspace/src/utils/helper.py").write_text("def ok(): return True\n", encoding="utf-8")
    (sandbox.root / "workspace/src/old.bak").write_text("old\n", encoding="utf-8")
    (sandbox.root / "workspace/tmp/cache.bak").write_text("tmp\n", encoding="utf-8")
    (sandbox.root / "workspace/a/b/c/deep.txt").write_text(
        "note=ok\nSECRET_TOKEN=needle-42\n",
        encoding="utf-8",
    )


def _validate_l07(sandbox: Sandbox) -> ValidationResult:
    py_list = _read_text_safe(sandbox.root / "python_files.txt")
    py_ok = "main.py" in py_list and "helper.py" in py_list and ".bak" not in py_list

    baks_left = list((sandbox.root / "workspace").rglob("*.bak"))
    baks_ok = len(baks_left) == 0 and (sandbox.root / "workspace/src/main.py").is_file()

    secret_text = _read_text_safe(sandbox.root / "found_secret.txt")
    secret_ok = "SECRET_TOKEN=needle-42" in secret_text

    checks = [
        CheckItem("Find all `.py` files under `workspace/` into `python_files.txt`", py_ok),
        CheckItem("Find and delete every `.bak` file under `workspace/`", baks_ok),
        CheckItem("Recursively `grep` for `SECRET_TOKEN` into `found_secret.txt`", secret_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="`find` and recursive search verified!" if passed else "Use `find workspace -name ...` and `grep -rn SECRET_TOKEN workspace`.",
    )


# --- Lesson 8: Git Foundations: Init, Ignore & Commit ---


def _setup_l08(sandbox: Sandbox) -> None:
    sandbox.reset()
    repo = sandbox.root / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "app.py").write_text(
        '"""Tiny CLI calculator."""\n\n'
        "def add(a: int, b: int) -> int:\n"
        "    return a + b\n",
        encoding="utf-8",
    )
    (repo / "debug.log").write_text("DEBUG trace noise — should be ignored by git\n", encoding="utf-8")


def _validate_l08(sandbox: Sandbox) -> ValidationResult:
    repo = sandbox.root / "repo"
    has_git = (repo / ".git").is_dir()

    gitignore = repo / ".gitignore"
    has_gitignore = gitignore.is_file() and any(
        ln.strip() in ("*.log", "debug.log") for ln in _read_text_safe(gitignore).splitlines()
    )

    has_commit = False
    tracked_ok = False
    if has_git:
        log_proc = _run_git_setup(sandbox, repo, ["rev-list", "--count", "HEAD"])
        if log_proc.returncode == 0 and log_proc.stdout.strip().isdigit():
            has_commit = int(log_proc.stdout.strip()) >= 1
        if has_commit:
            ls_proc = _run_git_setup(sandbox, repo, ["ls-tree", "--name-only", "HEAD"])
            if ls_proc.returncode == 0:
                tracked = {ln.strip() for ln in ls_proc.stdout.splitlines() if ln.strip()}
                tracked_ok = "app.py" in tracked and ".gitignore" in tracked and "debug.log" not in tracked

    checks = [
        CheckItem("Initialize a Git repo inside `repo/` (`git init`)", has_git),
        CheckItem("Create `repo/.gitignore` ignoring `*.log`", has_gitignore),
        CheckItem("Commit `app.py` and `.gitignore` (excluding `debug.log`)", has_commit and tracked_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Clean first Git commit created!" if passed else "Initialize Git in `repo/`, ignore `*.log`, and commit `app.py` + `.gitignore`.",
    )


# ===========================================================================
# MONTH 2 (Weeks 5-8): sed/awk, Bash Scripting, Env, Archives & Git Mastery
# ===========================================================================

# --- Lesson 9: Stream Editing with sed & awk ---


def _setup_l09(sandbox: Sandbox) -> None:
    sandbox.reset()
    (sandbox.root / "config").mkdir(parents=True, exist_ok=True)
    (sandbox.root / "data").mkdir(parents=True, exist_ok=True)
    (sandbox.root / "config/service.env").write_text(
        "HOST=api.staging.internal\nENV=staging\nPORT=3000\n",
        encoding="utf-8",
    )
    (sandbox.root / "data/sales.txt").write_text(
        "keyboard 120\nmouse 35\nmonitor 240\ncable 15\nwebcam 85\n",
        encoding="utf-8",
    )


def _validate_l09(sandbox: Sandbox) -> ValidationResult:
    prod_text = _read_text_safe(sandbox.root / "config/prod.env")
    sed_ok = (
        "ENV=production" in prod_text
        and "api.production.internal" in prod_text
        and "staging" not in prod_text
    )

    exp_lines = [ln.strip() for ln in _read_text_safe(sandbox.root / "expensive.txt").splitlines() if ln.strip()]
    awk_filter_ok = set(exp_lines) == {"keyboard", "monitor", "webcam"} and len(exp_lines) == 3

    total_text = _read_text_safe(sandbox.root / "total.txt").strip()
    awk_sum_ok = total_text == "495"

    checks = [
        CheckItem("Replace all `staging` -> `production` into `config/prod.env` (`sed`)", sed_ok),
        CheckItem("Extract item names with price > 50 into `expensive.txt` (`awk`)", awk_filter_ok),
        CheckItem("Sum all prices (`495`) into `total.txt` (`awk`)", awk_sum_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="`sed` and `awk` transformations verified!" if passed else "Use `sed 's/staging/production/g'` and `awk` filtering/summing.",
    )


# --- Lesson 10: Safe Bash Scripting, Exit Codes & Loops ---


def _setup_l10(sandbox: Sandbox) -> None:
    sandbox.reset()
    (sandbox.root / "scripts").mkdir(parents=True, exist_ok=True)
    inc = sandbox.root / "incoming"
    inc.mkdir(parents=True, exist_ok=True)
    (inc / "alpha.txt").write_text("one\ntwo\n", encoding="utf-8")
    (inc / "beta.txt").write_text("a\nb\nc\nd\n", encoding="utf-8")
    (inc / "gamma.txt").write_text("solo\n", encoding="utf-8")


def _validate_l10(sandbox: Sandbox) -> ValidationResult:
    script = sandbox.root / "scripts/count_lines.sh"
    script_text = _read_text_safe(script)
    is_exec = script.is_file() and bool(_mode_bits(script) & stat.S_IXUSR)
    has_header = script_text.startswith("#!") and ("set -e" in script_text)

    report = _read_text_safe(sandbox.root / "report.txt")
    report_ok = (
        "alpha.txt" in report
        and "2" in report
        and "beta.txt" in report
        and "4" in report
        and "gamma.txt" in report
        and "1" in report
    )

    checks = [
        CheckItem("Create `scripts/count_lines.sh` with shebang (`#!`) & strict `set -e`", has_header),
        CheckItem("Make `scripts/count_lines.sh` executable (`chmod +x`)", is_exec),
        CheckItem("Run script to generate `report.txt` counting `alpha`, `beta`, `gamma`", report_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Safe Bash script built and verified!" if passed else "Write & run executable `scripts/count_lines.sh` to create `report.txt`.",
    )


# --- Lesson 11: Environment Variables, $PATH & Dotfiles ---


def _setup_l11(sandbox: Sandbox) -> None:
    sandbox.reset()
    mybin = sandbox.root / "mybin"
    app = sandbox.root / "app"
    mybin.mkdir(parents=True, exist_ok=True)
    app.mkdir(parents=True, exist_ok=True)

    tool = mybin / "hello-tool"
    tool.write_text("#!/usr/bin/env bash\necho 'HELLO_FROM_CUSTOM_PATH'\n", encoding="utf-8")
    os.chmod(tool, 0o755)

    check_env = app / "check_env.sh"
    check_env.write_text(
        "#!/usr/bin/env bash\n"
        'echo "ENV=${APP_ENV:-unset}"\n'
        'echo "PORT=${APP_PORT:-unset}"\n',
        encoding="utf-8",
    )
    os.chmod(check_env, 0o755)


def _validate_l11(sandbox: Sandbox) -> ValidationResult:
    prof = _read_text_safe(sandbox.root / "profile.env")
    prof_ok = "export" in prof and "APP_ENV=production" in prof and "APP_PORT=8443" in prof

    env_out = _read_text_safe(sandbox.root / "env_output.txt")
    env_ok = "ENV=production" in env_out and "PORT=8443" in env_out

    tool_out = _read_text_safe(sandbox.root / "tool_out.txt").strip()
    path_ok = tool_out == "HELLO_FROM_CUSTOM_PATH"

    checks = [
        CheckItem("Create `profile.env` exporting `APP_ENV=production` and `APP_PORT=8443`", prof_ok),
        CheckItem("Source `profile.env` and capture `./app/check_env.sh` into `env_output.txt`", env_ok),
        CheckItem("Add `mybin` to `$PATH` and run `hello-tool > tool_out.txt`", path_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Environment exports & `$PATH` lookup mastered!" if passed else "Export vars in `profile.env`, `source` it, and run `hello-tool` via `$PATH`.",
    )


# --- Lesson 12: Archives (tar, gzip) & Diffing (diff) ---


def _setup_l12(sandbox: Sandbox) -> None:
    sandbox.reset()
    rel = sandbox.root / "release"
    rel.mkdir(parents=True, exist_ok=True)
    (rel / "app.py").write_text("VERSION = '1.2.0'\n", encoding="utf-8")
    (rel / "README.txt").write_text("Release bundle\n", encoding="utf-8")

    (sandbox.root / "v1.conf").write_text("PORT=8000\nWORKERS=2\nTLS=false\n", encoding="utf-8")
    (sandbox.root / "v2.conf").write_text("PORT=8443\nWORKERS=4\nTLS=true\n", encoding="utf-8")


def _validate_l12(sandbox: Sandbox) -> ValidationResult:
    tar_path = sandbox.root / "backup.tar.gz"
    tar_ok = False
    if tar_path.is_file():
        try:
            with tarfile.open(tar_path, "r:gz") as tf:
                names = tf.getnames()
                tar_ok = any(n.endswith("app.py") for n in names) and any(n.endswith("README.txt") for n in names)
        except (tarfile.TarError, OSError):
            tar_ok = False

    restored_dir = sandbox.root / "restored"
    restored_ok = restored_dir.is_dir() and bool(list(restored_dir.rglob("app.py")))

    patch_text = _read_text_safe(sandbox.root / "changes.patch")
    diff_ok = "-PORT=8000" in patch_text and "+PORT=8443" in patch_text and "@@" in patch_text

    checks = [
        CheckItem("Pack `release/` into gzip archive `backup.tar.gz` (`tar -czf`)", tar_ok),
        CheckItem("Extract `backup.tar.gz` into `restored/` (`tar -xzf ... -C restored`)", restored_ok),
        CheckItem("Create unified diff `changes.patch` from `v1.conf` & `v2.conf` (`diff -u`)", diff_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Tarball archives & unified diffs verified!" if passed else "Create/extract `backup.tar.gz` and run `diff -u v1.conf v2.conf > changes.patch`.",
    )


# --- Lesson 13: Git Branching & Feature Workflow ---


def _setup_l13(sandbox: Sandbox) -> None:
    sandbox.reset()
    (sandbox.root / "README.md").write_text("# Auth Service\n\nMainline branch.\n", encoding="utf-8")
    (sandbox.root / "auth.py").write_text("def verify_token(token: str) -> bool:\n    return bool(token)\n", encoding="utf-8")
    _run_git_setup(sandbox, sandbox.root, ["init", "-b", "main"])
    _run_git_setup(sandbox, sandbox.root, ["add", "README.md", "auth.py"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Initial auth service"])


def _validate_l13(sandbox: Sandbox) -> ValidationResult:
    branch_proc = _run_git_setup(sandbox, sandbox.root, ["symbolic-ref", "--short", "HEAD"])
    on_feature = branch_proc.returncode == 0 and branch_proc.stdout.strip() == "feature/login"

    ahead_count = 0
    if on_feature:
        rev_proc = _run_git_setup(sandbox, sandbox.root, ["rev-list", "--count", "main..HEAD"])
        if rev_proc.returncode == 0 and rev_proc.stdout.strip().isdigit():
            ahead_count = int(rev_proc.stdout.strip())

    status_proc = _run_git_setup(sandbox, sandbox.root, ["status", "--porcelain"])
    clean_tree = status_proc.returncode == 0 and status_proc.stdout.strip() == ""

    checks = [
        CheckItem("Create & switch to branch `feature/login`", on_feature),
        CheckItem("Make at least 1 commit ahead of `main`", ahead_count >= 1),
        CheckItem("Leave a clean working tree (`git status`)", clean_tree and ahead_count >= 1),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Feature branch `feature/login` committed cleanly!" if passed else "Switch to `feature/login`, add/edit a file, and commit.",
    )


# --- Lesson 14: Git Safe Undo (restore & revert) ---


def _setup_l14(sandbox: Sandbox) -> None:
    sandbox.reset()
    calc = sandbox.root / "calc.py"
    scratch = sandbox.root / "scratch.txt"
    calc.write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    scratch.write_text("clean baseline\n", encoding="utf-8")

    _run_git_setup(sandbox, sandbox.root, ["init", "-b", "main"])
    _run_git_setup(sandbox, sandbox.root, ["add", "calc.py", "scratch.txt"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Add working calculator"])

    # Bad commit to revert
    calc.write_text("def add(a: int, b: int) -> int:\n    return a - b  # BUG\n", encoding="utf-8")
    _run_git_setup(sandbox, sandbox.root, ["add", "calc.py"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Broken math refactor"])

    # Uncommitted dirty edit to restore
    scratch.write_text("ACCIDENTAL GARBAGE EDIT\n", encoding="utf-8")


def _validate_l14(sandbox: Sandbox) -> ValidationResult:
    scratch_ok = _read_text_safe(sandbox.root / "scratch.txt").strip() == "clean baseline"
    calc_ok = "return a + b" in _read_text_safe(sandbox.root / "calc.py")

    cnt_proc = _run_git_setup(sandbox, sandbox.root, ["rev-list", "--count", "HEAD"])
    reverted_safely = cnt_proc.returncode == 0 and cnt_proc.stdout.strip().isdigit() and int(cnt_proc.stdout.strip()) >= 3

    status_proc = _run_git_setup(sandbox, sandbox.root, ["status", "--porcelain"])
    clean_tree = status_proc.returncode == 0 and status_proc.stdout.strip() == ""

    checks = [
        CheckItem("Discard dirty edits in `scratch.txt` (`git restore scratch.txt`)", scratch_ok),
        CheckItem("Safely revert the buggy commit (`git revert --no-edit HEAD`)", calc_ok and reverted_safely),
        CheckItem("Verify a clean working tree", clean_tree and calc_ok and reverted_safely),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Safe `git restore` & `git revert` verified!" if passed else "Restore `scratch.txt` and `git revert --no-edit HEAD`.",
    )


# --- Lesson 15: Resolving a Real Git Merge Conflict ---


def _setup_l15(sandbox: Sandbox) -> None:
    sandbox.reset()
    cfg = sandbox.root / "config.py"
    cfg.write_text("# Service configuration\nPORT = 8000\nDEBUG = False\n", encoding="utf-8")
    _run_git_setup(sandbox, sandbox.root, ["init", "-b", "main"])
    _run_git_setup(sandbox, sandbox.root, ["add", "config.py"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Base service config"])

    _run_git_setup(sandbox, sandbox.root, ["checkout", "-b", "feature/staging"])
    cfg.write_text("# Service configuration\nPORT = 8080\nDEBUG = True\n", encoding="utf-8")
    _run_git_setup(sandbox, sandbox.root, ["add", "config.py"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Use port 8080 for staging"])

    _run_git_setup(sandbox, sandbox.root, ["checkout", "main"])
    cfg.write_text("# Service configuration\nPORT = 9000\nDEBUG = False\n", encoding="utf-8")
    _run_git_setup(sandbox, sandbox.root, ["add", "config.py"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Bump production port to 9000"])
    _run_git_setup(sandbox, sandbox.root, ["merge", "feature/staging"])


def _validate_l15(sandbox: Sandbox) -> ValidationResult:
    cfg = sandbox.root / "config.py"
    merge_in_progress = (sandbox.root / ".git/MERGE_HEAD").exists()
    text = _read_text_safe(cfg)
    no_markers = cfg.is_file() and not any(m in text for m in ("<<<<<<<", "=======", ">>>>>>>"))
    has_port = "PORT" in text and "=" in text

    parents_proc = _run_git_setup(sandbox, sandbox.root, ["rev-list", "--parents", "-n", "1", "HEAD"])
    is_merge_commit = parents_proc.returncode == 0 and len(parents_proc.stdout.strip().split()) >= 3

    status_proc = _run_git_setup(sandbox, sandbox.root, ["status", "--porcelain"])
    clean_tree = status_proc.returncode == 0 and status_proc.stdout.strip() == ""

    checks = [
        CheckItem("Remove all conflict markers from `config.py`", no_markers and has_port),
        CheckItem("Stage `config.py` and finish the merge commit", (not merge_in_progress) and is_merge_commit),
        CheckItem("Verify a clean working tree", clean_tree and is_merge_commit),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Merge conflict resolved cleanly!" if passed else "Clean `config.py`, `git add config.py`, and commit.",
    )


# ===========================================================================
# MONTH 3 (Weeks 9-12): System Services, Recovery & Capstone Incident
# ===========================================================================

# --- Lesson 16: Understanding systemd Units, cron & SSH Config ---


def _setup_l16(sandbox: Sandbox) -> None:
    sandbox.reset()
    (sandbox.root / "ops").mkdir(parents=True, exist_ok=True)
    (sandbox.root / "README.md").write_text(
        "# Linux Ops Configs\n\n"
        "Author standard Linux administration files inside `ops/`:\n"
        "1. `ops/backup.service` (systemd unit)\n"
        "2. `ops/backup.cron` (daily at 02:30)\n"
        "3. `ops/ssh_config` (Host prod-web, chmod 600)\n",
        encoding="utf-8",
    )


def _validate_l16(sandbox: Sandbox) -> ValidationResult:
    svc = _read_text_safe(sandbox.root / "ops/backup.service")
    svc_ok = (
        "[Unit]" in svc
        and "[Service]" in svc
        and "ExecStart=" in svc
        and "[Install]" in svc
        and "WantedBy=" in svc
    )

    cron = _read_text_safe(sandbox.root / "ops/backup.cron")
    cron_ok = bool(re.search(r"^\s*30\s+2\s+\*\s+\*\s+\*\s+\S+", cron, re.MULTILINE))

    ssh_path = sandbox.root / "ops/ssh_config"
    ssh_text = _read_text_safe(ssh_path)
    ssh_ok = (
        ssh_path.is_file()
        and bool(re.search(r"^\s*Host\s+prod-web\b", ssh_text, re.MULTILINE))
        and "HostName" in ssh_text
        and "User" in ssh_text
        and _mode_bits(ssh_path) == 0o600
    )

    checks = [
        CheckItem("Write systemd unit `ops/backup.service` (`[Unit]`, `[Service]`, `[Install]`)", svc_ok),
        CheckItem("Write daily 02:30 cron job in `ops/backup.cron` (`30 2 * * * ...`)", cron_ok),
        CheckItem("Create `ops/ssh_config` for `Host prod-web` with `chmod 600`", ssh_ok),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="systemd, cron & SSH config patterns mastered!" if passed else "Author `backup.service`, `backup.cron`, and `chmod 600 ops/ssh_config`.",
    )


# --- Lesson 17: Git reflog Disaster Recovery ---


def _setup_l17(sandbox: Sandbox) -> None:
    sandbox.reset()
    (sandbox.root / "app.py").write_text("print('core app')\n", encoding="utf-8")
    _run_git_setup(sandbox, sandbox.root, ["init", "-b", "main"])
    _run_git_setup(sandbox, sandbox.root, ["add", "app.py"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Base app"])

    (sandbox.root / "billing.py").write_text(
        "def charge(amount: int) -> str:\n    return f'charged {amount}'\n",
        encoding="utf-8",
    )
    _run_git_setup(sandbox, sandbox.root, ["add", "billing.py"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Add billing feature"])

    (sandbox.root / "wip.txt").write_text("accidental wip\n", encoding="utf-8")
    _run_git_setup(sandbox, sandbox.root, ["add", "wip.txt"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Accidental WIP"])

    # Deliberately wipe the last 2 commits from main!
    _run_git_setup(sandbox, sandbox.root, ["reset", "--hard", "HEAD~2"])


def _validate_l17(sandbox: Sandbox) -> ValidationResult:
    billing = sandbox.root / "billing.py"
    has_billing = billing.is_file() and "def charge" in _read_text_safe(billing)

    ls_proc = _run_git_setup(sandbox, sandbox.root, ["ls-tree", "--name-only", "HEAD"])
    committed = ls_proc.returncode == 0 and "billing.py" in ls_proc.stdout.splitlines()

    status_proc = _run_git_setup(sandbox, sandbox.root, ["status", "--porcelain"])
    clean_tree = status_proc.returncode == 0 and status_proc.stdout.strip() == ""

    checks = [
        CheckItem("Locate & recover `billing.py` using `git reflog`", has_billing),
        CheckItem("Ensure `billing.py` is committed on `HEAD`", committed),
        CheckItem("Leave a clean working tree", clean_tree and committed),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="Lost commit rescued with `git reflog`!" if passed else "Run `git reflog` to find `Add billing feature` and recover it.",
    )


# --- Lesson 18: Month 3 Capstone — Production Incident Investigation ---


def _setup_l18(sandbox: Sandbox) -> None:
    sandbox.reset()
    logs = sandbox.root / "logs"
    scripts = sandbox.root / "scripts"
    logs.mkdir(parents=True, exist_ok=True)
    scripts.mkdir(parents=True, exist_ok=True)

    (logs / "node1.log").write_text(
        "2026-12-07 14:00:01 200 10.0.1.12 /health\n"
        "2026-12-07 14:00:04 500 10.0.4.99 /api/checkout\n"
        "2026-12-07 14:00:09 200 10.0.1.15 /catalog\n",
        encoding="utf-8",
    )
    (logs / "node2.log").write_text(
        "2026-12-07 14:01:02 500 10.0.4.99 /api/checkout\n"
        "2026-12-07 14:01:05 200 10.0.1.12 /health\n"
        "2026-12-07 14:01:08 500 10.0.4.99 /api/checkout\n",
        encoding="utf-8",
    )
    (logs / "node3.log").write_text(
        "2026-12-07 14:02:01 200 10.0.1.19 /login\n"
        "2026-12-07 14:02:10 500 10.0.4.99 /api/checkout\n",
        encoding="utf-8",
    )

    heal = scripts / "heal.sh"
    heal.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "mkdir -p status\n"
        'echo "SERVICE_HEALED" > status/healed.flag\n'
        'echo "Healed cluster successfully!"\n',
        encoding="utf-8",
    )
    os.chmod(heal, 0o644)

    _run_git_setup(sandbox, sandbox.root, ["init", "-b", "main"])
    _run_git_setup(sandbox, sandbox.root, ["add", "logs", "scripts/heal.sh"])
    _run_git_setup(sandbox, sandbox.root, ["commit", "-m", "Initial incident snapshot"])


def _validate_l18(sandbox: Sandbox) -> ValidationResult:
    heal = sandbox.root / "scripts/heal.sh"
    healed_flag = sandbox.root / "status/healed.flag"
    healed_ok = (
        heal.is_file()
        and bool(_mode_bits(heal) & stat.S_IXUSR)
        and healed_flag.is_file()
        and "SERVICE_HEALED" in _read_text_safe(healed_flag)
    )

    report = _read_text_safe(sandbox.root / "incident_report.txt")
    report_ok = "10.0.4.99" in report and "/api/checkout" in report

    tar_path = sandbox.root / "evidence.tar.gz"
    tar_ok = False
    if tar_path.is_file():
        try:
            with tarfile.open(tar_path, "r:gz") as tf:
                names = tf.getnames()
                tar_ok = any(n.endswith("node1.log") for n in names) and any(n.endswith("node2.log") for n in names)
        except (tarfile.TarError, OSError):
            tar_ok = False

    ls_proc = _run_git_setup(sandbox, sandbox.root, ["ls-tree", "--name-only", "HEAD"])
    committed_report = ls_proc.returncode == 0 and "incident_report.txt" in ls_proc.stdout.splitlines()

    checks = [
        CheckItem("Make `scripts/heal.sh` executable & run it (`status/healed.flag`)", healed_ok),
        CheckItem("Write `incident_report.txt` naming IP `10.0.4.99` & `/api/checkout`", report_ok),
        CheckItem("Archive `logs/` into `evidence.tar.gz` (`tar -czf`)", tar_ok),
        CheckItem("Commit `incident_report.txt` to Git", committed_report),
    ]
    passed = all(c.passed for c in checks)
    return ValidationResult(
        passed=passed,
        checks=checks,
        summary="3-Month Linux & Git Capstone completed!" if passed else "Heal service, investigate logs, archive `evidence.tar.gz`, and commit report.",
    )


# ===========================================================================
# Curriculum Registry
# ===========================================================================


def get_lessons() -> list[Lesson]:
    """Return the complete 3-Month (18-lesson) Linux & Git mastery curriculum."""
    return [
        # --- MONTH 1 ---
        Lesson(
            id="linux-nav",
            number=1,
            title="Filesystem Navigation & Dotfiles",
            category="Linux",
            difficulty="Beginner",
            phase="M1·W1",
            summary="Master `pwd`, `ls -la`, hidden dotfiles, `cd`, `mkdir`, and output redirection.",
            objectives=(
                "Inspect hidden dotfiles in `projects/` with `ls -la`",
                "Create directory `projects/docs`",
                "Write a note containing `linux` to `projects/docs/notes.txt`",
            ),
            instructions_md=(
                "### Month 1 • Week 1 — Navigation & Dotfiles\n"
                "In Linux, everything lives in a single tree starting at `/`, and files beginning with `.` are hidden by default.\n\n"
                "**Steps:**\n"
                "1. Press `i` to enter **SHELL** mode and run `ls -la projects` to reveal `.secret_note`.\n"
                "2. Navigate into `projects` (`cd projects`) and create `docs` (`mkdir docs`).\n"
                "3. Write a note containing the word `linux` into `projects/docs/notes.txt`.\n\n"
                "**Key commands:** `pwd`, `ls -la`, `cd`, `mkdir -p`, `echo \"...\" > file`"
            ),
            hints=(
                "Run `cd projects && ls -la` to inspect files and hidden dotfiles.",
                "Create the folder with `mkdir -p docs`.",
                "Write the note: `echo \"Mastering Linux in the terminal\" > docs/notes.txt`.",
            ),
            setup=_setup_l01,
            validate=_validate_l01,
        ),
        Lesson(
            id="linux-fhs-ops",
            number=2,
            title="Linux Filesystem Hierarchy (FHS) & File Ops",
            category="Linux",
            difficulty="Beginner",
            phase="M1·W1",
            summary="Understand `/etc`, `/var/log`, `/usr/local/bin`, `/home` and master `cp`, `mv`, `rm` + globbing.",
            objectives=(
                "Back up `fs/etc/app.conf` to `fs/etc/app.conf.bak`",
                "Rename `fs/home/draft.txt` to `fs/home/report.txt`",
                "Delete all `*.tmp` files inside `fs/var/log/` without touching `system.log`",
            ),
            instructions_md=(
                "### Month 1 • Week 1 — Filesystem Hierarchy Standard (FHS)\n"
                "Linux organizes files by purpose: **`/etc`** holds config files, **`/var/log`** holds logs, "
                "**`/usr/local/bin`** holds custom binaries, and **`/home`** holds user data. We mirrored this layout under `fs/`.\n\n"
                "**Steps:**\n"
                "1. Copy `fs/etc/app.conf` to `fs/etc/app.conf.bak` using `cp`.\n"
                "2. Move/rename `fs/home/draft.txt` to `fs/home/report.txt` using `mv`.\n"
                "3. Remove only `*.tmp` files in `fs/var/log/` using shell globbing (`rm fs/var/log/*.tmp`).\n\n"
                "**Key commands:** `cp`, `mv`, `rm`, `ls fs/var/log`"
            ),
            hints=(
                "Copy the config: `cp fs/etc/app.conf fs/etc/app.conf.bak`.",
                "Rename the draft: `mv fs/home/draft.txt fs/home/report.txt`.",
                "Use wildcard globbing: `rm fs/var/log/*.tmp` (check `fs/var/log/system.log` stays intact).",
            ),
            setup=_setup_l02,
            validate=_validate_l02,
        ),
        Lesson(
            id="linux-links-inodes",
            number=3,
            title="Inodes, Hard Links & Symbolic Links",
            category="Linux",
            difficulty="Beginner",
            phase="M1·W1",
            summary="Learn how Linux inodes work by creating both a hard link (`ln`) and a symlink (`ln -s`).",
            objectives=(
                "Create hard link `data/hardcopy.txt` pointing to `data/master.txt`'s inode",
                "Create symlink `current` pointing to `releases/v2`",
            ),
            instructions_md=(
                "### Month 1 • Week 1 — Inodes & Links\n"
                "In Linux, a file's data & permissions live in an **inode** (inspect with `ls -li` or `stat`). "
                "A **hard link** (`ln`) is another directory entry pointing to the *exact same inode*. "
                "A **symbolic link** (`ln -s`) is a lightweight pointer to another *path* (and can link directories!).\n\n"
                "**Steps:**\n"
                "1. Run `ls -li data/master.txt` to inspect its inode number.\n"
                "2. Create a hard link `data/hardcopy.txt` to `data/master.txt` (`ln data/master.txt data/hardcopy.txt`) and compare inodes with `ls -li data/`.\n"
                "3. Create a symlink named `current` at `~/sandbox` pointing to `releases/v2` (`ln -s releases/v2 current`).\n\n"
                "**Key commands:** `ls -li`, `stat`, `ln`, `ln -s`, `readlink`"
            ),
            hints=(
                "Hard link: `ln data/master.txt data/hardcopy.txt` (then run `ls -li data` to see identical inode numbers!).",
                "Symbolic link: `ln -s releases/v2 current` (run from `~/sandbox`).",
                "Verify with `ls -l current` and `cat current/version.txt`.",
            ),
            setup=_setup_l03,
            validate=_validate_l03,
        ),
        Lesson(
            id="linux-fds-redirection",
            number=4,
            title="Streams, File Descriptors (0/1/2) & Pipes",
            category="Linux",
            difficulty="Beginner",
            phase="M1·W2",
            summary="Separate stdout (`1`) from stderr (`2`), combine both with `2>&1`, and pipe streams.",
            objectives=(
                "Run `./bin/probe.sh` splitting stdout to `out.log` and stderr to `err.log`",
                "Merge both stdout and stderr into `combined.log`",
                "Count lines in `combined.log` into `line_count.txt`",
            ),
            instructions_md=(
                "### Month 1 • Week 2 — Standard Streams (FD 0, 1, 2)\n"
                "Every Linux process opens three standard file descriptors: **`0` (stdin)**, **`1` (stdout)**, and **`2` (stderr)**. "
                "Redirection controls where each stream flows independently.\n\n"
                "**Steps:**\n"
                "1. Run `./bin/probe.sh` first to see both normal status lines and stderr warnings.\n"
                "2. Split streams: `./bin/probe.sh > out.log 2> err.log`.\n"
                "3. Combine both streams: `./bin/probe.sh > combined.log 2>&1`.\n"
                "4. Count the lines in `combined.log` and save the number (`4`) to `line_count.txt`.\n\n"
                "**Key commands:** `>`, `>>`, `2>`, `2>&1`, `wc -l`"
            ),
            hints=(
                "Split stdout & stderr: `./bin/probe.sh > out.log 2> err.log`.",
                "Combine both into one file: `./bin/probe.sh > combined.log 2>&1`.",
                "Count lines: `wc -l < combined.log > line_count.txt`.",
            ),
            setup=_setup_l04,
            validate=_validate_l04,
        ),
        Lesson(
            id="linux-perms-pipes",
            number=5,
            title="Permissions, Octal Modes (`chmod`) & `grep`",
            category="Linux",
            difficulty="Intermediate",
            phase="M1·W2",
            summary="Master `rwx` (4/2/1) octal permissions (`755`, `600`, `444`) and filter logs with `grep`.",
            objectives=(
                "Make `scripts/deploy.sh` executable (`chmod +x`)",
                "Lock down `config/api.key` to owner-only (`chmod 600`)",
                "Filter only the 3 `ERROR` lines from `logs/access.log` into `logs/errors.txt`",
            ),
            instructions_md=(
                "### Month 1 • Week 2 — Unix Permissions & `grep`\n"
                "Unix permissions are 3 octets (**user / group / other**) where `r=4`, `w=2`, `x=1`: "
                "`755` = executable script (`⚡`), `600` = private key (owner read/write only), `444` = read-only (`🔒`).\n\n"
                "**Steps:**\n"
                "1. Inspect `ls -l scripts config` (notice `locked.conf` is `444` read-only).\n"
                "2. Make `scripts/deploy.sh` executable with `chmod +x scripts/deploy.sh`.\n"
                "3. Secure `config/api.key` with `chmod 600 config/api.key`.\n"
                "4. Filter `ERROR` lines from `logs/access.log` into `logs/errors.txt`.\n\n"
                "**Key commands:** `ls -l`, `chmod +x`, `chmod 600`, `grep \"ERROR\"`"
            ),
            hints=(
                "Grant execute bit: `chmod +x scripts/deploy.sh`.",
                "Protect the secret key: `chmod 600 config/api.key`.",
                "Filter errors: `grep \"ERROR\" logs/access.log > logs/errors.txt`.",
            ),
            setup=_setup_l05,
            validate=_validate_l05,
        ),
        Lesson(
            id="linux-text-pipelines",
            number=6,
            title="Text Pipelines (`cut`, `sort`, `uniq`, `tr`)",
            category="Linux",
            difficulty="Intermediate",
            phase="M1·W3",
            summary="Compose Unix tools with pipes (`|`) to slice CSV logs, count frequencies, and transform text.",
            objectives=(
                "Extract sorted unique IPs (excluding header) from `logs/requests.csv` into `unique_ips.txt`",
                "Find the single busiest IP and write it to `top_ip.txt`",
                "Convert `logs/status_note.txt` to UPPERCASE into `UPPER.txt`",
            ),
            instructions_md=(
                "### Month 1 • Week 3 — Composing Unix Pipelines\n"
                "Real Linux power comes from chaining tiny, sharp tools with `|` (`tail`, `cut`, `sort`, `uniq -c`, `head`, `tr`).\n\n"
                "**Steps:**\n"
                "1. Inspect `cat logs/requests.csv` (column 2 is `ip`).\n"
                "2. Skip line 1 (`tail -n +2`), extract column 2 (`cut -d, -f2`), sort & deduplicate (`sort -u`) into `unique_ips.txt`.\n"
                "3. Count frequency per IP (`sort | uniq -c | sort -nr | head -n 1`) into `top_ip.txt`.\n"
                "4. Convert `logs/status_note.txt` to uppercase into `UPPER.txt` using `tr`.\n\n"
                "**Key commands:** `tail -n +2`, `cut -d, -f2`, `sort`, `uniq -c`, `head -n 1`, `tr`"
            ),
            hints=(
                "Unique IPs: `tail -n +2 logs/requests.csv | cut -d, -f2 | sort -u > unique_ips.txt`.",
                "Top IP: `tail -n +2 logs/requests.csv | cut -d, -f2 | sort | uniq -c | sort -nr | head -n 1 > top_ip.txt`.",
                "Uppercase with `tr`: `tr 'a-z' 'A-Z' < logs/status_note.txt > UPPER.txt`.",
            ),
            setup=_setup_l06,
            validate=_validate_l06,
        ),
        Lesson(
            id="linux-find-xargs",
            number=7,
            title="Mastering `find` & Recursive `grep`",
            category="Linux",
            difficulty="Intermediate",
            phase="M1·W3",
            summary="Locate files by pattern across deep trees, batch-delete safely, and hunt secrets with `grep -rn`.",
            objectives=(
                "Find all `.py` files under `workspace/` and save paths to `python_files.txt`",
                "Find and remove every `.bak` file under `workspace/`",
                "Recursively grep `SECRET_TOKEN` inside `workspace/` into `found_secret.txt`",
            ),
            instructions_md=(
                "### Month 1 • Week 3 — Searching Trees with `find` & `grep -rn`\n"
                "`find` traverses directory hierarchies matching name/type/size predicates and can execute actions on every match.\n\n"
                "**Steps:**\n"
                "1. Find all Python files: `find workspace -name \"*.py\" > python_files.txt`.\n"
                "2. Delete all `.bak` files under `workspace/` using `find ... -delete` (or `-exec rm {} +`).\n"
                "3. Search recursively for `SECRET_TOKEN` across `workspace/` with `grep -rn` and save to `found_secret.txt`.\n\n"
                "**Key commands:** `find`, `-name`, `-type f`, `-delete`, `xargs`, `grep -rn`"
            ),
            hints=(
                "List Python files: `find workspace -type f -name \"*.py\" > python_files.txt`.",
                "Delete `.bak` files: `find workspace -type f -name \"*.bak\" -delete`.",
                "Find the token: `grep -rn \"SECRET_TOKEN\" workspace > found_secret.txt`.",
            ),
            setup=_setup_l07,
            validate=_validate_l07,
        ),
        Lesson(
            id="git-init-commit",
            number=8,
            title="Git Foundations: Init, `.gitignore` & Commit",
            category="Git",
            difficulty="Beginner",
            phase="M1·W4",
            summary="Initialize a Git repo, exclude noisy logs with `.gitignore`, stage files, and make your first commit.",
            objectives=(
                "Enter `repo/` and initialize Git (`git init -b main`)",
                "Create `repo/.gitignore` ignoring `*.log`",
                "Commit `app.py` and `.gitignore` (excluding `debug.log`)",
            ),
            instructions_md=(
                "### Month 1 • Week 4 — Git Object Store & First Commit\n"
                "Git tracks snapshots through three stages: **Working Tree → Staging Area (Index) → Repository (`.git`)**.\n\n"
                "**Steps:**\n"
                "1. Run `cd repo && git init -b main` and inspect `git status`.\n"
                "2. Add `*.log` to `.gitignore` so `debug.log` is never tracked.\n"
                "3. Stage `app.py` and `.gitignore` (`git add ...`) and create your initial commit.\n\n"
                "**Key commands:** `git init -b main`, `git status`, `git add`, `git commit -m`"
            ),
            hints=(
                "Initialize repo: `cd repo && git init -b main`.",
                "Ignore logs: `echo \"*.log\" > .gitignore`.",
                "Stage and commit: `git add app.py .gitignore && git commit -m \"Initial commit\"`.",
            ),
            setup=_setup_l08,
            validate=_validate_l08,
        ),
        # --- MONTH 2 ---
        Lesson(
            id="linux-sed-awk",
            number=9,
            title="Stream Editing with `sed` & `awk`",
            category="Linux",
            difficulty="Intermediate",
            phase="M2·W5",
            summary="Automate config substitution with `sed` and filter/aggregate structured columns with `awk`.",
            objectives=(
                "Replace all `staging` with `production` in `config/service.env` -> `config/prod.env`",
                "Extract item names with price > 50 from `data/sales.txt` -> `expensive.txt`",
                "Compute total sum (`495`) of column 2 in `data/sales.txt` -> `total.txt`",
            ),
            instructions_md=(
                "### Month 2 • Week 5 — `sed` & `awk` Power Tools\n"
                "`sed` transforms text streams line-by-line (`s/old/new/g`), while `awk` splits every line into fields (`$1`, `$2`, ...) "
                "with full filtering and arithmetic.\n\n"
                "**Steps:**\n"
                "1. Inspect `config/service.env` and `data/sales.txt`.\n"
                "2. Generate `config/prod.env` replacing every `staging` with `production` via `sed`.\n"
                "3. Use `awk '$2 > 50 {print $1}'` to write expensive items into `expensive.txt`.\n"
                "4. Use `awk '{sum += $2} END {print sum}'` to write the sum (`495`) into `total.txt`.\n\n"
                "**Key commands:** `sed 's/a/b/g'`, `awk '$2 > 50 {print $1}'`, `awk '{s+=$2} END {print s}'`"
            ),
            hints=(
                "Config transform: `sed 's/staging/production/g' config/service.env > config/prod.env`.",
                "Filter items > 50: `awk '$2 > 50 {print $1}' data/sales.txt > expensive.txt`.",
                "Sum column 2: `awk '{sum += $2} END {print sum}' data/sales.txt > total.txt`.",
            ),
            setup=_setup_l09,
            validate=_validate_l09,
        ),
        Lesson(
            id="linux-bash-scripting",
            number=10,
            title="Safe Bash Scripting, Exit Codes & Loops",
            category="Linux",
            difficulty="Intermediate",
            phase="M2·W5",
            summary="Write production-safe Bash scripts with `#!/usr/bin/env bash`, `set -euo pipefail`, and `for` loops.",
            objectives=(
                "Create `scripts/count_lines.sh` with `#!/usr/bin/env bash` and `set -euo pipefail`",
                "Make `scripts/count_lines.sh` executable (`chmod +x`)",
                "Run it to loop over `incoming/*.txt` and generate `report.txt`",
            ),
            instructions_md=(
                "### Month 2 • Week 5 — Production-Safe Bash Scripts\n"
                "Good shell scripts always start with a portable shebang (`#!/usr/bin/env bash`), strict error flags "
                "(`set -euo pipefail`), and double-quoted variables (`\"$f\"`).\n\n"
                "**Steps:**\n"
                "1. Write `scripts/count_lines.sh` that loops over `incoming/*.txt` and outputs each filename + line count to `report.txt`.\n"
                "2. Make it executable with `chmod +x scripts/count_lines.sh`.\n"
                "3. Execute `./scripts/count_lines.sh` and inspect `cat report.txt`.\n\n"
                "**Key commands:** `cat <<'EOF' > script.sh`, `set -euo pipefail`, `for f in ...; do ... done`, `chmod +x`"
            ),
            hints=(
                "Write the script using a quoted heredoc so `$f` isn't expanded early: `cat <<'EOF' > scripts/count_lines.sh`.",
                "Inside the loop: `for f in incoming/*.txt; do echo \"$(basename \"$f\"): $(wc -l < \"$f\")\"; done > report.txt`.",
                "Run: `chmod +x scripts/count_lines.sh && ./scripts/count_lines.sh`.",
            ),
            setup=_setup_l10,
            validate=_validate_l10,
        ),
        Lesson(
            id="linux-env-config",
            number=11,
            title="Environment Variables, `$PATH` & `source`",
            category="Linux",
            difficulty="Intermediate",
            phase="M2·W6",
            summary="Understand how child processes inherit `export`ed variables and how Linux resolves commands via `$PATH`.",
            objectives=(
                "Create `profile.env` exporting `APP_ENV=production` and `APP_PORT=8443`",
                "Source `profile.env` and run `./app/check_env.sh > env_output.txt`",
                "Run `hello-tool` from `mybin/` by prepending `mybin` to `$PATH` -> `tool_out.txt`",
            ),
            instructions_md=(
                "### Month 2 • Week 6 — Shell Environment & `$PATH`\n"
                "Plain shell variables stay local; only **`export`**ed variables pass to child processes. "
                "When you type a command name without `/`, Linux searches each colon-separated directory in **`$PATH`**.\n\n"
                "**Steps:**\n"
                "1. Create `profile.env` containing `export APP_ENV=production` and `export APP_PORT=8443`.\n"
                "2. Load it in a command with `source profile.env && ./app/check_env.sh > env_output.txt`.\n"
                "3. Prepend `$PWD/mybin` to `PATH` and run `hello-tool > tool_out.txt`.\n\n"
                "**Key commands:** `export`, `source`, `env`, `PATH=\"$PWD/mybin:$PATH\"`"
            ),
            hints=(
                "Create env file: `printf 'export APP_ENV=production\\nexport APP_PORT=8443\\n' > profile.env`.",
                "Source and run in one command (since each sandbox command is a fresh subshell): `source profile.env && ./app/check_env.sh > env_output.txt`.",
                "Test custom `$PATH`: `PATH=\"$PWD/mybin:$PATH\" hello-tool > tool_out.txt`.",
            ),
            setup=_setup_l11,
            validate=_validate_l11,
        ),
        Lesson(
            id="linux-archives-disk",
            number=12,
            title="Archives (`tar`, `gzip`) & Unified `diff`",
            category="Linux",
            difficulty="Intermediate",
            phase="M2·W6",
            summary="Create, inspect, and extract `.tar.gz` archives and generate patch files with `diff -u`.",
            objectives=(
                "Compress `release/` into `backup.tar.gz` (`tar -czf`)",
                "Extract `backup.tar.gz` into `restored/` (`tar -xzf ... -C restored`)",
                "Generate unified diff between `v1.conf` and `v2.conf` into `changes.patch`",
            ),
            instructions_md=(
                "### Month 2 • Week 6 — Archiving (`tar`) & Comparing (`diff -u`)\n"
                "`tar` bundles directories into one stream while `-z` compresses via `gzip`: "
                "**`-c`** create, **`-x`** extract, **`-t`** list, **`-z`** gzip, **`-f`** filename.\n\n"
                "**Steps:**\n"
                "1. Pack `release/`: `tar -czf backup.tar.gz release` (and inspect with `tar -tzf backup.tar.gz`).\n"
                "2. Extract into a new folder: `mkdir -p restored && tar -xzf backup.tar.gz -C restored`.\n"
                "3. Compare configs: `diff -u v1.conf v2.conf > changes.patch` (note: `diff` returns exit code `1` when differences exist!).\n\n"
                "**Key commands:** `tar -czf`, `tar -tzf`, `tar -xzf`, `du -sh`, `diff -u`"
            ),
            hints=(
                "Create archive: `tar -czf backup.tar.gz release`.",
                "Extract into `restored/`: `mkdir -p restored && tar -xzf backup.tar.gz -C restored`.",
                "Generate patch: `diff -u v1.conf v2.conf > changes.patch`.",
            ),
            setup=_setup_l12,
            validate=_validate_l12,
        ),
        Lesson(
            id="git-branching",
            number=13,
            title="Git Branching & Feature Workflow",
            category="Git",
            difficulty="Intermediate",
            phase="M2·W7",
            summary="Isolate work on a dedicated `feature/login` branch and commit cleanly ahead of `main`.",
            objectives=(
                "Create and switch to branch `feature/login`",
                "Create or modify a file and commit it on `feature/login`",
                "Leave a clean working tree",
            ),
            instructions_md=(
                "### Month 2 • Week 7 — Branch-Based Development\n"
                "A Git branch is simply a movable pointer to a commit. Never experiment directly on `main`.\n\n"
                "**Steps:**\n"
                "1. Run `git switch -c feature/login` and watch the Powerline bar update to `feature/login`.\n"
                "2. Create `login.py` (or edit `auth.py`), stage it, and commit it.\n"
                "3. Confirm `git status` is clean and `git log --oneline` shows your commit ahead of `main`.\n\n"
                "**Key commands:** `git switch -c`, `git branch`, `git add`, `git commit -m`"
            ),
            hints=(
                "Create and switch branch: `git switch -c feature/login`.",
                "Add a module: `echo \"def login(): return True\" > login.py`.",
                "Commit cleanly: `git add login.py && git commit -m \"Add login module\"`.",
            ),
            setup=_setup_l13,
            validate=_validate_l13,
        ),
        Lesson(
            id="git-stash-undo",
            number=14,
            title="Safe Git Undo (`restore` vs `revert`)",
            category="Git",
            difficulty="Intermediate",
            phase="M2·W7",
            summary="Know when to discard working edits (`git restore`) vs safely undo shared commits (`git revert`).",
            objectives=(
                "Discard uncommitted garbage edits in `scratch.txt` with `git restore`",
                "Safely undo the buggy `HEAD` commit with `git revert --no-edit HEAD`",
                "Verify `calc.py` is fixed and working tree is clean",
            ),
            instructions_md=(
                "### Month 2 • Week 7 — Undoing Changes Without Breaking History\n"
                "- **`git restore <file>`** discards *uncommitted* working-tree edits.\n"
                "- **`git revert <commit>`** creates a *new* commit that cleanly reverses a bad commit without rewriting history.\n\n"
                "**Steps:**\n"
                "1. Inspect `git status`, `git diff`, and `git log --oneline`.\n"
                "2. Discard the unwanted edits in `scratch.txt` with `git restore scratch.txt`.\n"
                "3. Reverse the broken math commit safely with `git revert --no-edit HEAD`.\n\n"
                "**Key commands:** `git status`, `git diff`, `git restore`, `git revert --no-edit HEAD`"
            ),
            hints=(
                "Run `git log --oneline` and `cat calc.py` to spot the broken commit.",
                "Clean working tree first: `git restore scratch.txt`.",
                "Revert `HEAD` non-interactively: `git revert --no-edit HEAD`.",
            ),
            setup=_setup_l14,
            validate=_validate_l14,
        ),
        Lesson(
            id="git-merge-conflict",
            number=15,
            title="Resolving a Real Git Merge Conflict",
            category="Git",
            difficulty="Advanced",
            phase="M2·W8",
            summary="Inspect conflict markers in `config.py`, resolve cleanly, and record the merge commit.",
            objectives=(
                "Inspect `config.py` conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`)",
                "Rewrite `config.py` cleanly without conflict markers",
                "Stage `config.py` and complete the merge commit",
            ),
            instructions_md=(
                "### Month 2 • Week 8 — Real Merge Conflict Resolution\n"
                "Merging `feature/staging` into `main` hit conflicting edits in `config.py` (`[CONFLICT]`).\n\n"
                "**Steps:**\n"
                "1. Run `git status` and `cat config.py` to view both versions.\n"
                "2. Write the clean resolved `config.py` with a valid `PORT = ...` and zero conflict markers.\n"
                "3. Run `git add config.py && git commit -m \"Resolve config conflict\"`.\n\n"
                "**Key commands:** `git status`, `cat config.py`, `printf`, `git add`, `git commit`"
            ),
            hints=(
                "View the conflict markers: `cat config.py`.",
                "Write resolved config: `printf \"# Service configuration\\nPORT = 8080\\nDEBUG = False\\n\" > config.py`.",
                "Complete the merge: `git add config.py && git commit -m \"Resolve config conflict\"`.",
            ),
            setup=_setup_l15,
            validate=_validate_l15,
        ),
        # --- MONTH 3 ---
        Lesson(
            id="linux-systemd-cron",
            number=16,
            title="Linux Admin: `systemd` Units, `cron` & SSH Config",
            category="Linux",
            difficulty="Advanced",
            phase="M3·W9",
            summary="Author real-world Linux service units, cron schedules, and hardened SSH host configs.",
            objectives=(
                "Author a valid systemd unit in `ops/backup.service` (`[Unit]`, `[Service]`, `[Install]`)",
                "Write a daily 02:30 cron schedule in `ops/backup.cron` (`30 2 * * * ...`)",
                "Create `ops/ssh_config` defining `Host prod-web` and secure it with `chmod 600`",
            ),
            instructions_md=(
                "### Month 3 • Week 9 — Services, Scheduling & Remote Access\n"
                "Production Linux servers rely on three declarative config formats:\n"
                "- **systemd `.service` units** (`/etc/systemd/system/`): `[Unit]`, `[Service]` (`ExecStart=`), `[Install]` (`WantedBy=multi-user.target`).\n"
                "- **crontab**: `MIN HOUR DOM MON DOW COMMAND` (so `30 2 * * *` = daily at 02:30).\n"
                "- **SSH config** (`~/.ssh/config`): `Host`, `HostName`, `User` — SSH refuses to read it unless permissions are `600`!\n\n"
                "**Steps:**\n"
                "1. Create `ops/backup.service` with `[Unit]`, `[Service]` (`ExecStart=...`), and `[Install]` (`WantedBy=multi-user.target`).\n"
                "2. Create `ops/backup.cron` scheduling a daily 02:30 job (`30 2 * * * /usr/local/bin/backup.sh`).\n"
                "3. Create `ops/ssh_config` with `Host prod-web`, `HostName`, and `User`, then run `chmod 600 ops/ssh_config`."
            ),
            hints=(
                "Systemd unit: `printf '[Unit]\\nDescription=Nightly Backup\\n\\n[Service]\\nExecStart=/usr/local/bin/backup.sh\\n\\n[Install]\\nWantedBy=multi-user.target\\n' > ops/backup.service`.",
                "Cron entry: `echo '30 2 * * * /usr/local/bin/backup.sh' > ops/backup.cron`.",
                "SSH config + perms: `printf 'Host prod-web\\n  HostName 203.0.113.10\\n  User deploy\\n' > ops/ssh_config && chmod 600 ops/ssh_config`.",
            ),
            setup=_setup_l16,
            validate=_validate_l16,
        ),
        Lesson(
            id="git-reflog-recovery",
            number=17,
            title="Git `reflog` Disaster Recovery",
            category="Git",
            difficulty="Advanced",
            phase="M3·W10",
            summary="Rescue a 'permanently deleted' commit after an accidental `git reset --hard` using `git reflog`.",
            objectives=(
                "Inspect `git reflog` to find the lost `Add billing feature` commit",
                "Recover `billing.py` onto `HEAD` (`git reset --hard <hash>` or `git cherry-pick <hash>`)",
                "Leave a clean working tree",
            ),
            instructions_md=(
                "### Month 3 • Week 10 — Nothing Committed Is Truly Lost (`reflog`)\n"
                "Someone just ran `git reset --hard HEAD~2` and wiped out `billing.py`! "
                "Luckily, Git records every `HEAD` movement in the **reflog** (`git reflog`).\n\n"
                "**Steps:**\n"
                "1. Run `git log --oneline` (only 1 commit visible!) then run `git reflog`.\n"
                "2. Find the commit hash for `Add billing feature`.\n"
                "3. Restore it onto `main` with `git reset --hard <hash>` (or `git cherry-pick <hash>`).\n"
                "4. Verify `billing.py` is back and `git status` is clean!\n\n"
                "**Key commands:** `git reflog`, `git reset --hard <hash>`, `git cherry-pick <hash>`"
            ),
            hints=(
                "Run `git reflog` to see previous `HEAD@{n}` entries including `Add billing feature`.",
                "Copy the short commit hash (or `HEAD@{2}`) next to `Add billing feature`.",
                "Recover it: `git reset --hard HEAD@{2}` (or `git cherry-pick <hash>`).",
            ),
            setup=_setup_l17,
            validate=_validate_l17,
        ),
        Lesson(
            id="linux-capstone-incident",
            number=18,
            title="Month 3 Capstone: Production Incident & Postmortem",
            category="Linux",
            difficulty="Advanced",
            phase="M3·W12",
            summary="Combine `grep`, `awk`, `chmod`, `tar`, and Git to diagnose a multi-node 500 outage and commit a postmortem.",
            objectives=(
                "Fix permissions on `scripts/heal.sh` (`chmod +x`) and run it (`status/healed.flag`)",
                "Investigate `logs/node*.log` and record offending IP + endpoint in `incident_report.txt`",
                "Archive `logs/` into `evidence.tar.gz`",
                "Commit `incident_report.txt` cleanly to Git",
            ),
            instructions_md=(
                "### Month 3 • Week 12 — Final Capstone Incident Drill\n"
                "A cluster of 3 web nodes (`logs/node1.log`..`node3.log`) is throwing HTTP `500` errors, "
                "and the emergency recovery script `scripts/heal.sh` isn't executable yet!\n\n"
                "**Mission:**\n"
                "1. Make `scripts/heal.sh` executable and run it (`./scripts/heal.sh`) to produce `status/healed.flag`.\n"
                "2. Search `logs/*.log` for `500` errors (`grep \" 500 \" logs/*.log`) to find the offending IP and failing endpoint.\n"
                "3. Write both the offending IP and endpoint into `incident_report.txt`.\n"
                "4. Archive forensic logs: `tar -czf evidence.tar.gz logs`.\n"
                "5. Stage and commit `incident_report.txt` to Git!"
            ),
            hints=(
                "Heal the cluster: `chmod +x scripts/heal.sh && ./scripts/heal.sh`.",
                "Find the culprit: `grep \" 500 \" logs/*.log` -> IP `10.0.4.99` hitting `/api/checkout`. Write `echo 'Root cause: 10.0.4.99 failing on /api/checkout' > incident_report.txt`.",
                "Archive & commit: `tar -czf evidence.tar.gz logs && git add incident_report.txt scripts/heal.sh && git commit -m \"Document checkout 500 incident\"`.",
            ),
            setup=_setup_l18,
            validate=_validate_l18,
        ),
    ]
