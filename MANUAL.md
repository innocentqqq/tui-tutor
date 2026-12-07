# TUI Tutor — Complete User Manual

Welcome to **TUI Tutor**, a Vim-style interactive Terminal User Interface for mastering **Linux commands, filesystem internals, shell scripting, and Git** inside a real, isolated sandbox with an AI mentor.

---

## 1. Workspace Layout

When you launch `tuitutor`, the terminal splits into **4 panes** plus a **Vim Powerline Status Bar**:

```text
┌─ 📖 Lessons & Sandbox ─────────────┐ ┌─ ✦ AI Trainer ────────────────────┐
│ [Lessons]  [Sandbox Tree]          │ │ [AI OBSERVATION]                  │
│ ▸ ✓ 01. [M1·W1] Filesystem Nav     │ │ Purple cards with proactive tips  │
│   ○ 02. [M1·W1] Linux FHS & Ops    │ │ when commands fail or progress    │
│   ... (18 lessons, scrollable)     │ │                                   │
│ ┌─ LINUX M1·W1 Lesson 1 ─────────┐ │ │ [YOU]  Your questions             │
│ │ ✓ [PASS] Create projects/docs  │ │ │ [AI TRAINER] Contextual answers   │
│ │ ○ [TODO] Write notes.txt       │ │ │                                   │
│ └────────────────────────────────┘ │ └───────────────────────────────────┘
│ Instructions & key commands...     │ ┌─ 💬 Ask Trainer ──────────────────┐
├─ ⌘ Sandbox Terminal ───────────────┤ │ ❯ Ask the AI Trainer anything...  │
│ ~/sandbox $ ls -la projects        │ └───────────────────────────────────┘
│ total 12  .secret_note  app.py     │
│ $ _                                │
└────────────────────────────────────┘
[ NORMAL ]            📁 ~/sandbox  ⎇ main            Lesson 1/18 (0✓) • ? Help
```

- **Top-Left (`Lessons & Sandbox`)**: Switch between the **Lessons** tab (scrollable 18-lesson selector + live objective checklist + instructions) and the **Sandbox Tree** tab (live-updating filesystem tree with icons and Git badges).
- **Bottom-Left (`Sandbox Terminal`)**: Runs real Linux & Git commands inside a safe temporary `~/sandbox` directory. Supports `↑`/`↓` command history.
- **Top-Right (`AI Trainer`)**: Displays proactive `[AI OBSERVATION]` cards, `[PASS]` completion banners, `[HINT]` cards, and Q&A bubbles.
- **Bottom-Right (`Ask Trainer`)**: Chat input to ask the AI mentor questions grounded in your current lesson, directory, files, and Git state.
- **Bottom Powerline Bar**: Shows your active Vim mode pill, pending keystrokes (`g`), sandbox relative path, active Git branch (`⎇ feature/login`), animated AI spinner (`⠋ AI analyzing...`), and overall progress (`Lesson 1/18 (3✓)`).

---

## 2. Launching `tuitutor` & CLI Options

Run from **any directory**:

```bash
tuitutor                                      # Launch normally
tuitutor --manual                             # Open this manual in your terminal
tuitutor -m opencode/deepseek-v4.1-flash-free # Use a specific OpenCode model
tuitutor -m default                           # Use ~/.config/opencode/opencode.json default
tuitutor --ai-mode chat                       # Manual AI Q&A only (0 automatic tokens)
tuitutor --ai-mode off                        # Built-in offline coach only (no API calls)
tuitutor --backend gemini                     # Use Google Gemini SDK (needs GEMINI_API_KEY)
tuitutor --backend offline                    # Force offline mode
tuitutor --ascii                              # Plain ASCII icons for basic terminals
tuitutor --version                            # Show version
```

---

## 3. Vim Modes & Keybindings

TUI Tutor uses **4 Vim-inspired modes**. The active pane border and bottom-left Powerline badge always show which mode you are in:

| Mode Badge | Color | What You Do Here |
| :--- | :--- | :--- |
| **`NORMAL`** | Electric Blue | Browse lessons, toggle Sandbox Tree, open Help/Manual, switch modes |
| **`SHELL`** | Emerald Green | Type and execute Linux & Git commands in the Sandbox Terminal |
| **`CHAT`** | Purple | Ask the AI Trainer questions in the Ask Trainer box |
| **`COMMAND`** | Amber | Run Vim-style Ex commands (`:hint`, `:next`, `:ai`, `:model`, `:q`) |

### `NORMAL` Mode Keys

| Key | Action |
| :--- | :--- |
| `Esc` | Return to **NORMAL** mode from *anywhere* (or close Help / Manual) |
| `j` / `k` *(or `↓` / `↑`)* | Move lesson highlight down / up |
| `gg` / `G` | Jump to Lesson 1 / Lesson 18 |
| `Enter` | Load and start the highlighted lesson |
| `i` or `s` | Switch to **SHELL** mode (focus Sandbox Terminal input) |
| `c` | Switch to **CHAT** mode (focus Ask Trainer input) |
| `:` | Open **COMMAND** mode bar at the bottom |
| `Tab` or `t` | Switch between **Lessons** and **Sandbox Tree** tabs |
| `?` | Toggle quick **Help** keybindings overlay |

