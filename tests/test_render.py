"""Real exports with FFmpeg, checked by looking at the pixels of the result."""
import subprocess

import numpy as np
import pytest

from app.errors import Cancelled
from app.jobs.manager import CancelToken
from app.media import ffmpeg, preview
from app.media.probe import probe
from app.rendering.render import render
from app.subtitles.style import DEFAULT, PRESETS
from conftest import make_video

TONE = ("-f", "lavfi", "-i", "sine=f=440:r=44100")


def frame(path, at, width, height):
    raw = subprocess.run([ffmpeg.require("ffmpeg"), "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(height, width, 3)


def export(source, tmp_path, segments, style=DEFAULT, token=None, progress=lambda v: None):
    info = probe(source)
    out = tmp_path / "out.mp4"
    result = render(source, info, segments, style, "balanced", "x264", tmp_path / "work", out, token or CancelToken(), progress)
    return out, result


def black(tmp_path, size="640x360", name="in.mp4", *extra):
    return make_video(tmp_path / name, "-f", "lavfi", "-i", f"color=black:s={size}:r=25:d=4", *TONE, "-shortest", "-pix_fmt", "yuv420p", *extra)


CUE = [{"id": "a", "start": 1.0, "end": 2.0, "text": "Hello world"}]


def test_subtitle_is_in_the_picture_at_the_right_time(tmp_path):
    seen = []
    out, _ = export(black(tmp_path), tmp_path, CUE, progress=seen.append)
    visible = {t: frame(out, t, 640, 360).max() > 200 for t in (0.5, 0.9, 1.04, 1.9, 2.04, 3)}
    assert visible == {0.5: False, 0.9: False, 1.04: True, 1.9: True, 2.04: False, 3: False}
    assert seen == sorted(seen) and seen[-1] > 0.9


@pytest.mark.parametrize("size", ["640x360", "360x640", "480x480", "321x241"])
def test_shape_is_kept(tmp_path, size):
    width, height = (int(v) // 2 * 2 for v in size.split("x"))
    source = black(tmp_path, size, "in.mkv", "-c:v", "ffv1")
    out, result = export(source, tmp_path, CUE)
    info = probe(out)
    assert (info.width, info.height, info.video_codec, info.audio_codec, info.pix_fmt) == (width, height, "h264", "aac", "yuv420p")


def test_phone_video_with_rotation(tmp_path):
    flat = black(tmp_path, "640x360", "flat.mp4")
    turned = make_video(tmp_path / "turned.mp4", "-display_rotation", "90", "-i", flat, "-c", "copy")
    assert (probe(turned).width, probe(turned).height) == (360, 640)
    out, _ = export(turned, tmp_path, CUE)
    assert (probe(out).width, probe(out).height) == (360, 640)
    lit = np.argwhere(frame(out, 1.5, 360, 640).max(axis=2) > 200)
    assert lit[:, 0].min() > 500                                # upright, at the bottom


def test_aac_audio_is_copied_unchanged(tmp_path):
    source = black(tmp_path)
    out, result = export(source, tmp_path, CUE)

    def sound(path):
        return subprocess.run([ffmpeg.require("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:a", "-c", "copy", "-f", "md5", "-"], capture_output=True, text=True).stdout
    assert result["audio"] == "original" and sound(source) == sound(out) != ""


def test_style_changes_the_result(tmp_path):
    source = black(tmp_path)
    style = {**DEFAULT, "font": "Inter", "color": "#FF0000", "outlineWidth": 0, "shadow": 0, "bgColor": "#0000FF", "bgOpacity": 100, "y": 0}
    out, _ = export(source, tmp_path, CUE, style)
    picture = frame(out, 1.5, 640, 360).astype(int)
    blue = np.argwhere((picture[..., 2] > 180) & (picture[..., 0] < 80))
    red = np.argwhere((picture[..., 0] > 150) & (picture[..., 2] < 110))
    assert len(blue) > 200 and len(red) > 50 and blue[:, 0].max() < 60          # at the top


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p["id"])
def test_every_preset_exports(tmp_path, preset):
    out, _ = export(black(tmp_path), tmp_path, CUE, preset["style"])
    assert frame(out, 1.5, 640, 360).max() > 150


def test_special_characters_are_shown_as_text(tmp_path):
    source = black(tmp_path)
    plain, _ = export(source, tmp_path, [{**CUE[0], "text": "ab"}])
    small = (frame(plain, 1.5, 640, 360).max(axis=2) > 200).sum()
    tricky, _ = export(source, tmp_path, [{**CUE[0], "text": r"a{\alpha&HFF&}b"}])
    assert (frame(tricky, 1.5, 640, 360).max(axis=2) > 200).sum() > small * 3


def test_hdr_video_is_converted(tmp_path):
    source = make_video(tmp_path / "hdr.mkv", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=2", *TONE, "-shortest", "-pix_fmt", "yuv420p10le",
                        "-c:v", "libx265", "-x265-params", "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc")
    assert probe(source).hdr
    out, _ = export(source, tmp_path, CUE)
    assert not probe(out).hdr and probe(out).pix_fmt == "yuv420p"


def test_cancel_stops_ffmpeg(tmp_path):
    source = make_video(tmp_path / "long.mp4", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=20", *TONE, "-shortest", "-preset", "ultrafast", "-pix_fmt", "yuv420p")
    token = CancelToken()
    with pytest.raises(Cancelled):
        export(source, tmp_path, CUE, token=token, progress=lambda v: token.cancel())
    assert not (tmp_path / "out.mp4").exists() and not (tmp_path / "work").exists()


@pytest.mark.parametrize("name,args,how", [
    ("source.mp4", ("-c:v", "libx264"), "direct"), ("source.mov", ("-c:v", "libx264"), "remux"), ("source.mkv", ("-c:v", "libx264", "-c:a", "aac"), "remux"),
    ("source.avi", ("-c:v", "mpeg4", "-c:a", "mp3"), "encode"), ("source.webm", ("-c:v", "libvpx", "-c:a", "libopus", "-ar", "48000"), "direct"),
])
def test_every_format_gets_a_playable_preview(tmp_path, name, args, how):
    source = black(tmp_path, "640x360", name, *args)
    info = probe(source)
    assert preview.plan(info, source.suffix) == how
    result = probe(tmp_path / preview.make(source, tmp_path, info, CancelToken(), lambda v: None))
    assert result.video_codec in ("h264", "vp8") and result.pix_fmt == "yuv420p" and result.has_audio


@pytest.mark.parametrize("name,codec", [("late.mkv", ("-c:v", "libx264", "-c:a", "aac")), ("late.webm", ("-c:v", "libvpx", "-c:a", "libopus", "-ar", "48000"))])
def test_recordings_whose_clock_starts_late(tmp_path, name, codec):
    source = black(tmp_path, "640x360", name, *codec, "-output_ts_offset", "5")
    info = probe(source)
    assert 3.8 < info.duration < 4.3 and preview.plan(info, source.suffix) != "direct"
    out, _ = export(source, tmp_path, CUE)
    assert [bool(frame(out, t, 640, 360).max() > 200) for t in (0.5, 1.5, 2.5)] == [False, True, False]
    shown = probe(tmp_path / preview.make(source, tmp_path, info, CancelToken(), lambda v: None))
    assert abs(shown.duration - info.duration) < 0.3
