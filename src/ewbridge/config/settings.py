from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ewbridge.paths import db_path, settings_path


@dataclass
class AppSettings:
    db_path: str = ""
    window_width: int = 1280
    window_height: int = 800
    theme: str = "dark"

    def resolved_db_path(self) -> Path:
        value = (self.db_path or "").strip()
        return Path(value) if value else db_path()


def _defaults() -> AppSettings:
    return AppSettings(db_path=str(db_path()))


def load_settings(path: Path | None = None) -> AppSettings:
    target = path or settings_path()
    defaults = _defaults()
    if not target.exists():
        save_settings(defaults, target)
        return defaults
    try:
        raw: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        # Corrupt settings should not block startup; fall back safely.
        return defaults
    data = asdict(defaults)
    for key in data:
        if key in raw and raw[key] is not None:
            data[key] = raw[key]
    return AppSettings(**data)


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
