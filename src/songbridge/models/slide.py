from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Slide:
    index: int
    song_id: int
    section_label: str
    section_type: str
    text: str
    section_has_label: bool = True
