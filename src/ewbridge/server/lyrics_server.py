from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from flask import Flask, jsonify, render_template_string
from flask_socketio import SocketIO


DISPLAY_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>EWBridge Lyrics Display</title>
  <style>
    html, body { margin:0; padding:0; width:100%; height:100%; background:transparent; overflow:hidden; }
    body { font-family: Arial, Helvetica, sans-serif; }
    .wrap { position:absolute; inset:0; display:flex; align-items:flex-end; justify-content:center; padding:5vh 6vw; box-sizing:border-box; }
    .card { width:100%; text-align:center; }
    .title { font-size:2.0vw; color:#f5f5f5; opacity:0.9; margin-bottom:0.8vh; text-shadow:0 2px 8px rgba(0,0,0,0.85); }
    .section { font-size:1.2vw; color:#dddddd; opacity:0.85; margin-bottom:1.2vh; text-shadow:0 2px 6px rgba(0,0,0,0.85); }
    .text { font-size:3.3vw; line-height:1.25; color:#ffffff; white-space:pre-wrap; font-weight:700; text-shadow:0 3px 14px rgba(0,0,0,0.95); }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <div id="title" class="title"></div>
      <div id="section" class="section"></div>
      <div id="text" class="text"></div>
    </div>
  </div>
  <script src="https://cdn.socket.io/4.7.5/socket.io.min.js" crossorigin="anonymous"></script>
  <script>
    const titleEl = document.getElementById('title');
    const sectionEl = document.getElementById('section');
    const textEl = document.getElementById('text');
    function render(payload) {
      payload = payload || {};
      const text = payload.text || '';
      titleEl.textContent = payload.title || '';
      sectionEl.textContent = payload.section || '';
      textEl.textContent = text;
      titleEl.style.visibility = text ? 'visible' : 'hidden';
      sectionEl.style.visibility = (text && payload.section) ? 'visible' : 'hidden';
    }
    render({{ initial_state | tojson }});
    const socket = io();
    socket.on('state', render);
    socket.on('slide', render);
  </script>
</body>
</html>
"""


def _default_state() -> dict[str, Any]:
    return {"title": "", "author": "", "section": "", "section_type": "", "text": "", "index": -1, "total": 0}


@dataclass
class LyricsServer:
    host: str = "127.0.0.1"
    port: int = 8765
    _state: dict[str, Any] = field(default_factory=_default_state)
    _thread: threading.Thread | None = None
    _socketio: SocketIO | None = None
    _app: Flask | None = None
    _started: bool = False
    error: str | None = None

    def _build(self) -> None:
        app = Flask(__name__)
        app.config["SECRET_KEY"] = "ewbridge-local"
        socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading", logger=False, engineio_logger=False)

        @app.get("/")
        def index():
            return render_template_string(DISPLAY_HTML, initial_state=self._state)

        @app.get("/display")
        def display():
            return render_template_string(DISPLAY_HTML, initial_state=self._state)

        @app.get("/health")
        def health():
            return jsonify({"ok": True, "state": self._state})

        @socketio.on("connect")
        def on_connect():
            socketio.emit("state", self._state)

        self._app = app
        self._socketio = socketio

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/display"

    @property
    def is_running(self) -> bool:
        return self._started and self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_running:
            return
        self.error = None
        self._build()
        assert self._app is not None
        assert self._socketio is not None

        def run() -> None:
            try:
                self._socketio.run(self._app, host=self.host, port=self.port, debug=False, use_reloader=False, allow_unsafe_werkzeug=True)
            except Exception as exc:  # noqa: BLE001
                self.error = str(exc)
                self._started = False

        self._thread = threading.Thread(target=run, name="ewbridge-lyrics-server", daemon=True)
        self._thread.start()
        self._started = True

    def publish(self, payload: dict[str, Any]) -> None:
        self._state = {**_default_state(), **(payload or {})}
        if self._socketio is not None:
            try:
                self._socketio.emit("state", self._state)
            except Exception:
                pass

    def clear(self) -> None:
        self.publish({"title": self._state.get("title", ""), "author": self._state.get("author", ""), "text": "", "section": "", "index": -1, "total": self._state.get("total", 0)})
