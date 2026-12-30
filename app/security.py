"""Who owns which project, plus security headers and request parsing."""
import re
import uuid

from flask import current_app, g, request, session

from .errors import AppError

SESSION_COOKIE = "swarline_session"
JOB_ID = re.compile(r"^[0-9a-f]{32}$")


def platform():
    return current_app.extensions["platform"]


def current_user() -> dict | None:
    """Who is logged in. Looked up once per request."""
    if "user" not in g:
        accounts = platform().accounts
        g.user = accounts.user_for(request.cookies.get(SESSION_COOKIE)) if accounts else None
    return g.user


def require_user() -> dict:
    if platform().accounts is None:
        raise AppError("accounts_not_configured", "Accounts aren't set up yet. The site owner has to add the Supabase settings.", 503)
    user = current_user()
    if user is None:
        raise AppError("login_required", "Log in to continue.", 401)
    return user


def require_admin() -> dict:
    """Normal users get the same answer as for an address that doesn't exist."""
    user = require_user()
    if user["role"] != "admin" or user["email"] not in platform().config.ADMIN_EMAILS:
        raise AppError("not_found", "That address does not exist.", 404)
    return user


def owner_id() -> str:
    """Owner of subtitle projects: the account, or this browser when the app runs without accounts."""
    if platform().accounts is not None:
        return require_user()["id"].hex
    if "owner" not in session:
        session["owner"] = uuid.uuid4().hex
        session.permanent = True
    return session["owner"]


def limit(action: str, most: int, seconds: int, who: str | None = None):
    platform().limits.check(action, who or request.remote_addr or "?", most, seconds)


def check_origin():
    """Other websites can't make changes in the name of someone who is logged in here."""
    if request.method in ("GET", "HEAD", "OPTIONS") or request.path == "/api/webhooks/razorpay":
        return
    origin = request.headers.get("Origin")
    if origin and origin.split("://")[-1] != request.host and origin != platform().config.APP_URL:
        raise AppError("wrong_origin", "This request came from another website.", 403)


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
        # Razorpay's payment window is the only thing that may come from another website.
        "default-src 'self'; script-src 'self' https://checkout.razorpay.com; frame-src https://api.razorpay.com https://checkout.razorpay.com; "
        "connect-src 'self' https://api.razorpay.com https://lumberjack.razorpay.com; img-src 'self' data: blob: https://*.razorpay.com; "
        "media-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; form-action 'self' https://api.razorpay.com; "
        "frame-ancestors 'none'",
    )
    if platform().config.COOKIE_SECURE:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if request.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response
