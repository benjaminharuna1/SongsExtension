from __future__ import annotations

import json
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from flask import Flask, Response, jsonify, render_template_string, stream_with_context
from flask_socketio import SocketIO


DISPLAY_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>SongBridge Lyrics Display</title>
  <style>
    html, body { margin:0; padding:0; width:100%; height:100%; overflow:hidden; }
    body { background: transparent; }
    .stage { position:absolute; top:0; left:0; width:1920px; height:1080px; transform-origin: top left; }
    .wrap { position:absolute; inset:0; display:flex; align-items:flex-end; justify-content:center; padding:0; box-sizing:border-box; }
    .slot { position:absolute; display:flex; align-items:flex-end; justify-content:center; padding:0; overflow:hidden; box-sizing:border-box; }
    .card { max-width:100%; min-width:0; box-sizing:border-box; transform-origin: center bottom; }
    .title { max-width:100%; margin-bottom:0; text-shadow:0 2px 8px rgba(0,0,0,0.85); overflow-wrap:anywhere; }
    .section { max-width:100%; margin-bottom:0; text-shadow:0 2px 6px rgba(0,0,0,0.85); overflow-wrap:anywhere; }
    .text { max-width:100%; white-space:pre-wrap; font-weight:700; text-shadow:0 3px 14px rgba(0,0,0,0.95); line-height:1.25; overflow-wrap:anywhere; }
    .safe-guide { position:absolute; display:none; border:1px dashed rgba(125,160,220,0.85); box-sizing:border-box; pointer-events:none; }
    .preview-info { position:absolute; display:none; top:6px; left:8px; padding:2px 6px; border-radius:4px; background:rgba(22,23,27,0.82); color:#c9ccd4; font:12px/1.4 Arial, Helvetica, sans-serif; pointer-events:none; z-index:10; }
  </style>
  {% if preview_mode %}
  <style>
    html { background: repeating-conic-gradient(#2a2c33 0% 25%, #202227 0% 50%) 50% / 24px 24px; }
    #stage { outline: 1px dashed #454954; }
    .safe-guide { display:block; }
    .preview-info { display:block; }
  </style>
  {% endif %}
</head>
<body>
  <div class="stage" id="stage">
    <div class="safe-guide" id="safe-guide"></div>
    <div class="slot" id="title-slot"></div>
    <div class="slot" id="section-slot"></div>
    <div class="wrap" id="wrap">
      <div class="card" id="card">
        <div id="title" class="title"></div>
        <div id="section" class="section"></div>
        <div id="text" class="text"></div>
      </div>
    </div>
  </div>
  <div class="preview-info" id="preview-info"></div>
  <script>
    const DISPLAY_ID = {{ display_id | tojson }};
    const titleEl = document.getElementById('title');
    const sectionEl = document.getElementById('section');
    const textEl = document.getElementById('text');
    const titleSlotEl = document.getElementById('title-slot');
    const sectionSlotEl = document.getElementById('section-slot');
    const cardEl = document.getElementById('card');
    const wrapEl = document.getElementById('wrap');
    const stageEl = document.getElementById('stage');
    const guideEl = document.getElementById('safe-guide');
    const previewInfoEl = document.getElementById('preview-info');
    let stageSize = { w: 1920, h: 1080 };
    function marginPct(value, fallback) {
      const n = Number(value);
      if (!Number.isFinite(n)) return fallback;
      return Math.max(0, Math.min(45, n));
    }
    function signedOffsetPct(value) {
      const n = Number(value);
      if (!Number.isFinite(n)) return 0;
      return Math.max(-45, Math.min(45, n));
    }
    function clampInt(value, fallback, lo, hi) {
      const n = Math.round(Number(value));
      if (!Number.isFinite(n)) return fallback;
      return Math.max(lo, Math.min(hi, n));
    }
    function fitStage() {
      const sw = window.innerWidth || stageSize.w;
      const sh = window.innerHeight || stageSize.h;
      const scale = Math.min(sw / stageSize.w, sh / stageSize.h);
      const offsetX = (sw - stageSize.w * scale) / 2;
      const offsetY = (sh - stageSize.h * scale) / 2;
      stageEl.style.transform = 'translate(' + offsetX + 'px, ' + offsetY + 'px) scale(' + scale + ')';
    }
    function isOn(value) {
      if (value === undefined || value === null) return true;
      if (typeof value === 'string') {
        const s = value.trim().toLowerCase();
        return !(s === '' || s === 'false' || s === '0' || s === 'no' || s === 'off');
      }
      return !!value;
    }
    function resolvePosition(value, fallback) {
      const posAliases = {
        top: 'top-center', center: 'center-center', bottom: 'bottom-center',
        left: 'center-left', right: 'center-right'
      };
      const raw = String(value || fallback || '').trim().toLowerCase().replace(/_/g, '-').replace(/ /g, '-');
      return posAliases[raw] || raw;
    }
    function positionParts(pos) {
      const parts = pos.split('-');
      const v = ['top', 'center', 'bottom'].includes(parts[0]) ? parts[0] : 'bottom';
      const h = ['left', 'center', 'right'].includes(parts[1]) ? parts[1] : 'center';
      return {
        align: v === 'top' ? 'flex-start' : v === 'center' ? 'center' : 'flex-end',
        justify: h === 'left' ? 'flex-start' : h === 'right' ? 'flex-end' : 'center',
        origin: h + ' ' + v
      };
    }
    function applySlotBox(slotEl, mTop, mRight, mBottom, mLeft, innerPadV, innerPadH) {
      slotEl.style.top = mTop + 'px';
      slotEl.style.right = mRight + 'px';
      slotEl.style.bottom = mBottom + 'px';
      slotEl.style.left = mLeft + 'px';
      slotEl.style.paddingTop = innerPadV + 'px';
      slotEl.style.paddingRight = innerPadH + 'px';
      slotEl.style.paddingBottom = innerPadV + 'px';
      slotEl.style.paddingLeft = innerPadH + 'px';
    }
    function applyConfig(cfg) {
      cfg = cfg || {};
      const ff = cfg.font_family || 'Arial, Helvetica, sans-serif';
      const align = cfg.text_align || 'center';
      document.body.style.background = cfg.background_color || 'transparent';
      cardEl.style.textAlign = align;
      titleEl.style.textAlign = align;
      sectionEl.style.textAlign = align;
      textEl.style.textAlign = align;
      const bodyParts = positionParts(resolvePosition(cfg.lyrics_position, 'bottom-center'));
      wrapEl.style.alignItems = bodyParts.align;
      wrapEl.style.justifyContent = bodyParts.justify;
      cardEl.style.transformOrigin = bodyParts.origin;
      const titlePos = resolvePosition(cfg.title_position, 'stack');
      if (titlePos !== 'stack') {
        const tp = positionParts(titlePos);
        titleSlotEl.style.alignItems = tp.align;
        titleSlotEl.style.justifyContent = tp.justify;
        titleEl.style.transformOrigin = tp.origin;
      }
      const sectionPos = resolvePosition(cfg.section_position, 'stack');
      if (sectionPos !== 'stack') {
        const sp = positionParts(sectionPos);
        sectionSlotEl.style.alignItems = sp.align;
        sectionSlotEl.style.justifyContent = sp.justify;
        sectionEl.style.transformOrigin = sp.origin;
      }
      stageSize.w = clampInt(cfg.target_width_px, 1920, 320, 7680);
      stageSize.h = clampInt(cfg.target_height_px, 1080, 240, 4320);
      stageEl.style.width = stageSize.w + 'px';
      stageEl.style.height = stageSize.h + 'px';
      const mTopPct = marginPct(cfg.safe_margin_top_pct, 5);
      const mRightPct = marginPct(cfg.safe_margin_right_pct, 6);
      const mBottomPct = marginPct(cfg.safe_margin_bottom_pct, 5);
      const mLeftPct = marginPct(cfg.safe_margin_left_pct, 6);
      const mTop = stageSize.h * mTopPct / 100;
      const mRight = stageSize.w * mRightPct / 100;
      const mBottom = stageSize.h * mBottomPct / 100;
      const mLeft = stageSize.w * mLeftPct / 100;
      wrapEl.style.paddingTop = mTop + 'px';
      wrapEl.style.paddingRight = mRight + 'px';
      wrapEl.style.paddingBottom = mBottom + 'px';
      wrapEl.style.paddingLeft = mLeft + 'px';
      // Inner padding keeps text off the safe-area boundary at every resolution.
      const innerPadV = stageSize.h * 0.015;
      const innerPadH = stageSize.w * 0.02;
      cardEl.style.paddingTop = innerPadV + 'px';
      cardEl.style.paddingBottom = innerPadV + 'px';
      cardEl.style.paddingLeft = innerPadH + 'px';
      cardEl.style.paddingRight = innerPadH + 'px';
      applySlotBox(titleSlotEl, mTop, mRight, mBottom, mLeft, innerPadV, innerPadH);
      applySlotBox(sectionSlotEl, mTop, mRight, mBottom, mLeft, innerPadV, innerPadH);
      guideEl.style.top = mTop + 'px';
      guideEl.style.right = mRight + 'px';
      guideEl.style.bottom = mBottom + 'px';
      guideEl.style.left = mLeft + 'px';
      if (previewInfoEl) {
        previewInfoEl.textContent = stageSize.w + '×' + stageSize.h
          + ' · margins T' + mTopPct + '% R' + mRightPct + '% B' + mBottomPct + '% L' + mLeftPct + '%';
      }
      fitStage();
      const titleShift = stageSize.w * signedOffsetPct(cfg.title_offset_x_pct) / 100;
      const sectionShift = stageSize.w * signedOffsetPct(cfg.section_offset_x_pct) / 100;
      titleEl.style.position = 'relative';
      sectionEl.style.position = 'relative';
      titleEl.style.left = titleShift + 'px';
      sectionEl.style.left = sectionShift + 'px';
      const titleFF = cfg.title_font_family || ff;
      const sectionFF = cfg.section_font_family || ff;
      titleEl.style.fontFamily = titleFF;
      sectionEl.style.fontFamily = sectionFF;
      textEl.style.fontFamily = ff;
      titleEl.style.color = cfg.title_color || '#F5F5F5';
      sectionEl.style.color = cfg.section_color || '#DDDDDD';
      textEl.style.color = cfg.text_color || '#FFFFFF';
      titleEl.style.fontSize = (cfg.title_font_size_px || 42) + 'px';
      sectionEl.style.fontSize = (cfg.section_font_size_px || 28) + 'px';
      textEl.style.fontSize = (cfg.lyrics_font_size_px || 64) + 'px';
    }
    function fitContent() {
      cardEl.style.transform = '';
      const wrapStyle = window.getComputedStyle(wrapEl);
      const padLeft = parseFloat(wrapStyle.paddingLeft || '0') || 0;
      const padRight = parseFloat(wrapStyle.paddingRight || '0') || 0;
      const padTop = parseFloat(wrapStyle.paddingTop || '0') || 0;
      const padBottom = parseFloat(wrapStyle.paddingBottom || '0') || 0;
      const availW = wrapEl.clientWidth - padLeft - padRight;
      const availH = wrapEl.clientHeight - padTop - padBottom;
      if (availW <= 0 || availH <= 0) return;
      const cardW = cardEl.offsetWidth || availW;
      const cardH = cardEl.offsetHeight || 0;
      if (cardH <= 0) return;
      const scale = Math.min(1, availW / cardW, availH / cardH);
      if (scale < 0.999) {
        cardEl.style.transform = 'scale(' + scale + ')';
      }
      fitDetached(titleEl, titleSlotEl);
      fitDetached(sectionEl, sectionSlotEl);
    }
    function fitDetached(el, slotEl) {
      if (el.parentElement !== slotEl) return;
      el.style.transform = '';
      const slotStyle = window.getComputedStyle(slotEl);
      const padLeft = parseFloat(slotStyle.paddingLeft || '0') || 0;
      const padRight = parseFloat(slotStyle.paddingRight || '0') || 0;
      const padTop = parseFloat(slotStyle.paddingTop || '0') || 0;
      const padBottom = parseFloat(slotStyle.paddingBottom || '0') || 0;
      const availW = slotEl.clientWidth - padLeft - padRight;
      const availH = slotEl.clientHeight - padTop - padBottom;
      if (availW <= 0 || availH <= 0) return;
      const elW = el.offsetWidth || availW;
      const elH = el.offsetHeight || 0;
      if (elH <= 0) return;
      const scale = Math.min(1, availW / elW, availH / elH);
      if (scale < 0.999) el.style.transform = 'scale(' + scale + ')';
    }
    function placeElement(el, slotEl, pos, beforeEl, stackedMargin) {
      if (pos === 'stack') {
        if (el.parentElement !== cardEl || el.nextElementSibling !== beforeEl) {
          cardEl.insertBefore(el, beforeEl && beforeEl.parentElement === cardEl ? beforeEl : null);
        }
        el.style.marginBottom = stackedMargin + 'px';
        el.style.transformOrigin = '';
      } else {
        if (el.parentElement !== slotEl) slotEl.appendChild(el);
        el.style.marginBottom = '0px';
      }
    }
    function render(payload) {
      payload = payload || {};
      window.__last = payload;
      const configs = payload.configs || {};
      const cfg = configs[DISPLAY_ID] || payload.config || {};
      const isBlanked = !!(payload.blanked && payload.blanked[DISPLAY_ID])
        || (DISPLAY_ID === 'secondary' && payload.secondary_enabled === false);
      applyConfig(cfg);
      const text = isBlanked ? '' : (payload.text || '');
      const showTitle = isOn(cfg.show_title);
      const showSection = isOn(cfg.show_section_label);
      titleEl.textContent = (!isBlanked && showTitle ? (payload.title || '') : '');
      sectionEl.textContent = (!isBlanked && showSection ? (payload.section || '') : '');
      textEl.textContent = text;
      titleEl.style.display = (text && showTitle && titleEl.textContent) ? 'block' : 'none';
      sectionEl.style.display = (text && showSection && sectionEl.textContent) ? 'block' : 'none';
      textEl.style.display = text ? 'block' : 'none';
      const titlePos = resolvePosition(cfg.title_position, 'stack');
      const sectionPos = resolvePosition(cfg.section_position, 'stack');
      placeElement(sectionEl, sectionSlotEl, sectionPos, textEl, stageSize.h * 0.012);
      placeElement(titleEl, titleSlotEl, titlePos, sectionPos === 'stack' ? sectionEl : textEl, stageSize.h * 0.008);
      fitContent();
    }
    const initial = {{ initial_state | tojson }};
    render(initial);
    window.addEventListener('resize', fitStage);
    {% if not preview_mode %}

    // Local push + polling; no external CDN or internet connection is needed,
    // so style and slide edits appear immediately even offline.
    let lastStateKey = JSON.stringify(initial);
    function applyState(state) {
      if (!state) return;
      const key = JSON.stringify(state);
      if (key !== lastStateKey) {
        lastStateKey = key;
        render(state);
      }
    }
    try {
      const events = new EventSource('/events');
      events.onmessage = (e) => {
        try { applyState(JSON.parse(e.data)); } catch (err) { }
      };
    } catch (e) { }
    async function poll() {
      try {
        const res = await fetch('/health', { cache: 'no-store' });
        if (!res.ok) return;
        const data = await res.json();
        if (data && data.state) applyState(data.state);
      } catch (e) { }
    }
    setInterval(poll, 250);
    {% endif %}
  </script>
</body>
</html>
"""


_TEMPLATE_APP = Flask(__name__)
_DISPLAY_TEMPLATE = _TEMPLATE_APP.jinja_env.from_string(DISPLAY_HTML)


def render_display_html(state: dict[str, Any], preview: bool = False, display: str = "primary") -> str:
    display_id = "secondary" if display == "secondary" else "primary"
    return _DISPLAY_TEMPLATE.render(initial_state=state, preview_mode=preview, display_id=display_id)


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
        "lyrics_position": "bottom-center",
        "title_position": "stack",
        "section_position": "stack",
        "title_offset_x_pct": 0,
        "section_offset_x_pct": 0,
        "font_family": "Arial, Helvetica, sans-serif",
        "title_font_family": "",
        "section_font_family": "",
        "target_width_px": 1920,
        "target_height_px": 1080,
        "safe_margin_top_pct": 5,
        "safe_margin_right_pct": 6,
        "safe_margin_bottom_pct": 5,
        "safe_margin_left_pct": 6,
    }


def _default_state() -> dict[str, Any]:
    return {
        "title": "",
        "author": "",
        "section": "",
        "section_type": "",
        "text": "",
        "index": -1,
        "total": 0,
        "config": _default_config(),
        "configs": {"primary": _default_config(), "secondary": _default_config()},
        "secondary_enabled": True,
        "blanked": {"primary": False, "secondary": False},
    }


_STATE_META_KEYS = frozenset({"config", "configs", "secondary_enabled", "blanked"})


def _display_key(display: str) -> str:
    return "secondary" if display == "secondary" else "primary"


@dataclass
class LyricsServer:
    host: str = "127.0.0.1"
    port: int = 8765
    _state: dict[str, Any] = field(default_factory=_default_state)
    _config: dict[str, Any] = field(default_factory=_default_config)
    _configs: dict[str, dict[str, Any]] = field(
        default_factory=lambda: {"primary": _default_config(), "secondary": _default_config()}
    )
    _secondary_enabled: bool = True
    _blanked: dict[str, bool] = field(default_factory=lambda: {"primary": False, "secondary": False})
    _thread: threading.Thread | None = None
    _socketio: SocketIO | None = None
    _app: Flask | None = None
    _started: threading.Event = field(default_factory=threading.Event)
    _failed: threading.Event = field(default_factory=threading.Event)
    _subscribers: list[queue.Queue] = field(default_factory=list, repr=False, compare=False)
    _subscribers_lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)
    error: str | None = None

    def _build(self) -> None:
        app = Flask(__name__)
        app.config["SECRET_KEY"] = "songbridge-local"
        socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading", logger=False, engineio_logger=False)

        @app.get("/")
        def index():
            return render_display_html(self._state, display="primary")

        @app.get("/display")
        def display():
            return render_display_html(self._state, display="primary")

        @app.get("/display/primary")
        def display_primary():
            return render_display_html(self._state, display="primary")

        @app.get("/display/secondary")
        def display_secondary():
            return render_display_html(self._state, display="secondary")

        @app.get("/health")
        def health():
            response = jsonify({"ok": True, "state": self._state, "config": self._config})
            response.headers["Cache-Control"] = "no-store"
            return response

        @app.get("/events")
        def events():
            subscriber: queue.Queue = queue.Queue(maxsize=8)
            with self._subscribers_lock:
                self._subscribers.append(subscriber)

            def stream():
                try:
                    yield "retry: 1000\n\n"
                    yield f"data: {json.dumps(self._state)}\n\n"
                    while True:
                        try:
                            state = subscriber.get(timeout=15)
                        except queue.Empty:
                            yield ": keep-alive\n\n"
                            continue
                        yield f"data: {json.dumps(state)}\n\n"
                finally:
                    with self._subscribers_lock:
                        if subscriber in self._subscribers:
                            self._subscribers.remove(subscriber)

            return Response(
                stream_with_context(stream()),
                mimetype="text/event-stream",
                headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
            )

        @socketio.on("connect")
        def on_connect():
            socketio.emit("state", self._state)

        self._app = app
        self._socketio = socketio

    @property
    def url(self) -> str:
        return self.primary_url

    @property
    def primary_url(self) -> str:
        return f"http://{self.host}:{self.port}/display"

    @property
    def secondary_url(self) -> str:
        return f"http://{self.host}:{self.port}/display/secondary"

    def url_for(self, display: str) -> str:
        return self.secondary_url if display == "secondary" else self.primary_url

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._failed.is_set()

    def start(self) -> None:
        if self.is_running:
            return
        self.error = None
        self._failed.clear()
        self._started.clear()
        self._state = {**_default_state(), **self._meta_state()}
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

        self._thread = threading.Thread(target=run, name="songbridge-lyrics-server", daemon=True)
        self._thread.start()
        # give it a moment to fail fast (port in use etc.)
        self._started.wait(timeout=1.0)
        time.sleep(0.3)
        if self._failed.is_set() and self.error:
            raise RuntimeError(self.error)

    def _notify_subscribers(self) -> None:
        state = self._state
        with self._subscribers_lock:
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(state)
            except queue.Full:
                try:
                    subscriber.get_nowait()
                    subscriber.put_nowait(state)
                except queue.Empty:
                    pass

    def _meta_state(self) -> dict[str, Any]:
        return {
            "config": dict(self._configs["primary"]),
            "configs": {
                "primary": dict(self._configs["primary"]),
                "secondary": dict(self._configs["secondary"]),
            },
            "secondary_enabled": bool(self._secondary_enabled),
            "blanked": dict(self._blanked),
        }

    def _sync_state(self) -> None:
        # Preserve current slide/content; only refresh display configs and flags.
        current = {k: v for k, v in self._state.items() if k not in _STATE_META_KEYS}
        self._state = {**_default_state(), **current, **self._meta_state()}
        self._notify_subscribers()
        if self._socketio is not None:
            try:
                self._socketio.emit("state", self._state)
            except Exception:
                pass

    def set_config(self, config: dict[str, Any], display: str = "primary") -> None:
        key = _display_key(display)
        self._configs[key] = {**_default_config(), **(config or {})}
        if key == "primary":
            self._config = self._configs["primary"]
        self._sync_state()

    def set_display_configs(
        self, configs: dict[str, dict[str, Any]], secondary_enabled: bool | None = None
    ) -> None:
        configs = configs or {}
        self._configs["primary"] = {**_default_config(), **(configs.get("primary") or {})}
        self._configs["secondary"] = {**_default_config(), **(configs.get("secondary") or {})}
        self._config = self._configs["primary"]
        if secondary_enabled is not None:
            self._secondary_enabled = bool(secondary_enabled)
        self._sync_state()

    def set_secondary_enabled(self, enabled: bool) -> None:
        self._secondary_enabled = bool(enabled)
        self._sync_state()

    def set_blanked(self, display: str, blanked: bool) -> None:
        self._blanked[_display_key(display)] = bool(blanked)
        self._sync_state()

    def publish(self, payload: dict[str, Any]) -> None:
        base = {k: v for k, v in self._state.items() if k not in _STATE_META_KEYS}
        merged = {**_default_state(), **base, **(payload or {})}
        merged.update(self._meta_state())
        self._state = merged
        self._notify_subscribers()
        if self._socketio is not None:
            try:
                self._socketio.emit("state", self._state)
            except Exception:
                pass

    def clear(self) -> None:
        self.publish({"title": self._state.get("title", ""), "author": self._state.get("author", ""), "text": "", "section": "", "index": -1, "total": self._state.get("total", 0)})
