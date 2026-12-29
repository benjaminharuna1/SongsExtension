from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

import pytest
from PySide6.QtWidgets import QApplication

import songbridge.ui.pages.gt_title_page as page_module
from songbridge.config.gt_title_settings import GtTitleProfile, GtTitleSettings, load_gt_title_settings
from songbridge.ui.pages.gt_title_page import GtTitlePage
from songbridge.vmix.gt_title_adapter import GtTitleAdapterSignals
from songbridge.vmix.vmix_api import parse_state_xml

STATE_XML = """<vmix>
  <inputs>
    <input key="key-1" number="3" type="GT" title="Main Lyrics.gtzip">
      <text index="0" name="SongTitle.Text"></text>
      <text index="1" name="Lyrics.Text"></text>
      <text index="2" name="Verse.Text"></text>
    </input>
    <input key="key-2" number="4" type="Video" title="Camera.mp4"></input>
  </inputs>
  <overlays><overlay number="1"></overlay></overlays>
</vmix>
"""


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


class StubAdapter:
    def __init__(self, settings: GtTitleSettings) -> None:
        self.signals = GtTitleAdapterSignals()
        self.settings = settings
        self.status = "GT Title output disabled"
        self.last_error = ""
        self.calls: list[str] = []
        self.state = parse_state_xml(STATE_XML)

    def refresh_state(self):
        return self.state

    def send_title_live(self):
        self.calls.append("send_title_live")

    def update_live_title(self):
        self.calls.append("update_live_title")

    def show_title(self):
        self.calls.append("show_title")

    def hide_title(self):
        self.calls.append("hide_title")

    def clear_title(self):
        self.calls.append("clear_title")

    def test_sample(self):
        self.calls.append("test_sample")


@pytest.fixture()
def gt_env(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    saved: list[GtTitleSettings] = []
    path = tmp_path / "gt_title_profiles.json"
    monkeypatch.setattr(page_module, "save_gt_title_settings", lambda s: (saved.append(s), path.write_text("{}", encoding="utf-8")))
    monkeypatch.setattr(page_module, "load_gt_title_settings", lambda: load_gt_title_settings(path))

    profile = GtTitleProfile(name="Main", input_key="key-1", input_title="Main Lyrics.gtzip", input_number=3)
    settings = GtTitleSettings(profiles=[profile], active_profile_id=profile.id)
    adapter = StubAdapter(settings)
    page = GtTitlePage(adapter=adapter, settings=settings)
    emitted: list[GtTitleSettings] = []
    page.settings_changed.connect(emitted.append)
    return page, adapter, emitted, saved


def test_enable_toggle_persists_and_emits(gt_env):
    page, _adapter, emitted, saved = gt_env
    assert page.enable_check.isChecked() is False
    page.enable_check.setChecked(True)
    assert saved[-1].enabled is True
    assert emitted[-1].enabled is True


def test_discover_populates_gt_inputs_and_fields(gt_env):
    page, _adapter, _emitted, _saved = gt_env
    page.discover_inputs()
    assert page.input_combo.count() == 2  # placeholder + 1 GT input
    assert "Main Lyrics.gtzip" in page.input_combo.itemText(1)
    for combo in page.mapping_edits.values():
        assert combo.findText("Lyrics.Text") >= 0
    page.show_all_inputs_check.setChecked(True)
    assert page.input_combo.count() == 3  # + Video input


def test_selecting_input_updates_profile_key_and_mapping(gt_env):
    page, _adapter, emitted, saved = gt_env
    page.discover_inputs()
    page.input_combo.setCurrentIndex(1)
    assert page.input_key_edit.text() == "key-1"
    page.mapping_edits["text"].setEditText("Lyrics.Text")
    page.mapping_edits["title"].setEditText("SongTitle.Text")
    page.overlay_spin.setValue(4)
    page.clear_hides_check.setChecked(True)
    page._apply_settings()
    latest = saved[-1].active_profile()
    assert latest.input_key == "key-1"
    assert latest.input_title == "Main Lyrics.gtzip"
    assert latest.mappings == {"text": "Lyrics.Text", "title": "SongTitle.Text"}
    assert latest.overlay_channel == 4
    assert latest.clear_hides_overlay is True
    assert emitted[-1].active_profile().mappings == latest.mappings


def test_profile_crud_and_activation(gt_env, monkeypatch: pytest.MonkeyPatch):
    page, _adapter, emitted, saved = gt_env
    monkeypatch.setattr(page_module.QInputDialog, "getText", lambda *a, **kw: ("Lower Third", True))
    page.new_profile()
    assert page.profile_combo.count() == 2
    assert saved[-1].active_profile().name == "Lower Third"
    assert saved[-1].active_profile_id == saved[-1].profiles[1].id
    assert emitted[-1].active_profile().name == "Lower Third"

    # Switching back to the first profile activates it immediately.
    page.profile_combo.setCurrentIndex(0)
    assert saved[-1].active_profile().name == "Main"

    page.duplicate_profile()
    assert page.profile_combo.count() == 3
    assert saved[-1].active_profile().name == "Main (copy)"


def test_custom_mapping_row_persists(gt_env):
    page, _adapter, _emitted, saved = gt_env
    page.add_custom_mapping()
    key_edit, field_combo, _remove = page._custom_rows[-1][1:]
    key_edit.setText("author")
    field_combo.setEditText("Author.Text")
    page._apply_settings()
    assert saved[-1].active_profile().mappings["author"] == "Author.Text"


def test_live_control_buttons_invoke_adapter(gt_env):
    page, adapter, _emitted, _saved = gt_env
    page.send_live_btn.click()
    page.update_live_btn.click()
    page.show_title_btn.click()
    page.hide_title_btn.click()
    page.clear_title_btn.click()
    page.test_sample_btn.click()
    assert adapter.calls == [
        "send_title_live",
        "update_live_title",
        "show_title",
        "hide_title",
        "clear_title",
        "test_sample",
    ]
