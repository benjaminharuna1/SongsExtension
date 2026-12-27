from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtWidgets import QApplication

from ewbridge.config.settings import AppSettings
from ewbridge.services.category_service import CategoryService
from ewbridge.services.song_service import SongService
from ewbridge.ui.pages.presentation_page import PresentationPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def test_presentation_page_preview_tracks_live_slide_and_settings(qapp, db_path: Path):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    songs.create_song(
        {
            "title": "Preview Song",
            "author": "Test Author",
            "copyright": "Public Domain",
            "ccli_number": "",
            "category_id": None,
            "tags": "",
            "notes": "",
            "source_type": "manual",
        },
        [{"section_type": "verse", "section_label": "Verse 1", "content": "Line one\nLine two"}],
    )

    settings = AppSettings(show_title=True, show_section_label=False, target_width_px=1600, target_height_px=900, safe_margin_top_pct=12)
    page = PresentationPage(songs, cats, server_url="http://127.0.0.1:8765/display", settings=settings)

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
