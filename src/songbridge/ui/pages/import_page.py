from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from songbridge.importers.easyworship.discovery import EasyWorshipInstallation, discover_easyworship_installations
from songbridge.services.import_service import EasyWorshipImportService


class ImportPage(QWidget):
    def __init__(self, db_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db_path = db_path
        self.service = EasyWorshipImportService(db_path)
        self._installations: list[EasyWorshipInstallation] = []
        self._parsed: dict | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(14)

        title = QLabel("Import Songs")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Detect EasyWorship installations, preview songs, then import into the local SongBridge library. "
            "EasyWorship databases are opened read-only."
        )
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        source_row = QHBoxLayout()
        source_row.setSpacing(8)
        self.install_combo = QComboBox()
        self.install_combo.setMinimumWidth(420)
        self.install_combo.currentIndexChanged.connect(lambda _i: self._on_installation_changed())
        source_row.addWidget(self.install_combo, 2)

        self.scan_btn = QPushButton("Scan Installations")
        self.scan_btn.setProperty("secondary", True)
        self.scan_btn.clicked.connect(self.scan_installations)
        source_row.addWidget(self.scan_btn)

        browse_btn = QPushButton("Browse Data Folder...")
        browse_btn.setProperty("secondary", True)
        browse_btn.clicked.connect(self.browse_folder)
        source_row.addWidget(browse_btn)
        root.addLayout(source_row)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        folder_row.addWidget(QLabel("Data folder:"))
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("Path containing Songs.db and SongWords.db")
        folder_row.addWidget(self.folder_edit, 1)
        self.load_btn = QPushButton("Load / Preview")
        self.load_btn.clicked.connect(self.load_preview)
        folder_row.addWidget(self.load_btn)
        root.addLayout(folder_row)

        options_row = QHBoxLayout()
        options_row.setSpacing(8)
        options_row.addWidget(QLabel("Duplicates:"))
        self.dup_combo = QComboBox()
        self.dup_combo.addItem("Skip duplicates (safe)", "skip")
        self.dup_combo.addItem("Replace existing (if not locally modified)", "replace")
        self.dup_combo.addItem("Keep both", "keep_both")
        options_row.addWidget(self.dup_combo)

        self.select_all_btn = QPushButton("Select All")
        self.select_all_btn.setProperty("secondary", True)
        self.select_all_btn.clicked.connect(self.select_all)
        options_row.addWidget(self.select_all_btn)

        self.select_none_btn = QPushButton("Select None")
        self.select_none_btn.setProperty("secondary", True)
        self.select_none_btn.clicked.connect(self.select_none)
        options_row.addWidget(self.select_none_btn)
        options_row.addStretch(1)

        self.selection_label = QLabel("0 selected")
        self.selection_label.setObjectName("Muted")
        options_row.addWidget(self.selection_label)

        self.toggle_view_btn = QPushButton("Show Log")
        self.toggle_view_btn.setProperty("secondary", True)
        self.toggle_view_btn.clicked.connect(self.toggle_view)
        options_row.addWidget(self.toggle_view_btn)
        root.addLayout(options_row)

        self.status_label = QLabel("No source loaded.")
        self.status_label.setObjectName("Muted")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        self.tabs = QTabWidget()
        self.tabs.currentChanged.connect(self._on_tab_changed)

        song_list_tab = QWidget()
        song_list_layout = QVBoxLayout(song_list_tab)
        song_list_layout.setContentsMargins(8, 8, 8, 8)
        song_list_layout.setSpacing(10)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Import", "Title", "Author", "Sections", "Warnings"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(2, 220)
        self.table.setColumnWidth(3, 80)
        self.table.itemChanged.connect(self._on_table_item_changed)
        song_list_layout.addWidget(self.table, 1)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.import_selected_btn = QPushButton("Import Selected")
        self.import_selected_btn.clicked.connect(self.import_selected)
        action_row.addWidget(self.import_selected_btn)
        self.import_all_btn = QPushButton("Import All")
        self.import_all_btn.setProperty("secondary", True)
        self.import_all_btn.clicked.connect(self.import_all)
        action_row.addWidget(self.import_all_btn)
        action_row.addStretch(1)
        song_list_layout.addLayout(action_row)
        self.tabs.addTab(song_list_tab, "Song List")

        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)
        log_layout.setContentsMargins(8, 8, 8, 8)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Preview and import details will appear here.")
        log_layout.addWidget(self.log, 1)
        self.tabs.addTab(log_tab, "Import Log")

        root.addWidget(self.tabs, 1)
        self.tabs.setCurrentIndex(0)
        self._on_tab_changed(0)

        self._update_action_state()
        self.scan_installations()

    def _on_tab_changed(self, index: int) -> None:
        self.toggle_view_btn.setText("Show Song List" if index == 1 else "Show Log")

    def toggle_view(self) -> None:
        self.tabs.setCurrentIndex(1 if self.tabs.currentIndex() == 0 else 0)

    def _append_log(self, text: str) -> None:
        self.log.append(text)

    def _set_busy(self, busy: bool, message: str | None = None) -> None:
        for widget in (
            self.install_combo,
            self.scan_btn,
            self.folder_edit,
            self.load_btn,
            self.dup_combo,
            self.select_all_btn,
            self.select_none_btn,
            self.import_selected_btn,
            self.import_all_btn,
            self.table,
        ):
            widget.setDisabled(busy)
        if message is not None:
            self.status_label.setText(message)
        if not busy:
            self._update_action_state()

    def _update_action_state(self) -> None:
        total = self.table.rowCount()
        selected = len(self._selected_song_ids())
        has_source = bool(self.folder_edit.text().strip())
        self.selection_label.setText(f"{selected} of {total} selected" if total else "0 selected")
        self.select_all_btn.setEnabled(total > 0)
        self.select_none_btn.setEnabled(total > 0)
        self.import_selected_btn.setEnabled(total > 0 and selected > 0)
        self.import_all_btn.setEnabled(total > 0 or has_source)
        self.load_btn.setEnabled(True)

    def _on_table_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            self._update_action_state()

    def scan_installations(self) -> None:
        self.install_combo.blockSignals(True)
        self.install_combo.clear()
        self._installations = discover_easyworship_installations()
        self.install_combo.addItem("Select a detected EasyWorship installation...", None)
        for inst in self._installations:
            self.install_combo.addItem(inst.display_name, inst)

        selected_index = 0
        for i in range(self.install_combo.count()):
            inst = self.install_combo.itemData(i)
            if isinstance(inst, EasyWorshipInstallation) and inst.location_kind == "Data":
                selected_index = i
                break
        if selected_index == 0 and len(self._installations) == 1:
            selected_index = 1
        self.install_combo.setCurrentIndex(selected_index)
        self.install_combo.blockSignals(False)

        if self._installations:
            self.status_label.setText(f"Found {len(self._installations)} EasyWorship database source(s). Select one and click Load / Preview.")
        else:
            self.status_label.setText("No EasyWorship installations detected. Use 'Browse Data Folder...'.")
        self._on_installation_changed()
        self._update_action_state()

    def _on_installation_changed(self) -> None:
        inst = self.install_combo.currentData()
        if isinstance(inst, EasyWorshipInstallation):
            self.folder_edit.setText(str(inst.data_dir))
            self.status_label.setText(f"Selected source: {inst.display_name}")

    def browse_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select EasyWorship Data Folder")
        if folder:
            self.folder_edit.setText(folder)
            self.status_label.setText("Folder selected. Click Load / Preview to read songs.")

    def _populate_table(self, songs: list[dict]) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for song in songs:
            row = self.table.rowCount()
            self.table.insertRow(row)

            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            check.setCheckState(Qt.CheckState.Checked)
            check.setData(Qt.ItemDataRole.UserRole, int(song.get("source_row_id") or 0))
            self.table.setItem(row, 0, check)

            title_item = QTableWidgetItem(song.get("title") or "")
            title_item.setToolTip(song.get("title") or "")
            self.table.setItem(row, 1, title_item)

            author_item = QTableWidgetItem(song.get("author") or "")
            author_item.setToolTip(song.get("author") or "")
            self.table.setItem(row, 2, author_item)

            self.table.setItem(row, 3, QTableWidgetItem(str(len(song.get("sections") or []))))

            warnings = ", ".join(song.get("warnings") or [])
            warn_item = QTableWidgetItem(warnings)
            warn_item.setToolTip(warnings)
            self.table.setItem(row, 4, warn_item)
        self.table.blockSignals(False)
        self._update_action_state()

    def select_all(self) -> None:
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None:
                item.setCheckState(Qt.CheckState.Checked)
        self.table.blockSignals(False)
        self._update_action_state()

    def select_none(self) -> None:
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None:
                item.setCheckState(Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._update_action_state()

    def load_preview(self) -> None:
        folder_text = self.folder_edit.text().strip()
        if not folder_text:
            QMessageBox.information(self, "Select folder", "Choose a detected installation or browse to a data folder.")
            return
        folder = Path(folder_text)
        self._set_busy(True, f"Loading songs from {folder} ...")
        try:
            parsed = self.service.parse_folder(folder)
        except Exception as exc:
            self._set_busy(False, "Could not read the selected EasyWorship database.")
            QMessageBox.critical(self, "Could not read EasyWorship database", str(exc))
            return

        self.tabs.setCurrentIndex(0)
        self._parsed = parsed
        songs = parsed.get("songs", [])
        report = parsed.get("report", {})
        self._populate_table(songs)

        source = report.get("source_folder") or str(folder)
        total = int(report.get("songs_extracted", len(songs)) or 0)
        missing = int(report.get("songs_with_missing_lyrics", 0) or 0)
        errors = int(report.get("songs_with_errors", 0) or 0)
        self._set_busy(False, f"Loaded {total} song(s) from {source} | missing lyrics: {missing} | errors: {errors}")
        self._append_log(f"Preview: {total} songs from {source} (missing lyrics {missing}, errors {errors})")
        for err in (report.get("errors") or [])[:10]:
            self._append_log(f"  ! {err}")
        if total == 0:
            QMessageBox.information(self, "No songs found", "No songs were found in the selected EasyWorship data folder.")

    def _selected_song_ids(self) -> list[int]:
        ids: list[int] = []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                source_id = item.data(Qt.ItemDataRole.UserRole)
                if source_id is not None:
                    ids.append(int(source_id))
        return ids

    def _run_import(self, selected_only: bool) -> None:
        folder_text = self.folder_edit.text().strip()
        if not folder_text:
            QMessageBox.information(self, "Select folder", "Choose a detected installation or browse to a data folder.")
            return

        if self._parsed is None:
            self.load_preview()
            if self._parsed is None:
                return

        song_ids = self._selected_song_ids() if selected_only else None
        total_available = self.table.rowCount()
        if selected_only and not song_ids:
            QMessageBox.information(self, "No songs selected", "Select at least one song to import.")
            return

        mode = self.dup_combo.currentData() or "skip"
        mode_label = self.dup_combo.currentText()
        count = len(song_ids) if selected_only and song_ids is not None else total_available
        confirm = QMessageBox.question(
            self,
            "Import songs",
            f"Import {count} {'selected' if selected_only else 'available'} song(s)?\n\nSource:\n{folder_text}\n\nDuplicate handling: {mode_label}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        self._set_busy(True, f"Importing {count} song(s)...")
        try:
            result = self.service.import_songs(Path(folder_text), song_row_ids=song_ids, duplicate_mode=mode)
        except Exception as exc:
            self._set_busy(False, "Import failed.")
            QMessageBox.critical(self, "Import failed", str(exc))
            return

        msg = f"Imported: {result.imported} | Skipped: {result.skipped} | Updated: {result.updated} | Failed: {result.failed}"
        self._append_log(msg)
        for err in result.errors[:20]:
            self._append_log(f"  ! {err}")
        self._set_busy(False, f"Import complete. {msg}")
        self.tabs.setCurrentIndex(1)
        QMessageBox.information(self, "Import complete", msg)

    def import_selected(self) -> None:
        self._run_import(selected_only=True)

    def import_all(self) -> None:
        self._run_import(selected_only=False)
