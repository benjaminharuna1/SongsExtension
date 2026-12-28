from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from songbridge.paths import db_path, settings_path


POSITION_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Top left", "top-left"),
    ("Top center", "top-center"),
    ("Top right", "top-right"),
    ("Center left", "center-left"),
    ("Center", "center-center"),
    ("Center right", "center-right"),
    ("Bottom left", "bottom-left"),
    ("Bottom center", "bottom-center"),
    ("Bottom right", "bottom-right"),
)
VALID_POSITIONS: frozenset[str] = frozenset(value for _label, value in POSITION_OPTIONS)
_POSITION_ALIASES: dict[str, str] = {
    "top": "top-center",
    "center": "center-center",
    "bottom": "bottom-center",
    "left": "center-left",
    "right": "center-right",
}


STACK_WITH_LYRICS = "stack"


def normalize_position(value: Any, default: str = "bottom-center", allow_stack: bool = False) -> str:
    text = str(value or default).strip().lower().replace("_", "-").replace(" ", "-")
    if allow_stack and text in {STACK_WITH_LYRICS, "inline", "with-lyrics"}:
        return STACK_WITH_LYRICS
    return _POSITION_ALIASES.get(text, text if text in VALID_POSITIONS else default)


@dataclass
class DisplaySettings:
    """Appearance settings that can be customized independently per display output."""

    show_title: bool = True
    show_section_label: bool = True
    title_font_size_px: int = 42
    section_font_size_px: int = 28
    lyrics_font_size_px: int = 64
    text_color: str = "#FFFFFF"
    title_color: str = "#F5F5F5"
    section_color: str = "#DDDDDD"
    background_color: str = "transparent"
    text_align: str = "center"  # left|center|right
    lyrics_position: str = "bottom-center"  # top|center|bottom × left|center|right
    title_position: str = "stack"  # "stack" (with lyrics) or a 9-position value
    section_position: str = "stack"  # "stack" (with lyrics) or a 9-position value
    title_offset_x_pct: int = 0  # negative = left, positive = right (% of target width)
    section_offset_x_pct: int = 0  # negative = left, positive = right (% of target width)
    font_family: str = "Arial, Helvetica, sans-serif"
    title_font_family: str = ""  # empty = same as font_family
    section_font_family: str = ""  # empty = same as font_family
    target_width_px: int = 1920
    target_height_px: int = 1080
    safe_margin_top_pct: int = 5
    safe_margin_right_pct: int = 6
    safe_margin_bottom_pct: int = 5
    safe_margin_left_pct: int = 6


DISPLAY_CONFIG_KEYS: frozenset[str] = frozenset(asdict(DisplaySettings()).keys())


@dataclass
class AppSettings:
    db_path: str = ""
    window_width: int = 1280
    window_height: int = 800
    theme: str = "dark"
    server_host: str = "127.0.0.1"
    server_port: int = 8765

    # Primary live display / vMix browser output (flat fields kept for compatibility).
    show_title: bool = True
    show_section_label: bool = True
    title_font_size_px: int = 42
    section_font_size_px: int = 28
    lyrics_font_size_px: int = 64
    default_lines_per_slide: int = 4  # 0 = all lines of a section at once
    text_color: str = "#FFFFFF"
    title_color: str = "#F5F5F5"
    section_color: str = "#DDDDDD"
    background_color: str = "transparent"
    text_align: str = "center"  # left|center|right
    lyrics_position: str = "bottom-center"  # top|center|bottom × left|center|right
    title_position: str = "stack"  # "stack" (with lyrics) or a 9-position value
    section_position: str = "stack"  # "stack" (with lyrics) or a 9-position value
    title_offset_x_pct: int = 0  # negative = left, positive = right (% of target width)
    section_offset_x_pct: int = 0  # negative = left, positive = right (% of target width)
    font_family: str = "Arial, Helvetica, sans-serif"
    title_font_family: str = ""  # empty = same as font_family
    section_font_family: str = ""  # empty = same as font_family
    target_width_px: int = 1920
    target_height_px: int = 1080
    safe_margin_top_pct: int = 5
    safe_margin_right_pct: int = 6
    safe_margin_bottom_pct: int = 5
    safe_margin_left_pct: int = 6

    # Secondary live display output (independent appearance, shares the live slide).
    secondary_enabled: bool = True
    secondary_display: DisplaySettings = field(default_factory=DisplaySettings)

    # Remembered Presentation preview panel visibility.
    presentation_show_primary_preview: bool = True
    presentation_show_secondary_preview: bool = True

    # Persistent Picture-in-Picture (floating sticky control window).
    pip_open: bool = False
    pip_compact: bool = False
    pip_always_on_top: bool = True
    pip_schedule_expanded: bool = False
    pip_slide_expanded: bool = True
    pip_x: int = -1  # -1 = choose a default position on screen
    pip_y: int = -1
    pip_width: int = 320
    pip_height: int = 460
    pip_opacity: int = 100  # percent

    def resolved_db_path(self) -> Path:
        value = (self.db_path or "").strip()
        return Path(value) if value else db_path()


def _defaults() -> AppSettings:
    return AppSettings(db_path=str(db_path()))


def _clamp_int(value: Any, default: int, lo: int, hi: int) -> int:
    try:
        v = int(value)
    except Exception:
        return default
    return max(lo, min(hi, v))


