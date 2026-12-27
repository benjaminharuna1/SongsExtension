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
    html, body { margin:0; padding:0; width:100%; height:100%; overflow:hidden; }
    body { background: transparent; }
    .wrap { position:absolute; inset:0; display:flex; align-items:flex-end; justify-content:center; padding:5vh 6vw; box-sizing:border-box; }
    .card { width:100%; }
    .title { margin-bottom:0.8vh; text-shadow:0 2px 8px rgba(0,0,0,0.85); }
    .section { margin-bottom:1.2vh; text-shadow:0 2px 6px rgba(0,0,0,0.85); }
    .text { white-space:pre-wrap; font-weight:700; text-shadow:0 3px 14px rgba(0,0,0,0.95); line-height:1.25; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card" id="card">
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
    const cardEl = document.getElementById('card');
    function applyConfig(cfg) {
      cfg = cfg || {};
      const ff = cfg.font_family || 'Arial, Helvetica, sans-serif';
      document.body.style.background = cfg.background_color || 'transparent';
      cardEl.style.textAlign = cfg.text_align || 'center';
      titleEl.style.fontFamily = ff;
      sectionEl.style.fontFamily = ff;
      textEl.style.fontFamily = ff;
      titleEl.style.color = cfg.title_color || '#F5F5F5';
      sectionEl.style.color = cfg.section_color || '#DDDDDD';
      textEl.style.color = cfg.text_color || '#FFFFFF';
      titleEl.style.fontSize = (cfg.title_font_size_px || 42) + 'px';
      sectionEl.style.fontSize = (cfg.section_font_size_px || 28) + 'px';
      textEl.style.fontSize = (cfg.lyrics_font_size_px || 64) + 'px';
    }
    function render(payload) {
      payload = payload || {};
      window.__last = payload;
      const cfg = payload.config || {};
      applyConfig(cfg);
      const text = payload.text || '';
      const showTitle = cfg.show_title !== false;
      const showSection = cfg.show_section_label !== false;
      titleEl.textContent = (showTitle ? (payload.title || '') : '');
      sectionEl.textContent = (showSection ? (payload.section || '') : '');
      textEl.textContent = text;
      titleEl.style.display = (text && showTitle && titleEl.textContent) ? 'block' : 'none';
      sectionEl.style.display = (text && showSection && sectionEl.textContent) ? 'block' : 'none';
      textEl.style.display = text ? 'block' : 'none';
    }
    const initial = {{ initial_state | tojson }};
    render(initial);

    let socketOk = false;
    try {
      if (typeof io !== 'undefined') {
        const socket = io({ timeout: 2000, reconnectionAttempts: 5 });
        socket.on('connect', () => { socketOk = true; });
        socket.on('disconnect', () => { socketOk = false; });
        socket.on('state', render);
        socket.on('slide', render);
      }
    } catch (e) { socketOk = false; }

    async function poll() {
      if (socketOk) return;
      try {
        const res = await fetch('/health', { cache: 'no-store' });
        if (res.ok) {
          const data = await res.json();
          if (data && data.state) render(data.state);
        }
      } catch (e) { }
    }
    setInterval(poll, 500);
  </script>
</body>
</html>
"""


def _default_config() -> dict[str, Any]:
    return {
        "show_title": True,
        "show_section_label": True,
        "title_font_size_px": 42,
        "section_font_size_px": 28,
        "lyrics_font_size_px": 64,
        "text_color": "#FFFFFF",
        "title_color": "#F5F5F5",
        "section_color": "#DDDDDD",
        "background_color": "transparent",
        "text_align": "center",
        "font_family": "Arial, Helvetica, sans-serif",
    }


def _default_state() -> dict[str, Any]:
    return {"title": "", "author": "", "section": "", "section_type": "", "text": "", "index": -1, "total": 0, "config": _default_config()}


@dataclass
class LyricsServer:
    host: str = "127.0.0.1"
    port: int = 8765
    _state: dict[str, Any] = field(default_factory=_default_state)
    _config: dict[str, Any] = field(default_factory=_default_config)
    _thread: threading.Thread | None = None
    _socketio: SocketIO | None = None
    _app: Flask | None = None
    _started: threading.Event = field(default_factory=threading.Event)
    _failed: threading.Event = field(default_factory=threading.Event)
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
            return jsonify({"ok": True, "state": self._state, "config": self._config})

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
        return self._thread is not None and self._thread.is_alive() and not self._failed.is_set()

    def start(self) -> None:
        if self.is_running:
            return
        self.error = None
        self._failed.clear()
        self._started.clear()
        self._state = {**_default_state(), "config": {**_default_config(), **self._config}}
        self._build()
        assert self._app is not None
        assert self._socketio is not None

        def run() -> None:
            try:
                # signal "starting"; werkzeug will block inside run()
                self._started.set()
                self._socketio.run(self._app, host=self.host, port=self.port, debug=False, use_reloader=False, allow_unsafe_werkzeug=True)
            except Exception as exc:  # noqa: BLE001
                self.error = str(exc)
                self._failed.set()

        self._thread = threading.Thread(target=run, name="ewbridge-lyrics-server", daemon=True)
        self._thread.start()
        # give it a moment to fail fast (port in use etc.)
        self._started.wait(timeout=1.0)
        import time
        time.sleep(0.3)
        if self._failed.is_set() and self.error:
            raise RuntimeError(self.error)

    def set_config(self, config: dict[str, Any]) -> None:
        self._config = {**_default_config(), **(config or {})}
        # Preserve current slide/content; only update config.
        current = {k: v for k, v in self._state.items() if k != "config"}
        self._state = {**_default_state(), **current, "config": self._config}
        if self._socketio is not None:
            try:
                self._socketio.emit("state", self._state)
            except Exception:
                pass

    def publish(self, payload: dict[str, Any]) -> None:
        base = {k: v for k, v in self._state.items() if k != "config"}
        merged = {**_default_state(), **base, **(payload or {})}
        merged["config"] = self._config
        self._state = merged
        if self._socketio is not None:
            try:
                self._socketio.emit("state", self._state)
            except Exception:
                pass

    def clear(self) -> None:
        self.publish({"title": self._state.get("title", ""), "author": self._state.get("author", ""), "text": "", "section": "", "index": -1, "total": self._state.get("total", 0)})
