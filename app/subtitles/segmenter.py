"""Turns Whisper's words into readable subtitles and flags the ones worth checking."""
import re

from ..transcription.speech import overlap

ENDS_SENTENCE = re.compile(r"[.!?…][\"'”’)\]]*$")
ENDS_CLAUSE = re.compile(r"[,;:—–][\"'”’)\]]*$")
ABBREVIATION = re.compile(r"^(mr|mrs|ms|dr|prof|sr|jr|st|vs|etc|e\.g|i\.e|no|vol|dept|inc|ltd|co|a\.m|p\.m|u\.s|u\.k|[a-z])\.$", re.I)
JOINERS = {"and", "but", "or", "so", "because", "that", "which", "who", "when", "where", "while", "if", "then", "than", "to", "for", "with"}
WEAK_ENDINGS = {"a", "an", "the", "of", "to", "in", "on", "at", "my", "your", "his", "her", "our", "their", "its",
                "is", "are", "was", "and", "or", "but", "i", "for", "with", "very"}
# Lines Whisper is known to invent over silence or music. Only removed when the model was also unsure.
INVENTED = {"thank you", "thanks for watching", "thank you for watching", "thank you so much for watching",
            "please subscribe", "subscribe", "see you next time", "see you in the next video", "bye", "bye bye", "you",
            "like and subscribe", "subtitles by the amaraorg community"}

LONGEST = 7.0           # seconds one subtitle may stay on screen
SHORTEST = 0.9
PAUSE = 1.0             # a pause this long always starts a new subtitle


