from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QKeyEvent, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QCompleter,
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
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from songbridge.models.song import Song, SongSection
from songbridge.services.category_service import CategoryService
from songbridge.services.display_preference_service import lines_options
from songbridge.services.lyrics_parser import PLACEHOLDER_LABEL, SECTION_LABELS, parse_quick_lyrics, sections_to_quick_text


SECTION_TYPES = ["verse", "chorus", "bridge", "pre-chorus", "tag", "outro", "ending", "intro", "custom"]


class SectionLabelHighlighter(QSyntaxHighlighter):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.label_format = QTextCharFormat()
        self.label_format.setForeground(QColor("#7CC7FF"))
        self.label_format.setFontWeight(QFont.Weight.Bold)

        self.placeholder_format = QTextCharFormat()
        self.placeholder_format.setForeground(QColor("#E6C86E"))
        self.placeholder_format.setFontWeight(QFont.Weight.Bold)
        self.placeholder_format.setFontItalic(True)

    def highlightBlock(self, text: str) -> None:  # type: ignore[override]
        stripped = text.strip()
        if not stripped:
            return
        lower = stripped.lower()
        # Placeholder markers
        if lower in ("[section label]", "[label]", "[add section label]", "[untitled section]") or (lower.startswith("[section label") and lower.endswith("]")):
            self.setFormat(0, len(text), self.placeholder_format)
            return
        # Bracketed label line used in previews like [Verse 1]
        if len(stripped) <= 40 and stripped.startswith('[') and stripped.endswith(']'):
            inner = stripped[1:-1].strip().lower()
            if not inner:
                self.setFormat(0, len(text), self.placeholder_format)
                return
            labels = ("verse", "chorus", "bridge", "pre-chorus", "pre chorus", "tag", "ending", "intro", "outro")
            if any(inner == l or inner.startswith(l + ' ') for l in labels) or inner == 'section label':
                (self.setFormat(0, len(text), self.placeholder_format) if inner == 'section label' else self.setFormat(0, len(text), self.label_format))
                return
        if stripped.startswith('/'):
            self.setFormat(0, len(text), self.label_format)
            return
        labels = ("verse", "chorus", "bridge", "pre-chorus", "pre chorus", "tag", "ending", "intro", "outro")
        norm = lower.rstrip(':')
        if len(stripped) <= 40 and any(norm == l or norm.startswith(l + ' ') for l in labels):
            self.setFormat(0, len(text), self.label_format)


