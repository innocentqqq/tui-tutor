"""TUI Tutor — Modal Vim-Style Interactive Linux & Git Learning Studio.

Built with Textual, Rich, an isolated command sandbox, and an always-watching
async Gemini AI tutor (`google-genai`).

Run:
    python main.py
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional

from rich.console import Console, Group, RenderableType
from rich.markdown import Markdown as RichMarkdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Input, Markdown, RichLog, Static, TabbedContent, TabPane, Tree

try:
    from .core.ai_tutor import AITutor, TutorMessage
    from .core.lessons import Lesson, ValidationResult, get_lessons
    from .core.modal import ActionType, ExCommand, Mode, ModalAction, VimModalState
    from .core.progress import ProgressData, ProgressStore
    from .core.sandbox import CommandResult, FileNode, Sandbox, SandboxSnapshot
except ImportError:
    from core.ai_tutor import AITutor, TutorMessage
    from core.lessons import Lesson, ValidationResult, get_lessons
    from core.modal import ActionType, ExCommand, Mode, ModalAction, VimModalState
    from core.progress import ProgressData, ProgressStore
    from core.sandbox import CommandResult, FileNode, Sandbox, SandboxSnapshot

__version__ = "0.1.0"


# ---------------------------------------------------------------------------
# Icon Set (Unicode with clean ASCII fallback via TUI_TUTOR_ASCII=1)
# ---------------------------------------------------------------------------

USE_ASCII = os.environ.get("TUI_TUTOR_ASCII", "0") == "1" or "--ascii" in sys.argv

ICONS = (
    {
        "lessons": "[L]",
        "terminal": "[$]",
        "trainer": "[AI]",
        "chat": "[?]",
        "tree": "[T]",
        "dir": "[D]",
        "py": "[PY]",
        "file": "[F]",
        "ro": "[RO]",
        "exec": "[+x]",
        "branch": "git:",
        "check": "[PASS]",
        "todo": "[TODO]",
        "pointer": ">",
        "done": "*",
        "dot": "o",
        "spinner": ("|", "/", "-", "\\"),
    }
    if USE_ASCII
    else {
        "lessons": "📖",
        "terminal": "⌘",
        "trainer": "✦",
        "chat": "💬",
        "tree": "🌲",
        "dir": "📁",
        "py": "🐍",
        "file": "📄",
        "ro": "🔒",
        "exec": "⚡",
        "branch": "⎇",
        "check": "✓",
        "todo": "○",
        "pointer": "▸",
        "done": "✓",
        "dot": "●",
        "spinner": ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"),
    }
)

# Tokyo Night palette constants for Rich renderables
C_BG_DEEP = "#1a1b26"
C_BG_SURFACE = "#1f2335"
C_BG_STATUS = "#16161e"
C_BORDER = "#3b4261"
C_BLUE = "#7aa2f7"
C_PURPLE = "#bb9af7"
C_GREEN = "#9ece6a"
C_AMBER = "#e0af68"
C_RED = "#f7768e"
C_CYAN = "#7dcfff"
C_TEXT = "#c0caf5"
C_MUTED = "#565f89"


# ---------------------------------------------------------------------------
# Rich Renderable Builders (Callout Cards, Bubbles, Badges)
# ---------------------------------------------------------------------------


def make_pass_card(title: str, body_md: str) -> Panel:
    """Render an emerald green [PASS] callout card."""
    return Panel(
        RichMarkdown(body_md),
        title=f"[bold {C_BG_DEEP} on {C_GREEN}] PASS [/] [bold {C_GREEN}]{title}[/]",
        title_align="left",
        border_style=C_GREEN,
        padding=(0, 1),
    )


def make_hint_card(index: int, total: int, body_md: str) -> Panel:
    """Render an amber [HINT] callout card."""
    return Panel(
        RichMarkdown(body_md),
        title=f"[bold {C_BG_DEEP} on {C_AMBER}] HINT {index}/{total} [/]",
        title_align="left",
        border_style=C_AMBER,
        padding=(0, 1),
    )


def make_ai_card(message: TutorMessage) -> Panel:
    """Render a purple-bordered AI Observation or AI Trainer response card."""
    badge_label = "AI OBSERVATION" if message.kind == "observation" else "AI TRAINER"
    subtitle = (
        f"[{C_MUTED}]offline coach[/]"
        if message.is_offline_fallback
        else f"[{C_PURPLE}]{message.provider}[/]"
    )
    return Panel(
        RichMarkdown(message.body),
        title=f"[bold {C_BG_DEEP} on {C_PURPLE}] {badge_label} [/]",
        title_align="left",
        subtitle=subtitle,
        subtitle_align="right",
        border_style=C_PURPLE,
        padding=(0, 1),
    )


def make_user_bubble(question: str) -> Panel:
    """Render a styled electric-blue user question bubble."""
    return Panel(
        Text(question, style=C_TEXT),
        title=f"[bold {C_BG_DEEP} on {C_BLUE}] YOU [/]",
        title_align="left",
        border_style=C_BLUE,
        padding=(0, 1),
    )


def make_checks_card(lesson: Lesson, validation: ValidationResult) -> Panel:
    """Render the live per-objective progress checklist card."""
    rows: list[Text] = []
    for item in validation.checks:
        line = Text()
        if item.passed:
            line.append(f" {ICONS['check']} ", style=f"bold {C_GREEN}")
            line.append("[PASS] ", style=f"bold {C_GREEN}")
            line.append(item.label, style=f"{C_GREEN}")
        else:
            line.append(f" {ICONS['todo']} ", style=C_MUTED)
            line.append("[TODO] ", style=f"bold {C_MUTED}")
            line.append(item.label, style=C_TEXT)
        rows.append(line)

    border = C_GREEN if validation.passed else C_BLUE
    cat_color = C_BLUE if lesson.category == "Linux" else C_PURPLE
    progress_color = C_GREEN if validation.passed else C_AMBER
    title = (
        f"[bold {C_BG_DEEP} on {cat_color}] {lesson.category.upper()} [/] "
        f"[bold {C_CYAN}]{lesson.phase}[/] "
        f"[bold {C_TEXT}]Lesson {lesson.number}: {lesson.title}[/]"
    )
    subtitle = (
        f"[bold {progress_color}]{validation.completed_count}/{validation.total_count} checks[/] "
        f"[{C_MUTED}]• {lesson.difficulty}[/]"
    )
    return Panel(
        Group(*rows),
        title=title,
        title_align="left",
        subtitle=subtitle,
        subtitle_align="right",
        border_style=border,
        padding=(0, 1),
    )


def format_tree_node_label(node: FileNode) -> Text:
    """Format a single Tree node with file-type icons and Git status badges."""
    label = Text()
    if node.is_dir:
        icon = ICONS["dir"]
        label.append(f"{icon} ", style=C_BLUE)
        label.append(node.name, style=f"bold {C_BLUE}")
    else:
        if node.is_readonly:
            icon = ICONS["ro"]
            name_style = C_AMBER
        elif node.is_executable:
            icon = ICONS["exec"]
            name_style = f"bold {C_GREEN}"
        elif node.name.endswith(".py"):
            icon = ICONS["py"]
            name_style = C_CYAN
        else:
            icon = ICONS["file"]
            name_style = C_TEXT
        label.append(f"{icon} ")
        label.append(node.name, style=name_style)

    if node.git_status:
        badge_styles: dict[str, str] = {
            "M": f"bold {C_AMBER}",
            "A": f"bold {C_GREEN}",
            "??": f"bold {C_CYAN}",
            "D": f"bold {C_RED}",
            "R": f"bold {C_PURPLE}",
            "CONFLICT": f"bold {C_BG_DEEP} on {C_RED}",
        }
        style = badge_styles.get(node.git_status, f"bold {C_MUTED}")
        label.append(" ")
        label.append(f"[{node.git_status}]", style=style)

    return label


# ---------------------------------------------------------------------------
# Custom Widgets
# ---------------------------------------------------------------------------


class LessonRow(Static):
    """Clickable row inside the compact lesson selector."""

    class Clicked(Message):
        """Fired when a user clicks a lesson row."""

        def __init__(self, index: int) -> None:
            super().__init__()
            self.index = index

    def __init__(self, index: int, lesson: Lesson) -> None:
        super().__init__(classes="lesson-row")
        self.index = index
        self.lesson = lesson

    def on_click(self) -> None:
        self.post_message(self.Clicked(self.index))

    def update_visual(self, selected: bool, loaded: bool, completed: bool) -> None:
        self.set_class(selected, "is-selected")
        self.set_class(loaded, "is-loaded")
        self.set_class(completed, "is-completed")

        line = Text()
        cursor = f"{ICONS['pointer']} " if selected else "  "
        line.append(cursor, style=f"bold {C_BLUE}" if selected else C_MUTED)

        if completed:
            line.append(f"{ICONS['done']} ", style=f"bold {C_GREEN}")
        elif loaded:
            line.append(f"{ICONS['dot']} ", style=f"bold {C_BLUE}")
        else:
            line.append(f"{ICONS['todo']} ", style=C_MUTED)

        cat_color = C_BLUE if self.lesson.category == "Linux" else C_PURPLE
        line.append(f"{self.lesson.number:02d}. ", style=f"bold {C_TEXT}")
        line.append(f"[{self.lesson.phase}] ", style=C_CYAN)
        line.append(self.lesson.title, style="bold #ffffff" if selected else C_TEXT)
        line.append(f" [{self.lesson.category}]", style=cat_color)
        self.update(line)


class ShellInput(Input):
    """Terminal input supporting Up/Down shell command history navigation."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self._history: list[str] = []
        self._history_idx: int = 0

    def record_history(self, command: str) -> None:
        cleaned = command.strip()
        if cleaned and (not self._history or self._history[-1] != cleaned):
            self._history.append(cleaned)
        self._history_idx = len(self._history)

    def clear_history(self) -> None:
        self._history.clear()
        self._history_idx = 0

    def on_key(self, event: events.Key) -> None:
        if not self._history:
            return
        if event.key == "up":
            event.stop()
            event.prevent_default()
            self._history_idx = max(0, self._history_idx - 1)
            self.value = self._history[self._history_idx]
            self.cursor_position = len(self.value)
        elif event.key == "down":
            event.stop()
            event.prevent_default()
            self._history_idx = min(len(self._history), self._history_idx + 1)
            if self._history_idx >= len(self._history):
                self.value = ""
            else:
                self.value = self._history[self._history_idx]
            self.cursor_position = len(self.value)


