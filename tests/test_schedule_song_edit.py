from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

import pytest
from PySide6.QtWidgets import QApplication, QDialog

from songbridge.services.category_service import CategoryService
from songbridge.services.display_preference_service import DisplayPreferenceService
from songbridge.services.song_service import SongService
from songbridge.ui.dialogs.song_editor_dialog import SongEditorDialog
from songbridge.ui.pages.presentation_page import PresentationPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def _setup(db_path: Path):
    song_service = SongService(db_path)
    category_service = CategoryService(db_path)
    prefs = DisplayPreferenceService(db_path)
    song_id = song_service.create_song(
        {"title": "Original Title", "author": "Old Author", "notes": "Old notes"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": "L1\nL2\nL3\nL4\nL5"}],
    )
    return song_service, category_service, prefs, song_id


def test_editor_shows_title_by_default_and_metadata_tab_last(qapp, db_path: Path):
    song_service, category_service, prefs, song_id = _setup(db_path)
    song = song_service.get_song(song_id)
    assert song is not None
    dialog = SongEditorDialog(
        category_service,
        song=song,
        initial_lines_per_slide=2,
    )
    dialog.show()
    qapp.processEvents()
    assert dialog.tabs.tabText(0) == "Quick Edit"
    assert dialog.tabs.tabText(1) == "Section Details"
    assert dialog.tabs.tabText(2) == "Edit Song Metadata"
    assert dialog.tabs.currentIndex() == 0
    assert dialog.title_edit.isVisible()
    assert dialog.title_edit.hasFocus()
    assert dialog.title_edit.text() == "Original Title"
    assert dialog.meta_title_edit.text() == "Original Title"
    assert dialog.author_edit.text() == "Old Author"
    assert dialog.notes_edit.toPlainText() == "Old notes"
    assert dialog.lines_combo.currentData() == 2

    # Title stays in sync from either the always-visible field or the metadata tab.
    dialog.title_edit.setText("Renamed From Top")
    assert dialog.meta_title_edit.text() == "Renamed From Top"
    dialog.meta_title_edit.setText("Renamed From Metadata")
    assert dialog.title_edit.text() == "Renamed From Metadata"
    dialog.author_edit.setText("New Author")
    dialog.lines_combo.setCurrentIndex(dialog.lines_combo.findData(0))
    payload = dialog.get_payload()
    assert payload["data"]["title"] == "Renamed From Metadata"
    assert payload["data"]["author"] == "New Author"
    assert payload["display_lines_per_slide"] == 0


def test_edit_song_from_schedule_updates_song_prefs_and_slides(qapp, db_path: Path, monkeypatch: pytest.MonkeyPatch):
    song_service, category_service, prefs, song_id = _setup(db_path)
    page = PresentationPage(
        song_service,
        category_service,
        settings=None,
        display_preference_service=prefs,
    )
    assert page.edit_song_btn.isEnabled()
    assert page.add_song_to_schedule(song_id) is True
    edited_ids = []
    page.song_edited.connect(edited_ids.append)

    def fake_exec(self) -> int:
        self.meta_title_edit.setText("Edited From Schedule")
        self.author_edit.setText("Schedule Author")
        self.lines_combo.setCurrentIndex(self.lines_combo.findData(2))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(SongEditorDialog, "exec", fake_exec)

    page.edit_song_btn.click()

    song = song_service.get_song(song_id)
    assert song is not None
    assert song.title == "Edited From Schedule"
    assert song.author == "Schedule Author"
    assert song.sections[0].content == "L1\nL2\nL3\nL4\nL5"
    assert prefs.get_lines_per_slide(song_id) == 2
    assert page.schedule_list.item(0).text().startswith("1. Edited From Schedule")
    assert [s.text for s in page._slides] == ["L1\nL2", "L3\nL4", "L5"]
    assert edited_ids == [song_id]


def test_double_clicking_schedule_entry_opens_song_editor(qapp, db_path: Path, monkeypatch: pytest.MonkeyPatch):
    song_service, category_service, prefs, song_id = _setup(db_path)
    page = PresentationPage(song_service, category_service, display_preference_service=prefs)
    page.add_song_to_schedule(song_id)

    opened = []
    monkeypatch.setattr(page, "edit_selected_schedule_song", lambda: opened.append(page._current_song_id))
    page.schedule_list.itemDoubleClicked.emit(page.schedule_list.item(0))
    assert opened == [song_id]
