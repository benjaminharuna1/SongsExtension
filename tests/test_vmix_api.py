from __future__ import annotations

import urllib.error

import pytest

from songbridge.vmix.vmix_api import (
    VmixApiClient,
    VmixConnectionError,
    VmixHttpError,
    VmixStateParseError,
    parse_state_xml,
)

STATE_XML = """<?xml version="1.0" encoding="utf-8"?>
<vmix>
  <version>27.0.0.19</version>
  <inputs>
    <input key="11111111-1111-1111-1111-111111111111" number="1" type="GT" title="Main Lyrics.gtzip" shortTitle="Main Lyrics">
      <text index="0" name="SongTitle.Text">Amazing Grace</text>
      <text index="1" name="Lyrics.Text">Line 1</text>
      <text index="2" name="Author.Text">John Newton</text>
    </input>
    <input key="22222222-2222-2222-2222-222222222222" number="2" type="Video" title="Camera 1.mp4">
      <text index="0" name="Message.Text">Hello</text>
    </input>
  </inputs>
  <overlays>
    <overlay number="1">11111111-1111-1111-1111-111111111111</overlay>
    <overlay number="2"></overlay>
  </overlays>
  <preview>1</preview>
  <active>2</active>
</vmix>
"""


class FakeResponse:
    def __init__(self, body: str = "", status: int = 200) -> None:
        self.status = status
        self._body = body.encode("utf-8")

    def getcode(self) -> int:
        return self.status

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


class FakeOpener:
    def __init__(
        self,
        body: str = STATE_XML,
        status: int = 200,
        error: Exception | None = None,
        fail_on: str | None = None,
    ) -> None:
        self.body = body
        self.status = status
        self.error = error
        self.fail_on = fail_on
        self.urls: list[str] = []

    def __call__(self, url: str, timeout: float = 2.0) -> FakeResponse:
        self.urls.append(url)
        if self.error is not None:
            raise self.error
        returned_status = 500 if self.fail_on and self.fail_on in url else self.status
        return FakeResponse(self.body, returned_status)


def test_parse_state_discovers_gt_inputs_fields_and_overlays():
    state = parse_state_xml(STATE_XML)
    assert state.version == "27.0.0.19"
    assert len(state.inputs) == 2
    assert [i.title for i in state.gt_inputs()] == ["Main Lyrics.gtzip"]
    gt = state.gt_inputs()[0]
    assert gt.key == "11111111-1111-1111-1111-111111111111"
    assert gt.number == 1
    assert gt.is_gt_title
    assert gt.text_field_names == ["SongTitle.Text", "Lyrics.Text", "Author.Text"]
    assert state.overlay_value(1) == gt.key
    assert state.overlay_value(2) == ""
    assert state.find_input_by_title("Main Lyrics.gtzip") is gt
    assert state.find_input_by_number(1) is gt
    assert state.find_input_by_key(gt.key.upper()) is gt


def test_parse_state_raises_on_malformed_xml():
    with pytest.raises(VmixStateParseError):
        parse_state_xml("<vmix><inputs>")


def test_get_state_uses_bare_api_url():
    opener = FakeOpener()
    client = VmixApiClient(opener=opener)
    assert client.get_state().gt_inputs()[0].title == "Main Lyrics.gtzip"
    assert opener.urls == ["http://127.0.0.1:8088/api/"]


def test_set_text_encodes_spaces_and_multiline_as_crlf():
    opener = FakeOpener()
    client = VmixApiClient(host="192.168.1.10", port=9090, opener=opener)
    client.set_text("key-1", "Lyrics.Text", "Line 1\nLine 2 & 'more'")
    url = opener.urls[0]
    assert url.startswith("http://192.168.1.10:9090/api/?")
    assert "Function=SetText" in url
    assert "SelectedName=Lyrics.Text" in url
    assert "Value=Line%201%0D%0ALine%202%20%26%20%27more%27" in url
    assert "+" not in url


def test_set_text_batch_pauses_and_resumes_render_on_failure():
    opener = FakeOpener(fail_on="SelectedName=B.Text")
    client = VmixApiClient(opener=opener)
    with pytest.raises(VmixHttpError):
        client.set_text_batch("key-1", {"A.Text": "x", "B.Text": "y"}, pause_render=True)
    assert opener.urls[-1].endswith("Function=ResumeRender&Input=key-1")
    assert any("Function=PauseRender" in u for u in opener.urls)
    assert sum("Function=SetText" in u for u in opener.urls) == 2


def test_overlay_functions_and_mix_parameter():
    opener = FakeOpener()
    client = VmixApiClient(opener=opener)
    client.overlay_in(3, "key-1", mix="0")
    client.overlay_out(3, mix="0,1")
    client.overlay_off(3)
    assert "Function=OverlayInput3In&Input=key-1&Mix=0" == opener.urls[0].split("?")[1]
    assert "Function=OverlayInput3Out&Mix=0%2C1" == opener.urls[1].split("?")[1]
    assert "Function=OverlayInput3Off" == opener.urls[2].split("?")[1]
    assert all("AllOff" not in u for u in opener.urls)


def test_connection_error_on_unreachable_vmix():
    opener = FakeOpener(error=urllib.error.URLError("Connection refused"))
    client = VmixApiClient(opener=opener)
    with pytest.raises(VmixConnectionError):
        client.get_state()
