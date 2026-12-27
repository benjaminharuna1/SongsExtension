from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from songbridge.services.category_service import CategoryService
from songbridge.services.schedule_file import load_schedule_file, save_schedule_file
from songbridge.services.song_service import SongService
from songbridge.ui.dialogs.add_songs_dialog import AddSongsToScheduleDialog
from songbridge.ui.pages.song_library_page import SongLibraryPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def test_schedule_file_roundtrip_and_validation(tmp_path: Path):
    entries = [
        {"song_id": 1, "title": "First", "author": "A"},
        {"song_id": 2, "title": "Second", "author": ""},
    ]
    path = tmp_path / "schedule.json"
    save_schedule_file(path, entries)
    assert load_schedule_file(path) == entries

    legacy = tmp_path / "legacy.json"
    legacy.write_text('[{"song_id": 3, "title": "Legacy"}, 4]', encoding="utf-8")
    loaded = load_schedule_file(legacy)
    assert loaded[0]["song_id"] == 3
    assert loaded[0]["title"] == "Legacy"
    assert loaded[1]["song_id"] == 4

    legacy_format = tmp_path / "legacy-format.json"
    legacy_format.write_text('{"format": "ewbridge-schedule", "songs": [{"song_id": 7}]}', encoding="utf-8")
    assert load_schedule_file(legacy_format)[0]["song_id"] == 7

    bad = tmp_path / "bad.json"
    bad.write_text('{"format": "something-else", "songs": []}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_schedule_file(bad)


def test_song_library_add_to_schedule_emits_signal(qapp, db_path: Path):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    song_id = songs.create_song(
        {
            "title": "Schedule Song",
            "author": "Test Author",
            "copyright": "",
            "ccli_number": "",
            "category_id": None,
            "tags": "",
            "notes": "",
            "source_type": "manual",
        },
        [{"section_type": "verse", "section_label": "Verse 1", "content": "Line one"}],
    )
    page = SongLibraryPage(songs, cats)
    emitted: list[int] = []
    page.song_added_to_schedule.connect(emitted.append)
    page.refresh()
    assert page.table.rowCount() == 1
    page.table.selectRow(0)
    page.add_selected_to_schedule()
    assert emitted == [song_id]


def test_add_songs_dialog_searches_and_returns_selected_ids(qapp, db_path: Path):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    hymns_id = cats.create_category("Hymns")
    first_id = songs.create_song(
        {
            "title": "Alpha Song",
            "author": "Author A",
            "copyright": "",
            "ccli_number": "",
            "category_id": hymns_id,
            "tags": "",
            "notes": "",
            "source_type": "manual",
        },
        [{"section_type": "verse", "section_label": "Verse 1", "content": "Alpha lyric"}],
    )
    second_id = songs.create_song(
        {
            "title": "Beta Song",
            "author": "Author B",
            "copyright": "",
            "ccli_number": "",
            "category_id": None,
            "tags": "",
            "notes": "",
            "source_type": "manual",
        },
        [{"section_type": "verse", "section_label": "Verse 1", "content": "Beta lyric"}],
    )
    dialog = AddSongsToScheduleDialog(songs, cats)
    assert dialog.list_widget.count() == 2
    assert dialog.add_btn.isEnabled() is False

    hymns_index = dialog.category_combo.findData(hymns_id)
    assert hymns_index >= 0
    dialog.category_combo.setCurrentIndex(hymns_index)
    assert dialog.list_widget.count() == 1
    assert int(dialog.list_widget.item(0).data(Qt.ItemDataRole.UserRole)) == first_id
    dialog.category_combo.setCurrentIndex(0)
    assert dialog.list_widget.count() == 2

    dialog.search_input.setText("Alpha")
    assert dialog.list_widget.count() == 1
    item = dialog.list_widget.item(0)
    item.setSelected(True)
    assert dialog.selected_song_ids() == [first_id]
    assert dialog.add_btn.isEnabled() is True

    dialog.search_input.setText("Beta")
    assert dialog.list_widget.count() == 1
    dialog.list_widget.item(0).setSelected(True)
    assert dialog.selected_song_ids() == [second_id]

    dialog.search_input.setText("")
    dialog.list_widget.clearSelection()
    dialog.list_widget.item(0).setSelected(True)
    dialog.list_widget.item(1).setSelected(True)
    assert dialog.selected_song_ids() == [first_id, second_id]
