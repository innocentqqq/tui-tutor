#!/usr/bin/env bash
# Portable installer for TUI Tutor (`tuitutor`) on Linux & macOS.
# Installs into an isolated virtualenv and links ~/.local/bin/tuitutor.
set -euo pipefail

REPO_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
INSTALL_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/tuitutor"
VENV_DIR="$INSTALL_HOME/venv"
BIN_DIR="$HOME/.local/bin"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 (>= 3.10) is required." >&2
    exit 1
fi

PY_OK="$(python3 -c 'import sys; print(int(sys.version_info >= (3, 10)))')"
if [ "$PY_OK" != "1" ]; then
    echo "Error: Python 3.10 or newer is required." >&2
    exit 1
fi

echo "==> Installing TUI Tutor into $VENV_DIR"
mkdir -p "$INSTALL_HOME" "$BIN_DIR"
python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install --upgrade pip >/dev/null
"$VENV_DIR/bin/pip" install "$REPO_DIR"

ln -sf "$VENV_DIR/bin/tuitutor" "$BIN_DIR/tuitutor"

echo "==> Installed: $BIN_DIR/tuitutor"
case ":$PATH:" in
    *":$BIN_DIR:"*)
        echo "==> Ready! Run 'tuitutor' from any directory."
        ;;
    *)
        echo ""
        echo "Note: $BIN_DIR is not currently in your PATH."
        echo "Add this line to your ~/.bashrc or ~/.zshrc:"
        echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
        ;;
esac
