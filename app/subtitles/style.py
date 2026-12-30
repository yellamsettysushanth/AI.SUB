"""Subtitle looks: the five presets, the allowed values, and their validation."""
import re

from ..errors import AppError

FONTS = ("Arial", "Roboto", "Inter", "Montserrat")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")

# Sizes are in pixels for a 1080p video and scale with the real size.
# y is the vertical position: 0 is the top, 50 the center and 100 the bottom.
DEFAULT = {
    "preset": "classic-white", "font": "Arial", "size": 52, "color": "#FFFFFF", "bold": False, "italic": False,
    "uppercase": False, "align": "center", "bgColor": "#000000", "bgOpacity": 0,
    "outlineColor": "#000000", "outlineWidth": 3, "shadow": 2, "y": 96,
}
PRESETS = [
    {"id": "classic-white", "name": "Classic White", "style": {**DEFAULT}},
    {"id": "bold-yellow", "name": "Bold Yellow",
     "style": {**DEFAULT, "preset": "bold-yellow", "font": "Roboto", "size": 60, "color": "#FFD60A", "bold": True,
               "outlineWidth": 5, "shadow": 0}},
    {"id": "minimal-white", "name": "Minimal White",
     "style": {**DEFAULT, "preset": "minimal-white", "font": "Inter", "size": 44, "outlineWidth": 0, "shadow": 0,
               "bgOpacity": 60}},
    {"id": "modern-creator", "name": "Modern Creator",
     "style": {**DEFAULT, "preset": "modern-creator", "font": "Montserrat", "size": 56, "bold": True, "outlineWidth": 0,
               "shadow": 0, "bgColor": "#7C5CFC", "bgOpacity": 100, "y": 88}},
    {"id": "youtube-shorts", "name": "YouTube Shorts Style",
     "style": {**DEFAULT, "preset": "youtube-shorts", "font": "Montserrat", "size": 78, "bold": True, "uppercase": True,
               "outlineWidth": 8, "shadow": 4, "y": 68}},
]
RANGES = {"size": (16, 200), "bgOpacity": (0, 100), "outlineWidth": (0, 20), "shadow": (0, 20), "y": (0, 100)}


def default_for(width: int, height: int) -> dict:
    """Vertical videos keep the bottom free, because apps put their buttons there."""
    return {**DEFAULT, "size": 62, "y": 80} if height > width * 1.2 else dict(DEFAULT)


def validate_style(raw) -> dict:
    if not isinstance(raw, dict):
        raise AppError("bad_style", "The subtitle style is missing.")
    style = dict(DEFAULT)
    preset = raw.get("preset", DEFAULT["preset"])
    style["preset"] = preset if preset in {p["id"] for p in PRESETS} else "custom"
    for key in DEFAULT:
        if key == "preset" or key not in raw:
            continue
        value = raw[key]
        if key == "font":
            valid = value in FONTS
        elif key == "align":
            valid = value in ("left", "center", "right")
        elif key in ("color", "bgColor", "outlineColor"):
            valid = isinstance(value, str) and bool(COLOR.match(value))
        elif key in ("bold", "italic", "uppercase"):
            valid = isinstance(value, bool)
        else:
            low, high = RANGES[key]
            valid = isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high
        if not valid:
            raise AppError("bad_style", f"The value for {key} is not allowed.")
        style[key] = value
    return style