### `SHELL` Mode Keys

| Key | Action |
| :--- | :--- |
| `Enter` | Execute command inside `~/sandbox` |
| `↑` / `↓` | Recall previous / next command from history |
| `Esc` | Return to **NORMAL** mode |

### `CHAT` Mode Keys

| Key | Action |
| :--- | :--- |
| `Enter` | Send your question to the AI Trainer |
| `Esc` | Return to **NORMAL** mode |

*(Mouse clicks also work: clicking any lesson row loads it, and clicking an input box automatically switches into `SHELL` or `CHAT` mode.)*

---

## 4. Complete Ex `:Commands` Reference

Press `:` in **NORMAL** mode to open the amber command bar:

| Command | Alias | Description |
| :--- | :--- | :--- |
| `:hint` | — | Reveal the next progressive hint card (3 hints per lesson) |
| `:reset` | `:r` | Wipe and re-initialize the current lesson's sandbox cleanly |
| `:next` | `:n` | Load the next lesson |
| `:prev` | `:p` | Load the previous lesson |
| `:lesson <1-18>` | `:l <n>` | Jump directly to any lesson by number |
| `:tree` | — | Toggle between the Lessons tab and Sandbox File Tree tab |
| `:clear` | — | Clear the Sandbox Terminal log |
| `:ai <mode>` | — | Set AI observation mode: `smart`, `all`, `chat`, or `off` (saved) |
| `:model <spec>` | — | Switch OpenCode/Gemini model live (e.g. `:model default`, saved) |
| `:manual` | `:man` | Open this full User Manual inside the TUI |
| `:help` | `:h` | Open the quick keybindings overlay |
| `:reset-progress` | `:resetprogress` | Clear all saved completed lessons and restart from Lesson 1 |
| `:q` | `:quit` | Quit TUI Tutor and delete temporary sandbox directories |

---

## 5. Sandbox File Tree Icons & Git Badges

Press `Esc` then `Tab` (or `t`) to inspect your live sandbox filesystem:

| Icon | Meaning |
| :--- | :--- |
| `📁` | Directory |
| `🐍` | Python source file (`.py`) |
| `⚡` | Executable file (`+x` permission bit set) |
| `🔒` | Read-only file (owner write bit removed, e.g. `chmod 444`) |
| `📄` | Standard text / config / log file |

| Git Badge | Meaning |
| :--- | :--- |
| `[??]` | Untracked file (not yet added to Git) |
| `[A]` | Newly staged file (`git add`) |
| `[M]` | Modified file |
| `[D]` | Deleted file |
| `[R]` | Renamed file |
| `[CONFLICT]` | Active Git merge conflict (contains `<<<<<<<` markers) |

---

## 6. AI Trainer, Token Saving & Quota Protection

TUI Tutor auto-detects your AI backend in priority order:
1. **OpenCode CLI** (default if `opencode` is in your `PATH`)
2. **Google Gemini** (`--backend gemini` with `GEMINI_API_KEY` and `google-genai`)
3. **Local Offline Coach** (always available with zero API calls)

### Saving Tokens with `:ai <mode>`

| Mode | Behavior | Token Usage |
| :--- | :--- | :--- |
| `:ai smart` *(default)* | Auto-observes errors, sandbox blocks, mutating commands, and newly passed checks. **Skips** read-only exploration (`ls`, `pwd`, `cat`, `cd`, `git status`, `git log`, `git diff`). | Low |
| `:ai chat` | **Never** auto-observes commands. AI only runs when you explicitly ask a question in `c` CHAT mode. | Minimal |
| `:ai all` | Observes every single shell command. | High |
| `:ai off` | Uses the built-in local offline coach everywhere. | Zero |

### What Happens If OpenCode Runs Out of Tokens?
- **Automatic Session Rolling:** Every 8 turns (or on context-length overflow), TUI Tutor starts a fresh OpenCode session so context tokens never snowball.
- **Quota Circuit Breaker:** If OpenCode returns a `429` / rate-limit / credit error, TUI Tutor **automatically pauses live calls** and switches smoothly to the local offline coach so you never get stuck or spammed with errors.
- To resume with another model, run `:model <provider/model>` (for example, `:model opencode/deepseek-v4.1-flash-free` or `:model default`).

---

## 7. Sandbox Isolation & Safety

