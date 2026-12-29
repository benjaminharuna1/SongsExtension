from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

import songbridge.ui.pages.import_page as import_page_module
from songbridge.ui.pages.import_page import ImportPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


def test_import_page_tabs_and_toggle(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(import_page_module, "discover_easyworship_installations", lambda: [])

    page = ImportPage(tmp_path / "songs.db")

    assert page.tabs.count() == 2
    assert page.tabs.tabText(0) == "Song List"
    assert page.tabs.tabText(1) == "Import Log"
    assert page.tabs.currentIndex() == 0
    assert page.toggle_view_btn.text() == "Show Log"

    page.toggle_view()
    assert page.tabs.currentIndex() == 1
    assert page.toggle_view_btn.text() == "Show Song List"

    page.tabs.setCurrentIndex(0)
    assert page.toggle_view_btn.text() == "Show Log"

    page.toggle_view()
    assert page.tabs.currentIndex() == 1
