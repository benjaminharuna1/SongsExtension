from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from songbridge.services.category_service import CategoryService
from songbridge.services.song_service import SongService
from songbridge.ui.dialogs.add_songs_dialog import AddSongsToCategoryDialog


class CategoriesPage(QWidget):
    def __init__(self, category_service: CategoryService, song_service: SongService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.category_service = category_service
        self.song_service = song_service or SongService(category_service.db_path)
        self._current_category_id: int | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(14)

        title = QLabel("Categories")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        subtitle = QLabel("Create categories, view the songs in each category, and add songs to a category. Deleting a category leaves songs in place (uncategorized).")
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        splitter = QSplitter()
        splitter.setOrientation(Qt.Orientation.Horizontal)
        root.addWidget(splitter, 1)

        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.setSpacing(8)
        left_l.addWidget(QLabel("Categories"))
        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_category_changed)
        left_l.addWidget(self.list_widget, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        add_btn = QPushButton("Add Category")
        add_btn.clicked.connect(self.add_category)
        rename_btn = QPushButton("Rename")
        rename_btn.setProperty("secondary", True)
        rename_btn.clicked.connect(self.rename_category)
        delete_btn = QPushButton("Delete")
        delete_btn.setProperty("danger", True)
        delete_btn.clicked.connect(self.delete_category)
        actions.addWidget(add_btn)
        actions.addWidget(rename_btn)
        actions.addWidget(delete_btn)
        left_l.addLayout(actions)
        splitter.addWidget(left)

        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.setSpacing(8)
        self.songs_header = QLabel("Select a category to view its songs")
        self.songs_header.setObjectName("PageTitle")
        self.songs_header.setWordWrap(True)
        right_l.addWidget(self.songs_header)

        self.songs_list = QListWidget()
        right_l.addWidget(self.songs_list, 1)

        songs_actions = QHBoxLayout()
        songs_actions.setSpacing(8)
        self.add_songs_btn = QPushButton("Add Songs")
        self.add_songs_btn.setToolTip("Add songs to the selected category.")
        self.add_songs_btn.setEnabled(False)
        self.add_songs_btn.clicked.connect(self.add_songs_to_category)
        songs_actions.addWidget(self.add_songs_btn)
        songs_actions.addStretch(1)
        self.songs_count = QLabel("")
        self.songs_count.setObjectName("Muted")
        songs_actions.addWidget(self.songs_count)
        right_l.addLayout(songs_actions)

        self.feedback_label = QLabel("")
        self.feedback_label.setObjectName("Muted")
        self.feedback_label.setWordWrap(True)
        right_l.addWidget(self.feedback_label)
        splitter.addWidget(right)

        splitter.setSizes([300, 700])
        self.refresh()

    def refresh(self) -> None:
        previous = self._current_category_id
        categories = self.category_service.list_categories()
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        target_row = 0 if categories else -1
        for i, cat in enumerate(categories):
            item = QListWidgetItem(cat.name)
            item.setData(Qt.ItemDataRole.UserRole, cat.id)
            self.list_widget.addItem(item)
            if previous is not None and cat.id == previous:
                target_row = i
        self.list_widget.blockSignals(False)
        if target_row >= 0:
            self.list_widget.setCurrentRow(target_row)
        else:
            self._current_category_id = None
            self._refresh_songs()

    def _selected_id(self) -> int | None:
        item = self.list_widget.currentItem()
        if not item:
            return None
        val = item.data(Qt.ItemDataRole.UserRole)
        return int(val) if val is not None else None

    def _on_category_changed(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None = None) -> None:
        if current is None:
            self._current_category_id = None
        else:
            val = current.data(Qt.ItemDataRole.UserRole)
            self._current_category_id = int(val) if val is not None else None
        self.feedback_label.setText("")
        self._refresh_songs()

    def _refresh_songs(self) -> None:
        category_id = self._current_category_id
        if category_id is None:
            self.songs_header.setText("Select a category to view its songs")
            self.songs_list.clear()
            self.songs_count.setText("")
            self.add_songs_btn.setEnabled(False)
            return
        category = self.category_service.get_category(category_id)
        if category is None:
            self._current_category_id = None
            self.songs_header.setText("Select a category to view its songs")
            self.songs_list.clear()
            self.songs_count.setText("")
            self.add_songs_btn.setEnabled(False)
            return
        songs = self.song_service.list_songs(category_id=category_id, sort="title")
        self.songs_list.clear()
        for song in songs:
            text = song.title + (f" — {song.author}" if song.author else "")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, song.id)
            self.songs_list.addItem(item)
        self.songs_header.setText(f'Songs in "{category.name}"')
        self.songs_count.setText(f"{len(songs)} song(s)")
        self.add_songs_btn.setEnabled(True)

    def add_songs_to_category(self) -> None:
        category_id = self._current_category_id or self._selected_id()
        if category_id is None:
            QMessageBox.information(self, "Select a category", "Select a category first to add songs to it.")
            return
        category = self.category_service.get_category(category_id)
        if category is None:
            self.refresh()
            return
        dialog = AddSongsToCategoryDialog(self.song_service, self.category_service, category.name, self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        ids = dialog.selected_song_ids()
        if not ids:
            return
        try:
            updated = self.song_service.set_songs_category(ids, category_id)
        except Exception as exc:
            QMessageBox.critical(self, "Could not add songs", str(exc))
            return
        self._refresh_songs()
        self.feedback_label.setText(f"Added {updated} song(s) to '{category.name}'.")

    def add_category(self) -> None:
        name, ok = QInputDialog.getText(self, "Add Category", "Category name:")
        if not ok or not name.strip():
            return
        try:
            new_id = self.category_service.create_category(name)
        except Exception as exc:
            QMessageBox.critical(self, "Could not add category", str(exc))
            return
        self._current_category_id = new_id
        self.refresh()

    def rename_category(self) -> None:
        cat_id = self._selected_id()
        if cat_id is None:
            QMessageBox.information(self, "Select a category", "Select a category to rename.")
            return
        item = self.list_widget.currentItem()
        current = item.text() if item else ""
        name, ok = QInputDialog.getText(self, "Rename Category", "Category name:", text=current)
        if not ok or not name.strip():
            return
        try:
            self.category_service.rename_category(cat_id, name)
        except Exception as exc:
            QMessageBox.critical(self, "Could not rename category", str(exc))
            return
        self._current_category_id = cat_id
        self.refresh()

    def delete_category(self) -> None:
        cat_id = self._selected_id()
        if cat_id is None:
            QMessageBox.information(self, "Select a category", "Select a category to delete.")
            return
        item = self.list_widget.currentItem()
        name = item.text() if item else "this category"
        confirm = QMessageBox.question(
            self,
            "Delete category",
            f"Delete '{name}'? Songs in this category will remain but become uncategorized.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.category_service.delete_category(cat_id)
        except Exception as exc:
            QMessageBox.critical(self, "Could not delete category", str(exc))
            return
        self._current_category_id = None
        self.refresh()
