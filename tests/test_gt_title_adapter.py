from __future__ import annotations

import threading
import time

import pytest

from songbridge.config.gt_title_settings import GtTitleProfile, GtTitleSettings
from songbridge.vmix.gt_title_adapter import GTTitleOutputAdapter
from songbridge.vmix.vmix_api import VmixApiClient, VmixConnectionError, VmixState

GT_KEY = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
STATE_XML = f"""<vmix>
  <version>27</version>
  <inputs>
    <input key="{GT_KEY}" number="3" type="GT" title="Main Lyrics.gtzip">
      <text index="0" name="SongTitle.Text"></text>
      <text index="1" name="Lyrics.Text"></text>
      <text index="2" name="Verse.Text"></text>
    </input>
  </inputs>
  <overlays><overlay number="2"></overlay></overlays>
</vmix>
"""


class FakeVmix:
    def __init__(self, xml: str = STATE_XML, fail_calls: int = 0) -> None:
        self.xml = xml
        self.fail_calls = fail_calls
        self.lock = threading.Lock()
        self.calls: list[tuple[str, tuple, dict]] = []
        self.fields: dict[str, str] = {}
        self.overlay_visible = False
        self.overlay_channel = 0
        self.overlay_target = ""

    def get_state(self) -> VmixState:
        with self.lock:
            self.calls.append(("get_state", (), {}))
            xml = self.xml
        from songbridge.vmix.vmix_api import parse_state_xml
        return parse_state_xml(xml)

    def set_text(self, input_key: str, field_name: str, value: str) -> str:
        with self.lock:
            self.calls.append(("set_text", (input_key, field_name, value), {}))
            if self.fail_calls > 0:
                self.fail_calls -= 1
                raise VmixConnectionError("connection lost")
            self.fields[field_name] = value
        return ""

    def set_text_batch(self, input_key: str, values: dict[str, str], pause_render: bool = False) -> None:
        with self.lock:
            self.calls.append(("set_text_batch", (input_key, dict(values)), {"pause_render": pause_render}))
            if self.fail_calls > 0:
                self.fail_calls -= 1
                raise VmixConnectionError("connection lost")
            self.fields.update(values)

    def overlay_in(self, channel: int, input_key: str, mix: str | None = None) -> str:
        with self.lock:
            self.calls.append(("overlay_in", (channel, input_key), {}))
            self.overlay_visible = True
            self.overlay_channel = channel
            self.overlay_target = input_key
        return ""

    def overlay_out(self, channel: int, mix: str | None = None) -> str:
        with self.lock:
            self.calls.append(("overlay_out", (channel,), {}))
            self.overlay_visible = False
        return ""

    def overlay_off(self, channel: int, mix: str | None = None) -> str:
        with self.lock:
            self.calls.append(("overlay_off", (channel,), {}))
            self.overlay_visible = False
        return ""

    def count(self, name: str) -> int:
        with self.lock:
            return sum(1 for c in self.calls if c[0] == name)


@pytest.fixture()
def fake():
    return FakeVmix()


@pytest.fixture()
def profile():
    return GtTitleProfile(
        id="p1",
        name="Main Lyrics",
        input_key=GT_KEY,
        input_title="Main Lyrics.gtzip",
        input_number=3,
        overlay_channel=2,
        mappings={"text": "Lyrics.Text", "title": "SongTitle.Text", "section": "Verse.Text"},
        clear_hides_overlay=False,
        use_pause_render=True,
    )


@pytest.fixture()
def settings(profile):
    return GtTitleSettings(enabled=True, active_profile_id=profile.id, profiles=[profile])


def _wait(adapter: GTTitleOutputAdapter) -> None:
    assert adapter.wait_for_idle(timeout=4.0)


def test_disabled_adapter_is_a_complete_noop(fake, profile):
    settings = GtTitleSettings(enabled=False, active_profile_id=profile.id, profiles=[profile])
    adapter = GTTitleOutputAdapter(settings=settings, client=fake)
    adapter.publish({"title": "X", "text": "Line"})
    adapter.clear()
    adapter.send_title_live()
    adapter.hide_title()
    _wait(adapter)
    assert fake.calls == []
    assert adapter.status == "GT Title output disabled"
    adapter.stop()


def test_slide_updates_set_text_without_retoggling_overlay(fake, settings):
    adapter = GTTitleOutputAdapter(settings=settings, client=fake)
    adapter.publish({"title": "Amazing Grace", "text": "Line 1", "section": "Verse 1"})
    _wait(adapter)
    adapter.publish({"title": "Amazing Grace", "text": "Line 2", "section": "Verse 1"})
    _wait(adapter)
    adapter.publish({"title": "Amazing Grace", "text": "Line 2", "section": "Verse 1"})
    _wait(adapter)

    assert fake.count("overlay_in") == 1
    assert fake.count("overlay_out") == 0
    assert fake.fields == {
        "Lyrics.Text": "Line 2",
        "SongTitle.Text": "Amazing Grace",
        "Verse.Text": "Verse 1",
    }
    # Unchanged fields are not resent on the second slide.
    batches = [c[1][1] for c in fake.calls if c[0] == "set_text_batch"]
    assert batches[0] == {"Lyrics.Text": "Line 1", "SongTitle.Text": "Amazing Grace", "Verse.Text": "Verse 1"}
    assert batches[1] == {"Lyrics.Text": "Line 2"}
    assert len(batches) == 2
    adapter.stop()


