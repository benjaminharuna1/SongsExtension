from __future__ import annotations

from pathlib import Path

from songbridge.config.settings import AppSettings, display_config_from_settings, load_settings, save_settings
from songbridge.server.lyrics_server import LyricsServer


def test_display_config_from_settings_defaults():
    s = AppSettings()
    cfg = display_config_from_settings(s)
    assert cfg["show_title"] is True
    assert cfg["show_section_label"] is True
    assert cfg["lyrics_font_size_px"] >= 10
    assert cfg["text_align"] == "center"
    assert cfg["safe_margin_top_pct"] == 5
    assert cfg["safe_margin_right_pct"] == 6
    assert cfg["safe_margin_bottom_pct"] == 5
    assert cfg["safe_margin_left_pct"] == 6
    assert cfg["target_width_px"] == 1920
    assert cfg["target_height_px"] == 1080
    assert cfg["title_font_family"] == ""
    assert cfg["section_font_family"] == ""
    assert cfg["title_offset_x_pct"] == 0
    assert cfg["section_offset_x_pct"] == 0


def test_title_and_label_offsets_are_clamped(tmp_path: Path):
    path = tmp_path / "settings.json"
    save_settings(AppSettings(title_offset_x_pct=100, section_offset_x_pct=-100), path)
    loaded = load_settings(path)
    assert loaded.title_offset_x_pct == 45
    assert loaded.section_offset_x_pct == -45


def test_target_resolution_is_clamped(tmp_path: Path):
    path = tmp_path / "settings.json"
    s = AppSettings(target_width_px=99999, target_height_px=1)
    save_settings(s, path)
    loaded = load_settings(path)
    assert loaded.target_width_px == 7680
    assert loaded.target_height_px == 240


def test_show_toggles_parse_string_values(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text('{"show_title": "false", "show_section_label": "true"}', encoding="utf-8")
    loaded = load_settings(path)
    assert loaded.show_title is False
    assert loaded.show_section_label is True


def test_safe_margins_are_clamped(tmp_path: Path):
    path = tmp_path / "settings.json"
    s = AppSettings(safe_margin_top_pct=200, safe_margin_right_pct=-5, safe_margin_bottom_pct=12, safe_margin_left_pct=3)
    save_settings(s, path)
    loaded = load_settings(path)
    assert loaded.safe_margin_top_pct == 45
    assert loaded.safe_margin_right_pct == 0
    assert loaded.safe_margin_bottom_pct == 12
    assert loaded.safe_margin_left_pct == 3


def test_save_and_load_settings_roundtrip(tmp_path: Path):
    path = tmp_path / "settings.json"
    s = AppSettings(server_port=9001, show_title=False, show_section_label=True, lyrics_font_size_px=88, text_color="#00FF00", background_color="transparent", target_width_px=1280, target_height_px=720, safe_margin_top_pct=8, safe_margin_right_pct=9, safe_margin_bottom_pct=10, safe_margin_left_pct=11)
    save_settings(s, path)
    loaded = load_settings(path)
    assert loaded.server_port == 9001
    assert loaded.show_title is False
    assert loaded.show_section_label is True
    assert loaded.lyrics_font_size_px == 88
    assert loaded.text_color == "#00FF00"
    assert loaded.background_color == "transparent"
    assert loaded.target_width_px == 1280
    assert loaded.target_height_px == 720
    assert loaded.safe_margin_top_pct == 8
    assert loaded.safe_margin_right_pct == 9
    assert loaded.safe_margin_bottom_pct == 10
    assert loaded.safe_margin_left_pct == 11


def test_default_lines_per_slide_roundtrip_and_clamp(tmp_path: Path):
    path = tmp_path / "settings.json"
    s = AppSettings(default_lines_per_slide=0)
    save_settings(s, path)
    assert load_settings(path).default_lines_per_slide == 0

    s.default_lines_per_slide = 99
    save_settings(s, path)
    assert load_settings(path).default_lines_per_slide == 12

    s.default_lines_per_slide = -3
    save_settings(s, path)
    assert load_settings(path).default_lines_per_slide == 0


def test_lyrics_position_roundtrip_and_normalization(tmp_path: Path):
    path = tmp_path / "settings.json"
    s = AppSettings(lyrics_position="top-left")
    save_settings(s, path)
    assert load_settings(path).lyrics_position == "top-left"

    for alias, expected in (
        ("center-right", "center-right"),
        ("bottom right", "bottom-right"),
        ("top_center", "top-center"),
        ("center", "center-center"),
        ("left", "center-left"),
        ("right", "center-right"),
        ("nonsense", "bottom-center"),
    ):
        s.lyrics_position = alias
        save_settings(s, path)
        assert load_settings(path).lyrics_position == expected


def test_title_and_section_positions_roundtrip_and_normalization(tmp_path: Path):
    path = tmp_path / "settings.json"
    s = AppSettings(title_position="top-center", section_position="top-left")
    save_settings(s, path)
    loaded = load_settings(path)
    assert loaded.title_position == "top-center"
    assert loaded.section_position == "top-left"

    for alias, expected in (
        ("stack", "stack"),
        ("with lyrics", "stack"),
        ("center-right", "center-right"),
        ("bottom right", "bottom-right"),
        ("top_center", "top-center"),
        ("center", "center-center"),
        ("left", "center-left"),
        ("right", "center-right"),
        ("nonsense", "stack"),
    ):
        s.title_position = alias
        s.section_position = alias
        save_settings(s, path)
        loaded = load_settings(path)
        assert loaded.title_position == expected
        assert loaded.section_position == expected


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
    assert data["state"]["config"]["lyrics_position"] == "bottom-center"
    assert data["state"]["config"]["title_position"] == "stack"
    assert data["state"]["config"]["section_position"] == "stack"
    assert data["state"]["text"] == "Line 1"
    # config change must preserve current slide text
    s2 = AppSettings(**vars(loaded))
    s2.lyrics_font_size_px = 120
    server.set_config(display_config_from_settings(s2))
    data2 = server._app.test_client().get("/health").get_json()
    assert data2["state"]["text"] == "Line 1"
    assert data2["state"]["config"]["lyrics_font_size_px"] == 120
