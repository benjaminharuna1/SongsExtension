from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from songbridge.config.settings import load_settings
from songbridge.ui.pages.settings_page import SettingsPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def _settle(page: SettingsPage) -> None:
    QTest.qWait(page._debounce.interval() + 60)


def test_secondary_enable_gates_settings_and_blank_preview(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: target)
    page = SettingsPage(server_url="http://127.0.0.1:8765/display", secondary_url="http://127.0.0.1:8765/display/secondary")
    page.show()
    qapp.processEvents()
    assert page.secondary_url_label.text() == "http://127.0.0.1:8765/display/secondary"

    # Default: secondary enabled, selecting it activates the same editable controls.
    assert page.secondary_enabled_check.isChecked() is True
    page.display_selector.setCurrentIndex(page.display_selector.findData("secondary"))
    assert page.preview.display() == "secondary"
    assert page.preview._view._display == "secondary"
    assert page.lyrics_size.isEnabled() is True
    assert page.copy_primary_btn.isEnabled() is True
    assert page.secondary_notice.isHidden()

    page.lyrics_size.setValue(44)
    page.target_width.setValue(1080)
    page.target_height.setValue(1920)
    page.text_color.setText("#00FF00")
    _settle(page)
    saved = load_settings(target)
    assert saved.secondary_display.lyrics_font_size_px == 44
    assert saved.secondary_display.target_width_px == 1080
    assert saved.secondary_display.text_color == "#00FF00"
    assert saved.lyrics_font_size_px == 64  # primary untouched
    assert saved.target_width_px == 1920
    assert page.preview.state()["blanked"] == {"primary": False, "secondary": False}

    # Disabling secondary deactivates all secondary fields and blanks its preview.
    page.secondary_enabled_check.setChecked(False)
    _settle(page)
    assert page.lyrics_size.isEnabled() is False
    assert page.target_width.isEnabled() is False
    assert page.copy_primary_btn.isEnabled() is False
    assert page.secondary_notice.isVisible()
    assert page.preview.state()["blanked"]["secondary"] is True
    assert page.preview.state()["secondary_enabled"] is False
    assert load_settings(target).secondary_enabled is False

    # Re-enabling secondary restores the same customized values.
    page.secondary_enabled_check.setChecked(True)
    _settle(page)
    assert page.lyrics_size.isEnabled() is True
    assert page.lyrics_size.value() == 44
    assert page.secondary_notice.isHidden()
    assert page.preview.state()["blanked"]["secondary"] is False


def test_switching_displays_keeps_configs_independent(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: target)
    page = SettingsPage(server_url="http://127.0.0.1:8765/display", secondary_url="http://127.0.0.1:8765/display/secondary")

    page.lyrics_size.setValue(80)
    page.position_combo.setCurrentIndex(page.position_combo.findData("top-left"))
    page.display_selector.setCurrentIndex(page.display_selector.findData("secondary"))
    assert page.lyrics_size.value() == 64
    assert page.position_combo.currentData() == "bottom-center"

    page.lyrics_size.setValue(36)
    page.position_combo.setCurrentIndex(page.position_combo.findData("center-right"))
    _settle(page)
    saved = load_settings(target)
    assert saved.lyrics_font_size_px == 80
    assert saved.lyrics_position == "top-left"
    assert saved.secondary_display.lyrics_font_size_px == 36
    assert saved.secondary_display.lyrics_position == "center-right"

    page.display_selector.setCurrentIndex(page.display_selector.findData("primary"))
    assert page.lyrics_size.value() == 80
    assert page.position_combo.currentData() == "top-left"


def test_copy_primary_and_reset_display_presets(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: target)
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: None)
    page = SettingsPage(server_url="http://127.0.0.1:8765/display", secondary_url="http://127.0.0.1:8765/display/secondary")
    page.show()
    qapp.processEvents()

    page.lyrics_size.setValue(96)
    page.text_color.setText("#112233")
    page.copy_primary_btn.click()
    assert page._active_display() == "secondary"
    assert page.lyrics_size.value() == 96
    assert page.text_color.text() == "#112233"
    saved = load_settings(target)
    assert saved.secondary_display.lyrics_font_size_px == 96
    assert saved.secondary_display.text_color == "#112233"

    page.reset_display_btn.click()
    assert page.lyrics_size.value() == 64
    assert load_settings(target).secondary_display.lyrics_font_size_px == 64
    assert load_settings(target).lyrics_font_size_px == 96

    page.display_selector.setCurrentIndex(page.display_selector.findData("primary"))
    page.reset_display_btn.click()
    assert load_settings(target).lyrics_font_size_px == 64


def test_debounced_autosave_batches_rapid_edits(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    target = tmp_path / "settings.json"
    monkeypatch.setattr("songbridge.config.settings.settings_path", lambda: target)
    page = SettingsPage(server_url="http://127.0.0.1:8765/display")
    changes = []
    page.settings_changed.connect(changes.append)

    for size in range(70, 85):
        page.lyrics_size.setValue(size)
    assert page.preview.state()["config"]["lyrics_font_size_px"] == 84
    assert changes == []
    _settle(page)
    assert len(changes) == 1
    assert load_settings(target).lyrics_font_size_px == 84
