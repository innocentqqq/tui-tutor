"""Pure-Python Vim-style modal state machine.

This module intentionally has ZERO Textual or Rich imports so that all
modal transitions, multi-key sequences (e.g. ``gg``), and Ex command parsing
can be unit-tested deterministically without a terminal UI.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Mode(str, Enum):
    """Supported Vim-inspired interface modes."""

    NORMAL = "NORMAL"
    SHELL = "SHELL"
    CHAT = "CHAT"
    COMMAND = "COMMAND"


class ActionType(str, Enum):
    """High-level intent emitted by the modal state machine."""

    NONE = "none"
    MODE_CHANGED = "mode_changed"
    NAVIGATE = "navigate"
    SELECT_LESSON = "select_lesson"
    TOGGLE_HELP = "toggle_help"
    SWITCH_TAB = "switch_tab"
    EXECUTE_COMMAND = "execute_command"
    PASSTHROUGH = "passthrough"


@dataclass(frozen=True)
class ExCommand:
    """Parsed Ex-style command entered in COMMAND mode (e.g. ``:reset``)."""

    name: str
    args: tuple[str, ...] = ()
    valid: bool = True
    error: str = ""


@dataclass(frozen=True)
class ModalAction:
    """Result returned by :meth:`VimModalState.handle_key`."""

    action: ActionType
    mode: Mode
    delta: int = 0
    jump: Optional[str] = None  # "top" | "bottom"
    command: Optional[ExCommand] = None
    pending_keys: str = ""
    help_open: bool = False


# Maps Textual/terminal key names to canonical single-character or named tokens.
_KEY_ALIASES: dict[str, str] = {
    "esc": "escape",
    "Escape": "escape",
    "escape": "escape",
    "return": "enter",
    "Return": "enter",
    "enter": "enter",
    "colon": ":",
    ":": ":",
    "question_mark": "?",
    "?": "?",
    "down": "j",
    "up": "k",
    "tab": "tab",
}


def normalize_key(key: str) -> str:
    """Normalize terminal/Textual key identifiers to canonical tokens."""
    if not key:
        return ""
    if key in _KEY_ALIASES:
        return _KEY_ALIASES[key]
    return key


def parse_ex_command(raw: str) -> ExCommand:
    """Parse a Vim-style Ex command such as ``:reset`` or ``:lesson 3``."""
    cleaned = raw.strip()
    if cleaned.startswith(":"):
        cleaned = cleaned[1:].strip()

    if not cleaned:
        return ExCommand(name="", valid=False, error="Empty command")

    parts = cleaned.split()
    cmd = parts[0].lower()
    args = tuple(parts[1:])

    aliases: dict[str, str] = {
        "reset": "reset",
        "r": "reset",
        "hint": "hint",
        "next": "next",
        "n": "next",
        "prev": "prev",
        "previous": "prev",
        "p": "prev",
        "q": "quit",
        "quit": "quit",
        "qa": "quit",
        "q!": "quit",
        "help": "help",
        "h": "help",
        "manual": "manual",
        "man": "manual",
        "lesson": "lesson",
        "l": "lesson",
        "tree": "tree",
        "clear": "clear",
        "model": "model",
        "ai": "ai",
        "reset-progress": "reset_progress",
        "resetprogress": "reset_progress",
    }

    canonical = aliases.get(cmd)
    if canonical is None:
        return ExCommand(
            name=cmd,
            args=args,
            valid=False,
            error=f"Unknown command ':{cmd}'. Try :reset, :hint, :next, :prev, :model, or :q",
        )

    if canonical == "lesson":
        if not args or not args[0].isdigit():
            return ExCommand(
                name="lesson",
                args=args,
                valid=False,
                error="Usage: :lesson <number> (e.g. :lesson 2)",
            )

    if canonical == "model":
        if not args:
            return ExCommand(
                name="model",
                args=args,
                valid=False,
                error="Usage: :model <provider/model|default> (e.g. :model opencode/deepseek-v4.1-flash-free)",
            )

    if canonical == "ai":
        valid_modes = ("smart", "all", "chat", "off")
        if not args or args[0].lower() not in valid_modes:
            return ExCommand(
                name="ai",
                args=args,
                valid=False,
                error="Usage: :ai <smart|all|chat|off> (smart = errors & progress only, chat = Q&A only)",
            )
        return ExCommand(name="ai", args=(args[0].lower(),), valid=True)

    return ExCommand(name=canonical, args=args, valid=True)


class VimModalState:
    """Deterministic Vim-style modal state machine.

    Tracks the active :class:`Mode`, multi-key buffer (e.g. ``gg``), and
    whether the help modal is currently open.
    """

    def __init__(self) -> None:
        self._mode: Mode = Mode.NORMAL
        self._pending_keys: str = ""
        self._help_open: bool = False

    @property
    def mode(self) -> Mode:
        return self._mode

    @property
    def pending_keys(self) -> str:
        return self._pending_keys

    @property
    def help_open(self) -> bool:
        return self._help_open

    def set_mode(self, new_mode: Mode) -> ModalAction:
        """Explicitly transition to *new_mode* and clear any pending sequence."""
        self._pending_keys = ""
        changed = self._mode != new_mode
        self._mode = new_mode
        return ModalAction(
            action=ActionType.MODE_CHANGED if changed else ActionType.NONE,
            mode=self._mode,
            pending_keys=self._pending_keys,
            help_open=self._help_open,
        )

    def submit_command(self, raw_command: str) -> ModalAction:
        """Parse and finalize a COMMAND-mode submission, returning to NORMAL."""
        parsed = parse_ex_command(raw_command)
        self._mode = Mode.NORMAL
        self._pending_keys = ""
        return ModalAction(
            action=ActionType.EXECUTE_COMMAND,
            mode=self._mode,
            command=parsed,
            pending_keys="",
            help_open=self._help_open,
        )

    def handle_key(self, raw_key: str) -> ModalAction:
        """Process a single key event and return the resulting :class:`ModalAction`."""
        key = normalize_key(raw_key)
        if not key:
            return ModalAction(
                action=ActionType.NONE,
                mode=self._mode,
                pending_keys=self._pending_keys,
                help_open=self._help_open,
            )

        # Help overlay intercepts keys until dismissed with Esc, ?, or q.
        if self._help_open:
            if key in ("escape", "?", "q"):
                self._help_open = False
                self._mode = Mode.NORMAL
                self._pending_keys = ""
                return ModalAction(
                    action=ActionType.TOGGLE_HELP,
                    mode=self._mode,
                    pending_keys="",
                    help_open=False,
                )
            return ModalAction(
                action=ActionType.NONE,
                mode=self._mode,
                pending_keys="",
                help_open=True,
            )

        # Escape ALWAYS returns to NORMAL mode from anywhere.
        if key == "escape":
            was_normal = self._mode == Mode.NORMAL
            self._mode = Mode.NORMAL
            self._pending_keys = ""
            return ModalAction(
                action=ActionType.NONE if was_normal else ActionType.MODE_CHANGED,
                mode=self._mode,
                pending_keys="",
                help_open=self._help_open,
            )

        # Non-NORMAL modes delegate typing to focused input widgets.
        if self._mode in (Mode.SHELL, Mode.CHAT, Mode.COMMAND):
            return ModalAction(
                action=ActionType.PASSTHROUGH,
                mode=self._mode,
                pending_keys="",
                help_open=self._help_open,
            )

        # --- NORMAL mode handling ---
        # Complete multi-key sequence `gg` -> jump to top.
        if self._pending_keys == "g":
            self._pending_keys = ""
            if key == "g":
                return ModalAction(
                    action=ActionType.NAVIGATE,
                    mode=self._mode,
                    jump="top",
                    pending_keys="",
                    help_open=self._help_open,
                )
            # Fall through to handle the new key normally after clearing stale `g`.

        if key == "g":
            self._pending_keys = "g"
            return ModalAction(
                action=ActionType.NONE,
                mode=self._mode,
                pending_keys="g",
                help_open=self._help_open,
            )

        if key == "j":
            return ModalAction(
                action=ActionType.NAVIGATE,
                mode=self._mode,
                delta=1,
                pending_keys="",
                help_open=self._help_open,
            )

        if key == "k":
            return ModalAction(
                action=ActionType.NAVIGATE,
                mode=self._mode,
                delta=-1,
                pending_keys="",
                help_open=self._help_open,
            )

        if key == "G":
            return ModalAction(
                action=ActionType.NAVIGATE,
                mode=self._mode,
                jump="bottom",
                pending_keys="",
                help_open=self._help_open,
            )

        if key == "enter":
            return ModalAction(
                action=ActionType.SELECT_LESSON,
                mode=self._mode,
                pending_keys="",
                help_open=self._help_open,
            )

        if key in ("i", "s"):
            self._mode = Mode.SHELL
            return ModalAction(
                action=ActionType.MODE_CHANGED,
                mode=self._mode,
                pending_keys="",
                help_open=self._help_open,
            )

        if key == "c":
            self._mode = Mode.CHAT
            return ModalAction(
                action=ActionType.MODE_CHANGED,
                mode=self._mode,
                pending_keys="",
                help_open=self._help_open,
            )

        if key == ":":
            self._mode = Mode.COMMAND
            return ModalAction(
                action=ActionType.MODE_CHANGED,
                mode=self._mode,
                pending_keys="",
                help_open=self._help_open,
            )

        if key == "?":
            self._help_open = True
            return ModalAction(
                action=ActionType.TOGGLE_HELP,
                mode=self._mode,
                pending_keys="",
                help_open=True,
            )

        if key in ("tab", "t"):
            return ModalAction(
                action=ActionType.SWITCH_TAB,
                mode=self._mode,
                pending_keys="",
                help_open=self._help_open,
            )

        return ModalAction(
            action=ActionType.NONE,
            mode=self._mode,
            pending_keys="",
            help_open=self._help_open,
        )
