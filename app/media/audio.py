"""Extracts the audio in the form Whisper expects, and reads it in small pieces."""
import wave
from pathlib import Path

import numpy as np

from . import ffmpeg

RATE = 16000


def extract(source: Path, out: Path, info, normalize: bool, denoise: bool, token, on_progress):
    """16 kHz mono WAV. `first_pts=0` adds silence if the audio starts late, so timing stays in sync."""
    filters = ["aresample=16000:async=1:first_pts=0", "highpass=f=70"]
    if denoise:
        filters.append("afftdn=nr=12:nf=-30:tn=1")
    if normalize:
        # Evens out quiet and loud speakers. The small max gain keeps silence from becoming noise.
        filters.append("dynaudnorm=f=250:g=15:m=8:p=0.9")
    ffmpeg.run(
        ["-protocol_whitelist", "file", "-i", source.resolve(), "-map", f"0:{info.audio_index}", "-vn", "-sn",
         "-dn", "-af", ",".join(filters), "-ac", "1", "-ar", RATE, "-c:a", "pcm_s16le", out.name],
        token, out.parent, info.duration, on_progress,
    )


def length(path: Path) -> float:
    with wave.open(str(path), "rb") as wav:
        return wav.getnframes() / RATE


def read(path: Path, start: float, end: float) -> np.ndarray:
    """Only this part of the file is loaded, so long videos don't fill up memory."""
    with wave.open(str(path), "rb") as wav:
        first = min(int(start * RATE), wav.getnframes())
        wav.setpos(first)
        raw = wav.readframes(max(0, int(end * RATE) - first))
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
