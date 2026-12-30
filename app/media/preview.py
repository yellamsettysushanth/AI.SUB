"""Makes a version of the video that every browser can play in the editor."""
import os
from pathlib import Path

from . import ffmpeg

SAFE_VIDEO = {"h264": {"yuv420p", "yuvj420p"}, "vp8": {"yuv420p"}, "vp9": {"yuv420p"}, "av1": {"yuv420p"}}


def plan(info, extension: str) -> str:
    """'direct' plays the upload itself, 'remux' and 'remux-webm' only change the container, 'encode' makes a new copy."""
    video_ok = info.pix_fmt in SAFE_VIDEO.get(info.video_codec, ())
    if extension == ".webm" and video_ok and info.video_codec != "h264" and info.audio_codec in ("", "opus", "vorbis"):
        return "direct" if info.clean_timeline else "remux-webm"
    if video_ok and info.audio_codec in ("", "aac", "mp3"):
        if info.video_codec in ("h264", "av1") and extension == ".mp4":
            return "direct"
        if info.video_codec == "h264" and info.container != "avi":
            return "remux"
    return "encode"


def make(source: Path, folder: Path, info, token, on_progress) -> str:
    """Returns the file name the player should use."""
    how = plan(info, source.suffix)
    if how == "direct":
        return source.name
    maps = ["-map", f"0:{info.video_index}"] + (["-map", f"0:{info.audio_index}"] if info.has_audio else [])
    base = ["-protocol_whitelist", "file", "-i", source.name, *maps, "-sn", "-dn"]
    if how.startswith("remux"):
        codec = ["-c", "copy"]
    else:
        codec = ["-vf", "scale='trunc(iw*sar*min(1,720/min(iw,ih))/2)*2':'trunc(ih*min(1,720/min(iw,ih))/2)*2',"
                        "setsar=1,format=yuv420p",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-g", "48", "-c:a", "aac", "-b:a", "160k", "-ac", "2"]
    kind = "webm" if how == "remux-webm" else "mp4"
    extra = ["-movflags", "+faststart"] if kind == "mp4" else []
    ffmpeg.run([*base, *codec, *extra, f"preview.tmp.{kind}"], token, folder, info.duration, on_progress)
    os.replace(folder / f"preview.tmp.{kind}", folder / f"preview.{kind}")
    return f"preview.{kind}"


def thumbnail(source: Path, folder: Path, info, token):
    at = min(info.duration * 0.1, 10)
    ffmpeg.run(["-protocol_whitelist", "file", "-ss", f"{at:.2f}", "-i", source.name, "-map", f"0:{info.video_index}",
                "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", "-update", "1", "thumb.jpg"], token, folder)
