from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing --no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

import pytest
from PySide6.QtWidgets import QApplication

import songbridge.config.settings as cfg
import songbridge.ui.main_window as mw_module
from songbridge.config.gt_title_settings import GtTitleProfile, GtTitleSettings
from songbridge.db.migrations import migrate
from songbridge.server.lyrics_server import LyricsServer
from songbridge.services.category_service import CategoryService
from songbridge.services.song_service import SongService
from songbridge.vmix.vmix_api import VmixConnectionError, parse_state_xml

STATE_XML = """<vmix>
  <inputs>
    <input key="guid-1" number="1" type="GT" title="Worship Lyrics.gtzip">
      <text index="0" name="SongTitle.Text"></text>
      <text index="1" name="Lyrics.Text"></text>
      <text index="2" name="Verse.Text"></text>
    </input>
  </inputs>
  <overlays><overlay number="1"></overlay></overlays>
</vmix>
"""

PAYLOAD = {
    "title": "Amazing Grace",
    "author": "John Newton",
    "section": "Verse 1",
    "section_type": "verse",
    "text": "Line 1\r\nLine 2",
    "index": 0,
    "total": 2,
}


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    return app or QApplication([])


class FakeVmix:
    def __init__(self, raise_on_text: bool = False) -> None:
        self.raise_on_text = raise_on_text
        self.calls: list[str] = []
        self.fields: dict[str, str] = {}
        self.overlay_in_count = 0

    def get_state(self):
        self.calls.append("get_state")
        return parse_state_xml(STATE_XML)

    def set_text(self, *args):
        self.calls.append("set_text")
        if self.raise_on_text:
            raise VmixConnectionError("vMix offline")

    def set_text_batch(self, input_key: str, values: dict[str, str], pause_render: bool = False) -> None:
        self.calls.append("set_text_batch")
        if self.raise_on_text:
            raise VmixConnectionError("vMix offline")
        self.fields.update(values)

    def overlay_in(self, *args, **kwargs):
        self.calls.append("overlay_in")
        self.overlay_in_count += 1

    def overlay_out(self, *args, **kwargs):
        self.calls.append("overlay_out")

    def overlay_off(self, *args, **kwargs):
        self.calls.append("overlay_off")


