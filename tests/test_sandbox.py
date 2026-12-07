"""Unit tests for the isolated Sandbox runner, snapshotter, and lesson validators."""

from __future__ import annotations

import os
from pathlib import Path

from core.ai_tutor import (
    AITutor,
    is_context_limit_error,
    is_quota_error,
    is_readonly_inspection_command,
)
from core.lessons import ValidationResult, get_lessons
from core.progress import ProgressData, ProgressStore
from core.sandbox import CommandResult, Sandbox


def test_sandbox_lifecycle_and_cleanup() -> None:
    sb = Sandbox()
    root = sb.root
    assert root.is_dir()
    assert sb.cwd == root
    assert sb.cwd_display == "~/sandbox"

    sb.cleanup()
    assert not root.exists()


def test_command_execution_and_persistent_cd() -> None:
    with Sandbox() as sb:
        r1 = sb.execute("mkdir -p projects/docs && echo 'hello linux' > projects/docs/hi.txt")
        assert r1.return_code == 0
        assert (sb.root / "projects" / "docs" / "hi.txt").is_file()

        r2 = sb.execute("cd projects")
        assert r2.return_code == 0
        assert sb.cwd_display == "~/sandbox/projects"

        r3 = sb.execute("cat docs/hi.txt")
        assert r3.return_code == 0
        assert "hello linux" in r3.stdout

        # Compound cd also persists
        r4 = sb.execute("cd docs && pwd")
        assert r4.return_code == 0
        assert sb.cwd_display == "~/sandbox/projects/docs"

        # cd ~ returns to sandbox root
        r5 = sb.execute("cd ~")
        assert r5.return_code == 0
        assert sb.cwd_display == "~/sandbox"


def test_sandbox_isolation_blocks_escapes_and_privileged_commands() -> None:
    with Sandbox() as sb:
        # Cannot cd above sandbox root
        res_up = sb.execute("cd ..")
        assert res_up.blocked is True
        assert res_up.return_code != 0
        assert sb.cwd == sb.root

        # Cannot cd to host absolute path
        res_abs = sb.execute("cd /etc")
        assert res_abs.blocked is True
        assert sb.cwd == sb.root

        # Cannot read or write host paths outside sandbox
        res_cat = sb.execute("cat /etc/passwd")
        assert res_cat.blocked is True
        assert res_cat.return_code != 0

        res_redir = sb.execute("echo pwned > /tmp/tui_tutor_escape_test.txt")
        assert res_redir.blocked is True
        assert not Path("/tmp/tui_tutor_escape_test.txt").exists()

        # Cannot use forbidden privileged binaries
        res_sudo = sb.execute("sudo ls")
        assert res_sudo.blocked is True

        # /dev/null redirection remains allowed
        res_null = sb.execute("echo ok > /dev/null")
        assert res_null.blocked is False
        assert res_null.return_code == 0


def test_sandbox_timeout_protection() -> None:
    with Sandbox(timeout_seconds=0.3) as sb:
        res = sb.execute("sleep 2")
        assert res.timed_out is True
        assert res.return_code == 124


def test_snapshot_detects_permissions_and_git_badges() -> None:
    with Sandbox() as sb:
        # Prepare files with distinct metadata
        py_file = sb.root / "script.py"
        py_file.write_text("print('hi')\n", encoding="utf-8")

        exec_file = sb.root / "run.sh"
        exec_file.write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
        os.chmod(exec_file, 0o755)

        ro_file = sb.root / "secret.conf"
        ro_file.write_text("KEY=1\n", encoding="utf-8")
        os.chmod(ro_file, 0o444)

        assert sb.execute("git init -b main").return_code == 0
        assert sb.execute("git add script.py").return_code == 0

        snap = sb.snapshot()
        assert snap.git_branch == "main"
        assert snap.git_status_map.get("script.py") == "A"
        assert snap.git_status_map.get("run.sh") == "??"

        nodes = {child.name: child for child in snap.tree.children}
        assert nodes["run.sh"].is_executable is True
        assert nodes["secret.conf"].is_readonly is True
        assert nodes["script.py"].git_status == "A"

        # Commit and modify to verify [M] badge
        assert sb.execute('git commit -m "init"').return_code == 0
        assert sb.execute("echo '# changed' >> script.py").return_code == 0
        snap2 = sb.snapshot()
        assert snap2.git_status_map.get("script.py") == "M"


