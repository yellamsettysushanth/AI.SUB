import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402
from app.media import ffmpeg  # noqa: E402

SAMPLE = ROOT / "samples" / "sample-speech.mp4"


@pytest.fixture
def app(tmp_path):
    model = os.getenv("AISUB_TEST_MODEL") or "base.en"
    application = create_app(Config(STORAGE_DIR=tmp_path / "storage", WHISPER_MODEL=model, MIN_FREE_DISK_MB=0, VIDEO_ENCODER="x264"))
    yield application
    application.extensions["aisub"].manager.shutdown()
    application.extensions["aisub"].cleaner.stop()


@pytest.fixture
def client(app):
    return app.test_client()


def make_video(path, *args):
    """Make a small test video with FFmpeg."""
    subprocess.run([ffmpeg.require("ffmpeg"), "-v", "error", "-y", *map(str, args), str(path)], check=True)
    return path


def upload(client, path, name=None, chunk=300_000, **extra):
    data = Path(path).read_bytes()
    reply = client.post("/api/upload", json={"filename": name or Path(path).name, "size": len(data), "type": "", **extra})
    if reply.status_code not in (200, 201):
        return reply
    job_id, offset = reply.json["job"]["id"], reply.json["offset"]
    while offset < len(data):
        reply = client.put(f"/api/upload/{job_id}", data=data[offset:offset + chunk], headers={"Upload-Offset": str(offset)})
        if reply.status_code != 200:
            return reply
        offset = reply.json["offset"]
    return reply


def wait(client, job_id, finished, timeout=600):
    """Follow the live event stream, like the browser does."""
    import json
    import time
    end, seen = time.time() + timeout, []
    while time.time() < end:
        for raw in client.get(f"/api/jobs/{job_id}/events", buffered=False).response:
            text = raw.decode() if isinstance(raw, bytes) else raw
            if text.startswith("data: {\""):
                seen.append(json.loads(text[6:]))
        job = client.get(f"/api/jobs/{job_id}").json["job"]
        if finished(job):
            return job, seen
    raise AssertionError("The job did not finish in time")
