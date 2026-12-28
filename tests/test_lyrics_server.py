from __future__ import annotations

from songbridge.server.lyrics_server import LyricsServer, render_display_html


def test_preview_display_html_matches_live_page_without_network():
    state = {
        "title": "Song",
        "author": "",
        "section": "Verse 1",
        "section_type": "verse",
        "text": "Line 1",
        "index": 0,
        "total": 1,
        "config": {"show_title": True, "show_section_label": True, "target_width_px": 1280, "target_height_px": 720},
    }
    live_html = render_display_html(state, preview=False)
    preview_html = render_display_html(state, preview=True)
    assert "https://cdn.socket.io" not in live_html
    assert "new EventSource('/events')" in live_html
    assert "setInterval(poll, 250)" in live_html
    assert "repeating-conic-gradient" not in live_html
    assert "setInterval(poll" not in preview_html
    assert "repeating-conic-gradient" in preview_html
    # Safe margins are visible in preview via a guide and readout, hidden on live output.
    assert "safe-guide" in preview_html
    assert "preview-info" in preview_html
    assert "guideEl.style.top" in preview_html
    assert "guideEl.style.right" in preview_html
    assert "guideEl.style.bottom" in preview_html
    assert "guideEl.style.left" in preview_html
    assert "margins T" in preview_html
    assert ".safe-guide { position:absolute; display:none;" in live_html
    assert ".preview-info { position:absolute; display:none;" in live_html
    # Same render/applyConfig code drives both modes, including safe-area fitting.
    for marker in (
        "function render(payload)",
        "function applyConfig(cfg)",
        "wrapEl.style.alignItems",
        "wrapEl.style.justifyContent",
        "cardEl.style.transformOrigin",
        "title-slot",
        "section-slot",
        "placeElement",
        "title_position",
        "section_position",
        "lyrics_position",
        "function fitStage()",
        "function fitContent()",
        "fitContent();",
        "overflow-wrap:anywhere",
        "box-sizing:border-box",
        "cardEl.style.paddingTop",
        "cardEl.style.paddingBottom",
        "cardEl.style.paddingLeft",
        "cardEl.style.paddingRight",
        "innerPadV",
        "innerPadH",
        '"title": "Song"',
    ):
        assert marker in live_html
        assert marker in preview_html


def test_display_html_applies_margins_and_visibility_toggles():
    server = LyricsServer()
    server.set_config({
        "show_title": False,
        "show_section_label": True,
        "target_width_px": 1280,
        "target_height_px": 720,
        "safe_margin_top_pct": 7,
        "safe_margin_right_pct": 8,
        "safe_margin_bottom_pct": 9,
        "safe_margin_left_pct": 10,
    })
    server.publish({"title": "Song", "section": "Verse 1", "text": "Line 1", "index": 0, "total": 2})
    server._build()
    html = server._app.test_client().get("/display").get_data(as_text=True)
    # Initial state embedded in the page carries all display settings.
    assert '"show_title": false' in html
    assert '"show_section_label": true' in html
    assert '"target_width_px": 1280' in html
    assert '"target_height_px": 720' in html
    assert '"safe_margin_top_pct": 7' in html
    assert '"safe_margin_right_pct": 8' in html
    assert '"safe_margin_bottom_pct": 9' in html
    assert '"safe_margin_left_pct": 10' in html
    # Client renders at the target resolution, scales to fit, and converts margins to px.
    assert 'id="stage"' in html
    assert "stageEl.style.width" in html
    assert "stageEl.style.height" in html
    assert "function fitStage()" in html
    assert "wrapEl.style.paddingTop" in html
    assert "wrapEl.style.paddingRight" in html
    assert "wrapEl.style.paddingBottom" in html
    assert "wrapEl.style.paddingLeft" in html
    assert "const showTitle = isOn(cfg.show_title);" in html
    assert "const showSection = isOn(cfg.show_section_label);" in html


def test_lyrics_server_initial_state_and_config():
    server = LyricsServer()
    server.set_config({
        "show_title": False,
        "show_section_label": True,
        "lyrics_font_size_px": 72,
        "text_color": "#00FF00",
        "background_color": "transparent",
    })
    server._build()  # build app without binding a port
    assert server._app is not None
    client = server._app.test_client()
    res = client.get('/health')
    assert res.status_code == 200
    data = res.get_json()
    assert data['ok'] is True
    assert data['state']['text'] == ''
    assert data['state']['config']['show_title'] is False
    assert data['state']['config']['lyrics_font_size_px'] == 72

    server.publish({'title': 'Song', 'section': 'Verse 1', 'text': 'Line 1', 'index': 0, 'total': 2})
    res2 = client.get('/health')
    data2 = res2.get_json()
    assert data2['state']['title'] == 'Song'
    assert data2['state']['text'] == 'Line 1'
    assert data2['state']['config']['text_color'] == '#00FF00'

    server.clear()
    res3 = client.get('/health')
    assert res3.get_json()['state']['text'] == ''
