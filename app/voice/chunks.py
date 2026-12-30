"""Splits long text at natural places, and joins the recordings again."""
import re
from pathlib import Path

from ..media import ffmpeg
from ..media.probe import audio_length

BEST = 2500     # long enough for a natural flow, short enough to show progress


def split(text: str, longest: int) -> list[str]:
    """Paragraphs first, then sentences, then words. Joining the parts gives the text back."""
    limit = min(BEST, longest)
    parts, rest = [], text.strip()
    while len(rest) > limit:
        window = rest[:limit]
        cut = 0
        for pattern in (r"\n\s*\n", r"[.!?…][\"'”’)\]]*\s+", r"[,;:]\s+", r"\s+"):
            ends = [m.end() for m in re.finditer(pattern, window)]
            if ends and ends[-1] > limit * 0.4:
                cut = ends[-1]
                break
        cut = cut or limit
        parts.append(rest[:cut])
        rest = rest[cut:]
    if rest.strip():
        parts.append(rest)
    return parts


def join(files: list[Path], output: Path, token) -> float:
    """Put the MP3 parts behind each other without encoding them again. Returns the length in seconds."""
    if len(files) == 1:
        files[0].replace(output)
    else:
        folder = output.parent
        listing = folder / f"{output.stem}.txt"
        listing.write_text("".join(f"file '{f.name}'\n" for f in files), encoding="utf-8")
        temporary = folder / f"{output.stem}.joined.mp3"
        try:
            ffmpeg.run(["-f", "concat", "-safe", "1", "-i", listing.name, "-c", "copy", temporary.name], token, folder)
            temporary.replace(output)
        finally:
            listing.unlink(missing_ok=True)
            temporary.unlink(missing_ok=True)
    return audio_length(output)
