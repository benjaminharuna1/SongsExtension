from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtWidgets import QApplication

from songbridge.config.settings import AppSettings, load_settings, save_settings
from songbridge.services.category_service import CategoryService
from songbridge.services.song_service import SongService
from songbridge.ui.pages.presentation_page import PresentationPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def _seed(songs: SongService) -> tuple[int, int]:
    first = songs.create_song(
        {"title": "First Song", "author": "A"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": "One\nTwo"}],
    )
    second = songs.create_song(
        {"title": "Second Song"},
        [{"section_type": "chorus", "section_label": "Chorus", "content": "Three\nFour"}],
    )
    return first, second


def test_pip_settings_defaults_roundtrip_and_clamping(tmp_path: Path):
    path = tmp_path / "settings.json"
    defaults = load_settings(path)
    assert defaults.pip_open is False
    assert defaults.pip_compact is False
    assert defaults.pip_always_on_top is True
    assert defaults.pip_schedule_expanded is False
    assert defaults.pip_slide_expanded is True
    assert defaults.pip_opacity == 100
    assert defaults.pip_x == -1 and defaults.pip_y == -1
    assert defaults.pip_width == 320 and defaults.pip_height == 460

    s = AppSettings(
        pip_open=True,
        pip_compact=True,
        pip_always_on_top=False,
        pip_schedule_expanded=True,
        pip_slide_expanded=False,
        pip_x=1250,
        pip_y=80,
        pip_width=400,
        pip_height=520,
        pip_opacity=75,
    )
    save_settings(s, path)
    loaded = load_settings(path)
    assert loaded.pip_open is True
    assert loaded.pip_compact is True
    assert loaded.pip_always_on_top is False
    assert loaded.pip_schedule_expanded is True
    assert loaded.pip_slide_expanded is False
    assert (loaded.pip_x, loaded.pip_y, loaded.pip_width, loaded.pip_height) == (1250, 80, 400, 520)
    assert loaded.pip_opacity == 75

    path.write_text(
        '{"pip_open": "false", "pip_x": -50, "pip_width": 9999, "pip_height": 10,'
        ' "pip_opacity": 5, "pip_always_on_top": "no"}',
        encoding="utf-8",
    )
    clamped = load_settings(path)
    assert clamped.pip_open is False
    assert clamped.pip_x == -1
    assert clamped.pip_width == 900
    assert clamped.pip_height == 160
    assert clamped.pip_opacity == 50
    assert clamped.pip_always_on_top is False

    # Legacy settings with both panels expanded normalize to slides-only accordion.
    path.write_text('{"pip_schedule_expanded": true, "pip_slide_expanded": true}', encoding="utf-8")
    normalized = load_settings(path)
    assert normalized.pip_schedule_expanded is False
    assert normalized.pip_slide_expanded is True


def test_legacy_settings_load_with_pip_defaults(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text('{"show_title": false, "lyrics_font_size_px": 72}', encoding="utf-8")
    loaded = load_settings(path)
    assert loaded.pip_open is False
    assert loaded.pip_compact is False
    assert loaded.show_title is False
    assert loaded.lyrics_font_size_px == 72


def test_presentation_control_state_and_signals(qapp, db_path: Path):
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    first, second = _seed(songs)
    page = PresentationPage(songs, cats)
    states = []
    published = []
    cleared = []
    page.state_changed.connect(lambda: states.append(page.control_state()))
    page.live_state_changed.connect(published.append)
    page.live_cleared.connect(lambda: cleared.append(True))

    page.add_songs_to_schedule([first, second])
    assert len(states) >= 1
    state = page.control_state()
    assert state["schedule_row"] == 0
    assert [e["title"] for e in state["schedule"]] == ["First Song", "Second Song"]
    assert state["song_title"] == "First Song"
    assert state["slide_row"] == 0
    assert state["slide_count"] == 1
    assert state["slides"][0]["label"] == "Verse 1"
    assert state["slides"][0]["selected"] is True
    assert state["blanked"] == {"primary": False, "secondary": False}

    # Selecting from a companion view updates the main page and publishes live.
    page.select_schedule_row(1)
    assert page.control_state()["song_title"] == "Second Song"
    assert published[-1]["title"] == "Second Song"

    page.select_slide_row(0)
    page.set_blanked("secondary", True)
    assert page.control_state()["blanked"] == {"primary": False, "secondary": True}
    last = page.control_state()
    assert last["schedule"][1]["selected"] is True
    assert last["secondary_enabled"] is True

    page.clear_live()
    assert cleared == [True]
    assert page.control_state()["slide_row"] == 0
