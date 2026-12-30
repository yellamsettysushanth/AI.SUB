"""Finds where people speak, draws the waveform and splits long audio at quiet moments."""
from pathlib import Path

import numpy as np

from ..media import audio

BLOCK = 120.0           # seconds analysed at a time
PEAKS_PER_SECOND = 20


def analyze(path: Path, token, on_progress, threshold: float = 0.45) -> tuple[list, list]:
    """Returns speech regions [(start, end)] and waveform peaks from 0 to 100."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    options = VadOptions(threshold=threshold, min_speech_duration_ms=120, min_silence_duration_ms=400, speech_pad_ms=200)
    total = audio.length(path)
    regions, peaks, start = [], [], 0.0
    while start < total:
        token.check()
        samples = audio.read(path, start, start + BLOCK)
        if not len(samples):
            break
        for item in get_speech_timestamps(samples, options):
            begin, end = start + item["start"] / audio.RATE, start + item["end"] / audio.RATE
            if regions and begin - regions[-1][1] < 0.3:   # speech that continues across two blocks
                regions[-1] = (regions[-1][0], end)
            else:
                regions.append((begin, end))
        size = audio.RATE // PEAKS_PER_SECOND
        padded = np.pad(np.abs(samples), (0, -len(samples) % size))
        peaks.extend(int(v) for v in np.minimum(100, padded.reshape(-1, size).max(axis=1) * 100))
        start += BLOCK
        on_progress(min(1.0, start / total))
    return regions, peaks


def plan_chunks(regions: list, peaks: list, target: float = 300.0, longest: float = 600.0) -> list:
    """Split into parts of about 5 minutes, cutting only where nobody is speaking."""
    if not regions:
        return []
    chunks, start, previous_end = [], max(0.0, regions[0][0] - 0.3), regions[0][0]
    for begin, end in regions:
        if previous_end - start >= target and begin - previous_end >= 0.4:
            chunks.append((start, previous_end + 0.3 if begin - previous_end > 0.6 else (begin + previous_end) / 2))
            start = begin - 0.3 if begin - previous_end > 0.6 else chunks[-1][1]
        while end - start > longest:                       # nobody pauses: cut at the quietest moment
            low, high = int((start + target) * PEAKS_PER_SECOND), int((start + longest) * PEAKS_PER_SECOND)
            window = peaks[low:high]
            cut = (low + window.index(min(window))) / PEAKS_PER_SECOND if window else start + target
            chunks.append((start, cut))
            start = cut
        previous_end = end
    chunks.append((start, previous_end + 0.3))
    return chunks


def overlap(start: float, end: float, regions: list) -> float:
    """How much of a time range contains speech, from 0 to 1."""
    if end <= start:
        return 0.0
    covered = sum(max(0.0, min(end, b) - max(start, a)) for a, b in regions if a < end and b > start)
    return covered / (end - start)