class PowerlineStatusBar(Widget):
    """Neovim Lualine/Powerline-inspired bottom status bar."""

    mode: reactive[Mode] = reactive(Mode.NORMAL)
    pending_keys: reactive[str] = reactive("")
    cwd_display: reactive[str] = reactive("~/sandbox")
    git_branch: reactive[Optional[str]] = reactive(None)
    git_dirty: reactive[bool] = reactive(False)
    ai_loading: reactive[bool] = reactive(False)
    spinner_frame: reactive[int] = reactive(0)
    lesson_number: reactive[int] = reactive(1)
    total_lessons: reactive[int] = reactive(18)
    completed_count: reactive[int] = reactive(0)

    def on_mount(self) -> None:
        self.set_interval(0.1, self._tick_spinner)

    def _tick_spinner(self) -> None:
        if self.ai_loading:
            frames = ICONS["spinner"]
            self.spinner_frame = (self.spinner_frame + 1) % len(frames)

    def render(self) -> RenderableType:
        mode_colors: dict[Mode, str] = {
            Mode.NORMAL: C_BLUE,
            Mode.SHELL: C_GREEN,
            Mode.CHAT: C_PURPLE,
            Mode.COMMAND: C_AMBER,
        }
        badge_bg = mode_colors.get(self.mode, C_BLUE)

        left = Text()
        left.append(f" {self.mode.value} ", style=f"bold {C_BG_DEEP} on {badge_bg}")
        if self.pending_keys:
            left.append(" ")
            left.append(f" {self.pending_keys} ", style=f"bold {C_BG_DEEP} on {C_AMBER}")

        center = Text()
        center.append(f" {ICONS['dir']} {self.cwd_display} ", style=f"bold {C_CYAN}")
        if self.git_branch:
            center.append(" ")
            dirty_mark = "*" if self.git_dirty else ""
            center.append(
                f" {ICONS['branch']} {self.git_branch}{dirty_mark} ",
                style=f"bold {C_PURPLE}",
            )

        right = Text()
        if self.ai_loading:
            frames = ICONS["spinner"]
            spin = frames[self.spinner_frame % len(frames)]
            right.append(f"{spin} AI analyzing... ", style=f"bold {C_PURPLE}")
            right.append("│ ", style=C_BORDER)
        right.append(f"Lesson {self.lesson_number}/{self.total_lessons}", style=f"bold {C_TEXT}")
        right.append(f" ({self.completed_count}{ICONS['done']})", style=f"bold {C_GREEN}")
        right.append(" • ", style=C_MUTED)
        right.append("?", style=f"bold {C_AMBER}")
        right.append(" Help ", style=C_TEXT)

        total_width = max(self.size.width, 40)
        left_len = left.cell_len
        center_len = center.cell_len
        right_len = right.cell_len

        bar = Text()
        bar.append_text(left)

        remaining = total_width - left_len - center_len - right_len
        if remaining >= 2:
            left_pad = remaining // 2
            right_pad = remaining - left_pad
            bar.append(" " * left_pad)
            bar.append_text(center)
            bar.append(" " * right_pad)
            bar.append_text(right)
        elif total_width - left_len - right_len >= 1:
            pad = total_width - left_len - right_len
            bar.append(" " * pad)
            bar.append_text(right)
        else:
            bar.append(" ")
            bar.append_text(right)

        return bar


