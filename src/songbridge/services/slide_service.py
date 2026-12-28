from __future__ import annotations

import re

from songbridge.models.song import Song, SongSection
from songbridge.models.slide import Slide

_PLACEHOLDER_LABELS = {
    "",
    "[section label]",
    "[add section label]",
    "[label]",
    "[untitled section]",
}
_AUTO_SECTION_LABEL_RE = re.compile(r"^section(\s+\d+)?$", re.IGNORECASE)


def section_explicit_label(label: str) -> str:
    clean = (label or "").strip()
    if clean.lower() in _PLACEHOLDER_LABELS or _AUTO_SECTION_LABEL_RE.match(clean):
        return ""
    return clean


def _first_content_line(content: str) -> str:
    for line in (content or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.strip():
            return line.strip()
    return ""


def section_display_label(label: str, content: str = "") -> str:
    explicit = section_explicit_label(label)
    if explicit:
        return explicit
    return _first_content_line(content)


def _split_section_text(text: str, lines_per_slide: int = 4) -> list[str]:
    raw_lines = [ln.rstrip() for ln in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    # preserve intentional blank lines as separators but also allow chunking
    blocks: list[list[str]] = []
    current: list[str] = []
    for ln in raw_lines:
        if ln.strip() == "":
            if current:
                blocks.append(current)
                current = []
            continue
        current.append(ln)
    if current:
        blocks.append(current)
    if not blocks:
        return ["" ]

    chunks: list[str] = []
    try:
        max_lines = int(lines_per_slide)
    except (TypeError, ValueError):
        max_lines = 4
    if max_lines <= 0:
        # 0 means show all lines of this section at once; blank lines are spacing only.
        combined = "\n".join(line for block in blocks for line in block).strip()
        return [combined] if combined else [""]
    for block in blocks:
        for i in range(0, len(block), max_lines):
            chunk = "\n".join(block[i:i + max_lines]).strip()
            if chunk:
                chunks.append(chunk)
    return chunks or ["" ]


def build_slides_for_song(song: Song, lines_per_slide: int = 4) -> list[Slide]:
    slides: list[Slide] = []
    idx = 0
    for sec in song.sections:
        chunks = _split_section_text(sec.content, lines_per_slide=lines_per_slide)
        explicit = section_explicit_label(sec.section_label)
        label = explicit or _first_content_line(sec.content) or "Section"
        for chunk in chunks:
            slides.append(
                Slide(
                    index=idx,
                    song_id=song.id,
                    section_label=label,
                    section_type=sec.section_type or "custom",
                    text=chunk,
                    section_has_label=bool(explicit),
                )
            )
            idx += 1
    if not slides:
        slides.append(Slide(index=0, song_id=song.id, section_label="Empty", section_type="custom", text=""))
    return slides
