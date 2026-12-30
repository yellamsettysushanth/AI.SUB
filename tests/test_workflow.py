"""The complete workflow with the real speech model and real speech. Downloads the base.en model the first time."""
import re

import pytest

from app.media.probe import probe
from app.transcription import models
from conftest import SAMPLE, make_video, upload, wait

SPOKEN = "and so my fellow americans ask not what your country can do for you ask what you can do for your country"


@pytest.fixture
def ready(client, app):
    config = app.extensions["aisub"].config
    try:
        models.ensure(config.WHISPER_MODEL, config.MODELS_DIR)
    except Exception:
        pytest.skip("The speech model can't be downloaded here")
    return client


def words(text):
    return re.sub(r"[^a-z ]", "", text.lower()).split()


def test_upload_edit_export_download(ready, tmp_path):
    client = ready
    job_id = upload(client, SAMPLE).json["job"]["id"]
    assert client.post("/api/transcribe", json={"job_id": job_id, "quality": "fast"}).status_code == 202
    job, seen = wait(client, job_id, lambda j: j["state"] in ("ready", "failed"))
    assert job["state"] == "ready", job["error"]
    order = ["upload", "extract", "analyze", "transcribe", "preview", "edit"]
    stages = [order.index(j["stage"]) for j in seen]
    assert stages == sorted(stages)

    data = client.get(f"/api/subtitles/{job_id}").json
    segments = data["segments"]
    assert words(" ".join(s["text"] for s in segments)) == words(SPOKEN)
    assert segments[0]["start"] < 1 and 9 < segments[-1]["end"] <= job["media"]["duration"] + 0.01
    assert data["waveform"]["peaks"]

    # Edit text, timing and style, then make sure the server kept it.
    segments[0]["text"] = "My edited first line"
    segments[0]["end"] = round(segments[0]["end"] - 0.2, 3)
    style = {**data["style"], "font": "Montserrat", "bold": True, "color": "#FFD60A"}
    assert client.put(f"/api/subtitles/{job_id}", json={"segments": segments, "style": style}).status_code == 200
    saved = client.get(f"/api/subtitles/{job_id}").json
    assert saved["segments"][0]["text"] == "My edited first line" and saved["style"]["font"] == "Montserrat"

    # A second tab that still has the old version can't overwrite this by accident.
    old = {"segments": data["segments"], "style": style, "revision": data["revision"], "writer": "tab-b"}
    refused = client.put(f"/api/subtitles/{job_id}", json=old)
    assert refused.status_code == 409 and refused.json["error"]["code"] == "changed_elsewhere"
    assert client.put(f"/api/subtitles/{job_id}", json={**old, "revision": saved["revision"], "writer": "tab-a"}).status_code == 200
    assert client.put(f"/api/subtitles/{job_id}", json={**old, "revision": saved["revision"], "writer": "tab-a"}).status_code == 200      # its own older save is fine
    assert client.put(f"/api/subtitles/{job_id}", json={**old, "force": True}).status_code == 200

    assert client.post("/api/export", json={"job_id": job_id, "quality": "balanced"}).status_code == 202
    job, _ = wait(client, job_id, lambda j: j["export"]["state"] in ("done", "failed"))
    assert job["export"]["state"] == "done", job["export"]["error"]
    reply = client.get(f"/api/download/{job_id}")
    assert "sample-speech-subtitled.mp4" in reply.headers["Content-Disposition"]
    final = tmp_path / "final.mp4"
    final.write_bytes(reply.data)
    info = probe(final)
    assert (info.video_codec, info.audio_codec, info.width, info.height) == ("h264", "aac", 1280, 720)
    assert abs(info.duration - job["media"]["duration"]) < 0.2

    # An unchanged export is reused, and a change is noticed.
    assert client.post("/api/export", json={"job_id": job_id, "quality": "balanced"}).json["job"]["export"]["state"] == "done"
    segments[0]["text"] = "Changed again"
    client.put(f"/api/subtitles/{job_id}", json={"segments": segments, "style": style})
    assert client.get(f"/api/jobs/{job_id}").json["job"]["export"]["stale"] is True


@pytest.mark.parametrize("sound", ["anullsrc=r=44100:cl=stereo", "anoisesrc=c=pink:a=0.05", "sine=f=220"])
def test_silence_and_noise_give_no_subtitles(ready, tmp_path, sound):
    source = make_video(tmp_path / "quiet.mp4", "-f", "lavfi", "-i", "color=s=320x240:r=10", "-f", "lavfi", "-i", sound, "-t", "20", "-pix_fmt", "yuv420p")
    job_id = upload(ready, source).json["job"]["id"]
    ready.post("/api/transcribe", json={"job_id": job_id})
    job, _ = wait(ready, job_id, lambda j: j["state"] in ("ready", "failed"))
    assert job["state"] == "ready" and job["result"]["segments"] == 0


def test_cancel_and_start_again(ready):
    job_id = upload(ready, SAMPLE).json["job"]["id"]
    ready.post("/api/transcribe", json={"job_id": job_id})
    assert ready.post(f"/api/jobs/{job_id}/cancel", json={}).status_code == 200
    job, _ = wait(ready, job_id, lambda j: j["state"] in ("cancelled", "ready"))
    assert job["state"] == "cancelled"
    assert ready.post("/api/transcribe", json={"job_id": job_id}).status_code == 202
    assert ready.post("/api/transcribe", json={"job_id": job_id}).status_code == 409      # no double start
    job, _ = wait(ready, job_id, lambda j: j["state"] in ("ready", "failed"))
    assert job["state"] == "ready"
