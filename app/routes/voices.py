"""Voices, new recordings and the history."""
from flask import Blueprint, Response, jsonify, request, send_file

from ..errors import AppError
from ..security import json_body, limit, platform, require_user

bp = Blueprint("voices", __name__, url_prefix="/api")


def _service():
    if platform().voices is None:
        raise AppError("accounts_not_configured", "Accounts aren't set up yet. The site owner has to add the Supabase settings.", 503)
    return platform().voices


def public(row: dict) -> dict:
    return {"id": str(row["id"]), "status": row["status"], "progress": round(row["progress"], 3), "error": row["error"],
            "voice": row["voice_id"], "voice_name": row["voice_name"], "text": row["text"], "characters": row["characters"],
            "settings": row["settings"], "duration": row["duration"], "bytes": row["bytes"], "created_at": row["created_at"].isoformat()}


@bp.get("/voices")
def voices():
    """Public, so visitors can hear the voices before they sign up. Voice IDs are not included."""
    if platform().voices is None:
        from ..accounts.db import VOICES
        rows = [{"id": v[0], "name": v[1], "tagline": v[2], "style": v[3], "suited_for": v[4], "on_free_plan": v[5], "effective_voice_id": None} for v in VOICES]
    else:
        rows = platform().voices.voices()
    return jsonify(ok=True, voices=[{**{k: v[k] for k in ("id", "name", "tagline", "style", "suited_for", "on_free_plan")},
                                     "ready": bool(v["effective_voice_id"]) and platform().provider is not None} for v in rows])


@bp.get("/voices/<slug>/preview")
def preview(slug):
    limit("preview", 60, 60)
    sound = _service().preview(slug)
    return Response(sound, mimetype="audio/mpeg", headers={"Cache-Control": "public, max-age=3600"})


@bp.post("/generations")
def create():
    user = require_user()
    limit("generate", 20, 60, str(user["id"]))
    row = _service().create(user, json_body())
    return jsonify(ok=True, generation=public(row)), 202


@bp.get("/generations")
def history():
    user = require_user()
    offset, size = (request.args.get(k, d, type=int) for k, d in (("offset", 0), ("limit", 20)))
    plan = platform().billing.status(user)["plan"]
    rows, total = _service().history(user, plan, min(max(size, 1), 50), max(offset, 0))
    return jsonify(ok=True, generations=[public(r) for r in rows], total=total, history_limit=plan["history_limit"])


@bp.get("/generations/<ident>")
def one(ident):
    return jsonify(ok=True, generation=public(_service().get(require_user(), ident)))


@bp.get("/generations/<ident>/audio")
def audio(ident):
    path = _service().file(_service().get(require_user(), ident))
    return send_file(path, mimetype="audio/mpeg", conditional=True)


@bp.get("/generations/<ident>/download")
def download(ident):
    user = require_user()
    if not platform().billing.status(user)["plan"]["downloads"]:
        raise AppError("upgrade_required", "MP3 downloads are part of the paid plans.", 402)
    row = _service().get(user, ident)
    name = f"{row['voice_id']}-{row['created_at']:%Y-%m-%d-%H%M%S}.mp3"
    return send_file(_service().file(row), mimetype="audio/mpeg", as_attachment=True, download_name=name, conditional=True)


@bp.delete("/generations/<ident>")
def delete(ident):
    _service().delete(require_user(), ident)
    return jsonify(ok=True)
