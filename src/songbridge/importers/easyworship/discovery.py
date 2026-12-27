from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(slots=True)
class EasyWorshipInstallation:
    version: str
    profile: str
    location_kind: str  # Data / Archive / Other
    data_dir: Path
    songs_db: Path
    words_db: Path
    song_count: int | None = None
    source_label: str = ""

    @property
    def display_name(self) -> str:
        count = f", {self.song_count} songs" if self.song_count is not None else ""
        ver = self.version if self.version and self.version != "Unknown" else "Unknown version"
        return f"EasyWorship {ver} — {self.profile} ({self.location_kind}{count})"


DEFAULT_ROOTS = [
    Path(r"C:\Users\Public\Documents\Softouch\Easyworship"),
    Path(r"C:\Users\Public\Documents\Softouch\EasyWorship"),
    Path(r"C:\Users\Public\Softouch\Easyworship"),
    Path(r"C:\Users\Public\Softouch\EasyWorship"),
    Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Softouch" / "Easyworship",
    Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Softouch" / "EasyWorship",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Softouch" / "Easyworship",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Softouch" / "EasyWorship",
    Path(os.environ.get("APPDATA", "")) / "Softouch" / "Easyworship",
    Path(os.environ.get("APPDATA", "")) / "Softouch" / "EasyWorship",
]

SKIP_DIR_NAMES = {"datacache", "temp", "cache", "thumbnails"}


def _read_version(data_dir: Path) -> str | None:
    for name in ("version.dat", "Version.dat"):
        p = data_dir / name
        if p.exists():
            try:
                text = p.read_text(encoding="utf-8", errors="ignore").strip()
            except Exception:
                continue
            for line in text.splitlines():
                line = line.strip().strip('"').strip()
                if re.match(r"^\d+(?:\.\d+)+$", line):
                    return line
    return None


def _infer_version_from_path(path: Path) -> str | None:
    s = str(path)
    m = re.search(r"\(v([0-9]+(?:\.[0-9]+)+)\)", s, re.IGNORECASE)
    if m:
        return m.group(1)
    return None


def _profile_from_path(path: Path) -> str:
    parts = list(path.parts)
    lowered = [p.lower() for p in parts]
    for i, p in enumerate(lowered):
        if p in ("easyworship", "easy worship") and i + 1 < len(parts):
            return parts[i + 1]
    return "Default"


def _location_kind(path: Path) -> str:
    lowered = [p.lower() for p in path.parts]
    if "archive" in lowered:
        return "Archive"
    if "data" in lowered:
        return "Data"
    return "Other"


def _count_songs(songs_db: Path) -> int | None:
    try:
        conn = sqlite3.connect(f"file:{songs_db}?mode=ro", uri=True)
        try:
            row = conn.execute("SELECT COUNT(*) FROM song").fetchone()
            return int(row[0]) if row else None
        finally:
            conn.close()
    except Exception:
        return None


def _find_words_db(data_dir: Path) -> Path | None:
    for name in ("SongWords.db", "SongWords.dat", "songwords.db", "songwords.dat"):
        p = data_dir / name
        if p.exists():
            return p
    try:
        for child in data_dir.iterdir():
            if child.is_file() and child.name.lower() in ("songwords.db", "songwords.dat"):
                return child
    except Exception:
        pass
    return None


def _iter_songs_dbs(root: Path) -> list[Path]:
    if not root.exists():
        return []
    matches: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).parts) - len(root.parts)
        if depth > 8:
            dirnames[:] = []
            continue
        # prune noisy dirs
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIR_NAMES]
        lower_files = {f.lower() for f in filenames}
        if "songs.db" in lower_files:
            for f in filenames:
                if f.lower() == "songs.db":
                    matches.append(Path(dirpath) / f)
                    break
    return matches


def discover_easyworship_installations(extra_roots: list[Path] | None = None) -> list[EasyWorshipInstallation]:
    roots: list[Path] = []
    for r in list(DEFAULT_ROOTS) + list(extra_roots or []):
        if not r:
            continue
        try:
            rp = r.resolve()
        except Exception:
            rp = r
        if rp not in roots:
            roots.append(rp)
    seen: set[str] = set()
    found: list[EasyWorshipInstallation] = []
    for root in roots:
        try:
            candidates = _iter_songs_dbs(root)
        except Exception:
            continue
        for songs_db in candidates:
            data_dir = songs_db.parent
            words_db = _find_words_db(data_dir)
            if not words_db:
                continue
            key = str(songs_db).lower()
            if key in seen:
                continue
            seen.add(key)
            version = _read_version(data_dir) or _infer_version_from_path(data_dir) or "Unknown"
            profile = _profile_from_path(data_dir)
            kind = _location_kind(data_dir)
            song_count = _count_songs(songs_db)
            label = str(data_dir)
            found.append(
                EasyWorshipInstallation(
                    version=version,
                    profile=profile,
                    location_kind=kind,
                    data_dir=data_dir,
                    songs_db=songs_db,
                    words_db=words_db,
                    song_count=song_count,
                    source_label=label,
                )
            )

    def sort_key(x: EasyWorshipInstallation):
        kind_rank = 0 if x.location_kind == "Data" else (1 if x.location_kind == "Archive" else 2)
        ver = tuple(int(p) for p in re.findall(r"\d+", x.version)) or (0,)
        return (kind_rank, tuple(-n for n in ver), x.profile.lower(), str(x.data_dir).lower())

    found.sort(key=sort_key)
    return found
