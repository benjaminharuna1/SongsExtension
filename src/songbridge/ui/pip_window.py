from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from songbridge.config.settings import AppSettings, load_settings, save_settings
from songbridge.services.slide_service import indent_slide_lines


class PipWindow(QWidget):
    """Persistent floating control window that mirrors Presentation state.

    The window is a Qt::Tool window (no taskbar entry, closing it never quits the
    app). It mirrors the presentation schedule/slides through ``control_state()``
    and drives the main presentation page through its public methods.
    """

    closed = Signal()

    def __init__(
        self,
        presentation_page,
        main_window: QWidget | None = None,
        settings: AppSettings | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._presentation = presentation_page
        self._main_window = main_window
        self._settings = settings or load_settings()
        self._pip_open = bool(self._settings.pip_open)
        self._compact = bool(self._settings.pip_compact)
        self._always_on_top = bool(self._settings.pip_always_on_top)
        self._schedule_expanded = bool(self._settings.pip_schedule_expanded)
        self._slide_expanded = bool(self._settings.pip_slide_expanded)
        if self._schedule_expanded and self._slide_expanded:
            self._schedule_expanded = False  # accordion: only one panel at a time
        self._opacity = int(self._settings.pip_opacity)
        self._expanded_height = int(self._settings.pip_height)

        self._last_signature: tuple | None = None
        self._slide_rows: list[int] = []          # list row -> slide index (or -1 for a section header)
        self._row_for_slide: dict[int, int] = {}  # slide index -> list row
        self._restoring = True
        self._save_on_close = True
        self._persist_timer = QTimer(self)
        self._persist_timer.setSingleShot(True)
        self._persist_timer.setInterval(250)
        self._persist_timer.timeout.connect(self.persist)

        self.setWindowTitle("SongBridge - Floating Controls")
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.CustomizeWindowHint
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        if self._always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setWindowOpacity(self._opacity / 100.0)
        self.resize(int(self._settings.pip_width), int(self._settings.pip_height))
        self._restore_position()

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        caption_row = QHBoxLayout()
        caption_row.setSpacing(6)
        caption = QLabel("Floating Controls")
        caption.setStyleSheet("font-weight: 600;")
        caption_row.addWidget(caption)
        self.now_label = QLabel("")
        self.now_label.setObjectName("Muted")
        self.now_label.setWordWrap(True)
        caption_row.addWidget(self.now_label, 1)

        self.compact_btn = QPushButton("Compact")
        self.compact_btn.setProperty("secondary", True)
        self.compact_btn.setCheckable(True)
        self.compact_btn.setChecked(self._compact)
        self.compact_btn.setToolTip("Collapse the schedule and slide lists into a small control bar.")
        self.compact_btn.clicked.connect(lambda checked: self.set_compact(checked))

        self.main_btn = QPushButton("Main")
        self.main_btn.setProperty("secondary", True)
        self.main_btn.setToolTip("Bring the main SongBridge window to the front.")
        self.main_btn.clicked.connect(self.open_main_window)
        caption_row.addWidget(self.compact_btn)
        caption_row.addWidget(self.main_btn)
        root.addLayout(caption_row)

        control_row = QHBoxLayout()
        control_row.setSpacing(6)
        self.add_songs_btn = QPushButton("+ Add Songs")
        self.add_songs_btn.setProperty("secondary", True)
        self.add_songs_btn.setToolTip("Search and add songs to the schedule without opening the main window.")
        self.add_songs_btn.clicked.connect(self._open_add_songs)
        control_row.addWidget(self.add_songs_btn)
        self.prev_btn = QPushButton("Prev")
        self.prev_btn.setProperty("secondary", True)
        self.prev_btn.clicked.connect(self._on_prev)
        self.next_btn = QPushButton("Next")
        self.next_btn.clicked.connect(self._on_next)
        self.black_btn = QPushButton("Clear")
        self.black_btn.setProperty("secondary", True)
        self.black_btn.setToolTip("Black/Clear the live output, or show the active slide again after clearing.")
        self.black_btn.clicked.connect(self._presentation.toggle_black_clear)
        self.counter_label = QLabel("0/0")
        self.counter_label.setObjectName("Muted")
        control_row.addWidget(self.prev_btn)
        control_row.addWidget(self.next_btn)
        control_row.addWidget(self.black_btn)
        control_row.addStretch(1)
        control_row.addWidget(self.counter_label)
        root.addLayout(control_row)

        self.body = QWidget()
        body_l = QVBoxLayout(self.body)
        body_l.setContentsMargins(0, 0, 0, 0)
        body_l.setSpacing(6)

        self.schedule_toggle = QPushButton("Schedule")
        self.schedule_toggle.setProperty("secondary", True)
        self.schedule_toggle.clicked.connect(lambda: self._toggle_section("schedule"))
        body_l.addWidget(self.schedule_toggle)
        self.schedule_list = QListWidget()
        self.schedule_list.setMinimumHeight(90)
        self.schedule_list.setStyleSheet("QListWidget::item:selected:!active { background: #2f6fed; color: white; }")
        self.schedule_list.currentItemChanged.connect(self._on_schedule_item)
        body_l.addWidget(self.schedule_list, 1)

        self.slide_toggle = QPushButton("Slides")
        self.slide_toggle.setProperty("secondary", True)
        self.slide_toggle.clicked.connect(lambda: self._toggle_section("slides"))
        body_l.addWidget(self.slide_toggle)
        self.slide_list = QListWidget()
        self.slide_list.setWordWrap(True)
        self.slide_list.setMinimumHeight(90)
        self.slide_list.setStyleSheet("QListWidget::item:selected:!active { background: #2f6fed; color: white; }")
        self.slide_list.currentItemChanged.connect(self._on_slide_item)
        body_l.addWidget(self.slide_list, 1)

        blank_row = QHBoxLayout()
        blank_row.setSpacing(6)
        self.primary_blank_btn = QPushButton("Primary: Blank")
        self.primary_blank_btn.setProperty("secondary", True)
        self.primary_blank_btn.setCheckable(True)
        self.primary_blank_btn.toggled.connect(lambda checked: self._set_blank("primary", checked))
        self.secondary_blank_btn = QPushButton("Secondary: Blank")
        self.secondary_blank_btn.setProperty("secondary", True)
        self.secondary_blank_btn.setCheckable(True)
        self.secondary_blank_btn.toggled.connect(lambda checked: self._set_blank("secondary", checked))
        blank_row.addWidget(self.primary_blank_btn, 1)
        blank_row.addWidget(self.secondary_blank_btn, 1)
        body_l.addLayout(blank_row)

        options_row = QHBoxLayout()
        options_row.setSpacing(6)
        self.always_on_top_check = QCheckBox("Always on top")
        self.always_on_top_check.setChecked(self._always_on_top)
        self.always_on_top_check.toggled.connect(self.set_always_on_top)
        options_row.addWidget(self.always_on_top_check)
        options_row.addStretch(1)
        options_row.addWidget(QLabel("Opacity"))
        self.opacity_spin = QSpinBox()
        self.opacity_spin.setRange(50, 100)
        self.opacity_spin.setSuffix("%")
        self.opacity_spin.setValue(self._opacity)
        self.opacity_spin.setFixedWidth(72)
        self.opacity_spin.valueChanged.connect(self.set_opacity)
        options_row.addWidget(self.opacity_spin)
        body_l.addLayout(options_row)

        root.addWidget(self.body, 1)

        self._presentation.state_changed.connect(self.refresh)
        self._apply_compact(initial=True)
        self._apply_expansions()
        self.refresh()
        self._restoring = False

    def _restore_position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        x = int(self._settings.pip_x)
        y = int(self._settings.pip_y)
        w, h = self.width(), self.height()
        if x < 0 or y < 0:
            x = area.right() - w - 24
            y = area.top() + 72
        x = max(area.left(), min(x, area.right() - w))
        y = max(area.top(), min(y, area.bottom() - h))
        self.move(x, y)

    def _apply_compact(self, initial: bool = False) -> None:
        self.body.setVisible(not self._compact)
        self.compact_btn.setChecked(self._compact)
        self.compact_btn.setText("Expand" if self._compact else "Compact")
        if not initial:
            if self._compact:
                self._expanded_height = max(160, self.height())
                self.resize(self.width(), self.minimumSizeHint().height())
            else:
                self.resize(self.width(), max(self._expanded_height, self.minimumSizeHint().height()))

    def _apply_expansions(self) -> None:
        self.schedule_list.setVisible(self._schedule_expanded)
        self.slide_list.setVisible(self._slide_expanded)
        self.schedule_toggle.setText(("v " if self._schedule_expanded else "> ") + "Schedule")
        self.slide_toggle.setText(("v " if self._slide_expanded else "> ") + "Slides")
        if self._schedule_expanded:
            self._sync_selection(self._presentation.control_state(), scroll_schedule=True)

    def _toggle_section(self, section: str) -> None:
        active = section if not ((section == "schedule" and self._schedule_expanded) or (section == "slides" and self._slide_expanded)) else None
        self._set_expansion(active)

    def _set_expansion(self, active: str | None) -> None:
        """Mutually exclusive accordion: 'schedule', 'slides', or None (both collapsed)."""
        self._schedule_expanded = active == "schedule"
        self._slide_expanded = active == "slides"
        self._apply_expansions()
        self.persist()

    def _on_prev(self) -> None:
        self._set_expansion("slides")
        self._presentation.prev_slide()

    def _on_next(self) -> None:
        self._set_expansion("slides")
        self._presentation.next_slide()

    def set_compact(self, compact: bool) -> None:
        self._compact = bool(compact)
        self._apply_compact()
        self.persist()

    def set_schedule_expanded(self, expanded: bool) -> None:
        self._set_expansion("schedule" if expanded else None)

    def set_slide_expanded(self, expanded: bool) -> None:
        self._set_expansion("slides" if expanded else None)

    def _apply_top_hint(self, enabled: bool, was_visible: bool, pos, size) -> None:
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, bool(enabled))
        if was_visible:
            self.show()
        self.move(pos)
        self.resize(size)

    def set_always_on_top(self, enabled: bool) -> None:
        self._always_on_top = bool(enabled)
        self._apply_top_hint(self._always_on_top, self.isVisible(), self.pos(), self.size())
        self.always_on_top_check.setChecked(self._always_on_top)
        self.persist()

    def _open_add_songs(self) -> None:
        """Open the song picker above this floating window and add songs to the schedule."""
        before = tuple((e["row"], e["song_id"]) for e in self._presentation.control_state()["schedule"])
        was_visible, pos, size = self.isVisible(), self.pos(), self.size()
        lowered = self._always_on_top
        try:
            if lowered:
                self._apply_top_hint(False, was_visible, pos, size)
            self._presentation.open_add_songs_dialog(parent=self)
        finally:
            if lowered:
                self._apply_top_hint(True, was_visible, pos, size)
        after = self._presentation.control_state()
        if tuple((e["row"], e["song_id"]) for e in after["schedule"]) != before:
            # Newly added songs are ready to present: switch to their slides.
            self._set_expansion("slides")

    def set_opacity(self, percent: int) -> None:
        self._opacity = max(50, min(100, int(percent)))
        self.setWindowOpacity(self._opacity / 100.0)
        self.opacity_spin.setValue(self._opacity)
        self.persist()

    def apply_external_settings(self, settings: AppSettings) -> None:
        """Apply settings edited in the Settings page without echoing them back to disk."""
        self._restoring = True
        try:
            if bool(settings.pip_always_on_top) != self._always_on_top:
                self.set_always_on_top(bool(settings.pip_always_on_top))
            if int(settings.pip_opacity) != self._opacity:
                self.set_opacity(int(settings.pip_opacity))
            if bool(settings.pip_compact) != self._compact:
                self.set_compact(bool(settings.pip_compact))
            self._settings = settings
        finally:
            self._restoring = False

    def set_pip_open_flag(self, open_: bool) -> None:
        """Reflect open/closed state for startup restore without changing other settings."""
        self._pip_open = bool(open_)
        self.persist()

    def open_main_window(self) -> None:
        if self._main_window is not None:
            self._main_window.showNormal()
            self._main_window.raise_()
            self._main_window.activateWindow()

    def _on_schedule_item(self, item: QListWidgetItem | None) -> None:
        if item is not None:
            self._presentation.select_schedule_row(int(item.data(Qt.ItemDataRole.UserRole)))
            # Choosing a song moves straight to its slides.
            self._set_expansion("slides")

    def _on_slide_item(self, item: QListWidgetItem | None) -> None:
        if item is not None:
            slide_idx = int(item.data(Qt.ItemDataRole.UserRole))
            if slide_idx >= 0:
                self._presentation.select_slide_row(slide_idx)

    def show_pip(self) -> None:
        self._pip_open = True
        self.show()
        self.raise_()
        self.persist()

    def close_pip(self) -> None:
        self.close()

    def _flush_pending_persist(self) -> None:
        if self._persist_timer.isActive():
            self._persist_timer.stop()
            self.persist()

    def shutdown(self) -> None:
        """Close when the main app exits without marking PiP as closed by the user."""
        self._flush_pending_persist()
        self._save_on_close = False
        try:
            self.close()
        finally:
            self._save_on_close = True

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._flush_pending_persist()
        if self._save_on_close:
            self._pip_open = False
            self.persist()
            self.closed.emit()
        super().closeEvent(event)

    def moveEvent(self, event) -> None:  # type: ignore[override]
        super().moveEvent(event)
        if not self._restoring:
            self._persist_timer.start()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if not self._restoring:
            self._persist_timer.start()

    def persist(self) -> None:
        if self._restoring:
            return
        latest = load_settings()
        latest.pip_open = self._pip_open
        latest.pip_compact = self._compact
        latest.pip_always_on_top = self._always_on_top
        latest.pip_schedule_expanded = self._schedule_expanded
        latest.pip_slide_expanded = self._slide_expanded
        latest.pip_x = int(self.x())
        latest.pip_y = int(self.y())
        latest.pip_width = int(self.width())
        if not self._compact:
            latest.pip_height = int(self.height())
        latest.pip_opacity = self._opacity
        save_settings(latest)
        self._settings = latest

    def refresh(self) -> None:
        state = self._presentation.control_state()
        song_title = str(state.get("song_title") or "")
        slide_row = int(state["slide_row"]) if state.get("slide_row") is not None else -1
        slide_count = int(state.get("slide_count") or 0)
        current = slide_row + 1 if slide_row >= 0 else 0
        self.counter_label.setText(f"{current}/{slide_count}")
        self.now_label.setText(
            f"{song_title or 'No song'} - Slide {current}/{slide_count}" if slide_count else (song_title or "No song selected")
        )
        self.prev_btn.setEnabled(slide_row > 0)
        self.next_btn.setEnabled(0 <= slide_row < slide_count - 1)
        self.black_btn.setEnabled(slide_count > 0)
        live_cleared = bool(state.get("live_cleared"))
        self.black_btn.setText("Show" if live_cleared else "Clear")
        self.black_btn.setToolTip(
            "Show the active slide again." if live_cleared else "Black/Clear the live output, or show the active slide again after clearing."
        )

        signature = (
            tuple((e["song_id"], e["title"], e["author"]) for e in state["schedule"]),
            tuple(
                (e["row"], e["label"], e["text"], e["color"], e.get("part_number", 1), e.get("part_count", 1))
                for e in state["slides"]
            ),
            state.get("view_mode"),
            state.get("secondary_enabled"),
            state.get("blanked", {}).get("primary"),
            state.get("blanked", {}).get("secondary"),
        )
        if signature != self._last_signature:
            self._last_signature = signature
            self._rebuild_lists(state)
        else:
            self._sync_selection(state)
        self._sync_blank_buttons(state)

    def _rebuild_lists(self, state: dict) -> None:
        self.schedule_list.blockSignals(True)
        self.schedule_list.clear()
        for entry in state["schedule"]:
            text = entry["title"] + (f" - {entry['author']}" if entry.get("author") else "")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, int(entry["row"]))
            item.setToolTip(text)
            self.schedule_list.addItem(item)
        schedule_row = int(state["schedule_row"]) if state.get("schedule_row") is not None else -1
        if 0 <= schedule_row < self.schedule_list.count():
            self.schedule_list.setCurrentRow(schedule_row)
            self.schedule_list.scrollToItem(self.schedule_list.currentItem())
        self.schedule_list.blockSignals(False)

        self.slide_list.blockSignals(True)
        self.slide_list.clear()
        self._slide_rows = []
        self._row_for_slide = {}
        labels_mode = state.get("view_mode") == "labels"
        current_section: str | None = None
        for entry in state["slides"]:
            label = str(entry.get("label") or "[Section label]")
            color = str(entry.get("color") or "#D8DEE9")
            slide_idx = int(entry["row"])
            if label != current_section:
                header = QListWidgetItem(label)
                header.setData(Qt.ItemDataRole.UserRole, -1)
                header.setForeground(QColor(color))
                header.setFlags(Qt.ItemFlag.NoItemFlags)  # display-only group header
                font = header.font()
                font.setBold(True)
                header.setFont(font)
                header.setToolTip(label)
                self.slide_list.addItem(header)
                self._slide_rows.append(-1)
                current_section = label
            plain = f"Slide {slide_idx + 1}" if labels_mode else str(entry.get("text") or "")
            body = indent_slide_lines(plain)
            if int(entry.get("part_number", 1) or 1) > 1:
                body = "\n" + body
            item = QListWidgetItem(body)
            item.setData(Qt.ItemDataRole.UserRole, slide_idx)
            item.setForeground(QColor("#D8DEE9"))
            item.setToolTip(f"{label}\n{plain}")
            self.slide_list.addItem(item)
            self._slide_rows.append(slide_idx)
            self._row_for_slide[slide_idx] = self.slide_list.count() - 1
        slide_row = int(state["slide_row"]) if state.get("slide_row") is not None else -1
        list_row = self._row_for_slide.get(slide_row, -1)
        if 0 <= list_row < self.slide_list.count():
            self.slide_list.setCurrentRow(list_row)
            self.slide_list.scrollToItem(self.slide_list.currentItem())
        self.slide_list.blockSignals(False)

        self.schedule_toggle.setText(("v " if self._schedule_expanded else "> ") + f"Schedule ({self.schedule_list.count()})")
        self.slide_toggle.setText(("v " if self._slide_expanded else "> ") + f"Slides ({len(state['slides'])})")

    def _sync_selection(self, state: dict, scroll_schedule: bool = False) -> None:
        schedule_row = int(state["schedule_row"]) if state.get("schedule_row") is not None else -1
        if 0 <= schedule_row < self.schedule_list.count():
            changed = schedule_row != self.schedule_list.currentRow()
            if changed or scroll_schedule:
                self.schedule_list.blockSignals(True)
                self.schedule_list.setCurrentRow(schedule_row)
                self.schedule_list.scrollToItem(self.schedule_list.currentItem())
                self.schedule_list.blockSignals(False)
        slide_row = int(state["slide_row"]) if state.get("slide_row") is not None else -1
        list_row = self._row_for_slide.get(slide_row, -1)
        if 0 <= list_row < self.slide_list.count() and list_row != self.slide_list.currentRow():
            self.slide_list.blockSignals(True)
            self.slide_list.setCurrentRow(list_row)
            self.slide_list.scrollToItem(self.slide_list.currentItem())
            self.slide_list.blockSignals(False)

    def _sync_blank_buttons(self, state: dict) -> None:
        blanked = state.get("blanked") or {}
        secondary_enabled = bool(state.get("secondary_enabled", True))
        for key, btn in (("primary", self.primary_blank_btn), ("secondary", self.secondary_blank_btn)):
            is_blanked = bool(blanked.get(key, False))
            btn.blockSignals(True)
            btn.setChecked(is_blanked)
            btn.setText(f"{key.title()}: {'Unblank' if is_blanked else 'Blank'}")
            btn.setEnabled(key == "primary" or secondary_enabled)
            btn.setToolTip(
                f"{'Unblank' if is_blanked else 'Blank'} the {key} browser output without affecting the other display."
            )
            btn.blockSignals(False)

    def _set_blank(self, display: str, blanked: bool) -> None:
        self._presentation.set_blanked(display, bool(blanked))