class HelpScreen(ModalScreen[None]):
    """Centered semi-transparent modal displaying Vim keybindings & Ex commands."""

    def compose(self) -> ComposeResult:
        with Vertical(id="help-dialog") as dialog:
            dialog.border_title = f" {ICONS['lessons']} TUI Tutor — Keybindings & Commands "
            dialog.border_subtitle = " Esc / ? / q to close "
            yield Static(self._build_help_table(), id="help-body")
            yield Static(
                "Tip: Every command executes inside an isolated ~/sandbox directory. "
                "Type :manual for the full User Manual or run `tuitutor --manual`.",
                id="help-footer",
            )

    @staticmethod
    def _build_help_table() -> RenderableType:
        table = Table(
            expand=True,
            show_header=True,
            header_style=f"bold {C_BLUE}",
            border_style=C_BORDER,
            box=None,
            padding=(0, 2),
        )
        table.add_column("Vim Keybindings (NORMAL Mode)", style=C_TEXT, ratio=1)
        table.add_column("Ex :Commands (COMMAND Mode)", style=C_TEXT, ratio=1)

        rows = [
            (f"[bold {C_AMBER}]Esc[/]          Return to NORMAL mode from anywhere",
             f"[bold {C_AMBER}]:reset[/]       Reset current lesson sandbox"),
            (f"[bold {C_BLUE}]j / k[/]        Move lesson selection down / up",
             f"[bold {C_AMBER}]:hint[/]        Reveal next progressive hint"),
            (f"[bold {C_BLUE}]gg / G[/]       Jump to first / last lesson",
             f"[bold {C_AMBER}]:next[/]        Load next lesson"),
            (f"[bold {C_BLUE}]Enter[/]        Load / start highlighted lesson",
             f"[bold {C_AMBER}]:prev[/]        Load previous lesson"),
            (f"[bold {C_GREEN}]i / s[/]        Enter SHELL mode (Sandbox Terminal)",
             f"[bold {C_AMBER}]:lesson <n>[/]  Jump directly to lesson #n"),
            (f"[bold {C_PURPLE}]c[/]            Enter CHAT mode (Ask AI Trainer)",
             f"[bold {C_AMBER}]:tree[/]        Toggle Sandbox File Tree tab"),
            (f"[bold {C_AMBER}]:[/]            Enter COMMAND mode overlay",
             f"[bold {C_AMBER}]:ai <mode>[/]   AI mode: smart | all | chat | off"),
            (f"[bold {C_CYAN}]Tab / t[/]      Switch Lessons / Sandbox Tree tab",
             f"[bold {C_AMBER}]:model <m>[/]   Switch OpenCode model live"),
            (f"[bold {C_AMBER}]?[/]            Toggle this Help overlay",
             f"[bold {C_AMBER}]:reset-progress[/] Clear saved progress"),
            (f"[bold {C_GREEN}]Up / Down[/]    Recall command history in SHELL",
             f"[bold {C_AMBER}]:q[/]           Quit TUI Tutor cleanly"),
        ]
        for left, right in rows:
            table.add_row(left, right)

        modes_bar = Text.from_markup(
            f"\n[bold {C_BG_DEEP} on {C_BLUE}] NORMAL [/] Navigate   "
            f"[bold {C_BG_DEEP} on {C_GREEN}] SHELL [/] Run Linux/Git   "
            f"[bold {C_BG_DEEP} on {C_PURPLE}] CHAT [/] Ask AI Tutor   "
            f"[bold {C_BG_DEEP} on {C_AMBER}] COMMAND [/] Ex Actions"
        )
        return Group(table, modes_bar)

    def on_key(self, event: events.Key) -> None:
        if event.key in ("escape", "question_mark", "q") or event.character in ("?", "q"):
            event.stop()
            event.prevent_default()
            self.dismiss()


