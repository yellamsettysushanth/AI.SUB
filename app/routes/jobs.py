"""Start, watch, cancel and delete the work on a project."""
import json

from flask import Blueprint, Response, jsonify

from ..errors import AppError
from ..jobs.store import ACTIVE, EXPORT_ACTIVE
from ..security import get_owned_job, json_body, owner_id
from .common import services

bp = Blueprint("jobs", __name__)


@bp.post("/api/transcribe")
def transcribe():
    data = json_body()
    job = get_owned_job(data.get("job_id"))
    quality = data.get("quality", "balanced")
    hotwords = data.get("hotwords", "")
    if quality not in ("fast", "balanced", "best"):
        raise AppError("bad_request", "Choose Fast, Balanced or Best.")
    if not isinstance(hotwords, str) or len(hotwords) > 300:
        raise AppError("bad_request", "The list of names can have up to 300 characters.")
    options = {"quality": quality, "normalize": data.get("normalize", True) is True,
               "denoise": data.get("denoise", False) is True, "hotwords": " ".join(hotwords.split())}
    job = services().start_transcription(job, options)
    return jsonify(ok=True, job=services().store.public(job)), 202


@bp.get("/api/jobs")
def recent():
    store = services().store
    return jsonify(ok=True, jobs=[store.public(j) for j in store.list(owner_id())])


@bp.get("/api/jobs/<job_id>")
def details(job_id):
    return jsonify(ok=True, job=services().store.public(get_owned_job(job_id)))


@bp.get("/api/jobs/<job_id>/events")
def events(job_id):
    """Server-Sent Events: a message for every real change, until nothing is running any more."""
    store, job = services().store, get_owned_job(job_id)

    def busy(j):
        return j["state"] in ACTIVE or j["export"]["state"] in EXPORT_ACTIVE

    def stream(current):
        yield "retry: 2000\n\n"
        while True:
            yield f"data: {json.dumps(store.public(current))}\n\n"
            if not busy(current):
                yield "event: end\ndata: {}\n\n"
                return
            version = current["version"]
            while True:
                latest = store.wait_for_change(job_id, version, timeout=10)
                if latest is None:
                    yield "event: end\ndata: {}\n\n"
                    return
                if latest["version"] != version:
                    current = latest
                    break
                yield ": still here\n\n"               # keeps the connection open during quiet moments

    return Response(stream(job), mimetype="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@bp.post("/api/jobs/<job_id>/cancel")
def cancel(job_id):
    s = services()
    return jsonify(ok=True, job=s.store.public(s.cancel(get_owned_job(job_id))))


@bp.delete("/api/jobs/<job_id>")
def delete(job_id):
    services().cleaner.delete(get_owned_job(job_id)["id"])
    return jsonify(ok=True)
