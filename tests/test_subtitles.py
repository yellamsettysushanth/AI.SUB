"""Rules for making, checking and placing subtitles."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.errors import AppError
from app.subtitles.ass import build_ass
from app.subtitles.layout import layout
from app.subtitles.segmenter import build
from app.subtitles.style import DEFAULT, PRESETS, validate_style
from app.subtitles.validate import validate_segments
from app.transcription.engine import Segment, Word
from app.transcription.speech import plan_chunks

ROOT = Path(__file__).resolve().parent.parent


def speech(text, start=0.0, step=0.3, prob=0.95, logprob=-0.2, no_speech=0.01, pauses=None):
    words, t = [], start
    for i, word in enumerate(text.split()):
        t += (pauses or {}).get(i, 0)
        words.append(Word(" " + word, t, t + step * 0.9, prob))
        t += step
    return Segment(start, words[-1].end, text, logprob, no_speech, 1.2, words)


def make(segments, regions=((0, 1000),), size=(1920, 1080), duration=1000):
    return build(segments, list(regions), *size, duration)


def test_sentences_become_separate_subtitles():
    assert [c["text"] for c in make([speech("Hello there. How are you today?")])] == ["Hello there.", "How are you today?"]


def test_abbreviations_do_not_end_a_sentence():
    assert [c["text"] for c in make([speech("I met Dr. Smith at 3.5 miles.")])] == ["I met Dr. Smith at 3.5 miles."]


def test_a_long_pause_starts_a_new_subtitle():
    assert [c["text"] for c in make([speech("I was thinking we should go", pauses={3: 1.5})])] == ["I was thinking", "we should go"]


def test_a_sentence_across_two_whisper_segments_stays_together():
    cues = make([speech("We are going to the", 0), speech("big park tomorrow.", 1.5)])
    assert [c["text"] for c in cues] == ["We are going to the big park tomorrow."]


def test_long_sentences_are_cut_at_a_comma():
    cues = make([speech("When the weather is finally good enough for all of us to travel, we will go to the mountains and stay there for a week.", step=0.2)])
    assert cues[0]["text"].endswith("travel,")
    assert all(len(c["text"]) <= 84 for c in cues)


def test_vertical_videos_get_shorter_subtitles():
    cues = make([speech("This is a fairly long sentence that would fill the whole screen of a phone.")], size=(1080, 1920))
    assert len(cues) > 1 and all(len(c["text"]) <= 40 for c in cues)


def test_subtitles_never_overlap():
    cues = make([speech("One. Two. Three. Four. Five. Six.", step=0.4), speech("Seven. Eight.", 2.5)])
    assert all(a["end"] <= b["start"] for a, b in zip(cues, cues[1:]))
    assert all(c["end"] > c["start"] for c in cues)


def test_invented_text_during_silence_is_removed():
    cues = make([speech("Real words are here."), speech("Thanks for watching!", 50, prob=0.3, no_speech=0.9)], regions=[(0, 5)])
    assert [c["text"] for c in cues] == ["Real words are here."]


def test_a_real_thank_you_is_kept():
    assert [c["text"] for c in make([speech("Thank you.")])] == ["Thank you."]


def test_repeated_lines_are_removed_only_when_doubtful():
    line = "We have to go now."
    assert len(make([speech(line, 0), speech(line, 2, prob=0.4)])) == 1
    assert len(make([speech(line, 0), speech(line, 2)])) == 2


def test_uncertain_lines_are_flagged():
    good, bad = make([speech("This is clear."), speech("This is mumbled.", 5, prob=0.4)])
    assert good["review"] == [] and bad["review"]
    assert good["confidence"] == 0.95                       # the model's own number, not an invented one


def test_long_audio_is_cut_between_words():
    regions = [(i * 10.0, i * 10.0 + 9) for i in range(120)]   # 20 minutes, a pause every 10 seconds
    chunks = plan_chunks(regions, [50] * 24000)
    assert len(chunks) >= 3 and all(b - a <= 600 for a, b in chunks)
    for a, b in regions:
        assert any(start <= a and b <= end for start, end in chunks)


# ---------- checking what the browser sends ----------
def seg(ident, start, end, text="Hi"):
    return {"id": ident, "start": start, "end": end, "text": text}


@pytest.mark.parametrize("bad", [
    [seg("a", 5, 4)], [seg("a", -1, 4)], [seg("a", 0, 99)], [seg("a", 0, 2), seg("a", 3, 4)],
    [seg("a", 0, 2), seg("b", 1.5, 3)], [seg("a", float("nan"), 2)], [seg("a", 0, 2, 5)], "text", [None],
])
def test_bad_subtitles_are_refused(bad):
    with pytest.raises(AppError):
        validate_segments(bad, 10)


def test_good_subtitles_are_sorted():
    assert [s["id"] for s in validate_segments([seg("b", 2, 3), seg("a", 0, 2)], 10)] == ["a", "b"]


@pytest.mark.parametrize("change", [{"font": "Comic Sans"}, {"color": "red"}, {"size": 9999}, {"bold": "yes"}, {"y": True}])
def test_bad_styles_are_refused(change):
    with pytest.raises(AppError):
        validate_style({**DEFAULT, **change})


# ---------- the file FFmpeg draws ----------
def test_text_can_not_act_as_a_command():
    out = build_ass([seg("a", 0, 1, r"{\pos(0,0)}\Nhack")], DEFAULT, 1920, 1080)
    assert r"\{" in out and "\\pos(0,0)" not in out and "\\Nhack" not in out


@pytest.mark.parametrize("size", [(1920, 1080), (1080, 1920), (1080, 1080), (640, 360)])
@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p["id"])
def test_text_stays_inside_the_picture(preset, size):
    text = "This is a rather long subtitle that has to be wrapped on every kind of screen"
    place = layout(text, preset["style"], *size)
    box = place["box"]
    assert box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["w"] <= size[0] and box["y"] + box["h"] <= size[1]


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_browser_and_export_use_the_same_layout():
    texts = ["Hello", "Now I want to return to the conservation of mechanical energy.", "Line one\nline two is longer than line one",
             "Donaudampfschifffahrtsgesellschaftskapitaensmuetzenabzeichenverordnungen", "Café – naïve “quotes” 😀 日本語", "  spaces   everywhere "]
    cases = [[t, {**p["style"], "align": a, "italic": a == "left"}, w, h] for t in texts for p in PRESETS
             for a in ("left", "center", "right") for w, h in ((1920, 1080), (1080, 1920), (720, 720))]
    script = """
      import fs from "node:fs";
      globalThis.fetch = async () => ({ json: async () => JSON.parse(fs.readFileSync("app/static/fonts/metrics.json", "utf8")) });
      const { layout, loadMetrics } = await import("data:text/javascript," + encodeURIComponent(fs.readFileSync("frontend/src/studio/layout.js", "utf8")));
      await loadMetrics();
      console.log(JSON.stringify(JSON.parse(fs.readFileSync(0, "utf8")).map((c) => layout(...c))));
    """
    result = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(cases), capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=True)
    for case, theirs in zip(cases, json.loads(result.stdout), strict=True):
        ours = layout(*case)
        assert [x["text"] for x in ours["lines"]] == [x["text"] for x in theirs["lines"]]
        assert [x["baseline"] for x in ours["lines"]] == pytest.approx([x["baseline"] for x in theirs["lines"]])
        assert ours["box"] == pytest.approx(theirs["box"])


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_random_edits_always_give_valid_subtitles():
    start = [{"id": f"s{i}", "start": i * 4.0, "end": i * 4.0 + 3 + i % 2, "text": f"line {i} with some words", "confidence": 0.9, "review": [],
              "words": [{"t": f" {w}", "s": i * 4.0 + k * 0.5, "e": i * 4.0 + k * 0.5 + 0.4} for k, w in enumerate(f"line {i} with some words".split())]} for i in range(24)]
    job = json.dumps({"segments": start, "duration": 97.5, "seed": 7919})
    result = subprocess.run(["node", str(ROOT / "tests" / "editor_fuzz.mjs")], input=job, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    states = json.loads(result.stdout)
    assert len(states) == 4000
    for segments in states:
        validate_segments(segments, 97.5)                    # raises if anything overlaps or leaves the video
