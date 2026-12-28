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
    part_number: int = 1  # 1-based sub-slide index within the section
    part_count: int = 1   # total sub-slides generated for the section