def test_all_eighteen_lessons_setup_and_pass_validation() -> None:
    """Verify every lesson in the 3-month (18-lesson) curriculum sets up and validates cleanly."""
    lessons = get_lessons()
    assert len(lessons) == 18
    assert [l.number for l in lessons] == list(range(1, 19))
    assert len({l.id for l in lessons}) == 18

    solutions: dict[str, str] = {
        "linux-nav": "cd projects && mkdir docs && echo 'learning linux' > docs/notes.txt",
        "linux-fhs-ops": (
            "cp fs/etc/app.conf fs/etc/app.conf.bak "
            "&& mv fs/home/draft.txt fs/home/report.txt "
            "&& rm fs/var/log/*.tmp"
        ),
        "linux-links-inodes": "ln data/master.txt data/hardcopy.txt && ln -s releases/v2 current",
        "linux-fds-redirection": (
            "./bin/probe.sh > out.log 2> err.log "
            "&& ./bin/probe.sh > combined.log 2>&1 "
            "&& wc -l < combined.log > line_count.txt"
        ),
        "linux-perms-pipes": (
            "chmod +x scripts/deploy.sh "
            "&& chmod 600 config/api.key "
            '&& grep "ERROR" logs/access.log > logs/errors.txt'
        ),
        "linux-text-pipelines": (
            "tail -n +2 logs/requests.csv | cut -d, -f2 | sort -u > unique_ips.txt "
            "&& tail -n +2 logs/requests.csv | cut -d, -f2 | sort | uniq -c | sort -nr | head -n 1 > top_ip.txt "
            "&& tr 'a-z' 'A-Z' < logs/status_note.txt > UPPER.txt"
        ),
        "linux-find-xargs": (
            'find workspace -type f -name "*.py" > python_files.txt '
            '&& find workspace -type f -name "*.bak" -delete '
            '&& grep -rn "SECRET_TOKEN" workspace > found_secret.txt'
        ),
        "git-init-commit": (
            'cd repo && git init -b main && echo "*.log" > .gitignore '
            '&& git add app.py .gitignore && git commit -m "Initial commit"'
        ),
        "linux-sed-awk": (
            "sed 's/staging/production/g' config/service.env > config/prod.env "
            "&& awk '$2 > 50 {print $1}' data/sales.txt > expensive.txt "
            "&& awk '{sum += $2} END {print sum}' data/sales.txt > total.txt"
        ),
        "linux-bash-scripting": (
            "cat <<'EOF' > scripts/count_lines.sh\n"
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            'for f in incoming/*.txt; do echo "$(basename "$f"): $(wc -l < "$f")"; done > report.txt\n'
            "EOF\n"
            "chmod +x scripts/count_lines.sh && ./scripts/count_lines.sh"
        ),
        "linux-env-config": (
            "printf 'export APP_ENV=production\\nexport APP_PORT=8443\\n' > profile.env "
            "&& source profile.env && ./app/check_env.sh > env_output.txt "
            '&& PATH="$PWD/mybin:$PATH" hello-tool > tool_out.txt'
        ),
        "linux-archives-disk": (
            "tar -czf backup.tar.gz release "
            "&& mkdir -p restored && tar -xzf backup.tar.gz -C restored "
            "&& (diff -u v1.conf v2.conf > changes.patch || true)"
        ),
        "git-branching": (
            'git switch -c feature/login && echo "def login(): return True" > login.py '
            '&& git add login.py && git commit -m "Add login"'
        ),
        "git-stash-undo": "git restore scratch.txt && git revert --no-edit HEAD",
        "git-merge-conflict": (
            'printf "# Service configuration\\nPORT = 8080\\nDEBUG = False\\n" > config.py '
            '&& git add config.py && git commit -m "Resolve config conflict"'
        ),
        "linux-systemd-cron": (
            "printf '[Unit]\\nDescription=Backup\\n\\n[Service]\\nExecStart=/usr/local/bin/backup.sh\\n\\n[Install]\\nWantedBy=multi-user.target\\n' > ops/backup.service "
            "&& echo '30 2 * * * /usr/local/bin/backup.sh' > ops/backup.cron "
            "&& printf 'Host prod-web\\n  HostName 203.0.113.10\\n  User deploy\\n' > ops/ssh_config "
            "&& chmod 600 ops/ssh_config"
        ),
        "git-reflog-recovery": "git reset --hard HEAD@{2}",
        "linux-capstone-incident": (
            "chmod +x scripts/heal.sh && ./scripts/heal.sh "
            "&& echo 'Root cause: 10.0.4.99 failing on /api/checkout' > incident_report.txt "
            "&& tar -czf evidence.tar.gz logs "
            '&& git add incident_report.txt scripts/heal.sh && git commit -m "Document incident"'
        ),
    }

    with Sandbox() as sb:
        for lesson in lessons:
            lesson.setup(sb)
            assert not lesson.validate(sb).passed, f"{lesson.id} passed before solving!"
            if lesson.id == "git-merge-conflict":
                assert sb.snapshot().git_status_map.get("config.py") == "CONFLICT"

            res = sb.execute(solutions[lesson.id])
            assert res.return_code == 0, f"{lesson.id} command failed: {res.stderr}"

            val = lesson.validate(sb)
            assert val.passed, f"{lesson.id} failed validation: {val.checks}"

            if lesson.id == "git-branching":
                assert sb.snapshot().git_branch == "feature/login"


