from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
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
        root.setSpacing(12)

        title = QLabel("Import Songs")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Detect EasyWorship installations (7/8), pick the source database, preview songs, then import into the local library. "
            "Source databases are opened read-only."
        )
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.install_combo = QComboBox()
        self.install_combo.setMinimumWidth(420)
        row.addWidget(self.install_combo, 2)
        scan_btn = QPushButton("Scan Installations")
        scan_btn.setProperty("secondary", True)
        scan_btn.clicked.connect(self.scan_installations)
        row.addWidget(scan_btn)
        browse_btn = QPushButton("Browse Data Folder...")
        browse_btn.setProperty("secondary", True)
        browse_btn.clicked.connect(self.browse_folder)
        row.addWidget(browse_btn)
        root.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(QLabel("Data folder:"))
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("Path containing Songs.db and SongWords.db")
        row2.addWidget(self.folder_edit, 1)
        load_btn = QPushButton("Load / Preview")
        load_btn.clicked.connect(self.load_preview)
        row2.addWidget(load_btn)
        root.addLayout(row2)

        row3 = QHBoxLayout()
        row3.setSpacing(8)
        row3.addWidget(QLabel("Duplicates:"))
        self.dup_combo = QComboBox()
        self.dup_combo.addItem("Skip duplicates (safe)", "skip")
        self.dup_combo.addItem("Replace existing (if not locally modified)", "replace")
        self.dup_combo.addItem("Keep both", "keep_both")
        row3.addWidget(self.dup_combo)
        row3.addStretch(1)
        self.import_selected_btn = QPushButton("Import Selected")
        self.import_selected_btn.clicked.connect(self.import_selected)
        row3.addWidget(self.import_selected_btn)
        self.import_all_btn = QPushButton("Import All")
        self.import_all_btn.setProperty("secondary", True)
        self.import_all_btn.clicked.connect(self.import_all)
        row3.addWidget(self.import_all_btn)
        root.addLayout(row3)

        self.status_label = QLabel("No source loaded.")
        self.status_label.setObjectName("Muted")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Import", "Title", "Author", "Sections", "Warnings"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 60)
        self.table.setColumnWidth(1, 320)
        self.table.setColumnWidth(2, 220)
        self.table.setColumnWidth(3, 80)
        root.addWidget(self.table, 2)

        root.addWidget(QLabel("Import report / log"))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(170)
        root.addWidget(self.log)

        self.scan_installations()

    def _append_log(self, text: str) -> None:
        self.log.append(text)

    def scan_installations(self) -> None:
        self.install_combo.clear()
        self._installations = discover_easyworship_installations()
        self.install_combo.addItem("Select a detected EasyWorship installation...", None)
        for inst in self._installations:
            self.install_combo.addItem(inst.display_name, inst)
        if self._installations:
            # preselect first real data source
            for i in range(self.install_combo.count()):
                inst = self.install_combo.itemData(i)
                if isinstance(inst, EasyWorshipInstallation) and inst.location_kind == "Data":
                    self.install_combo.setCurrentIndex(i)
                    self._on_installation_changed()
                    break
            self.status_label.setText(f"Found {len(self._installations)} EasyWorship database source(s).")
        else:
            self.status_label.setText("No EasyWorship installations detected. Use 'Browse Data Folder...'.")
        self.install_combo.currentIndexChanged.connect(lambda _i: self._on_installation_changed())

    def _on_installation_changed(self) -> None:
        inst = self.install_combo.currentData()
        if isinstance(inst, EasyWorshipInstallation):
            self.folder_edit.setText(str(inst.data_dir))

    def browse_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select EasyWorship Data Folder")
        if folder:
            self.folder_edit.setText(folder)

    def load_preview(self) -> None:
        folder_text = self.folder_edit.text().strip()
        if not folder_text:
            QMessageBox.information(self, "Select folder", "Choose a detected installation or browse to a data folder.")
            return
        folder = Path(folder_text)
        try:
            parsed = self.service.parse_folder(folder)
        except Exception as exc:
            QMessageBox.critical(self, "Could not read EasyWorship database", str(exc))
            return
        self._parsed = parsed
        songs = parsed.get("songs", [])
        report = parsed.get("report", {})
        self.table.setRowCount(0)
        for song in songs:
            row = self.table.rowCount()
            self.table.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            check.setCheckState(Qt.CheckState.Checked)
            check.setData(Qt.ItemDataRole.UserRole, int(song["source_row_id"]))
            self.table.setItem(row, 0, check)
            self.table.setItem(row, 1, QTableWidgetItem(song.get("title") or ""))
            self.table.setItem(row, 2, QTableWidgetItem(song.get("author") or ""))
            self.table.setItem(row, 3, QTableWidgetItem(str(len(song.get("sections") or []))))
            warnings = ", ".join(song.get("warnings") or [])
            self.table.setItem(row, 4, QTableWidgetItem(warnings))
        self.status_label.setText(
            f"Loaded {report.get('songs_extracted', 0)} song(s) from {report.get('source_folder')} | "
            f"missing lyrics: {report.get('songs_with_missing_lyrics', 0)} | errors: {report.get('songs_with_errors', 0)}"
        )
        self._append_log(
            f"Preview: {report.get('songs_extracted', 0)} songs (missing lyrics {report.get('songs_with_missing_lyrics', 0)}, errors {report.get('songs_with_errors', 0)})"
        )
        if report.get("errors"):
            for err in report["errors"][:10]:
                self._append_log(f"  ! {err}")

    def _selected_song_ids(self) -> list[int]:
        ids: list[int] = []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and item.checkState() == Qt.CheckState.Checked:
                ids.append(int(item.data(Qt.ItemDataRole.UserRole)))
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
        if selected_only and not song_ids:
            QMessageBox.information(self, "No songs selected", "Select at least one song to import.")
            return
        mode = self.dup_combo.currentData() or "skip"
        confirm = QMessageBox.question(
            self,
            "Import songs",
            f"Import {'selected' if selected_only else 'all'} songs from:\n{folder_text}\n\nDuplicate mode: {mode}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            result = self.service.import_songs(Path(folder_text), song_row_ids=song_ids, duplicate_mode=mode)
        except Exception as exc:
            QMessageBox.critical(self, "Import failed", str(exc))
            return
        msg = (
            f"Imported={result.imported} Skipped={result.skipped} Updated={result.updated} Failed={result.failed}"
        )
        self._append_log(msg)
        for err in result.errors[:20]:
            self._append_log(f"  ! {err}")
        QMessageBox.information(self, "Import complete", msg)

    def import_selected(self) -> None:
        self._run_import(selected_only=True)

    def import_all(self) -> None:
        self._run_import(selected_only=False)
