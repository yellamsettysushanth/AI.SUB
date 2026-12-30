"""The admin pages. Every address here needs an admin account."""
import re

from flask import Blueprint, g, jsonify, request

from ..errors import AppError
from ..security import json_body, limit, platform, require_admin
from ..voice.service import MOST_VOICES, valid_voice_id
from .auth import remove_account
from .billing import PLAN_FIELDS, public_plan

bp = Blueprint("admin", __name__, url_prefix="/api/admin")
SLUG = re.compile(r"^[a-z0-9-]{2,30}$")


@bp.before_request
def only_admins():
    g.admin = require_admin()


def _page():
    size = 25
    return size, max(0, request.args.get("page", 0, type=int)) * size


def _iso(row: dict) -> dict:
    return {k: v.isoformat() if hasattr(v, "isoformat") else str(v) if k in ("id", "user_id") else float(v) if type(v).__name__ == "Decimal" else v for k, v in row.items()}


# ---------- overview ----------
@bp.get("/overview")
def overview():
    db, p = platform().db, platform()
    rate = float(db.setting("usd_per_1000_characters"))
    totals = db.one(
        "select (select count(*) from studio.users)::int as users,"
        " (select count(distinct user_id) from studio.subscriptions where not superseded and period_start <= now() and period_end > now())::int as subscribers,"
        " (select count(*) from studio.usage where characters > 0 and created_at >= date_trunc('month', now()))::int as recordings,"
        " (select coalesce(sum(characters), 0) from studio.usage where created_at >= date_trunc('month', now()))::bigint as characters,"
        " (select coalesce(sum(provider_characters), 0) from studio.usage where created_at >= date_trunc('month', now()))::bigint as provider_characters,"
        " (select coalesce(sum(amount_paise), 0) from studio.payments where status = 'captured' and created_at >= date_trunc('month', now()))::bigint as revenue_paise")
    days = db.all("select d::date as day, coalesce(sum(u.characters), 0)::int as characters, count(u.id) filter (where u.characters > 0)::int as recordings"
                  " from generate_series(current_date - 29, current_date, interval '1 day') d left join studio.usage u on u.created_at::date = d::date group by d order by d")
    voices = db.all("select voice_id, count(*)::int as recordings, sum(characters)::int as characters from studio.usage"
                    " where characters > 0 and created_at >= date_trunc('month', now()) group by voice_id order by 3 desc")
    problems = db.all("select g.created_at, g.voice_name, g.error_detail, u.email from studio.generations g join studio.users u on u.id = g.user_id"
                      " where g.status = 'failed' order by g.created_at desc limit 8")
    account, account_error = None, None
    if p.provider:
        try:
            account = p.provider.account()
        except AppError as err:
            account_error = getattr(err, "detail", "") or err.message
    return jsonify(ok=True, totals={**totals, "cost_usd": round(totals["provider_characters"] / 1000 * rate, 2)}, rate=rate, model=db.setting("model"),
                   days=[_iso(d) for d in days], voices=voices, problems=[_iso(x) for x in problems],
                   provider=account, provider_error=account_error, missing=p.missing, app_url=p.config.APP_URL)


@bp.put("/settings")
def settings():
    data, db = json_body(), platform().db
    model, rate = data.get("model"), data.get("rate")
    if not isinstance(model, str) or not re.fullmatch(r"[a-z0-9_.-]{3,60}", model):
        raise AppError("bad_model", "Enter a model ID, for example eleven_multilingual_v2.", 422)
    if platform().provider:
        known = [m["model_id"] for m in platform().provider.models() if m.get("can_do_text_to_speech", True)]
        if model not in known:
            raise AppError("bad_model", "Your ElevenLabs account doesn't offer this model for speech.", 422)
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not 0 <= rate <= 100:
        raise AppError("bad_rate", "Enter the price in US dollars for 1,000 characters.", 422)
    with db.transaction() as conn:
        for key, value in (("model", model), ("usd_per_1000_characters", str(rate))):
            conn.execute("update studio.settings set value = %s where key = %s", (value, key))
    return jsonify(ok=True)


# ---------- users ----------
@bp.get("/users")
def users():
    size, offset = _page()
    search = f"%{request.args.get('search', '')[:100].strip().replace('%', '')}%"
    rows = platform().db.all(
        "select u.id, u.email, u.name, u.role, u.status, u.bonus_characters, u.created_at, u.last_login_at,"
        " coalesce((select sum(characters) from studio.usage x where x.user_id = u.id and x.created_at >= date_trunc('month', now())), 0)::int as characters,"
        " coalesce((select p.name from studio.subscriptions s join studio.plans p on p.id = s.plan_id where s.user_id = u.id and not s.superseded"
        "   and s.period_start <= now() and s.period_end > now() order by p.position desc limit 1), 'Free') as plan, count(*) over ()::int as total"
        " from studio.users u where u.email ilike %s or u.name ilike %s order by u.created_at desc limit %s offset %s", search, search, size, offset)
    return jsonify(ok=True, users=[_iso(r) for r in rows], total=rows[0]["total"] if rows else 0, page_size=size)


