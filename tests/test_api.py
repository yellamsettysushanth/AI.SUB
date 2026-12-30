"""Uploads, access rules and error messages."""
import time

import pytest

from app.routes.pages import PAGE
from conftest import SAMPLE, make_video, upload


def test_page_and_config(client):
    if not PAGE.exists():
        pytest.skip("The web page hasn't been built")
    page = client.get("/")
    assert page.status_code == 200 and b"Swarline" in page.data and b"__BRAND__" not in page.data
    assert "default-src 'self'" in page.headers["Content-Security-Policy"]
    config = client.get("/api/config").json
    assert config["missing"] == [] and len(config["presets"]) == 5


def test_scripts_have_the_right_type(client):
    assert client.get("/static/web/assets/" + next(PAGE.parent.glob("assets/index-*.js")).name).mimetype == "text/javascript"


def test_upload_reads_the_video(client):
    job = upload(client, SAMPLE).json["job"]
    assert job["state"] == "uploaded" and job["media"]["width"] == 1280 and 10.5 < job["media"]["duration"] < 11.5


def test_server_details_stay_private(client):
    body = upload(client, SAMPLE).get_data(as_text=True)
    assert not any(word in body for word in ("storage", "source.mp4", "owner", "fingerprint"))


def test_interrupted_upload_continues(client):
    data = SAMPLE.read_bytes()
    info = {"filename": "a.mp4", "size": len(data), "type": "video/mp4", "fingerprint": "same-file"}
    job_id = client.post("/api/upload", json=info).json["job"]["id"]
    client.put(f"/api/upload/{job_id}", data=data[:1000], headers={"Upload-Offset": "0"})
    again = client.post("/api/upload", json=info).json
    assert again["job"]["id"] == job_id and again["offset"] == 1000 and not again["duplicate"]
    wrong = client.put(f"/api/upload/{job_id}", data=b"x", headers={"Upload-Offset": "5"})
    assert wrong.status_code == 409 and wrong.json["error"]["details"]["offset"] == 1000


def test_the_same_video_is_recognised(client):
    first = upload(client, SAMPLE, fingerprint="f1").json["job"]["id"]
    size = SAMPLE.stat().st_size
    again = client.post("/api/upload", json={"filename": "b.mp4", "size": size, "type": "", "fingerprint": "f1"}).json
    assert again["duplicate"] and again["job"]["id"] == first


@pytest.mark.parametrize("name,size,kind,status", [
    ("notes.txt", 10, "", 415), ("page.mp4", 10, "text/html", 415), ("big.mp4", 10**13, "", 413), ("empty.mp4", 0, "", 400), ("", 5, "", 400),
])
def test_wrong_files_are_refused(client, name, size, kind, status):
    reply = client.post("/api/upload", json={"filename": name, "size": size, "type": kind})
    assert reply.status_code == status and reply.json["error"]["message"]


def test_a_renamed_file_is_refused_and_removed(client, app, tmp_path):
    fake = tmp_path / "fake.mp4"
    fake.write_bytes(b"#EXTM3U\nfile:///etc/passwd\n" * 100)
    assert upload(client, fake).status_code == 415
    assert client.get("/api/jobs").json["jobs"] == []


def test_a_damaged_video_is_refused(client, tmp_path):
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(SAMPLE.read_bytes()[:20] + b"\0" * 5000)
    assert upload(client, broken).status_code == 422


def test_a_video_without_sound_is_refused(client, tmp_path):
    silent = make_video(tmp_path / "silent.mp4", "-f", "lavfi", "-i", "color=s=320x240:d=1", "-pix_fmt", "yuv420p")
    reply = upload(client, silent)
    assert reply.status_code == 422 and reply.json["error"]["code"] == "no_audio"


def test_other_people_can_not_open_a_project(app, client):
    job_id = upload(client, SAMPLE).json["job"]["id"]
    stranger = app.test_client()
    for method, url in [("get", f"/api/jobs/{job_id}"), ("get", f"/api/jobs/{job_id}/events"), ("get", f"/api/subtitles/{job_id}"),
                        ("get", f"/api/download/{job_id}"), ("get", f"/api/media/{job_id}/preview"), ("delete", f"/api/jobs/{job_id}")]:
        assert getattr(stranger, method)(url).status_code == 404
    assert stranger.post("/api/transcribe", json={"job_id": job_id}).status_code == 404
    assert stranger.get("/api/jobs").json["jobs"] == []
    assert client.get(f"/api/jobs/{job_id}").status_code == 200


def test_requests_must_be_valid(client):
    assert client.post("/api/transcribe", data="job_id=1").status_code == 415
    assert client.get("/api/jobs/..%2f..%2fetc").status_code == 404
    job_id = upload(client, SAMPLE).json["job"]["id"]
    assert client.post("/api/transcribe", json={"job_id": job_id, "quality": "x"}).status_code == 400
    assert client.post("/api/export", json={"job_id": job_id}).status_code == 409
    assert client.get(f"/api/download/{job_id}").status_code == 409
    assert client.post(f"/api/jobs/{job_id}/cancel", json={}).status_code == 409


def test_deleting_removes_the_files(client, app):
    job_id = upload(client, SAMPLE).json["job"]["id"]
    folder = app.extensions["aisub"].store.dir(job_id)
    assert folder.exists() and client.delete(f"/api/jobs/{job_id}").status_code == 200
    for _ in range(50):
        if not folder.exists():
            break
        time.sleep(0.1)
    assert not folder.exists() and client.get(f"/api/jobs/{job_id}").status_code == 404


def test_missing_ffmpeg_is_explained(client, monkeypatch):
    from app.media import ffmpeg
    monkeypatch.setattr(ffmpeg, "find", lambda tool: None)
    reply = client.post("/api/upload", json={"filename": "a.mp4", "size": 5, "type": ""})
    assert reply.status_code == 503 and reply.json["error"]["code"] == "ffmpeg_missing"


def test_a_full_disk_is_explained(client, app):
    app.extensions["aisub"].config.MIN_FREE_DISK_MB = 10**12
    reply = client.post("/api/upload", json={"filename": "a.mp4", "size": 5, "type": ""})
    assert reply.status_code == 507


def test_work_interrupted_by_a_restart_is_reported(client, app):
    from app.jobs.store import JobStore
    store = app.extensions["aisub"].store
    job_id = upload(client, SAMPLE).json["job"]["id"]
    store.update(job_id, state="processing", stage="transcribe")
    assert JobStore(store.jobs_dir).get(job_id)["error"]["code"] == "interrupted"


def test_old_projects_are_removed(client, app):
    s = app.extensions["aisub"]
    job_id = upload(client, SAMPLE).json["job"]["id"]
    s.cleaner.sweep()
    assert s.store.get(job_id)
    s.store._jobs[job_id]["updated"] -= 25 * 3600
    s.cleaner.sweep()
    assert s.store.get(job_id) is None
