# TUI Tutor — Modal Vim-Style Linux & Git Learning Studio

A modern, flagship Terminal User Interface (TUI) application built with **Textual** and **Rich** that teaches real Linux commands and Git workflows inside an isolated sandbox directory, paired with an always-watching AI mentor (**OpenCode CLI** by default, with **Gemini** and **offline coach** fallbacks).

---

## Features

- **Tokyo Night / Catppuccin Mocha Visual Design:** Deep `#1a1b26` canvas, elevated `#1f2335` rounded panes, dynamic active-focus borders (`#7aa2f7` electric blue for Lessons & Shell, `#bb9af7` purple for AI Trainer), emerald `[PASS]` cards, amber `[HINT]` cards, and purple `[AI OBSERVATION]` cards.
- **4-Pane Workspace + Vim Powerline Status Bar:**
  - **Top-Left (`Lessons & Sandbox`):** Tabbed view between the 5-lesson selector + live objective checklist/Markdown instructions and a live-updating **Sandbox File Tree** with icons (`📁`, `🐍`, `📄`, `🔒`, `⚡`) and Git status badges (`[M]`, `[A]`, `[??]`, `[CONFLICT]`).
  - **Bottom-Left (`Sandbox Terminal`):** Real shell execution with colorized `$ command` prompts, green stdout, red stderr, and Up/Down command history.
  - **Top-Right (`AI Trainer`):** Proactive AI observations triggered asynchronously after every command, plus formatted Markdown Q&A bubbles.
  - **Bottom-Right (`Ask Trainer`):** Dedicated chat input for asking questions grounded in your live sandbox files and Git state.
  - **Bottom Powerline Bar:** Mode pills (`NORMAL`, `SHELL`, `CHAT`, `COMMAND`), pending keystrokes (`g`), sandbox relative path (`~/sandbox/projects`), active Git branch (`⎇ feature/login`), animated AI spinner (`⠋ AI analyzing...`), and lesson progress.
- **Zero-Config Portable AI Backends:** Automatically detects:
  1. **OpenCode CLI** (`opencode` in `PATH`) — uses your configured OpenCode default model (or any model via `-m` / `:model`).
  2. **Google Gemini** (`pip install ".[gemini]"` + `GEMINI_API_KEY`).
  3. **Smart Local Offline Coach** — works immediately with zero API keys or external tools!
- **Pure-Python Vim Modal Engine (`core/modal.py`):** Zero Textual imports — 100% deterministic and unit-tested.

---

## Install & Run Anywhere (Linux & macOS)

Requires **Python 3.10+** and **Git**.

### Option 1: One-command installer (recommended after cloning)

```bash
git clone https://github.com/innocentqqq/tui-tutor.git
cd tui-tutor
./install.sh
```

Then run from **any** directory:

```bash
tuitutor            # Launch TUI Tutor
tuitutor --manual   # Read the full User Manual in your terminal
```

For full documentation, see **[MANUAL.md](MANUAL.md)** (or type `:manual` inside the app).

### Option 2: Install with `pipx` or `uv` (globally isolated)

```bash
# With pipx
pipx install .
# Or directly from GitHub:
pipx install git+https://github.com/innocentqqq/tui-tutor.git

# With uv
uv tool install git+https://github.com/innocentqqq/tui-tutor.git
```

### Option 3: Local virtualenv (development)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
tuitutor
```

---

## AI Backend Configuration

TUI Tutor auto-detects your AI backend in order: **OpenCode → Gemini → Offline Coach**.

### OpenCode (Default)

Install [OpenCode](https://opencode.ai) and authenticate normally. TUI Tutor automatically uses your configured OpenCode default model.

```bash
# Launch with your OpenCode default model
tuitutor

# Or pick a fast model explicitly
tuitutor -m opencode/deepseek-v4.1-flash-free

# Switch and remember a model live inside the TUI (saved to ~/.config/tuitutor/config.json)
:model opencode/deepseek-v4.1-flash-free
```

### Google Gemini (Optional)

```bash
pip install ".[gemini]"
export GEMINI_API_KEY="your-gemini-api-key"
tuitutor --backend gemini
```

### Offline Mode (No API / No Network)

```bash
tuitutor --backend offline
```

*(Need plain ASCII icons for legacy terminals? Run `tuitutor --ascii`.)*

---

## Vim Keybindings & Ex Commands

| Mode / Key | Action |
| :--- | :--- |
| `Esc` | Return to **NORMAL** mode from anywhere |
| `j` / `k` | Move lesson selection down / up (NORMAL) |
| `gg` / `G` | Jump to first / last lesson (NORMAL) |
| `Enter` | Load / start selected lesson (NORMAL) |
| `i` or `s` | Switch to **SHELL** mode (focus Sandbox Terminal) |
| `c` | Switch to **CHAT** mode (focus Ask Trainer) |
| `:` | Open **COMMAND** mode bar |
| `Tab` or `t` | Switch between Lessons and Sandbox Tree tabs (NORMAL) |
| `?` | Toggle centered **Help** modal overlay |

**Ex `:Commands`:**
- `:reset` — Reset current lesson sandbox cleanly
- `:hint` — Reveal the next progressive hint
- `:next` / `:prev` — Jump to the next or previous lesson
- `:lesson <n>` — Load lesson `#n` directly (1–5)
- `:ai <smart|all|chat|off>` — Control AI token usage (`smart` default skips read-only `ls`/`pwd`/`cat`, `chat` = Q&A only, `off` = local coach)
- `:model <provider/model>` — Switch AI model live (persisted to `~/.config/tuitutor/config.json`)
- `:manual` *(or `:man`)* — Open the full scrollable User Manual inside the TUI
- `:reset-progress` — Clear all saved lesson progress (`~/.local/share/tuitutor/progress.json`)
- `:tree` — Toggle Sandbox File Tree view
- `:clear` — Clear terminal output log
- `:q` — Quit TUI Tutor

