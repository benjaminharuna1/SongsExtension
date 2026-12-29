from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import replace
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal

from songbridge.config.gt_title_settings import (
    DEFAULT_SAMPLE_PAYLOAD,
    GtTitleProfile,
    GtTitleSettings,
    build_field_values,
)
from songbridge.vmix.vmix_api import (
    VmixApiClient,
    VmixApiError,
    VmixInput,
    VmixState,
)

logger = logging.getLogger(__name__)

# (action name, payload)
_Job = tuple[str, dict[str, Any], Callable[[], None] | None]
_RETRY_INTERVAL_S = 4.0


class GtTitleAdapterSignals(QObject):
    """Qt signals exposed by :class:`GTTitleOutputAdapter`."""

    status_changed = Signal(str)
    state_changed = Signal()


class GTTitleOutputAdapter:
    """Optional second output adapter driving vMix GT Title inputs via HTTP API.

    Subscribes to the same presentation signals as the Browser Input adapter.
    All network I/O happens on one serialized worker thread, so an unreachable
    vMix never blocks the GUI or interferes with the local lyrics server.
    Failures are swallowed, logged, and reported via ``status_changed``.
    """

    def __init__(
        self,
        settings: GtTitleSettings | None = None,
        client: VmixApiClient | None = None,
        signals: GtTitleAdapterSignals | None = None,
        autostart: bool = True,
    ) -> None:
        self._lock = threading.RLock()
        self._settings: GtTitleSettings = settings or GtTitleSettings()
        self._client: VmixApiClient = client or VmixApiClient(
            host=self._settings.vmix_host, port=self._settings.vmix_port
        )
        self.signals = signals or GtTitleAdapterSignals()

        self._queue: queue.Queue[_Job | None] = queue.Queue()
        self._worker: threading.Thread | None = None
        self._status = "GT Title output disabled"
        self._last_error: str = ""
        self._connected = False
        self._input_ready = False
        self._next_retry_at = 0.0
        self._last_state: VmixState | None = None
        self._current_payload: dict[str, Any] | None = None
        self._overlay_visible = False
        self._overlay_channel = 0
        self._active_key = ""
        self._sent_values: dict[tuple[str, str], str] = {}
        self._jobs_drained = threading.Event()
        self._busy = 0

        if autostart:
            self.start()

    # ------------------------------------------------------------------ public API

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._settings.enabled

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    @property
    def last_error(self) -> str:
        with self._lock:
            return self._last_error

    @property
    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    @property
    def overlay_visible(self) -> bool:
        with self._lock:
            return self._overlay_visible

    @property
    def settings(self) -> GtTitleSettings:
        with self._lock:
            return self._settings

    def start(self) -> None:
        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                return
            self._jobs_drained.clear()
            self._worker = threading.Thread(
                target=self._run_worker, name="SongBridge-GTTitle", daemon=True
            )
            self._worker.start()
        if self.enabled:
            self._enqueue("sync", {"resend": True})

    def stop(self) -> None:
        with self._lock:
            worker = self._worker
            self._worker = None
        if worker is not None and worker.is_alive():
            self._queue.put(None)
            worker.join(timeout=3.0)

    def configure(self, settings: GtTitleSettings, current_payload: dict[str, Any] | None = None) -> None:
        """Apply new settings at runtime (no restart required)."""
        with self._lock:
            old = self._settings
            was_enabled = old.enabled
            host_changed = (old.vmix_host, old.vmix_port) != (settings.vmix_host, settings.vmix_port)
            profile_changed = (
                old.active_profile_id != settings.active_profile_id
                or self._profile_signature(old.active_profile())
                != self._profile_signature(settings.active_profile())
            )
            self._settings = settings
            if host_changed:
                self._client = VmixApiClient(host=settings.vmix_host, port=settings.vmix_port)
                self._connected = False
                self._input_ready = False
                self._last_state = None
            if not settings.enabled:
                self._connected = False
                self._input_ready = False
                self._set_status("GT Title output disabled")
            else:
                self._set_status("Connecting to vMix…" if not was_enabled else self._status)
            if current_payload is not None:
                self._current_payload = dict(current_payload)

        if not settings.enabled:
            self.signals.state_changed.emit()
            return

        if was_enabled and (host_changed or profile_changed):
            with self._lock:
                self._sent_values.clear()
                self._input_ready = False
                self._overlay_visible = False
                self._active_key = ""
                self._overlay_channel = 0
                self._next_retry_at = 0.0
        self._enqueue("sync", {"resend": True})
        self.signals.state_changed.emit()

    def refresh_state(self) -> VmixState | None:
        """Query vMix and return its current state (usable even when disabled)."""
        result: dict[str, Any] = {}

        def _fetch() -> None:
            try:
                result["state"] = self._client.get_state()
            except VmixApiError as exc:
                result["error"] = str(exc)

        def _job() -> None:
            try:
                _fetch()
            finally:
                done.set()

        done = threading.Event()
        self._enqueue("custom", {}, _job)
        done.wait(timeout=6.0)
        if "error" in result:
            self._report_error(str(result["error"]))
            return None
        state = result.get("state")
        if isinstance(state, VmixState):
            with self._lock:
                self._last_state = state
            self.signals.state_changed.emit()
        return state if isinstance(state, VmixState) else None

    def publish(self, payload: dict[str, Any]) -> None:
        """Called on every presentation slide change (including PiP actions)."""
        if not self.enabled:
            return
        with self._lock:
            self._current_payload = dict(payload or {})
        self._enqueue("publish", {"payload": dict(payload or {})})

    def clear(self) -> None:
        """Called when the presentation is cleared / blanked."""
        if not self.enabled:
            return
        with self._lock:
            self._current_payload = None
        self._enqueue("clear", {})

    def set_blanked(self, display: str, blanked: bool) -> None:
        """Optional blank hook; GT Title does not alter browser blank state."""
        return None

    # Explicit operator controls

    def send_title_live(self) -> None:
        """Send the current slide's text and bring the overlay in once."""
        if not self.enabled:
            return
        self._enqueue("send_live", {"force": True})

    def update_live_title(self) -> None:
        """Resend mapped text fields without toggling the overlay."""
        if not self.enabled:
            return
        self._enqueue("update_live", {"force": True})

    def show_title(self) -> None:
        if not self.enabled:
            return
        self._enqueue("show", {})

    def hide_title(self) -> None:
        if not self.enabled:
            return
        self._enqueue("hide", {})

    def clear_title(self) -> None:
        """Blank all mapped fields using a demo payload's shape, no overlay toggle."""
        if not self.enabled:
            return
        self._enqueue("clear_title", {})

    def test_sample(self) -> None:
        """Send sample text through the exact same publish path as real slides."""
        if not self.enabled:
            return
        self.publish(dict(DEFAULT_SAMPLE_PAYLOAD))

    def wait_for_idle(self, timeout: float = 5.0) -> bool:
        """Test helper: wait until queued jobs are processed."""
        with self._lock:
            if self._queue.empty() and self._busy == 0:
                self._jobs_drained.set()
                return True
        return self._jobs_drained.wait(timeout=timeout)

    # ------------------------------------------------------------------ worker

    def _profile_signature(self, profile: GtTitleProfile | None) -> tuple[Any, ...]:
        if profile is None:
            return ()
        return (
            profile.id,
            profile.input_key,
            profile.input_title,
            profile.input_number,
            profile.overlay_channel,
            profile.mix,
            tuple(sorted(profile.mappings.items())),
            profile.clear_hides_overlay,
            profile.use_pause_render,
        )

    def _enqueue(
        self,
        action: str,
        data: dict[str, Any],
        custom: Callable[[], None] | None = None,
    ) -> None:
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                return
            self._jobs_drained.clear()
            self._queue.put((action, data, custom))

    def _run_worker(self) -> None:
        while True:
            try:
                job = self._queue.get(timeout=0.5)
            except queue.Empty:
                with self._lock:
                    needs_retry = (
                        self._settings.enabled
                        and not self._connected
                        and time.monotonic() >= self._next_retry_at
                    )
                if needs_retry:
                    self._enqueue("sync", {"resend": True})
                continue
            if job is None:
                self._jobs_drained.set()
                return
            action, data, custom = job
            with self._lock:
                self._busy += 1
            try:
                if action == "custom":
                    if custom is not None:
                        custom()
                else:
                    self._handle_job(action, data)
            except Exception as exc:  # never let an API failure reach the GUI
                logger.exception("GT Title job %s failed", action)
                self._report_error(str(exc))
            finally:
                with self._lock:
                    self._busy -= 1
                self._queue.task_done()
                if self._queue.empty() and self._busy == 0:
                    self._jobs_drained.set()

    def _handle_job(self, action: str, data: dict[str, Any]) -> None:
        now = time.monotonic()
        if action == "refresh":
            return
        if not self.enabled:
            self._set_status("GT Title output disabled")
            return
        if action != "sync" and not self._connected and now < self._next_retry_at:
            return
        try:
            if action == "sync" or not self._connected or not self._input_ready:
                ok = self._reconcile(force_resend=bool(data.get("resend")) or action == "sync")
                if not ok:
                    if not self._connected:
                        self._schedule_retry()
                    return
            profile = self.settings.active_profile()
            if profile is None:
                self._set_status("No GT Title profile configured")
                return
            if action == "sync":
                self._set_status(self._healthy_status(profile))
                return
            if action == "publish":
                self._publish_now(data.get("payload") or {}, profile)
            elif action in {"send_live", "update_live"}:
                payload = self._current_payload or dict(DEFAULT_SAMPLE_PAYLOAD)
                self._publish_now(payload, profile, force=True, show_overlay=action == "send_live")
            elif action == "show":
                self._set_overlay_visible(True, profile)
            elif action == "hide":
                self._set_overlay_visible(False, profile)
            elif action in {"clear", "clear_title"}:
                self._clear_now(profile)
            self._set_status(self._healthy_status(profile))
        except VmixApiError as exc:
            self._connected = False
            self._input_ready = False
            self._sent_values.clear()
            self._next_retry_at = time.monotonic() + _RETRY_INTERVAL_S
            self._report_error(str(exc))

    def _reconcile(self, force_resend: bool = False) -> bool:
        state = self._client.get_state()
        with self._lock:
            self._last_state = state
            self._connected = True
            self._input_ready = False
            self._last_error = ""
        profile = self.settings.active_profile()
        if profile is None:
            self._set_status("vMix connected — no GT Title profile selected")
            return True

        inp = self._resolve_input(state, profile)
        if inp is None:
            self._set_status(f"GT Title input missing/renamed: {profile.input_title or profile.input_key or profile.input_number}")
            with self._lock:
                self._last_error = "GT Title input not found"
            return False  # connected, but do not retry continuously; wait for operator re-selection

        if profile.input_key != inp.key:
            # Self-heal binding when the input was recreated with the same title,
            # or warn when the GUID changed so the operator can re-select.
            if profile.input_title and inp.title == profile.input_title:
                updated = replace(self.settings, profiles=[
                    replace(p, input_key=inp.key, input_number=inp.number)
                    if p.id == profile.id else p for p in self.settings.profiles
                ])
                with self._lock:
                    self._settings = updated
                self.signals.state_changed.emit()
                self._set_status(f"Rebound GT Title input '{inp.title}' (new vMix key)")
            else:
                self._set_status(f"GT Title input changed — re-select '{profile.input_title or profile.input_key}'")
                with self._lock:
                    self._last_error = "GT Title input renamed or deleted"
                return False

        channel = int(profile.overlay_channel)
        overlay_val = state.overlay_value(channel)
        inp_matches = bool(inp.key and overlay_val.lower() == inp.key.lower()) or bool(
            profile.input_title and overlay_val == profile.input_title
        ) or bool(profile.input_number and overlay_val == str(profile.input_number))
        with self._lock:
            if self._active_key != inp.key or self._overlay_channel != channel:
                self._sent_values.clear()
                self._active_key = inp.key
                self._overlay_channel = channel
            self._overlay_visible = inp_matches
        self.signals.state_changed.emit()

        if force_resend and self._current_payload is not None:
            self._publish_now(self._current_payload, self.settings.active_profile() or profile, force=True, show_overlay=False)
        with self._lock:
            self._input_ready = True
        return True

    def _resolve_input(self, state: VmixState, profile: GtTitleProfile) -> VmixInput | None:
        if profile.input_key:
            found = state.find_input_by_key(profile.input_key)
            if found is not None:
                return found
        if profile.input_title:
            found = state.find_input_by_title(profile.input_title)
            if found is not None:
                return found
        if profile.input_number:
            return state.find_input_by_number(profile.input_number)
        return None

    def _publish_now(
        self,
        payload: dict[str, Any],
        profile: GtTitleProfile,
        force: bool = False,
        show_overlay: bool = True,
    ) -> None:
        inp = self._resolve_input(self._last_state or VmixState(), profile)
        if inp is None:
            self._set_status(f"GT Title input missing: {profile.input_title or profile.input_key}")
            return
        values = build_field_values(payload, profile.mappings)
        known_fields = set(inp.text_field_names)
        missing = sorted(f for f in values if known_fields and f not in known_fields)
        if missing:
            logger.warning("GT Title fields not found in vMix input '%s': %s", inp.title, ", ".join(missing))

        to_send: dict[str, str] = {}
        for field_name, text in values.items():
            cache_key = (inp.key, field_name)
            if force or self._sent_values.get(cache_key) != text:
                to_send[field_name] = text
        if to_send:
            self._client.set_text_batch(inp.key, to_send, pause_render=profile.use_pause_render)
            with self._lock:
                for field_name, text in to_send.items():
                    self._sent_values[(inp.key, field_name)] = text
        if show_overlay:
            self._set_overlay_visible(True, profile)

    def _clear_now(self, profile: GtTitleProfile) -> None:
        inp = self._resolve_input(self._last_state or VmixState(), profile)
        if inp is None:
            return
        blank = {field: "" for field in dict.fromkeys(profile.mappings.values()) if field}
        if blank:
            to_send = {
                k: v for k, v in blank.items()
                if self._sent_values.get((inp.key, k)) != ""
            }
            if to_send:
                self._client.set_text_batch(inp.key, to_send, pause_render=profile.use_pause_render)
                with self._lock:
                    for field_name in to_send:
                        self._sent_values[(inp.key, field_name)] = ""
        if profile.clear_hides_overlay:
            self._set_overlay_visible(False, profile)

    def _set_overlay_visible(self, visible: bool, profile: GtTitleProfile) -> None:
        with self._lock:
            if self._overlay_visible == visible:
                return
            self._overlay_visible = visible
        inp = self._resolve_input(self._last_state or VmixState(), profile)
        target = inp.key if inp is not None else (profile.input_key or profile.input_title)
        if not target:
            self._set_status("Cannot control overlay: no GT Title input selected")
            return
        if visible:
            self._client.overlay_in(profile.overlay_channel, target, mix=profile.mix or None)
        else:
            self._client.overlay_out(profile.overlay_channel, mix=profile.mix or None)
        self.signals.state_changed.emit()

    def _schedule_retry(self) -> None:
        with self._lock:
            self._next_retry_at = time.monotonic() + _RETRY_INTERVAL_S

    def _healthy_status(self, profile: GtTitleProfile) -> str:
        inp = self._resolve_input(self._last_state or VmixState(), profile)
        label = inp.title if inp is not None else (profile.input_title or profile.input_key)
        suffix = " · overlay live" if self._overlay_visible else ""
        return f"vMix connected · {label}{suffix}"

    def _set_status(self, text: str) -> None:
        with self._lock:
            changed = self._status != text
            self._status = text
        if changed:
            self.signals.status_changed.emit(text)

    def _report_error(self, message: str) -> None:
        with self._lock:
            self._last_error = message
            self._set_status(f"GT Title error: {message}")
