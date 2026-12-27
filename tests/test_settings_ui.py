from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox

from ewbridge.config.settings import display_config_from_settings, load_settings
from ewbridge.server.lyrics_server import LyricsServer
from ewbridge.ui.pages.settings_page import SettingsPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def test_settings_page_save_syncs_to_disk_and_lyrics_server(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr("ewbridge.config.settings.settings_path", lambda: target)
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: None)

    page = SettingsPage(server_url="http://127.0.0.1:8765/display")
    emitted = []
    page.settings_saved.connect(emitted.append)

    page.show_title_check.setChecked(False)
    page.show_section_check.setChecked(True)
    page.lyrics_size.setValue(90)
    page.text_color.setText("#12AB34")
    page.bg_color.setText("transparent")
    page.save()

    assert len(emitted) == 1
    saved = load_settings(target)
    assert saved.show_title is False
    assert saved.show_section_label is True
    assert saved.lyrics_font_size_px == 90
    assert saved.text_color == "#12AB34"
    assert page.url_label.text() == "http://127.0.0.1:8765/display"

    server = LyricsServer()
    server.set_config(display_config_from_settings(saved))
    server.publish({"title": "Song", "section": "Verse 1", "text": "Line 1", "index": 0, "total": 1})
    server._build()
    data = server._app.test_client().get("/health").get_json()
    assert data["state"]["config"]["show_title"] is False
    assert data["state"]["config"]["lyrics_font_size_px"] == 90
    assert data["state"]["text"] == "Line 1"
