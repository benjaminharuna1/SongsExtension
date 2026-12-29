from __future__ import annotations

import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Callable


class VmixApiError(Exception):
    """Base error for vMix HTTP API failures."""


class VmixConnectionError(VmixApiError):
    """vMix could not be reached (offline, refused, timeout)."""


class VmixHttpError(VmixApiError):
    """vMix returned an HTTP error status."""

    def __init__(self, status: int, body: str, function: str = "") -> None:
        self.status = status
        self.body = body
        self.function = function
        detail = (body or "").strip()
        super().__init__(f"vMix API {function or 'request'} failed (HTTP {status})" + (f": {detail}" if detail else ""))


class VmixStateParseError(VmixApiError):
    """vMix returned XML that could not be parsed as state."""


class VmixInputNotFoundError(VmixApiError):
    """The configured GT Title input no longer exists in vMix."""


@dataclass(frozen=True)
class VmixTextField:
    index: int
    name: str
    value: str = ""


@dataclass(frozen=True)
class VmixInput:
    key: str
    number: int
    type: str
    title: str
    short_title: str = ""
    text_fields: tuple[VmixTextField, ...] = ()

    @property
    def is_gt_title(self) -> bool:
        return self.type.strip().lower() == "gt"

    @property
    def text_field_names(self) -> list[str]:
        return [tf.name for tf in self.text_fields]


@dataclass(frozen=True)
class VmixState:
    version: str = ""
    inputs: tuple[VmixInput, ...] = ()
    overlays: dict[int, str] = field(default_factory=dict)
    preview: str = ""
    active: str = ""

    def find_input_by_key(self, key: str) -> VmixInput | None:
        if not key:
            return None
        for inp in self.inputs:
            if inp.key.lower() == key.lower():
                return inp
        return None

    def find_input_by_title(self, title: str) -> VmixInput | None:
        if not title:
            return None
        for inp in self.inputs:
            if inp.title == title:
                return inp
        return None

    def find_input_by_number(self, number: int) -> VmixInput | None:
        if number <= 0:
            return None
        for inp in self.inputs:
            if inp.number == number:
                return inp
        return None

    def gt_inputs(self) -> list[VmixInput]:
        return [inp for inp in self.inputs if inp.is_gt_title]

    def overlay_value(self, channel: int) -> str:
        return (self.overlays.get(channel) or "").strip()


def parse_state_xml(xml_text: str) -> VmixState:
    """Parse the XML returned by ``GET /api/`` with no parameters."""
    try:
        root = ET.fromstring(xml_text or "")
    except ET.ParseError as exc:
        raise VmixStateParseError(f"Could not parse vMix state XML: {exc}") from exc

    inputs: list[VmixInput] = []
    for elem in root.findall("./inputs/input"):
        key = (elem.get("key") or "").strip()
        try:
            number = int(elem.get("number") or 0)
        except ValueError:
            number = 0
        text_fields: list[VmixTextField] = []
        for tf in elem.findall("text"):
            try:
                idx = int(tf.get("index") or 0)
            except ValueError:
                idx = 0
            name = (tf.get("name") or "").strip()
            if name:
                text_fields.append(VmixTextField(index=idx, name=name, value=tf.text or ""))
        inputs.append(
            VmixInput(
                key=key,
                number=number,
                type=(elem.get("type") or "").strip(),
                title=(elem.get("title") or "").strip(),
                short_title=(elem.get("shortTitle") or "").strip(),
                text_fields=tuple(text_fields),
            )
        )

    overlays: dict[int, str] = {}
    for elem in root.findall("./overlays/overlay"):
        try:
            channel = int(elem.get("number") or 0)
        except ValueError:
            continue
        if channel > 0:
            overlays[channel] = (elem.text or "").strip()

    return VmixState(
        version=(root.findtext("version") or "").strip(),
        inputs=tuple(inputs),
        overlays=overlays,
        preview=(root.findtext("preview") or "").strip(),
        active=(root.findtext("active") or "").strip(),
    )


# Injectable for tests; matches urllib.request.urlopen's (url, timeout) signature.
UrlOpener = Callable[..., Any]


class VmixApiClient:
    """Small stdlib-only client for the vMix HTTP Web API.

    All calls are GET requests to ``http://<host>:<port>/api/``. Parameters are
    percent-encoded with ``%20`` for spaces (vMix may show a literal ``+`` for
    ``SelectedName`` when form-style encoding is used).
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8088,
        timeout: float = 2.0,
        opener: UrlOpener | None = None,
    ) -> None:
        self.host = (host or "127.0.0.1").strip() or "127.0.0.1"
        self.port = int(port)
        self.timeout = float(timeout)
        self._opener = opener or urllib.request.urlopen

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}/api/"

    def _request(self, params: dict[str, str] | None = None) -> str:
        query = "&".join(
            f"{quote_key(str(k))}={quote_value(str(v))}" for k, v in (params or {}).items()
        )
        url = self.base_url + (f"?{query}" if query else "")
        try:
            with self._opener(url, timeout=self.timeout) as response:
                status = int(getattr(response, "status", None) or response.getcode())
                body = response.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise VmixConnectionError(f"Could not reach vMix at {self.host}:{self.port}: {exc}") from exc
        if status >= 400:
            raise VmixHttpError(status, body, (params or {}).get("Function", ""))
        return body

    def get_state(self) -> VmixState:
        return parse_state_xml(self._request())

    def call(self, function: str, **params: Any) -> str:
        clean = {k: str(v) for k, v in params.items() if v is not None}
        return self._request({"Function": function, **clean})

    def set_text(self, input_key: str, field_name: str, value: str) -> str:
        return self.call(
            "SetText", Input=input_key, SelectedName=field_name, Value=value
        )

    def set_text_batch(
        self, input_key: str, values: dict[str, str], pause_render: bool = False
    ) -> None:
        if not values:
            return
        paused = False
        try:
            if pause_render:
                self.call("PauseRender", Input=input_key)
                paused = True
            for field_name, value in values.items():
                self.set_text(input_key, field_name, value)
        finally:
            if paused:
                self.call("ResumeRender", Input=input_key)

    def overlay_in(self, channel: int, input_key: str, mix: str | None = None) -> str:
        params: dict[str, Any] = {"Input": input_key}
        if mix:
            params["Mix"] = mix
        return self.call(f"OverlayInput{int(channel)}In", **params)

    def overlay_out(self, channel: int, mix: str | None = None) -> str:
        params: dict[str, Any] = {}
        if mix:
            params["Mix"] = mix
        return self.call(f"OverlayInput{int(channel)}Out", **params)

    def overlay_off(self, channel: int, mix: str | None = None) -> str:
        params: dict[str, Any] = {}
        if mix:
            params["Mix"] = mix
        return self.call(f"OverlayInput{int(channel)}Off", **params)


def quote_key(value: str) -> str:
    from urllib.parse import quote

    return quote(value, safe="")


def quote_value(value: str) -> str:
    from urllib.parse import quote

    return quote(value.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n"), safe="")
