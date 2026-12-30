"""Sign up, log in, reset a password, and manage your own account."""
import re

from flask import Blueprint, jsonify, make_response, request

from ..errors import AppError
from ..security import SESSION_COOKIE, json_body, limit, platform, require_user
from .common import services

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s.]{2,}$")


def accounts():
    if platform().accounts is None:
        raise AppError("accounts_not_configured", "Accounts aren't set up yet. The site owner has to add the Supabase settings.", 503)
    return platform().accounts


def _email(data) -> str:
    email = data.get("email")
    if not isinstance(email, str) or len(email) > 254 or not EMAIL.match(email.strip()):
        raise AppError("bad_email", "Enter a valid email address.", 422)
    return email.strip().lower()


def _password(data, key="password", new=False) -> str:
    password = data.get(key)
    if not isinstance(password, str) or not password or len(password) > 72:
        raise AppError("bad_password", "Enter a password of up to 72 characters.", 422)
    if new and len(password) < 8:
        raise AppError("weak_password", "Use at least 8 characters.", 422)
    return password


def _token(data) -> str:
    token = data.get("access_token")
    if not isinstance(token, str) or not 20 <= len(token) <= 4096:
        raise AppError("link_expired", "This link has expired. Ask for a new one.", 401)
    return token


def _logged_in(person: dict):
    token, user = accounts().open_session(person)
    response = make_response(jsonify(ok=True, user=public(user)))
    config = platform().config
    response.set_cookie(SESSION_COOKIE, token, max_age=30 * 86400, httponly=True, samesite="Lax",
                        secure=config.COOKIE_SECURE or config.APP_URL.startswith("https://"))
    return response


def public(user: dict) -> dict:
    return {"id": str(user["id"]), "email": user["email"], "name": user["name"], "role": user["role"], "created_at": user["created_at"].isoformat()}


@bp.post("/signup")
def signup():
    service, data = accounts(), json_body()
    limit("signup", 30, 3600)
    email, password = _email(data), _password(data, new=True)
    name = data.get("name") if isinstance(data.get("name"), str) else ""
    result = service.auth.sign_up(email, password, " ".join(name.split())[:80], f"{platform().config.APP_URL}/auth/confirm")
    if result.get("access_token") and result.get("user"):
        return _logged_in(result["user"])
    # The same answer for new and existing addresses, so nobody can find out who has an account.
    return jsonify(ok=True, user=None, confirm=True), 202


@bp.post("/login")
def login():
    service, data = accounts(), json_body()
    email, password = _email(data), _password(data)
    limit("login-address", 100, 900)
    limit("login-email", 8, 900, email)
    return _logged_in(service.auth.log_in(email, password)["user"])


@bp.post("/confirm")
def confirm():
    """The link in the confirmation email ends here."""
    service, data = accounts(), json_body()
    limit("confirm", 20, 900)
    return _logged_in(service.auth.user(_token(data)))


@bp.post("/resend")
def resend():
    service, email = accounts(), _email(json_body())
    limit("email", 20, 3600)
    limit("email", 3, 3600, email)
    try:
        service.auth.resend_confirmation(email, f"{platform().config.APP_URL}/auth/confirm")
    except AppError as err:
        if err.status in (429, 503):
            raise
    return jsonify(ok=True)


@bp.post("/logout")
def logout():
    if platform().accounts:
        platform().accounts.close_session(request.cookies.get(SESSION_COOKIE))
    response = make_response(jsonify(ok=True))
    response.delete_cookie(SESSION_COOKIE)
    return response


@bp.post("/forgot")
def forgot():
    service, email = accounts(), _email(json_body())
    limit("email", 20, 3600)
    limit("email", 3, 3600, email)
    try:
        service.auth.send_reset(email, f"{platform().config.APP_URL}/reset-password")
    except AppError as err:
        if err.status in (429, 503):
            raise
    return jsonify(ok=True)                       # the same answer whether or not the account exists


@bp.post("/reset")
def reset():
    service, data = accounts(), json_body()
    limit("reset", 10, 900)
    token, password = _token(data), _password(data, new=True)
    person = service.auth.user(token)
    service.auth.set_password(token, password)
    service.close_all(person["id"])               # log out everywhere, in case someone else had access
    return _logged_in(person)


@bp.patch("/profile")
def profile():
    user, name = require_user(), json_body().get("name")
    if not isinstance(name, str) or len(name.strip()) > 80:
        raise AppError("bad_name", "The name can have up to 80 characters.", 422)
    row = platform().db.one("update studio.users set name = %s where id = %s returning *", " ".join(name.split()), user["id"])
    return jsonify(ok=True, user=public(row))


@bp.post("/password")
def password():
    user, data = require_user(), json_body()
    limit("password", 5, 900, str(user["id"]))
    current, new = _password(data, "current"), _password(data, new=True)
    try:
        session = accounts().auth.log_in(user["email"], current)
    except AppError as err:
        if err.code in ("invalid_credentials", "invalid_grant"):
            raise AppError("wrong_password", "Your current password is not correct.", 403)
        raise
    accounts().auth.set_password(session["access_token"], new)
    accounts().close_all(user["id"], keep=request.cookies.get(SESSION_COOKIE))
    return jsonify(ok=True)


@bp.delete("/account")
def delete_account():
    user, data = require_user(), json_body()
    limit("password", 5, 900, str(user["id"]))
    try:
        accounts().auth.log_in(user["email"], _password(data))
    except AppError as err:
        if err.code in ("invalid_credentials", "invalid_grant"):
            raise AppError("wrong_password", "Your password is not correct.", 403)
        raise
    remove_account(user)
    response = make_response(jsonify(ok=True))
    response.delete_cookie(SESSION_COOKIE)
    return response


def remove_account(user: dict):
    """Stops all payments first. Then the login, the recordings and the subtitle projects go."""
    platform().billing.stop_everything(user["id"])
    accounts().delete(user["id"])
    for job in services().store.list(user["id"].hex):
        services().cleaner.delete(job["id"])
