"""Who owns which project, plus security headers and request parsing."""
import re
import uuid

from flask import current_app, request, session

from .errors import AppError

JOB_ID = re.compile(r"^[0-9a-f]{32}$")


def owner_id() -> str:
    """Each browser gets a random signed id. Projects are only visible to the browser that made them."""
    if "owner" not in session:
        session["owner"] = uuid.uuid4().hex
        session.permanent = True
    return session["owner"]


def get_owned_job(job_id) -> dict:
    """Return the job, or a 404 that doesn't reveal whether someone else owns it."""
    store = current_app.extensions["aisub"].store
    job = store.get(job_id) if isinstance(job_id, str) and JOB_ID.match(job_id) else None
    if job is None or job["owner"] != owner_id():
        raise AppError("not_found", "This project does not exist or has been deleted.", 404)
    return job


def json_body() -> dict:
    """Requiring real JSON also blocks simple cross-site form posts."""
    if not request.is_json:
        raise AppError("bad_request", "Send this request as JSON.", 415)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise AppError("bad_request", "The request is not valid JSON.", 400)
    return data


def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
        "style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
    )
    if request.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response
