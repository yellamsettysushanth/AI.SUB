"""Burns the subtitles into the picture and writes the final MP4."""
import logging
import os
import shutil
import time
from pathlib import Path

from ..config import BASE_DIR
from ..errors import AppError
from ..media import ffmpeg
from ..media.probe import MediaInfo, probe
from ..subtitles.ass import build_ass
from ..transcription.hardware import nvenc_works

log = logging.getLogger(__name__)
FONTS_DIR = BASE_DIR / "app" / "static" / "fonts"

QUALITY = {
    "high": {"x264": ["-preset", "medium", "-crf", "17"], "nvenc": ["-preset", "p6", "-cq", "19"]},
    "balanced": {"x264": ["-preset", "fast", "-crf", "20"], "nvenc": ["-preset", "p5", "-cq", "23"]},
    "small": {"x264": ["-preset", "fast", "-crf", "25"], "nvenc": ["-preset", "p5", "-cq", "29"]},
}
# iPhones record HDR. Subtitled exports are standard video, so convert the colors properly.
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")


def _filters(info: MediaInfo, width: int, height: int, fonts: bool) -> str:
    chain = []
    if info.hdr and ffmpeg.has_filter("zscale") and ffmpeg.has_filter("tonemap"):
        chain.append(TONEMAP)
    if (width, height) != (info.width, info.height) or not info.square_pixels:
        chain.append(f"scale={width}:{height}:flags=lanczos")
    chain += ["setsar=1", "ass=filename=burn.ass" + (":fontsdir=fonts" if fonts else ""), "format=yuv420p"]
    return ",".join(chain)


def _video_args(encoder: str, quality: str) -> list:
    if encoder == "nvenc":
        return ["-c:v", "h264_nvenc", "-rc", "vbr", "-b:v", "0", *QUALITY[quality]["nvenc"]]
    return ["-c:v", "libx264", *QUALITY[quality]["x264"]]


def _audio_args(info: MediaInfo, copy: bool) -> list:
    if not info.has_audio:
        return ["-an"]
    if copy:                                             # already AAC: keep it exactly as it is
        return ["-map", f"0:{info.audio_index}", "-c:a", "copy"]
    return ["-map", f"0:{info.audio_index}", "-c:a", "aac", "-b:a", "256k" if info.audio_channels >= 2 else "160k"]


def render(source: Path, info: MediaInfo, segments: list, style: dict, quality: str, encoder: str,
           work: Path, output: Path, token, on_progress) -> dict:
    """`work` is a private folder. FFmpeg runs inside it, so no path ever has to go into a filter."""
    if not ffmpeg.has_filter("ass"):
        raise AppError("ffmpeg_filter", "This FFmpeg build can't draw subtitles. Install the full build from README.md.", 503)
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        width, height = max(2, info.width // 2 * 2), max(2, info.height // 2 * 2)   # H.264 needs even sizes
        (work / "burn.ass").write_text(build_ass(segments, style, width, height), encoding="utf-8")
        bundled = style["font"] != "Arial"
        if bundled:
            (work / "fonts").mkdir()
            for font in FONTS_DIR.glob(f"{style['font']}-*.ttf"):
                shutil.copy(font, work / "fonts")

        copy_audio = info.audio_codec == "aac"
        use_nvenc = encoder == "nvenc" or (encoder == "auto" and nvenc_works())
        attempts = [("nvenc" if use_nvenc else "x264", copy_audio)]
        if use_nvenc or copy_audio:
            attempts.append(("x264", False))             # slower, but works for every video
        for number, (codec, copy) in enumerate(attempts, 1):
            args = ["-protocol_whitelist", "file", "-i", os.path.relpath(source, work), "-map", f"0:{info.video_index}",
                    *_audio_args(info, copy), "-vf", _filters(info, width, height, bundled), *_video_args(codec, quality),
                    "-pix_fmt", "yuv420p", "-sn", "-dn", "-map_chapters", "-1", "-map_metadata", "-1",
                    "-movflags", "+faststart", "out.mp4"]
            try:
                ffmpeg.run(args, token, work, info.duration, on_progress)
                result = _check(work / "out.mp4", info)
                break
            except AppError as err:
                if number == len(attempts) or err.code in ("disk_full", "ffmpeg_missing", "ffmpeg_filter"):
                    raise
                log.warning("Export with %s failed (%s). Trying the safe settings.", codec, err.code)
                on_progress(0.0)
        _put_in_place(work / "out.mp4", output)
        return {"width": result.width, "height": result.height, "duration": result.duration,
                "size": output.stat().st_size, "encoder": codec, "audio": "original" if copy and info.has_audio else "aac" if info.has_audio else "none"}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _put_in_place(new: Path, output: Path):
    """Windows doesn't allow replacing a file while someone is still downloading it, so wait a moment."""
    for _ in range(40):
        try:
            os.replace(new, output)
            return
        except PermissionError:
            time.sleep(0.5)
    raise AppError("file_in_use", "The previous export is still being downloaded. Export again when that is finished.", 409)


def _check(path: Path, info: MediaInfo) -> MediaInfo:
    """Never offer a download that wouldn't play."""
    result = probe(path)
    if result.video_codec != "h264" or result.has_audio != info.has_audio or \
            result.duration < info.duration - max(1.0, info.duration * 0.02):
        raise AppError("export_check", "The exported video is incomplete. Export it again.", 500)
    return result
