from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import songbridge.config.settings as cfg
import songbridge.ui.main_window as mw_module
from songbridge.server.lyrics_server import LyricsServer


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def test_main_window_applies_and_saves_setting_edits_live(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr(cfg, "settings_path", lambda: target)
    monkeypatch.setattr(mw_module, "load_settings", cfg.load_settings)
    monkeypatch.setattr(mw_module, "save_settings", cfg.save_settings)
    monkeypatch.setattr(LyricsServer, "start", lambda self: None)
    monkeypatch.setattr(LyricsServer, "url", property(lambda self: "http://127.0.0.1:8765/display"))

    win = mw_module.MainWindow(db_path=tmp_path / "songbridge.db")
    sid = win.song_service.create_song(
        {"title": "Live Test"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": "Line 1\nLine 2"}],
    )
    win.presentation_page.add_song_to_schedule(sid)

    sp = win.settings_page
    sp.lyrics_size.setValue(115)
    sp.font_family_edit.setText("Georgia")
    sp.title_size.setValue(55)
    sp.align_combo.setCurrentText("left")
    sp.show_title_check.setChecked(False)
    sp.bg_color.setText("#112233")
    sp.position_combo.setCurrentIndex(sp.position_combo.findData("top-left"))
    sp.title_position_combo.setCurrentIndex(sp.title_position_combo.findData("top-center"))
    sp.section_position_combo.setCurrentIndex(sp.section_position_combo.findData("center-left"))
    sp.title_offset_x.setValue(-12)
    sp.section_offset_x.setValue(8)
    QTest.qWait(sp._debounce.interval() + 60)

    server_cfg = win.lyrics_server._state["config"]
    assert server_cfg["lyrics_font_size_px"] == 115
    assert server_cfg["font_family"] == "Georgia"
    assert server_cfg["title_font_size_px"] == 55
    assert server_cfg["text_align"] == "left"
    assert server_cfg["show_title"] is False
    assert server_cfg["background_color"] == "#112233"
    assert server_cfg["lyrics_position"] == "top-left"
    assert server_cfg["title_position"] == "top-center"
    assert server_cfg["section_position"] == "center-left"
    assert server_cfg["title_offset_x_pct"] == -12
    assert server_cfg["section_offset_x_pct"] == 8
    assert win.presentation_page.preview.state()["config"]["lyrics_font_size_px"] == 115
    assert win.presentation_page.preview.state()["config"]["lyrics_position"] == "top-left"
    assert win.presentation_page.preview.state()["config"]["title_position"] == "top-center"
    assert win.presentation_page.preview.state()["config"]["section_position"] == "center-left"
    assert win.presentation_page.preview.state()["config"]["title_offset_x_pct"] == -12
    assert win.presentation_page.preview.state()["config"]["section_offset_x_pct"] == 8

    disk = cfg.load_settings(target)
    assert disk.lyrics_font_size_px == 115
    assert disk.font_family == "Georgia"
    assert disk.title_font_size_px == 55
    assert disk.text_align == "left"
    assert disk.show_title is False
    assert disk.background_color == "#112233"
    assert disk.lyrics_position == "top-left"
    assert disk.title_position == "top-center"
    assert disk.section_position == "center-left"
    assert disk.title_offset_x_pct == -12
    assert disk.section_offset_x_pct == 8

    # Changing lines-per-slide on Presentation is not clobbered by Settings auto-save.
    win.presentation_page.lines_spin.setValue(2)
    sp.margin_top.setValue(9)
    QTest.qWait(sp._debounce.interval() + 60)
    assert cfg.load_settings(target).default_lines_per_slide == 2
    assert win.lyrics_server._state["config"]["safe_margin_top_pct"] == 9


def test_main_window_applies_secondary_configs_and_enable_flag(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr(cfg, "settings_path", lambda: target)
    monkeypatch.setattr(mw_module, "load_settings", cfg.load_settings)
    monkeypatch.setattr(mw_module, "save_settings", cfg.save_settings)
    monkeypatch.setattr(LyricsServer, "start", lambda self: None)
    monkeypatch.setattr(LyricsServer, "url", property(lambda self: "http://127.0.0.1:8765/display"))

    win = mw_module.MainWindow(db_path=tmp_path / "songbridge.db")
    sp = win.settings_page
    assert sp.secondary_url_label.text() == "http://127.0.0.1:8765/display/secondary"
    assert win.lyrics_server._state["secondary_enabled"] is True

    sp.display_selector.setCurrentIndex(sp.display_selector.findData("secondary"))
    sp.lyrics_size.setValue(40)
    sp.text_color.setText("#ABCDEF")
    QTest.qWait(sp._debounce.interval() + 60)

    state = win.lyrics_server._state
    assert state["configs"]["secondary"]["lyrics_font_size_px"] == 40
    assert state["configs"]["secondary"]["text_color"] == "#ABCDEF"
    assert state["configs"]["primary"]["lyrics_font_size_px"] == 64
    assert win.presentation_page.preview.state()["config"]["lyrics_font_size_px"] == 64

    sp.secondary_enabled_check.setChecked(False)
    QTest.qWait(sp._debounce.interval() + 60)
    assert win.lyrics_server._state["secondary_enabled"] is False
    assert cfg.load_settings(target).secondary_enabled is False