---

## Built-In 3-Month Curriculum (18 Interactive Lessons)

### Month 1 — Linux Filesystem, Shell & Core Git (Weeks 1–4)
1. **[M1·W1] Filesystem Navigation & Dotfiles** *(Linux)* — `pwd`, `ls -la`, hidden dotfiles, `cd`, `mkdir`, redirection.
2. **[M1·W1] Linux Filesystem Hierarchy (FHS) & File Ops** *(Linux)* — `/etc`, `/var/log`, `/usr/local/bin`, `/home`, `cp`, `mv`, `rm`, wildcard globbing.
3. **[M1·W1] Inodes, Hard Links & Symbolic Links** *(Linux)* — `ls -li`, `stat`, hard links (`ln`) vs symlinks (`ln -s`).
4. **[M1·W2] Streams, File Descriptors (`0`/`1`/`2`) & Pipes** *(Linux)* — `>`, `2>`, `2>&1`, stdin/stdout/stderr separation, `wc -l`.
5. **[M1·W2] Permissions, Octal Modes (`chmod`) & `grep`** *(Linux)* — `rwx` (`4/2/1`), `755`, `600`, `444` (`🔒`/`⚡`), `grep`.
6. **[M1·W3] Text Pipelines (`cut`, `sort`, `uniq`, `tr`)** *(Linux)* — multi-stage CSV log slicing, top-IP frequency counting, character translation.
7. **[M1·W3] Mastering `find` & Recursive `grep`** *(Linux)* — `find -name -type -delete`, `xargs`, `grep -rn`.
8. **[M1·W4] Git Foundations: Init, `.gitignore` & Commit** *(Git)* — `.git` object store, ignoring logs, staging, first commit.

### Month 2 — Power Tools, Scripting, Storage & Git Workflows (Weeks 5–8)
9. **[M2·W5] Stream Editing with `sed` & `awk`** *(Linux)* — regex substitutions, column filtering, numeric aggregation.
10. **[M2·W5] Safe Bash Scripting, Exit Codes & Loops** *(Linux)* — `#!/usr/bin/env bash`, `set -euo pipefail`, `for` loops, quoting.
11. **[M2·W6] Environment Variables, `$PATH` & `source`** *(Linux)* — `export`, child process inheritance, custom `$PATH` lookup.
12. **[M2·W6] Archives (`tar`, `gzip`) & Unified `diff`** *(Linux)* — `tar -czf`/`-tzf`/`-xzf`, `du`, `diff -u` patches.
13. **[M2·W7] Git Branching & Feature Workflow** *(Git)* — `git switch -c feature/login`, isolated feature commits.
14. **[M2·W7] Safe Git Undo (`restore` vs `revert`)** *(Git)* — discarding dirty edits vs reversing commits safely.
15. **[M2·W8] Resolving a Real Git Merge Conflict** *(Git)* — conflict markers (`[CONFLICT]`), staging, merge commit.

### Month 3 — Linux Administration, Recovery & Capstone (Weeks 9–12)
16. **[M3·W9] Linux Admin: `systemd` Units, `cron` & SSH Config** *(Linux)* — `.service` units, crontab schedules, `chmod 600` SSH host aliases.
17. **[M3·W10] Git `reflog` Disaster Recovery** *(Git)* — rescuing "lost" commits after `git reset --hard`.
18. **[M3·W12] Month 3 Capstone: Production Incident & Postmortem** *(Linux)* — multi-node log forensics, script healing, tarball evidence, Git postmortem commit.

---

## Sandbox Safety Scope

Commands run inside a dedicated temporary directory (`~/sandbox`) with:
- Isolated `HOME`, `GIT_CEILING_DIRECTORIES`, and sandbox-only `.gitconfig` (host Git config and repositories are never touched).
- Guardrails blocking path traversal (`..` / absolute paths outside `~/sandbox`), privileged commands (`sudo`, `su`, `mkfs`, etc.), and runaway commands (10s timeout).
- Automatic cleanup of all temporary directories on exit.

> **Note:** The sandbox is designed as a safe *local learning guardrail* against accidental typos and host file modification — it is **not** a kernel container or security VM for running untrusted third-party code.

---

## Running Tests

```bash
pytest -v
```

---

## Project Layout

```text
tui_tutor/
├── pyproject.toml      # PEP 621 package metadata & `tuitutor` console script
├── install.sh          # Portable Linux/macOS one-command installer
├── requirements.txt
├── LICENSE             # MIT License
├── README.md
├── __init__.py
├── main.py             # Textual 4-pane TUI application & CLI entry point
├── app.tcss            # Tokyo Night / Catppuccin Mocha stylesheet
├── core/
│   ├── __init__.py
│   ├── modal.py        # Pure-Python Vim state machine (ZERO Textual imports)
│   ├── sandbox.py      # Isolated temp folder execution + state snapshotter
│   ├── lessons.py      # Curriculum dataclass, setup scripts, & validators
│   └── ai_tutor.py     # Async OpenCode / Gemini / offline AI tutor
└── tests/
    ├── test_modal.py   # Pytest unit tests for modal state transitions & keys
    └── test_sandbox.py # Pytest unit tests for command execution & sandbox isolation
```

---

## Author & License

Created and maintained by **Inno** ([@innocentqqq](https://github.com/innocentqqq)).  
Licensed under the [MIT License](LICENSE).
