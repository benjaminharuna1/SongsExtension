from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from songbridge.services.category_service import CategoryService
from songbridge.services.display_preference_service import DisplayPreferenceService
from songbridge.services.song_service import SongService
from songbridge.ui.dialogs.song_editor_dialog import SongEditorDialog


class SongLibraryPage(QWidget):
    song_opened = Signal(int)
    song_added_to_schedule = Signal(int)

    def __init__(
        self,
        song_service: SongService,
        category_service: CategoryService,
        parent: QWidget | None = None,
        display_preference_service: DisplayPreferenceService | None = None,
    ) -> None:
        super().__init__(parent)
        self.song_service = song_service
        self.category_service = category_service
        self.display_pref_service = display_preference_service or DisplayPreferenceService(song_service.db_path)

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(14)

        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title = QLabel("Song Library")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Create, search, edit, duplicate, and manage songs.")
        subtitle.setObjectName("Muted")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col, 1)

        self.new_btn = QPushButton("New Song")
        self.new_btn.clicked.connect(self.create_song)
        header.addWidget(self.new_btn, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by title, author, lyrics, tags, notes...")
        self.search_input.returnPressed.connect(self.refresh)
        self.search_input.textChanged.connect(lambda _t: self.refresh())
        toolbar.addWidget(self.search_input, 2)

        self.category_filter = QComboBox()
        self.category_filter.currentIndexChanged.connect(lambda _i: self.refresh())
        toolbar.addWidget(self.category_filter, 1)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Title (A-Z)", "title")
        self.sort_combo.addItem("Recently Updated", "recent")
        self.sort_combo.addItem("Recently Used", "recent_used")
        self.sort_combo.addItem("Author (A-Z)", "author")
        self.sort_combo.currentIndexChanged.connect(lambda _i: self.refresh())
        toolbar.addWidget(self.sort_combo, 1)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setProperty("secondary", True)
        refresh_btn.clicked.connect(self.refresh)
        toolbar.addWidget(refresh_btn)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Title", "Author", "Category", "Source", "Updated"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setDefaultSectionSize(160)
        self.table.setColumnWidth(0, 300)
        self.table.setColumnWidth(1, 180)
        self.table.setColumnWidth(2, 160)
        self.table.setColumnWidth(3, 100)
        self.table.doubleClicked.connect(self.edit_selected_song)
        root.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.add_to_schedule_btn = QPushButton("Add to Schedule")
        self.add_to_schedule_btn.setToolTip("Add the selected song to the Presentation schedule.")
        self.add_to_schedule_btn.clicked.connect(self.add_selected_to_schedule)
        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setProperty("secondary", True)
        self.edit_btn.clicked.connect(self.edit_selected_song)
        self.duplicate_btn = QPushButton("Duplicate")
        self.duplicate_btn.setProperty("secondary", True)
        self.duplicate_btn.clicked.connect(self.duplicate_selected_song)
        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setProperty("danger", True)
        self.delete_btn.clicked.connect(self.delete_selected_song)
        actions.addWidget(self.add_to_schedule_btn)
        actions.addWidget(self.edit_btn)
        actions.addWidget(self.duplicate_btn)
        actions.addWidget(self.delete_btn)
        actions.addStretch(1)
        self.count_label = QLabel("")
        self.count_label.setObjectName("Muted")
        actions.addWidget(self.count_label)
        root.addLayout(actions)

    def showEvent(self, event):  # type: ignore[override]
        super().showEvent(event)
        self._reload_categories()

    def _reload_categories(self) -> None:
        current = self.category_filter.currentData()
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("All categories", None)
        for cat in self.category_service.list_categories():
            self.category_filter.addItem(cat.name, cat.id)
        idx = self.category_filter.findData(current)
        self.category_filter.setCurrentIndex(idx if idx >= 0 else 0)
        self.category_filter.blockSignals(False)

    def refresh(self) -> None:
        self._reload_categories()
        query = self.search_input.text().strip()
        category_id = self.category_filter.currentData()
        sort = self.sort_combo.currentData() or "title"
        songs = self.song_service.list_songs(query=query, category_id=category_id, sort=sort)
        self.table.setRowCount(0)
        for song in songs:
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = [
                song.title,
                song.author,
                song.category_name or "",
                song.source_type or "manual",
                (song.updated_at or "")[:19].replace("T", " "),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, song.id)
                self.table.setItem(row, col, item)
        self.count_label.setText(f"{len(songs)} song(s)")
        if self.table.rowCount() > 0 and self.table.currentRow() < 0:
            self.table.selectRow(0)

    def _selected_song_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if not item:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    def add_selected_to_schedule(self) -> None:
        song_id = self._selected_song_id()
        if song_id is None:
            QMessageBox.information(self, "Select a song", "Select a song to add to the schedule.")
            return
        self.song_added_to_schedule.emit(song_id)

    def create_song(self) -> None:
        dialog = SongEditorDialog(self.category_service, parent=self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        payload = dialog.get_payload()
        try:
            song_id = self.song_service.create_song(payload["data"], payload["sections"])
            display_lines = payload.get("display_lines_per_slide")
            if display_lines is not None:
                self.display_pref_service.set_lines_per_slide(song_id, display_lines)
        except Exception as exc:
            QMessageBox.critical(self, "Could not create song", str(exc))
            return
        self.refresh()

    def edit_selected_song(self) -> None:
        song_id = self._selected_song_id()
        if song_id is None:
            QMessageBox.information(self, "Select a song", "Select a song to edit.")
            return
        song = self.song_service.get_song(song_id)
        if not song:
            QMessageBox.warning(self, "Song not found", "The selected song could not be loaded.")
            self.refresh()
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
        self.refresh()

    def duplicate_selected_song(self) -> None:
        song_id = self._selected_song_id()
        if song_id is None:
            QMessageBox.information(self, "Select a song", "Select a song to duplicate.")
            return
        try:
            new_id = self.song_service.duplicate_song(song_id)
        except Exception as exc:
            QMessageBox.critical(self, "Could not duplicate song", str(exc))
            return
        self.refresh()
        self._select_song_id(new_id)

    def _select_song_id(self, song_id: int) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and int(item.data(Qt.ItemDataRole.UserRole)) == song_id:
                self.table.selectRow(row)
                return

    def delete_selected_song(self) -> None:
        song_id = self._selected_song_id()
        if song_id is None:
            QMessageBox.information(self, "Select a song", "Select a song to delete.")
            return
        row = self.table.currentRow()
        title_item = self.table.item(row, 0) if row >= 0 else None
        title = title_item.text() if title_item else "this song"
        confirm = QMessageBox.question(
            self,
            "Delete song",
            f"Delete '{title}'? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.song_service.delete_song(song_id)
        except Exception as exc:
            QMessageBox.critical(self, "Could not delete song", str(exc))
            return
        self.refresh()
