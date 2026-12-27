from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from songbridge.models.category import Category


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _row_to_category(row: sqlite3.Row) -> Category:
    return Category(
        id=int(row["id"]),
        name=row["name"],
        description=row["description"] or "",
        created_at=row["created_at"] or "",
    )


class CategoryService:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        from songbridge.db.connection import connect

        return connect(self.db_path)

    def list_categories(self) -> list[Category]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, description, created_at FROM categories ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [_row_to_category(r) for r in rows]

    def get_category(self, category_id: int) -> Category | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, description, created_at FROM categories WHERE id = ?",
                (category_id,),
            ).fetchone()
        return _row_to_category(row) if row else None

    def create_category(self, name: str, description: str = "") -> int:
        clean = (name or "").strip()
        if not clean:
            raise ValueError("Category name is required.")
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO categories (name, description, created_at) VALUES (?, ?, ?)",
                (clean, (description or "").strip(), _utc_now()),
            )
            conn.commit()
            return int(cur.lastrowid)

    def rename_category(self, category_id: int, name: str, description: str = "") -> None:
        clean = (name or "").strip()
        if not clean:
            raise ValueError("Category name is required.")
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE categories SET name = ?, description = ? WHERE id = ?",
                (clean, (description or "").strip(), category_id),
            )
            conn.commit()
            if cur.rowcount == 0:
                raise ValueError("Category not found.")

    def delete_category(self, category_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
            conn.commit()

    def count_categories(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM categories").fetchone()
        return int(row["c"]) if row else 0
