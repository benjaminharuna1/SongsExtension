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
    QVBoxLayout,
    QWidget,
)

from ewbridge.services.category_service import CategoryService


class CategoriesPage(QWidget):
    def __init__(self, category_service: CategoryService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.category_service = category_service

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(14)

        title = QLabel("Categories")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        subtitle = QLabel("Organize songs by category. Deleting a category leaves songs in place (uncategorized).")
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        self.list_widget = QListWidget()
        root.addWidget(self.list_widget, 1)

        actions = QHBoxLayout()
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
        actions.addStretch(1)
        root.addLayout(actions)

    def refresh(self) -> None:
        self.list_widget.clear()
        for cat in self.category_service.list_categories():
            item = QListWidgetItem(cat.name)
            item.setData(Qt.ItemDataRole.UserRole, cat.id)
            self.list_widget.addItem(item)

    def _selected_id(self) -> int | None:
        item = self.list_widget.currentItem()
        if not item:
            return None
        val = item.data(Qt.ItemDataRole.UserRole)
        return int(val) if val is not None else None

    def add_category(self) -> None:
        name, ok = QInputDialog.getText(self, "Add Category", "Category name:")
        if not ok or not name.strip():
            return
        try:
            self.category_service.create_category(name)
        except Exception as exc:
            QMessageBox.critical(self, "Could not add category", str(exc))
            return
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
        self.refresh()
