"""Plays videos in the browser, sending only the part that is needed."""
import re

from flask import Blueprint, Response, request, send_file

from ..errors import AppError
from ..security import get_owned_job
from .common import services

bp = Blueprint("media", __name__)
RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")
PIECE = 4 * 1024 * 1024


@bp.get("/api/media/<job_id>/<kind>")
def media(job_id, kind):
    job = get_owned_job(job_id)
    result = job["result"] or {}
    names = {"preview": result.get("preview"), "thumb": "thumb.jpg", "result": "export.mp4" if job["export"]["state"] == "done" else None}
    name = names.get(kind)
    path = services().store.dir(job["id"]) / name if name else None
    if path is None or not path.is_file():
        raise AppError("not_found", "This file is not available.", 404)
    if kind == "thumb":
        return send_file(path, mimetype="image/jpeg")
    return _stream(path, "video/webm" if path.suffix == ".webm" else "video/mp4")


def _stream(path, mimetype):
    """Answer with at most 4 MB at a time. A paused player then never blocks a server thread."""
    size = path.stat().st_size
    match = RANGE.match(request.headers.get("Range", ""))
    if not match or match.group(1) == match.group(2) == "":
        response = send_file(path, mimetype=mimetype)
        response.headers["Accept-Ranges"] = "bytes"
        return response
    first, last = match.groups()
    if first == "":
        start, end = max(0, size - int(last)), size - 1
    else:
        start, end = int(first), min(int(last) if last else size - 1, size - 1)
    if start >= size or start > end:
        return Response(status=416, headers={"Content-Range": f"bytes */{size}"})
    end = min(end, start + PIECE - 1)
    with open(path, "rb") as f:
        f.seek(start)
        data = f.read(end - start + 1)
    return Response(data, 206, mimetype=mimetype, headers={"Content-Range": f"bytes {start}-{end}/{size}", "Accept-Ranges": "bytes"})
