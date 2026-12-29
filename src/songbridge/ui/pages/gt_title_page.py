from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from songbridge.config.gt_title_settings import (
    CORE_CONTENT_KEYS,
    GtTitleProfile,
    GtTitleSettings,
    load_gt_title_settings,
    save_gt_title_settings,
)
from songbridge.vmix.gt_title_adapter import GTTitleOutputAdapter
from songbridge.vmix.vmix_api import VmixInput

_CORE_KEY_NAMES = frozenset(key for key, _label in CORE_CONTENT_KEYS)


class GtTitlePage(QWidget):
    """Configuration and live controls for the optional vMix GT Title output."""

    settings_changed = Signal(object)  # GtTitleSettings

    def __init__(
        self,
        adapter: GTTitleOutputAdapter | None = None,
        settings: GtTitleSettings | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._adapter = adapter
        self._settings: GtTitleSettings = settings or load_gt_title_settings()
        self._state_inputs: list[VmixInput] = []
        self._discovered_fields: list[str] = []
        self._loading = False

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(120)
        self._debounce.timeout.connect(self._apply_settings)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(10)

        title = QLabel("vMix GT Titles")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        subtitle = QLabel(
            "Drive your existing vMix GT Title templates through the vMix HTTP API. "
            "Browser Input remains active and receives the same presentation updates."
        )
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        top_row = QHBoxLayout()
        self.enable_check = QCheckBox("Enable GT Title output")
        self.enable_check.setToolTip("Master switch. When off, no vMix API calls are made.")
        top_row.addWidget(self.enable_check)
        self.status_label = QLabel("GT Title output disabled")
        self.status_label.setObjectName("Muted")
        self.status_label.setWordWrap(True)
        top_row.addWidget(self.status_label, 1)
        root.addLayout(top_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 8, 0)
        col.setSpacing(14)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # --- Connection ---------------------------------------------------
        conn = QWidget()
        conn.setObjectName("Card")
        conn_layout = QVBoxLayout(conn)
        conn_head = QLabel("vMix Connection")
        conn_head.setObjectName("PageTitle")
        conn_layout.addWidget(conn_head)
        conn_form = QFormLayout()
        host_row = QHBoxLayout()
        self.host_edit = QLineEdit()
        self.host_edit.setPlaceholderText("127.0.0.1")
        self.host_edit.setFixedWidth(200)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setFixedWidth(90)
        host_row.addWidget(self.host_edit)
        host_row.addWidget(QLabel(":"))
        host_row.addWidget(self.port_spin)
        host_row.addStretch(1)
        conn_form.addRow("vMix API address", host_row)
        discover_row = QHBoxLayout()
        self.discover_btn = QPushButton("Discover Inputs")
        self.discover_btn.clicked.connect(self.discover_inputs)
        discover_row.addWidget(self.discover_btn)
        self.show_all_inputs_check = QCheckBox("Show all input types")
        self.show_all_inputs_check.setToolTip("Include non-GT vMix inputs in the selector.")
        self.show_all_inputs_check.toggled.connect(self._populate_input_selector)
        discover_row.addWidget(self.show_all_inputs_check)
        discover_row.addStretch(1)
        conn_form.addRow("", discover_row)
        conn_layout.addLayout(conn_form)
        col.addWidget(conn)

        # --- Profiles -----------------------------------------------------
        prof = QWidget()
        prof.setObjectName("Card")
        prof_layout = QVBoxLayout(prof)
        prof_head = QLabel("Profiles")
        prof_head.setObjectName("PageTitle")
        prof_layout.addWidget(prof_head)
        prof_row = QHBoxLayout()
        prof_row.addWidget(QLabel("Active profile:"))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(220)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_selected)
        prof_row.addWidget(self.profile_combo)
        self.new_profile_btn = QPushButton("New")
        self.new_profile_btn.clicked.connect(self.new_profile)
        self.duplicate_profile_btn = QPushButton("Duplicate")
        self.duplicate_profile_btn.clicked.connect(self.duplicate_profile)
        self.rename_profile_btn = QPushButton("Rename")
        self.rename_profile_btn.clicked.connect(self.rename_profile)
        self.delete_profile_btn = QPushButton("Delete")
        self.delete_profile_btn.clicked.connect(self.delete_profile)
        for btn in (
            self.new_profile_btn,
            self.duplicate_profile_btn,
            self.rename_profile_btn,
            self.delete_profile_btn,
        ):
            prof_row.addWidget(btn)
        prof_row.addStretch(1)
        prof_layout.addLayout(prof_row)
        prof_note = QLabel("Selecting a profile activates it immediately (no restart).")
        prof_note.setObjectName("Muted")
        prof_layout.addWidget(prof_note)
        col.addWidget(prof)

        # --- Input & field mappings ---------------------------------------
        mapping_card = QWidget()
        mapping_card.setObjectName("Card")
        map_layout = QVBoxLayout(mapping_card)
        map_head = QLabel("GT Title Input & Field Mappings")
        map_head.setObjectName("PageTitle")
        map_layout.addWidget(map_head)

        input_form = QFormLayout()
        self.input_combo = QComboBox()
        self.input_combo.setMinimumWidth(260)
        self.input_combo.currentIndexChanged.connect(self._on_input_selected)
        input_form.addRow("GT Title input", self.input_combo)
        manual_row = QHBoxLayout()
        self.input_key_edit = QLineEdit()
        self.input_key_edit.setPlaceholderText("vMix input key (GUID) or exact title")
        self.input_key_edit.textChanged.connect(self._queue_apply)
        manual_row.addWidget(self.input_key_edit)
        input_form.addRow("Manual key / name", manual_row)
        map_layout.addLayout(input_form)

        self.discovered_label = QLabel("Click 'Discover Inputs' to read editable .Text fields from vMix.")
        self.discovered_label.setObjectName("Muted")
        self.discovered_label.setWordWrap(True)
        map_layout.addWidget(self.discovered_label)

        fields_form = QFormLayout()
        self.mapping_edits: dict[str, QComboBox] = {}
        for key, label in CORE_CONTENT_KEYS:
            combo = QComboBox()
            combo.setEditable(True)
            combo.setMinimumWidth(220)
            combo.currentTextChanged.connect(self._queue_apply)
            fields_form.addRow(f"{label} →", combo)
            self.mapping_edits[key] = combo
        map_layout.addLayout(fields_form)

        custom_head = QHBoxLayout()
        custom_label = QLabel("Custom mappings")
        custom_label.setObjectName("Muted")
        custom_head.addWidget(custom_label)
        custom_head.addStretch(1)
        self.add_custom_btn = QPushButton("Add custom mapping")
        self.add_custom_btn.clicked.connect(self.add_custom_mapping)
        custom_head.addWidget(self.add_custom_btn)
        map_layout.addLayout(custom_head)
        self._custom_rows_layout = QVBoxLayout()
        map_layout.addLayout(self._custom_rows_layout)
        self._custom_rows: list[tuple[str, QLineEdit, QComboBox, QPushButton]] = []
        col.addWidget(mapping_card)

        # --- Overlay & clear behavior -------------------------------------
        behavior = QWidget()
        behavior.setObjectName("Card")
        behavior_layout = QVBoxLayout(behavior)
        behavior_head = QLabel("Overlay & Clear Behavior")
        behavior_head.setObjectName("PageTitle")
        behavior_layout.addWidget(behavior_head)
        behavior_form = QFormLayout()
        overlay_row = QHBoxLayout()
        self.overlay_spin = QSpinBox()
        self.overlay_spin.setRange(1, 8)
        self.overlay_spin.valueChanged.connect(self._queue_apply)
        overlay_row.addWidget(self.overlay_spin)
        overlay_row.addWidget(QLabel("Mix (optional)"))
        self.mix_edit = QLineEdit()
        self.mix_edit.setPlaceholderText("e.g. 0")
        self.mix_edit.setFixedWidth(110)
        self.mix_edit.textChanged.connect(self._queue_apply)
        overlay_row.addWidget(self.mix_edit)
        overlay_row.addStretch(1)
        behavior_form.addRow("Overlay channel", overlay_row)
        self.clear_hides_check = QCheckBox("Clear also hides the vMix overlay")
        self.clear_hides_check.setToolTip(
            "Off: Blank/Clear only blanks mapped text (matches Browser Input). "
            "On: also takes the overlay out."
        )
        self.clear_hides_check.toggled.connect(self._queue_apply)
        behavior_form.addRow("", self.clear_hides_check)
        self.pause_render_check = QCheckBox("Pause render during multi-field updates")
        self.pause_render_check.toggled.connect(self._queue_apply)
        behavior_form.addRow("", self.pause_render_check)
        behavior_layout.addLayout(behavior_form)
        col.addWidget(behavior)

        # --- Live controls ------------------------------------------------
        controls = QWidget()
        controls.setObjectName("Card")
        controls_layout = QVBoxLayout(controls)
        controls_head = QLabel("Live Controls")
        controls_head.setObjectName("PageTitle")
        controls_layout.addWidget(controls_head)
        ctl_row = QHBoxLayout()
        self.send_live_btn = QPushButton("Send Title Live")
        self.update_live_btn = QPushButton("Update Live Title")
        self.show_title_btn = QPushButton("Show Title")
        self.hide_title_btn = QPushButton("Hide Title")
        self.clear_title_btn = QPushButton("Clear Title")
        self.clear_title_btn.setToolTip("Blank mapped title text")
        self.test_sample_btn = QPushButton("Test Sample Text")
        self._title_cleared = False
        for btn in (
            self.send_live_btn,
            self.update_live_btn,
            self.show_title_btn,
            self.hide_title_btn,
            self.clear_title_btn,
            self.test_sample_btn,
        ):
            ctl_row.addWidget(btn)
        ctl_row.addStretch(1)
        controls_layout.addLayout(ctl_row)
        col.addWidget(controls)
        col.addStretch(1)

        self.enable_check.toggled.connect(self._on_enable_toggled)
        self.host_edit.textChanged.connect(self._queue_apply)
        self.port_spin.valueChanged.connect(self._queue_apply)

        self.send_live_btn.clicked.connect(self._control("send_title_live", mark_cleared=False))
        self.update_live_btn.clicked.connect(self._control("update_live_title", mark_cleared=False))
        self.show_title_btn.clicked.connect(self._control("show_title", mark_cleared=False))
        self.hide_title_btn.clicked.connect(self._control("hide_title"))
        self.clear_title_btn.clicked.connect(self._on_clear_or_show)
        self.test_sample_btn.clicked.connect(self._control("test_sample", mark_cleared=False))

        if self._adapter is not None:
            self._adapter.signals.status_changed.connect(self.status_label.setText)
            self._adapter.signals.state_changed.connect(self._on_adapter_state_changed)
            self.status_label.setText(self._adapter.status)

        self._load_settings()
        self._sync_clear_button()

    # ------------------------------------------------------------------ settings I/O

    def refresh(self) -> None:
        if self._adapter is not None:
            self.status_label.setText(self._adapter.status)
        self._sync_clear_button()

    def _load_settings(self) -> None:
        self._loading = True
        try:
            self.enable_check.setChecked(self._settings.enabled)
            self.host_edit.setText(self._settings.vmix_host)
            self.port_spin.setValue(self._settings.vmix_port)
            self._populate_profile_selector()
            profile = self._settings.active_profile()
            if profile is not None:
                self._load_profile(profile)
        finally:
            self._loading = False
        self._refresh_supported_fields()

    def _populate_profile_selector(self) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for profile in self._settings.profiles:
            self.profile_combo.addItem(profile.name, profile.id)
        active = self._settings.active_profile()
        if active is not None:
            idx = self.profile_combo.findData(active.id)
            if idx >= 0:
                self.profile_combo.setCurrentIndex(idx)
        self.profile_combo.blockSignals(False)
        self.delete_profile_btn.setEnabled(len(self._settings.profiles) > 1)

    def _current_profile(self) -> GtTitleProfile | None:
        return self._settings.active_profile()

    def _load_profile(self, profile: GtTitleProfile) -> None:
        self._loading = True
        try:
            self.input_key_edit.setText(profile.input_key)
            self.overlay_spin.setValue(profile.overlay_channel)
            self.mix_edit.setText(profile.mix)
            self.clear_hides_check.setChecked(profile.clear_hides_overlay)
            self.pause_render_check.setChecked(profile.use_pause_render)
            for key, combo in self.mapping_edits.items():
                combo.setEditText(profile.mappings.get(key, ""))
            for _key, key_edit, field_combo, _remove in self._custom_rows:
                key_edit.deleteLater()
                field_combo.deleteLater()
                _remove.deleteLater()
            self._custom_rows.clear()
            for key, field in profile.mappings.items():
                if key not in _CORE_KEY_NAMES:
                    self._add_custom_row(key, field)
            self._select_input_in_combo(profile)
        finally:
            self._loading = False

    def _collect_profile(self, base: GtTitleProfile | None = None) -> GtTitleProfile | None:
        base = base or self._current_profile()
        if base is None:
            return None
        mappings: dict[str, str] = {}
        for key, combo in self.mapping_edits.items():
            value = combo.currentText().strip()
            if value:
                mappings[key] = value
        for key, key_edit, field_combo, _remove in self._custom_rows:
            k = key_edit.text().strip()
            v = field_combo.currentText().strip()
            if k and v:
                mappings[k] = v
        return replace(
            base,
            input_key=self.input_key_edit.text().strip(),
            overlay_channel=int(self.overlay_spin.value()),
            mix=self.mix_edit.text().strip(),
            mappings=mappings,
            clear_hides_overlay=self.clear_hides_check.isChecked(),
            use_pause_render=self.pause_render_check.isChecked(),
        )

    def _update_profile(self, profile: GtTitleProfile) -> None:
        self._settings = replace(
            self._settings,
            profiles=[profile if p.id == profile.id else p for p in self._settings.profiles],
            active_profile_id=profile.id,
        )
        self._apply_settings()

    def _queue_apply(self, *_args: object) -> None:
        if self._loading:
            return
        profile = self._collect_profile()
        if profile is not None:
            self._settings = replace(
                self._settings,
                profiles=[profile if p.id == profile.id else p for p in self._settings.profiles],
            )
        self._refresh_supported_fields()
        self._debounce.start()

    def _apply_settings(self) -> None:
        if self._loading:
            return
        profile = self._collect_profile()
        if profile is not None:
            self._settings = replace(
                self._settings,
                profiles=[profile if p.id == profile.id else p for p in self._settings.profiles],
            )
        self._settings = replace(
            self._settings,
            enabled=self.enable_check.isChecked(),
            vmix_host=self.host_edit.text().strip() or "127.0.0.1",
            vmix_port=int(self.port_spin.value()),
        )
        save_gt_title_settings(self._settings)
        self.settings_changed.emit(self._settings)
        self._refresh_supported_fields()

    def _on_enable_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        self._apply_settings()

    def _on_adapter_state_changed(self) -> None:
        if self._adapter is None:
            return
        # Self-healed input key or external discovery updates.
        remote = self._adapter.settings
        if remote.active_profile_id == (self._settings.active_profile_id):
            local_profile = self._settings.active_profile()
            remote_profile = remote.active_profile()
            if local_profile and remote_profile and local_profile.input_key != remote_profile.input_key:
                self._settings = replace(
                    self._settings,
                    profiles=[
                        replace(p, input_key=remote_profile.input_key, input_number=remote_profile.input_number)
                        if p.id == remote_profile.id else p
                        for p in self._settings.profiles
                    ],
                )
                self.input_key_edit.setText(remote_profile.input_key)
                save_gt_title_settings(self._settings)
        self._sync_clear_button()

    # ------------------------------------------------------------------ discovery

    def discover_inputs(self) -> None:
        if self._adapter is None:
            QMessageBox.information(self, "vMix GT Titles", "No vMix adapter is available.")
            return
        self._apply_settings()
        state = self._adapter.refresh_state()
        if state is None:
            error = self._adapter.last_error or "Could not reach vMix."
            self.status_label.setText(f"Discovery failed: {error}")
            self.discovered_label.setText(f"Discovery failed: {error}")
            return
        self._state_inputs = list(state.inputs)
        self._populate_input_selector()
        gt = state.gt_inputs()
        self.status_label.setText(
            f"vMix {state.version or 'connected'} — found {len(gt)} GT Title input(s)"
        )
        self.discovered_label.setText(
            "Editable .Text fields: "
            + (", ".join(gt[0].text_field_names) if gt else "none — select a GT Title input")
        )
        profile = self._current_profile()
        if profile is not None and profile.input_key:
            inp = state.find_input_by_key(profile.input_key) or state.find_input_by_title(profile.input_title)
            if inp is not None:
                self._discovered_fields = inp.text_field_names
                self._refresh_supported_fields()

    def _populate_input_selector(self) -> None:
        self.input_combo.blockSignals(True)
        selected_key = self.input_key_edit.text().strip()
        self.input_combo.clear()
        self.input_combo.addItem("(Select a GT Title input)", "")
        inputs = self._state_inputs
        if not self.show_all_inputs_check.isChecked():
            inputs = [i for i in inputs if i.is_gt_title]
        for inp in inputs:
            label = f"[{inp.number}] {inp.title}"
            if not inp.is_gt_title:
                label += f" ({inp.type})"
            self.input_combo.addItem(label, inp.key)
        idx = self.input_combo.findData(selected_key)
        self.input_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.input_combo.blockSignals(False)

    def _select_input_in_combo(self, profile: GtTitleProfile) -> None:
        idx = self.input_combo.findData(profile.input_key)
        if idx >= 0:
            self.input_combo.setCurrentIndex(idx)

    def _on_input_selected(self, index: int) -> None:
        if self._loading:
            return
        key = str(self.input_combo.itemData(index) or "")
        if not key:
            return
        inp = next((i for i in self._state_inputs if i.key == key), None)
        if inp is not None:
            self.input_key_edit.setText(inp.key)
            self._discovered_fields = inp.text_field_names
            self.discovered_label.setText(
                f"'{inp.title}' text fields: " + (", ".join(self._discovered_fields) or "none discovered — enter names manually")
            )
            profile = self._current_profile()
            if profile is not None:
                self._update_profile(replace(profile, input_key=inp.key, input_title=inp.title, input_number=inp.number))
            self._refresh_supported_fields()

    def _refresh_supported_fields(self) -> None:
        fields = self._discovered_fields
        for combo in list(self.mapping_edits.values()) + [row[2] for row in self._custom_rows]:
            current = combo.currentText().strip()
            combo.blockSignals(True)
            combo.clear()
            for name in fields:
                combo.addItem(name)
            combo.setEditText(current)
            combo.blockSignals(False)
        if fields:
            mapped = [c.currentText().strip() for c in self.mapping_edits.values() if c.currentText().strip()]
            unknown = sorted({f for f in mapped if f not in fields})
            if unknown:
                self.discovered_label.setText(
                    f"Discovered fields: {', '.join(fields)}. Not found in vMix: {', '.join(unknown)} "
                    "(manual entry still allowed)."
                )

    # ------------------------------------------------------------------ profiles CRUD

    def _on_profile_selected(self, index: int) -> None:
        if self._loading:
            return
        profile_id = str(self.profile_combo.itemData(index) or "")
        profiles = self._settings.profiles
        current = self._collect_profile()
        if current is not None:
            profiles = [current if p.id == current.id else p for p in profiles]
        self._settings = replace(self._settings, profiles=profiles, active_profile_id=profile_id or None)
        active = self._settings.active_profile()
        if active is not None:
            self._load_profile(active)
        self._apply_settings()

    def new_profile(self) -> None:
        name, ok = QInputDialog.getText(self, "New GT Title Profile", "Profile name:", text="New GT Title")
        if not ok or not name.strip():
            return
        profile = GtTitleProfile(name=name.strip())
        self._settings = replace(
            self._settings,
            profiles=[*self._settings.profiles, profile],
            active_profile_id=profile.id,
        )
        self._populate_profile_selector()
        self._load_profile(profile)
        self._apply_settings()

    def duplicate_profile(self) -> None:
        base = self._collect_profile()
        if base is None:
            return
        clone = replace(base, id=GtTitleProfile().id, name=f"{base.name} (copy)")
        self._settings = replace(
            self._settings,
            profiles=[*self._settings.profiles, clone],
            active_profile_id=clone.id,
        )
        self._populate_profile_selector()
        self._load_profile(clone)
        self._apply_settings()

    def rename_profile(self) -> None:
        base = self._current_profile()
        if base is None:
            return
        name, ok = QInputDialog.getText(self, "Rename GT Title Profile", "Profile name:", text=base.name)
        if not ok or not name.strip():
            return
        self._update_profile(replace(base, name=name.strip()))
        self._populate_profile_selector()

    def delete_profile(self) -> None:
        base = self._current_profile()
        if base is None or len(self._settings.profiles) <= 1:
            return
        answer = QMessageBox.question(
            self, "Delete GT Title Profile", f"Delete profile '{base.name}'?"
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        remaining = [p for p in self._settings.profiles if p.id != base.id]
        self._settings = replace(
            self._settings,
            profiles=remaining,
            active_profile_id=remaining[0].id if remaining else None,
        )
        self._populate_profile_selector()
        if remaining:
            self._load_profile(remaining[0])
        self._apply_settings()

    # ------------------------------------------------------------------ custom mappings

    def _add_custom_row(self, key: str = "", field: str = "") -> None:
        key_edit = QLineEdit(key)
        key_edit.setPlaceholderText("payload key")
        key_edit.setFixedWidth(150)
        key_edit.textChanged.connect(self._queue_apply)
        field_combo = QComboBox()
        field_combo.setEditable(True)
        field_combo.setMinimumWidth(200)
        field_combo.setEditText(field)
        field_combo.currentTextChanged.connect(self._queue_apply)
        remove_btn = QPushButton("Remove")
        row = QHBoxLayout()
        row.addWidget(key_edit)
        row.addWidget(field_combo)
        row.addWidget(remove_btn)
        row.addStretch(1)

        def _remove() -> None:
            self._custom_rows = [r for r in self._custom_rows if r[1] is not key_edit]
            key_edit.deleteLater()
            field_combo.deleteLater()
            remove_btn.deleteLater()
            self._queue_apply()

        remove_btn.clicked.connect(_remove)
        self._custom_rows_layout.addLayout(row)
        self._custom_rows.append((key, key_edit, field_combo, remove_btn))

    def add_custom_mapping(self) -> None:
        self._add_custom_row()
        self._queue_apply()

    # ------------------------------------------------------------------ controls

    def _sync_clear_button(self) -> None:
        if self._title_cleared:
            self.clear_title_btn.setText("Show Title")
            self.clear_title_btn.setToolTip("Resend the current title and show it again")
        else:
            self.clear_title_btn.setText("Clear Title")
            self.clear_title_btn.setToolTip("Blank mapped title text")

    def _on_clear_or_show(self) -> None:
        if self._adapter is None:
            return
        self._apply_settings()
        if self._title_cleared:
            self._adapter.send_title_live()
            self._title_cleared = False
        else:
            self._adapter.clear_title()
            self._title_cleared = True
        self._sync_clear_button()

    def _control(self, method_name: str, mark_cleared: bool | None = None):
        def _run(_checked: bool = False) -> None:
            if self._adapter is None:
                return
            self._apply_settings()
            getattr(self._adapter, method_name)()
            if mark_cleared is not None:
                self._title_cleared = mark_cleared
                self._sync_clear_button()

        return _run
