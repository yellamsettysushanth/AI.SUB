"""Checks that an upload really is a supported video and reads its details."""
import json
import logging
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from ..errors import AppError
from .ffmpeg import NO_WINDOW, require

log = logging.getLogger(__name__)

EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
MIME_TYPES = {
    "video/mp4", "video/quicktime", "video/x-matroska", "video/matroska", "video/x-msvideo", "video/avi",
    "video/msvideo", "video/vnd.avi", "video/webm", "application/x-matroska", "application/octet-stream", "",
}
# FFprobe's name for each container we accept. Anything else (playlists, images...) is refused.
FORMATS = {"mov", "mp4", "matroska", "webm", "avi"}
UNREADABLE = "This file is not a readable MP4, MOV, MKV, AVI or WEBM video."


@dataclass
class MediaInfo:
    duration: float
    width: int            # size as displayed, after rotation and pixel shape are applied
    height: int
    fps: float
    container: str
    video_codec: str
    pix_fmt: str
    audio_codec: str
    audio_channels: int
    video_index: int      # which stream in the file is the real video
    audio_index: int      # -1 when there is no audio
    hdr: bool
    square_pixels: bool
    clean_timeline: bool  # False when the length is missing or the clock starts late, which confuses players

    @property
    def has_audio(self):
        return self.audio_index >= 0

    def public(self):
        keep = ("duration", "width", "height", "fps", "video_codec", "audio_codec", "has_audio", "hdr")
        data = {**asdict(self), "has_audio": self.has_audio}
        return {k: data[k] for k in keep}


def check_signature(path: Path):
    """The first bytes must match a supported container, whatever the file is called."""
    with open(path, "rb") as f:
        head = f.read(16)
    is_mp4 = head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot")
    is_matroska = head[:4] == b"\x1a\x45\xdf\xa3"
    is_avi = head[:4] == b"RIFF" and head[8:11] == b"AVI"
    if not (is_mp4 or is_matroska or is_avi):
        raise AppError("invalid_file", UNREADABLE, 415)


def _ratio(text, default=0.0) -> float:
    try:
        a, _, b = str(text).replace(":", "/").partition("/")
        return float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError):
        return default


def probe(path: Path) -> MediaInfo:
    cmd = [require("ffprobe"), "-v", "error", "-protocol_whitelist", "file", "-print_format", "json",
           "-show_format", "-show_streams", str(path)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=120, creationflags=NO_WINDOW)
        data = json.loads(result.stdout or "{}")
    except (subprocess.TimeoutExpired, ValueError):
        raise AppError("invalid_file", UNREADABLE, 422)
    names = set(data.get("format", {}).get("format_name", "").split(","))
    streams = data.get("streams", [])
    videos = [s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")]
    if result.returncode != 0 or not names & FORMATS:
        log.warning("FFprobe rejected the file: %s", result.stderr[-500:])
        raise AppError("invalid_file", UNREADABLE, 422)
    if not videos:
        raise AppError("no_video", "This file has no video track.", 422)

    video = videos[0]
    audios = [s for s in streams if s.get("codec_type") == "audio" and s.get("codec_name")]
    audio = next((a for a in audios if a.get("disposition", {}).get("default")), audios[0] if audios else {})

    duration = _ratio(data["format"].get("duration")) or _ratio(video.get("duration"))
    has_duration = duration > 0
    if not has_duration:
        duration = _duration_from_packets(path)
    # Some recorders start their clock later than zero. MKV and WEBM then count that time as part of the length.
    starts_late = _ratio(data["format"].get("start_time")) if names & {"matroska", "webm"} else 0.0
    if 0.05 < starts_late < duration:
        duration -= starts_late
    if duration <= 0:
        raise AppError("bad_video", "The length of this video can't be read. The file may be damaged.", 422)

    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    if not width or not height:
        raise AppError("bad_video", "The picture size of this video can't be read.", 422)
    sar = _ratio(video.get("sample_aspect_ratio"), 1.0) or 1.0
    if abs(sar - 1) > 0.01:
        width = round(width * sar)
    rotation = next((abs(int(_ratio(d["rotation"]))) for d in video.get("side_data_list", []) if "rotation" in d), 0)
    if rotation % 180 == 90:
        width, height = height, width

    return MediaInfo(
        duration=round(duration, 3), width=width, height=height,
        fps=round(_ratio(video.get("avg_frame_rate")) or _ratio(video.get("r_frame_rate")), 3),
        container="mp4" if names & {"mp4", "mov"} else "avi" if "avi" in names else "matroska",
        video_codec=video.get("codec_name", "unknown"), pix_fmt=video.get("pix_fmt") or "",
        audio_codec=audio.get("codec_name", ""), audio_channels=int(audio.get("channels") or 0),
        video_index=int(video["index"]), audio_index=int(audio["index"]) if audio else -1,
        hdr=video.get("color_transfer") in ("smpte2084", "arib-std-b67"),
        square_pixels=abs(sar - 1) <= 0.01, clean_timeline=has_duration and starts_late <= 0.05,
    )


def _duration_from_packets(path: Path) -> float:
    """Screen and browser recordings often have no duration in the header, so read the last timestamp."""
    cmd = [require("ffprobe"), "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
           "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(path)]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=300, creationflags=NO_WINDOW).stdout
        times = [float(x.strip(",")) for x in out.split() if x.strip(",") not in ("", "N/A")]
        return max(times) if times else 0.0
    except (subprocess.TimeoutExpired, ValueError):
        return 0.0


def audio_length(path: Path) -> float:
    """The length of a sound file in seconds. Fails if it can't be played."""
    cmd = [require("ffprobe"), "-v", "error", "-select_streams", "a:0", "-show_entries", "format=duration:stream=codec_type",
           "-of", "json", str(path)]
    try:
        data = json.loads(subprocess.run(cmd, capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW).stdout or "{}")
    except (subprocess.TimeoutExpired, ValueError):
        data = {}
    length = _ratio(data.get("format", {}).get("duration"))
    if not data.get("streams") or length <= 0:
        raise AppError("bad_audio", "The recording is damaged. Try again.", 502)
    return round(length, 2)
