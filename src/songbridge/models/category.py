from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Category:
    id: int
    name: str
    description: str = ""
    created_at: str = ""
