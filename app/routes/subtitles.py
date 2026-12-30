"""Read and save the subtitles and their style."""
import uuid

from flask import Blueprint, jsonify

from ..errors import AppError
from ..jobs.store import read_json, write_json
from ..security import get_owned_job, json_body
from ..subtitles.style import validate_style
from ..subtitles.validate import validate_segments
from .common import services

bp = Blueprint("subtitles", __name__)


def _ready_job(job_id):
    job = get_owned_job(job_id)
    if job["state"] != "ready":
        raise AppError("not_ready", "The subtitles for this video are not ready yet.", 409)
    return job


@bp.get("/api/subtitles/<job_id>")
def read(job_id):
    job = _ready_job(job_id)
    folder = services().store.dir(job["id"])
    saved = read_json(folder / "subtitles.json")
    if saved is None:
        raise AppError("not_ready", "The subtitles could not be read. Generate them again.", 409)
    wave = read_json(folder / "peaks.json", {"rate": 20, "peaks": []})
    return jsonify(ok=True, segments=saved["segments"], style=saved["style"], waveform=wave, revision=saved.get("revision"))


@bp.put("/api/subtitles/<job_id>")
def save(job_id):
    s, job, data = services(), _ready_job(job_id), json_body()
    segments = validate_segments(data.get("segments"), job["media"]["duration"])
    style = validate_style(data.get("style"))
    writer = data.get("writer") if isinstance(data.get("writer"), str) else None
    saved = {"segments": segments, "style": style, "revision": uuid.uuid4().hex, "writer": writer and writer[:40]}
    path = s.store.dir(job["id"]) / "subtitles.json"
    with s.lock(job_id):
        # Another tab may have saved since this one loaded. Its work must not disappear without a word.
        old = read_json(path) or {}
        if "revision" in data and not data.get("force") and data["revision"] != old.get("revision") and (writer is None or writer != old.get("writer")):
            raise AppError("changed_elsewhere", "These subtitles were changed in another tab or window.", 409)
        write_json(path, saved)
    result = {**job["result"], "segments": len(segments), "review": sum(bool(x["review"]) for x in segments)}
    export = job["export"]
    stale = {"stale": s.export_key(saved, export["quality"]) != export["key"]} if export.get("key") else None
    s.store.update(job["id"], result=result, export=stale)
    return jsonify(ok=True, count=len(segments), revision=saved["revision"])
