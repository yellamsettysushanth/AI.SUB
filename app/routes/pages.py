"""The web page itself, and the facts it needs before anything else."""
import html
from pathlib import Path

from flask import Blueprint, Response, jsonify, request

from ..errors import AppError
from ..media import ffmpeg
from ..media.probe import EXTENSIONS
from ..security import current_user, platform
from ..subtitles.style import FONTS, PRESETS
from ..transcription import models
from ..transcription.hardware import detect, make_plan
from .auth import public as public_user
from .billing import public_status
from .common import services

bp = Blueprint("pages", __name__)
PAGE = Path(__file__).resolve().parent.parent / "static" / "web" / "index.html"


@bp.get("/")
@bp.get("/<path:path>")
def index(path=""):
    """Every address that isn't part of the API or a file opens the app, which shows the right page."""
    if path.startswith(("api/", "static/")):
        raise AppError("not_found", "That address does not exist.", 404)
    if not PAGE.exists():
        return Response("The web page hasn't been built. Run: cd frontend && npm install && npm run build", 503, mimetype="text/plain")
    page = PAGE.read_text(encoding="utf-8").replace("__BRAND__", html.escape(platform().config.BRAND_NAME))
    return Response(page, mimetype="text/html", headers={"Cache-Control": "no-cache"})


@bp.get("/api/health")
def health():
    if platform().db:
        platform().db.one("select 1 as ok")
    return jsonify(ok=True)


@bp.get("/api/session")
def session():
    """Who is logged in, what they may use, and which parts of the app are set up."""
    p, user = platform(), current_user()
    body = {"brand": p.config.BRAND_NAME, "support_email": p.config.SUPPORT_EMAIL or None,
            "setup": {part: not names for part, names in p.missing.items()}, "user": None, "usage": None, "controls": None}
    if user:
        status = p.billing.status(user)
        body.update(user=public_user(user), usage=public_status(status), controls=p.voices.controls(status["plan"]))
    elif request.remote_addr in ("127.0.0.1", "::1") and p.config.HOST in ("127.0.0.1", "localhost"):
        body["missing"] = p.missing                 # names of empty settings, only shown on your own computer
    return jsonify(ok=True, **body)


@bp.get("/api/config")
def config():
    """Settings for the subtitle editor."""
    cfg = services().config
    hw = detect()
    choices = {}
    for quality in ("fast", "balanced", "best"):
        plan = make_plan(quality, cfg)
        name = plan.model.replace("\\", "/").rstrip("/").split("/")[-1]
        choices[quality] = {"model": name, "downloaded": models.is_ready(plan.model, cfg.MODELS_DIR)}
    missing = [tool for tool in ("ffmpeg", "ffprobe") if not ffmpeg.find(tool)]
    if not missing and not ffmpeg.has_filter("ass"):
        missing = ["subtitle support in ffmpeg"]
    return jsonify(
        ok=True, max_upload_mb=cfg.MAX_UPLOAD_MB, chunk_bytes=cfg.UPLOAD_CHUNK_MB * 1024 * 1024,
        extensions=sorted(EXTENSIONS), retention_hours=cfg.JOB_RETENTION_HOURS,
        gpu=hw.gpu_name if hw.cuda else None, models=choices, missing=missing, fonts=FONTS, presets=PRESETS,
    )
