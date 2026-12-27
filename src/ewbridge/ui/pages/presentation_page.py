from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
    QSpinBox,
    QLineEdit,
)

from ewbridge.config.settings import AppSettings, display_config_from_settings
from ewbridge.models.slide import Slide
from ewbridge.services.category_service import CategoryService
from ewbridge.services.slide_service import build_slides_for_song
from ewbridge.services.song_service import SongService
from ewbridge.ui.live_preview import LiveDisplayPreview


class PresentationPage(QWidget):
    live_state_changed = Signal(dict)
    live_cleared = Signal()

    def __init__(self, song_service: SongService, category_service: CategoryService, server_url: str = "", parent: QWidget | None = None, settings: AppSettings | None = None) -> None:
        super().__init__(parent)
        self.song_service = song_service
        self.category_service = category_service
        self._server_url = server_url
        self._settings = settings or AppSettings()
        self._current_song_id: int | None = None
        self._slides: list[Slide] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(10)

        title = QLabel("Presentation")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        self.subtitle = QLabel("Select a song, preview slides, and control live output. vMix Browser source URL: " + (server_url or "(server not started)"))
        self.subtitle.setObjectName("Muted")
        self.subtitle.setWordWrap(True)
        self.subtitle.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.subtitle)

        splitter = QSplitter()
        splitter.setOrientation(Qt.Orientation.Horizontal)
        root.addWidget(splitter, 1)

        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.setSpacing(8)
        left_l.addWidget(QLabel("Songs"))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search songs...")
        self.search_edit.textChanged.connect(self.refresh_songs)
        left_l.addWidget(self.search_edit)
        self.song_list = QListWidget()
        self.song_list.currentItemChanged.connect(self._on_song_selected)
        left_l.addWidget(self.song_list, 1)
        splitter.addWidget(left)

        mid = QWidget()
        mid_l = QVBoxLayout(mid)
        mid_l.setContentsMargins(0, 0, 0, 0)
        mid_l.setSpacing(8)
        mid_l.addWidget(QLabel("Slides"))
        self.slide_list = QListWidget()
        self.slide_list.currentRowChanged.connect(self._on_slide_changed)
        mid_l.addWidget(self.slide_list, 1)
        splitter.addWidget(mid)

        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.setSpacing(8)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Lines/slide:"))
        self.lines_spin = QSpinBox()
        self.lines_spin.setRange(1, 12)
        self.lines_spin.setValue(4)
        self.lines_spin.valueChanged.connect(self._rebuild_slides)
        controls.addWidget(self.lines_spin)
        controls.addStretch(1)
        self.prev_btn = QPushButton("Previous")
        self.prev_btn.setProperty("secondary", True)
        self.prev_btn.clicked.connect(self.prev_slide)
        self.next_btn = QPushButton("Next")
        self.next_btn.clicked.connect(self.next_slide)
        self.black_btn = QPushButton("Black/Clear")
        self.black_btn.setProperty("secondary", True)
        self.black_btn.clicked.connect(self.clear_live)
        controls.addWidget(self.prev_btn)
        controls.addWidget(self.next_btn)
        controls.addWidget(self.black_btn)
        right_l.addLayout(controls)

        self.current_meta = QLabel("No song selected")
        self.current_meta.setObjectName("Muted")
        right_l.addWidget(self.current_meta)

        preview_caption = QLabel("Live output preview")
        preview_caption.setObjectName("Muted")
        right_l.addWidget(preview_caption)

        preview_card = QFrame()
        preview_card.setObjectName("Card")
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        self.preview = LiveDisplayPreview()
        self.preview.setMinimumHeight(320)
        preview_layout.addWidget(self.preview)
        right_l.addWidget(preview_card, 1)
        splitter.addWidget(right)

        splitter.setSizes([320, 320, 640])
        self.refresh_songs()

    def set_server_url(self, url: str) -> None:
        self._server_url = url
        self.subtitle.setText("Select a song, preview slides, and control live output. vMix Browser source URL: " + (url or "(server not started)"))
        self.subtitle.setToolTip(self._server_url)

    def refresh(self) -> None:
        self.refresh_songs()

    def refresh_songs(self) -> None:
        current_id = self._current_song_id
        query = self.search_edit.text().strip()
        songs = self.song_service.list_songs(query=query, sort="title")
        self.song_list.blockSignals(True)
        self.song_list.clear()
        selected_row = 0
        for i, s in enumerate(songs):
            item = QListWidgetItem(f"{s.title}" + (f" — {s.author}" if s.author else ""))
            item.setData(Qt.ItemDataRole.UserRole, s.id)
            self.song_list.addItem(item)
            if current_id and s.id == current_id:
                selected_row = i
        self.song_list.blockSignals(False)
        if self.song_list.count() > 0:
            self.song_list.setCurrentRow(selected_row)
        else:
            self._current_song_id = None
            self._slides = []
            self.slide_list.clear()
            self._refresh_preview(self._empty_payload())
            self.current_meta.setText("No songs found")

    def _on_song_selected(self, current: QListWidgetItem | None, _prev: QListWidgetItem | None = None) -> None:
        if not current:
            return
        song_id = int(current.data(Qt.ItemDataRole.UserRole))
        self._current_song_id = song_id
        try:
            self.song_service.mark_song_used(song_id)
        except Exception:
            pass
        self._rebuild_slides()

    def _song_title_for_current(self) -> str:
        if not self._current_song_id:
            return ""
        song = self.song_service.get_song(self._current_song_id)
        return song.title if song else ""

    def _section_color(self, label: str) -> QColor:
        l = (label or "").strip().lower()
        if not l or l.startswith("[section label"):
            return QColor("#E6C86E")
        if l.startswith("verse"):
            return QColor("#7CC7FF")
        if l.startswith("chorus"):
            return QColor("#7CFF9B")
        if l.startswith("bridge"):
            return QColor("#FFB86B")
        if l.startswith("pre-chorus") or l.startswith("pre chorus"):
            return QColor("#C79BFF")
        if l.startswith("tag"):
            return QColor("#FFD86B")
        if l.startswith("ending") or l.startswith("outro"):
            return QColor("#FF8FA3")
        if l.startswith("intro"):
            return QColor("#8CEBFF")
        return QColor("#D8DEE9")

    def _rebuild_slides(self) -> None:
        if not self._current_song_id:
            return
        song = self.song_service.get_song(self._current_song_id)
        if not song:
            return
        self._slides = build_slides_for_song(song, lines_per_slide=self.lines_spin.value())
        self.slide_list.blockSignals(True)
        self.slide_list.clear()
        for sl in self._slides:
            label = (sl.section_label or "").strip() or "[Section label]"
            item = QListWidgetItem(f"{sl.index + 1}. {label}")
            item.setData(Qt.ItemDataRole.UserRole, sl.index)
            item.setForeground(self._section_color(label))
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            self.slide_list.addItem(item)
        self.slide_list.blockSignals(False)
        self.current_meta.setText(f"{song.title} - {len(self._slides)} slide(s)")
        if self._slides:
            self.slide_list.setCurrentRow(0)
        else:
            if hasattr(self, "section_label_preview"):
                self.section_label_preview.setText("")
            self._refresh_preview(self._empty_payload())

    def _emit_current(self) -> None:
        payload = self.current_payload()
        self._refresh_preview(payload)
        self.live_state_changed.emit(payload)

    def _on_slide_changed(self, row: int) -> None:
        if row < 0 or row >= len(self._slides):
            return
        sl = self._slides[row]
        label = (sl.section_label or "").strip() or "[Section label]"
        color = self._section_color(label).name()
        if hasattr(self, "section_label_preview"):
            self.section_label_preview.setText(label)
            self.section_label_preview.setStyleSheet(f"font-size: 18px; font-weight: 700; padding: 4px 2px; color: {color};")
        self.current_meta.setText(f"{self._song_title_for_current()} - Slide {sl.index + 1}/{len(self._slides)} | {label}")
        self._emit_current()

    def next_slide(self) -> None:
        if not self._slides:
            return
        row = self.slide_list.currentRow()
        if row < self.slide_list.count() - 1:
            self.slide_list.setCurrentRow(row + 1)

    def prev_slide(self) -> None:
        if not self._slides:
            return
        row = self.slide_list.currentRow()
        if row > 0:
            self.slide_list.setCurrentRow(row - 1)

    def clear_live(self) -> None:
        cleared = self.current_payload()
        cleared.update({"section": "", "text": "", "index": -1})
        self._refresh_preview(cleared)
        self.current_meta.setText((self.current_meta.text().split(" | ")[0]) + " | (cleared)")
        self.live_cleared.emit()

    def current_payload(self) -> dict:
        row = self.slide_list.currentRow()
        if row < 0 or row >= len(self._slides):
            return {"title": "", "section": "", "text": "", "index": -1, "total": len(self._slides)}
        sl = self._slides[row]
        song = self.song_service.get_song(sl.song_id) if sl.song_id else None
        return {
            "title": song.title if song else "",
            "author": song.author if song else "",
            "section": sl.section_label,
            "section_type": sl.section_type,
            "text": sl.text,
            "index": sl.index,
            "total": len(self._slides),
        }

    def set_display_settings(self, settings: AppSettings) -> None:
        self._settings = settings
        self._refresh_preview()

    def _empty_payload(self) -> dict:
        return {"title": "", "author": "", "section": "", "section_type": "", "text": "", "index": -1, "total": len(self._slides)}

    def _refresh_preview(self, payload: dict | None = None) -> None:
        state = dict(self.current_payload() if payload is None else payload)
        state.setdefault("title", "")
        state.setdefault("section", "")
        state.setdefault("text", "")
        state["config"] = display_config_from_settings(self._settings)
        self.preview.set_state(state)
