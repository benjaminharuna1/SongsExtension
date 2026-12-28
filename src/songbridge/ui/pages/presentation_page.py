from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QStandardPaths, QTimer, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from songbridge.config.settings import AppSettings, display_config_from_settings, display_configs_from_settings
from songbridge.models.slide import Slide
from songbridge.services.category_service import CategoryService
from songbridge.services.display_preference_service import DisplayPreferenceService, lines_options, lines_option_label
from songbridge.services.schedule_file import load_schedule_file as read_schedule_file
from songbridge.services.schedule_file import save_schedule_file as write_schedule_file
from songbridge.services.slide_service import build_slides_for_song, section_display_label, section_explicit_label
from songbridge.services.song_service import SongService
from songbridge.ui.dialogs.add_songs_dialog import AddSongsToScheduleDialog
from songbridge.ui.dialogs.song_editor_dialog import SongEditorDialog
from songbridge.ui.live_preview import LiveDisplayPreview


class SmoothScrollListWidget(QListWidget):
    """List widget with browser-like per-pixel smooth wheel scrolling."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._scroll_target = 0
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._scroll_timer.setInterval(16)
        self._scroll_timer.timeout.connect(self._animate_scroll_step)
        self.verticalScrollBar().sliderPressed.connect(self.stop_smooth_scroll)

    def stop_smooth_scroll(self) -> None:
        self._scroll_timer.stop()
        self._scroll_target = self.verticalScrollBar().value()

    def scroll_by_pixels(self, delta: int) -> None:
        bar = self.verticalScrollBar()
        if bar.maximum() <= bar.minimum() or delta == 0:
            return
        if not self._scroll_timer.isActive():
            self._scroll_target = bar.value()
        target = max(bar.minimum(), min(bar.maximum(), self._scroll_target + int(delta)))
        self._scroll_target = target
        if not self._scroll_timer.isActive() and target != bar.value():
            self._scroll_timer.start()

    def _animate_scroll_step(self) -> None:
        bar = self.verticalScrollBar()
        self._scroll_target = max(bar.minimum(), min(bar.maximum(), self._scroll_target))
        current = bar.value()
        diff = self._scroll_target - current
        if diff == 0:
            self._scroll_timer.stop()
            return
        step = int(round(diff * 0.22))
        if step == 0:
            step = 1 if diff > 0 else -1
        bar.setValue(current + step)
        if bar.value() == self._scroll_target:
            self._scroll_timer.stop()

    def wheelEvent(self, event) -> None:  # type: ignore[override]
        pixel_delta = event.pixelDelta().y()
        angle_delta = event.angleDelta().y()
        if pixel_delta:
            self.scroll_by_pixels(-pixel_delta)
        elif angle_delta:
            self.scroll_by_pixels(int(-(angle_delta / 120.0) * 90))
        else:
            super().wheelEvent(event)
            return
        event.accept()


class PresentationPage(QWidget):
    live_state_changed = Signal(dict)
    live_cleared = Signal()
    default_lines_changed = Signal(int)
    song_edited = Signal(int)
    blank_display_changed = Signal(str, bool)
    preview_visibility_changed = Signal(str, bool)
    state_changed = Signal()  # schedule/slide/selection/blank state changed (for PiP view)

    def __init__(
        self,
        song_service: SongService,
        category_service: CategoryService,
        server_url: str = "",
        parent: QWidget | None = None,
        settings: AppSettings | None = None,
        display_preference_service: DisplayPreferenceService | None = None,
        secondary_url: str = "",
    ) -> None:
        super().__init__(parent)
        self.song_service = song_service
        self.category_service = category_service
        self.display_pref_service = display_preference_service or DisplayPreferenceService(song_service.db_path)
        self._server_url = server_url
        self._secondary_url = secondary_url
        self._settings = settings or AppSettings()
        self._blanked = {"primary": False, "secondary": False}
        self._current_song_id: int | None = None
        self._schedule_ids: list[int] = []
        self._slides: list[Slide] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(10)

        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title = QLabel("Presentation")
        title.setObjectName("PageTitle")
        title_col.addWidget(title)
        self.subtitle = QLabel(self._subtitle_text())
        self.subtitle.setObjectName("Muted")
        self.subtitle.setWordWrap(True)
        title_col.addWidget(self.subtitle)

        urls_row = QHBoxLayout()
        urls_row.setSpacing(8)
        self.primary_url_label = QLabel(f"Primary: {server_url or '(server not started)'}")
        self.primary_url_label.setObjectName("Muted")
        self.primary_url_label.setWordWrap(False)
        self.primary_url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.secondary_url_label = QLabel(f"Secondary: {secondary_url or '(no secondary URL)'}")
        self.secondary_url_label.setObjectName("Muted")
        self.secondary_url_label.setWordWrap(False)
        self.secondary_url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        urls_row.addWidget(self.primary_url_label)
        urls_row.addWidget(QLabel("|"))
        urls_row.addWidget(self.secondary_url_label)
        urls_row.addStretch(1)
        title_col.addLayout(urls_row)
        header.addLayout(title_col, 1)

        self.add_songs_btn = QPushButton("Add Songs")
        self.add_songs_btn.setToolTip("Search for songs and add them to the schedule.")
        self.add_songs_btn.clicked.connect(self.open_add_songs_dialog)
        header.addWidget(self.add_songs_btn, 0, Qt.AlignmentFlag.AlignTop)
        self.open_btn = QPushButton("Open Schedule...")
        self.open_btn.setProperty("secondary", True)
        self.open_btn.setToolTip("Load a saved presentation schedule from a JSON file.")
        self.open_btn.clicked.connect(self.open_schedule_file)
        header.addWidget(self.open_btn, 0, Qt.AlignmentFlag.AlignTop)
        self.save_btn = QPushButton("Save Schedule...")
        self.save_btn.setToolTip("Save the current schedule to a JSON file.")
        self.save_btn.clicked.connect(self.save_schedule_file)
        header.addWidget(self.save_btn, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        splitter = QSplitter()
        splitter.setOrientation(Qt.Orientation.Horizontal)
        root.addWidget(splitter, 1)

        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.setSpacing(8)
        schedule_header_row = QHBoxLayout()
        schedule_header_row.setSpacing(6)
        self.schedule_header = QLabel("Schedule (0)")
        schedule_header_row.addWidget(self.schedule_header)
        schedule_header_row.addStretch(1)
        self.edit_song_btn = QPushButton("Edit Song")
        self.edit_song_btn.setProperty("secondary", True)
        self.edit_song_btn.setToolTip(
            "Edit the selected song's title, metadata, and lyrics (changes apply everywhere this song is used)."
        )
        self.edit_song_btn.clicked.connect(self.edit_selected_schedule_song)
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setProperty("secondary", True)
        self.remove_btn.clicked.connect(self.remove_selected_schedule_song)
        self.up_btn = QPushButton("Up")
        self.up_btn.setProperty("secondary", True)
        self.up_btn.clicked.connect(self.move_schedule_up)
        self.down_btn = QPushButton("Down")
        self.down_btn.setProperty("secondary", True)
        self.down_btn.clicked.connect(self.move_schedule_down)
        schedule_header_row.addWidget(self.edit_song_btn)
        schedule_header_row.addWidget(self.remove_btn)
        schedule_header_row.addWidget(self.up_btn)
        schedule_header_row.addWidget(self.down_btn)
        left_l.addLayout(schedule_header_row)

        self.schedule_list = QListWidget()
        self.schedule_list.currentRowChanged.connect(self._on_schedule_row_changed)
        self.schedule_list.itemDoubleClicked.connect(lambda _item: self.edit_selected_schedule_song())
        left_l.addWidget(self.schedule_list, 1)

        self.schedule_hint = QLabel("Click Add Songs to search and add songs, or use Song Library → Add to Schedule.")
        self.schedule_hint.setObjectName("Muted")
        self.schedule_hint.setWordWrap(True)
        left_l.addWidget(self.schedule_hint)
        splitter.addWidget(left)

        mid = QWidget()
        mid_l = QVBoxLayout(mid)
        mid_l.setContentsMargins(0, 0, 0, 0)
        mid_l.setSpacing(8)
        slide_header = QHBoxLayout()
        slide_header.setSpacing(6)
        slide_header.addWidget(QLabel("Slides"))
        slide_header.addStretch(1)
        slide_header.addWidget(QLabel("Show:"))
        self.slide_view_combo = QComboBox()
        self.slide_view_combo.setToolTip("Choose whether slide rows show full lyrics or section labels only.")
        self.slide_view_combo.addItem("Full lyrics", "lyrics")
        self.slide_view_combo.addItem("Labels only", "labels")
        self.slide_view_combo.currentIndexChanged.connect(self._apply_slide_view_text)
        slide_header.addWidget(self.slide_view_combo)
        mid_l.addLayout(slide_header)
        self.slide_list = SmoothScrollListWidget()
        self.slide_list.setWordWrap(True)
        self.slide_list.setResizeMode(QListView.ResizeMode.Adjust)
        self.slide_list.setUniformItemSizes(False)
        self.slide_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.slide_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.slide_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.slide_list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.slide_list.currentRowChanged.connect(self._on_slide_changed)
        mid_l.addWidget(self.slide_list, 1)
        splitter.addWidget(mid)

        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.setSpacing(8)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Lines/slide (default):"))
        self.lines_spin = QSpinBox()
        self.lines_spin.setRange(0, 12)
        self.lines_spin.setSpecialValueText("0 (All)")
        self.lines_spin.setToolTip(
            "Default lines shown per slide for songs without a per-song setting. "
            "0 shows all lines of each section at once."
        )
        self.lines_spin.blockSignals(True)
        self.lines_spin.setValue(int(self._settings.default_lines_per_slide))
        self.lines_spin.blockSignals(False)
        self.lines_spin.valueChanged.connect(self._on_default_lines_changed)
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

        song_display_row = QHBoxLayout()
        song_display_row.setSpacing(6)
        song_display_row.addWidget(QLabel("For this song:"))
        self.song_lines_combo = QComboBox()
        self.song_lines_combo.setToolTip(
            "Display-only line count for the selected song. 0 shows all lines of each section at once; "
            "song lyrics and sections are never changed."
        )
        self._populate_song_lines_combo()
        self.song_lines_combo.currentIndexChanged.connect(self._on_song_lines_combo_changed)
        song_display_row.addWidget(self.song_lines_combo, 1)
        self.song_lines_save_btn = QPushButton("Save Display")
        self.song_lines_save_btn.setProperty("secondary", True)
        self.song_lines_save_btn.setToolTip("Save this display setting for the selected song.")
        self.song_lines_save_btn.setEnabled(False)
        self.song_lines_save_btn.clicked.connect(self.save_song_display_setting)
        song_display_row.addWidget(self.song_lines_save_btn)
        right_l.addLayout(song_display_row)

        self.display_hint = QLabel("")
        self.display_hint.setObjectName("Muted")
        self.display_hint.setWordWrap(True)
        right_l.addWidget(self.display_hint)

        self.current_meta = QLabel("Schedule is empty")
        self.current_meta.setObjectName("Muted")
        right_l.addWidget(self.current_meta)

        preview_bar = QHBoxLayout()
        preview_bar.setSpacing(6)
        preview_caption = QLabel("Live output previews")
        preview_caption.setObjectName("Muted")
        preview_bar.addWidget(preview_caption)
        preview_bar.addStretch(1)
        self.show_primary_btn = QPushButton("Show Primary")
        self.show_primary_btn.setProperty("secondary", True)
        self.show_primary_btn.clicked.connect(lambda: self.set_preview_visible("primary", True))
        self.show_secondary_btn = QPushButton("Show Secondary")
        self.show_secondary_btn.setProperty("secondary", True)
        self.show_secondary_btn.clicked.connect(lambda: self.set_preview_visible("secondary", True))
        preview_bar.addWidget(self.show_primary_btn)
        preview_bar.addWidget(self.show_secondary_btn)
        right_l.addLayout(preview_bar)

        self.preview_splitter = QSplitter(Qt.Orientation.Vertical)
        self.preview_splitter.setChildrenCollapsible(False)
        right_l.addWidget(self.preview_splitter, 1)

        def make_preview_panel(display: str) -> tuple[QFrame, LiveDisplayPreview, QPushButton, QPushButton, QLabel]:
            card = QFrame()
            card.setObjectName("Card")
            card_l = QVBoxLayout(card)
            card_l.setContentsMargins(0, 0, 0, 0)
            card_l.setSpacing(4)

            header = QHBoxLayout()
            header.setContentsMargins(10, 6, 10, 2)
            header.setSpacing(6)
            caption = QLabel("Primary display" if display == "primary" else "Secondary display")
            caption.setObjectName("Muted")
            header.addWidget(caption)
            header.addStretch(1)
            blank_btn = QPushButton("Blank")
            blank_btn.setProperty("secondary", True)
            blank_btn.setCheckable(True)
            blank_btn.setToolTip(f"Blank or unblank the {display} browser output without affecting the other display.")
            blank_btn.toggled.connect(lambda checked, d=display: self._on_blank_toggled(d, checked))
            close_btn = QPushButton("Close")
            close_btn.setProperty("secondary", True)
            close_btn.setToolTip(f"Hide the {display} preview panel (the browser output keeps running).")
            close_btn.clicked.connect(lambda _=False, d=display: self.set_preview_visible(d, False))
            header.addWidget(blank_btn)
            header.addWidget(close_btn)
            card_l.addLayout(header)

            preview = LiveDisplayPreview()
            preview.setMinimumHeight(120)
            card_l.addWidget(preview, 1)
            return card, preview, blank_btn, close_btn, caption

        self.primary_panel, self.preview, self.primary_blank_btn, self.primary_close_btn, self.primary_caption = make_preview_panel("primary")
        self.secondary_panel, self.secondary_preview, self.secondary_blank_btn, self.secondary_close_btn, self.secondary_caption = make_preview_panel("secondary")
        self.preview_splitter.addWidget(self.primary_panel)
        self.preview_splitter.addWidget(self.secondary_panel)
        self.preview_splitter.setSizes([300, 300])

        splitter.addWidget(right)
        splitter.setSizes([320, 320, 640])
        self._sync_preview_visibility_panels()
        self._refresh_schedule_list()

    @staticmethod
    def _subtitle_text(url: str = "") -> str:
        return (
            "Build a schedule, preview slides, and control live output. "
            "Add songs with Add Songs or from the Song Library."
        )

    def set_server_url(self, url: str) -> None:
        self._server_url = url
        self.primary_url_label.setText(f"Primary: {url or '(server not started)'}")
        self.primary_url_label.setToolTip(url)

    def set_secondary_url(self, url: str) -> None:
        self._secondary_url = url
        self.secondary_url_label.setText(f"Secondary: {url or '(no secondary URL)'}")
        self.secondary_url_label.setToolTip(url)

    def _sync_preview_visibility_panels(self) -> None:
        for display, card, preview, show_btn in (
            ("primary", self.primary_panel, self.preview, self.show_primary_btn),
            ("secondary", self.secondary_panel, self.secondary_preview, self.show_secondary_btn),
        ):
            visible = bool(getattr(self._settings, f"presentation_show_{display}_preview", True))
            card.setVisible(visible)
            preview.set_active(visible)
            show_btn.setVisible(not visible)

    def set_preview_visible(self, display: str, visible: bool) -> None:
        key = "secondary" if display == "secondary" else "primary"
        card = self.primary_panel if key == "primary" else self.secondary_panel
        preview = self.preview if key == "primary" else self.secondary_preview
        show_btn = self.show_primary_btn if key == "primary" else self.show_secondary_btn
        card.setVisible(visible)
        preview.set_active(visible)
        show_btn.setVisible(not visible)
        setattr(self._settings, f"presentation_show_{key}_preview", visible)
        self.preview_visibility_changed.emit(key, bool(visible))

    def _on_blank_toggled(self, display: str, blanked: bool) -> None:
        key = "secondary" if display == "secondary" else "primary"
        self._blanked[key] = bool(blanked)
        btn = self.primary_blank_btn if key == "primary" else self.secondary_blank_btn
        btn.setText("Unblank" if blanked else "Blank")
        self._refresh_preview()
        self.blank_display_changed.emit(key, bool(blanked))
        self.state_changed.emit()

    def set_blanked(self, display: str, blanked: bool) -> None:
        btn = self.primary_blank_btn if display == "primary" else self.secondary_blank_btn
        if btn.isChecked() != bool(blanked):
            btn.setChecked(bool(blanked))
        else:
            self._on_blank_toggled(display, blanked)

    def control_state(self) -> dict:
        """Snapshot of schedule/slide state for companion views (e.g. PiP window)."""
        current_row = self.schedule_list.currentRow()
        schedule = []
        for row, sid in enumerate(self._schedule_ids):
            song = self.song_service.get_song(sid)
            schedule.append({
                "row": row,
                "song_id": sid,
                "title": song.title if song else f"#{sid}",
                "author": getattr(song, "author", "") if song else "",
                "selected": row == current_row,
            })
        mode = self._slide_view_mode()
        slides = []
        for sl in self._slides:
            label = self._slide_label(sl)
            slides.append({
                "row": sl.index,
                "label": label,
                "text": self._slide_item_text(sl, mode),
                "color": self._section_color(label).name(),
                "selected": sl.index == self.slide_list.currentRow(),
            })
        return {
            "schedule": schedule,
            "slides": slides,
            "song_title": self._song_title_for_current(),
            "schedule_row": current_row,
            "slide_row": self.slide_list.currentRow(),
            "slide_count": len(self._slides),
            "blanked": dict(self._blanked),
            "secondary_enabled": bool(self._settings.secondary_enabled),
            "view_mode": mode,
        }

    def select_schedule_row(self, row: int) -> None:
        if 0 <= row < len(self._schedule_ids):
            self.schedule_list.setCurrentRow(row)

    def select_slide_row(self, row: int) -> None:
        if 0 <= row < self.slide_list.count():
            self.slide_list.setCurrentRow(row)

    def refresh(self) -> None:
        self._refresh_schedule_list()

    @staticmethod
    def _lines_option_label(lines: int | None, default: int) -> str:
        return lines_option_label(lines, default)

    def _populate_song_lines_combo(self) -> None:
        default = int(self.lines_spin.value())
        current = self.song_lines_combo.currentData()
        self.song_lines_combo.blockSignals(True)
        self.song_lines_combo.clear()
        for label, lines in lines_options(default):
            self.song_lines_combo.addItem(label, lines)
        idx = 0 if current is None else self.song_lines_combo.findData(int(current))
        self.song_lines_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.song_lines_combo.blockSignals(False)

    def _load_song_lines_for_current(self) -> None:
        has_song = self._current_song_id is not None
        self.song_lines_combo.setEnabled(has_song)
        if not has_song:
            self.song_lines_combo.blockSignals(True)
            self.song_lines_combo.setCurrentIndex(0)
            self.song_lines_combo.blockSignals(False)
            self.song_lines_save_btn.setEnabled(False)
            self.display_hint.setText("")
            return
        override = self.display_pref_service.get_lines_per_slide(self._current_song_id)
        self.song_lines_combo.blockSignals(True)
        idx = 0 if override is None else self.song_lines_combo.findData(int(override))
        self.song_lines_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.song_lines_combo.blockSignals(False)
        self.song_lines_save_btn.setEnabled(False)
        song = self.song_service.get_song(self._current_song_id)
        title = song.title if song else "this song"
        label = self._lines_option_label(override, int(self.lines_spin.value()))
        self.display_hint.setText(f"'{title}' display: {label} (lyrics unchanged).")

    def _combo_lines_override(self) -> int | None:
        value = self.song_lines_combo.currentData()
        return None if value is None else int(value)

    def _selected_lines_per_slide(self) -> int:
        override = self._combo_lines_override()
        return int(self.lines_spin.value()) if override is None else override

    def _update_song_lines_save_state(self) -> None:
        if not self._current_song_id:
            self.song_lines_save_btn.setEnabled(False)
            return
        saved = self.display_pref_service.get_lines_per_slide(self._current_song_id)
        self.song_lines_save_btn.setEnabled(self._combo_lines_override() != saved)

    def _on_default_lines_changed(self, value: int) -> None:
        self.default_lines_changed.emit(int(value))
        self._populate_song_lines_combo()
        if self._combo_lines_override() is None:
            self._rebuild_slides()
        else:
            self._update_song_lines_save_state()

    def _on_song_lines_combo_changed(self, *_args) -> None:
        self._update_song_lines_save_state()
        self._rebuild_slides()

    def save_song_display_setting(self) -> None:
        if not self._current_song_id:
            return
        self.display_pref_service.set_lines_per_slide(self._current_song_id, self._combo_lines_override())
        self._rebuild_slides()
        self._load_song_lines_for_current()
        self._emit_current()

    def _default_dir(self) -> str:
        location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        return location or str(Path.home())

    def schedule_count(self) -> int:
        return len(self._schedule_ids)

    def add_song_to_schedule(self, song_id: int) -> bool:
        return self.add_songs_to_schedule([song_id], select_last=True) == 1

    def add_songs_to_schedule(self, song_ids: list[int], select_last: bool = False) -> int:
        existing_count = len(self._schedule_ids)
        added_indices: list[int] = []
        for raw_id in song_ids:
            try:
                song_id = int(raw_id)
            except Exception:
                continue
            song = self.song_service.get_song(song_id)
            if song is None:
                continue
            self._schedule_ids.append(song.id)
            added_indices.append(len(self._schedule_ids) - 1)
        if not added_indices:
            return 0
        if existing_count == 0:
            select_row = added_indices[-1] if select_last else added_indices[0]
        elif select_last:
            select_row = added_indices[-1]
        elif self._current_song_id is not None and self._current_song_id in self._schedule_ids:
            select_row = self._schedule_ids.index(self._current_song_id)
        else:
            select_row = 0
        self._refresh_schedule_list(select_row=select_row)
        return len(added_indices)

    def open_add_songs_dialog(self) -> None:
        dialog = AddSongsToScheduleDialog(self.song_service, self.category_service, self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        ids = dialog.selected_song_ids()
        added = self.add_songs_to_schedule(ids)
        if added:
            self.schedule_hint.setText(f"Added {added} song(s) to the schedule.")

    def _refresh_schedule_list(self, select_row: int | None = None) -> None:
        resolved: list[tuple[int, object]] = []
        for sid in self._schedule_ids:
            song = self.song_service.get_song(sid)
            if song is not None:
                resolved.append((sid, song))
        self._schedule_ids = [sid for sid, _ in resolved]

        self.schedule_header.setText(f"Schedule ({len(self._schedule_ids)})")
        if not self._schedule_ids:
            self._current_song_id = None
            self._load_song_lines_for_current()
            self._slides = []
            self.schedule_list.blockSignals(True)
            self.schedule_list.clear()
            self.schedule_list.blockSignals(False)
            self.slide_list.blockSignals(True)
            self.slide_list.clear()
            self.slide_list.blockSignals(False)
            self._refresh_preview(self._empty_payload())
            self.current_meta.setText("Schedule is empty - add songs from Song Library")
            self.live_cleared.emit()
            self.state_changed.emit()
            return

        self.schedule_list.blockSignals(True)
        self.schedule_list.clear()
        for i, (sid, song) in enumerate(resolved):
            author = getattr(song, "author", "")
            item = QListWidgetItem(f"{i + 1}. {getattr(song, 'title', '')}" + (f" — {author}" if author else ""))
            item.setData(Qt.ItemDataRole.UserRole, sid)
            self.schedule_list.addItem(item)
        self.schedule_list.blockSignals(False)

        if select_row is None:
            if self._current_song_id is not None and self._current_song_id in self._schedule_ids:
                select_row = self._schedule_ids.index(self._current_song_id)
            else:
                select_row = 0
        select_row = max(0, min(len(self._schedule_ids) - 1, int(select_row)))
        self.schedule_list.setCurrentRow(select_row)
        self.state_changed.emit()

    def _on_schedule_row_changed(self, row: int) -> None:
        if row < 0 or row >= len(self._schedule_ids):
            return
        song_id = self._schedule_ids[row]
        self._current_song_id = song_id
        try:
            self.song_service.mark_song_used(song_id)
        except Exception:
            pass
        self._load_song_lines_for_current()
        self._rebuild_slides()

    def edit_selected_schedule_song(self) -> None:
        song_id = self._current_song_id
        if not song_id:
            QMessageBox.information(self, "Schedule", "Select a scheduled song to edit.")
            return
        song = self.song_service.get_song(song_id)
        if not song:
            QMessageBox.warning(self, "Song not found", "The selected song could not be loaded.")
            return
        dialog = SongEditorDialog(
            self.category_service,
            song=song,
            parent=self,
            initial_lines_per_slide=self.display_pref_service.get_lines_per_slide(song_id),
        )
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        payload = dialog.get_payload()
        try:
            self.song_service.update_song(song_id, payload["data"], payload["sections"])
            self.display_pref_service.set_lines_per_slide(song_id, payload.get("display_lines_per_slide"))
        except Exception as exc:
            QMessageBox.critical(self, "Could not update song", str(exc))
            return
        self._refresh_schedule_list(select_row=self.schedule_list.currentRow())
        self._load_song_lines_for_current()
        self._rebuild_slides()
        self._emit_current()
        self.song_edited.emit(song_id)

    def remove_selected_schedule_song(self) -> None:
        row = self.schedule_list.currentRow()
        if row < 0 or row >= len(self._schedule_ids):
            QMessageBox.information(self, "Schedule", "Select a scheduled song to remove.")
            return
        self._schedule_ids.pop(row)
        next_row = min(row, len(self._schedule_ids) - 1) if self._schedule_ids else None
        self._refresh_schedule_list(select_row=next_row)

    def move_schedule_up(self) -> None:
        self._move_schedule_item(-1)

    def move_schedule_down(self) -> None:
        self._move_schedule_item(1)

    def _move_schedule_item(self, delta: int) -> None:
        row = self.schedule_list.currentRow()
        if row < 0 or row >= len(self._schedule_ids):
            return
        new_row = row + delta
        if new_row < 0 or new_row >= len(self._schedule_ids):
            return
        self._schedule_ids[row], self._schedule_ids[new_row] = self._schedule_ids[new_row], self._schedule_ids[row]
        current_slide_row = self.slide_list.currentRow()
        self._refresh_schedule_list(select_row=new_row)
        if 0 <= current_slide_row < self.slide_list.count():
            self.slide_list.setCurrentRow(current_slide_row)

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

    def _slide_label(self, sl: Slide) -> str:
        return section_display_label(sl.section_label, sl.text) or "Section"

    def _slide_explicit_label(self, sl: Slide) -> str:
        if not getattr(sl, "section_has_label", True):
            return ""
        return section_explicit_label(sl.section_label)

    def _slide_view_mode(self) -> str:
        value = self.slide_view_combo.currentData()
        return str(value) if value in {"lyrics", "labels"} else "lyrics"

    def set_slide_view_mode(self, mode: str) -> None:
        if mode not in {"lyrics", "labels"}:
            return
        index = self.slide_view_combo.findData(mode)
        if index >= 0:
            self.slide_view_combo.setCurrentIndex(index)

    def _slide_item_text(self, sl: Slide, mode: str) -> str:
        number = sl.index + 1
        if mode == "labels":
            return f"{number}. {self._slide_label(sl)}"
        text = (sl.text or "").strip()
        explicit = self._slide_explicit_label(sl)
        if explicit:
            return f"{number}. {explicit}\n{text}" if text else f"{number}. {explicit}"
        return f"{number}. {text}" if text else f"{number}."

    def _apply_slide_view_text(self, *_args) -> None:
        self.slide_list.stop_smooth_scroll()
        scrollbar = self.slide_list.verticalScrollBar()
        old_max = scrollbar.maximum()
        old_value = scrollbar.value()
        ratio = (old_value / old_max) if old_max > 0 else 0.0
        mode = self._slide_view_mode()
        for row in range(self.slide_list.count()):
            if row < len(self._slides):
                item = self.slide_list.item(row)
                if item is not None:
                    item.setText(self._slide_item_text(self._slides[row], mode))
        self.slide_list.doItemsLayout()
        new_max = scrollbar.maximum()
        scrollbar.setValue(int(round(ratio * new_max)) if new_max > 0 else 0)
        self.state_changed.emit()

    def _rebuild_slides(self, *_args) -> None:
        self.slide_list.stop_smooth_scroll()
        if not self._current_song_id:
            self._slides = []
            self.slide_list.blockSignals(True)
            self.slide_list.clear()
            self.slide_list.blockSignals(False)
            self._refresh_preview(self._empty_payload())
            self.state_changed.emit()
            return
        song = self.song_service.get_song(self._current_song_id)
        if not song:
            self._slides = []
            self.slide_list.blockSignals(True)
            self.slide_list.clear()
            self.slide_list.blockSignals(False)
            self._refresh_preview(self._empty_payload())
            self.state_changed.emit()
            return
        self._slides = build_slides_for_song(song, lines_per_slide=self._selected_lines_per_slide())
        mode = self._slide_view_mode()
        self.slide_list.blockSignals(True)
        self.slide_list.clear()
        for sl in self._slides:
            label = self._slide_label(sl)
            item = QListWidgetItem(self._slide_item_text(sl, mode))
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
        self.state_changed.emit()

    def _emit_current(self) -> None:
        payload = self.current_payload()
        self._refresh_preview(payload)
        # Always publish, even when the main window is on another tab or behind
        # another app — the floating PiP window can drive the live output.
        self.live_state_changed.emit(payload)
        self.state_changed.emit()

    def _on_slide_changed(self, row: int) -> None:
        if row < 0 or row >= len(self._slides):
            return
        self.slide_list.stop_smooth_scroll()
        sl = self._slides[row]
        label = self._slide_label(sl)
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
        self.state_changed.emit()

    def current_payload(self) -> dict:
        row = self.slide_list.currentRow()
        if row < 0 or row >= len(self._slides):
            return {"title": "", "section": "", "text": "", "index": -1, "total": len(self._slides)}
        sl = self._slides[row]
        song = self.song_service.get_song(sl.song_id) if sl.song_id else None
        return {
            "title": song.title if song else "",
            "author": song.author if song else "",
            "section": self._slide_label(sl),
            "section_type": sl.section_type,
            "text": sl.text,
            "index": sl.index,
            "total": len(self._slides),
        }

    def save_schedule_file(self) -> None:
        if not self._schedule_ids:
            QMessageBox.information(self, "Save schedule", "The schedule is empty. Add songs from the Song Library first.")
            return
        default_path = str(Path(self._default_dir()) / "presentation.json")
        path_str, _selected = QFileDialog.getSaveFileName(
            self,
            "Save Presentation",
            default_path,
            "Presentation files (*.json);;All files (*)",
        )
        if not path_str:
            return
        path = Path(path_str)
        if path.suffix.lower() != ".json":
            path = Path(str(path) + ".json")
        entries = []
        for sid in self._schedule_ids:
            song = self.song_service.get_song(sid)
            if song is not None:
                entries.append({"song_id": song.id, "title": song.title, "author": song.author})
        try:
            write_schedule_file(path, entries)
        except Exception as exc:
            QMessageBox.critical(self, "Could not save schedule", str(exc))
            return
        QMessageBox.information(self, "Schedule saved", f"Saved {len(entries)} song(s) to:\n{path}")

    def open_schedule_file(self) -> None:
        path_str, _selected = QFileDialog.getOpenFileName(
            self,
            "Open Presentation",
            self._default_dir(),
            "Presentation files (*.json);;All files (*)",
        )
        if not path_str:
            return
        try:
            entries = read_schedule_file(Path(path_str))
        except Exception as exc:
            QMessageBox.critical(self, "Could not open schedule", str(exc))
            return
        ids, missing = self._resolve_schedule_entries(entries)
        if not ids:
            detail = f" {missing} song(s) were not found in your Song Library." if missing else ""
            QMessageBox.warning(self, "Schedule", f"No songs from this file could be matched to your Song Library.{detail}")
            return
        self._schedule_ids = ids
        self._refresh_schedule_list(select_row=0)
        message = f"Loaded {len(ids)} song(s) into the schedule."
        if missing:
            message += f" {missing} song(s) were not found in the library."
        QMessageBox.information(self, "Schedule loaded", message)

    def _resolve_schedule_entries(self, entries: list[dict]) -> tuple[list[int], int]:
        ids: list[int] = []
        missing = 0
        for entry in entries:
            song = None
            raw_id = entry.get("song_id")
            if raw_id is not None:
                try:
                    song = self.song_service.get_song(int(raw_id))
                except Exception:
                    song = None
            if song is None and entry.get("title"):
                title_key = str(entry.get("title") or "").strip().lower()
                author_key = str(entry.get("author") or "").strip().lower()
                candidates = self.song_service.list_songs(query=title_key, sort="title")
                exact_title = [c for c in candidates if c.title.strip().lower() == title_key]
                if author_key:
                    matching = [c for c in exact_title if c.author.strip().lower() == author_key]
                    if matching:
                        song = matching[0]
                    elif exact_title:
                        song = exact_title[0]
                elif exact_title:
                    song = exact_title[0]
            if song is not None:
                ids.append(song.id)
            else:
                missing += 1
        return ids, missing

    def set_display_settings(self, settings: AppSettings) -> None:
        self._settings = settings
        enabled = bool(settings.secondary_enabled)
        self.secondary_caption.setText("Secondary display" if enabled else "Secondary display (disabled)")
        self.secondary_blank_btn.setEnabled(enabled)
        self._sync_preview_visibility_panels()
        self._refresh_preview()
        self.state_changed.emit()

    def _empty_payload(self) -> dict:
        return {"title": "", "author": "", "section": "", "section_type": "", "text": "", "index": -1, "total": len(self._slides)}

    def _refresh_preview(self, payload: dict | None = None) -> None:
        state = dict(self.current_payload() if payload is None else payload)
        state.setdefault("title", "")
        state.setdefault("section", "")
        state.setdefault("text", "")
        configs = display_configs_from_settings(self._settings)
        state["configs"] = configs
        state["secondary_enabled"] = bool(self._settings.secondary_enabled)
        state["blanked"] = dict(self._blanked)
        for display, preview in (("primary", self.preview), ("secondary", self.secondary_preview)):
            preview.set_state({**state, "config": configs[display]}, display=display)
