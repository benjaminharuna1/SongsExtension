from __future__ import annotations

from pathlib import Path

from ewbridge.config.settings import AppSettings, display_config_from_settings, load_settings, save_settings


def test_display_config_from_settings_defaults():
    s = AppSettings()
    cfg = display_config_from_settings(s)
    assert cfg["show_title"] is True
    assert cfg["show_section_label"] is True
    assert cfg["lyrics_font_size_px"] >= 10
    assert cfg["text_align"] == "center"


def test_save_and_load_settings_roundtrip(tmp_path: Path):
    path = tmp_path / "settings.json"
    s = AppSettings(server_port=9001, show_title=False, show_section_label=True, lyrics_font_size_px=88, text_color="#00FF00", background_color="transparent")
    save_settings(s, path)
    loaded = load_settings(path)
    assert loaded.server_port == 9001
    assert loaded.show_title is False
    assert loaded.show_section_label is True
    assert loaded.lyrics_font_size_px == 88
    assert loaded.text_color == "#00FF00"
    assert loaded.background_color == "transparent"
