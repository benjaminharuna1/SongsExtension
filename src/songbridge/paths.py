from __future__ import annotations

import json
import shutil
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "SongBridge"
APP_AUTHOR = "SongBridge"
LEGACY_APP_NAME = "EasyWorship-vMix-Bridge"
LEGACY_APP_AUTHOR = "EWBridge"


def _legacy_app_data_dir() -> Path:
    return Path(user_data_dir(LEGACY_APP_NAME, LEGACY_APP_AUTHOR))


def _migrate_legacy_data(target: Path) -> None:
    if target.exists() and any(target.iterdir()):
        return
    legacy = _legacy_app_data_dir()
    if not legacy.exists() or legacy == target:
        return
    try:
        target.mkdir(parents=True, exist_ok=True)
        src_db = legacy / "ewbridge.db"
        if src_db.exists() and not (target / "songbridge.db").exists():
            shutil.copy2(src_db, target / "songbridge.db")
        for suffix in ("-wal", "-shm"):
            src_side = legacy / f"ewbridge.db{suffix}"
            if src_side.exists() and not (target / f"songbridge.db{suffix}").exists():
                shutil.copy2(src_side, target / f"songbridge.db{suffix}")

        src_settings = legacy / "settings.json"
        if src_settings.exists() and not (target / "settings.json").exists():
            try:
                raw = json.loads(src_settings.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and str(raw.get("db_path") or "") and Path(str(raw["db_path"])).name == "ewbridge.db":
                    raw["db_path"] = str(target / "songbridge.db")
                (target / "settings.json").write_text(json.dumps(raw, indent=2), encoding="utf-8")
            except Exception:
                shutil.copy2(src_settings, target / "settings.json")

        src_logs = legacy / "logs"
        if src_logs.exists():
            dest_logs = target / "logs"
            dest_logs.mkdir(parents=True, exist_ok=True)
            for item in src_logs.iterdir():
                if item.is_file():
                    name = item.name.replace("ewbridge.log", "songbridge.log")
                    dest = dest_logs / name
                    if not dest.exists():
                        shutil.copy2(item, dest)

        src_backups = legacy / "backups"
        if src_backups.exists():
            dest_backups = target / "backups"
            dest_backups.mkdir(parents=True, exist_ok=True)
            for item in src_backups.iterdir():
                if item.is_file() and not (dest_backups / item.name).exists():
                    shutil.copy2(item, dest_backups / item.name)
    except Exception:
        pass


def app_data_dir() -> Path:
    path = Path(user_data_dir(APP_NAME, APP_AUTHOR))
    _migrate_legacy_data(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return app_data_dir() / "songbridge.db"


def backups_dir() -> Path:
    path = app_data_dir() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_path() -> Path:
    return app_data_dir() / "settings.json"


def ensure_app_dirs() -> None:
    app_data_dir()
    backups_dir()
    logs_dir()