def test_clear_text_only_and_clear_with_hide_overlay(fake, settings, profile):
    adapter = GTTitleOutputAdapter(settings=settings, client=fake)
    adapter.publish({"title": "Song", "text": "Line 1", "section": "Verse 1"})
    _wait(adapter)
    adapter.clear()
    _wait(adapter)
    assert fake.fields == {"Lyrics.Text": "", "SongTitle.Text": "", "Verse.Text": ""}
    assert fake.overlay_visible is True
    assert fake.count("overlay_out") == 0

    # Now switch clear behavior via configure (no restart, active profile in-place).
    profile.clear_hides_overlay = True
    adapter.configure(settings)
    adapter.publish({"title": "Song", "text": "Line 2", "section": "Verse 2"})
    _wait(adapter)
    adapter.clear()
    _wait(adapter)
    assert fake.fields["Lyrics.Text"] == ""
    assert fake.overlay_visible is False
    assert fake.count("overlay_out") == 1
    adapter.stop()


def test_explicit_overlay_controls_and_sample_text(fake, settings):
    adapter = GTTitleOutputAdapter(settings=settings, client=fake)
    adapter.hide_title()
    _wait(adapter)
    assert fake.count("overlay_out") == 0  # already hidden
    adapter.show_title()
    _wait(adapter)
    assert fake.count("overlay_in") == 1
    assert fake.overlay_target == GT_KEY
    adapter.hide_title()
    _wait(adapter)
    assert fake.count("overlay_out") == 1
    adapter.test_sample()
    _wait(adapter)
    assert "Amazing grace" in fake.fields["Lyrics.Text"]
    assert fake.count("overlay_in") == 2
    adapter.stop()


def test_enabling_resyncs_current_payload(fake, settings, profile):
    settings.enabled = False
    adapter = GTTitleOutputAdapter(settings=settings, client=fake)
    adapter.stop()

    settings.enabled = True
    adapter = GTTitleOutputAdapter(settings=settings, client=fake, autostart=False)
    adapter.start()
    adapter.configure(settings, current_payload={"title": "Current", "text": "Live line", "section": "Chorus"})
    _wait(adapter)
    assert fake.fields["SongTitle.Text"] == "Current"
    assert fake.fields["Lyrics.Text"] == "Live line"
    assert fake.fields["Verse.Text"] == "Chorus"
    adapter.stop()


def test_connection_failure_never_raises_and_recovers(fake, settings):
    fake.fail_calls = 1
    adapter = GTTitleOutputAdapter(settings=settings, client=fake)
    adapter.publish({"title": "Song", "text": "Line 1", "section": "Verse 1"})
    _wait(adapter)
    assert adapter.last_error != ""
    assert "error" in adapter.status.lower()

    # Allow the reconnect retry tick to run and re-send the current payload.
    deadline = time.monotonic() + 8.0
    while time.monotonic() < deadline and fake.fields.get("Lyrics.Text") != "Line 1":
        time.sleep(0.1)
    assert fake.fields["Lyrics.Text"] == "Line 1"
    assert adapter.is_connected
    adapter.stop()


def test_recreated_input_with_same_title_self_heals_key(fake, settings):
    fake.xml = STATE_XML.replace(GT_KEY, "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
    adapter = GTTitleOutputAdapter(settings=settings, client=fake)
    adapter.publish({"title": "Song", "text": "Line 1", "section": "Verse 1"})
    _wait(adapter)
    assert adapter.settings.active_profile().input_key == "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    assert fake.fields["Lyrics.Text"] == "Line 1"
    adapter.stop()


def test_renamed_or_deleted_input_reports_status_without_crashing(fake, settings):
    fake.xml = (
        STATE_XML.replace(GT_KEY, "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
        .replace('title="Main Lyrics.gtzip"', 'title="Renamed Lyrics.gtzip"')
    )
    adapter = GTTitleOutputAdapter(settings=settings, client=fake)
    adapter.publish({"title": "Song", "text": "Line 1", "section": "Verse 1"})
    _wait(adapter)
    assert "changed" in adapter.status.lower()
    assert fake.count("set_text_batch") == 0
    adapter.stop()


def test_overlay_state_reconciled_from_vmix_on_connect(fake, settings):
    fake.xml = STATE_XML.replace('<overlay number="2"></overlay>', f'<overlay number="2">{GT_KEY}</overlay>')
    adapter = GTTitleOutputAdapter(settings=settings, client=fake)
    adapter.publish({"title": "Song", "text": "Line 1", "section": "Verse 1"})
    _wait(adapter)
    assert fake.count("overlay_in") == 0  # vMix already had it live
    adapter.stop()


def test_client_can_be_replaced_by_vmix_api_client_subclass():
    class Sub(VmixApiClient):
        pass
    assert issubclass(Sub, VmixApiClient)
