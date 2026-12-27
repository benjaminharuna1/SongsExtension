from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEDULE_FORMAT = "songbridge-schedule"
LEGACY_SCHEDULE_FORMATS = ("ewbridge-schedule",)
SCHEDULE_VERSION = 1


def build_schedule_payload(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "format": SCHEDULE_FORMAT,
        "version": SCHEDULE_VERSION,
        "saved_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "songs": entries,
    }


def save_schedule_file(path: Path, entries: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build_schedule_payload(entries), indent=2), encoding="utf-8")


def load_schedule_file(path: Path) -> list[dict[str, Any]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"Could not read schedule file: {exc}") from exc

    if isinstance(raw, list):
        entries = raw
    elif isinstance(raw, dict):
        fmt = raw.get("format")
        if fmt not in (None, SCHEDULE_FORMAT, *LEGACY_SCHEDULE_FORMATS):
            raise ValueError("Unsupported schedule file format.")
        entries = raw.get("songs")
    else:
        raise ValueError("Invalid schedule file.")

    if not isinstance(entries, list):
        raise ValueError("Schedule file does not contain a songs list.")

    normalized: list[dict[str, Any]] = []
    for item in entries:
        if isinstance(item, int):
            normalized.append({"song_id": item, "title": "", "author": ""})
        elif isinstance(item, dict):
            raw_id = item.get("song_id")
            try:
                song_id = int(raw_id) if raw_id is not None else None
            except Exception:
                song_id = None
            normalized.append(
                {
                    "song_id": song_id,
                    "title": str(item.get("title") or ""),
                    "author": str(item.get("author") or ""),
                }
            )
        else:
            raise ValueError("Schedule file contains an invalid song entry.")
    return normalized
