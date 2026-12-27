from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog

from songbridge.services.category_service import CategoryService
from songbridge.services.song_service import SongService
from songbridge.ui.pages.categories_page import CategoriesPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def _song_data(title: str, category_id: int | None = None) -> dict:
    return {
        "title": title,
        "author": "Test Author",
        "copyright": "",
        "ccli_number": "",
        "category_id": category_id,
        "tags": "",
        "notes": "",
        "source_type": "manual",
    }


def test_categories_page_lists_category_songs_and_adds_songs(qapp, db_path: Path, monkeypatch: pytest.MonkeyPatch):
    cats = CategoryService(db_path)
    songs = SongService(db_path)
    hymns = cats.create_category("Hymns")
    praise = cats.create_category("Praise")
    hymn_one = songs.create_song(_song_data("Hymn One", hymns), [{"section_type": "verse", "section_label": "Verse 1", "content": "A"}])
    hymn_two = songs.create_song(_song_data("Hymn Two", hymns), [{"section_type": "verse", "section_label": "Verse 1", "content": "B"}])
    praise_one = songs.create_song(_song_data("Praise One", praise), [{"section_type": "verse", "section_label": "Verse 1", "content": "C"}])
    uncategorized = songs.create_song(_song_data("New Praise Song"), [{"section_type": "verse", "section_label": "Verse 1", "content": "D"}])

    page = CategoriesPage(cats, songs)
    page.refresh()
    assert page.list_widget.count() == 2
    assert page.add_songs_btn.isEnabled() is True
    # First category alphabetically is Hymns.
    assert page.list_widget.item(0).text() == "Hymns"
    assert page.songs_list.count() == 2
    assert page.songs_header.text() == 'Songs in "Hymns"'
    assert {page.songs_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(2)} == {hymn_one, hymn_two}

    # Select Praise -> shows only its song.
    praise_row = next(i for i in range(page.list_widget.count()) if page.list_widget.item(i).text() == "Praise")
    page.list_widget.setCurrentRow(praise_row)
    assert page.songs_header.text() == 'Songs in "Praise"'
    assert page.songs_list.count() == 1
    assert int(page.songs_list.item(0).data(Qt.ItemDataRole.UserRole)) == praise_one

    class FakeDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, song_service, category_service, category_name, parent=None):
            self.category_name = category_name

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected_song_ids(self):
            return [hymn_one, uncategorized]

    monkeypatch.setattr(
        "songbridge.ui.pages.categories_page.AddSongsToCategoryDialog",
        FakeDialog,
    )
    page.add_songs_to_category()
    assert songs.get_song(hymn_one).category_id == praise
    assert songs.get_song(uncategorized).category_id == praise
    assert page.songs_list.count() == 3
    assert "Added 2 song(s)" in page.feedback_label.text()


def test_categories_page_creates_and_selects_category(qapp, db_path: Path, monkeypatch: pytest.MonkeyPatch):
    cats = CategoryService(db_path)
    songs = SongService(db_path)
    page = CategoriesPage(cats, songs)
    page.refresh()
    assert page.list_widget.count() == 0
    assert page.add_songs_btn.isEnabled() is False

    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("Youth", True))
    page.add_category()
    assert [c.name for c in cats.list_categories()] == ["Youth"]
    assert page.list_widget.count() == 1
    assert page.list_widget.currentItem().text() == "Youth"
    assert page.songs_header.text() == 'Songs in "Youth"'