def load_manual_text() -> str:
    """Load the bundled User Manual markdown text."""
    manual_path = Path(__file__).resolve().parent / "MANUAL.md"
    if manual_path.is_file():
        return manual_path.read_text(encoding="utf-8")
    return "# TUI Tutor Manual\n\nManual file not found. Press `?` for quick keybindings."


class ManualScreen(ModalScreen[None]):
    """Scrollable in-app User Manual viewer opened via `:manual` or `:man`."""

    def compose(self) -> ComposeResult:
        with Vertical(id="manual-dialog") as dialog:
            dialog.border_title = f" {ICONS['lessons']} TUI Tutor — User Manual "
            dialog.border_subtitle = " j/k Scroll • gg/G Top/Bottom • Esc / q Close "
            with VerticalScroll(id="manual-scroll"):
                yield Markdown(load_manual_text(), id="manual-markdown")

    def on_mount(self) -> None:
        self.query_one("#manual-scroll", VerticalScroll).focus()

    def on_key(self, event: events.Key) -> None:
        scroll = self.query_one("#manual-scroll", VerticalScroll)
        if event.key in ("escape", "q") or event.character == "q":
            event.stop()
            event.prevent_default()
            self.dismiss()
        elif event.character == "j" or event.key == "down":
            event.stop()
            event.prevent_default()
            scroll.scroll_down(animate=False)
        elif event.character == "k" or event.key == "up":
            event.stop()
            event.prevent_default()
            scroll.scroll_up(animate=False)
        elif event.character == "G":
            event.stop()
            event.prevent_default()
            scroll.scroll_end(animate=False)
        elif event.character == "g":
            event.stop()
            event.prevent_default()
            scroll.scroll_home(animate=False)


# ---------------------------------------------------------------------------
# Main Textual Application
# ---------------------------------------------------------------------------


