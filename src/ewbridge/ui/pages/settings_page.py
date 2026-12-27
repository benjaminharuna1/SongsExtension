from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ewbridge.config.settings import AppSettings, display_config_from_settings, load_settings, save_settings


class SettingsPage(QWidget):
    settings_saved = Signal(object)  # AppSettings

    def __init__(self, server_url: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = load_settings()
        self._server_url = server_url

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(14)

        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel("Configure the local vMix lyrics server and how lyrics appear in the live browser output.")
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)

        self.host_edit = QLineEdit(self._settings.server_host)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(self._settings.server_port)

        self.url_label = QLineEdit(self._server_url)
        self.url_label.setReadOnly(True)
        copy_btn = QPushButton("Copy URL")
        copy_btn.setProperty("secondary", True)
        copy_btn.clicked.connect(self._copy_url)
        url_row = QHBoxLayout()
        url_row.setContentsMargins(0, 0, 0, 0)
        url_row.addWidget(self.url_label, 1)
        url_row.addWidget(copy_btn)
        url_wrap = QWidget()
        url_wrap.setLayout(url_row)

        self.show_title_check = QCheckBox("Show song title on live output")
        self.show_title_check.setChecked(self._settings.show_title)
        self.show_section_check = QCheckBox("Show section/slide label on live output")
        self.show_section_check.setChecked(self._settings.show_section_label)

        self.title_size = QSpinBox(); self.title_size.setRange(10, 200); self.title_size.setValue(self._settings.title_font_size_px)
        self.section_size = QSpinBox(); self.section_size.setRange(10, 200); self.section_size.setValue(self._settings.section_font_size_px)
        self.lyrics_size = QSpinBox(); self.lyrics_size.setRange(10, 300); self.lyrics_size.setValue(self._settings.lyrics_font_size_px)

        self.align_combo = QComboBox()
        self.align_combo.addItems(["left", "center", "right"])
        self.align_combo.setCurrentText(self._settings.text_align)

        self.font_family_edit = QLineEdit(self._settings.font_family)
        self.text_color = QLineEdit(self._settings.text_color)
        self.title_color = QLineEdit(self._settings.title_color)
        self.section_color = QLineEdit(self._settings.section_color)
        self.bg_color = QLineEdit(self._settings.background_color)

        form.addRow("Server host", self.host_edit)
        form.addRow("Server port", self.port_spin)
        form.addRow("vMix Browser URL", url_wrap)
        form.addRow("Title visible", self.show_title_check)
        form.addRow("Section label visible", self.show_section_check)
        form.addRow("Title font size (px)", self.title_size)
        form.addRow("Section label font size (px)", self.section_size)
        form.addRow("Lyrics font size (px)", self.lyrics_size)
        form.addRow("Text alignment", self.align_combo)
        form.addRow("Font family (CSS)", self.font_family_edit)
        form.addRow("Lyrics color", self._color_row(self.text_color))
        form.addRow("Title color", self._color_row(self.title_color))
        form.addRow("Section label color", self._color_row(self.section_color))
        form.addRow("Background color", self._color_row(self.bg_color, allow_transparent=True))

        root.addLayout(form)

        hint = QLabel("Tip: set Background color to 'transparent' for vMix overlay. Host/port changes apply after restarting the app. Display style changes apply immediately.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        root.addWidget(hint)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.save_btn = QPushButton("Save Settings")
        self.save_btn.clicked.connect(self.save)
        actions.addWidget(self.save_btn)
        root.addLayout(actions)
        root.addStretch(1)

    def _color_row(self, line_edit: QLineEdit, allow_transparent: bool = False) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(line_edit, 1)
        pick = QPushButton("Pick...")
        pick.setProperty("secondary", True)
        pick.clicked.connect(lambda: self._pick_color(line_edit))
        h.addWidget(pick)
        if allow_transparent:
            trans = QPushButton("Transparent")
            trans.setProperty("secondary", True)
            trans.clicked.connect(lambda: line_edit.setText("transparent"))
            h.addWidget(trans)
        return w

    def _pick_color(self, line_edit: QLineEdit) -> None:
        initial = QColor(line_edit.text().strip() or "#FFFFFF")
        if not initial.isValid():
            initial = QColor("#FFFFFF")
        color = QColorDialog.getColor(initial, self, "Select color")
        if color.isValid():
            line_edit.setText(color.name().upper())

    def _copy_url(self) -> None:
        QApplication.clipboard().setText(self.url_label.text().strip())
        QMessageBox.information(self, "Copied", "vMix Browser URL copied to clipboard.")

    def set_server_url(self, url: str) -> None:
        self._server_url = url
        self.url_label.setText(url)

    def refresh(self) -> None:
        self._settings = load_settings()

    def current_settings(self) -> AppSettings:
        return self._settings

    def save(self) -> None:
        s = self._settings
        s.server_host = self.host_edit.text().strip() or "127.0.0.1"
        s.server_port = int(self.port_spin.value())
        s.show_title = self.show_title_check.isChecked()
        s.show_section_label = self.show_section_check.isChecked()
        s.title_font_size_px = int(self.title_size.value())
        s.section_font_size_px = int(self.section_size.value())
        s.lyrics_font_size_px = int(self.lyrics_size.value())
        s.text_align = self.align_combo.currentText()
        s.font_family = self.font_family_edit.text().strip() or "Arial, Helvetica, sans-serif"
        s.text_color = self.text_color.text().strip() or "#FFFFFF"
        s.title_color = self.title_color.text().strip() or "#F5F5F5"
        s.section_color = self.section_color.text().strip() or "#DDDDDD"
        s.background_color = self.bg_color.text().strip() or "transparent"
        save_settings(s)
        self._settings = s
        self.settings_saved.emit(s)
        QMessageBox.information(self, "Settings saved", "Settings saved. Display style changes apply immediately. Host/port changes apply after app restart.")
