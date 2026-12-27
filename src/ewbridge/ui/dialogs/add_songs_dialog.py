from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ewbridge.services.song_service import SongService


class AddSongsToScheduleDialog(QDialog):
    def __init__(self, song_service: SongService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.song_service = song_service
        self.setWindowTitle("Add Songs to Schedule")
        self.resize(560, 560)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        title = QLabel("Add Songs to Schedule")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        hint = QLabel("Search by title, author, lyrics, tags, or notes. Select one or more songs and click Add to Schedule.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search songs...")
        self.search_input.textChanged.connect(self.refresh)
        root.addWidget(self.search_input)

        self.result_count = QLabel("")
        self.result_count.setObjectName("Muted")
        root.addWidget(self.result_count)

        self.list_widget = QListWidget()
        self.list_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list_widget.itemDoubleClicked.connect(self._on_double_click)
        self.list_widget.itemSelectionChanged.connect(self._update_buttons)
        root.addWidget(self.list_widget, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("secondary", True)
        self.cancel_btn.clicked.connect(self.reject)
        self.add_btn = QPushButton("Add to Schedule")
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self.accept)
        footer.addWidget(self.cancel_btn)
        footer.addWidget(self.add_btn)
        root.addLayout(footer)

        self.refresh()
        self.search_input.setFocus()

    def refresh(self, *_args) -> None:
        query = self.search_input.text().strip()
        songs = self.song_service.list_songs(query=query, sort="title")
        self.list_widget.clear()
        for song in songs:
            text = song.title
            if song.author:
                text += f" — {song.author}"
            if song.category_name:
                text += f"  [{song.category_name}]"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, song.id)
            self.list_widget.addItem(item)
        self.result_count.setText(f"{len(songs)} song(s) found")
        self._update_buttons()

    def selected_song_ids(self) -> list[int]:
        selected_items = self.list_widget.selectedItems()
        ordered = sorted(selected_items, key=self.list_widget.row)
        ids: list[int] = []
        for item in ordered:
            value = item.data(Qt.ItemDataRole.UserRole)
            if value is not None:
                ids.append(int(value))
        return ids

    def _update_buttons(self) -> None:
        self.add_btn.setEnabled(bool(self.list_widget.selectedItems()))

    def _on_double_click(self, item: QListWidgetItem) -> None:
        self.list_widget.clearSelection()
        item.setSelected(True)
        self.accept()
