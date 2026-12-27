from __future__ import annotations

import json
from ewbridge.server.lyrics_server import LyricsServer


def test_lyrics_server_initial_state():
    server = LyricsServer()
    server._build()  # build app without binding a port
    assert server._app is not None
    client = server._app.test_client()
    res = client.get('/health')
    assert res.status_code == 200
    data = res.get_json()
    assert data['ok'] is True
    assert data['state']['text'] == ''

    # publish updates state
    server.publish({'title': 'Song', 'section': 'Verse 1', 'text': 'Line 1', 'index': 0, 'total': 2})
    res2 = client.get('/health')
    data2 = res2.get_json()
    assert data2['state']['title'] == 'Song'
    assert data2['state']['text'] == 'Line 1'

    server.clear()
    res3 = client.get('/health')
    assert res3.get_json()['state']['text'] == ''
