from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MIN_LINES_PER_SLIDE = 0
MAX_LINES_PER_SLIDE = 12


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def lines_option_label(lines: int | None, default: int = 4) -> str:
    """User-facing label for a lines-per-slide choice (None = use app default)."""
    if lines is None:
        return f"Use default ({default})" if default > 0 else "Use default (All lines)"
    if lines == 0:
        return "0 — All lines at once"
    return f"{lines} line{'s' if lines != 1 else ''} per slide"


def lines_options(default: int = 4) -> list[tuple[str, int | None]]:
    return [(lines_option_label(None, default), None)] + [
        (lines_option_label(n, default), n)
        for n in range(MIN_LINES_PER_SLIDE, MAX_LINES_PER_SLIDE + 1)
    ]


def _coerce_lines(value: Any) -> int | None:
    if value is None or value == "":
        return None
    message = "Lines per slide must be a whole number from 0 to 12, or blank for the app default."
    if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
        raise ValueError(message)
    try:
        lines = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(message) from exc
    if not MIN_LINES_PER_SLIDE <= lines <= MAX_LINES_PER_SLIDE:
        raise ValueError(f"Lines per slide must be between {MIN_LINES_PER_SLIDE} and {MAX_LINES_PER_SLIDE}.")
    return lines


class DisplayPreferenceService:
    """Stores display-only overrides for songs.

    Only ``song_display_prefs`` is ever written here; song titles, lyrics, sections,
    and the original EasyWorship databases are never touched.
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path

    def _connect(self):
        from songbridge.db.connection import connect

        return connect(self.db_path)

    def get_lines_per_slide(self, song_id: int) -> int | None:
        """Return the saved override, or None when the song uses the app default."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT lines_per_slide FROM song_display_prefs WHERE song_id = ?",
                (int(song_id),),
            ).fetchone()
        if not row or row["lines_per_slide"] is None:
            return None
        return int(row["lines_per_slide"])

    def set_lines_per_slide(self, song_id: int, lines_per_slide: int | None) -> None:
        """Save an override (0 = all lines at once), or clear it with None."""
        value = _coerce_lines(lines_per_slide)
        with self._connect() as conn:
            if value is None:
                conn.execute("DELETE FROM song_display_prefs WHERE song_id = ?", (int(song_id),))
            else:
                conn.execute(
                    """
                    INSERT INTO song_display_prefs (song_id, lines_per_slide, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(song_id) DO UPDATE SET
                        lines_per_slide = excluded.lines_per_slide,
                        updated_at = excluded.updated_at
                    """,
                    (int(song_id), value, _utc_now()),
                )
            conn.commit()

    def effective_lines_per_slide(self, song_id: int, default: int = 4) -> int:
        override = self.get_lines_per_slide(song_id)
        return int(default) if override is None else override
