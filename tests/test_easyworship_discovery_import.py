from __future__ import annotations

import re
import shutil
from pathlib import Path

from songbridge.importers.easyworship.discovery import discover_easyworship_installations
from songbridge.services.import_service import EasyWorshipImportService


def test_discovery_finds_data_and_archive(tmp_path: Path):
    # build a fake EasyWorship layout
    root = tmp_path / "Softouch" / "Easyworship" / "Default" / "v6.1" / "Databases"
    data = root / "Data"
    arch = root / "Archive" / "2026.12.27 05.37.42 (v8.1.0.0)"
    data.mkdir(parents=True)
    arch.mkdir(parents=True)
    # copy fixture dbs
    fixture = Path(__file__).parent / "fixtures" / "easyworship" / "ew6"
    for name in ("Songs.db", "SongWords.db"):
        shutil.copy2(fixture / name, data / name)
        shutil.copy2(fixture / name, arch / name)
    (data / "version.dat").write_text("7.4.1.3\n6.5.1.0\n", encoding="utf-8")
    (arch / "version.dat").write_text("8.1.0.0\n6.5.1.0\n", encoding="utf-8")

    inst = discover_easyworship_installations([root.parent.parent.parent])  # Softouch/Easyworship
    assert len(inst) >= 2
    kinds = {(i.version, i.location_kind) for i in inst}
    assert ("7.4.1.3", "Data") in kinds
    assert ("8.1.0.0", "Archive") in kinds


def test_import_service_imports_and_skips_duplicates(db_path: Path, tmp_path: Path):
    fixture = Path(__file__).parent / "fixtures" / "easyworship" / "ew6"
    src = tmp_path / "Data"
    src.mkdir()
    for name in ("Songs.db", "SongWords.db"):
        shutil.copy2(fixture / name, src / name)

    svc = EasyWorshipImportService(db_path)
    parsed = svc.parse_folder(src)
    assert parsed["report"]["songs_extracted"] == 4

    r1 = svc.import_songs(src, duplicate_mode="skip")
    assert r1.imported == 4
    assert r1.failed == 0

    r2 = svc.import_songs(src, duplicate_mode="skip")
    assert r2.imported == 0
    assert r2.skipped == 4
