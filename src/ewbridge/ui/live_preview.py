from __future__ import annotations

import json
import logging
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QWidget

from ewbridge.server.lyrics_server import render_display_html

logger = logging.getLogger(__name__)

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView  # type: ignore[import-not-found]
    _WEBENGINE_IMPORT_ERROR: Exception | None = None
except Exception as exc:  # pragma: no cover - environment dependent
    QWebEngineView = None  # type: ignore[assignment,misc]
    _WEBENGINE_IMPORT_ERROR = exc


if QWebEngineView is not None:

    class LiveDisplayPreview(QWebEngineView):
        """Renders the exact live-display page/HTML so previews match the vMix output."""

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._state: dict[str, Any] = {}
            self._loaded = False
            self._loading = False
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            page = self.page()
            if page is not None:
                page.setBackgroundColor(QColor("#16171b"))
            self.loadFinished.connect(self._on_load_finished)

        def state(self) -> dict[str, Any]:
            return dict(self._state)

        def set_state(self, state: dict[str, Any]) -> None:
            self._state = dict(state)
            if self._loaded:
                self._push_state()
            elif not self._loading:
                self._loading = True
                try:
                    self.setHtml(render_display_html(self._state, preview=True))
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

    class LiveDisplayPreview(QLabel):  # type: ignore[no-redef]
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

        def set_state(self, state: dict[str, Any]) -> None:
            self._state = dict(state)
            parts = [state.get("title", ""), state.get("section", ""), state.get("text", "")]
            text = "\n".join(p for p in parts if p)
            if text:
                self.setText(text)