@pytest.fixture()
def win_env(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cfg, "settings_path", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(mw_module, "load_settings", cfg.load_settings)
    monkeypatch.setattr(mw_module, "save_settings", cfg.save_settings)
    monkeypatch.setattr(mw_module, "load_gt_title_settings", lambda: GtTitleSettings(enabled=False))
    monkeypatch.setattr(LyricsServer, "start", lambda self: None)
    monkeypatch.setattr(LyricsServer, "url", property(lambda self: "http://127.0.0.1:8765/display"))
    monkeypatch.setattr(LyricsServer, "secondary_url", property(lambda self: "http://127.0.0.1:8765/display/secondary"))
    published: list[dict] = []
    cleared: list[bool] = []
    monkeypatch.setattr(LyricsServer, "publish", lambda self, payload: published.append(payload))
    monkeypatch.setattr(LyricsServer, "clear", lambda self: cleared.append(True))

    win = mw_module.MainWindow(db_path=tmp_path / "songbridge.db")
    win.gt_title_adapter.stop()  # clean worker for deterministic fake injection
    fake = FakeVmix()
    win.gt_title_adapter._client = fake
    win.gt_title_adapter.start()
    published.clear()
    cleared.clear()
    yield win, fake, published, cleared
    win.close()


def test_main_window_wires_both_outputs_to_identical_presentation_events(win_env):
    win, fake, published, cleared = win_env
    profile = GtTitleProfile(
        name="Worship",
        input_key="guid-1",
        input_title="Worship Lyrics.gtzip",
        overlay_channel=1,
        mappings={"text": "Lyrics.Text", "title": "SongTitle.Text", "section": "Verse.Text"},
    )
    settings = GtTitleSettings(enabled=True, active_profile_id=profile.id, profiles=[profile])
    win.gt_title_adapter.configure(settings, current_payload=PAYLOAD)
    assert win.gt_title_adapter.wait_for_idle(4.0)

    win.presentation_page.live_state_changed.emit(dict(PAYLOAD))
    assert win.gt_title_adapter.wait_for_idle(4.0)
    assert published[-1] == PAYLOAD
    assert fake.fields == {
        "Lyrics.Text": "Line 1\r\nLine 2",
        "SongTitle.Text": "Amazing Grace",
        "Verse.Text": "Verse 1",
    }
    assert fake.overlay_in_count == 1

    next_payload = {**PAYLOAD, "text": "Line 3", "section": "Verse 2"}
    win.presentation_page.live_state_changed.emit(next_payload)
    assert win.gt_title_adapter.wait_for_idle(4.0)
    assert published[-1] == next_payload
    assert fake.fields["Lyrics.Text"] == "Line 3"
    assert fake.fields["Verse.Text"] == "Verse 2"
    assert fake.overlay_in_count == 1  # no overlay re-toggle on slide change

    win.presentation_page.live_cleared.emit()
    assert win.gt_title_adapter.wait_for_idle(4.0)
    assert cleared == [True]
    assert fake.fields["Lyrics.Text"] == ""
    assert fake.overlay_in_count == 1


def test_gt_title_disabled_leaves_browser_output_fully_functional(win_env):
    win, fake, published, _cleared = win_env
    win.presentation_page.live_state_changed.emit(dict(PAYLOAD))
    assert win.gt_title_adapter.wait_for_idle(4.0)
    assert published[-1] == PAYLOAD
    assert fake.calls == []
    assert "disabled" in win.gt_status_label.text().lower()


def test_gt_title_api_failure_never_breaks_browser_output(win_env):
    win, fake, published, _cleared = win_env
    fake.raise_on_text = True
    profile = GtTitleProfile(
        name="Worship",
        input_key="guid-1",
        input_title="Worship Lyrics.gtzip",
        mappings={"text": "Lyrics.Text", "title": "SongTitle.Text"},
    )
    win.gt_title_adapter.configure(GtTitleSettings(enabled=True, profiles=[profile], active_profile_id=profile.id))
    win.presentation_page.live_state_changed.emit(dict(PAYLOAD))
    assert win.gt_title_adapter.wait_for_idle(4.0)
    assert published[-1] == PAYLOAD
    assert win.gt_title_adapter.last_error != ""


def test_pip_driven_slide_navigation_updates_both_outputs(win_env, tmp_path: Path):
    win, fake, published, _cleared = win_env
    db = tmp_path / "songbridge.db"
    migrate(db)
    songs = SongService(db)
    cats = CategoryService(db)
    song_id = songs.create_song(
        {"title": "Test Song"},
        [
            {"section_type": "verse", "section_label": "Verse 1", "content": "Alpha\nBeta"},
            {"section_type": "chorus", "section_label": "Chorus", "content": "Gamma\nDelta"},
        ],
    )
    profile = GtTitleProfile(
        name="Worship",
        input_key="guid-1",
        input_title="Worship Lyrics.gtzip",
        mappings={"text": "Lyrics.Text", "title": "SongTitle.Text", "section": "Verse.Text"},
    )
    win.gt_title_adapter.configure(GtTitleSettings(enabled=True, profiles=[profile], active_profile_id=profile.id))
    win.library_page.song_added_to_schedule.emit(song_id)
    published.clear()
    win.pip_window._on_next()
    assert win.gt_title_adapter.wait_for_idle(4.0)
    assert published and published[-1]["title"] == "Test Song"
    assert fake.fields["SongTitle.Text"] == "Test Song"
    assert fake.fields["Lyrics.Text"] == published[-1]["text"].replace("\n", "\r\n")
