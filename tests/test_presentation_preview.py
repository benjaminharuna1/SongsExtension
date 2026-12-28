from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QApplication, QDialog, QFileDialog, QMessageBox

from songbridge.config.settings import AppSettings, display_config_from_settings
from songbridge.services.category_service import CategoryService
from songbridge.services.song_service import SongService
from songbridge.ui.live_preview import LiveDisplayPreview
from songbridge.ui.pages.presentation_page import PresentationPage, SmoothScrollListWidget


def _create_song(songs: SongService, title: str, content: str = "Line one\nLine two") -> int:
    return songs.create_song(
        {
            "title": title,
            "author": "Test Author",
            "copyright": "Public Domain",
            "ccli_number": "",
            "category_id": None,
            "tags": "",
            "notes": "",
            "source_type": "manual",
        },
        [{"section_type": "verse", "section_label": "Verse 1", "content": content}],
    )


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def test_presentation_page_preview_tracks_live_slide_and_settings(qapp, db_path: Path):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    song_id = _create_song(songs, "Preview Song")

    settings = AppSettings(show_title=True, show_section_label=False, target_width_px=1600, target_height_px=900, safe_margin_top_pct=12)
    page = PresentationPage(songs, cats, server_url="http://127.0.0.1:8765/display", settings=settings)
    assert page.schedule_list.count() == 0
    assert page.add_song_to_schedule(song_id) is True
    assert page.schedule_list.count() == 1

    state = page.preview.state()
    assert state["title"] == "Preview Song"
    assert state["section"] == "Verse 1"
    assert state["text"] == "Line one\nLine two"
    assert state["config"]["show_section_label"] is False
    assert state["config"]["target_width_px"] == 1600
    assert state["config"]["target_height_px"] == 900
    assert state["config"]["safe_margin_top_pct"] == 12

    new_settings = AppSettings(**vars(settings))
    new_settings.safe_margin_top_pct = 20
    page.set_display_settings(new_settings)
    state2 = page.preview.state()
    assert state2["text"] == "Line one\nLine two"
    assert state2["config"]["safe_margin_top_pct"] == 20

    page.clear_live()
    state3 = page.preview.state()
    assert state3["text"] == ""
    assert state3["config"]["safe_margin_top_pct"] == 20


def test_schedule_add_remove_save_open_roundtrip(qapp, db_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    first_id = _create_song(songs, "First Song", "First one\nFirst two")
    second_id = _create_song(songs, "Second Song", "Second one\nSecond two")

    page = PresentationPage(songs, cats, settings=AppSettings())
    assert page.add_song_to_schedule(first_id) is True
    assert page.add_song_to_schedule(second_id) is True
    assert page.schedule_count() == 2
    assert [page.schedule_list.item(i).text().split(". ", 1)[1].split(" — ")[0] for i in range(2)] == ["First Song", "Second Song"]
    assert page.preview.state()["title"] == "Second Song"

    # Reorder: move second song up.
    page.schedule_list.setCurrentRow(1)
    page.move_schedule_up()
    assert [page.schedule_list.item(i).text().split(". ", 1)[1].split(" — ")[0] for i in range(2)] == ["Second Song", "First Song"]
    assert page.preview.state()["title"] == "Second Song"

    # Remove currently selected song (now at row 0).
    page.schedule_list.setCurrentRow(0)
    page.remove_selected_schedule_song()
    assert page.schedule_count() == 1
    assert page.preview.state()["title"] == "First Song"

    # Save current schedule to a file.
    save_path = tmp_path / "schedule.json"
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: None)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: None)
    monkeypatch.setattr(QMessageBox, "critical", lambda *args, **kwargs: None)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(save_path), "Presentation files (*.json)"))
    page.save_schedule_file()
    data = json.loads(save_path.read_text(encoding="utf-8"))
    assert data["format"] == "songbridge-schedule"
    assert [entry["song_id"] for entry in data["songs"]] == [first_id]
    assert data["songs"][0]["title"] == "First Song"

    # Load the saved schedule into a fresh page.
    page2 = PresentationPage(songs, cats, settings=AppSettings())
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(save_path), "Presentation files (*.json)"))
    page2.open_schedule_file()
    assert page2.schedule_count() == 1
    assert page2.preview.state()["title"] == "First Song"

    # Add a second song back, save, and load both songs in order.
    page2.add_song_to_schedule(second_id)
    save_path2 = tmp_path / "schedule2.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(save_path2), "Presentation files (*.json)"))
    page2.save_schedule_file()
    data2 = json.loads(save_path2.read_text(encoding="utf-8"))
    assert [entry["song_id"] for entry in data2["songs"]] == [first_id, second_id]

    page3 = PresentationPage(songs, cats, settings=AppSettings())
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(save_path2), "Presentation files (*.json)"))
    page3.open_schedule_file()
    assert page3.schedule_count() == 2
    assert page3.preview.state()["title"] == "First Song"
    assert [page3.schedule_list.item(i).text().split(". ", 1)[1].split(" — ")[0] for i in range(2)] == ["First Song", "Second Song"]

    # Fallback matching by title/author when the saved song id no longer exists.
    ids, missing = page3._resolve_schedule_entries(
        [{"song_id": 999999, "title": "Second Song", "author": "Test Author"}]
    )
    assert ids == [second_id]
    assert missing == 0


