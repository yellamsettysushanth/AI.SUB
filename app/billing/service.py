"""Plans, monthly allowances and subscriptions.

The rule for paid access: Razorpay itself has confirmed a paid period, and that period has not ended.
Nothing the browser says can start a plan. The browser only tells the server when to ask Razorpay.
"""
import hashlib
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone

from ..errors import AppError

log = logging.getLogger(__name__)
GRACE = timedelta(days=2)               # time for Razorpay to repeat a failed renewal
PAYMENT_ID = re.compile(r"^pay_[A-Za-z0-9]{6,40}$")


def now() -> datetime:
    return datetime.now(timezone.utc)


def _time(seconds) -> datetime | None:
    return datetime.fromtimestamp(int(seconds), timezone.utc) if seconds else None


class Billing:
    def __init__(self, db, razorpay):
        self.db, self.razorpay = db, razorpay

    def require_razorpay(self):
        if self.razorpay is None:
            raise AppError("payments_not_configured", "Payments aren't set up yet. The site owner has to add the Razorpay keys.", 503)
        return self.razorpay

    # ---------- what someone may use right now ----------
    def _current(self, user_id, conn) -> dict | None:
        """The best subscription with a paid period that is still running."""
        rows = conn.execute(
            "select s.*, p.position, exists (select 1 from studio.subscriptions n where n.replaces = s.id and n.status = 'authenticated') as followed from studio.subscriptions s join studio.plans p on p.id = s.plan_id"
            " where s.user_id = %s and not s.superseded and s.period_end is not null order by p.position desc, s.period_end desc", (user_id,)).fetchall()
        for row in rows:
            renewing = row["status"] in ("active", "pending") and not row["cancel_at_end"]
            grace = GRACE if renewing or row["followed"] else timedelta(0)
            if row["period_start"] <= now() < row["period_end"] + grace:
                return row
        return None

    def status(self, user: dict, conn=None) -> dict:
        if conn is None:
            with self.db.transaction() as conn:
                return self.status(user, conn)
        current = self._current(user["id"], conn)
        plan = conn.execute("select * from studio.plans where id = %s", (current["plan_id"] if current else "free",)).fetchone()
        if current:
            start, end = current["period_start"], current["period_end"]
        else:                                               # the free allowance follows the calendar month
            start = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            end = (start + timedelta(days=32)).replace(day=1)
        used = conn.execute("select coalesce(sum(characters), 0)::int as characters, count(*) filter (where characters > 0) as generations"
                            " from studio.usage where user_id = %s and created_at >= %s", (user["id"], start)).fetchone()
        limit = plan["monthly_characters"] + user["bonus_characters"]
        return {"plan": plan, "subscription": current, "period_start": start, "period_end": end, "used": used["characters"], "limit": limit,
                "remaining": max(0, limit - used["characters"]),
                "generations_left": None if plan["monthly_generations"] is None else max(0, plan["monthly_generations"] - used["generations"])}

    # ---------- starting and changing a plan ----------
    def _razorpay_plan(self, plan: dict) -> str:
        """Razorpay plans can't be changed, so a new price gets a new Razorpay plan. Existing subscribers keep theirs."""
        if plan["razorpay_plan_id"] and plan["razorpay_plan_price"] == plan["price_inr"]:
            return plan["razorpay_plan_id"]
        ident = self.require_razorpay().create_plan(f"{plan['name']} monthly", plan["price_inr"])
        self.db.run("update studio.plans set razorpay_plan_id = %s, razorpay_plan_price = %s where id = %s", ident, plan["price_inr"], plan["id"])
        return ident

    def checkout(self, user: dict, plan_id) -> dict:
        """Upgrades start now. A cheaper plan starts when the time already paid for is over."""
        razorpay = self.require_razorpay()
        plan = self.db.one("select * from studio.plans where id = %s and price_inr > 0", plan_id) if isinstance(plan_id, str) else None
        if not plan:
            raise AppError("unknown_plan", "Choose one of the paid plans.", 404)
        self.sync(user)
        with self.db.transaction() as conn:
            current = self._current(user["id"], conn)
            waiting = conn.execute("select * from studio.subscriptions where user_id = %s and status = 'authenticated' and period_end is null and not superseded", (user["id"],)).fetchone()
        if waiting:
            raise AppError("change_scheduled", "A plan change is already planned. Cancel it first if you want something else.", 409)
        if current and current["plan_id"] == plan["id"] and not current["cancel_at_end"]:
            raise AppError("same_plan", f"You already have {plan['name']}.", 409)
        later = bool(current) and plan["position"] <= current["position"]     # downgrade, or the same plan again after cancelling
        starts = current["period_end"] if later else None

        # An unfinished checkout is used again, so clicking twice doesn't leave two subscriptions behind.
        open_one = self.db.one("select * from studio.subscriptions where user_id = %s and plan_id = %s and status = 'created' and price_inr = %s"
                               " and starts_at is not distinct from %s and created_at > now() - interval '20 minutes' order by created_at desc limit 1",
                               user["id"], plan["id"], plan["price_inr"], starts)
        if not open_one:
            made = razorpay.create_subscription(self._razorpay_plan(plan), {"user_id": str(user["id"]), "plan": plan["id"]}, int(starts.timestamp()) if starts else None)
            open_one = self.db.one("insert into studio.subscriptions (id, user_id, plan_id, razorpay_id, status, price_inr, starts_at, replaces)"
                                   " values (%s, %s, %s, %s, 'created', %s, %s, %s) returning *",
                                   uuid.uuid4(), user["id"], plan["id"], made["id"], plan["price_inr"], starts, current["id"] if current else None)
        return {"key": razorpay.key_id, "subscription_id": open_one["razorpay_id"], "plan": plan["name"], "price_inr": plan["price_inr"], "starts_at": starts}

    def confirm(self, user: dict, data: dict) -> str:
        """After Checkout: check the signature, then ask Razorpay what really happened."""
        razorpay = self.require_razorpay()
        payment_id, subscription_id, signature = (data.get(k) for k in ("razorpay_payment_id", "razorpay_subscription_id", "razorpay_signature"))
        if not all(isinstance(v, str) for v in (payment_id, subscription_id, signature)) or not PAYMENT_ID.match(payment_id):
            raise AppError("bad_request", "The payment details are incomplete.")
        row = self.db.one("select * from studio.subscriptions where razorpay_id = %s and user_id = %s", subscription_id, user["id"])
        if not row or not razorpay.valid_checkout(payment_id, row["razorpay_id"], signature):
            raise AppError("bad_signature", "This payment could not be verified. Your plan was not changed.", 400)
        payment = razorpay.payment(payment_id)
        row = self.apply(razorpay.subscription(row["razorpay_id"]), payment)
        return row["status"]

    # ---------- keeping in step with Razorpay ----------
    def apply(self, entity: dict, payment: dict | None = None) -> dict | None:
        """Store what Razorpay says about a subscription. Safe to repeat, and safe in any order."""
        with self.db.transaction() as conn:
            row = conn.execute("select * from studio.subscriptions where razorpay_id = %s for update", (entity.get("id"),)).fetchone()
            if row is None:
                return None
            start, end = _time(entity.get("current_start")), _time(entity.get("current_end"))
            paid = int(entity.get("paid_count") or 0) > 0 and entity.get("status") in ("active", "completed") and start and end
            if paid and (row["period_end"] is None or end > row["period_end"]):
                conn.execute("update studio.subscriptions set period_start = %s, period_end = %s where id = %s", (start, end, row["id"]))
            # A late message must not bring an ended subscription back to life.
            final = row["status"] in ("cancelled", "completed", "expired")
            row = conn.execute("update studio.subscriptions set status = %s, synced_at = now() where id = %s returning *",
                               (row["status"] if final else str(entity.get("status") or row["status"]), row["id"])).fetchone()
            if payment and payment.get("id"):
                self._record(conn, row, payment)
        self._finish_change(row)
        return row

    def _record(self, conn, row: dict, payment: dict):
        email = conn.execute("select email from studio.users where id = %s", (row["user_id"],)).fetchone()["email"]
        conn.execute(
            "insert into studio.payments (id, user_id, email, plan_id, razorpay_subscription_id, amount_paise, currency, status, method, created_at)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict (id) do update set status ="
            " case when studio.payments.status in ('captured', 'refunded') and excluded.status in ('created', 'authorized') then studio.payments.status else excluded.status end",
            (payment["id"], row["user_id"], email, row["plan_id"], row["razorpay_id"], int(payment.get("amount") or 0),
             str(payment.get("currency") or "INR"), str(payment.get("status") or "unknown"), payment.get("method"), _time(payment.get("created_at")) or now()))

    def _finish_change(self, row: dict):
        """Once the new plan is confirmed, stop the old one so nobody pays twice."""
        started = row["period_end"] is not None and not row["starts_at"]
        planned = bool(row["starts_at"]) and row["status"] in ("authenticated", "active")
        if not row["replaces"] or not (started or planned):
            return
        old = self.db.one("select * from studio.subscriptions where id = %s", row["replaces"])
        if not old or old["superseded"] or (planned and old["cancel_at_end"]):
            return
        if old["status"] not in ("cancelled", "completed", "expired") and not old["cancel_at_end"] or (started and old["status"] == "active"):
            try:
                self.razorpay.cancel(old["razorpay_id"], at_end=not started)
            except AppError as err:
                fresh = self.razorpay.subscription(old["razorpay_id"])
                if fresh.get("status") not in ("cancelled", "completed", "expired"):
                    log.error("The old subscription %s could not be cancelled and will be tried again: %s", old["razorpay_id"], getattr(err, "detail", ""))
                    return                                    # sync() repeats this
        self.db.run("update studio.subscriptions set cancel_at_end = true, superseded = %s, status = case when %s then 'cancelled' else status end where id = %s", started, started, old["id"])

    def sync(self, user: dict, force: bool = False):
        """Ask Razorpay again when something is due: a renewal, a planned start or an unfinished change."""
        if self.razorpay is None:
            return
        rows = self.db.all(
            "select * from studio.subscriptions s where user_id = %s and not superseded and status not in ('cancelled', 'completed', 'expired')"
            " and (synced_at < now() - interval '60 seconds' or %s) and (status <> 'created' or created_at > now() - interval '1 day')"
            " and (period_end is null or period_end < now() or status = 'pending'"
            "   or exists (select 1 from studio.subscriptions o where o.id = s.replaces and not o.cancel_at_end))", user["id"], force)
        for row in rows:
            try:
                self.apply(self.razorpay.subscription(row["razorpay_id"]))
            except AppError:
                log.warning("Subscription %s could not be checked", row["razorpay_id"])

    def cancel(self, user: dict) -> str:
        """Stops the next payment. What is already paid for can be used until its end."""
        razorpay = self.require_razorpay()
        rows = self.db.all("select * from studio.subscriptions where user_id = %s and not superseded and not cancel_at_end and status in ('authenticated', 'active', 'pending', 'halted')", user["id"])
        if not rows:
            raise AppError("no_subscription", "There is no running subscription to cancel.", 409)
        # A planned change is dropped first. If there is one, the current plan is already set to end.
        for row in rows:
            running = row["period_end"] is not None and row["status"] == "active"
            try:
                razorpay.cancel(row["razorpay_id"], at_end=running)
            except AppError:
                if razorpay.subscription(row["razorpay_id"]).get("status") not in ("cancelled", "completed", "expired"):
                    raise
            self.db.run("update studio.subscriptions set cancel_at_end = true, status = case when %s then status else 'cancelled' end where id = %s", running, row["id"])
        return "cancelled"

    def stop_everything(self, user_id):
        """Before an account is deleted: end all subscriptions at once, or refuse to delete the account."""
        for row in self.db.all("select * from studio.subscriptions where user_id = %s and status in ('created', 'authenticated', 'active', 'pending', 'halted')", user_id):
            if row["status"] == "created" and self.razorpay is None:
                continue
            razorpay = self.require_razorpay()
            try:
                razorpay.cancel(row["razorpay_id"], at_end=False)
            except AppError:
                if razorpay.subscription(row["razorpay_id"]).get("status") not in ("created", "cancelled", "completed", "expired"):
                    raise

    # ---------- webhooks ----------
    def webhook(self, body: bytes, event_id: str, event: dict):
        payload = event.get("payload") or {}
        name = str(event.get("event") or "")
        subscription = (payload.get("subscription") or {}).get("entity")
        payment = (payload.get("payment") or {}).get("entity")
        ident = event_id or hashlib.sha256(body).hexdigest()
        if self.db.one("select 1 as seen from studio.webhook_events where id = %s", ident):
            return
        if subscription and name.startswith("subscription."):
            self.apply(subscription, payment)
        elif name.startswith("refund.") and payment:
            self.db.run("update studio.payments set status = 'refunded' where id = %s and %s >= amount_paise", payment.get("id"), int(payment.get("amount_refunded") or 0))
        # Marked as done only now: if something above failed, Razorpay sends it again.
        self.db.run("insert into studio.webhook_events (id, event) values (%s, %s) on conflict do nothing", ident, name[:80])
