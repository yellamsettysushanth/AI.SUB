"""The Razorpay API. Every signature is checked here, on the server."""
import hashlib
import hmac
import logging

import httpx

from ..errors import AppError

log = logging.getLogger(__name__)


class RazorpayError(AppError):
    def __init__(self, message, status, detail=""):
        super().__init__("payment_provider", message, status)
        self.detail = detail


class Razorpay:
    def __init__(self, key_id: str, key_secret: str, webhook_secret: str, url: str):
        self.key_id, self._secret, self._webhook_secret = key_id, key_secret, webhook_secret
        self._http = httpx.Client(base_url=url, auth=(key_id, key_secret), timeout=30)

    def _call(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as err:
            log.error("Razorpay can't be reached: %s", type(err).__name__)
            raise RazorpayError("The payment service can't be reached. Try again in a moment.", 503)
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.is_success:
            return data
        detail = str((data.get("error") or {}).get("description") or "")[:300]
        log.error("Razorpay answered %s to %s %s: %s", response.status_code, method, path, detail)
        raise RazorpayError("The payment service did not accept the request. Try again, or contact support.", 502, detail)

    def create_plan(self, name: str, price_inr: int) -> str:
        return self._call("POST", "/v1/plans", json={
            "period": "monthly", "interval": 1,
            "item": {"name": name, "amount": price_inr * 100, "currency": "INR"}})["id"]

    def create_subscription(self, plan_id: str, notes: dict, start_at: int | None = None) -> dict:
        # 120 months is ten years. Razorpay needs a number, and people can cancel at any time.
        body = {"plan_id": plan_id, "total_count": 120, "quantity": 1, "customer_notify": 1, "notes": notes}
        if start_at:
            body["start_at"] = start_at
        return self._call("POST", "/v1/subscriptions", json=body)

    def subscription(self, subscription_id: str) -> dict:
        return self._call("GET", f"/v1/subscriptions/{subscription_id}")

    def cancel(self, subscription_id: str, at_end: bool) -> dict:
        return self._call("POST", f"/v1/subscriptions/{subscription_id}/cancel", json={"cancel_at_cycle_end": at_end})

    def payment(self, payment_id: str) -> dict:
        return self._call("GET", f"/v1/payments/{payment_id}")

    # ---------- signatures ----------
    def valid_checkout(self, payment_id: str, subscription_id: str, signature: str) -> bool:
        expected = hmac.new(self._secret.encode(), f"{payment_id}|{subscription_id}".encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected.encode(), signature.encode())

    def valid_webhook(self, body: bytes, signature: str) -> bool:
        if not self._webhook_secret:
            return False
        expected = hmac.new(self._webhook_secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected.encode(), signature.encode())
