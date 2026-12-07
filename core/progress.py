"""XDG-compliant atomic progress persistence for TUI Tutor.

Stores completed lesson IDs and the learner's last active lesson at
``${XDG_DATA_HOME:-~/.local/share}/tuitutor/progress.json``.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


def default_progress_path() -> Path:
    """Return the XDG-compliant path for saving learner progress."""
    xdg_data = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg_data) if xdg_data else (Path.home() / ".local" / "share")
    return base / "tuitutor" / "progress.json"


@dataclass
class ProgressData:
    """In-memory representation of persisted learner progress."""

    completed_lessons: set[str] = field(default_factory=set)
    last_lesson_id: Optional[str] = None
    updated_at: Optional[str] = None


class ProgressStore:
    """Loads, atomically saves, and resets learner progress on disk."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path: Path = path or default_progress_path()

    def load(self) -> ProgressData:
        """Read saved progress from disk; returns empty progress on missing/corrupt files."""
        if not self.path.is_file():
            return ProgressData()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return ProgressData()

        if not isinstance(raw, dict):
            return ProgressData()

        completed_raw = raw.get("completed_lessons", [])
        completed = (
            {str(item) for item in completed_raw if isinstance(item, str) and item.strip()}
            if isinstance(completed_raw, list)
            else set()
        )
        last_id = raw.get("last_lesson_id")
        if not isinstance(last_id, str) or not last_id.strip():
            last_id = None
        updated_at = raw.get("updated_at")
        if not isinstance(updated_at, str):
            updated_at = None

        return ProgressData(
            completed_lessons=completed,
            last_lesson_id=last_id,
            updated_at=updated_at,
        )

    def save(self, data: ProgressData) -> None:
        """Atomically persist *data* to disk (best-effort; never crashes the TUI)."""
        payload = {
            "completed_lessons": sorted(data.completed_lessons),
            "last_lesson_id": data.last_lesson_id,
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=".progress_",
                suffix=".tmp",
                dir=str(self.path.parent),
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, indent=2)
                    handle.write("\n")
                os.replace(tmp_name, self.path)
            except OSError:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        except OSError:
            pass

    def reset(self) -> ProgressData:
        """Clear all saved progress on disk and return an empty :class:`ProgressData`."""
        empty = ProgressData()
        self.save(empty)
        return empty
