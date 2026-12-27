from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


SECTION_RE = re.compile(
    r"^(verse\s*\d*|chorus\s*\d*|bridge\s*\d*|pre[- ]?chorus\s*\d*|tag\s*\d*|ending\s*\d*|intro\s*\d*|outro\s*\d*)\s*$",
    re.IGNORECASE,
)


@dataclass
class ParsedSection:
    section_type: str
    section_label: str
    content: str


@dataclass
class ParsedSong:
    source_row_id: int
    title: str
    author: str = ""
    copyright: str = ""
    administrator: str = ""
    reference_number: str = ""
    tags: str = ""
    description: str = ""
    sections: list[ParsedSection] = field(default_factory=list)
    raw_lyrics: str = ""
    warnings: list[str] = field(default_factory=list)


def _decode_hex_bytes(data: bytes, encoding: str = "cp1252") -> str:
    return data.decode(encoding, errors="replace")


def rtf_to_text(rtf: str) -> str:
    """Best-effort RTF to plain text converter.

    Handles the EasyWorship RTF patterns seen in fixtures: \\par, \\line, \\'hh,
    \\uN?, and ignores formatting/group metadata. Not a full RTF parser.
    """
    if not rtf:
        return ""
    i = 0
    n = len(rtf)
    out: list[str] = []
    stack: list[dict[str, Any]] = [{"skip": False, "ignorable": False}]
    uc_skip = 1
    cur_uc_skip = 1

    def current_skip() -> bool:
        return bool(stack[-1].get("skip"))

    while i < n:
        ch = rtf[i]
        if ch == "{":
            stack.append({"skip": current_skip(), "ignorable": False})
            i += 1
            # check for ignorable destination {\*
            if i < n and rtf[i] == "*":
                stack[-1]["ignorable"] = True
                stack[-1]["skip"] = True
                i += 1
            continue
        if ch == "}":
            if len(stack) > 1:
                stack.pop()
            i += 1
            continue
        if ch == "\r" or ch == "\n":
            i += 1
            continue
        if ch != "\\":
            if not current_skip():
                out.append(ch)
            i += 1
            continue

        # control word/symbol
        i += 1
        if i >= n:
            break
        cw = rtf[i]
        if cw in "\\{}":
            if not current_skip():
                out.append(cw)
            i += 1
            continue
        if cw == "\n" or cw == "\r":
            i += 1
            continue
        if cw == "'":
            # hex byte \'hh
            hex_part = rtf[i + 1 : i + 3]
            if len(hex_part) == 2 and re.fullmatch(r"[0-9a-fA-F]{2}", hex_part):
                if not current_skip():
                    b = bytes([int(hex_part, 16)])
                    out.append(_decode_hex_bytes(b))
                i += 3
            else:
                i += 1
            continue

        # control word letters
        m = re.match(r"[a-zA-Z]+", rtf[i:])
        if not m:
            # unknown symbol, skip it
            i += 1
            continue
        word = m.group(0)
        i += m.end()
        # optional numeric parameter
        num_match = re.match(r"-?\d+", rtf[i:])
        num = None
        if num_match:
            num = int(num_match.group(0))
            i += num_match.end()
        # optional space delimiter
        if i < n and rtf[i] == " ":
            i += 1

        if word in ("fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "pntxtb", "pntxta", "pntext"):
            stack[-1]["skip"] = True
            continue
        if word == "pnseclvl" or word.startswith("pnseclvl"):
            stack[-1]["skip"] = True
            continue
        if current_skip():
            continue
        if word == "par" or word == "line":
            out.append("\n")
        elif word == "tab":
            out.append("\t")
        elif word == "u" and num is not None:
            # unicode char, may be negative
            code = num + 65536 if num < 0 else num
            try:
                out.append(chr(code))
            except ValueError:
                pass
            # skip following uc_skip replacement chars
            for _ in range(uc_skip):
                if i < n and rtf[i] == " ":
                    # sometimes replacement is space-delimited, don't consume extra text char
                    pass
                if i < n and rtf[i] == "\\":
                    # escaped replacement like \'xx
                    if i + 1 < n and rtf[i + 1] == "'":
                        i += 4  # \ ' h h
                        continue
                if i < n and rtf[i] not in "\\{}":
                    i += 1
                else:
                    break
        elif word == "uc" and num is not None:
            uc_skip = max(0, num)
        elif word in ("pard", "plain", "s", "f", "fs", "cf", "cb", "ql", "qr", "qc", "qj", "li", "fi", "ri", "sb", "sl", "sa"):
            # formatting - ignore
            pass
        else:
            # unknown control word - ignore
            pass

    text = "".join(out)
    # normalize line endings / whitespace
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # remove trailing spaces on lines
    lines = [ln.rstrip() for ln in text.split("\n")]
    # collapse 3+ blank lines
    cleaned: list[str] = []
    blank = 0
    for ln in lines:
        if ln.strip() == "":
            blank += 1
            if blank <= 2:
                cleaned.append("")
        else:
            blank = 0
            cleaned.append(ln)
    return "\n".join(cleaned).strip()


def _classify_section_label(label: str) -> str:
    lower = label.strip().lower()
    if lower.startswith("verse"):
        return "verse"
    if lower.startswith("chorus"):
        return "chorus"
    if lower.startswith("bridge"):
        return "bridge"
    if lower.startswith("pre-chorus") or lower.startswith("prechorus"):
        return "pre-chorus"
    if lower.startswith("tag"):
        return "tag"
    if lower.startswith("ending") or lower.startswith("outro"):
        return "ending"
    if lower.startswith("intro"):
        return "intro"
    return "custom"


def parse_sections_from_text(text: str) -> list[ParsedSection]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    sections: list[ParsedSection] = []
    current_label: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_label, current_lines
        if current_label is None and not any(l.strip() for l in current_lines):
            current_lines = []
            return
        label = current_label or "Verse 1"
        content = "\n".join(current_lines).strip()
        sections.append(ParsedSection(_classify_section_label(label), label, content))
        current_label = None
        current_lines = []

    for raw in lines:
        line = raw.strip()
        if SECTION_RE.match(line):
            # flush previous
            if current_label is not None or any(l.strip() for l in current_lines):
                flush()
            current_label = line.strip()
            current_lines = []
            continue
        current_lines.append(raw.rstrip())

    if current_label is not None or any(l.strip() for l in current_lines):
        flush()

    # if no labeled sections found but text exists, return one section
    if not sections and text.strip():
        sections = [ParsedSection("verse", "Verse 1", text.strip())]
    return sections


def detect_easyworship_db_pair(folder: Path) -> tuple[Path, Path]:
    songs = folder / "Songs.db"
    words = folder / "SongWords.db"
    if songs.exists() and words.exists():
        return songs, words
    # case-insensitive / alternate names
    candidates = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}
    songs = candidates.get("songs.db")
    words = candidates.get("songwords.db") or candidates.get("songwords.dat")
    if songs and words:
        return songs, words
    raise FileNotFoundError(
        f"Could not find EasyWorship Songs.db and SongWords.db/SongWords.dat in {folder}"
    )


