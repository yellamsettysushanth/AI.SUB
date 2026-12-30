"""Make the final MP4 and download it."""
from flask import Blueprint, jsonify, send_file

from ..errors import AppError
from ..security import get_owned_job, json_body
from .common import services

bp = Blueprint("export", __name__)


@bp.post("/api/export")
def export():
    s, data = services(), json_body()
    job = get_owned_job(data.get("job_id"))
    quality = data.get("quality", "high")
    if quality not in ("high", "balanced", "small"):
        raise AppError("bad_request", "Choose High, Balanced or Small.")
    if job["state"] != "ready":
        raise AppError("not_ready", "The subtitles for this video are not ready yet.", 409)
    job = s.start_export(job, quality)
    return jsonify(ok=True, job=s.store.public(job)), 202


@bp.get("/api/download/<job_id>")
def download(job_id):
    job = get_owned_job(job_id)
    path = services().store.dir(job["id"]) / "export.mp4"
    if job["export"]["state"] != "done" or not path.exists():
        raise AppError("not_ready", "Export the video first, then download it.", 409)
    return send_file(path, mimetype="video/mp4", as_attachment=True, download_name=f"{job['safe_name']}-subtitled.mp4", conditional=True)
