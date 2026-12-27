from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtWidgets import QApplication, QMessageBox, QScrollArea

from songbridge.config.settings import display_config_from_settings, load_settings
from songbridge.server.lyrics_server import LyricsServer
from songbridge.ui.pages.settings_page import SettingsPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def test_settings_page_save_syncs_to_disk_and_lyrics_server(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: target)
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: None)

    page = SettingsPage(server_url="http://127.0.0.1:8765/display")
    emitted = []
    live_changes = []
    page.settings_saved.connect(emitted.append)
    page.settings_changed.connect(live_changes.append)

    page.show_title_check.setChecked(False)
    page.show_section_check.setChecked(True)
    page.target_width.setValue(1280)
    page.target_height.setValue(720)
    page.margin_top.setValue(7)
    page.margin_right.setValue(8)
    page.margin_bottom.setValue(9)
    page.margin_left.setValue(10)
    page.lyrics_size.setValue(90)
    page.text_color.setText("#12AB34")
    page.bg_color.setText("transparent")

    # Display edits emit live changes before Save is clicked.
    assert live_changes
    live = live_changes[-1]
    assert live.target_width_px == 1280
    assert live.target_height_px == 720
    assert live.show_title is False
    assert live.show_section_label is True
    assert live.safe_margin_top_pct == 7
    assert live.safe_margin_left_pct == 10
    assert live.lyrics_font_size_px == 90
    assert live.text_color == "#12AB34"

    page.save()

    assert len(emitted) == 1
    saved = load_settings(target)
    assert saved.show_title is False
    assert saved.show_section_label is True
    assert saved.target_width_px == 1280
    assert saved.target_height_px == 720
    assert saved.safe_margin_top_pct == 7
    assert saved.safe_margin_right_pct == 8
    assert saved.safe_margin_bottom_pct == 9
    assert saved.safe_margin_left_pct == 10
    assert saved.lyrics_font_size_px == 90
    assert saved.text_color == "#12AB34"
    assert page.url_label.text() == "http://127.0.0.1:8765/display"

    scroll = page.findChild(QScrollArea)
    assert scroll is not None
    assert scroll.widgetResizable() is True
    assert page.host_edit.minimumWidth() >= 280
    assert page.margin_left.minimumWidth() >= 100

    preview_state = page.preview.state()
    preview_config = preview_state["config"]
    assert preview_state["title"] == "Amazing Grace"
    assert preview_state["text"].startswith("Amazing grace")
    assert preview_config["target_width_px"] == 1280
    assert preview_config["target_height_px"] == 720
    assert preview_config["show_title"] is False
    assert preview_config["show_section_label"] is True
    assert preview_config["safe_margin_left_pct"] == 10

    # Edits update the preview live, before saving.
    page.show_title_check.setChecked(True)
    page.margin_top.setValue(12)
    assert page.preview.state()["config"]["show_title"] is True
    assert page.preview.state()["config"]["safe_margin_top_pct"] == 12

    server = LyricsServer()
    server.set_config(display_config_from_settings(saved))
    server.publish({"title": "Song", "section": "Verse 1", "text": "Line 1", "index": 0, "total": 1})
    server._build()
    data = server._app.test_client().get("/health").get_json()
    assert data["state"]["config"]["show_title"] is False
    assert data["state"]["config"]["show_section_label"] is True
    assert data["state"]["config"]["target_width_px"] == 1280
    assert data["state"]["config"]["target_height_px"] == 720
    assert data["state"]["config"]["safe_margin_top_pct"] == 7
    assert data["state"]["config"]["safe_margin_right_pct"] == 8
    assert data["state"]["config"]["safe_margin_bottom_pct"] == 9
    assert data["state"]["config"]["safe_margin_left_pct"] == 10
    assert data["state"]["config"]["lyrics_font_size_px"] == 90
    assert data["state"]["text"] == "Line 1"
