"""The web page itself and the facts it needs about this computer."""
from flask import Blueprint, jsonify, render_template

from ..media import ffmpeg
from ..media.probe import EXTENSIONS
from ..security import owner_id
from ..subtitles.style import FONTS, PRESETS
from ..transcription import models
from ..transcription.hardware import detect, make_plan
from .common import services

bp = Blueprint("pages", __name__)


@bp.get("/")
def index():
    owner_id()
    return render_template("index.html", brand=services().config.BRAND_NAME)


@bp.get("/api/config")
def config():
    owner_id()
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