def test_open_add_songs_dialog_adds_selected_songs(qapp, db_path: Path, monkeypatch: pytest.MonkeyPatch):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    first_id = _create_song(songs, "First Song", "First one\nFirst two")
    second_id = _create_song(songs, "Second Song", "Second one\nSecond two")

    page = PresentationPage(songs, cats, settings=AppSettings())

    class FakeDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, song_service, category_service=None, parent=None):
            self.song_service = song_service
            self.category_service = category_service

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected_song_ids(self):
            return [first_id, second_id]

    monkeypatch.setattr(
        "songbridge.ui.pages.presentation_page.AddSongsToScheduleDialog",
        FakeDialog,
    )
    page.open_add_songs_dialog()
    assert page.schedule_count() == 2
    assert [page.schedule_list.item(i).text().split(". ", 1)[1].split(" — ")[0] for i in range(2)] == ["First Song", "Second Song"]
    assert "Added 2 song(s)" in page.schedule_hint.text()
    # The last added song is selected so it is ready to present.
    assert page.preview.state()["title"] == "Second Song"


def test_slide_list_view_mode_and_unlabeled_fallback(qapp, db_path: Path):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    song_id = songs.create_song(
        {
            "title": "Slides Song",
            "author": "Test Author",
            "copyright": "",
            "ccli_number": "",
            "category_id": None,
            "tags": "",
            "notes": "",
            "source_type": "manual",
        },
        [
            {"section_type": "verse", "section_label": "Verse 1", "content": "Labeled line one\nLabeled line two"},
            {"section_type": "custom", "section_label": "", "content": "Unlabeled first line\nUnlabeled second line"},
        ],
    )
    page = PresentationPage(songs, cats, settings=AppSettings())
    page.add_song_to_schedule(song_id)
    pad = "\u00a0" * 4
    assert [page.slide_list.item(i).text() for i in range(page.slide_list.count())] == [
        "Verse 1",
        f"{pad}Labeled line one\n{pad}Labeled line two",
        "Unlabeled first line",
        f"{pad}Unlabeled first line\n{pad}Unlabeled second line",
    ]

    page.set_slide_view_mode("labels")
    assert [page.slide_list.item(i).text() for i in range(page.slide_list.count())] == [
        "Verse 1",
        f"{pad}Slide 1",
        "Unlabeled first line",
        f"{pad}Slide 2",
    ]

    page.slide_list.setCurrentRow(3)
    assert page.current_payload()["section"] == "Unlabeled first line"
    assert page.preview.state()["section"] == "Unlabeled first line"

    page.set_slide_view_mode("lyrics")
    assert [page.slide_list.item(i).text() for i in range(page.slide_list.count())] == [
        "Verse 1",
        f"{pad}Labeled line one\n{pad}Labeled line two",
        "Unlabeled first line",
        f"{pad}Unlabeled first line\n{pad}Unlabeled second line",
    ]


def test_slide_list_scrolling_is_stable(qapp, db_path: Path):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    sections = [
        {"section_type": "verse", "section_label": f"Verse {i + 1}", "content": f"Line {i + 1}a\nLine {i + 1}b"}
        for i in range(40)
    ]
    song_id = songs.create_song(
        {
            "title": "Long Slides Song",
            "author": "Test Author",
            "copyright": "",
            "ccli_number": "",
            "category_id": None,
            "tags": "",
            "notes": "",
            "source_type": "manual",
        },
        sections,
    )
    page = PresentationPage(songs, cats, settings=AppSettings())
    page.resize(1100, 500)
    page.show()
    page.add_song_to_schedule(song_id)
    qapp.processEvents()

    assert page.slide_list.verticalScrollMode() == QAbstractItemView.ScrollMode.ScrollPerPixel
    assert page.slide_list.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    scrollbar = page.slide_list.verticalScrollBar()
    assert scrollbar.maximum() > 0
    scrollbar.setValue(scrollbar.maximum() // 2)
    before_value = scrollbar.value()
    before_max = scrollbar.maximum()

    page.set_slide_view_mode("labels")
    qapp.processEvents()
    after_value = scrollbar.value()
    after_max = scrollbar.maximum()
    assert after_max > 0
    assert after_value > 0
    assert abs(after_value / after_max - before_value / before_max) < 0.15

    page.set_slide_view_mode("lyrics")
    qapp.processEvents()
    assert scrollbar.value() > 0

    # Wheel-style scrolling is eased rather than jumping instantly.
    assert isinstance(page.slide_list, SmoothScrollListWidget)
    scrollbar.setValue(0)
    page.slide_list.scroll_by_pixels(200)
    page.slide_list.scroll_by_pixels(100)
    assert scrollbar.value() < 300
    QTest.qWait(260)
    assert scrollbar.value() >= 250

    # Dragging the scrollbar or changing slides cancels any active animation cleanly.
    scrollbar.setValue(0)
    page.slide_list.scroll_by_pixels(200)
    page.slide_list.stop_smooth_scroll()
    stopped_value = scrollbar.value()
    QTest.qWait(260)
    assert scrollbar.value() == stopped_value


def test_preview_canvas_keeps_target_aspect_ratio_when_resized(qapp):
    preview = LiveDisplayPreview()
    preview.resize(600, 300)
    preview.show()

    settings = AppSettings(target_width_px=1280, target_height_px=720)
    state = {"title": "Song", "section": "Verse 1", "text": "Line", "config": display_config_from_settings(settings)}
    preview.set_state(state)
    geometry = preview._view.geometry()
    assert abs(geometry.width() / geometry.height() - 1280 / 720) < 0.01
    assert geometry.width() <= 600 and geometry.height() <= 300
    assert geometry.x() >= 0 and geometry.y() >= 0

    preview.resize(300, 300)
    geometry2 = preview._view.geometry()
    assert geometry2.width() == 300
    assert abs(geometry2.width() / geometry2.height() - 1280 / 720) < 0.01

    settings.target_width_px = 720
    settings.target_height_px = 1280
    preview.set_state({**state, "config": display_config_from_settings(settings)})
    geometry3 = preview._view.geometry()
    assert geometry3.height() == 300
    assert abs(geometry3.width() / geometry3.height() - 720 / 1280) < 0.01
