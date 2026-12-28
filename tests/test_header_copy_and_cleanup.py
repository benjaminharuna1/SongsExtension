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

import songbridge.config.settings as cfg
import songbridge.ui.main_window as mw_module
from songbridge.server.lyrics_server import LyricsServer


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def test_header_links_copy_to_clipboard_with_success_message(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(mw_module, "load_settings", cfg.load_settings)
    monkeypatch.setattr(mw_module, "save_settings", cfg.save_settings)
    monkeypatch.setattr(LyricsServer, "start", lambda self: None)
    monkeypatch.setattr(LyricsServer, "url", property(lambda self: "http://127.0.0.1:8765/display"))
    monkeypatch.setattr(LyricsServer, "secondary_url", property(lambda self: "http://127.0.0.1:8765/display/secondary"))

    win = mw_module.MainWindow(db_path=tmp_path / "songbridge.db")
    clipboard = QApplication.clipboard()
    clipboard.clear()

    QTest.mouseClick(win.server_label, Qt.MouseButton.LeftButton)
    assert clipboard.text() == "http://127.0.0.1:8765/display"
    assert "Copied Primary URL to clipboard" in win.status.currentMessage()

    QTest.mouseClick(win.secondary_server_label, Qt.MouseButton.LeftButton)
    assert clipboard.text() == "http://127.0.0.1:8765/display/secondary"
    assert "Copied Secondary URL to clipboard" in win.status.currentMessage()

    # Tooltips advertise the click-to-copy behaviour.
    assert "copy" in win.server_label.toolTip().lower()
    assert "copy" in win.secondary_server_label.toolTip().lower()
    win.close()


def test_settings_hint_removed_and_presentation_meta_has_no_song_title(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(mw_module, "load_settings", cfg.load_settings)
    monkeypatch.setattr(mw_module, "save_settings", cfg.save_settings)
    monkeypatch.setattr(LyricsServer, "start", lambda self: None)
    win = mw_module.MainWindow(db_path=tmp_path / "songbridge.db")

    settings_text = " ".join(
        label.text() for label in win.settings_page.findChildren(mw_module.QLabel)
    )
    assert "Use the General, Body" not in settings_text
    assert "Every change is applied live" not in settings_text

    page = win.presentation_page
    assert not hasattr(page, "subtitle")
    assert not hasattr(page, "primary_url_label")
    song_id = win.song_service.create_song(
        {"title": "Unique Meta Song"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": "L1\nL2"}],
    )
    page.add_song_to_schedule(song_id)
    assert "Unique Meta Song" not in page.current_meta.text()
    assert "Slide 1/1" in page.current_meta.text()
    assert "Verse 1" in page.current_meta.text()
    win.close()
