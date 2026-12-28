from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import songbridge.config.settings as cfg
import songbridge.ui.main_window as mw_module
from songbridge.db.migrations import migrate
from songbridge.server.lyrics_server import LyricsServer
from songbridge.services.category_service import CategoryService
from songbridge.services.song_service import SongService
from songbridge.ui.dialogs.add_songs_dialog import AddSongsDialog
from songbridge.ui.pages.presentation_page import PresentationPage
from songbridge.ui.pip_window import PipWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


@pytest.fixture
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "settings.json"
    monkeypatch.setattr(cfg, "settings_path", lambda: target)
    return target


def _seed_presentation(db_path: Path) -> tuple[PresentationPage, SongService, int, int]:
    migrate(db_path)
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    first = songs.create_song(
        {"title": "First Song", "author": "A"},
        [
            {"section_type": "verse", "section_label": "Verse 1", "content": "One\nTwo"},
            {"section_type": "chorus", "section_label": "Chorus", "content": "Three\nFour"},
        ],
    )
    second = songs.create_song(
        {"title": "Second Song"},
        [{"section_type": "bridge", "section_label": "Bridge", "content": "Five\nSix"}],
    )
    page = PresentationPage(songs, cats)
    page.add_songs_to_schedule([first, second])
    return page, songs, first, second


def test_pip_window_mirrors_and_drives_presentation(qapp, tmp_path: Path, isolated_settings: Path):
    page, _songs, _first, _second = _seed_presentation(tmp_path / "songs.db")
    published = []
    cleared = []
    page.live_state_changed.connect(published.append)
    page.live_cleared.connect(lambda: cleared.append(True))

    pip = PipWindow(page, settings=cfg.load_settings(isolated_settings))
    pip.show()
    pad = "\u00a0" * 4
    assert pip.schedule_list.count() == 2
    assert [pip.slide_list.item(i).text() for i in range(pip.slide_list.count())] == [
        "Verse 1",
        f"{pad}One\n{pad}Two",
        "Chorus",
        f"{pad}Three\n{pad}Four",
    ]  # default lines_per_slide=0 -> one indented slide per section
    assert pip.counter_label.text() == "1/2"
    assert pip.schedule_list.currentRow() == 0
    assert pip.slide_list.currentRow() == 1
    assert pip.prev_btn.isEnabled() is False
    assert pip.next_btn.isEnabled() is True

    pip.next_btn.click()
    assert page.control_state()["slide_row"] == 1
    assert published[-1]["section"] == "Chorus"
    assert pip.counter_label.text() == "2/2"
    assert pip.next_btn.isEnabled() is False

    pip.prev_btn.click()
    assert page.control_state()["slide_row"] == 0
    assert published[-1]["section"] == "Verse 1"

    # Selecting from the floating lists drives the main page.
    pip.schedule_list.setCurrentRow(1)
    assert page.control_state()["song_title"] == "Second Song"
    assert published[-1]["title"] == "Second Song"
    assert [pip.slide_list.item(i).text() for i in range(pip.slide_list.count())] == [
        "Bridge",
        f"{pad}Five\n{pad}Six",
    ]
    assert pip.slide_list.currentRow() == 1

    # Independent blank controls mirror the main page.
    pip.secondary_blank_btn.setChecked(True)
    assert page.control_state()["blanked"] == {"primary": False, "secondary": True}
    assert pip.primary_blank_btn.text() == "Primary: Blank"
    assert pip.secondary_blank_btn.text() == "Secondary: Unblank"
    pip.primary_blank_btn.setChecked(True)
    assert page.control_state()["blanked"] == {"primary": True, "secondary": True}

    pip.black_btn.click()
    assert cleared == [True]
    assert page.preview.state()["text"] == ""

    # Main page changes propagate back into PiP.
    page.set_blanked("secondary", False)
    assert pip.secondary_blank_btn.isChecked() is False
    page.select_slide_row(0)
    assert pip.slide_list.currentRow() == 1

    pip.shutdown()