Every lesson runs inside a fresh temporary directory (`~/sandbox`):
- Your real `$HOME`, host `~/.gitconfig`, and host Git repositories are isolated via `HOME`, `GIT_CEILING_DIRECTORIES`, and a sandbox-only `gitconfig`.
- Path traversal outside `~/sandbox` (`cd ..`, `cd /etc`, `cat /etc/passwd`, `> /tmp/...`) and privileged system commands (`sudo`, `su`, `mkfs`, `shutdown`, etc.) are blocked with an amber warning.
- Commands time out automatically after **10 seconds** so accidental infinite loops never freeze the UI.
- When you quit (`:q`), the temporary sandbox directory is deleted automatically.

---

## 8. Saved Progress & Configuration Files

TUI Tutor stores state outside the repository following XDG standards:
- **Lesson progress:** `~/.local/share/tuitutor/progress.json`
  - Automatically saves every completed lesson (`✓`) and resumes at your last active lesson on launch.
  - Clear anytime with `:reset-progress`.
- **AI preferences:** `~/.config/tuitutor/config.json`
  - Saves your preferred `:model` and `:ai` observation mode across sessions.

---

## 9. The 3-Month (18-Lesson) Linux & Git Roadmap

Work through **1–2 lessons per week** alongside daily terminal practice:

### Month 1 — Filesystem, Streams, Permissions & Core Git (Weeks 1–4)
| # | Phase | Lesson | Core Skills |
| :-: | :---: | :--- | :--- |
| 01 | `M1·W1` | Filesystem Navigation & Dotfiles | `pwd`, `ls -la`, `cd`, `mkdir`, `>` |
| 02 | `M1·W1` | Linux Filesystem Hierarchy (FHS) & File Ops | `/etc`, `/var/log`, `cp`, `mv`, `rm`, `*.tmp` globs |
| 03 | `M1·W1` | Inodes, Hard Links & Symbolic Links | `ls -li`, `stat`, `ln` vs `ln -s` |
| 04 | `M1·W2` | Streams, File Descriptors (`0`/`1`/`2`) & Pipes | `>`, `2>`, `2>&1`, `wc -l` |
| 05 | `M1·W2` | Permissions, Octal Modes & `grep` | `chmod +x`, `chmod 600`, `444` (`🔒`), `grep` |
| 06 | `M1·W3` | Text Pipelines (`cut`, `sort`, `uniq`, `tr`) | Multi-stage CSV log analytics |
| 07 | `M1·W3` | Mastering `find` & Recursive `grep` | `find -name -type -delete`, `grep -rn` |
| 08 | `M1·W4` | Git Foundations: Init, `.gitignore` & Commit | `git init`, `.gitignore`, `git add`, `git commit` |

### Month 2 — Text Tools, Scripting, Storage & Git Mastery (Weeks 5–8)
| # | Phase | Lesson | Core Skills |
| :-: | :---: | :--- | :--- |
| 09 | `M2·W5` | Stream Editing with `sed` & `awk` | `sed 's/.../g'`, `awk` filtering & summing |
| 10 | `M2·W5` | Safe Bash Scripting, Exit Codes & Loops | `#!/usr/bin/env bash`, `set -euo pipefail`, `for` |
| 11 | `M2·W6` | Environment Variables, `$PATH` & `source` | `export`, `source`, custom `$PATH` lookup |
| 12 | `M2·W6` | Archives (`tar`, `gzip`) & Unified `diff` | `tar -czf`/`-xzf`, `diff -u` patches |
| 13 | `M2·W7` | Git Branching & Feature Workflow | `git switch -c feature/login`, clean commits |
| 14 | `M2·W7` | Safe Git Undo (`restore` vs `revert`) | `git restore`, `git revert --no-edit HEAD` |
| 15 | `M2·W8` | Resolving a Real Git Merge Conflict | Resolving `<<<<<<<` markers, merge commit |

### Month 3 — Linux Administration, Recovery & Capstone (Weeks 9–12)
| # | Phase | Lesson | Core Skills |
| :-: | :---: | :--- | :--- |
| 16 | `M3·W9` | Linux Admin: `systemd`, `cron` & SSH Config | `.service` units, `30 2 * * *`, `chmod 600` SSH |
| 17 | `M3·W10` | Git `reflog` Disaster Recovery | Rescuing lost commits after `git reset --hard` |
| 18 | `M3·W12` | Month 3 Capstone: Production Incident | Multi-node log forensics, healing, `tar`, Git |

---

## 10. Troubleshooting

- **`tuitutor: command not found`**: Ensure `~/.local/bin` is in your `$PATH` (`export PATH="$HOME/.local/bin:$PATH"`), or re-run `./install.sh`.
- **Icons show as boxes (`□`)**: Launch with `tuitutor --ascii` or set `export TUI_TUTOR_ASCII=1`.
- **AI responses feel slow**: Switch to a faster model with `:model opencode/deepseek-v4.1-flash-free`, or switch to manual Q&A only with `:ai chat`.
- **Want to start a lesson over**: Press `Esc` then type `:reset`.
- **Stuck on a step**: Press `Esc` then type `:hint`, or press `c` and ask the AI Trainer directly!
