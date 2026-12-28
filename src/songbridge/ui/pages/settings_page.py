from __future__ import annotations

from dataclasses import asdict

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontDatabase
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
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from songbridge.config.settings import (
    POSITION_OPTIONS,
    STACK_WITH_LYRICS,
    AppSettings,
    DisplaySettings,
    display_config_from_settings,
    load_settings,
    save_settings,
)
from songbridge.ui.live_preview import LiveDisplayPreview

DEMO_PAYLOAD = {
    "title": "Amazing Grace",
    "author": "John Newton",
    "section": "Verse 1",
    "section_type": "verse",
    "text": "Amazing grace, how sweet the sound\nThat saved a wretch like me\nI once was lost, but now am found",
    "index": 0,
    "total": 1,
}


class SystemFontComboBox(QComboBox):
    """Dropdown of fonts installed on the system."""

    def __init__(self, parent: QWidget | None = None, include_inherit: bool = False) -> None:
        super().__init__(parent)
        self.setEditable(False)
        self.setMaxVisibleItems(20)
        self.setMinimumWidth(220)
        families = sorted(set(QFontDatabase.families()), key=str.lower)
        if include_inherit:
            self.addItem("Use body font", "")
        for family in families:
            self.addItem(family, family)
        if not families and not include_inherit:
            self.addItem("Arial", "Arial")

    def font_family(self) -> str:
        data = self.currentData()
        if data is not None:
            return str(data)
        return self.currentText().strip()

    def set_font_family(self, value: str) -> None:
        raw = (value or "").strip()
        if raw == "" and self.findData("") >= 0:
            self.setCurrentIndex(self.findData(""))
            return
        candidates: list[str] = []
        for part in raw.split(","):
            clean = part.strip().strip('"').strip("'")
            if clean:
                candidates.append(clean)
        for candidate in candidates:
            index = self.findData(candidate)
            if index < 0:
                index = self.findText(candidate)
            if index >= 0:
                self.setCurrentIndex(index)
                return
        if raw:
            # Keep a configured/custom family selectable even if the system font list
            # doesn't include it (e.g. an older saved value).
            label = candidates[0] if candidates else raw
            index = self.findText(label)
            if index < 0:
                self.addItem(label, label)
                index = self.count() - 1
            self.setCurrentIndex(index)
            return
        # Empty global value: fall back to the first available system font.
        for index in range(self.count()):
            if self.itemData(index):
                self.setCurrentIndex(index)
                return
        if self.count() > 0:
            self.setCurrentIndex(0)

    # Backwards-compatible helpers so font family can still be read/set like text.
    def text(self) -> str:
        return self.font_family()

    def setText(self, value: str) -> None:
        self.set_font_family(value)


