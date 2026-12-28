from __future__ import annotations

import sqlite3
from pathlib import Path

from songbridge.db.connection import db_session

SCHEMA_VERSION = 3


def get_user_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("PRAGMA user_version").fetchone()
    return int(row[0]) if row else 0


def set_user_version(conn: sqlite3.Connection, version: int) -> None:
    conn.execute(f"PRAGMA user_version = {int(version)}")


def _migration_1(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE COLLATE NOCASE,
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS songs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL DEFAULT '',
            copyright TEXT NOT NULL DEFAULT '',
            ccli_number TEXT NOT NULL DEFAULT '',
            category_id INTEGER NULL REFERENCES categories(id) ON DELETE SET NULL,
            tags TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            source_type TEXT NOT NULL DEFAULT 'manual',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS song_sections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            song_id INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
            section_type TEXT NOT NULL DEFAULT 'verse',
            section_label TEXT NOT NULL DEFAULT '',
            content TEXT NOT NULL DEFAULT '',
            position INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS song_slides (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            song_id INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
            section_id INTEGER NULL REFERENCES song_sections(id) ON DELETE CASCADE,
            slide_content TEXT NOT NULL DEFAULT '',
            position INTEGER NOT NULL DEFAULT 0,
            formatting_overrides TEXT NULL
        );

        CREATE TABLE IF NOT EXISTS song_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            song_id INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
            source_type TEXT NOT NULL DEFAULT '',
            source_identifier TEXT NOT NULL DEFAULT '',
            source_hash TEXT NOT NULL DEFAULT '',
            last_imported_at TEXT NULL,
            locally_modified INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS import_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL DEFAULT '',
            imported_count INTEGER NOT NULL DEFAULT 0,
            skipped_count INTEGER NOT NULL DEFAULT 0,
            updated_count INTEGER NOT NULL DEFAULT 0,
            failed_count INTEGER NOT NULL DEFAULT 0,
            import_date TEXT NOT NULL,
            report TEXT NOT NULL DEFAULT ''
        );

        CREATE INDEX IF NOT EXISTS idx_songs_title ON songs(title);
        CREATE INDEX IF NOT EXISTS idx_songs_author ON songs(author);
        CREATE INDEX IF NOT EXISTS idx_songs_category_id ON songs(category_id);
        CREATE INDEX IF NOT EXISTS idx_songs_updated_at ON songs(updated_at);
        CREATE INDEX IF NOT EXISTS idx_song_sections_song_id_position ON song_sections(song_id, position);
        CREATE INDEX IF NOT EXISTS idx_song_slides_song_id_position ON song_slides(song_id, position);
        CREATE INDEX IF NOT EXISTS idx_song_sources_song_id ON song_sources(song_id);
        CREATE INDEX IF NOT EXISTS idx_song_sources_source_type_identifier ON song_sources(source_type, source_identifier);
        """
    )


def _has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r["name"] == column for r in rows)


def _fts_available(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS __fts_probe USING fts5(x)")
        conn.execute("DROP TABLE IF EXISTS __fts_probe")
        return True
    except Exception:
        return False


def rebuild_song_fts(conn: sqlite3.Connection, song_id: int) -> None:
    if not _table_exists(conn, "songs_fts"):
        return
    conn.execute("DELETE FROM songs_fts WHERE song_id = ?", (str(song_id),))
    row = conn.execute(
        "SELECT id, title, author, tags, notes FROM songs WHERE id = ?",
        (song_id,),
    ).fetchone()
    if not row:
        return
    sections = conn.execute(
        "SELECT content FROM song_sections WHERE song_id = ? ORDER BY position ASC, id ASC",
        (song_id,),
    ).fetchall()
    lyrics = "\n".join((s["content"] or "") for s in sections)
    conn.execute(
        "INSERT INTO songs_fts(song_id, title, author, tags, notes, lyrics) VALUES (?, ?, ?, ?, ?, ?)",
        (
            str(row["id"]),
            row["title"] or "",
            row["author"] or "",
            row["tags"] or "",
            row["notes"] or "",
            lyrics,
        ),
    )


def delete_song_fts(conn: sqlite3.Connection, song_id: int) -> None:
    if not _table_exists(conn, "songs_fts"):
        return
    conn.execute("DELETE FROM songs_fts WHERE song_id = ?", (str(song_id),))


def rebuild_all_fts(conn: sqlite3.Connection) -> None:
    if not _table_exists(conn, "songs_fts"):
        return
    conn.execute("DELETE FROM songs_fts")
    rows = conn.execute("SELECT id FROM songs").fetchall()
    for row in rows:
        rebuild_song_fts(conn, int(row["id"]))


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


def _migration_2(conn: sqlite3.Connection) -> None:
    if not _has_column(conn, "songs", "last_used_at"):
        conn.execute("ALTER TABLE songs ADD COLUMN last_used_at TEXT NULL")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_songs_last_used_at ON songs(last_used_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_songs_created_at ON songs(created_at)")

    if _fts_available(conn):
        conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS songs_fts USING fts5(
                song_id UNINDEXED,
                title,
                author,
                tags,
                notes,
                lyrics
            )
            """
        )
        rebuild_all_fts(conn)


def _migration_3(conn: sqlite3.Connection) -> None:
    # Display-only preferences kept separate from song lyrics/metadata so customising
    # how a song is presented never alters the stored song or its sections.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS song_display_prefs (
            song_id INTEGER PRIMARY KEY REFERENCES songs(id) ON DELETE CASCADE,
            lines_per_slide INTEGER NULL CHECK (
                lines_per_slide IS NULL OR (lines_per_slide >= 0 AND lines_per_slide <= 12)
            ),
            updated_at TEXT NOT NULL
        )
        """
    )


MIGRATIONS = {
    1: _migration_1,
    2: _migration_2,
    3: _migration_3,
}


def migrate(db_path: Path) -> int:
    """Apply pending migrations. Returns the resulting schema version."""
    with db_session(db_path) as conn:
        current = get_user_version(conn)
        if current > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {current} is newer than this app supports ({SCHEMA_VERSION})."
            )
        while current < SCHEMA_VERSION:
            next_version = current + 1
            migration = MIGRATIONS.get(next_version)
            if migration is None:
                raise RuntimeError(f"Missing migration for schema version {next_version}.")
            migration(conn)
            set_user_version(conn, next_version)
            current = next_version
        return current
