from __future__ import annotations

import re
from typing import Any

SECTION_LABELS = [
    "Verse 1", "Verse 2", "Verse 3", "Verse 4",
    "Chorus", "Chorus 2",
    "Pre-Chorus", "Bridge", "Tag", "Ending", "Intro", "Outro",
]

_TYPE_MAP = {
    "verse": "verse",
    "chorus": "chorus",
    "pre-chorus": "pre-chorus",
    "prechorus": "pre-chorus",
    "bridge": "bridge",
    "tag": "tag",
    "ending": "ending",
    "outro": "outro",
    "intro": "intro",
}

_SLASH_LABEL_RE = re.compile(r"^\s*/\s*(.*?)\s*$")
_PLAIN_LABEL_RE = re.compile(
    r"^(verse\s*\d*|chorus\s*\d*|bridge\s*\d*|pre[- ]?chorus\s*\d*|tag\s*\d*|ending\s*\d*|intro\s*\d*|outro\s*\d*)\s*:?\s*$",
    re.IGNORECASE,
)
_PLACEHOLDER_RE = re.compile(r"^\s*\[(?:section label|add section label|label|untitled section)\]\s*$", re.IGNORECASE)
PLACEHOLDER_LABEL = "[Section label]"


def infer_section_type(label: str) -> str:
    lower = (label or "").strip().lower()
    for key, value in _TYPE_MAP.items():
        if lower.startswith(key):
            return value
    return "custom" if lower else "custom"


def _parse_label_line(line: str) -> str | None:
    if _PLACEHOLDER_RE.match(line):
        return ""
    m = _SLASH_LABEL_RE.match(line)
    if m:
        return m.group(1).strip()  # may be empty => placeholder
    m = _PLAIN_LABEL_RE.match(line)
    if m:
        return m.group(1).strip()
    return None


def is_section_label_line(line: str) -> bool:
    return _parse_label_line(line) is not None


def parse_quick_lyrics(text: str) -> list[dict[str, str]]:
    """Parse quick-edit lyrics text into section dicts.

    Rules:
    - A line starting with '/' is a section label marker. '/' alone means an unnamed section.
    - A plain label line like 'Verse 1' or 'Chorus:' is also treated as a marker.
    - If markers are present, they define sections; blank lines are preserved inside sections.
    - If no markers are present, split on blank-line breaks into sections and auto-label as Verse 1..N.
    """
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")
    has_markers = any(_parse_label_line(line) is not None for line in lines)

    sections: list[dict[str, str]] = []

    if has_markers:
        current_label: str | None = None
        current_lines: list[str] = []
        saw_marker = False

        def flush() -> None:
            nonlocal current_label, current_lines
            content = "\n".join(current_lines).strip("\n").strip()
            label = (current_label or "").strip()
            if content or current_label is not None:
                sections.append({
                    "section_type": infer_section_type(label) if label else "custom",
                    "section_label": label,
                    "content": content,
                })
            current_label = None
            current_lines = []

        for line in lines:
            marker = _parse_label_line(line)
            if marker is not None:
                if saw_marker or any(l.strip() for l in current_lines):
                    flush()
                current_label = marker
                current_lines = []
                saw_marker = True
            else:
                current_lines.append(line)
        if saw_marker or any(l.strip() for l in current_lines):
            flush()
    else:
        blocks: list[str] = []
        current: list[str] = []
        for line in lines:
            if line.strip() == "":
                if current:
                    blocks.append("\n".join(current).strip())
                    current = []
            else:
                current.append(line.rstrip())
        if current:
            blocks.append("\n".join(current).strip())
        for i, block in enumerate(blocks):
            # No explicit labels provided: use an empty placeholder label so the user can name it later.
            sections.append({"section_type": "custom", "section_label": "", "content": block})

    cleaned = [s for s in sections if s.get("content") or str(s.get("section_label") or "").strip() != ""]
    if not cleaned and sections:
        cleaned = [s for s in sections if s.get("content")]
    if not cleaned and sections:
        cleaned = sections
    return cleaned


def sections_to_quick_text(sections: list[dict[str, Any]] | list[Any]) -> str:
    parts: list[str] = []
    for i, sec in enumerate(sections):
        if isinstance(sec, dict):
            label = str(sec.get("section_label") or sec.get("label") or "").strip()
            content = str(sec.get("content") or "")
        else:
            label = str(getattr(sec, "section_label", None) or "").strip()
            content = str(getattr(sec, "content", None) or "")
        # show label without slash; empty label becomes a placeholder marker
        header = label if label else PLACEHOLDER_LABEL
        block = f"{header}\n{content}".rstrip()
        parts.append(block)
    return "\n\n".join(parts).strip() + ("\n" if parts else "")


def next_label_suggestion(existing_labels: list[str]) -> str:
    existing_lower = {l.strip().lower() for l in existing_labels if l and l.strip()}
    for label in SECTION_LABELS:
        if label.lower() not in existing_lower:
            return label
    n = 1
    while True:
        cand = f"Verse {n}"
        if cand.lower() not in existing_lower:
            return cand
        n += 1
