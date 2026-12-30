"""Talks to Supabase Auth. Passwords go straight there and are never stored or logged here."""
import logging

import httpx

from ..errors import AppError

log = logging.getLogger(__name__)

MESSAGES = {
    "invalid_credentials": ("The email or password is not correct.", 401),
    "invalid_grant": ("The email or password is not correct.", 401),
    "email_not_confirmed": ("Confirm your email first. Open the link we sent you.", 403),
    "user_already_exists": ("There is already an account with this email. Log in instead.", 409),
    "email_exists": ("There is already an account with this email. Log in instead.", 409),
    "weak_password": ("Choose a stronger password.", 422),
    "same_password": ("Choose a password that is different from your current one.", 422),
    "signup_disabled": ("New sign-ups are closed at the moment.", 403),
    "email_address_invalid": ("Check the email address.", 422),
    "validation_failed": ("Check the email address and password.", 422),
    "over_email_send_rate_limit": ("Too many emails were sent. Wait a while, then try again.", 429),
    "over_request_rate_limit": ("Too many attempts. Wait a while, then try again.", 429),
    "user_banned": ("This account is disabled.", 403),
}


class SupabaseAuth:
    def __init__(self, url: str, public_key: str, secret_key: str):
        self._public, self._secret = public_key, secret_key
        self._http = httpx.Client(base_url=f"{url.rstrip('/')}/auth/v1", timeout=20)

    def _call(self, method: str, path: str, key: str | None = None, bearer: str | None = None, **kwargs):
        key = key or self._public
        headers = {"apikey": key, "Authorization": f"Bearer {bearer or key}"}
        try:
            response = self._http.request(method, path, headers=headers, **kwargs)
        except httpx.HTTPError as err:
            log.error("Supabase Auth can't be reached: %s", type(err).__name__)
            raise AppError("auth_unavailable", "Logging in isn't possible right now. Try again in a moment.", 503)
        data = response.json() if response.content and "json" in response.headers.get("content-type", "") else {}
        if response.is_success:
            return data
        code = str(data.get("error_code") or data.get("error") or "")
        message, status = MESSAGES.get(code, (None, None))
        if message is None:
            log.error("Supabase Auth answered %s %s", response.status_code, code or "without a code")
            expired = response.status_code in (401, 403)
            raise AppError("auth_failed", "This link has expired. Ask for a new one." if expired and bearer
                           else "That didn't work. Try again in a moment.", 401 if expired and bearer else 502)
        raise AppError(code, message, status)

    def sign_up(self, email: str, password: str, name: str, redirect: str) -> dict:
        """Returns {access_token, user} when no confirmation is needed, otherwise just the user."""
        return self._call("POST", "/signup", params={"redirect_to": redirect},
                          json={"email": email, "password": password, "data": {"name": name}})

    def log_in(self, email: str, password: str) -> dict:
        return self._call("POST", "/token", params={"grant_type": "password"}, json={"email": email, "password": password})

    def send_reset(self, email: str, redirect: str):
        self._call("POST", "/recover", params={"redirect_to": redirect}, json={"email": email})

    def resend_confirmation(self, email: str, redirect: str):
        self._call("POST", "/resend", params={"redirect_to": redirect}, json={"type": "signup", "email": email})

    def user(self, access_token: str) -> dict:
        return self._call("GET", "/user", bearer=access_token)

    def set_password(self, access_token: str, password: str):
        self._call("PUT", "/user", bearer=access_token, json={"password": password})

    def delete(self, user_id: str):
        self._call("DELETE", f"/admin/users/{user_id}", key=self._secret)
