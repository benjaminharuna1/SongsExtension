from __future__ import annotations

from pathlib import Path

from songbridge.config.settings import (
    AppSettings,
    DisplaySettings,
    display_config_from_settings,
    display_configs_from_settings,
    load_settings,
    save_settings,
)
from songbridge.server.lyrics_server import LyricsServer, render_display_html


def test_secondary_display_defaults_and_roundtrip(tmp_path: Path):
    path = tmp_path / "settings.json"
    s = AppSettings()
    s.secondary_enabled = False
    s.secondary_display = DisplaySettings(
        show_title=False,
        target_width_px=1080,
        target_height_px=1920,
        lyrics_font_size_px=48,
        text_color="#00FF00",
        safe_margin_top_pct=10,
        lyrics_position="top-center",
    )
    s.presentation_show_secondary_preview = False
    save_settings(s, path)

    loaded = load_settings(path)
    assert loaded.secondary_enabled is False
    assert loaded.presentation_show_secondary_preview is False
    assert loaded.presentation_show_primary_preview is True
    sec = loaded.secondary_display
    assert sec.show_title is False
    assert sec.target_width_px == 1080
    assert sec.target_height_px == 1920
    assert sec.lyrics_font_size_px == 48
    assert sec.text_color == "#00FF00"
    assert sec.safe_margin_top_pct == 10
    assert sec.lyrics_position == "top-center"
    # Primary is untouched by secondary edits.
    assert loaded.show_title is True
    assert loaded.target_width_px == 1920
    assert loaded.lyrics_font_size_px == 64


def test_secondary_display_values_are_clamped(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text(
        '{"secondary_display": {"target_width_px": 99999, "target_height_px": 1,'
        ' "lyrics_font_size_px": 999, "safe_margin_top_pct": -5,'
        ' "title_offset_x_pct": 90, "lyrics_position": "nonsense",'
        ' "text_align": "justify", "show_title": "false"}}',
        encoding="utf-8",
    )
    loaded = load_settings(path)
    sec = loaded.secondary_display
    assert sec.target_width_px == 7680
    assert sec.target_height_px == 240
    assert sec.lyrics_font_size_px == 300
    assert sec.safe_margin_top_pct == 0
    assert sec.title_offset_x_pct == 45
    assert sec.lyrics_position == "bottom-center"
    assert sec.text_align == "center"
    assert sec.show_title is False


def test_legacy_settings_seed_secondary_from_primary(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text(
        '{"show_title": false, "target_width_px": 1280, "target_height_px": 720,'
        ' "lyrics_font_size_px": 88, "safe_margin_left_pct": 12, "text_color": "#ABCDEF"}',
        encoding="utf-8",
    )
    loaded = load_settings(path)
    assert loaded.secondary_enabled is True
    assert loaded.secondary_display.show_title is False
    assert loaded.secondary_display.target_width_px == 1280
    assert loaded.secondary_display.target_height_px == 720
    assert loaded.secondary_display.lyrics_font_size_px == 88
    assert loaded.secondary_display.safe_margin_left_pct == 12
    assert loaded.secondary_display.text_color == "#ABCDEF"


def test_display_config_for_each_output():
    s = AppSettings()
    s.secondary_display = DisplaySettings(target_width_px=1080, target_height_px=1920, text_color="#123456")
    primary = display_config_from_settings(s, "primary")
    secondary = display_config_from_settings(s, "secondary")
    assert primary["target_width_px"] == 1920
    assert primary["text_color"] == "#FFFFFF"
    assert secondary["target_width_px"] == 1080
    assert secondary["target_height_px"] == 1920
    assert secondary["text_color"] == "#123456"
    both = display_configs_from_settings(s)
    assert both == {"primary": primary, "secondary": secondary}


def test_server_serves_independent_configs_per_route():
    server = LyricsServer()
    server.set_display_configs(
        {
            "primary": {"target_width_px": 1920, "text_color": "#FFFFFF", "lyrics_position": "bottom-center"},
            "secondary": {"target_width_px": 1080, "text_color": "#00FF00", "lyrics_position": "top-center"},
        },
        secondary_enabled=True,
    )
    server.publish({"title": "Song", "section": "Verse 1", "text": "Line 1", "index": 0, "total": 2})
    server._build()
    client = server._app.test_client()

    health = client.get("/health").get_json()
    assert health["state"]["configs"]["primary"]["target_width_px"] == 1920
    assert health["state"]["configs"]["secondary"]["target_width_px"] == 1080
    assert health["state"]["configs"]["secondary"]["text_color"] == "#00FF00"
    assert health["state"]["secondary_enabled"] is True
    assert health["state"]["blanked"] == {"primary": False, "secondary": False}
    assert health["state"]["text"] == "Line 1"

    for route, expected_id in (
        ("/", "primary"),
        ("/display", "primary"),
        ("/display/primary", "primary"),
        ("/display/secondary", "secondary"),
    ):
        html = client.get(route).get_data(as_text=True)
        assert f'const DISPLAY_ID = "{expected_id}";' in html
        assert '"target_width_px": 1920' in html
        assert '"target_width_px": 1080' in html
        assert "const cfg = configs[DISPLAY_ID] || payload.config || {};" in html
        assert "payload.blanked[DISPLAY_ID]" in html
        assert "payload.secondary_enabled === false" in html

    assert server.url == server.primary_url
    assert server.url_for("secondary") == server.secondary_url
    assert server.secondary_url.endswith("/display/secondary")


def test_server_secondary_disable_and_per_display_blank_preserve_slide():
    server = LyricsServer()
    server.set_config({"lyrics_font_size_px": 80})
    server.set_config({"lyrics_font_size_px": 40}, display="secondary")
    server.publish({"title": "Song", "section": "Verse 1", "text": "Line 1", "index": 0, "total": 2})
    server._build()
    client = server._app.test_client()

    server.set_secondary_enabled(False)
    data = client.get("/health").get_json()
    assert data["state"]["secondary_enabled"] is False
    assert data["state"]["text"] == "Line 1"
    assert data["state"]["config"]["lyrics_font_size_px"] == 80
    assert data["state"]["configs"]["secondary"]["lyrics_font_size_px"] == 40

    server.set_blanked("secondary", True)
    data2 = client.get("/health").get_json()
    assert data2["state"]["blanked"] == {"primary": False, "secondary": True}
    assert data2["state"]["text"] == "Line 1"

    server.set_blanked("primary", True)
    server.set_blanked("secondary", False)
    server.set_secondary_enabled(True)
    data3 = client.get("/health").get_json()
    assert data3["state"]["blanked"] == {"primary": True, "secondary": False}
    assert data3["state"]["secondary_enabled"] is True
    assert data3["state"]["text"] == "Line 1"

    # Publishing a new slide must never reset display configs, enable flags or blank flags.
    server.publish({"title": "Next", "section": "Chorus", "text": "Line 2", "index": 1, "total": 2})
    data4 = client.get("/health").get_json()
    assert data4["state"]["text"] == "Line 2"
    assert data4["state"]["blanked"] == {"primary": True, "secondary": False}
    assert data4["state"]["configs"]["secondary"]["lyrics_font_size_px"] == 40


def test_render_display_html_supports_display_selection():
    state = {"title": "Song", "text": "Line 1", "config": {"show_title": True}}
    primary = render_display_html(state, preview=True, display="primary")
    secondary = render_display_html(state, preview=True, display="secondary")
    assert 'const DISPLAY_ID = "primary";' in primary
    assert 'const DISPLAY_ID = "secondary";' in secondary
    assert "function render(payload)" in primary
    assert "function render(payload)" in secondary
