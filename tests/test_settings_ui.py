from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtCore import QPoint
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox, QScrollArea

from songbridge.config.settings import POSITION_OPTIONS, display_config_from_settings, load_settings
from songbridge.server.lyrics_server import LyricsServer
from songbridge.ui.pages.settings_page import SettingsPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def _settle(page: SettingsPage) -> None:
    """Allow the live-autosave debounce timer to fire."""
    QTest.qWait(page._debounce.interval() + 60)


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

    # Display edits emit live changes before Save is clicked (debounced).
    _settle(page)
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


def test_preview_sits_to_the_right_of_edit_fields(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: tmp_path / "settings.json")
    page = SettingsPage()
    page.resize(1280, 800)
    page.show()
    qapp.processEvents()

    scroll = page.findChild(QScrollArea)
    assert scroll is not None
    fields_right = scroll.mapToGlobal(QPoint(scroll.width(), 0)).x()
    preview_left = page.preview.mapToGlobal(QPoint(0, 0)).x()
    assert preview_left >= fields_right
    assert page.preview.width() >= 360
    assert page.preview.height() >= 260


def test_edits_apply_live_to_preview_and_autosave_without_restart(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: target)
    page = SettingsPage(server_url="http://127.0.0.1:8765/display")
    page.resize(1280, 800)
    page.show()
    qapp.processEvents()

    for _ in range(20):
        qapp.processEvents()
        if page.preview._view._loaded:
            break
        time.sleep(0.05)

    page.lyrics_size.setValue(123)
    page.text_color.setText("#123456")
    page.title_color.setText("#00FF00")
    page.section_color.setText("#FF0000")
    page.title_font_combo.set_font_family("Georgia")
    page.section_font_combo.set_font_family("Times New Roman")
    page.font_family_edit.setText("Georgia")
    page.title_offset_x.setValue(-10)
    page.section_offset_x.setValue(10)

    assert isinstance(page.font_family_combo, QComboBox)
    assert page.font_family_combo.isEditable() is False
    assert page.title_font_combo.itemData(0) == ""
    assert page.section_font_combo.itemData(0) == ""
    combo_fonts = {page.font_family_combo.itemData(i) for i in range(page.font_family_combo.count())}
    assert set(QFontDatabase.families()).issubset(combo_fonts)

    preview_cfg = page.preview.state()["config"]
    assert preview_cfg["lyrics_font_size_px"] == 123
    assert preview_cfg["text_color"] == "#123456"
    assert preview_cfg["section_color"] == "#FF0000"
    assert preview_cfg["title_color"] == "#00FF00"
    assert preview_cfg["font_family"] == "Georgia"
    assert preview_cfg["title_font_family"] == "Georgia"
    assert preview_cfg["section_font_family"] == "Times New Roman"
    assert preview_cfg["title_offset_x_pct"] == -10
    assert preview_cfg["section_offset_x_pct"] == 10

    # When WebEngine has finished loading, verify the rendered DOM styles too.
    if page.preview._view._loaded:
        result = []
        page.preview._view.page().runJavaScript(
            "JSON.stringify({size: document.getElementById('text').style.fontSize,"
            " color: document.getElementById('text').style.color,"
            " family: document.getElementById('text').style.fontFamily,"
            " sectionColor: document.getElementById('section').style.color,"
            " sectionFamily: document.getElementById('section').style.fontFamily,"
            " titleFamily: document.getElementById('title').style.fontFamily,"
            " titleLeft: document.getElementById('title').style.left,"
            " sectionLeft: document.getElementById('section').style.left})",
            result.append,
        )
        for _ in range(20):
            qapp.processEvents()
            time.sleep(0.05)
        assert '"size":"123px"' in result[-1]
        assert '"color":"rgb(18, 52, 86)"' in result[-1]
        assert '"family":"Georgia"' in result[-1]
        assert '"sectionColor":"rgb(255, 0, 0)"' in result[-1]
        assert '"sectionFamily":"Times New Roman"' in result[-1]
        assert '"titleFamily":"Georgia"' in result[-1]
        assert '"titleLeft":"-192px"' in result[-1]
        assert '"sectionLeft":"192px"' in result[-1]

    # Persisted automatically, with no Save Settings click and no restart.
    _settle(page)
    saved = load_settings(target)
    assert saved.lyrics_font_size_px == 123
    assert saved.text_color == "#123456"
    assert saved.section_color == "#FF0000"
    assert saved.title_color == "#00FF00"
    assert saved.font_family == "Georgia"
    assert saved.title_font_family == "Georgia"
    assert saved.section_font_family == "Times New Roman"
    assert saved.title_offset_x_pct == -10
    assert saved.section_offset_x_pct == 10
    assert page.current_settings().lyrics_font_size_px == 123


def test_settings_sections_and_position_option(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: target)
    page = SettingsPage(server_url="http://127.0.0.1:8765/display")
    page.show()
    qapp.processEvents()

    assert [page.section_tabs.tabText(i) for i in range(page.section_tabs.count())] == [
        "General", "Body", "Title", "Labels"
    ]
    assert page.position_combo.count() == 9
    assert [page.position_combo.itemData(i) for i in range(page.position_combo.count())] == [
        value for _label, value in POSITION_OPTIONS
    ]
    assert page.position_combo.currentData() == "bottom-center"

    for value in ("top-left", "top-right", "center-left", "center-center", "center-right",
                  "bottom-left", "bottom-center", "bottom-right"):
        page.position_combo.setCurrentIndex(page.position_combo.findData(value))
        assert page.preview.state()["config"]["lyrics_position"] == value
        _settle(page)
        assert load_settings(target).lyrics_position == value


def test_title_and_label_positions_can_be_set_independently(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: target)
    page = SettingsPage(server_url="http://127.0.0.1:8765/display")
    page.show()
    qapp.processEvents()

    for combo, key in (
        (page.title_position_combo, "title_position"),
        (page.section_position_combo, "section_position"),
    ):
        assert combo.count() == 10
        assert combo.itemData(0) == "stack"
        assert [combo.itemData(i) for i in range(1, 10)] == [
            value for _label, value in POSITION_OPTIONS
        ]
        assert combo.currentData() == "stack"
        assert page.preview.state()["config"][key] == "stack"
        assert load_settings(target).__getattribute__(key) == "stack"

        for value in ("top-left", "center-right", "bottom-center", "stack"):
            combo.setCurrentIndex(combo.findData(value))
            assert page.preview.state()["config"][key] == value
            _settle(page)
            assert getattr(load_settings(target), key) == value