class SettingsPage(QWidget):
    settings_saved = Signal(object)  # AppSettings
    settings_changed = Signal(object)  # AppSettings (live, unsaved changes)

    def __init__(
        self,
        server_url: str = "",
        parent: QWidget | None = None,
        secondary_url: str = "",
        settings: AppSettings | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings or load_settings()
        self._server_url = server_url
        self._secondary_url = secondary_url
        self._has_pending_changes = False
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(120)
        self._debounce.timeout.connect(self._flush_changes)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(12)

        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel("Configure the local lyrics server and how content appears on the Primary and Secondary outputs.")
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        # Display selector + secondary enable gate stay visible on every settings tab.
        display_row = QHBoxLayout()
        display_row.setSpacing(10)
        display_row.addWidget(QLabel("Configure display:"))
        self.display_selector = QComboBox()
        self.display_selector.addItem("Primary display", "primary")
        self.display_selector.addItem("Secondary display", "secondary")
        self.display_selector.setMinimumWidth(190)
        self.display_selector.setToolTip("Choose which display output the tabs below customize.")
        display_row.addWidget(self.display_selector)
        self.secondary_enabled_check = QCheckBox("Enable secondary display")
        self.secondary_enabled_check.setToolTip(
            "When disabled, Secondary settings are inactive and /display/secondary is blank/transparent."
        )
        display_row.addWidget(self.secondary_enabled_check)
        display_row.addStretch(1)
        root.addLayout(display_row)

        self.secondary_notice = QLabel(
            "Secondary display is disabled. Tick 'Enable secondary display' above to activate its settings; "
            "the /display/secondary browser output is blank while disabled."
        )
        self.secondary_notice.setObjectName("Muted")
        self.secondary_notice.setWordWrap(True)
        root.addWidget(self.secondary_notice)

        body = QHBoxLayout()
        body.setSpacing(16)
        root.addLayout(body, 1)

        # Left: editable settings fields (scrollable)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 10, 0)
        content_layout.setSpacing(12)

        # Grouped tabs keep the many settings easy to navigate while the preview
        # stays visible on the right across every section.
        self.section_tabs = QTabWidget()
        self.section_tabs.setObjectName("SettingsSections")
        content_layout.addWidget(self.section_tabs, 1)

        def new_section(name: str) -> QFormLayout:
            panel = QWidget()
            form = QFormLayout(panel)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
            form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            form.setHorizontalSpacing(12)
            form.setVerticalSpacing(8)
            form.setContentsMargins(6, 10, 6, 6)
            self.section_tabs.addTab(panel, name)
            return form

        self.host_edit = QLineEdit()
        self.host_edit.setMinimumWidth(280)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setMinimumWidth(140)

        self.url_label = QLineEdit(self._server_url)
        self.url_label.setReadOnly(True)
        self.url_label.setMinimumWidth(280)
        copy_btn = QPushButton("Copy URL")
        copy_btn.setProperty("secondary", True)
        copy_btn.clicked.connect(lambda: self._copy_url(self.url_label))
        url_row = QHBoxLayout()
        url_row.setContentsMargins(0, 0, 0, 0)
        url_row.addWidget(self.url_label, 1)
        url_row.addWidget(copy_btn)
        url_wrap = QWidget()
        url_wrap.setLayout(url_row)

        self.secondary_url_label = QLineEdit(self._secondary_url)
        self.secondary_url_label.setReadOnly(True)
        self.secondary_url_label.setMinimumWidth(280)
        secondary_copy_btn = QPushButton("Copy URL")
        secondary_copy_btn.setProperty("secondary", True)
        secondary_copy_btn.clicked.connect(lambda: self._copy_url(self.secondary_url_label))
        secondary_url_row = QHBoxLayout()
        secondary_url_row.setContentsMargins(0, 0, 0, 0)
        secondary_url_row.addWidget(self.secondary_url_label, 1)
        secondary_url_row.addWidget(secondary_copy_btn)
        secondary_url_wrap = QWidget()
        secondary_url_wrap.setLayout(secondary_url_row)

        self.pending_url_label = QLabel("")
        self.pending_url_label.setObjectName("Muted")
        self.pending_url_label.setWordWrap(True)

        self.show_title_check = QCheckBox("Show song title on live output")
        self.show_section_check = QCheckBox("Show section/slide label on live output")

        self.target_width = QSpinBox(); self.target_width.setRange(320, 7680); self.target_width.setSuffix(" px"); self.target_width.setMinimumWidth(130)
        self.target_height = QSpinBox(); self.target_height.setRange(240, 4320); self.target_height.setSuffix(" px"); self.target_height.setMinimumWidth(130)
        target_row = QHBoxLayout()
        target_row.setContentsMargins(0, 0, 0, 0)
        target_row.setSpacing(8)
        target_row.addWidget(self.target_width)
        target_row.addWidget(QLabel("×"))
        target_row.addWidget(self.target_height)
        target_row.addStretch(1)
        target_wrap = QWidget()
        target_wrap.setLayout(target_row)

        self.margin_top = QSpinBox(); self.margin_top.setRange(0, 45); self.margin_top.setSuffix("%"); self.margin_top.setMinimumWidth(110)
        self.margin_right = QSpinBox(); self.margin_right.setRange(0, 45); self.margin_right.setSuffix("%"); self.margin_right.setMinimumWidth(110)
        self.margin_bottom = QSpinBox(); self.margin_bottom.setRange(0, 45); self.margin_bottom.setSuffix("%"); self.margin_bottom.setMinimumWidth(110)
        self.margin_left = QSpinBox(); self.margin_left.setRange(0, 45); self.margin_left.setSuffix("%"); self.margin_left.setMinimumWidth(110)

        self.title_size = QSpinBox(); self.title_size.setRange(10, 200); self.title_size.setMinimumWidth(110)
        self.section_size = QSpinBox(); self.section_size.setRange(10, 200); self.section_size.setMinimumWidth(110)
        self.lyrics_size = QSpinBox(); self.lyrics_size.setRange(10, 300); self.lyrics_size.setMinimumWidth(110)
        self.title_offset_x = QSpinBox(); self.title_offset_x.setRange(-45, 45); self.title_offset_x.setSuffix("%"); self.title_offset_x.setMinimumWidth(110)
        self.title_offset_x.setToolTip("Move the title left (negative) or right (positive) relative to its current position, as % of target width.")
        self.section_offset_x = QSpinBox(); self.section_offset_x.setRange(-45, 45); self.section_offset_x.setSuffix("%"); self.section_offset_x.setMinimumWidth(110)
        self.section_offset_x.setToolTip("Move the label left (negative) or right (positive) relative to its current position, as % of target width.")

        self.align_combo = QComboBox()
        self.align_combo.addItems(["left", "center", "right"])
        self.align_combo.setMinimumWidth(140)

        self.position_combo = QComboBox()
        for label, value in POSITION_OPTIONS:
            self.position_combo.addItem(label, value)
        self.position_combo.setMinimumWidth(140)
        self.position_combo.setToolTip(
            "Where the lyrics block sits on screen (top/center/bottom × left/center/right), "
            "within the safe margins."
        )

        def position_picker(tooltip: str) -> QComboBox:
            combo = QComboBox()
            combo.addItem("Stack with lyrics", STACK_WITH_LYRICS)
            for label, value in POSITION_OPTIONS:
                combo.addItem(label, value)
            combo.setMinimumWidth(160)
            combo.setToolTip(tooltip)
            return combo

        self.title_position_combo = position_picker(
            "Position the song title independently on screen, or keep it stacked above the lyrics."
        )
        self.section_position_combo = position_picker(
            "Position the section label independently on screen, or keep it stacked with the lyrics."
        )

        self.font_family_combo = SystemFontComboBox()
        self.title_font_combo = SystemFontComboBox(include_inherit=True)
        self.section_font_combo = SystemFontComboBox(include_inherit=True)
        # Backwards-compatible attribute; resolves to the system font dropdown.
        self.font_family_edit = self.font_family_combo
        self.text_color = QLineEdit()
        self.title_color = QLineEdit()
        self.section_color = QLineEdit()
        self.bg_color = QLineEdit()

        self.copy_primary_btn = QPushButton("Copy Primary → Secondary")
        self.copy_primary_btn.setProperty("secondary", True)
        self.copy_primary_btn.setToolTip("Copy the Primary display look to the Secondary display.")
        self.copy_primary_btn.clicked.connect(self.copy_primary_to_secondary)
        self.reset_display_btn = QPushButton("Reset display to defaults")
        self.reset_display_btn.setProperty("secondary", True)
        self.reset_display_btn.setToolTip("Reset the currently selected display's appearance to defaults.")
        self.reset_display_btn.clicked.connect(self.reset_active_display)
        preset_row = QHBoxLayout()
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(8)
        preset_row.addWidget(self.copy_primary_btn)
        preset_row.addWidget(self.reset_display_btn)
        preset_row.addStretch(1)
        preset_wrap = QWidget()
        preset_wrap.setLayout(preset_row)

        self.bg_color_row = self._color_row(self.bg_color, allow_transparent=True)
        self.text_color_row = self._color_row(self.text_color)
        self.title_color_row = self._color_row(self.title_color)
        self.section_color_row = self._color_row(self.section_color)

        general_form = new_section("General")
        general_form.addRow("Server host", self.host_edit)
        general_form.addRow("Server port", self.port_spin)
        general_form.addRow("Primary vMix Browser URL", url_wrap)
        general_form.addRow("Secondary Browser URL", secondary_url_wrap)
        general_form.addRow("", self.pending_url_label)
        general_form.addRow("Display presets", preset_wrap)
        general_form.addRow("Target resolution (px)", target_wrap)
        general_form.addRow("Safe margin top (% of height)", self.margin_top)
        general_form.addRow("Safe margin right (% of width)", self.margin_right)
        general_form.addRow("Safe margin bottom (% of height)", self.margin_bottom)
        general_form.addRow("Safe margin left (% of width)", self.margin_left)
        general_form.addRow("Background color", self.bg_color_row)

        body_form = new_section("Body")
        body_form.addRow("Lyrics position", self.position_combo)
        body_form.addRow("Lyrics font size (px)", self.lyrics_size)
        body_form.addRow("Text alignment", self.align_combo)
        body_form.addRow("Lyrics font", self.font_family_combo)
        body_form.addRow("Lyrics font color", self.text_color_row)

        title_form = new_section("Title")
        title_form.addRow("Title visible", self.show_title_check)
        title_form.addRow("Title position", self.title_position_combo)
        title_form.addRow("Title left/right offset (%)", self.title_offset_x)
        title_form.addRow("Title font", self.title_font_combo)
        title_form.addRow("Title font size (px)", self.title_size)
        title_form.addRow("Title font color", self.title_color_row)

        labels_form = new_section("Labels")
        labels_form.addRow("Section label visible", self.show_section_check)
        labels_form.addRow("Section label position", self.section_position_combo)
        labels_form.addRow("Label left/right offset (%)", self.section_offset_x)
        labels_form.addRow("Label font", self.section_font_combo)
        labels_form.addRow("Section label font size (px)", self.section_size)
        labels_form.addRow("Label font color", self.section_color_row)

        self._display_widgets = [
            self.target_width, self.target_height,
            self.margin_top, self.margin_right, self.margin_bottom, self.margin_left,
            self.bg_color_row,
            self.position_combo, self.lyrics_size, self.align_combo,
            self.font_family_combo, self.text_color_row,
            self.show_title_check, self.title_position_combo, self.title_offset_x,
            self.title_font_combo, self.title_size, self.title_color_row,
            self.show_section_check, self.section_position_combo, self.section_offset_x,
            self.section_font_combo, self.section_size, self.section_color_row,
        ]

        hint = QLabel("Use the General, Body, Title, and Labels tabs to jump between settings. Select Primary or Secondary display above to customize that output independently; enable Secondary display to activate its settings. Set Background color to 'transparent' for vMix overlay; Lyrics position places the whole lyrics block within the safe margins, while Title and Section label can stay stacked with the lyrics or be placed independently. Every change is applied live to the previews and browser outputs and saved automatically — no restart needed for display settings. Only server host/port changes take effect after restarting the app.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        content_layout.addWidget(hint)
        content_layout.addStretch(1)

        scroll.setWidget(content)
        body.addWidget(scroll, 3)

        # Right: live output preview stays visible while editing the form on the left.
        preview_col = QVBoxLayout()
        preview_col.setSpacing(6)
        self.preview_label = QLabel("Primary display preview (demo text)")
        self.preview_label.setObjectName("Muted")
        preview_col.addWidget(self.preview_label)
        self.preview = LiveDisplayPreview()
        self.preview.setMinimumSize(360, 260)
        self.preview.setToolTip("Live output preview using the selected display's settings.")
        preview_col.addWidget(self.preview, 1)
        preview_panel = QWidget()
        preview_panel.setLayout(preview_col)
        body.addWidget(preview_panel, 2)

        self.status_label = QLabel("")
        self.status_label.setObjectName("Muted")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.reset_btn = QPushButton("Reload from Disk")
        self.reset_btn.setProperty("secondary", True)
        self.reset_btn.clicked.connect(self.reload_from_disk)
        self.save_btn = QPushButton("Save Settings")
        self.save_btn.clicked.connect(self.save)
        actions.addWidget(self.reset_btn)
        actions.addWidget(self.save_btn)
        root.addLayout(actions)

        self.host_edit.textChanged.connect(self._update_pending_url)
        self.port_spin.valueChanged.connect(self._update_pending_url)
        self.display_selector.currentIndexChanged.connect(self._on_display_selector_changed)
        self.secondary_enabled_check.toggled.connect(self._on_secondary_enabled_changed)

        for widget in (
            self.target_width,
            self.target_height,
            self.margin_top,
            self.margin_right,
            self.margin_bottom,
            self.margin_left,
            self.title_size,
            self.section_size,
            self.lyrics_size,
            self.title_offset_x,
            self.section_offset_x,
        ):
            widget.valueChanged.connect(self._update_preview)
        for widget in (self.show_title_check, self.show_section_check):
            widget.toggled.connect(self._update_preview)
        self.align_combo.currentTextChanged.connect(self._update_preview)
        self.position_combo.currentIndexChanged.connect(self._update_preview)
        self.title_position_combo.currentIndexChanged.connect(self._update_preview)
        self.section_position_combo.currentIndexChanged.connect(self._update_preview)
        for widget in (self.font_family_combo, self.title_font_combo, self.section_font_combo):
            widget.currentIndexChanged.connect(self._update_preview)
        for widget in (self.text_color, self.title_color, self.section_color, self.bg_color):
            widget.textChanged.connect(self._update_preview)

        self._populate_from_settings(self._settings)

    def _active_display(self) -> str:
        return "secondary" if self.display_selector.currentData() == "secondary" else "primary"

    def _flush_changes_now(self) -> None:
        self._debounce.stop()
        if self._has_pending_changes:
            self._flush_changes()

    def _flush_changes(self) -> None:
        if not self._has_pending_changes:
            return
        self._has_pending_changes = False
        save_settings(self._settings)
        self.status_label.setText("Changes applied live and saved.")
        self.settings_changed.emit(self._settings)

    def _update_preview(self, *_args, persist: bool = True) -> None:
        settings = self._collect_settings()
        self._settings = settings
        active = self._active_display()
        cfg = display_config_from_settings(settings, active)
        state = dict(DEMO_PAYLOAD)
        state["config"] = cfg
        state["secondary_enabled"] = settings.secondary_enabled
        state["blanked"] = {"primary": False, "secondary": not settings.secondary_enabled}
        self._apply_secondary_gate()
        self.preview.set_state(state, display=active)
        if persist:
            # Batch rapid edits so disk writes and server pushes don't fire on every tick.
            self._has_pending_changes = True
            self._debounce.start()
            self.status_label.setText("Changes applied live; saving...")

    def _apply_secondary_gate(self) -> None:
        enabled = bool(self.secondary_enabled_check.isChecked())
        active = self._active_display()
        editable = active == "primary" or enabled
        for widget in self._display_widgets:
            widget.setEnabled(editable)
        self.copy_primary_btn.setEnabled(enabled)
        self.reset_display_btn.setEnabled(editable)
        self.secondary_notice.setVisible(active == "secondary" and not enabled)
        suffix = " (disabled — blank output)" if active == "secondary" and not enabled else ""
        self.preview_label.setText(f"{'Primary' if active == 'primary' else 'Secondary'} display preview (demo text){suffix}")

    def _on_display_selector_changed(self, *_args) -> None:
        self._flush_changes_now()
        self._populate_display_fields(self._settings, self._active_display())
        self._apply_secondary_gate()
        self._update_preview(persist=False)
        self.status_label.setText(f"Editing {'Primary' if self._active_display() == 'primary' else 'Secondary'} display.")

    def _on_secondary_enabled_changed(self, *_args) -> None:
        self._update_preview()

    def copy_primary_to_secondary(self) -> None:
        if not self.secondary_enabled_check.isChecked():
            return
        self._flush_changes_now()
        primary_cfg = display_config_from_settings(self._settings, "primary")
        self._settings.secondary_display = DisplaySettings(**primary_cfg)
        idx = self.display_selector.findData("secondary")
        if idx >= 0:
            self.display_selector.setCurrentIndex(idx)
        self._populate_display_fields(self._settings, "secondary")
        self._update_preview()
        self._flush_changes_now()
        self.status_label.setText("Copied Primary display settings to Secondary display.")

    def reset_active_display(self) -> None:
        active = self._active_display()
        if active == "secondary" and not self.secondary_enabled_check.isChecked():
            return
        self._flush_changes_now()
        defaults = DisplaySettings()
        if active == "primary":
            for key, value in asdict(defaults).items():
                setattr(self._settings, key, value)
        else:
            self._settings.secondary_display = defaults
        self._populate_display_fields(self._settings, active)
        self._update_preview()
        self._flush_changes_now()
        self.status_label.setText(f"Reset {active.title()} display settings to defaults.")

    def _color_row(self, line_edit: QLineEdit, allow_transparent: bool = False) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        line_edit.setMinimumWidth(170)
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

    def _populate_from_settings(self, s: AppSettings) -> None:
        self.host_edit.setText(s.server_host)
        self.port_spin.setValue(int(s.server_port))
        self.secondary_enabled_check.setChecked(bool(s.secondary_enabled))
        self._populate_display_fields(s, self._active_display())
        self._apply_secondary_gate()
        self._update_pending_url()
        self._update_preview(persist=False)

    def _populate_display_fields(self, s: AppSettings, display: str) -> None:
        cfg = display_config_from_settings(s, display)
        self.show_title_check.setChecked(bool(cfg["show_title"]))
        self.show_section_check.setChecked(bool(cfg["show_section_label"]))
        self.target_width.setValue(int(cfg["target_width_px"]))
        self.target_height.setValue(int(cfg["target_height_px"]))
        self.margin_top.setValue(int(cfg["safe_margin_top_pct"]))
        self.margin_right.setValue(int(cfg["safe_margin_right_pct"]))
        self.margin_bottom.setValue(int(cfg["safe_margin_bottom_pct"]))
        self.margin_left.setValue(int(cfg["safe_margin_left_pct"]))
        self.title_size.setValue(int(cfg["title_font_size_px"]))
        self.section_size.setValue(int(cfg["section_font_size_px"]))
        self.lyrics_size.setValue(int(cfg["lyrics_font_size_px"]))
        self.title_offset_x.setValue(int(cfg["title_offset_x_pct"]))
        self.section_offset_x.setValue(int(cfg["section_offset_x_pct"]))
        self.align_combo.setCurrentText(cfg["text_align"] if cfg["text_align"] in {"left", "center", "right"} else "center")
        pos_idx = self.position_combo.findData(cfg["lyrics_position"])
        self.position_combo.setCurrentIndex(pos_idx if pos_idx >= 0 else 0)
        title_idx = self.title_position_combo.findData(cfg["title_position"])
        self.title_position_combo.setCurrentIndex(title_idx if title_idx >= 0 else 0)
        section_idx = self.section_position_combo.findData(cfg["section_position"])
        self.section_position_combo.setCurrentIndex(section_idx if section_idx >= 0 else 0)
        self.font_family_combo.set_font_family(cfg["font_family"])
        self.title_font_combo.set_font_family(cfg["title_font_family"])
        self.section_font_combo.set_font_family(cfg["section_font_family"])
        self.text_color.setText(cfg["text_color"])
        self.title_color.setText(cfg["title_color"])
        self.section_color.setText(cfg["section_color"])
        self.bg_color.setText(cfg["background_color"])

    def _computed_url(self) -> str:
        host = self.host_edit.text().strip() or "127.0.0.1"
        port = int(self.port_spin.value())
        return f"http://{host}:{port}/display"

    def _update_pending_url(self) -> None:
        pending = self._computed_url()
        if self._server_url and pending != self._server_url:
            self.pending_url_label.setText(f"After restart, server URL will be: {pending}")
        else:
            self.pending_url_label.setText("Host/port match the currently running server.")

    def _pick_color(self, line_edit: QLineEdit) -> None:
        initial = QColor(line_edit.text().strip() or "#FFFFFF")
        if not initial.isValid():
            initial = QColor("#FFFFFF")
        color = QColorDialog.getColor(initial, self, "Select color")
        if color.isValid():
            line_edit.setText(color.name().upper())

    def _copy_url(self, line_edit: QLineEdit | None = None) -> None:
        QApplication.clipboard().setText((line_edit or self.url_label).text().strip())
        QMessageBox.information(self, "Copied", "Browser URL copied to clipboard.")

    def set_server_url(self, url: str) -> None:
        self._server_url = url
        self.url_label.setText(url)
        self._update_pending_url()

    def set_secondary_url(self, url: str) -> None:
        self._secondary_url = url
        self.secondary_url_label.setText(url)

    def refresh(self) -> None:
        # keep current form edits; just ensure URL/status labels are accurate
        self._update_pending_url()

    def reload_from_disk(self) -> None:
        self._debounce.stop()
        self._has_pending_changes = False
        self._settings = load_settings()
        self._populate_from_settings(self._settings)
        self.status_label.setText("Reloaded settings from disk.")

    def current_settings(self) -> AppSettings:
        return self._settings

    def _collect_display_values(self) -> dict:
        return {
            "show_title": self.show_title_check.isChecked(),
            "show_section_label": self.show_section_check.isChecked(),
            "target_width_px": int(self.target_width.value()),
            "target_height_px": int(self.target_height.value()),
            "safe_margin_top_pct": int(self.margin_top.value()),
            "safe_margin_right_pct": int(self.margin_right.value()),
            "safe_margin_bottom_pct": int(self.margin_bottom.value()),
            "safe_margin_left_pct": int(self.margin_left.value()),
            "title_font_size_px": int(self.title_size.value()),
            "section_font_size_px": int(self.section_size.value()),
            "lyrics_font_size_px": int(self.lyrics_size.value()),
            "text_align": self.align_combo.currentText() if self.align_combo.currentText() in {"left", "center", "right"} else "center",
            "lyrics_position": self.position_combo.currentData() or "bottom-center",
            "title_position": self.title_position_combo.currentData() or STACK_WITH_LYRICS,
            "section_position": self.section_position_combo.currentData() or STACK_WITH_LYRICS,
            "title_offset_x_pct": int(self.title_offset_x.value()),
            "section_offset_x_pct": int(self.section_offset_x.value()),
            "font_family": self.font_family_combo.font_family() or "Arial, Helvetica, sans-serif",
            "title_font_family": self.title_font_combo.font_family(),
            "section_font_family": self.section_font_combo.font_family(),
            "text_color": self.text_color.text().strip() or "#FFFFFF",
            "title_color": self.title_color.text().strip() or "#F5F5F5",
            "section_color": self.section_color.text().strip() or "#DDDDDD",
            "background_color": self.bg_color.text().strip() or "transparent",
        }

    def _collect_settings(self) -> AppSettings:
        # Start from disk so settings managed elsewhere (window size, default lines
        # per slide, the other display's config) are never overwritten by an auto-save.
        s = load_settings()
        s.server_host = self.host_edit.text().strip() or "127.0.0.1"
        s.server_port = int(self.port_spin.value())
        s.secondary_enabled = self.secondary_enabled_check.isChecked()
        values = self._collect_display_values()
        if self._active_display() == "primary":
            for key, value in values.items():
                setattr(s, key, value)
        else:
            s.secondary_display = DisplaySettings(**values)
        return s

    def save(self) -> None:
        self._debounce.stop()
        self._has_pending_changes = False
        s = self._collect_settings()
        save_settings(s)
        # Reload through normalizer to ensure stored/active values are canonical.
        self._settings = load_settings()
        self._populate_from_settings(self._settings)
        self.settings_saved.emit(self._settings)
        self.status_label.setText("Settings saved. Display changes apply live; host/port requires app restart.")
        QMessageBox.information(self, "Settings saved", "Settings saved to disk. Display style changes already apply live. Host/port changes apply after app restart.")
