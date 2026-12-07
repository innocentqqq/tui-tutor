"""Unit tests for the pure-Python Vim modal state machine (`core/modal.py`)."""

from __future__ import annotations

import ast
from pathlib import Path

from core.modal import (
    ActionType,
    Mode,
    VimModalState,
    parse_ex_command,
)


def test_modal_module_has_zero_textual_imports() -> None:
    """Ensure core/modal.py remains strictly decoupled from Textual and Rich."""
    modal_path = Path(__file__).resolve().parent.parent / "core" / "modal.py"
    tree = ast.parse(modal_path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "textual" not in imported
    assert "rich" not in imported


def test_initial_state() -> None:
    state = VimModalState()
    assert state.mode == Mode.NORMAL
    assert state.pending_keys == ""
    assert state.help_open is False


def test_normal_navigation_j_k_gg_G_and_enter() -> None:
    state = VimModalState()

    act_j = state.handle_key("j")
    assert act_j.action == ActionType.NAVIGATE
    assert act_j.delta == 1

    act_k = state.handle_key("k")
    assert act_k.action == ActionType.NAVIGATE
    assert act_k.delta == -1

    # First 'g' buffers pending keystroke
    act_g1 = state.handle_key("g")
    assert act_g1.action == ActionType.NONE
    assert act_g1.pending_keys == "g"
    assert state.pending_keys == "g"

    # Second 'g' completes `gg` -> jump top and clears buffer
    act_g2 = state.handle_key("g")
    assert act_g2.action == ActionType.NAVIGATE
    assert act_g2.jump == "top"
    assert act_g2.pending_keys == ""
    assert state.pending_keys == ""

    # 'G' jumps to bottom
    act_G = state.handle_key("G")
    assert act_G.action == ActionType.NAVIGATE
    assert act_G.jump == "bottom"

    # Enter selects lesson
    act_enter = state.handle_key("enter")
    assert act_enter.action == ActionType.SELECT_LESSON


def test_stale_g_prefix_recovers_gracefully() -> None:
    state = VimModalState()
    assert state.handle_key("g").pending_keys == "g"

    # Pressing 'i' after a single 'g' clears 'g' and still enters SHELL mode
    act = state.handle_key("i")
    assert act.action == ActionType.MODE_CHANGED
    assert act.mode == Mode.SHELL
    assert state.pending_keys == ""


def test_mode_transitions_and_escape_from_everywhere() -> None:
    state = VimModalState()

    # i -> SHELL
    act = state.handle_key("i")
    assert act.action == ActionType.MODE_CHANGED
    assert state.mode == Mode.SHELL
    assert state.handle_key("j").action == ActionType.PASSTHROUGH

    # Esc -> NORMAL
    act = state.handle_key("escape")
    assert act.action == ActionType.MODE_CHANGED
    assert state.mode == Mode.NORMAL

    # s -> SHELL
    assert state.handle_key("s").mode == Mode.SHELL
    assert state.handle_key("esc").mode == Mode.NORMAL

    # c -> CHAT
    act = state.handle_key("c")
    assert act.action == ActionType.MODE_CHANGED
    assert state.mode == Mode.CHAT
    assert state.handle_key("?").action == ActionType.PASSTHROUGH
    assert state.handle_key("escape").mode == Mode.NORMAL

    # : (or Textual `colon`) -> COMMAND
    act = state.handle_key("colon")
    assert act.action == ActionType.MODE_CHANGED
    assert state.mode == Mode.COMMAND
    assert state.handle_key("r").action == ActionType.PASSTHROUGH
    assert state.handle_key("escape").mode == Mode.NORMAL


def test_help_modal_toggle_and_isolation() -> None:
    state = VimModalState()

    opened = state.handle_key("question_mark")
    assert opened.action == ActionType.TOGGLE_HELP
    assert opened.help_open is True
    assert state.help_open is True

    # While help is open, navigation/mode keys are ignored
    blocked = state.handle_key("i")
    assert blocked.action == ActionType.NONE
    assert state.mode == Mode.NORMAL
    assert state.help_open is True

    # Escape closes help
    closed = state.handle_key("escape")
    assert closed.action == ActionType.TOGGLE_HELP
    assert closed.help_open is False
    assert state.help_open is False

    # '?' also toggles closed cleanly
    state.handle_key("?")
    assert state.help_open is True
    state.handle_key("?")
    assert state.help_open is False


def test_ex_command_parsing_and_submission() -> None:
    assert parse_ex_command(":reset").name == "reset"
    assert parse_ex_command("hint").name == "hint"
    assert parse_ex_command(":next").name == "next"
    assert parse_ex_command(":prev").name == "prev"
    assert parse_ex_command(":q").name == "quit"
    assert parse_ex_command(":quit").name == "quit"

    lesson_ok = parse_ex_command(":lesson 4")
    assert lesson_ok.valid is True
    assert lesson_ok.name == "lesson"
    assert lesson_ok.args == ("4",)

    lesson_bad = parse_ex_command(":lesson abc")
    assert lesson_bad.valid is False

    model_ok = parse_ex_command(":model opencode/deepseek-v4.1-flash-free")
    assert model_ok.valid is True
    assert model_ok.name == "model"
    assert model_ok.args == ("opencode/deepseek-v4.1-flash-free",)

    model_bad = parse_ex_command(":model")
    assert model_bad.valid is False

    reset_prog = parse_ex_command(":reset-progress")
    assert reset_prog.valid is True
    assert reset_prog.name == "reset_progress"

    assert parse_ex_command(":manual").name == "manual"
    assert parse_ex_command(":man").name == "manual"

    ai_smart = parse_ex_command(":ai smart")
    assert ai_smart.valid is True and ai_smart.name == "ai" and ai_smart.args == ("smart",)
    ai_chat = parse_ex_command(":ai chat")
    assert ai_chat.valid is True and ai_chat.args == ("chat",)
    assert parse_ex_command(":ai bogus").valid is False
    assert parse_ex_command(":ai").valid is False

    unknown = parse_ex_command(":foobar")
    assert unknown.valid is False
    assert "Unknown command" in unknown.error

    state = VimModalState()
    state.handle_key(":")
    assert state.mode == Mode.COMMAND
    res = state.submit_command(":hint")
    assert res.action == ActionType.EXECUTE_COMMAND
    assert res.mode == Mode.NORMAL
    assert state.mode == Mode.NORMAL
    assert res.command is not None and res.command.name == "hint"
