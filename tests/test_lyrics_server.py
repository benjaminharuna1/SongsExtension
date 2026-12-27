from __future__ import annotations

from ewbridge.server.lyrics_server import LyricsServer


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
