from __future__ import annotations

from pathlib import Path

from ewbridge.config.settings import AppSettings, display_config_from_settings, load_settings, save_settings
from ewbridge.server.lyrics_server import LyricsServer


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


def test_settings_sync_to_lyrics_server(tmp_path: Path):
    path = tmp_path / "settings.json"
    s = AppSettings(show_title=False, show_section_label=False, lyrics_font_size_px=96, text_color="#12AB34", background_color="#000000")
    save_settings(s, path)
    loaded = load_settings(path)
    server = LyricsServer()
    server.set_config(display_config_from_settings(loaded))
    server.publish({"title": "Song", "section": "Verse 1", "text": "Line 1", "index": 0, "total": 2})
    server._build()
    data = server._app.test_client().get("/health").get_json()
    assert data["state"]["config"]["show_title"] is False
    assert data["state"]["config"]["show_section_label"] is False
    assert data["state"]["config"]["lyrics_font_size_px"] == 96
    assert data["state"]["config"]["text_color"] == "#12AB34"
    assert data["state"]["text"] == "Line 1"
    # config change must preserve current slide text
    s2 = AppSettings(**vars(loaded))
    s2.lyrics_font_size_px = 120
    server.set_config(display_config_from_settings(s2))
    data2 = server._app.test_client().get("/health").get_json()
    assert data2["state"]["text"] == "Line 1"
    assert data2["state"]["config"]["lyrics_font_size_px"] == 120
