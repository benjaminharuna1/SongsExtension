from __future__ import annotations

import json
from dataclasses import asdict, dataclass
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
class AppSettings:
    db_path: str = ""
    window_width: int = 1280
    window_height: int = 800
    theme: str = "dark"
    server_host: str = "127.0.0.1"
    server_port: int = 8765

    # Live display / vMix browser output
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
    data = asdict(defaults)
    for key in data:
        if key in raw and raw[key] is not None:
            data[key] = raw[key]
    data["server_port"] = _clamp_int(data.get("server_port"), defaults.server_port, 1, 65535)
    data["server_host"] = str(data.get("server_host") or defaults.server_host).strip() or defaults.server_host
    data["title_font_size_px"] = _clamp_int(data.get("title_font_size_px"), defaults.title_font_size_px, 10, 200)
    data["section_font_size_px"] = _clamp_int(data.get("section_font_size_px"), defaults.section_font_size_px, 10, 200)
    data["lyrics_font_size_px"] = _clamp_int(data.get("lyrics_font_size_px"), defaults.lyrics_font_size_px, 10, 300)
    data["default_lines_per_slide"] = _clamp_int(data.get("default_lines_per_slide"), defaults.default_lines_per_slide, 0, 12)
    for k in ("show_title", "show_section_label"):
        data[k] = _coerce_bool(data[k], getattr(defaults, k))
    data["target_width_px"] = _clamp_int(data.get("target_width_px"), defaults.target_width_px, 320, 7680)
    data["target_height_px"] = _clamp_int(data.get("target_height_px"), defaults.target_height_px, 240, 4320)
    for k in ("title_offset_x_pct", "section_offset_x_pct"):
        data[k] = _clamp_int(data.get(k), getattr(defaults, k), -45, 45)
    for k in ("safe_margin_top_pct", "safe_margin_right_pct", "safe_margin_bottom_pct", "safe_margin_left_pct"):
        data[k] = _clamp_int(data.get(k), getattr(defaults, k), 0, 45)
    if data.get("text_align") not in {"left", "center", "right"}:
        data["text_align"] = "center"
    data["lyrics_position"] = normalize_position(data.get("lyrics_position"))
    data["title_position"] = normalize_position(data.get("title_position"), STACK_WITH_LYRICS, allow_stack=True)
    data["section_position"] = normalize_position(data.get("section_position"), STACK_WITH_LYRICS, allow_stack=True)
    for k in ("text_color", "title_color", "section_color", "background_color", "font_family", "title_font_family", "section_font_family", "theme"):
        data[k] = str(data.get(k) or getattr(defaults, k))
    data["db_path"] = str(data.get("db_path") or "")
    data["window_width"] = _clamp_int(data.get("window_width"), defaults.window_width, 800, 4000)
    data["window_height"] = _clamp_int(data.get("window_height"), defaults.window_height, 600, 3000)
    return AppSettings(**data)


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")


def display_config_from_settings(settings: AppSettings) -> dict[str, Any]:
    return {
        "show_title": settings.show_title,
        "show_section_label": settings.show_section_label,
        "title_font_size_px": settings.title_font_size_px,
        "section_font_size_px": settings.section_font_size_px,
        "lyrics_font_size_px": settings.lyrics_font_size_px,
        "text_color": settings.text_color,
        "title_color": settings.title_color,
        "section_color": settings.section_color,
        "background_color": settings.background_color,
        "text_align": settings.text_align,
        "lyrics_position": normalize_position(settings.lyrics_position),
        "title_position": normalize_position(settings.title_position, STACK_WITH_LYRICS, allow_stack=True),
        "section_position": normalize_position(settings.section_position, STACK_WITH_LYRICS, allow_stack=True),
        "title_offset_x_pct": settings.title_offset_x_pct,
        "section_offset_x_pct": settings.section_offset_x_pct,
        "font_family": settings.font_family,
        "title_font_family": settings.title_font_family,
        "section_font_family": settings.section_font_family,
        "target_width_px": settings.target_width_px,
        "target_height_px": settings.target_height_px,
        "safe_margin_top_pct": settings.safe_margin_top_pct,
        "safe_margin_right_pct": settings.safe_margin_right_pct,
        "safe_margin_bottom_pct": settings.safe_margin_bottom_pct,
        "safe_margin_left_pct": settings.safe_margin_left_pct,
    }
