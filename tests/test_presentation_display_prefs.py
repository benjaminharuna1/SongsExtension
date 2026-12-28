from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from songbridge.config.settings import AppSettings
from songbridge.services.category_service import CategoryService
from songbridge.services.display_preference_service import DisplayPreferenceService
from songbridge.services.song_service import SongService
from songbridge.ui.dialogs.song_editor_dialog import SongEditorDialog
from songbridge.ui.pages.presentation_page import PresentationPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def _song_factory(db_path: Path, content: str = "L1\nL2\nL3\nL4\nL5") -> tuple[SongService, CategoryService, DisplayPreferenceService, int]:
    song_service = SongService(db_path)
    category_service = CategoryService(db_path)
    prefs = DisplayPreferenceService(db_path)
    song_id = song_service.create_song(
        {"title": "Display Test"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": content}],
    )
    return song_service, category_service, prefs, song_id


def _select_lines(page: PresentationPage, value: int | None) -> None:
    idx = 0 if value is None else page.song_lines_combo.findData(value)
    assert idx >= 0
    page.song_lines_combo.setCurrentIndex(idx)


def test_presentation_per_song_override_previews_and_saves(qapp, db_path: Path):
    song_service, category_service, prefs, song_id = _song_factory(db_path)
    page = PresentationPage(
        song_service,
        category_service,
        settings=AppSettings(default_lines_per_slide=4),
        display_preference_service=prefs,
    )
    emitted_defaults = []
    page.default_lines_changed.connect(emitted_defaults.append)

    assert page.add_song_to_schedule(song_id) is True
    assert page.lines_spin.value() == 4
    assert page.song_lines_combo.currentData() is None
    assert [s.text for s in page._slides] == ["L1\nL2\nL3\nL4", "L5"]

    # Changing the selector previews immediately but does not save until Save Display.
    _select_lines(page, 2)
    assert [s.text for s in page._slides] == ["L1\nL2", "L3\nL4", "L5"]
    assert page.song_lines_save_btn.isEnabled() is True
    assert prefs.get_lines_per_slide(song_id) is None

    page.song_lines_save_btn.click()
    assert prefs.get_lines_per_slide(song_id) == 2
    assert page.song_lines_save_btn.isEnabled() is False
    assert page.current_payload()["text"] == "L1\nL2"

    # 0 shows every line of the section at once.
    _select_lines(page, 0)
    assert [s.text for s in page._slides] == ["L1\nL2\nL3\nL4\nL5"]
    page.song_lines_save_btn.click()
    assert prefs.get_lines_per_slide(song_id) == 0

    # Global default changes do not disturb a song with an explicit override.
    page.lines_spin.setValue(3)
    assert emitted_defaults == [3]
    assert [s.text for s in page._slides] == ["L1\nL2\nL3\nL4\nL5"]

    # Returning to "Use default" clears the saved override.
    _select_lines(page, None)
    page.song_lines_save_btn.click()
    assert prefs.get_lines_per_slide(song_id) is None
    assert [s.text for s in page._slides] == ["L1\nL2\nL3", "L4\nL5"]
    assert "Use default (3)" in page.display_hint.text()


def test_presentation_loads_saved_override_on_song_selection(qapp, db_path: Path):
    song_service, category_service, prefs, song_id = _song_factory(db_path)
    prefs.set_lines_per_slide(song_id, 3)
    page = PresentationPage(
        song_service,
        category_service,
        settings=AppSettings(default_lines_per_slide=4),
        display_preference_service=prefs,
    )
    page.add_song_to_schedule(song_id)
    assert page.song_lines_combo.currentData() == 3
    assert [s.text for s in page._slides] == ["L1\nL2\nL3", "L4\nL5"]
    assert page.song_lines_save_btn.isEnabled() is False


def test_song_editor_exposes_display_override(qapp, db_path: Path):
    song_service, category_service, prefs, song_id = _song_factory(db_path)
    prefs.set_lines_per_slide(song_id, 2)
    song = song_service.get_song(song_id)
    assert song is not None
    dialog = SongEditorDialog(
        category_service,
        song=song,
        initial_lines_per_slide=prefs.get_lines_per_slide(song_id),
    )
    assert dialog.lines_combo.currentData() == 2
    dialog.lines_combo.setCurrentIndex(dialog.lines_combo.findData(0))
    assert dialog.get_payload()["display_lines_per_slide"] == 0


def test_split_slides_indent_under_section_headers(qapp, db_path: Path):
    song_service = SongService(db_path)
    category_service = CategoryService(db_path)
    prefs = DisplayPreferenceService(db_path)
    song_id = song_service.create_song(
        {"title": "Split Test"},
        [
            {"section_type": "verse", "section_label": "Verse 1", "content": "L1\nL2\nL3\nL4"},
            {"section_type": "chorus", "section_label": "Chorus", "content": "C1\nC2"},
        ],
    )
    page = PresentationPage(
        song_service,
        category_service,
        settings=AppSettings(default_lines_per_slide=2),
        display_preference_service=prefs,
    )
    page.add_song_to_schedule(song_id)
    pad = "\u00a0" * 4

    assert [page.slide_list.item(i).text() for i in range(page.slide_list.count())] == [
        "Verse 1",
        f"{pad}L1\n{pad}L2",
        f"\n{pad}L3\n{pad}L4",
        "Chorus",
        f"{pad}C1\n{pad}C2",
    ]
    # Section headers are display-only; clicks and arrow keys never select them.
    assert page.slide_list.item(0).flags() == Qt.ItemFlag.NoItemFlags
    page.show()
    QTest.qWait(20)
    rect = page.slide_list.visualItemRect(page.slide_list.item(0))
    QTest.mouseClick(page.slide_list.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert page._current_slide_index() == 0
    QTest.keyClick(page.slide_list, Qt.Key_Down)
    assert page._current_slide_index() == 1
    assert page.current_payload()["section"] == "Verse 1"
    assert page.current_payload()["text"] == "L3\nL4"
    assert page.preview.state()["section"] == "Verse 1"

    # Next/Prev also skip header rows between sections.
    page.next_slide()
    assert page._current_slide_index() == 2
    assert page.current_payload()["section"] == "Chorus"
    page.prev_slide()
    assert page._current_slide_index() == 1

    page.set_slide_view_mode("labels")
    assert [page.slide_list.item(i).text() for i in range(page.slide_list.count())] == [
        "Verse 1",
        f"{pad}Slide 1",
        f"\n{pad}Slide 2",
        "Chorus",
        f"{pad}Slide 3",
    ]

    # Showing all lines at once leaves one indented slide per section.
    page.set_slide_view_mode("lyrics")
    _select_lines(page, 0)
    assert [page.slide_list.item(i).text() for i in range(page.slide_list.count())] == [
        "Verse 1",
        f"{pad}L1\n{pad}L2\n{pad}L3\n{pad}L4",
        "Chorus",
        f"{pad}C1\n{pad}C2",
    ]
    assert page.current_payload()["section"] == "Verse 1"
