"""Uploads in small pieces, which can be paused, resumed after a lost connection, and cancelled."""
from pathlib import PurePath

from flask import Blueprint, jsonify, request
from werkzeug.utils import secure_filename

from ..errors import AppError
from ..media import ffmpeg
from ..media.probe import EXTENSIONS, MIME_TYPES
from ..security import get_owned_job, json_body, owner_id, platform
from .common import services

bp = Blueprint("uploads", __name__)
MB = 1024 * 1024


@bp.post("/api/upload")
def start():
    """Announce a file. Returns the project and how many bytes the server already has."""
    s, data, owner = services(), json_body(), owner_id()
    ffmpeg.require("ffprobe")
    name, size, mime = data.get("filename"), data.get("size"), data.get("type", "")
    fingerprint = data.get("fingerprint", "")
    if not isinstance(name, str) or not name.strip() or not isinstance(mime, str) or not isinstance(fingerprint, str):
        raise AppError("bad_request", "The file name is missing.")
    name = PurePath(name.replace("\\", "/")).name[:200]
    extension = PurePath(name).suffix.lower()
    if extension not in EXTENSIONS or mime.lower().split(";")[0].strip() not in MIME_TYPES:
        raise AppError("invalid_type", "Choose an MP4, MOV, MKV, AVI or WEBM video.", 415)
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise AppError("empty_file", "This file is empty.")
    if size > s.config.MAX_UPLOAD_MB * MB:
        raise AppError("too_large", f"This video is larger than the limit of {s.config.MAX_UPLOAD_MB} MB.", 413)

    # The same file again: continue the unfinished upload, or point to the finished project.
    if fingerprint and not data.get("force"):
        for job in s.store.list(owner):
            if job["fingerprint"] == fingerprint and job["size"] == size:
                return jsonify(ok=True, job=s.store.public(job), offset=_received(s, job), duplicate=job["state"] != "uploading")

    if platform().accounts is not None and len(s.store.list(owner)) >= 20:
        raise AppError("too_many_projects", "You can keep up to 20 subtitle projects. Delete one you no longer need.", 409)
    s.require_space(size)
    job = s.store.create(owner=owner, filename=name, safe_name=secure_filename(PurePath(name).stem)[:80] or "video",
                         size=size, fingerprint=fingerprint[:200], source=f"source{extension}", message="Uploading")
    (s.store.dir(job["id"]) / job["source"]).touch()
    return jsonify(ok=True, job=s.store.public(job), offset=0, duplicate=False), 201


@bp.put("/api/upload/<job_id>")
def chunk(job_id):
    """Add one piece. The Upload-Offset header must match what the server has."""
    s, job = services(), get_owned_job(job_id)
    offset = request.headers.get("Upload-Offset", "")
    if not offset.isdigit():
        raise AppError("bad_request", "The Upload-Offset header is missing.")
    with s.lock(job_id):
        job = get_owned_job(job_id)
        if job["state"] != "uploading":
            raise AppError("already_uploaded", "This upload is already finished.", 409)
        have = _received(s, job)
        if int(offset) != have:
            raise AppError("wrong_offset", "The upload got out of step and will continue from the right place.", 409, {"offset": have})
        try:
            with open(s.store.dir(job_id) / job["source"], "ab") as f:
                while piece := request.stream.read(MB):
                    if have + len(piece) > job["size"]:
                        raise AppError("too_much_data", "The file changed during the upload. Choose it again.", 409)
                    f.write(piece)
                    have += len(piece)
        except OSError as err:
            if getattr(err, "errno", None) == 28 or getattr(err, "winerror", None) == 112:
                raise AppError("disk_full", "The disk is full. Free up some space and try again.", 507)
            raise
        job = s.store.update(job_id, save=False, progress=round(have / job["size"], 4))
        if job is None:
            raise AppError("not_found", "This upload was cancelled.", 404)
        if have == job["size"]:
            job = s.finish_upload(job)
    return jsonify(ok=True, offset=have, job=s.store.public(job))


def _received(s, job) -> int:
    try:
        return (s.store.dir(job["id"]) / job["source"]).stat().st_size
    except OSError:
        return 0
