from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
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

from songbridge.services.category_service import CategoryService
from songbridge.services.song_service import SongService


class AddSongsDialog(QDialog):
    def __init__(
        self,
        song_service: SongService,
        category_service: CategoryService | None = None,
        parent: QWidget | None = None,
        *,
        title: str = "Add Songs",
        button_text: str = "Add",
        hint_text: str = "Search by title, author, lyrics, tags, or notes. Select one or more songs and click Add.",
    ) -> None:
        super().__init__(parent)
        self.song_service = song_service
        self.category_service = category_service or CategoryService(song_service.db_path)
        self.setWindowTitle(title)
        self.resize(600, 580)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("PageTitle")
        root.addWidget(self.title_label)

        self.hint_label = QLabel(hint_text)
        self.hint_label.setObjectName("Muted")
        self.hint_label.setWordWrap(True)
        root.addWidget(self.hint_label)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search songs...")
        self.search_input.textChanged.connect(self.refresh)
        filter_row.addWidget(self.search_input, 1)

        self.category_combo = QComboBox()
        self.category_combo.setMinimumWidth(170)
        self.category_combo.setToolTip("Filter songs by category.")
        filter_row.addWidget(self.category_combo)
        root.addLayout(filter_row)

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
        self.add_btn = QPushButton(button_text)
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self.accept)
        footer.addWidget(self.cancel_btn)
        footer.addWidget(self.add_btn)
        root.addLayout(footer)

        self._load_categories()
        self.category_combo.currentIndexChanged.connect(self.refresh)
        self.refresh()
        self.search_input.setFocus()

    def _load_categories(self) -> None:
        self.category_combo.blockSignals(True)
        self.category_combo.clear()
        self.category_combo.addItem("All categories", None)
        for category in self.category_service.list_categories():
            self.category_combo.addItem(category.name, category.id)
        self.category_combo.setCurrentIndex(0)
        self.category_combo.blockSignals(False)

    def refresh(self, *_args) -> None:
        query = self.search_input.text().strip()
        category_id = self.category_combo.currentData()
        songs = self.song_service.list_songs(query=query, category_id=category_id, sort="title")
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


class AddSongsToScheduleDialog(AddSongsDialog):
    def __init__(
        self,
        song_service: SongService,
        category_service: CategoryService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            song_service,
            category_service,
            parent,
            title="Add Songs to Schedule",
            button_text="Add to Schedule",
            hint_text=(
                "Search by title, author, lyrics, tags, or notes, or filter by category. "
                "Select one or more songs and click Add to Schedule."
            ),
        )


class AddSongsToCategoryDialog(AddSongsDialog):
    def __init__(
        self,
        song_service: SongService,
        category_service: CategoryService,
        category_name: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            song_service,
            category_service,
            parent,
            title=f"Add Songs to {category_name}",
            button_text="Add to Category",
            hint_text=(
                f"Search for songs to add to '{category_name}'. "
                "Filter by category if needed, select one or more songs, and click Add to Category."
            ),
        )
