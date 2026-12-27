from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from songbridge.db.migrations import delete_song_fts, rebuild_song_fts
from songbridge.models.song import Song, SongSection


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_sections(sections: list[dict[str, Any]] | list[SongSection]) -> list[dict[str, str | int]]:
    normalized: list[dict[str, str | int]] = []
    for idx, section in enumerate(sections):
        if isinstance(section, SongSection):
            raw = {
                "section_type": section.section_type,
                "section_label": section.section_label,
                "content": section.content,
            }
        else:
            raw = section
        content = str(raw.get("content") or "").strip()
        label = str(raw.get("section_label") or raw.get("label") or "").strip()
        section_type = str(raw.get("section_type") or raw.get("type") or "custom").strip().lower() or "custom"
        if not label:
            label = f"Section {idx + 1}"
        if not content and len(sections) > 1:
            continue
        normalized.append(
            {
                "section_type": section_type,
                "section_label": label,
                "content": content,
                "position": idx,
            }
        )
    for i, sec in enumerate(normalized):
        sec["position"] = i
    return normalized


def _row_to_song(row: sqlite3.Row) -> Song:
    keys = set(row.keys())
    return Song(
        id=int(row["id"]),
        title=row["title"] or "",
        author=row["author"] or "",
        copyright=row["copyright"] or "",
        ccli_number=row["ccli_number"] or "",
        category_id=row["category_id"],
        category_name=row["category_name"] if "category_name" in keys else None,
        tags=row["tags"] or "",
        notes=row["notes"] or "",
        source_type=row["source_type"] or "manual",
        created_at=row["created_at"] or "",
        updated_at=row["updated_at"] or "",
        last_used_at=(row["last_used_at"] if "last_used_at" in keys else None) or None,
        sections=[],
    )


def _row_to_section(row: sqlite3.Row) -> SongSection:
    return SongSection(
        id=int(row["id"]),
        song_id=int(row["song_id"]),
        section_type=row["section_type"] or "custom",
        section_label=row["section_label"] or "",
        content=row["content"] or "",
        position=int(row["position"] or 0),
    )


def _fts_query(query: str) -> str:
    tokens = [t for t in re.findall(r"[A-Za-z0-9_']+", query.lower()) if t]
    if not tokens:
        return ""
    # prefix match tokens for friendlier search
    return " AND ".join(f'"{t.replace("\"", "")}"*' for t in tokens)


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