def _coerce_bool(value: Any, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in {"", "0", "false", "no", "off"}
    return bool(value)


def normalize_display_values(data: dict[str, Any], defaults: Any) -> dict[str, Any]:
    """Validate and clamp the shared display-appearance fields for one output."""
    out: dict[str, Any] = {}
    out["show_title"] = _coerce_bool(data.get("show_title"), getattr(defaults, "show_title", True))
    out["show_section_label"] = _coerce_bool(data.get("show_section_label"), getattr(defaults, "show_section_label", True))
    out["title_font_size_px"] = _clamp_int(data.get("title_font_size_px"), getattr(defaults, "title_font_size_px", 42), 10, 200)
    out["section_font_size_px"] = _clamp_int(data.get("section_font_size_px"), getattr(defaults, "section_font_size_px", 28), 10, 200)
    out["lyrics_font_size_px"] = _clamp_int(data.get("lyrics_font_size_px"), getattr(defaults, "lyrics_font_size_px", 64), 10, 300)
    out["target_width_px"] = _clamp_int(data.get("target_width_px"), getattr(defaults, "target_width_px", 1920), 320, 7680)
    out["target_height_px"] = _clamp_int(data.get("target_height_px"), getattr(defaults, "target_height_px", 1080), 240, 4320)
    for k in ("title_offset_x_pct", "section_offset_x_pct"):
        out[k] = _clamp_int(data.get(k), getattr(defaults, k, 0), -45, 45)
    for k in ("safe_margin_top_pct", "safe_margin_right_pct", "safe_margin_bottom_pct", "safe_margin_left_pct"):
        out[k] = _clamp_int(data.get(k), getattr(defaults, k, 5), 0, 45)
    align = data.get("text_align")
    out["text_align"] = align if align in {"left", "center", "right"} else "center"
    out["lyrics_position"] = normalize_position(data.get("lyrics_position"))
    out["title_position"] = normalize_position(data.get("title_position"), STACK_WITH_LYRICS, allow_stack=True)
    out["section_position"] = normalize_position(data.get("section_position"), STACK_WITH_LYRICS, allow_stack=True)
    for k in ("text_color", "title_color", "section_color", "background_color", "font_family", "title_font_family", "section_font_family"):
        out[k] = str(data.get(k) or getattr(defaults, k, ""))
    return out


def load_settings(path: Path | None = None) -> AppSettings:
    target = path or settings_path()
    defaults = _defaults()
    if not target.exists():
        save_settings(defaults, target)
        return defaults
    try:
        raw: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return defaults
    if not isinstance(raw, dict):
        return defaults
    data = asdict(defaults)

    for key in data:
        if key in raw and raw[key] is not None and key not in {"secondary_display"}:
            data[key] = raw[key]

    data["server_port"] = _clamp_int(data.get("server_port"), defaults.server_port, 1, 65535)
    data["server_host"] = str(data.get("server_host") or defaults.server_host).strip() or defaults.server_host
    data["default_lines_per_slide"] = _clamp_int(data.get("default_lines_per_slide"), defaults.default_lines_per_slide, 0, 12)
    data["db_path"] = str(data.get("db_path") or "")
    data["window_width"] = _clamp_int(data.get("window_width"), defaults.window_width, 800, 4000)
    data["window_height"] = _clamp_int(data.get("window_height"), defaults.window_height, 600, 3000)
    data["theme"] = str(data.get("theme") or defaults.theme)

    primary_values = normalize_display_values({k: data[k] for k in DISPLAY_CONFIG_KEYS}, defaults)
    for key, value in primary_values.items():
        data[key] = value

    # Legacy settings files have no secondary_display: seed the second output from
    # the primary look so it works immediately and can then be customized.
    raw_secondary = raw.get("secondary_display")
    if isinstance(raw_secondary, dict):
        secondary_source = raw_secondary
    else:
        secondary_source = primary_values
    secondary_values = normalize_display_values(secondary_source, DisplaySettings())
    data["secondary_display"] = DisplaySettings(**secondary_values)

    data["secondary_enabled"] = _coerce_bool(raw.get("secondary_enabled"), defaults.secondary_enabled)
    data["presentation_show_primary_preview"] = _coerce_bool(
        raw.get("presentation_show_primary_preview"), defaults.presentation_show_primary_preview
    )
    data["presentation_show_secondary_preview"] = _coerce_bool(
        raw.get("presentation_show_secondary_preview"), defaults.presentation_show_secondary_preview
    )
    for key in ("pip_open", "pip_compact", "pip_always_on_top", "pip_schedule_expanded", "pip_slide_expanded"):
        data[key] = _coerce_bool(raw.get(key), getattr(defaults, key))
    # Accordion: never restore both panels expanded (legacy configs had both true).
    if data["pip_schedule_expanded"] and data["pip_slide_expanded"]:
        data["pip_schedule_expanded"] = False
    data["pip_x"] = _clamp_int(raw.get("pip_x"), defaults.pip_x, -1, 10000)
    data["pip_y"] = _clamp_int(raw.get("pip_y"), defaults.pip_y, -1, 10000)
    data["pip_width"] = _clamp_int(raw.get("pip_width"), defaults.pip_width, 220, 900)
    data["pip_height"] = _clamp_int(raw.get("pip_height"), defaults.pip_height, 160, 1200)
    data["pip_opacity"] = _clamp_int(raw.get("pip_opacity"), defaults.pip_opacity, 50, 100)
    return AppSettings(**data)


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")


def display_config_from_settings(settings: AppSettings, display: str = "primary") -> dict[str, Any]:
    """Return the normalized display-appearance config for ``primary`` or ``secondary``."""
    if display == "secondary":
        secondary = settings.secondary_display
        return normalize_display_values(asdict(secondary), DisplaySettings())
    return normalize_display_values({k: getattr(settings, k) for k in DISPLAY_CONFIG_KEYS}, DisplaySettings())


def display_configs_from_settings(settings: AppSettings) -> dict[str, dict[str, Any]]:
    return {
        "primary": display_config_from_settings(settings, "primary"),
        "secondary": display_config_from_settings(settings, "secondary"),
    }
