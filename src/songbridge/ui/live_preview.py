from __future__ import annotations

import json
import logging
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from songbridge.server.lyrics_server import render_display_html

logger = logging.getLogger(__name__)

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView  # type: ignore[import-not-found]
    _WEBENGINE_IMPORT_ERROR: Exception | None = None
except Exception as exc:  # pragma: no cover - environment dependent
    QWebEngineView = None  # type: ignore[assignment,misc]
    _WEBENGINE_IMPORT_ERROR = exc


def _clamp_int(value: Any, fallback: int, lo: int, hi: int) -> int:
    try:
        n = int(value)
    except Exception:
        return fallback
    return max(lo, min(hi, n))


if QWebEngineView is not None:

    class _DisplayView(QWebEngineView):
        """Renders the exact live-display page/HTML so previews match the vMix output."""

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._state: dict[str, Any] = {}
            self._display = "primary"
            self._loaded = False
            self._loading = False
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            page = self.page()
            if page is not None:
                page.setBackgroundColor(QColor("#16171b"))
            self.loadFinished.connect(self._on_load_finished)

        def state(self) -> dict[str, Any]:
            return dict(self._state)

        def set_state(self, state: dict[str, Any], display: str = "primary") -> None:
            display = "secondary" if display == "secondary" else "primary"
            display_changed = display != self._display and self._loaded
            self._state = dict(state)
            self._display = display
            if self._loaded and not display_changed:
                self._push_state()
                return
            if not self._loading:
                self._loading = True
                try:
                    self.setHtml(render_display_html(self._state, preview=True, display=self._display))
                except Exception:
                    self._loading = False
                    logger.exception("Failed to render live preview HTML")

        def _push_state(self) -> None:
            if not self._state:
                return
            try:
                payload = json.dumps(self._state)
                self.page().runJavaScript(f"render({payload});")
            except Exception:
                logger.exception("Failed to update live preview")

        def _on_load_finished(self, ok: bool) -> None:
            self._loading = False
            self._loaded = bool(ok)
            if self._loaded:
                self._push_state()
            else:
                logger.warning("Live preview page failed to load")

else:

    class _DisplayView(QLabel):  # type: ignore[no-redef]
        """Fallback preview when QtWebEngine is unavailable."""

        def __init__(self, parent: QWidget | None = None) -> None:
            super().__init__(parent)
            self._state: dict[str, Any] = {}
            self.setWordWrap(True)
            self.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.setText("Live output preview unavailable: Qt WebEngine could not be loaded.")
            logger.warning("Qt WebEngine unavailable; using fallback preview: %s", _WEBENGINE_IMPORT_ERROR)

        def state(self) -> dict[str, Any]:
            return dict(self._state)

        def set_state(self, state: dict[str, Any], display: str = "primary") -> None:
            self._state = dict(state)
            blanked = self._state.get("blanked") or {}
            text = "" if blanked.get(display) else "\n".join(
                p for p in (state.get("title", ""), state.get("section", ""), state.get("text", "")) if p
            )
            if text:
                self.setText(text)
            else:
                self.setText("")


class LiveDisplayPreview(QWidget):
    """Preview canvas that always keeps the target resolution's aspect ratio."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._target_w = 1920
        self._target_h = 1080
        self._display = "primary"
        self._active = True
        self._state: dict[str, Any] = {}
        self._view = _DisplayView(self)
        self._view.setParent(self)
        self._view.show()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(120)

    def state(self) -> dict[str, Any]:
        return self._view.state()

    def display(self) -> str:
        return self._display

    def is_active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        """Pause rendering for hidden/closed previews and resume with the latest state."""
        self._active = bool(active)
        self._view.setVisible(self._active)
        if self._active and self._state:
            self._view.set_state(self._state, display=self._display)
        self._layout_view()

    def set_state(self, state: dict[str, Any], display: str = "primary") -> None:
        self._state = dict(state)
        self._display = "secondary" if display == "secondary" else "primary"
        cfg = state.get("config") or {}
        self._target_w = _clamp_int(cfg.get("target_width_px"), 1920, 320, 7680)
        self._target_h = _clamp_int(cfg.get("target_height_px"), 1080, 240, 4320)
        if self._active:
            self._view.set_state(state, display=self._display)
        self._layout_view()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._layout_view()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#16171b"))

    def _layout_view(self) -> None:
        width = self.width()
        height = self.height()
        if width <= 0 or height <= 0:
            return
        scale = min(width / self._target_w, height / self._target_h)
        view_w = max(1, int(round(self._target_w * scale)))
        view_h = max(1, int(round(self._target_h * scale)))
        offset_x = (width - view_w) // 2
        offset_y = (height - view_h) // 2
        self._view.setGeometry(offset_x, offset_y, view_w, view_h)
