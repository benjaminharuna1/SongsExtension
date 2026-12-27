from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ewbridge.models.song import Song, SongSection
from ewbridge.services.category_service import CategoryService


SECTION_TYPES = ["verse", "chorus", "bridge", "pre-chorus", "tag", "outro", "ending", "custom"]


class SectionEditor(QWidget):
    def __init__(self, section: SongSection | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.section_id = section.id if section else None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        self.type_combo = QComboBox()
        self.type_combo.addItems(SECTION_TYPES)
        self.label_edit = QLineEdit()
        self.label_edit.setPlaceholderText("Section label (e.g. Verse 1)")
        if section:
            idx = self.type_combo.findText(section.section_type)
            if idx >= 0:
                self.type_combo.setCurrentIndex(idx)
            self.label_edit.setText(section.section_label)
        else:
            self.type_combo.setCurrentText("verse")
            self.label_edit.setText("Verse 1")

        self.up_btn = QPushButton("Up")
        self.up_btn.setProperty("secondary", True)
        self.down_btn = QPushButton("Down")
        self.down_btn.setProperty("secondary", True)
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setProperty("secondary", True)

        header.addWidget(QLabel("Type"))
        header.addWidget(self.type_combo, 1)
        header.addWidget(QLabel("Label"))
        header.addWidget(self.label_edit, 2)
        header.addWidget(self.up_btn)
        header.addWidget(self.down_btn)
        header.addWidget(self.remove_btn)
        layout.addLayout(header)

        self.content_edit = QPlainTextEdit()
        self.content_edit.setPlaceholderText("Enter lyrics for this section...")
        self.content_edit.setMinimumHeight(110)
        if section:
            self.content_edit.setPlainText(section.content)
        layout.addWidget(self.content_edit)

        self.setObjectName("Card")
        self.setStyleSheet("#Card { background-color: #23252b; border: 1px solid #33363f; border-radius: 8px; }")

    def to_payload(self) -> dict:
        return {
            "section_type": self.type_combo.currentText().strip() or "custom",
            "section_label": self.label_edit.text().strip() or "Section",
            "content": self.content_edit.toPlainText().strip(),
        }


class SongEditorDialog(QDialog):
    def __init__(
        self,
        category_service: CategoryService,
        song: Song | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.category_service = category_service
        self.song = song
        self.setWindowTitle("Edit Song" if song else "New Song")
        self.resize(940, 800)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        title = QLabel("Edit Song" if song else "New Song")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)

        self.title_edit = QLineEdit()
        self.author_edit = QLineEdit()
        self.copyright_edit = QLineEdit()
        self.ccli_edit = QLineEdit()
        self.category_combo = QComboBox()
        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("Comma-separated tags (e.g. hymn, worship, christmas)")
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setMaximumHeight(80)

        self._load_categories()
        form.addRow("Title *", self.title_edit)
        form.addRow("Author", self.author_edit)
        form.addRow("Copyright", self.copyright_edit)
        form.addRow("CCLI", self.ccli_edit)
        form.addRow("Category", self.category_combo)
        form.addRow("Tags", self.tags_edit)
        form.addRow("Notes", self.notes_edit)
        root.addLayout(form)

        sections_header = QHBoxLayout()
        sections_header.addWidget(QLabel("Lyric Sections"))
        sections_header.addStretch(1)
        add_section_btn = QPushButton("Add Section")
        add_section_btn.setProperty("secondary", True)
        add_section_btn.clicked.connect(self.add_section)
        sections_header.addWidget(add_section_btn)
        root.addLayout(sections_header)

        self.sections_container = QVBoxLayout()
        self.sections_container.setSpacing(10)
        self.sections_container.setContentsMargins(0, 0, 0, 0)
        sections_host = QWidget()
        sections_host.setLayout(self.sections_container)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(sections_host)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("secondary", True)
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save Song")
        save.clicked.connect(self._on_save)
        footer.addWidget(cancel)
        footer.addWidget(save)
        root.addLayout(footer)

        if song:
            self._populate(song)
        else:
            self.add_section()

    def _load_categories(self) -> None:
        self.category_combo.clear()
        self.category_combo.addItem("No category", None)
        for cat in self.category_service.list_categories():
            self.category_combo.addItem(cat.name, cat.id)

    def _populate(self, song: Song) -> None:
        self.title_edit.setText(song.title)
        self.author_edit.setText(song.author)
        self.copyright_edit.setText(song.copyright)
        self.ccli_edit.setText(song.ccli_number)
        self.tags_edit.setText(song.tags)
        self.notes_edit.setPlainText(song.notes)
        idx = self.category_combo.findData(song.category_id)
        if idx >= 0:
            self.category_combo.setCurrentIndex(idx)
        if song.sections:
            for sec in song.sections:
                self.add_section(sec)
        else:
            self.add_section()

    def add_section(self, section: SongSection | None = None) -> None:
        editor = SectionEditor(section, self)
        editor.remove_btn.clicked.connect(lambda: self._remove_section(editor))
        editor.up_btn.clicked.connect(lambda: self._move_section(editor, -1))
        editor.down_btn.clicked.connect(lambda: self._move_section(editor, 1))
        self.sections_container.addWidget(editor)
        if section is None:
            count = self.sections_container.count()
            editor.label_edit.setText(f"Verse {count}")

    def _move_section(self, editor: SectionEditor, delta: int) -> None:
        idx = self._index_of_editor(editor)
        if idx < 0:
            return
        new_idx = idx + delta
        if new_idx < 0 or new_idx >= self.sections_container.count():
            return
        item = self.sections_container.takeAt(idx)
        widget = item.widget() if item else None
        if widget is not None:
            self.sections_container.insertWidget(new_idx, widget)

    def _index_of_editor(self, editor: SectionEditor) -> int:
        for i in range(self.sections_container.count()):
            item = self.sections_container.itemAt(i)
            if item and item.widget() is editor:
                return i
        return -1

    def _remove_section(self, editor: SectionEditor) -> None:
        if self.sections_container.count() <= 1:
            QMessageBox.information(self, "Section required", "A song must have at least one section.")
            return
        editor.setParent(None)
        editor.deleteLater()

    def _on_save(self) -> None:
        if not self.title_edit.text().strip():
            QMessageBox.warning(self, "Missing title", "Song title is required.")
            self.title_edit.setFocus()
            return
        self.accept()

    def get_payload(self) -> dict:
        data = {
            "title": self.title_edit.text().strip(),
            "author": self.author_edit.text().strip(),
            "copyright": self.copyright_edit.text().strip(),
            "ccli_number": self.ccli_edit.text().strip(),
            "category_id": self.category_combo.currentData(),
            "tags": self.tags_edit.text().strip(),
            "notes": self.notes_edit.toPlainText().strip(),
            "source_type": "manual" if not self.song else self.song.source_type,
        }
        sections = []
        for i in range(self.sections_container.count()):
            item = self.sections_container.itemAt(i)
            widget = item.widget() if item else None
            if isinstance(widget, SectionEditor):
                payload = widget.to_payload()
                if payload["content"] or payload["section_label"]:
                    sections.append(payload)
        return {"data": data, "sections": sections}
