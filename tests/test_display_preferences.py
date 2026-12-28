from __future__ import annotations

from pathlib import Path

import pytest

from songbridge.db.connection import connect
from songbridge.services.display_preference_service import DisplayPreferenceService
from songbridge.services.slide_service import build_slides_for_song
from songbridge.services.song_service import SongService


def _create_song(song_service: SongService) -> int:
    return song_service.create_song(
        {"title": "Test Song", "author": "Author"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": "L1\nL2\nL3\nL4\nL5"}],
    )


def test_preference_roundtrip_and_default(db_path: Path):
    prefs = DisplayPreferenceService(db_path)
    song_id = _create_song(SongService(db_path))

    assert prefs.get_lines_per_slide(song_id) is None
    assert prefs.effective_lines_per_slide(song_id, default=4) == 4

    for value in (2, 3, 0, 12, 1):
        prefs.set_lines_per_slide(song_id, value)
        assert prefs.get_lines_per_slide(song_id) == value
        assert prefs.effective_lines_per_slide(song_id, default=4) == value

    prefs.set_lines_per_slide(song_id, None)
    assert prefs.get_lines_per_slide(song_id) is None
    assert prefs.effective_lines_per_slide(song_id, default=3) == 3


def test_invalid_preference_rejected(db_path: Path):
    prefs = DisplayPreferenceService(db_path)
    song_id = _create_song(SongService(db_path))
    for bad in (-1, 13, "many", 2.5):
        with pytest.raises(ValueError):
            prefs.set_lines_per_slide(song_id, bad)


def test_preference_does_not_modify_song_or_sections(db_path: Path):
    song_service = SongService(db_path)
    prefs = DisplayPreferenceService(db_path)
    song_id = _create_song(song_service)

    def snapshot():
        with connect(db_path) as conn:
            return (
                dict(conn.execute("SELECT * FROM songs WHERE id = ?", (song_id,)).fetchone()),
                [dict(r) for r in conn.execute("SELECT * FROM song_sections WHERE song_id = ? ORDER BY id", (song_id,))],
            )

    before = snapshot()
    prefs.set_lines_per_slide(song_id, 2)
    prefs.set_lines_per_slide(song_id, 0)
    prefs.set_lines_per_slide(song_id, None)
    prefs.set_lines_per_slide(song_id, 3)
    assert snapshot() == before

    song = song_service.get_song(song_id)
    assert song is not None
    assert song.sections[0].content == "L1\nL2\nL3\nL4\nL5"
    assert [s.text for s in build_slides_for_song(song, lines_per_slide=prefs.effective_lines_per_slide(song_id, 4))] == [
        "L1\nL2\nL3",
        "L4\nL5",
    ]


def test_preference_survives_song_edit_and_cascades_on_delete(db_path: Path):
    song_service = SongService(db_path)
    prefs = DisplayPreferenceService(db_path)
    song_id = _create_song(song_service)
    prefs.set_lines_per_slide(song_id, 2)

    song = song_service.get_song(song_id)
    assert song is not None
    song_service.update_song(
        song_id,
        {"title": "Updated Title", "author": "Author"},
        [{"section_type": "chorus", "section_label": "Chorus", "content": "C1\nC2"}],
    )
    assert prefs.get_lines_per_slide(song_id) == 2

    song_service.delete_song(song_id)
    assert prefs.get_lines_per_slide(song_id) is None
    with connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) AS c FROM song_display_prefs").fetchone()["c"] == 0
