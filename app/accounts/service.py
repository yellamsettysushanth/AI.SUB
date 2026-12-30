"""Accounts and login sessions."""
import hashlib
import secrets
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..errors import AppError

DAYS = 30


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, db, auth, admin_emails: set[str], audio_dir: Path):
        self.db, self.auth, self.admin_emails, self.audio_dir = db, auth, admin_emails, audio_dir

    def open_session(self, person: dict) -> tuple[str, dict]:
        """`person` is a user as confirmed by Supabase. Only a hash of the session key is stored."""
        email = (person.get("email") or "").lower()
        confirmed = person.get("email_confirmed_at") or person.get("confirmed_at")
        name = str((person.get("user_metadata") or {}).get("name") or "")[:80]
        make_admin = bool(confirmed) and email in self.admin_emails
        token = secrets.token_urlsafe(32)
        with self.db.transaction() as conn:
            user = conn.execute(
                "insert into studio.users (id, email, name, role, last_login_at) values (%s, %s, %s, %s, now())"
                " on conflict (id) do update set email = excluded.email, last_login_at = now(), role = excluded.role returning *",
                (person["id"], email, name, "admin" if make_admin else "user")).fetchone()
            if user["status"] == "disabled":
                raise AppError("account_disabled", "This account is disabled. Contact support.", 403)
            conn.execute("delete from studio.sessions where expires_at < now()")
            conn.execute("insert into studio.sessions (token_hash, user_id, expires_at) values (%s, %s, %s)",
                         (_hash(token), user["id"], datetime.now(timezone.utc) + timedelta(days=DAYS)))
        return token, user

    def user_for(self, token: str | None) -> dict | None:
        if not token or len(token) > 200:
            return None
        return self.db.one(
            "select u.* from studio.sessions s join studio.users u on u.id = s.user_id"
            " where s.token_hash = %s and s.expires_at > now() and u.status = 'active'", _hash(token))

    def close_session(self, token: str | None):
        if token:
            self.db.run("delete from studio.sessions where token_hash = %s", _hash(token))

    def close_all(self, user_id, keep: str | None = None):
        self.db.run("delete from studio.sessions where user_id = %s and token_hash <> %s", user_id, _hash(keep) if keep else "")

    def delete(self, user_id):
        """Removes the login, all records and all recordings. Payment records stay, without the person."""
        self.auth.delete(str(user_id))
        self.db.run("delete from studio.users where id = %s", user_id)
        shutil.rmtree(self.audio_dir / str(user_id), ignore_errors=True)
