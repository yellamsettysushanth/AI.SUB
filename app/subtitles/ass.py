"""Writes the ASS file that FFmpeg draws onto the video."""
from .layout import layout

SHADOW_OPACITY = 0.6


def _color(hex_color: str) -> str:
    return f"&H{hex_color[5:7]}{hex_color[3:5]}{hex_color[1:3]}&".upper()


def _alpha(opacity: float) -> str:
    return f"&H{round((1 - opacity) * 255):02X}&"


def _time(seconds: float) -> str:
    cs = round(max(0.0, seconds) * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _escape(text: str) -> str:
    """Make { } and \\ plain characters, so subtitle text can never act as a formatting command."""
    return text.replace("\\", "\\\u2060").replace("{", "\\{").replace("}", "\\}")


def _rounded_box(box: dict) -> str:
    """Drawing commands for a rounded rectangle, in 1/8 pixels."""
    w, h, r = (round(box[k] * 8) for k in "whr")
    r = min(r, w // 2, h // 2)
    k = round(r * 0.448)
    return (f"m {r} 0 l {w - r} 0 b {w - k} 0 {w} {k} {w} {r} l {w} {h - r} b {w} {h - k} {w - k} {h} {w - r} {h} "
            f"l {r} {h} b {k} {h} 0 {h - k} 0 {h - r} l 0 {r} b 0 {k} {k} 0 {r} 0")


def family(font: str) -> str:
    """The bundled fonts have their own names, so another version on the computer is never used by mistake."""
    return font if font == "Arial" else f"AISUB {font}"


def build_ass(segments: list, style: dict, width: int, height: int) -> str:
    out = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "YCbCr Matrix: None", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: Text,{family(style['font'])},50,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,"
        f"{-1 if style['bold'] else 0},{-1 if style['italic'] else 0},0,0,100,100,0,0,1,0,0,7,0,0,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    anchor = {"left": 7, "center": 8, "right": 9}[style["align"]]
    for segment in segments:
        place = layout(segment["text"], style, width, height)
        if not place:
            continue
        times = f"{_time(segment['start'])},{_time(segment['end'])}"
        if style["bgOpacity"] > 0:
            box = place["box"]
            out.append(f"Dialogue: 0,{times},Text,,0,0,0,,{{\\an7\\pos({box['x']:.2f},{box['y']:.2f})\\bord0\\shad0"
                       f"\\1c{_color(style['bgColor'])}\\1a{_alpha(style['bgOpacity'] / 100)}\\p4}}{_rounded_box(box)}")
        size = place["ascent"] + place["descent"]       # ASS measures fonts by line height
        tags = (f"\\fs{size:.3f}\\1c{_color(style['color'])}\\3c{_color(style['outlineColor'])}"
                f"\\bord{style['outlineWidth'] * place['scale']:.2f}\\shad{style['shadow'] * place['scale']:.2f}"
                f"\\4c&H000000&\\4a{_alpha(SHADOW_OPACITY)}")
        for line in place["lines"]:
            y = line["baseline"] - place["ascent"]
            out.append(f"Dialogue: 1,{times},Text,,0,0,0,,{{\\an{anchor}\\pos({place['x']:.2f},{y:.2f}){tags}}}{_escape(line['text'])}")
    return "\n".join(out) + "\n"
