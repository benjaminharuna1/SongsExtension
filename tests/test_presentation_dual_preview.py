from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QSplitter

from songbridge.config.settings import AppSettings, DisplaySettings, load_settings
from songbridge.server.lyrics_server import LyricsServer
from songbridge.services.category_service import CategoryService
from songbridge.services.song_service import SongService
from songbridge.ui.pages.presentation_page import PresentationPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def _create_song(songs: SongService) -> int:
    return songs.create_song(
        {"title": "Dual Display Song"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": "Line one\nLine two"}],
    )


def test_presentation_has_stacked_primary_and_secondary_previews(qapp, db_path: Path):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    song_id = _create_song(songs)
    settings = AppSettings()
    settings.secondary_display = DisplaySettings(target_width_px=1080, target_height_px=1920, text_color="#00FF00")
    page = PresentationPage(
        songs, cats,
        server_url="http://127.0.0.1:8765/display",
        secondary_url="http://127.0.0.1:8765/display/secondary",
        settings=settings,
    )
    page.resize(1280, 800)
    page.show()
    qapp.processEvents()
    page.add_song_to_schedule(song_id)

    assert page.preview.display() == "primary"
    assert page.secondary_preview.display() == "secondary"
    assert isinstance(page.preview_splitter, QSplitter)
    assert page.preview_splitter.count() == 2
    primary_y = page.primary_panel.mapToGlobal(QPoint(0, 0)).y()
    secondary_y = page.secondary_panel.mapToGlobal(QPoint(0, 0)).y()
    assert primary_y < secondary_y
    assert page.primary_url_label.text() == "Primary: http://127.0.0.1:8765/display"
    assert page.secondary_url_label.text() == "Secondary: http://127.0.0.1:8765/display/secondary"
    assert page.primary_url_label.wordWrap() is False
    assert page.secondary_url_label.wordWrap() is False

    primary_state = page.preview.state()
    secondary_state = page.secondary_preview.state()
    assert primary_state["text"] == "Line one\nLine two"
    assert secondary_state["text"] == "Line one\nLine two"
    assert primary_state["config"]["target_width_px"] == 1920
    assert secondary_state["config"]["target_width_px"] == 1080
    assert secondary_state["config"]["text_color"] == "#00FF00"
    assert primary_state["config"] == secondary_state["configs"]["primary"]


def test_preview_panels_can_be_closed_and_reopened(qapp, db_path: Path):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    song_id = _create_song(songs)
    page = PresentationPage(songs, cats, settings=AppSettings())
    page.resize(1280, 800)
    page.show()
    qapp.processEvents()
    page.add_song_to_schedule(song_id)

    visibility_events = []
    page.preview_visibility_changed.connect(lambda d, v: visibility_events.append((d, v)))

    page.set_preview_visible("primary", False)
    assert page.primary_panel.isHidden()
    assert page.preview.is_active() is False
    assert page.show_primary_btn.isVisible() is True
    assert ("primary", False) in visibility_events

    # Updates while closed are remembered and pushed on reopen.
    updated = AppSettings(lyrics_font_size_px=120)
    updated.presentation_show_primary_preview = False
    page.set_display_settings(updated)
    page.next_slide()
    assert page.preview.is_active() is False
    page.set_preview_visible("primary", True)
    assert page.primary_panel.isVisible() is True
    assert page.preview.is_active() is True
    assert page.show_primary_btn.isHidden()
    assert ("primary", True) in visibility_events

    page.secondary_close_btn.click()
    assert page.secondary_panel.isHidden()
    assert page.secondary_preview.is_active() is False
    page.show_secondary_btn.click()
    assert page.secondary_preview.is_active() is True


def test_per_display_blank_buttons_and_secondary_disable(qapp, db_path: Path, tmp_path: Path, monkeypatch):
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: tmp_path / "settings.json")
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    song_id = _create_song(songs)
    settings = AppSettings()
    page = PresentationPage(songs, cats, settings=settings)
    page.add_song_to_schedule(song_id)

    blank_events = []
    page.blank_display_changed.connect(lambda d, b: blank_events.append((d, b)))

    page.primary_blank_btn.setChecked(True)
    assert blank_events[-1] == ("primary", True)
    assert page.preview.state()["blanked"] == {"primary": True, "secondary": False}
    assert page.secondary_preview.state()["blanked"] == {"primary": True, "secondary": False}
    assert page.primary_blank_btn.text() == "Unblank"
    assert page.secondary_preview.state()["text"] == "Line one\nLine two"

    page.secondary_blank_btn.setChecked(True)
    assert blank_events[-1] == ("secondary", True)
    assert page.preview.state()["blanked"] == {"primary": True, "secondary": True}

    disabled_settings = AppSettings()
    disabled_settings.secondary_enabled = False
    page.set_display_settings(disabled_settings)
    assert page.secondary_blank_btn.isEnabled() is False
    assert page.secondary_caption.text().endswith("(disabled)")
    assert page.secondary_preview.state()["secondary_enabled"] is False
    assert page.preview.state()["secondary_enabled"] is False


def test_main_window_wires_blank_and_preview_visibility(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import songbridge.config.settings as cfg
    import songbridge.ui.main_window as mw_module

    target = tmp_path / "settings.json"
    monkeypatch.setattr(cfg, "settings_path", lambda: target)
    monkeypatch.setattr(mw_module, "load_settings", cfg.load_settings)
    monkeypatch.setattr(mw_module, "save_settings", cfg.save_settings)
    monkeypatch.setattr(LyricsServer, "start", lambda self: None)
    monkeypatch.setattr(LyricsServer, "url", property(lambda self: "http://127.0.0.1:8765/display"))

    win = mw_module.MainWindow(db_path=tmp_path / "songbridge.db")
    assert win.server_label.wordWrap() is False
    assert win.secondary_server_label.wordWrap() is False
    win.show()
    qapp.processEvents()
    sid = win.song_service.create_song(
        {"title": "Live Test"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": "Line 1\nLine 2"}],
    )
    win.presentation_page.add_song_to_schedule(sid)

    win.presentation_page.secondary_blank_btn.setChecked(True)
    assert win.lyrics_server._state["blanked"] == {"primary": False, "secondary": True}
    assert win.lyrics_server._state["text"] == "Line 1\nLine 2"

    win.presentation_page.set_preview_visible("secondary", False)
    assert load_settings(target).presentation_show_secondary_preview is False
    assert win.presentation_page.secondary_preview.is_active() is False

    win.presentation_page.set_preview_visible("secondary", True)
    assert load_settings(target).presentation_show_secondary_preview is True
