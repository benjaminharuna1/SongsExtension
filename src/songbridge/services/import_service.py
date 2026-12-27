from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from songbridge.db.connection import connect
from songbridge.db.migrations import rebuild_song_fts
from songbridge.importers.easyworship.parser import parse_easyworship_folder


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _norm(text: str) -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"\s+", " ", text)
    return text


def _song_hash(title: str, sections_text: str, author: str = "") -> str:
    base = _norm(title) + "\n" + _norm(author) + "\n" + _norm(sections_text)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


@dataclass
class ImportResult:
    imported: int = 0
    skipped: int = 0
    updated: int = 0
    failed: int = 0
    errors: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.errors is None:
            self.errors = []


class EasyWorshipImportService:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def parse_folder(self, folder: Path) -> dict[str, Any]:
        return parse_easyworship_folder(folder)

    def _find_existing(self, conn: sqlite3.Connection, source_identifier: str, title: str, lyrics_text: str, author: str) -> sqlite3.Row | None:
        row = conn.execute(
            """
            SELECT s.id, s.title, ss.locally_modified, ss.source_hash
            FROM song_sources ss
            JOIN songs s ON s.id = ss.song_id
            WHERE ss.source_type = ? AND ss.source_identifier = ?
            LIMIT 1
            """,
            ("easyworship_db", source_identifier),
        ).fetchone()
        if row:
            return row
        title_norm = _norm(title)
        rows = conn.execute("SELECT id, title, author FROM songs").fetchall()
        for r in rows:
            if _norm(r["title"]) != title_norm:
                continue
            sec_rows = conn.execute(
                "SELECT content FROM song_sections WHERE song_id = ? ORDER BY position ASC, id ASC",
                (r["id"],),
            ).fetchall()
            existing_lyrics = "\n".join((sr["content"] or "") for sr in sec_rows)
            if _norm(existing_lyrics) == _norm(lyrics_text):
                return conn.execute(
                    "SELECT s.id, s.title, 0 as locally_modified, '' as source_hash FROM songs s WHERE s.id=?",
                    (r["id"],),
                ).fetchone()
        return None

    def import_songs(
        self,
        folder: Path,
        *,
        song_row_ids: list[int] | None = None,
        duplicate_mode: str = "skip",  # skip|replace|keep_both
    ) -> ImportResult:
        if duplicate_mode not in {"skip", "replace", "keep_both"}:
            raise ValueError("Invalid duplicate_mode")
        parsed = self.parse_folder(folder)
        songs = parsed["songs"]
        if song_row_ids is not None:
            wanted = set(song_row_ids)
            songs = [s for s in songs if int(s["source_row_id"]) in wanted]

        result = ImportResult()
        now = _utc_now()
        with connect(self.db_path) as conn:
            for song in songs:
                try:
                    source_identifier = str(song["source_row_id"])
                    title = (song.get("title") or "").strip() or f"Imported Song {source_identifier}"
                    author = (song.get("author") or "").strip()
                    copyright_text = (song.get("copyright") or "").strip()
                    tags = (song.get("tags") or "").strip()
                    notes_parts = []
                    if song.get("reference_number"):
                        notes_parts.append(f"Reference: {song['reference_number']}")
                    if song.get("administrator"):
                        notes_parts.append(f"Administrator: {song['administrator']}")
                    if song.get("warnings"):
                        notes_parts.append("Warnings: " + ", ".join(song["warnings"]))
                    notes = "\n".join(notes_parts)
                    sections = song.get("sections") or []
                    lyrics_text = "\n\n".join((sec.get("content") or "") for sec in sections)
                    source_hash = _song_hash(title, lyrics_text, author)

                    existing = self._find_existing(conn, source_identifier, title, lyrics_text, author)
                    if existing and duplicate_mode == "skip":
                        result.skipped += 1
                        continue
                    if existing and duplicate_mode == "replace":
                        if int(existing["locally_modified"] or 0) == 1:
                            result.skipped += 1
                            result.errors.append(f"Skipped locally modified song: {existing['title']}")
                            continue
                        song_id = int(existing["id"])
                        conn.execute(
                            """
                            UPDATE songs SET title=?, author=?, copyright=?, ccli_number=?, tags=?, notes=?, source_type='easyworship_db', updated_at=?
                            WHERE id=?
                            """,
                            (title, author, copyright_text, "", tags, notes, now, song_id),
                        )
                        conn.execute("DELETE FROM song_sections WHERE song_id=?", (song_id,))
                        for pos, sec in enumerate(sections):
                            conn.execute(
                                "INSERT INTO song_sections (song_id, section_type, section_label, content, position) VALUES (?,?,?,?,?)",
                                (song_id, sec.get("section_type") or "custom", sec.get("section_label") or f"Section {pos+1}", sec.get("content") or "", pos),
                            )
                        conn.execute(
                            "UPDATE song_sources SET source_hash=?, last_imported_at=?, locally_modified=0 WHERE song_id=? AND source_type='easyworship_db'",
                            (source_hash, now, song_id),
                        )
                        exists_src = conn.execute("SELECT id FROM song_sources WHERE song_id=? AND source_type='easyworship_db'", (song_id,)).fetchone()
                        if not exists_src:
                            conn.execute(
                                "INSERT INTO song_sources (song_id, source_type, source_identifier, source_hash, last_imported_at, locally_modified) VALUES (?,?,?,?,?,0)",
                                (song_id, "easyworship_db", source_identifier, source_hash, now),
                            )
                        rebuild_song_fts(conn, song_id)
                        result.updated += 1
                        continue

                    cur = conn.execute(
                        """
                        INSERT INTO songs (title, author, copyright, ccli_number, category_id, tags, notes, source_type, created_at, updated_at)
                        VALUES (?, ?, ?, '', NULL, ?, ?, 'easyworship_db', ?, ?)
                        """,
                        (title, author, copyright_text, tags, notes, now, now),
                    )
                    song_id = int(cur.lastrowid)
                    for pos, sec in enumerate(sections):
                        conn.execute(
                            "INSERT INTO song_sections (song_id, section_type, section_label, content, position) VALUES (?,?,?,?,?)",
                            (song_id, sec.get("section_type") or "custom", sec.get("section_label") or f"Section {pos+1}", sec.get("content") or "", pos),
                        )
                    conn.execute(
                        "INSERT INTO song_sources (song_id, source_type, source_identifier, source_hash, last_imported_at, locally_modified) VALUES (?,?,?,?,?,0)",
                        (song_id, "easyworship_db", source_identifier, source_hash, now),
                    )
                    rebuild_song_fts(conn, song_id)
                    result.imported += 1
                except Exception as exc:  # noqa: BLE001
                    result.failed += 1
                    result.errors.append(f"{song.get('title')}: {exc}")

            conn.execute(
                """
                INSERT INTO import_history (source, imported_count, skipped_count, updated_count, failed_count, import_date, report)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(folder),
                    result.imported,
                    result.skipped,
                    result.updated,
                    result.failed,
                    now,
                    json.dumps({"errors": result.errors[:50], "duplicate_mode": duplicate_mode, "selected_count": len(songs)}, ensure_ascii=False),
                ),
            )
            conn.commit()
        return result
