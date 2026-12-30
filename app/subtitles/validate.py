"""Checks subtitles sent by the browser before they are saved or exported."""
import math
import re

from ..errors import AppError

MAX_SEGMENTS, MAX_TEXT, MIN_LENGTH = 20000, 1000, 0.05
CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_segments(raw, duration: float) -> list[dict]:
    if not isinstance(raw, list) or len(raw) > MAX_SEGMENTS:
        raise AppError("bad_subtitles", "The subtitle list is missing or too long.")
    result, seen = [], set()
    for number, item in enumerate(raw, 1):
        def fail(problem):
            raise AppError("bad_subtitles", f"Subtitle {number}: {problem}", 422, {"index": number - 1})

        if not isinstance(item, dict):
            fail("not readable.")
        start, end, text = item.get("start"), item.get("end"), item.get("text")
        if not (_number(start) and _number(end)):
            fail("the start and end must be times.")
        if start < 0 or end > duration + 0.5:
            fail("the time is outside the video.")
        if end - start < MIN_LENGTH - 1e-6:
            fail("the end must be after the start.")
        if not isinstance(text, str) or len(text) > MAX_TEXT:
            fail(f"the text can have up to {MAX_TEXT} characters.")
        ident = item.get("id")
        if not isinstance(ident, str) or not re.fullmatch(r"[\w-]{1,40}", ident) or ident in seen:
            fail("the id is missing or used twice.")
        seen.add(ident)
        words = []
        for w in item.get("words") or []:
            if not (isinstance(w, dict) and isinstance(w.get("t"), str) and _number(w.get("s")) and _number(w.get("e"))):
                words = []
                break
            words.append({"t": w["t"][:100], "s": w["s"], "e": w["e"]})
        confidence = item.get("confidence")
        review = item.get("review") if isinstance(item.get("review"), list) else []
        result.append({
            "id": ident, "start": round(float(start), 3), "end": round(min(float(end), duration), 3),
            "text": CONTROL.sub("", text.replace("\r\n", "\n")), "words": words[:300],
            "confidence": confidence if _number(confidence) and 0 <= confidence <= 1 else None,
            "review": [str(r)[:200] for r in review[:5]],
        })
    result.sort(key=lambda s: s["start"])
    for before, after in zip(result, result[1:]):
        if after["start"] < before["end"] - 0.002:
            raise AppError("overlap", "Two subtitles overlap in time. Change their start or end.", 422,
                           {"ids": [before["id"], after["id"]]})
    return result