class TUITutorApp(App[None]):
    """Flagship Vim-modal Linux & Git learning studio with live OpenCode AI Tutor."""

    TITLE = "TUI Tutor"
    CSS_PATH = Path(__file__).resolve().parent / "app.tcss"

    BINDINGS = [
        Binding("escape", "escape_to_normal", "Normal Mode", show=False, priority=True),
    ]

    def __init__(
        self,
        ai_backend: Optional[str] = None,
        ai_model: Optional[str] = None,
        ai_mode: Optional[str] = None,
        progress_store: Optional[ProgressStore] = None,
    ) -> None:
        super().__init__(ansi_color=True)
        self.modal = VimModalState()
        self.sandbox = Sandbox()
        self.lessons: list[Lesson] = get_lessons()
        self.ai_tutor = AITutor(backend=ai_backend, model=ai_model, observe_mode=ai_mode)
        self.progress_store: ProgressStore = progress_store or ProgressStore()

        self.selected_index: int = 0
        self.active_lesson_index: int = 0
        self.completed_lessons: set[str] = set()
        self.hint_cursor: int = 0
        self._lesson_passed_announced: bool = False
        self._last_check_count: int = 0
        self._ai_busy_count: int = 0

    @property
    def current_lesson(self) -> Lesson:
        return self.lessons[self.active_lesson_index]

    def compose(self) -> ComposeResult:
        with Horizontal(id="workspace"):
            with Vertical(id="left-column"):
                with Vertical(id="pane-lessons", classes="pane") as pane_lessons:
                    pane_lessons.border_title = f" {ICONS['lessons']} Lessons & Sandbox "
                    pane_lessons.border_subtitle = " j/k Move • Enter Load • Tab Tree "
                    with TabbedContent(id="lesson-tabs"):
                        with TabPane(f"{ICONS['lessons']} Lessons", id="tab-lessons"):
                            with VerticalScroll(id="lesson-list-box"):
                                for idx, lesson in enumerate(self.lessons):
                                    yield LessonRow(idx, lesson)
                            with VerticalScroll(id="lesson-detail-scroll"):
                                yield Static("", id="lesson-checks-card")
                                yield Markdown("", id="lesson-markdown")
                        with TabPane(f"{ICONS['tree']} Sandbox Tree", id="tab-tree"):
                            yield Tree(f"{ICONS['dir']} ~/sandbox", id="sandbox-tree")
                            yield Static(
                                f"{ICONS['dir']} dir  {ICONS['py']} python  "
                                f"{ICONS['exec']} exec  {ICONS['ro']} read-only  "
                                "[M] mod  [A] staged  [??] untracked  [CONFLICT]",
                                id="tree-legend",
                            )

                with Vertical(id="pane-terminal", classes="pane") as pane_term:
                    pane_term.border_title = f" {ICONS['terminal']} Sandbox Terminal "
                    pane_term.border_subtitle = " i / s Shell • Esc Normal "
                    yield RichLog(id="terminal-log", highlight=True, markup=True, wrap=True)
                    with Horizontal(id="shell-input-row"):
                        yield Static("$", id="shell-prompt")
                        yield ShellInput(
                            placeholder="Press 'i' or 's' to run Linux & Git commands...",
                            id="shell-input",
                        )

            with Vertical(id="right-column"):
                with Vertical(id="pane-trainer", classes="pane") as pane_trainer:
                    pane_trainer.border_title = f" {ICONS['trainer']} AI Trainer "
                    pane_trainer.border_subtitle = f" {self.ai_tutor.status_summary} "
                    yield RichLog(id="trainer-log", highlight=True, markup=True, wrap=True)

                with Vertical(id="pane-chat", classes="pane") as pane_chat:
                    pane_chat.border_title = f" {ICONS['chat']} Ask Trainer "
                    pane_chat.border_subtitle = " c Chat • Esc Normal "
                    with Horizontal(id="chat-input-row"):
                        yield Static("❯" if not USE_ASCII else ">", id="chat-prompt")
                        yield Input(
                            placeholder="Press 'c' to ask the AI Trainer anything...",
                            id="chat-input",
                        )

        yield PowerlineStatusBar(id="status-bar")

        with Vertical(id="command-bar"):
            with Horizontal(id="command-row"):
                yield Static(":", id="command-prefix")
                yield Input(
                    placeholder="reset | hint | next | prev | lesson <n> | ai <smart|all|chat|off> | model <m> | q",
                    id="command-input",
                )

    def on_mount(self) -> None:
        status_bar = self.query_one(PowerlineStatusBar)
        status_bar.total_lessons = len(self.lessons)

        saved = self.progress_store.load()
        valid_ids = {lesson.id for lesson in self.lessons}
        self.completed_lessons = saved.completed_lessons & valid_ids

        start_index = 0
        if saved.last_lesson_id:
            for idx, lesson in enumerate(self.lessons):
                if lesson.id == saved.last_lesson_id:
                    start_index = idx
                    break

        progress_note = (
            f"\n_Restored progress: **{len(self.completed_lessons)}/{len(self.lessons)}** lessons completed._"
            if self.completed_lessons
            else ""
        )
        trainer_log = self.query_one("#trainer-log", RichLog)
        welcome_body = (
            "Welcome to **TUI Tutor**! Every command runs in a real, isolated `~/sandbox` folder.\n\n"
            "- Press `i` or `s` to enter **SHELL** mode and run commands.\n"
            "- Press `c` to ask me anything in **CHAT** mode.\n"
            "- Press `Esc` anytime to return to **NORMAL** mode, or `?` for all shortcuts.\n\n"
            f"_Status: {self.ai_tutor.status_summary}_{progress_note}"
        )
        trainer_log.write(
            Panel(
                RichMarkdown(welcome_body),
                title=f"[bold {C_BG_DEEP} on {C_PURPLE}] AI TRAINER READY [/]",
                title_align="left",
                border_style=C_PURPLE,
                padding=(0, 1),
            )
        )

        self._load_lesson(start_index, announce=True)
        self._sync_mode_ui()

    def on_unmount(self) -> None:
        self.sandbox.cleanup()
        self.ai_tutor.cleanup()

    # -----------------------------------------------------------------------
    # Mode & Focus Synchronization
    # -----------------------------------------------------------------------

    def _sync_mode_ui(self) -> None:
        """Update active pane borders, input focus, command overlay, and status bar."""
        mode = self.modal.mode

        pane_lessons = self.query_one("#pane-lessons")
        pane_term = self.query_one("#pane-terminal")
        pane_trainer = self.query_one("#pane-trainer")
        pane_chat = self.query_one("#pane-chat")
        cmd_bar = self.query_one("#command-bar")

        pane_lessons.set_class(mode == Mode.NORMAL, "active-normal")
        pane_term.set_class(mode == Mode.SHELL, "active-shell")
        pane_trainer.set_class(mode == Mode.CHAT, "active-chat")
        pane_chat.set_class(mode == Mode.CHAT, "active-chat")
        cmd_bar.set_class(mode == Mode.COMMAND, "visible")

        status_bar = self.query_one(PowerlineStatusBar)
        status_bar.mode = mode
        status_bar.pending_keys = self.modal.pending_keys

        if mode == Mode.SHELL:
            self.query_one("#shell-input", ShellInput).focus()
        elif mode == Mode.CHAT:
            self.query_one("#chat-input", Input).focus()
        elif mode == Mode.COMMAND:
            cmd_input = self.query_one("#command-input", Input)
            cmd_input.value = ""
            cmd_input.focus()
        else:
            self.set_focus(None)

    def action_escape_to_normal(self) -> None:
        """Priority Esc handler returning cleanly to NORMAL mode from anywhere."""
        if isinstance(self.screen, (HelpScreen, ManualScreen)):
            self.screen.dismiss()
            return
        if len(self.screen_stack) > 1:
            self.pop_screen()
            return
        self.modal.handle_key("escape")
        self._sync_mode_ui()

    @on(events.DescendantFocus)
    def _on_descendant_focus(self, event: events.DescendantFocus) -> None:
        """Keep Vim mode synchronized if the user clicks directly into an input."""
        widget_id = getattr(event.widget, "id", None)
        if widget_id == "shell-input" and self.modal.mode != Mode.SHELL:
            self.modal.set_mode(Mode.SHELL)
            self._sync_mode_ui()
        elif widget_id == "chat-input" and self.modal.mode != Mode.CHAT:
            self.modal.set_mode(Mode.CHAT)
            self._sync_mode_ui()
        elif widget_id == "command-input" and self.modal.mode != Mode.COMMAND:
            self.modal.set_mode(Mode.COMMAND)
            self._sync_mode_ui()

    def on_key(self, event: events.Key) -> None:
        """Route NORMAL-mode Vim keys through the pure-Python modal state machine."""
        if len(self.screen_stack) > 1:
            return
        if self.modal.mode != Mode.NORMAL:
            return

        # Prefer raw character for printable symbols (`:`, `?`, `g`, `G`, `j`, `k`, etc.)
        token = event.character if (event.character and event.character.isprintable()) else event.key
        if event.key in ("enter", "escape", "tab", "up", "down"):
            token = event.key

        action = self.modal.handle_key(token)
        self._apply_modal_action(action, event)

    def _apply_modal_action(self, action: ModalAction, event: events.Key) -> None:
        status_bar = self.query_one(PowerlineStatusBar)
        status_bar.pending_keys = action.pending_keys

        if action.action == ActionType.NONE:
            if action.pending_keys:
                event.stop()
                event.prevent_default()
            return

        event.stop()
        event.prevent_default()

        if action.action == ActionType.MODE_CHANGED:
            self._sync_mode_ui()
        elif action.action == ActionType.NAVIGATE:
            if action.jump == "top":
                self.selected_index = 0
            elif action.jump == "bottom":
                self.selected_index = len(self.lessons) - 1
            else:
                self.selected_index = max(
                    0, min(len(self.lessons) - 1, self.selected_index + action.delta)
                )
            self._refresh_lesson_list()
        elif action.action == ActionType.SELECT_LESSON:
            self._load_lesson(self.selected_index, announce=True)
        elif action.action == ActionType.TOGGLE_HELP:
            if action.help_open:
                self.push_screen(HelpScreen(), self._on_help_closed)
        elif action.action == ActionType.SWITCH_TAB:
            self._toggle_left_tab()

    def _on_help_closed(self, _result: None) -> None:
        if self.modal.help_open:
            self.modal.handle_key("escape")
        self._sync_mode_ui()

    def _toggle_left_tab(self) -> None:
        tabs = self.query_one("#lesson-tabs", TabbedContent)
        tabs.active = "tab-tree" if tabs.active == "tab-lessons" else "tab-lessons"

    # -----------------------------------------------------------------------
    # Lesson Loading, Refresh & Validation
    # -----------------------------------------------------------------------

    @on(LessonRow.Clicked)
    def _on_lesson_row_clicked(self, message: LessonRow.Clicked) -> None:
        self.selected_index = message.index
        self._load_lesson(message.index, announce=True)
        self.modal.set_mode(Mode.NORMAL)
        self._sync_mode_ui()

    def _refresh_lesson_list(self) -> None:
        for row in self.query(LessonRow):
            is_selected = row.index == self.selected_index
            row.update_visual(
                selected=is_selected,
                loaded=(row.index == self.active_lesson_index),
                completed=(row.lesson.id in self.completed_lessons),
            )
            if is_selected:
                row.scroll_visible(animate=False)
        status_bar = self.query_one(PowerlineStatusBar)
        status_bar.completed_count = len(self.completed_lessons)

    def _load_lesson(self, index: int, announce: bool = True) -> None:
        index = max(0, min(len(self.lessons) - 1, index))
        self.active_lesson_index = index
        self.selected_index = index
        self.hint_cursor = 0
        self._lesson_passed_announced = False
        self._last_check_count = 0

        lesson = self.current_lesson
        lesson.setup(self.sandbox)
        self.ai_tutor.reset_history()

        self.query_one("#lesson-markdown", Markdown).update(lesson.instructions_md)
        self.query_one("#shell-input", ShellInput).clear_history()

        status_bar = self.query_one(PowerlineStatusBar)
        status_bar.lesson_number = lesson.number

        if announce:
            term_log = self.query_one("#terminal-log", RichLog)
            term_log.clear()
            term_log.write(
                Panel(
                    Text.from_markup(
                        f"[bold {C_TEXT}]Lesson {lesson.number}: {lesson.title}[/]\n"
                        f"[{C_MUTED}]Sandbox initialized cleanly at ~/sandbox. "
                        f"Press [{C_GREEN}]i[/] or [{C_GREEN}]s[/] to start typing commands.[/]"
                    ),
                    title=f"[bold {C_BG_DEEP} on {C_BLUE}] SANDBOX READY [/]",
                    title_align="left",
                    border_style=C_BLUE,
                    padding=(0, 1),
                )
            )

        self._refresh_lesson_list()
        self._refresh_sandbox_views()
        self._save_progress()

    def _save_progress(self) -> None:
        """Persist completed lessons and current active lesson to disk."""
        self.progress_store.save(
            ProgressData(
                completed_lessons=set(self.completed_lessons),
                last_lesson_id=self.current_lesson.id,
            )
        )

    def _refresh_sandbox_views(self) -> tuple[SandboxSnapshot, ValidationResult]:
        """Re-snapshot the sandbox, re-run lesson validation, and update all UI widgets."""
        snapshot = self.sandbox.snapshot()
        validation = self.current_lesson.validate(self.sandbox)

        if validation.passed and self.current_lesson.id not in self.completed_lessons:
            self.completed_lessons.add(self.current_lesson.id)
            self._save_progress()

        # Update checks card & lesson selector badges
        self.query_one("#lesson-checks-card", Static).update(
            make_checks_card(self.current_lesson, validation)
        )
        self._refresh_lesson_list()

        # Update live Sandbox Tree
        self._populate_file_tree(snapshot)

        # Update Powerline status bar
        status_bar = self.query_one(PowerlineStatusBar)
        status_bar.cwd_display = snapshot.cwd_display
        status_bar.git_branch = snapshot.git_branch
        status_bar.git_dirty = snapshot.git_dirty

        return snapshot, validation

    def _populate_file_tree(self, snapshot: SandboxSnapshot) -> None:
        tree = self.query_one("#sandbox-tree", Tree)
        root_label = Text()
        root_label.append(f"{ICONS['dir']} ", style=C_BLUE)
        root_label.append("~/sandbox", style=f"bold {C_CYAN}")
        if snapshot.git_branch:
            root_label.append(f"  {ICONS['branch']} {snapshot.git_branch}", style=f"bold {C_PURPLE}")

        tree.reset(root_label)
        tree.root.expand()

        def _add_children(parent_tree_node: object, file_node: FileNode) -> None:
            for child in file_node.children:
                lbl = format_tree_node_label(child)
                if child.is_dir:
                    branch = parent_tree_node.add(lbl, expand=True)  # type: ignore[attr-defined]
                    _add_children(branch, child)
                else:
                    parent_tree_node.add_leaf(lbl)  # type: ignore[attr-defined]

        _add_children(tree.root, snapshot.tree)

    # -----------------------------------------------------------------------
    # Shell Execution & Proactive AI Observation
    # -----------------------------------------------------------------------

    @on(Input.Submitted, "#shell-input")
    def _on_shell_submitted(self, event: Input.Submitted) -> None:
        command = event.value.strip()
        shell_input = self.query_one("#shell-input", ShellInput)
        shell_input.value = ""
        if not command:
            return

        shell_input.record_history(command)
        if command == "clear":
            self.query_one("#terminal-log", RichLog).clear()
            return

        self._run_shell_command(command)

    @work(exclusive=False, group="sandbox_exec")
    async def _run_shell_command(self, command: str) -> None:
        term_log = self.query_one("#terminal-log", RichLog)
        pre_cwd = self.sandbox.cwd_display

        prompt_line = Text()
        prompt_line.append(f"{pre_cwd} ", style=f"bold {C_CYAN}")
        prompt_line.append("$ ", style=f"bold {C_GREEN}")
        prompt_line.append(command, style=f"bold {C_TEXT}")
        term_log.write(prompt_line)

        result = await self.sandbox.execute_async(command)

        if result.stdout:
            term_log.write(Text(result.stdout.rstrip("\n"), style=C_GREEN))
        if result.stderr:
            err_style = f"bold {C_AMBER}" if result.blocked else C_RED
            term_log.write(Text(result.stderr.rstrip("\n"), style=err_style))
        if result.return_code != 0 and not result.stderr:
            term_log.write(Text(f"(exit code {result.return_code})", style=C_RED))

        prev_checks = self._last_check_count
        snapshot, validation = self._refresh_sandbox_views()
        self._last_check_count = validation.completed_count

        # Celebrate lesson completion the first time all checks pass
        if validation.passed and not self._lesson_passed_announced:
            self._lesson_passed_announced = True
            pass_msg = (
                f"You completed **Lesson {self.current_lesson.number}: "
                f"{self.current_lesson.title}**!\n\n"
                "Press `Esc` then type `:next` to advance, or keep experimenting in the sandbox."
            )
            term_log.write(make_pass_card(self.current_lesson.title, pass_msg))
            self.query_one("#trainer-log", RichLog).write(
                make_pass_card(self.current_lesson.title, pass_msg)
            )

        # Trigger non-blocking AI observation only when warranted by observe_mode
        if self.ai_tutor.should_auto_observe(result, validation, prev_checks):
            self._observe_command_worker(
                self.current_lesson, result, snapshot, validation, prev_checks
            )

    def _start_ai_loading(self) -> None:
        self._ai_busy_count += 1
        self.query_one(PowerlineStatusBar).ai_loading = True

    def _stop_ai_loading(self) -> None:
        self._ai_busy_count = max(0, self._ai_busy_count - 1)
        if self._ai_busy_count == 0:
            self.query_one(PowerlineStatusBar).ai_loading = False

    def _refresh_trainer_subtitle(self) -> None:
        self.query_one("#pane-trainer").border_subtitle = f" {self.ai_tutor.status_summary} "

    @work(exclusive=True, group="ai_observe")
    async def _observe_command_worker(
        self,
        lesson: Lesson,
        result: CommandResult,
        snapshot: SandboxSnapshot,
        validation: ValidationResult,
        prev_completed_count: int = 0,
    ) -> None:
        self._start_ai_loading()
        try:
            msg = await self.ai_tutor.observe_command(
                lesson, result, snapshot, validation, prev_completed_count
            )
            self._refresh_trainer_subtitle()
            if msg is not None and lesson.id == self.current_lesson.id:
                self.query_one("#trainer-log", RichLog).write(make_ai_card(msg))
        finally:
            self._stop_ai_loading()

    # -----------------------------------------------------------------------
    # Ask Trainer (CHAT Mode)
    # -----------------------------------------------------------------------

    @on(Input.Submitted, "#chat-input")
    def _on_chat_submitted(self, event: Input.Submitted) -> None:
        question = event.value.strip()
        chat_input = self.query_one("#chat-input", Input)
        chat_input.value = ""
        if not question:
            return

        self.query_one("#trainer-log", RichLog).write(make_user_bubble(question))
        snapshot = self.sandbox.snapshot()
        validation = self.current_lesson.validate(self.sandbox)
        self._ask_trainer_worker(question, self.current_lesson, snapshot, validation)

    @work(exclusive=True, group="ai_chat")
    async def _ask_trainer_worker(
        self,
        question: str,
        lesson: Lesson,
        snapshot: SandboxSnapshot,
        validation: ValidationResult,
    ) -> None:
        self._start_ai_loading()
        try:
            msg = await self.ai_tutor.ask_question(question, lesson, snapshot, validation)
            self._refresh_trainer_subtitle()
            self.query_one("#trainer-log", RichLog).write(make_ai_card(msg))
        finally:
            self._stop_ai_loading()

    # -----------------------------------------------------------------------
    # Ex Commands (:reset, :hint, :next, :prev, :lesson, :tree, :clear, :q)
    # -----------------------------------------------------------------------

    @on(Input.Submitted, "#command-input")
    def _on_command_submitted(self, event: Input.Submitted) -> None:
        raw = event.value
        event.input.value = ""
        action = self.modal.submit_command(raw)
        self._sync_mode_ui()

        if action.command is not None:
            self._execute_ex_command(action.command)

    def _execute_ex_command(self, cmd: ExCommand) -> None:
        term_log = self.query_one("#terminal-log", RichLog)
        trainer_log = self.query_one("#trainer-log", RichLog)

        if not cmd.valid:
            term_log.write(Text(f"Command error: {cmd.error}", style=f"bold {C_AMBER}"))
            return

        if cmd.name == "quit":
            self.exit()
        elif cmd.name == "reset":
            self._load_lesson(self.active_lesson_index, announce=True)
            trainer_log.write(
                Panel(
                    RichMarkdown(f"Sandbox reset for **Lesson {self.current_lesson.number}**."),
                    title=f"[bold {C_BG_DEEP} on {C_AMBER}] RESET [/]",
                    title_align="left",
                    border_style=C_AMBER,
                    padding=(0, 1),
                )
            )
        elif cmd.name == "hint":
            hints = self.current_lesson.hints
            idx = min(self.hint_cursor, len(hints) - 1)
            card = make_hint_card(idx + 1, len(hints), hints[idx])
            term_log.write(card)
            trainer_log.write(card)
            if self.hint_cursor < len(hints) - 1:
                self.hint_cursor += 1
        elif cmd.name == "next":
            if self.active_lesson_index + 1 < len(self.lessons):
                self._load_lesson(self.active_lesson_index + 1, announce=True)
            else:
                term_log.write(Text("Already on the final lesson!", style=f"bold {C_AMBER}"))
        elif cmd.name == "prev":
            if self.active_lesson_index > 0:
                self._load_lesson(self.active_lesson_index - 1, announce=True)
            else:
                term_log.write(Text("Already on the first lesson!", style=f"bold {C_AMBER}"))
        elif cmd.name == "lesson":
            target_num = int(cmd.args[0])
            if 1 <= target_num <= len(self.lessons):
                self._load_lesson(target_num - 1, announce=True)
            else:
                term_log.write(
                    Text(
                        f"Lesson {target_num} out of range (1..{len(self.lessons)}).",
                        style=f"bold {C_RED}",
                    )
                )
        elif cmd.name == "tree":
            self._toggle_left_tab()
        elif cmd.name == "clear":
            term_log.clear()
        elif cmd.name == "model":
            new_model = cmd.args[0]
            self.ai_tutor.set_model(new_model, persist=True)
            self._refresh_trainer_subtitle()
            trainer_log.write(
                Panel(
                    RichMarkdown(
                        f"Switched AI model to `{self.ai_tutor.model}` "
                        "(saved to `~/.config/tuitutor/config.json`)."
                    ),
                    title=f"[bold {C_BG_DEEP} on {C_PURPLE}] MODEL UPDATED [/]",
                    title_align="left",
                    border_style=C_PURPLE,
                    padding=(0, 1),
                )
            )
        elif cmd.name == "ai":
            new_mode = cmd.args[0]
            self.ai_tutor.set_observe_mode(new_mode, persist=True)
            self._refresh_trainer_subtitle()
            mode_desc = {
                "smart": "auto-observes errors, mutations & progress (skips read-only `ls`/`pwd`/`cat` to save tokens)",
                "all": "auto-observes every shell command",
                "chat": "manual Q&A only (`c` mode) — zero automatic token usage",
                "off": "local offline coach only — zero AI API calls",
            }[new_mode]
            trainer_log.write(
                Panel(
                    RichMarkdown(f"AI observation mode set to **`{new_mode}`**: {mode_desc}."),
                    title=f"[bold {C_BG_DEEP} on {C_PURPLE}] AI MODE UPDATED [/]",
                    title_align="left",
                    border_style=C_PURPLE,
                    padding=(0, 1),
                )
            )
        elif cmd.name == "reset_progress":
            self.completed_lessons.clear()
            self.progress_store.reset()
            self._load_lesson(0, announce=True)
            trainer_log.write(
                Panel(
                    RichMarkdown(
                        "All saved progress has been cleared (`~/.local/share/tuitutor/progress.json`)."
                    ),
                    title=f"[bold {C_BG_DEEP} on {C_AMBER}] PROGRESS RESET [/]",
                    title_align="left",
                    border_style=C_AMBER,
                    padding=(0, 1),
                )
            )
        elif cmd.name == "manual":
            self.push_screen(ManualScreen(), self._on_help_closed)
        elif cmd.name == "help":
            self.modal.handle_key("?")
            self.push_screen(HelpScreen(), self._on_help_closed)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse CLI options for the ``tuitutor`` executable."""
    parser = argparse.ArgumentParser(
        prog="tuitutor",
        description="Modal Vim-style Linux & Git learning studio powered by OpenCode AI.",
    )
    parser.add_argument(
        "-m",
        "--model",
        default=None,
        help=(
            "AI model to pass to OpenCode (e.g. 'opencode/deepseek-v4.1-flash-free' "
            "or 'default' for your ~/.config/opencode/opencode.json default)."
        ),
    )
    parser.add_argument(
        "--backend",
        choices=("opencode", "gemini", "offline"),
        default=None,
        help="AI backend to use (default: opencode).",
    )
    parser.add_argument(
        "--ai-mode",
        choices=("smart", "all", "chat", "off"),
        default=None,
        help="AI observation mode: smart (default), all, chat (Q&A only), or off.",
    )
    parser.add_argument(
        "--manual",
        action="store_true",
        help="Display the full TUI Tutor User Manual in the terminal and exit.",
    )
    parser.add_argument(
        "--ascii",
        action="store_true",
        help="Use plain ASCII icons instead of Unicode symbols.",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser.parse_args(argv)


def show_cli_manual() -> None:
    """Render the User Manual cleanly in the terminal (paged when interactive)."""
    console = Console()
    md = RichMarkdown(load_manual_text())
    if sys.stdout.isatty():
        with console.pager(styles=True):
            console.print(md)
    else:
        console.print(md)


def main(argv: Optional[list[str]] = None) -> None:
    """Entry point for running TUI Tutor from the CLI (`tuitutor`)."""
    args = parse_args(argv)
    if args.manual:
        show_cli_manual()
        return
    if args.ascii:
        os.environ["TUI_TUTOR_ASCII"] = "1"
    app = TUITutorApp(
        ai_backend=args.backend,
        ai_model=args.model,
        ai_mode=args.ai_mode,
    )
    app.run()


if __name__ == "__main__":
    main()