def test_pip_slide_list_groups_split_slides_and_skips_headers(qapp, tmp_path: Path, isolated_settings: Path):
    migrate(tmp_path / "songs.db")
    songs = SongService(tmp_path / "songs.db")
    cats = CategoryService(tmp_path / "songs.db")
    sid = songs.create_song(
        {"title": "Split Song"},
        [
            {"section_type": "verse", "section_label": "Verse 1", "content": "L1\nL2\nL3\nL4"},
            {"section_type": "chorus", "section_label": "Chorus", "content": "C1\nC2"},
        ],
    )
    page = PresentationPage(songs, cats, settings=cfg.AppSettings(default_lines_per_slide=2))
    page.add_song_to_schedule(sid)
    pip = PipWindow(page, settings=cfg.load_settings(isolated_settings))
    pip.show()
    QTest.qWait(20)
    pad = "\u00a0" * 4

    assert [pip.slide_list.item(i).text() for i in range(pip.slide_list.count())] == [
        "Verse 1",
        f"{pad}L1\n{pad}L2",
        f"\n{pad}L3\n{pad}L4",
        "Chorus",
        f"{pad}C1\n{pad}C2",
    ]
    assert pip.slide_list.item(0).flags() == Qt.ItemFlag.NoItemFlags
    rect = pip.slide_list.visualItemRect(pip.slide_list.item(0))
    QTest.mouseClick(pip.slide_list.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert page.control_state()["slide_row"] == 0
    QTest.keyClick(pip.slide_list, Qt.Key_Down)
    assert page.control_state()["slide_row"] == 1
    assert page.current_payload()["section"] == "Verse 1"
    assert page.current_payload()["text"] == "L3\nL4"

    # Clicking an indented PiP row selects the matching slide on the main page.
    rect = pip.slide_list.visualItemRect(pip.slide_list.item(4))
    QTest.mouseClick(pip.slide_list.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert page.control_state()["slide_row"] == 2
    assert pip.counter_label.text() == "3/3"

    # Labels-only mode mirrors the main page view mode.
    page.set_slide_view_mode("labels")
    assert [pip.slide_list.item(i).text() for i in range(pip.slide_list.count())] == [
        "Verse 1",
        f"{pad}Slide 1",
        f"\n{pad}Slide 2",
        "Chorus",
        f"{pad}Slide 3",
    ]
    pip.shutdown()


def test_pip_add_songs_button_adds_to_schedule(qapp, tmp_path: Path, isolated_settings: Path, monkeypatch):
    page, songs, first, second = _seed_presentation(tmp_path / "songs.db")
    third = songs.create_song({"title": "Third Song"}, [{"section_type": "chorus", "section_label": "Chorus", "content": "Seven\nEight"}])
    pip = PipWindow(page, settings=cfg.load_settings(isolated_settings))
    pip.show()
    assert page.control_state()["schedule_row"] == 0
    assert len(page.control_state()["schedule"]) == 2

    seen = {}

    def _fake_exec(self):
        seen["parent"] = self.parent()
        seen["title"] = self.windowTitle()
        self.list_widget.item(2).setSelected(True)  # "Third Song"
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(AddSongsDialog, "exec", _fake_exec)
    pip.add_songs_btn.click()

    assert seen["parent"] is pip
    assert seen["title"] == "Add Songs to Schedule"
    assert [e["song_id"] for e in page.control_state()["schedule"]] == [first, second, third]
    assert pip.schedule_list.count() == 3
    assert pip.slide_list.isVisible() is True
    assert pip.schedule_list.isVisible() is False
    pip.shutdown()


def test_pip_accordion_switches_and_keeps_active_song_selected(qapp, tmp_path: Path, isolated_settings: Path):
    db = tmp_path / "songs.db"
    migrate(db)
    songs = SongService(db)
    cats = CategoryService(db)
    first = songs.create_song(
        {"title": "First Song"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": "One\nTwo"}],
    )
    second = songs.create_song(
        {"title": "Second Song"},
        [{"section_type": "bridge", "section_label": "Bridge", "content": "Five\nSix\nSeven\nEight"}],
    )
    page = PresentationPage(songs, cats, settings=cfg.AppSettings(default_lines_per_slide=2))
    page.add_songs_to_schedule([first, second])
    pip = PipWindow(page, settings=cfg.load_settings(isolated_settings))
    pip.show()
    pad = "\u00a0" * 4

    # Default: slides open, schedule collapsed.
    assert pip.slide_list.isVisible() is True
    assert pip.schedule_list.isVisible() is False

    # Opening the schedule collapses slides and highlights the active song.
    pip.schedule_toggle.click()
    assert pip.schedule_list.isVisible() is True
    assert pip.slide_list.isVisible() is False
    assert pip.schedule_list.currentRow() == 0
    assert page.control_state()["schedule"][pip.schedule_list.currentRow()]["song_id"] == first

    # Selecting another song collapses schedule and opens that song's slides.
    pip.schedule_list.setCurrentRow(1)
    assert pip.schedule_list.isVisible() is False
    assert pip.slide_list.isVisible() is True
    assert page.control_state()["song_title"] == "Second Song"
    assert [pip.slide_list.item(i).text() for i in range(pip.slide_list.count())] == [
        "Bridge",
        f"{pad}Five\n{pad}Six",
        f"\n{pad}Seven\n{pad}Eight",
    ]

    # Returning to the schedule keeps the active song selected for quick switching.
    pip.schedule_toggle.click()
    assert pip.schedule_list.isVisible() is True
    assert pip.slide_list.isVisible() is False
    assert pip.schedule_list.currentRow() == 1
    assert page.control_state()["schedule"][pip.schedule_list.currentRow()]["song_id"] == second

    # Prev/Next from the schedule panel also switches to slides.
    pip.next_btn.click()
    assert pip.slide_list.isVisible() is True
    assert pip.schedule_list.isVisible() is False
    assert pip.counter_label.text() == "2/2"
    pip.shutdown()


def test_pip_add_songs_cancel_keeps_schedule_open(qapp, tmp_path: Path, isolated_settings: Path, monkeypatch):
    page, _songs, _first, _second = _seed_presentation(tmp_path / "songs.db")
    pip = PipWindow(page, settings=cfg.load_settings(isolated_settings))
    pip.show()
    pip.schedule_toggle.click()
    assert pip.schedule_list.isVisible() is True

    monkeypatch.setattr(AddSongsDialog, "exec", lambda self: QDialog.DialogCode.Rejected)
    pip.add_songs_btn.click()
    assert pip.schedule_list.isVisible() is True
    assert pip.slide_list.isVisible() is False
    pip.shutdown()


def test_pip_window_compact_opacity_and_persistence(qapp, tmp_path: Path, isolated_settings: Path):
    page, _songs, _first, _second = _seed_presentation(tmp_path / "songs.db")
    pip = PipWindow(page, settings=cfg.load_settings(isolated_settings))
    pip.show()

    pip.set_compact(True)
    assert pip.body.isVisible() is False
    assert pip.compact_btn.text() == "Expand"
    assert cfg.load_settings(isolated_settings).pip_compact is True

    pip.set_compact(False)
    assert pip.body.isVisible() is True
    pip.set_schedule_expanded(True)
    assert pip.schedule_list.isVisible() is True
    assert pip.slide_list.isVisible() is False
    pip.set_slide_expanded(True)
    assert pip.slide_list.isVisible() is True
    assert pip.schedule_list.isVisible() is False
    pip.set_opacity(70)
    assert pip.windowOpacity() == pytest.approx(0.7, abs=0.01)  # Qt quantizes opacity to 8 bits

    closed = []
    pip.closed.connect(lambda: closed.append(True))
    pip.close_pip()
    assert closed == [True]
    assert cfg.load_settings(isolated_settings).pip_open is False
    assert cfg.load_settings(isolated_settings).pip_opacity == 70
    assert cfg.load_settings(isolated_settings).pip_schedule_expanded is False

    # Reopening restores persisted preferences and sets pip_open again.
    reopened = PipWindow(page, settings=cfg.load_settings(isolated_settings))
    reopened.show_pip()
    assert reopened.body.isVisible() is True
    assert reopened.slide_list.isVisible() is True
    assert reopened.schedule_list.isVisible() is False
    assert reopened.opacity_spin.value() == 70
    assert cfg.load_settings(isolated_settings).pip_open is True

    # Application exit hides the companion without clearing the restore flag.
    reopened.shutdown()
    assert cfg.load_settings(isolated_settings).pip_open is True


def test_main_window_pip_toggle_restore_and_shutdown(
    qapp, tmp_path: Path, isolated_settings: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(mw_module, "load_settings", cfg.load_settings)
    monkeypatch.setattr(mw_module, "save_settings", cfg.save_settings)
    monkeypatch.setattr(LyricsServer, "start", lambda self: None)
    monkeypatch.setattr(LyricsServer, "url", property(lambda self: "http://127.0.0.1:8765/display"))

    # Start with PiP open to verify startup restore.
    s = cfg.load_settings(isolated_settings)
    s.pip_open = True
    s.pip_opacity = 85
    cfg.save_settings(s, isolated_settings)

    win = mw_module.MainWindow(db_path=tmp_path / "songbridge.db")
    assert win.pip_window.isVisible() is True
    assert win.pip_toggle_btn.isChecked() is True
    assert win.pip_window.opacity_spin.value() == 85

    win.pip_toggle_btn.click()  # hide
    assert win.pip_window.isVisible() is False
    assert cfg.load_settings(isolated_settings).pip_open is False
    win.pip_toggle_btn.click()  # show
    assert win.pip_window.isVisible() is True
    assert cfg.load_settings(isolated_settings).pip_open is True

    # Closing the floating window via its own X unchecks the header toggle.
    win.pip_window.close_pip()
    assert win.pip_toggle_btn.isChecked() is False
    win.pip_toggle_btn.click()
    assert win.pip_window.isVisible() is True

    # Exiting the app must keep pip_open so the floating window returns next launch.
    win.close()
    assert cfg.load_settings(isolated_settings).pip_open is True