class LabelCompleterEdit(QPlainTextEdit):
    """Plain text editor: type '/' at line start to pick a section label."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        labels = [PLACEHOLDER_LABEL] + SECTION_LABELS
        self._completer = QCompleter(labels, self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self._completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._completer.setWidget(self)
        self._completer.activated.connect(self._insert_completion)
        self._highlighter = SectionLabelHighlighter(self.document())
        self.setPlaceholderText(
            "Verse 1\nLine 1\nLine 2\n\nChorus\nChorus line...\n\n[Section label]\nLine...\n\n(Type '/' at line start to insert a label)"
        )

    def _current_line_prefix(self) -> str:
        cursor = self.textCursor()
        pos = cursor.positionInBlock()
        return cursor.block().text()[:pos]

    def _insert_completion(self, completion: str) -> None:
        cursor = self.textCursor()
        prefix = self._current_line_prefix()
        if prefix.lstrip().startswith("/"):
            slash_index = prefix.find("/")
            from PySide6.QtGui import QTextCursor
            cursor.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, len(prefix) - slash_index)
            cursor.insertText(completion + "\n")  # insert label without '/'
        else:
            cursor.insertText(completion + "\n")
        self.setTextCursor(cursor)
        self._completer.popup().hide()

    def keyPressEvent(self, e: QKeyEvent) -> None:  # type: ignore[override]
        c = self._completer
        popup = c.popup()
        if popup.isVisible():
            if e.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Tab):
                index = popup.currentIndex()
                if not index.isValid():
                    index = c.completionModel().index(0, 0)
                if index.isValid():
                    self._insert_completion(index.data())
                    return
            if e.key() == Qt.Key.Key_Escape:
                popup.hide()
                return
            if e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
                super().keyPressEvent(e)
                return

        super().keyPressEvent(e)

        prefix = self._current_line_prefix()
        stripped = prefix.lstrip()
        if stripped == "/":
            c.setCompletionPrefix("")
            cr = self.cursorRect()
            cr.setWidth(max(260, popup.sizeHintForColumn(0) + 50))
            c.complete(cr)
            return
        if stripped.startswith("/"):
            query = stripped[1:]
            c.setCompletionPrefix(query)
            cr = self.cursorRect()
            cr.setWidth(max(260, popup.sizeHintForColumn(0) + 50))
            c.complete(cr)
            if c.completionCount() == 0:
                popup.hide()
        else:
            popup.hide()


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
        self.label_edit.setPlaceholderText("Section label (e.g. Verse 1) or leave blank")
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
        self.content_edit.setMinimumHeight(90)
        if section:
            self.content_edit.setPlainText(section.content)
        layout.addWidget(self.content_edit)

        self.setObjectName("Card")
        self.setStyleSheet("#Card { background-color: #23252b; border: 1px solid #33363f; border-radius: 8px; }")

    def to_payload(self) -> dict:
        return {
            "section_type": self.type_combo.currentText().strip() or "custom",
            "section_label": self.label_edit.text().strip(),
            "content": self.content_edit.toPlainText().strip(),
        }


class SongEditorDialog(QDialog):
    def __init__(
        self,
        category_service: CategoryService,
        song: Song | None = None,
        parent: QWidget | None = None,
        initial_lines_per_slide: int | None = None,
    ) -> None:
        super().__init__(parent)
        self.category_service = category_service
        self.song = song
        self.setWindowTitle("Edit Song" if song else "New Song")
        self.resize(980, 820)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        title = QLabel("Edit Song" if song else "New Song")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        # Song title is always visible by default and focused when the dialog opens.
        title_row = QHBoxLayout()
        title_row.setSpacing(12)
        title_row.addWidget(QLabel("Title *"))
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Song title")
        title_row.addWidget(self.title_edit, 1)
        root.addLayout(title_row)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        quick = QWidget()
        ql = QVBoxLayout(quick)
        ql.setContentsMargins(8, 8, 8, 8)
        ql.setSpacing(8)
        hint = QLabel(
            "Fast editing: type lyrics normally. Type '/' at the start of a line to pick a section label. "
            "The label is inserted as plain text (no '/'). Labels are color-highlighted. "
            "Use '[Section label]' for sections without a name yet (you can fill it later). "
            "A blank line creates a new section when no labels are used."
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        ql.addWidget(hint)
        self.quick_edit = LabelCompleterEdit()
        ql.addWidget(self.quick_edit, 1)
        self.tabs.addTab(quick, "Quick Edit")

        details = QWidget()
        dl = QVBoxLayout(details)
        dl.setContentsMargins(8, 8, 8, 8)
        dl.setSpacing(8)
        sections_header = QHBoxLayout()
        sections_header.addWidget(QLabel("Section details (label/type/content). Use this for fine control."))
        sections_header.addStretch(1)
        add_section_btn = QPushButton("Add Section")
        add_section_btn.setProperty("secondary", True)
        add_section_btn.clicked.connect(self.add_section)
        sections_header.addWidget(add_section_btn)
        dl.addLayout(sections_header)

        self.sections_container = QVBoxLayout()
        self.sections_container.setSpacing(10)
        self.sections_container.setContentsMargins(0, 0, 0, 0)
        sections_host = QWidget()
        sections_host.setLayout(self.sections_container)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(sections_host)
        dl.addWidget(scroll, 1)
        self.tabs.addTab(details, "Section Details")

        metadata = QWidget()
        mf = QFormLayout(metadata)
        mf.setContentsMargins(8, 8, 8, 8)
        mf.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        mf.setHorizontalSpacing(12)
        mf.setVerticalSpacing(8)

        self.meta_title_edit = QLineEdit()
        self.meta_title_edit.setPlaceholderText("Song title")
        self.title_edit.textChanged.connect(self._sync_title_to_meta)
        self.meta_title_edit.textChanged.connect(self._sync_title_from_meta)
        self.author_edit = QLineEdit()
        self.copyright_edit = QLineEdit()
        self.ccli_edit = QLineEdit()
        self.category_combo = QComboBox()
        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("Comma-separated tags (e.g. hymn, worship, christmas)")
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setMaximumHeight(70)
        self.lines_combo = QComboBox()
        self.lines_combo.setToolTip(
            "Display-only setting: how many lines of each section appear on a slide. "
            "0 shows all lines at once. Lyrics in the database are not changed."
        )
        for label, lines in lines_options():
            self.lines_combo.addItem(label, lines)
        idx = 0 if initial_lines_per_slide is None else self.lines_combo.findData(int(initial_lines_per_slide))
        self.lines_combo.setCurrentIndex(idx if idx >= 0 else 0)

        self._load_categories()
        mf.addRow("Title *", self.meta_title_edit)
        mf.addRow("Author", self.author_edit)
        mf.addRow("Copyright", self.copyright_edit)
        mf.addRow("CCLI", self.ccli_edit)
        mf.addRow("Category", self.category_combo)
        mf.addRow("Tags", self.tags_edit)
        mf.addRow("Notes", self.notes_edit)
        mf.addRow("Lines / slide", self.lines_combo)
        self.tabs.addTab(metadata, "Edit Song Metadata")

        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._last_tab = 0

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
            self.quick_edit.setPlainText("")
        self.title_edit.setFocus()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self.title_edit.setFocus()

    def _sync_title_to_meta(self, text: str) -> None:
        if self.meta_title_edit.text() != text:
            self.meta_title_edit.blockSignals(True)
            self.meta_title_edit.setText(text)
            self.meta_title_edit.blockSignals(False)

    def _sync_title_from_meta(self, text: str) -> None:
        if self.title_edit.text() != text:
            self.title_edit.blockSignals(True)
            self.title_edit.setText(text)
            self.title_edit.blockSignals(False)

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
            self.quick_edit.setPlainText(sections_to_quick_text(song.sections))
        else:
            self.add_section()
            self.quick_edit.setPlainText("")

    def _on_tab_changed(self, index: int) -> None:
        if self._last_tab == 0 and index == 1:
            text = self.quick_edit.toPlainText().strip()
            if text:
                sections = parse_quick_lyrics(text)
                if sections:
                    self._set_detail_sections(sections)
        elif self._last_tab == 1 and index == 0:
            sections = self._collect_detail_sections()
            if sections:
                self.quick_edit.setPlainText(sections_to_quick_text(sections))
        if index in (0, 1):
            self._last_tab = index

    def _set_detail_sections(self, sections: list[dict]) -> None:
        while self.sections_container.count():
            item = self.sections_container.takeAt(0)
            w = item.widget() if item else None
            if w:
                w.setParent(None)
                w.deleteLater()
        for sec in sections:
            obj = SongSection(section_type=sec.get("section_type", "verse"), section_label=sec.get("section_label", ""), content=sec.get("content", ""))
            self.add_section(obj)
        if self.sections_container.count() == 0:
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

    def _collect_detail_sections(self) -> list[dict]:
        sections: list[dict] = []
        for i in range(self.sections_container.count()):
            item = self.sections_container.itemAt(i)
            widget = item.widget() if item else None
            if isinstance(widget, SectionEditor):
                payload = widget.to_payload()
                sections.append(payload)
        cleaned = [s for s in sections if s.get("content") or s.get("section_label")]
        return cleaned or sections[:1]

    def _on_save(self) -> None:
        if not self.title_edit.text().strip():
            QMessageBox.warning(self, "Missing title", "Song title is required.")
            self.title_edit.setFocus()
            return
        if self.tabs.currentIndex() == 0:
            text = self.quick_edit.toPlainText().strip()
            if text:
                sections = parse_quick_lyrics(text)
                if sections:
                    self._set_detail_sections(sections)
        self.accept()

    def get_payload(self) -> dict:
        sections = self._collect_detail_sections()
        if not sections:
            text = self.quick_edit.toPlainText().strip()
            if text:
                sections = parse_quick_lyrics(text)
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
        lines_value = self.lines_combo.currentData()
        display_lines = None if lines_value is None else int(lines_value)
        return {"data": data, "sections": sections, "display_lines_per_slide": display_lines}