def inspect_schema(db_path: Path) -> dict[str, Any]:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        tables = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        out = []
        for t in tables:
            cols = conn.execute(f"PRAGMA table_info([{t['name']}])").fetchall()
            out.append(
                {
                    "name": t["name"],
                    "sql": t["sql"],
                    "columns": [{"name": c["name"], "type": c["type"]} for c in cols],
                }
            )
        return {"path": str(db_path), "tables": out}
    finally:
        conn.close()


def parse_easyworship_folder(folder: Path) -> dict[str, Any]:
    songs_db, words_db = detect_easyworship_db_pair(folder)
    songs_schema = inspect_schema(songs_db)
    words_schema = inspect_schema(words_db)

    songs_conn = sqlite3.connect(f"file:{songs_db}?mode=ro", uri=True)
    songs_conn.row_factory = sqlite3.Row
    words_conn = sqlite3.connect(f"file:{words_db}?mode=ro", uri=True)
    words_conn.row_factory = sqlite3.Row

    parsed: list[ParsedSong] = []
    errors: list[dict[str, Any]] = []
    try:
        song_rows = songs_conn.execute("SELECT rowid, * FROM song ORDER BY rowid").fetchall()
        for row in song_rows:
            try:
                song_id = int(row["rowid"])
                words_row = words_conn.execute(
                    "SELECT rowid, words FROM word WHERE song_id = ? ORDER BY rowid LIMIT 1",
                    (song_id,),
                ).fetchone()
                raw_words = (words_row["words"] if words_row else "") or ""
                text = rtf_to_text(raw_words)
                sections = parse_sections_from_text(text)
                warnings: list[str] = []
                if not words_row:
                    warnings.append("missing_lyrics")
                if not (row["title"] or "").strip():
                    warnings.append("missing_title")
                parsed_song = ParsedSong(
                    source_row_id=song_id,
                    title=(row["title"] or "").strip(),
                    author=(row["author"] or "").strip(),
                    copyright=(row["copyright"] or "").strip(),
                    administrator=(row["administrator"] or "").strip() if "administrator" in row.keys() else "",
                    reference_number=(row["reference_number"] or "").strip() if "reference_number" in row.keys() else "",
                    tags=(row["tags"] or "").strip() if "tags" in row.keys() else "",
                    description=(row["description"] or "").strip() if "description" in row.keys() else "",
                    sections=sections,
                    raw_lyrics=text,
                    warnings=warnings,
                )
                parsed.append(parsed_song)
            except Exception as exc:  # noqa: BLE001
                errors.append({"song_rowid": row["rowid"] if row else None, "error": str(exc)})
    finally:
        songs_conn.close()
        words_conn.close()

    report = {
        "source_folder": str(folder),
        "songs_db": str(songs_db),
        "words_db": str(words_db),
        "songs_detected": len(parsed) + len(errors),
        "songs_extracted": len(parsed),
        "songs_with_missing_lyrics": sum(1 for s in parsed if "missing_lyrics" in s.warnings),
        "songs_with_missing_metadata": sum(1 for s in parsed if not s.author and not s.copyright),
        "songs_with_errors": len(errors),
        "errors": errors,
        "sample": [asdict(parsed[0])] if parsed else None,
    }
    return {
        "report": report,
        "songs_schema": songs_schema,
        "words_schema": words_schema,
        "songs": [asdict(s) for s in parsed],
    }
