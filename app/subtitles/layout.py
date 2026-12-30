"""Decides line breaks and positions.

frontend/src/studio/layout.js does exactly the same in the browser with the same font measurements.
That is why the exported video looks like the preview. Always change both files together.
"""
import functools
import json
import math
from pathlib import Path

METRICS_FILE = Path(__file__).resolve().parent.parent / "static" / "fonts" / "metrics.json"
LINE_HEIGHT = 1.24        # all of these are multiples of the font size
BASELINE = 0.35
PAD_X, PAD_Y, RADIUS = 0.36, 0.10, 0.18
SIDE_MARGIN, EDGE_MARGIN = 0.06, 0.04   # share of the video size


@functools.lru_cache(maxsize=1)
def metrics() -> dict:
    return json.loads(METRICS_FILE.read_text(encoding="utf-8"))


def variant(style: dict) -> str:
    return (("Bold" if style["bold"] else "") + ("Italic" if style["italic"] else "")) or "Regular"


def _measure(text: str, widths: dict) -> int:
    return sum(widths.get(ch, 1000 if ord(ch) > 0x2E80 else 600) for ch in text)


def _greedy(words: list, limit: int, space: int) -> list:
    lines, line, used = [], [], 0
    for text, width in words:
        extra = width if not line else used + space + width
        if line and extra > limit:
            lines.append((" ".join(line), used))
            line, used = [text], width
        else:
            line.append(text)
            used = extra
    lines.append((" ".join(line), used))
    return lines


def wrap(text: str, widths: dict, limit: int) -> list:
    """Use as few lines as possible, then make those lines about equally long."""
    result = []
    for paragraph in text.split("\n"):
        words = []
        for word in paragraph.split():
            while _measure(word, widths) > limit and len(word) > 1:   # a word wider than the video
                size = len(word) - 1
                while size > 1 and _measure(word[:size], widths) > limit:
                    size -= 1
                words.append((word[:size], _measure(word[:size], widths)))
                word = word[size:]
            words.append((word, _measure(word, widths)))
        if not words:
            continue
        space = _measure(" ", widths)
        lines = _greedy(words, limit, space)
        if len(lines) > 1:
            low, high = max(w for _, w in words), limit
            while low < high:
                middle = (low + high) // 2
                if len(_greedy(words, middle, space)) <= len(lines):
                    high = middle
                else:
                    low = middle + 1
            lines = _greedy(words, low, space)
        result.extend(lines)
    return result


def layout(text: str, style: dict, width: int, height: int) -> dict | None:
    font = metrics()[style["font"]][variant(style)]
    scale = min(width, height) / 1080
    em = style["size"] * scale
    if style["uppercase"]:
        text = text.upper()
    pad = PAD_X * em if style["bgOpacity"] > 0 else 0.0
    side = SIDE_MARGIN * width
    limit = math.floor((width - 2 * side - 2 * pad) / em * 1000)
    lines = wrap(text, font["widths"], max(limit, 1))
    if not lines:
        return None
    line_height, pad_y = LINE_HEIGHT * em, PAD_Y * em
    block_width = max(w for _, w in lines) * em / 1000
    block_height = len(lines) * line_height + 2 * pad_y
    edge = EDGE_MARGIN * height
    top = edge + (height - 2 * edge - block_height) * style["y"] / 100
    top = max(0.0, min(top, height - block_height))
    x = {"left": side + pad, "center": width / 2, "right": width - side - pad}[style["align"]]
    left = {"left": x, "center": x - block_width / 2, "right": x - block_width}[style["align"]]
    return {
        "em": em, "scale": scale, "x": x,
        "ascent": font["ascent"] * em / 1000, "descent": font["descent"] * em / 1000,
        "lines": [{"text": t, "baseline": top + pad_y + (i + 0.5) * line_height + BASELINE * em} for i, (t, _) in enumerate(lines)],
        "box": {"x": left - pad, "y": top, "w": block_width + 2 * pad, "h": block_height, "r": RADIUS * em},
    }
