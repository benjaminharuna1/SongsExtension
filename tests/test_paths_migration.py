from __future__ import annotations

import json
from pathlib import Path

from songbridge.paths import _migrate_legacy_data

import pytest


def test_migrate_legacy_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    (legacy / "ewbridge.db").write_bytes(b"db-content")
    (legacy / "ewbridge.db-wal").write_bytes(b"wal")
    (legacy / "settings.json").write_text(
        json.dumps({"db_path": str(legacy / "ewbridge.db"), "server_port": 8765}),
        encoding="utf-8",
    )
    logs = legacy / "logs"
    logs.mkdir()
    (logs / "ewbridge.log").write_text("legacy log", encoding="utf-8")
    backups = legacy / "backups"
    backups.mkdir()
    (backups / "backup1.db").write_bytes(b"backup")

    monkeypatch.setattr("songbridge.paths._legacy_app_data_dir", lambda: legacy)
    target = tmp_path / "SongBridge"
    _migrate_legacy_data(target)

    assert (target / "songbridge.db").read_bytes() == b"db-content"
    assert (target / "songbridge.db-wal").read_bytes() == b"wal"
    settings = json.loads((target / "settings.json").read_text(encoding="utf-8"))
    assert settings["db_path"] == str(target / "songbridge.db")
    assert (target / "logs" / "songbridge.log").read_text(encoding="utf-8") == "legacy log"
    assert (target / "backups" / "backup1.db").read_bytes() == b"backup"

    # Existing new data is never overwritten by a second migration.
    (target / "songbridge.db").write_bytes(b"new-content")
    _migrate_legacy_data(target)
    assert (target / "songbridge.db").read_bytes() == b"new-content"