def _user(ident) -> dict:
    row = platform().db.one("select * from studio.users where id::text = %s", str(ident))
    if not row:
        raise AppError("not_found", "This user does not exist.", 404)
    return row


@bp.patch("/users/<ident>")
def change_user(ident):
    user, data, db = _user(ident), json_body(), platform().db
    status, bonus = data.get("status", user["status"]), data.get("bonus_characters", user["bonus_characters"])
    if status not in ("active", "disabled"):
        raise AppError("bad_status", "Choose active or disabled.", 422)
    if isinstance(bonus, bool) or not isinstance(bonus, int) or not 0 <= bonus <= 10_000_000:
        raise AppError("bad_bonus", "Enter a number of characters.", 422)
    if user["id"] == g.admin["id"] and status != "active":
        raise AppError("own_account", "You can't disable your own account.", 409)
    db.run("update studio.users set status = %s, bonus_characters = %s where id = %s", status, bonus, user["id"])
    if status == "disabled":
        platform().accounts.close_all(user["id"])
    return jsonify(ok=True)


@bp.delete("/users/<ident>")
def delete_user(ident):
    user = _user(ident)
    if user["id"] == g.admin["id"]:
        raise AppError("own_account", "Delete your own account on the account page.", 409)
    remove_account(user)
    return jsonify(ok=True)


# ---------- plans ----------
@bp.get("/plans")
def plans():
    rows = platform().db.all("select * from studio.plans order by position")
    rate = float(platform().db.setting("usd_per_1000_characters"))
    return jsonify(ok=True, plans=[{**public_plan(p), "full_use_cost_usd": round(p["monthly_characters"] / 1000 * rate, 2)} for p in rows])


@bp.put("/plans/<ident>")
def change_plan(ident):
    data, db = json_body(), platform().db
    plan = db.one("select * from studio.plans where id = %s", ident)
    if not plan:
        raise AppError("not_found", "This plan does not exist.", 404)

    def number(key, low, high, empty=False):
        value = data.get(key, plan[key])
        if empty and value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise AppError("bad_plan", f"Check the value for {key.replace('_', ' ')}.", 422)
        return value

    new = {
        "price_inr": 0 if ident == "free" else number("price_inr", 1, 500_000),
        "monthly_characters": number("monthly_characters", 0, 100_000_000), "max_characters": number("max_characters", 1, 100_000),
        "monthly_generations": number("monthly_generations", 1, 1_000_000, True), "history_limit": number("history_limit", 1, 1_000_000, True),
        "priority": number("priority", 0, 10),
    }
    for key in ("downloads", "all_voices", "premium_controls"):
        new[key] = data.get(key, plan[key])
        if not isinstance(new[key], bool):
            raise AppError("bad_plan", f"Check the value for {key.replace('_', ' ')}.", 422)
    assert set(new) <= set(PLAN_FIELDS)
    db.run(f"update studio.plans set {', '.join(f'{k} = %s' for k in new)} where id = %s", *new.values(), ident)
    return jsonify(ok=True)


# ---------- voices ----------
@bp.get("/voices")
def voices():
    rows = platform().voices.voices(everything=True)
    return jsonify(ok=True, most=MOST_VOICES, voices=[
        {**{k: v[k] for k in ("id", "name", "tagline", "style", "suited_for", "provider_voice_id", "provider_name", "enabled", "on_free_plan", "position")},
         "from_env": not v["provider_voice_id"] and bool(v["effective_voice_id"])} for v in rows])


def _voice_values(data: dict, old: dict) -> dict:
    new = {}
    for key, most in (("name", 40), ("tagline", 80), ("style", 200)):
        value = data.get(key, old.get(key, ""))
        if not isinstance(value, str) or len(value) > most or (key == "name" and not value.strip()):
            raise AppError("bad_voice", f"Check the {key}.", 422)
        new[key] = value.strip()
    suited = data.get("suited_for", old.get("suited_for", []))
    if not isinstance(suited, list) or len(suited) > 8 or not all(isinstance(s, str) and len(s) <= 40 for s in suited):
        raise AppError("bad_voice", "Check the list of uses.", 422)
    new["suited_for"] = [s.strip() for s in suited if s.strip()]
    for key in ("enabled", "on_free_plan"):
        new[key] = data.get(key, old.get(key, False))
        if not isinstance(new[key], bool):
            raise AppError("bad_voice", f"Check the value for {key}.", 422)
    provider_id = data.get("provider_voice_id", old.get("provider_voice_id")) or None
    new["provider_voice_id"], new["provider_name"] = provider_id, old.get("provider_name")
    if provider_id and provider_id != old.get("provider_voice_id"):
        if not valid_voice_id(provider_id):
            raise AppError("bad_voice_id", "This is not a valid ElevenLabs voice ID.", 422)
        # Ask ElevenLabs, so a wrong ID is noticed here and not by a customer.
        new["provider_name"] = platform().voices.require_provider().voice(provider_id)["name"]
    if not provider_id:
        new["provider_name"] = None
    return new


