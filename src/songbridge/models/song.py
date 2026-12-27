from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class SongSection:
    id: int | None = None
    song_id: int | None = None
    section_type: str = "verse"
    section_label: str = "Verse 1"
    content: str = ""
    position: int = 0


@dataclass(slots=True)
class Song:
    id: int
    title: str
    author: str = ""
    copyright: str = ""
    ccli_number: str = ""
    category_id: int | None = None
    category_name: str | None = None
    tags: str = ""
    notes: str = ""
    source_type: str = "manual"
    created_at: str = ""
    updated_at: str = ""
    last_used_at: str | None = None
    sections: list[SongSection] = field(default_factory=list)
