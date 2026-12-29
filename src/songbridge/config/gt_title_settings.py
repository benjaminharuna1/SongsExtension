from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from songbridge.paths import app_data_dir


CORE_CONTENT_KEYS: tuple[tuple[str, str], ...] = (
    ("text", "Lyrics"),
    ("title", "Song title"),
    ("section", "Section / verse label"),
    ("author", "Author"),
    ("section_type", "Section type"),
    ("slide_number", "Slide number"),
    ("slide_total", "Slide count"),
)

CORE_CONTENT_KEY_NAMES: frozenset[str] = frozenset(key for key, _label in CORE_CONTENT_KEYS)

DEFAULT_SAMPLE_PAYLOAD: dict[str, Any] = {
    "title": "Amazing Grace",
    "author": "John Newton",
    "section": "Verse 1",
    "section_type": "verse",
    "text": "Amazing grace, how sweet the sound\r\nThat saved a wretch like me",
    "index": 0,
    "total": 1,
}


def gt_title_settings_path() -> Path:
    return app_data_dir() / "gt_title_profiles.json"


def _new_profile_id() -> str:
    return uuid.uuid4().hex[:10]


@dataclass
class GtTitleProfile:
    id: str = field(default_factory=_new_profile_id)
    name: str = "Main Worship Title"
    input_key: str = ""          # vMix <input key="..."> GUID (preferred)
    input_title: str = ""        # cached full input title (fallback / drift detection)
    input_number: int = 0        # cached input number (fallback / drift detection)
    overlay_channel: int = 1     # 1-8
    mix: str = ""                # optional vMix Mix parameter, e.g. "0" or "0,1"
    mappings: dict[str, str] = field(default_factory=dict)  # content key -> GT field name
    clear_hides_overlay: bool = False
    use_pause_render: bool = True


@dataclass
class GtTitleSettings:
    enabled: bool = False
    vmix_host: str = "127.0.0.1"
    vmix_port: int = 8088
    active_profile_id: str | None = None
    profiles: list[GtTitleProfile] = field(default_factory=list)

    def active_profile(self) -> GtTitleProfile | None:
        if not self.profiles:
            return None
        for profile in self.profiles:
            if profile.id == self.active_profile_id:
                return profile
        return self.profiles[0]


def _clamp_int(value: Any, default: int, lo: int, hi: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, number))


def _coerce_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in {"", "0", "false", "no", "off"}
    return bool(value)


def normalize_profile(raw: Any) -> GtTitleProfile | None:
    if not isinstance(raw, dict):
        return None
    raw_mappings = raw.get("mappings")
    mappings: dict[str, str] = {}
    if isinstance(raw_mappings, dict):
        for key, value in raw_mappings.items():
            k = str(key or "").strip()
            v = str(value or "").strip()
            if k and v:
                mappings[k] = v
    return GtTitleProfile(
        id=str(raw.get("id") or _new_profile_id()).strip() or _new_profile_id(),
        name=str(raw.get("name") or "Untitled GT Title").strip() or "Untitled GT Title",
        input_key=str(raw.get("input_key") or "").strip(),
        input_title=str(raw.get("input_title") or "").strip(),
        input_number=_clamp_int(raw.get("input_number"), 0, 0, 9999),
        overlay_channel=_clamp_int(raw.get("overlay_channel"), 1, 1, 8),
        mix=str(raw.get("mix") or "").strip(),
        mappings=mappings,
        clear_hides_overlay=_coerce_bool(raw.get("clear_hides_overlay"), False),
        use_pause_render=_coerce_bool(raw.get("use_pause_render"), True),
    )


def load_gt_title_settings(path: Path | None = None) -> GtTitleSettings:
    target = path or gt_title_settings_path()
    defaults = GtTitleSettings()
    if not target.exists():
        return defaults
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return defaults
    if not isinstance(raw, dict):
        return defaults

    profiles: list[GtTitleProfile] = []
    seen_ids: set[str] = set()
    for item in raw.get("profiles") or []:
        profile = normalize_profile(item)
        if profile is None:
            continue
        while profile.id in seen_ids:
            profile.id = _new_profile_id()
        seen_ids.add(profile.id)
        profiles.append(profile)

    active = raw.get("active_profile_id")
    active_id = str(active).strip() if active is not None else None
    if active_id not in seen_ids:
        active_id = profiles[0].id if profiles else None

    return GtTitleSettings(
        enabled=_coerce_bool(raw.get("enabled"), False),
        vmix_host=str(raw.get("vmix_host") or defaults.vmix_host).strip() or defaults.vmix_host,
        vmix_port=_clamp_int(raw.get("vmix_port"), defaults.vmix_port, 1, 65535),
        active_profile_id=active_id,
        profiles=profiles,
    )


def save_gt_title_settings(settings: GtTitleSettings, path: Path | None = None) -> None:
    target = path or gt_title_settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")


def resolve_payload_value(payload: dict[str, Any], key: str) -> str:
    """Derive the string for one mapped content key from a presentation payload."""
    key = (key or "").strip()
    if key == "slide_number":
        try:
            index = int(payload.get("index", -1))
        except (TypeError, ValueError):
            return ""
        return str(index + 1) if index >= 0 else ""
    if key == "slide_total":
        try:
            total = int(payload.get("total", 0))
        except (TypeError, ValueError):
            return ""
        return str(total) if total > 0 else ""
    value = payload.get(key, "")
    if value is None:
        return ""
    return str(value)


def build_field_values(payload: dict[str, Any], mappings: dict[str, str]) -> dict[str, str]:
    """Return ``{GT field name: text}`` for all configured mappings."""
    values: dict[str, str] = {}
    for content_key, field_name in (mappings or {}).items():
        field = str(field_name or "").strip()
        if not field:
            continue
        text = resolve_payload_value(payload, content_key)
        # GT templates store multiline text as CRLF.
        text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
        values[field] = text
    return values