def _check_count(conn, ident: str, enabled: bool):
    conn.execute("lock table studio.voices in share row exclusive mode")
    others = conn.execute("select count(*)::int as n from studio.voices where enabled and id <> %s", (ident,)).fetchone()["n"]
    if enabled and others >= MOST_VOICES:
        raise AppError("too_many_voices", f"The app shows exactly {MOST_VOICES} voices. Turn one off first.", 409)


@bp.post("/voices")
def add_voice():
    data = json_body()
    ident = data.get("id")
    if not isinstance(ident, str) or not SLUG.match(ident):
        raise AppError("bad_voice", "Use small letters, numbers and dashes for the short name.", 422)
    new = _voice_values(data, {})
    with platform().db.transaction() as conn:
        _check_count(conn, ident, new["enabled"])
        added = conn.execute(f"insert into studio.voices (id, {', '.join(new)}) values (%s, {', '.join(['%s'] * len(new))}) on conflict do nothing", (ident, *new.values())).rowcount
    if not added:
        raise AppError("bad_voice", "This short name is already used.", 409)
    return jsonify(ok=True), 201


@bp.put("/voices/<ident>")
def change_voice(ident):
    old = platform().db.one("select * from studio.voices where id = %s", ident)
    if not old:
        raise AppError("not_found", "This voice does not exist.", 404)
    new = _voice_values(json_body(), old)
    with platform().db.transaction() as conn:
        _check_count(conn, ident, new["enabled"])
        conn.execute(f"update studio.voices set {', '.join(f'{k} = %s' for k in new)}, updated_at = now() where id = %s", (*new.values(), ident))
    return jsonify(ok=True)


@bp.get("/voices/search")
def search_voices():
    """Look up real voices and their IDs in your ElevenLabs account or in its public library."""
    limit("voice-search", 30, 60)
    text = request.args.get("text", "").strip()[:80]
    return jsonify(ok=True, voices=platform().voices.require_provider().search(text, request.args.get("library") == "1"))


@bp.post("/voices/<ident>/library")
def use_library_voice(ident):
    """Adds a library voice to your ElevenLabs account and uses it here."""
    data = json_body()
    owner, voice_id, name = data.get("owner_id"), data.get("voice_id"), data.get("name")
    row = platform().db.one("select * from studio.voices where id = %s", ident)
    if not row or not isinstance(owner, str) or not re.fullmatch(r"[A-Za-z0-9]{10,80}", owner) or not valid_voice_id(voice_id) or not isinstance(name, str):
        raise AppError("bad_voice", "Choose a voice from the list.", 422)
    try:
        added = platform().voices.require_provider().add_from_library(owner, voice_id, name[:80])
    except AppError as err:
        raise AppError(err.code, f"ElevenLabs didn't add this voice. {getattr(err, 'detail', '')}".strip(), 502)
    platform().db.run("update studio.voices set provider_voice_id = %s, provider_name = %s, updated_at = now() where id = %s", added, name[:80], ident)
    return jsonify(ok=True)


# ---------- money ----------
@bp.get("/payments")
def payments():
    size, offset = _page()
    rows = platform().db.all("select id, email, plan_id, amount_paise, currency, status, method, created_at, count(*) over ()::int as total"
                             " from studio.payments order by created_at desc limit %s offset %s", size, offset)
    return jsonify(ok=True, payments=[_iso(r) for r in rows], total=rows[0]["total"] if rows else 0, page_size=size)


@bp.get("/subscriptions")
def subscriptions():
    size, offset = _page()
    rows = platform().db.all(
        "select s.id, u.email, p.name as plan, s.price_inr, s.status, s.period_end, s.cancel_at_end, s.created_at, count(*) over ()::int as total"
        " from studio.subscriptions s join studio.users u on u.id = s.user_id join studio.plans p on p.id = s.plan_id"
        " where s.status <> 'created' order by s.created_at desc limit %s offset %s", size, offset)
    return jsonify(ok=True, subscriptions=[_iso(r) for r in rows], total=rows[0]["total"] if rows else 0, page_size=size)