def normal(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()


def max_chars(width: int, height: int) -> int:
    """Vertical videos have room for less text."""
    ratio = width / max(1, height)
    return 84 if ratio > 1.2 else 60 if ratio > 0.8 else 40


def build(segments: list, regions: list, width: int, height: int, duration: float) -> list[dict]:
    limit = max_chars(width, height)
    cues = []
    for words, info in _sentences([s for s in segments if not _invented(s, regions)]):
        for part in _split(words, limit):
            cues.append(_cue(part, info))
    return _finish(_drop_repeats(cues), duration)


def _invented(segment, regions) -> bool:
    """True when the text was most likely made up during silence or music."""
    if not segment.words or not normal(segment.text):
        return True
    speech = overlap(segment.start, segment.end, regions)
    confidence = sum(w.prob for w in segment.words) / len(segment.words)
    unsure = segment.no_speech_prob > 0.6 or segment.avg_logprob < -1.0
    if speech < 0.1 and unsure:
        return True
    return normal(segment.text) in INVENTED and (confidence < 0.5 or speech < 0.3 or segment.no_speech_prob > 0.6)


def _sentences(segments):
    """Join words across Whisper's own segments, then cut at sentence ends and long pauses."""
    words = []
    for segment in segments:
        info = {"logprob": segment.avg_logprob, "ratio": segment.compression_ratio}
        for word in segment.words:
            text = word.text.strip()
            if not text:
                continue
            start, end = word.start, max(word.end, word.start + 0.02)
            # Whisper sometimes stretches a word over the silence next to it.
            longest = 0.6 + 0.08 * len(text)
            if end - start > longest:
                after_pause = not words or start - words[-1][0]["end"] > 0.2 or ENDS_SENTENCE.search(words[-1][0]["text"])
                start, end = (end - longest, end) if after_pause else (start, start + longest)
            glued = bool(words) and not word.text.startswith(" ") and words[-1][1] is info
            words.append(({"text": text, "start": start, "end": end, "prob": word.prob, "glued": glued}, info))

    current, infos = [], []
    for index, (word, info) in enumerate(words):
        current.append(word)
        infos.append(info)
        following = words[index + 1][0] if index + 1 < len(words) else None
        finished = ENDS_SENTENCE.search(word["text"]) and not ABBREVIATION.match(word["text"])
        if following is None or (finished and not following["glued"]) or following["start"] - word["end"] > PAUSE:
            yield current, {"logprob": min(i["logprob"] for i in infos), "ratio": max(i["ratio"] for i in infos)}
            current, infos = [], []


def _text(words) -> str:
    return "".join(("" if w["glued"] and i else " ") + w["text"] for i, w in enumerate(words)).strip()


def _split(words: list, limit: int) -> list[list]:
    """Keep a sentence whole if it fits. Otherwise cut at the most natural place near the middle."""
    length, seconds = len(_text(words)), words[-1]["end"] - words[0]["start"]
    if len(words) < 2 or (length <= limit and seconds <= LONGEST):
        return [words]
    parts = max(2, -(-length // limit), int(-(-seconds // LONGEST)))
    ideal = length / parts * (parts // 2)
    best, best_score = None, None
    position = 0
    for i in range(1, len(words)):
        position += len(words[i - 1]["text"]) + 1
        if words[i]["glued"]:
            continue
        before, after = words[i - 1], words[i]
        score = -abs(position - ideal) / length * 4
        score += 1.6 if ENDS_CLAUSE.search(before["text"]) else 0
        score += min(1.0, max(0.0, after["start"] - before["end"])) * 2
        score += 0.6 if normal(after["text"]) in JOINERS else 0
        score -= 0.8 if normal(before["text"]) in WEAK_ENDINGS else 0
        if best_score is None or score > best_score:
            best, best_score = i, score
    if best is None:
        return [words]
    return _split(words[:best], limit) + _split(words[best:], limit)


def _cue(words: list, info: dict) -> dict:
    confidence = sum(w["prob"] for w in words) / len(words)
    text = _text(words)
    seconds = max(0.1, words[-1]["end"] - words[0]["start"])
    unsure = [w["text"].strip(".,!?;:\"'") for w in words if w["prob"] < 0.4 and len(normal(w["text"])) > 2]
    reasons = []
    if confidence < 0.65 or info["logprob"] < -0.9:
        reasons.append("The model was unsure about this line")
    elif unsure:
        reasons.append("Check: " + ", ".join(unsure[:4]))
    if info["ratio"] > 2.4:
        reasons.append("This part may repeat itself")
    if len(text) / seconds > 32:
        reasons.append("A lot of text for a short time, so check the timing")
    return {
        "start": words[0]["start"], "end": words[-1]["end"], "text": text,
        "confidence": round(confidence, 3), "review": reasons,
        "words": [{"t": ("" if w["glued"] and i else " ") + w["text"], "s": round(w["start"], 3), "e": round(w["end"], 3)}
                  for i, w in enumerate(words)],
    }


def _drop_repeats(cues: list[dict]) -> list[dict]:
    """Remove lines the model repeated by mistake. People do repeat themselves, so clear repeats stay."""
    kept = []
    for cue in cues:
        same = kept and normal(kept[-1]["text"]) == normal(cue["text"]) and cue["start"] - kept[-1]["end"] < 2
        if same and len(normal(cue["text"]).split()) >= 3:
            rushed = cue["end"] - cue["start"] < 0.05 * len(cue["text"]) / 2
            if cue["confidence"] < 0.6 or rushed:
                kept[-1]["end"] = max(kept[-1]["end"], cue["end"] if not rushed else kept[-1]["end"])
                continue
            cue["review"].append("Same text as the line before")
        kept.append(cue)
    return kept


def _finish(cues: list[dict], duration: float) -> list[dict]:
    """Stay on screen long enough to read, without ever overlapping the next line."""
    cues.sort(key=lambda c: c["start"])
    result = []
    for i, cue in enumerate(cues):
        start = max(cue["start"], result[-1]["end"] if result else 0.0)
        limit = cues[i + 1]["start"] if i + 1 < len(cues) else duration
        end = min(max(cue["end"] + 0.15, start + SHORTEST), max(limit, start + 0.1), duration)
        if limit - end < 0.12:                        # avoid a flicker between two lines
            end = min(limit, duration)
        if end - start < 0.05:
            continue
        result.append({**cue, "id": f"s{len(result) + 1}", "start": round(start, 3), "end": round(end, 3)})
    return result