class SongService:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        from songbridge.db.connection import connect

        return connect(self.db_path)

    def create_song(self, data: dict[str, Any], sections: list[dict[str, Any]] | list[SongSection] | None = None) -> int:
        title = _clean_text(data.get("title"))
        if not title:
            raise ValueError("Song title is required.")
        now = _utc_now()
        normalized_sections = _normalize_sections(sections or [])
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO songs (title, author, copyright, ccli_number, category_id, tags, notes, source_type, created_at, updated_at, last_used_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title,
                    _clean_text(data.get("author")),
                    _clean_text(data.get("copyright")),
                    _clean_text(data.get("ccli_number")),
                    data.get("category_id") or None,
                    _clean_text(data.get("tags")),
                    _clean_text(data.get("notes")),
                    _clean_text(data.get("source_type")) or "manual",
                    now,
                    now,
                    data.get("last_used_at"),
                ),
            )
            song_id = int(cur.lastrowid)
            for sec in normalized_sections:
                conn.execute(
                    """
                    INSERT INTO song_sections (song_id, section_type, section_label, content, position)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (song_id, sec["section_type"], sec["section_label"], sec["content"], sec["position"]),
                )
            rebuild_song_fts(conn, song_id)
            conn.commit()
            return song_id

    def update_song(self, song_id: int, data: dict[str, Any], sections: list[dict[str, Any]] | list[SongSection] | None = None) -> None:
        title = _clean_text(data.get("title"))
        if not title:
            raise ValueError("Song title is required.")
        now = _utc_now()
        normalized_sections = _normalize_sections(sections or [])
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE songs
                SET title = ?, author = ?, copyright = ?, ccli_number = ?, category_id = ?, tags = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    title,
                    _clean_text(data.get("author")),
                    _clean_text(data.get("copyright")),
                    _clean_text(data.get("ccli_number")),
                    data.get("category_id") or None,
                    _clean_text(data.get("tags")),
                    _clean_text(data.get("notes")),
                    now,
                    song_id,
                ),
            )
            if cur.rowcount == 0:
                raise ValueError("Song not found.")
            conn.execute("DELETE FROM song_sections WHERE song_id = ?", (song_id,))
            for sec in normalized_sections:
                conn.execute(
                    """
                    INSERT INTO song_sections (song_id, section_type, section_label, content, position)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (song_id, sec["section_type"], sec["section_label"], sec["content"], sec["position"]),
                )
            rebuild_song_fts(conn, song_id)
            conn.commit()

    def delete_song(self, song_id: int) -> None:
        with self._connect() as conn:
            delete_song_fts(conn, song_id)
            conn.execute("DELETE FROM songs WHERE id = ?", (song_id,))
            conn.commit()

    def set_songs_category(self, song_ids: list[int], category_id: int | None) -> int:
        now = _utc_now()
        updated = 0
        with self._connect() as conn:
            for raw_id in song_ids:
                try:
                    song_id = int(raw_id)
                except Exception:
                    continue
                cur = conn.execute(
                    "UPDATE songs SET category_id = ?, updated_at = ? WHERE id = ?",
                    (category_id or None, now, song_id),
                )
                updated += max(0, cur.rowcount)
            conn.commit()
        return updated

    def get_song(self, song_id: int) -> Song | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT s.*, c.name AS category_name
                FROM songs s
                LEFT JOIN categories c ON c.id = s.category_id
                WHERE s.id = ?
                """,
                (song_id,),
            ).fetchone()
            if not row:
                return None
            song = _row_to_song(row)
            section_rows = conn.execute(
                """
                SELECT id, song_id, section_type, section_label, content, position
                FROM song_sections
                WHERE song_id = ?
                ORDER BY position ASC, id ASC
                """,
                (song_id,),
            ).fetchall()
            song.sections = [_row_to_section(r) for r in section_rows]
            return song

    def mark_song_used(self, song_id: int) -> None:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute("UPDATE songs SET last_used_at = ?, updated_at = updated_at WHERE id = ?", (now, song_id))
            conn.commit()

    def duplicate_song(self, song_id: int) -> int:
        original = self.get_song(song_id)
        if original is None:
            raise ValueError("Song not found.")
        data = {
            "title": f"Copy of {original.title}",
            "author": original.author,
            "copyright": original.copyright,
            "ccli_number": original.ccli_number,
            "category_id": original.category_id,
            "tags": original.tags,
            "notes": original.notes,
            "source_type": "manual",
        }
        sections = [
            {"section_type": s.section_type, "section_label": s.section_label, "content": s.content}
            for s in original.sections
        ]
        return self.create_song(data, sections)

    def _search_with_fts(self, conn: sqlite3.Connection, query: str) -> list[int] | None:
        if not _table_exists(conn, "songs_fts"):
            return None
        fts = _fts_query(query)
        if not fts:
            return []
        try:
            rows = conn.execute(
                "SELECT song_id FROM songs_fts WHERE songs_fts MATCH ? ORDER BY bm25(songs_fts)",
                (fts,),
            ).fetchall()
            return [int(r["song_id"]) for r in rows]
        except sqlite3.OperationalError:
            return None

    def list_songs(self, query: str = "", category_id: int | None = None, sort: str = "title") -> list[Song]:
        q = _clean_text(query)
        params: list[Any] = []
        where = []
        order = "s.title COLLATE NOCASE ASC, s.id DESC"
        if sort == "recent":
            order = "s.updated_at DESC, s.title COLLATE NOCASE ASC"
        elif sort == "author":
            order = "s.author COLLATE NOCASE ASC, s.title COLLATE NOCASE ASC"
        elif sort == "recent_used":
            order = "s.last_used_at IS NULL ASC, s.last_used_at DESC, s.title COLLATE NOCASE ASC"

        with self._connect() as conn:
            if q:
                fts_ids = self._search_with_fts(conn, q)
                if fts_ids is not None:
                    if not fts_ids:
                        return []
                    placeholders = ",".join("?" for _ in fts_ids)
                    where.append(f"s.id IN ({placeholders})")
                    params.extend(fts_ids)
                else:
                    like = f"%{q}%"
                    where.append(
                        """(
                            s.title LIKE ? OR s.author LIKE ? OR s.notes LIKE ? OR s.tags LIKE ?
                            OR EXISTS (
                                SELECT 1 FROM song_sections ss
                                WHERE ss.song_id = s.id AND ss.content LIKE ?
                            )
                        )"""
                    )
                    params.extend([like, like, like, like, like])

            if category_id is not None:
                where.append("s.category_id = ?")
                params.append(category_id)

            where_sql = f"WHERE {' AND '.join(where)}" if where else ""
            sql = f"""
                SELECT s.*, c.name AS category_name
                FROM songs s
                LEFT JOIN categories c ON c.id = s.category_id
                {where_sql}
                ORDER BY {order}
            """
            rows = conn.execute(sql, params).fetchall()
        return [_row_to_song(r) for r in rows]

    def count_songs(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM songs").fetchone()
        return int(row["c"]) if row else 0

    def recent_songs(self, limit: int = 10) -> list[Song]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.*, c.name AS category_name
                FROM songs s
                LEFT JOIN categories c ON c.id = s.category_id
                ORDER BY s.updated_at DESC, s.id DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
        return [_row_to_song(r) for r in rows]

    def recently_used_songs(self, limit: int = 10) -> list[Song]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.*, c.name AS category_name
                FROM songs s
                LEFT JOIN categories c ON c.id = s.category_id
                WHERE s.last_used_at IS NOT NULL
                ORDER BY s.last_used_at DESC, s.id DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
        return [_row_to_song(r) for r in rows]
