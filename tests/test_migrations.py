from __future__ import annotations

from pathlib import Path

import pytest

from songbridge.db.migrations import SCHEMA_VERSION, get_user_version, migrate
from songbridge.db.connection import connect


def test_migrate_creates_schema(tmp_path: Path) -> None:
    db = tmp_path / "fresh.db"
    version = migrate(db)
    assert version == SCHEMA_VERSION

    with connect(db) as conn:
        assert get_user_version(conn) == SCHEMA_VERSION
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    assert {"categories", "songs", "song_sections", "song_slides", "song_sources", "import_history"}.issubset(tables)


def test_migrate_is_idempotent(tmp_path: Path) -> None:
    db = tmp_path / "fresh.db"
    assert migrate(db) == SCHEMA_VERSION
    assert migrate(db) == SCHEMA_VERSION
    with connect(db) as conn:
        assert get_user_version(conn) == SCHEMA_VERSION


def test_foreign_keys_enabled(db_path: Path) -> None:
    with connect(db_path) as conn:
        fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk == 1


def test_migration_adds_last_used_and_fts(db_path: Path) -> None:
    with connect(db_path) as conn:
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(songs)").fetchall()}
        assert "last_used_at" in cols
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')").fetchall()
        }
        # FTS table should exist on standard Python/SQLite builds (Windows).
        assert "songs_fts" in tables