def test_progress_store_save_load_corrupt_and_reset(tmp_path: Path) -> None:
    store = ProgressStore(path=tmp_path / "progress.json")

    # Missing file returns clean empty progress
    initial = store.load()
    assert initial.completed_lessons == set()
    assert initial.last_lesson_id is None

    # Save and reload
    store.save(
        ProgressData(
            completed_lessons={"linux-nav", "git-branching"},
            last_lesson_id="git-branching",
        )
    )
    loaded = store.load()
    assert loaded.completed_lessons == {"linux-nav", "git-branching"}
    assert loaded.last_lesson_id == "git-branching"
    assert loaded.updated_at is not None

    # Reset clears disk state
    store.reset()
    cleared = store.load()
    assert cleared.completed_lessons == set()
    assert cleared.last_lesson_id is None

    # Corrupt JSON degrades safely instead of raising
    store.path.write_text("{not valid json!!!", encoding="utf-8")
    recovered = store.load()
    assert recovered.completed_lessons == set()
    assert recovered.last_lesson_id is None


def test_ai_token_saving_and_quota_circuit_breaker() -> None:
    # Read-only inspection commands are skipped in smart mode
    assert is_readonly_inspection_command("ls -la") is True
    assert is_readonly_inspection_command("pwd") is True
    assert is_readonly_inspection_command("git status") is True
    assert is_readonly_inspection_command("git log --oneline") is True
    assert is_readonly_inspection_command("git branch -a") is True

    # Mutating commands or redirections are observed
    assert is_readonly_inspection_command("mkdir docs") is False
    assert is_readonly_inspection_command("echo hi > notes.txt") is False
    assert is_readonly_inspection_command("git branch feature/login") is False
    assert is_readonly_inspection_command("cd projects && mkdir docs") is False

    # Quota & context-limit error detectors
    assert is_quota_error("HTTP 429 Too Many Requests: rate limit exceeded") is True
    assert is_quota_error("Insufficient credits for model") is True
    assert is_quota_error("Network timeout") is False
    assert is_context_limit_error("maximum context length exceeded") is True

    tutor = AITutor(backend="offline", observe_mode="smart")
    try:
        empty_val = ValidationResult(passed=False, checks=[])
        ls_ok = CommandResult("ls -la", "file.txt\n", "", 0, "~/sandbox")
        ls_err = CommandResult("ls nope", "", "No such file", 2, "~/sandbox")
        mkdir_ok = CommandResult("mkdir docs", "", "", 0, "~/sandbox")

        # smart mode skips `ls -la` (0 tokens) but observes errors and mutations
        assert tutor.should_auto_observe(ls_ok, empty_val, 0) is False
        assert tutor.should_auto_observe(ls_err, empty_val, 0) is True
        assert tutor.should_auto_observe(mkdir_ok, empty_val, 0) is True

        # chat & off modes never auto-observe
        tutor.set_observe_mode("chat")
        assert tutor.should_auto_observe(ls_err, empty_val, 0) is False
        tutor.set_observe_mode("all")
        assert tutor.should_auto_observe(ls_ok, empty_val, 0) is True

        # Quota circuit breaker trips on 429 and resets on model switch
        msg = tutor._handle_provider_exception(RuntimeError("429 quota exceeded"), "fallback")
        assert tutor.quota_exhausted is True
        assert "local offline coach" in msg
        tutor.set_model("opencode/deepseek-v4.1-flash-free")
        assert tutor.quota_exhausted is False
    finally:
        tutor.cleanup()
