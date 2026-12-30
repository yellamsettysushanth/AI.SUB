"""Plans, payments and the messages Razorpay sends."""
import json

from flask import Blueprint, jsonify, request

from ..accounts.db import PLANS
from ..errors import AppError
from ..security import json_body, limit, platform, require_user

bp = Blueprint("billing", __name__, url_prefix="/api")
PLAN_FIELDS = ("id", "name", "price_inr", "monthly_characters", "max_characters", "monthly_generations", "history_limit",
               "downloads", "all_voices", "premium_controls", "priority", "position")


def public_plan(plan: dict) -> dict:
    return {k: plan[k] for k in PLAN_FIELDS}


def public_status(status: dict) -> dict:
    current = status["subscription"]
    return {
        "plan": public_plan(status["plan"]), "used": status["used"], "limit": status["limit"], "remaining": status["remaining"],
        "generations_left": status["generations_left"], "period_end": status["period_end"].isoformat(),
        "renews": bool(current) and not current["cancel_at_end"] and current["status"] in ("active", "pending"),
        "payment_problem": bool(current) and current["status"] in ("pending", "halted"),
    }


@bp.get("/plans")
def plans():
    db = platform().db
    rows = db.all("select * from studio.plans order by position") if db else PLANS
    return jsonify(ok=True, plans=[public_plan(p) for p in rows], payments_ready=platform().razorpay is not None)


@bp.get("/billing")
def overview():
    user, billing = require_user(), platform().billing
    billing.sync(user, force=request.args.get("check") == "1" and _may_check(user))
    db = platform().db
    planned = db.one("select s.plan_id, p.name, s.starts_at from studio.subscriptions s join studio.plans p on p.id = s.plan_id"
                     " where s.user_id = %s and s.status = 'authenticated' and s.period_end is null and not s.superseded order by s.created_at desc limit 1", user["id"])
    payments = db.all("select id, plan_id, amount_paise, currency, status, method, created_at from studio.payments where user_id = %s order by created_at desc limit 100", user["id"])
    return jsonify(
        ok=True, **public_status(billing.status(user)), payments_ready=platform().razorpay is not None,
        planned={"plan": planned["name"], "starts_at": planned["starts_at"].isoformat() if planned["starts_at"] else None} if planned else None,
        payments=[{**p, "created_at": p["created_at"].isoformat()} for p in payments])


def _may_check(user) -> bool:
    limit("billing-check", 40, 300, str(user["id"]))
    return True


@bp.post("/billing/checkout")
def checkout():
    user = require_user()
    limit("checkout", 10, 600, str(user["id"]))
    details = platform().billing.checkout(user, json_body().get("plan"))
    details["starts_at"] = details["starts_at"].isoformat() if details["starts_at"] else None
    return jsonify(ok=True, checkout=details, email=user["email"], name=user["name"])


@bp.post("/billing/confirm")
def confirm():
    user = require_user()
    limit("billing-confirm", 20, 600, str(user["id"]))
    return jsonify(ok=True, status=platform().billing.confirm(user, json_body()))


@bp.post("/billing/cancel")
def cancel():
    user = require_user()
    json_body()
    platform().billing.cancel(user)
    return jsonify(ok=True)


@bp.post("/webhooks/razorpay")
def webhook():
    """Only messages with Razorpay's own signature are read."""
    if platform().razorpay is None or platform().billing is None:
        raise AppError("payments_not_configured", "Payments aren't set up.", 503)
    body = request.get_data(cache=True)
    if not platform().razorpay.valid_webhook(body, request.headers.get("X-Razorpay-Signature", "")):
        raise AppError("bad_signature", "The signature is not valid.", 400)
    try:
        event = json.loads(body)
    except ValueError:
        event = None
    if not isinstance(event, dict):
        raise AppError("bad_request", "The message can't be read.", 400)
    platform().billing.webhook(body, request.headers.get("X-Razorpay-Event-Id", "")[:100], event)
    return jsonify(ok=True)
