"""Accounts, voices, plans, payments and admin. Needs an empty Postgres database:

    TEST_DATABASE_URL=postgresql://localhost/swarline_test python -m pytest tests/test_platform.py

Its contents are deleted. Without this setting the tests are skipped.
"""
import os
import time
import uuid

import psycopg
import pytest

from app import create_app
from app.config import Config
from app.voice import chunks
from conftest import SAMPLE, upload
from stand_ins import ElevenLabsStandIn, RazorpayStandIn, SupabaseStandIn

URL = os.getenv("TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture(scope="module")
def outside():
    services = SupabaseStandIn(), ElevenLabsStandIn(), RazorpayStandIn()
    yield services
    for s in services:
        s.close()


class World:
    """One running app with its stand-ins, and shortcuts for what people do."""

    def __init__(self, outside, tmp_path, **changes):
        self.auth, self.eleven, self.razor = outside
        self.auth.people, self.auth.tokens, self.auth.confirm, self.auth.mails = {}, {}, False, []
        self.eleven.calls, self.eleven.failures, self.eleven.delay = [], [], 0
        self.razor.subscriptions, self.razor.payments, self.razor.broken = {}, {}, False
        with psycopg.connect(URL, autocommit=True) as conn:
            conn.execute("drop schema if exists studio cascade")
        settings = dict(
            STORAGE_DIR=tmp_path / "storage", WHISPER_MODEL="base.en", MIN_FREE_DISK_MB=0, DATABASE_URL=URL, APP_URL="http://localhost",
            SUPABASE_URL=self.auth.url, SUPABASE_PUBLISHABLE_KEY=self.auth.PUBLIC, SUPABASE_SECRET_KEY=self.auth.SECRET, ADMIN_EMAILS={"boss@example.com"},
            ELEVENLABS_API_KEY=self.eleven.KEY, ELEVENLABS_URL=self.eleven.url,
            VOICE_IDS={"jarnathan": "voiceJarnathan01", "dan": "voiceDan0000001", "mark": "voiceMark000001", "narrator": None},
            RAZORPAY_KEY_ID=self.razor.KEY, RAZORPAY_KEY_SECRET=self.razor.SECRET, RAZORPAY_WEBHOOK_SECRET=self.razor.WEBHOOK, RAZORPAY_URL=self.razor.url)
        self.app = create_app(Config(**{**settings, **changes}))
        self.db = self.app.extensions["platform"].db

    def person(self, email="asha@example.com", password="correct horse", name="Asha"):
        client = self.app.test_client()
        reply = client.post("/api/auth/signup", json={"email": email, "password": password, "name": name})
        assert reply.status_code == 200, reply.json
        return client

    def speak(self, client, text="Hello there.", voice="dan", key=None, **settings):
        return client.post("/api/generations", json={"text": text, "voice": voice, "request_key": key or uuid.uuid4().hex, "settings": settings})

    def finished(self, client, reply, seconds=20):
        assert reply.status_code == 202, reply.json
        ident, end = reply.json["generation"]["id"], time.time() + seconds
        while time.time() < end:
            row = client.get(f"/api/generations/{ident}").json["generation"]
            if row["status"] in ("done", "failed"):
                return row
            time.sleep(0.05)
        raise AssertionError("not finished in time")

    def buy(self, client, plan, **kw):
        reply = client.post("/api/billing/checkout", json={"plan": plan})
        assert reply.status_code == 200, reply.json
        details = self.razor.pay(reply.json["checkout"]["subscription_id"], **kw)
        return details, client.post("/api/billing/confirm", json=details)

    def hook(self, *args, **kw):
        body, headers = self.razor.message(*args, **kw)
        return self.app.test_client().post("/api/webhooks/razorpay", data=body, headers=headers)


@pytest.fixture
def world(outside, tmp_path):
    w = World(outside, tmp_path)
    yield w
    w.app.extensions["platform"].close()
    w.app.extensions["aisub"].cleaner.stop()


def plan_of(client, check=False):
    return client.get("/api/billing" + ("?check=1" if check else "")).json["plan"]["id"]


# ---------- without any setup ----------
def test_app_starts_without_any_keys(client):
    session = client.get("/api/session").json
    assert session["setup"] == {"accounts": False, "voice": False, "payments": False}
    assert "ELEVENLABS_API_KEY" in session["missing"]["voice"]
    voices = client.get("/api/voices").json["voices"]
    assert [v["name"] for v in voices] == ["Jarnathan", "Dan", "Mark", "Premium Narrator"] and not any(v["ready"] for v in voices)
    assert client.post("/api/generations", json={}).json["error"]["code"] == "accounts_not_configured"
    assert client.get("/api/admin/overview").status_code == 503


# ---------- accounts ----------
@needs_db
def test_sign_up_log_in_and_out(world):
    client = world.person()
    session = client.get("/api/session").json
    assert session["user"]["email"] == "asha@example.com" and session["user"]["role"] == "user" and session["usage"]["plan"]["id"] == "free"
    cookie = client.get_cookie("swarline_session")
    assert cookie.http_only and cookie.same_site == "Lax"
    assert client.post("/api/auth/logout", json={}).status_code == 200
    assert client.get("/api/session").json["user"] is None
    client.set_cookie("swarline_session", cookie.value)                    # a stolen old cookie is useless after logging out
    assert client.get("/api/billing").status_code == 401
    assert client.post("/api/auth/login", json={"email": "ASHA@example.com", "password": "correct horse"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "asha@example.com", "password": "wrong"}).status_code == 401
    with psycopg.connect(URL) as conn:
        assert cookie.value not in str(conn.execute("select * from studio.sessions").fetchall())


@needs_db
def test_confirmation_and_password_reset(world):
    world.auth.confirm = True
    client = world.app.test_client()
    reply = client.post("/api/auth/signup", json={"email": "ravi@example.com", "password": "first password"})
    again = client.post("/api/auth/signup", json={"email": "ravi@example.com", "password": "first password"})
    assert reply.status_code == again.status_code == 202 and reply.json == again.json      # nobody learns who has an account
    assert client.post("/api/auth/login", json={"email": "ravi@example.com", "password": "first password"}).json["error"]["code"] == "email_not_confirmed"
    kind, _, back, token = world.auth.mails[0]
    assert (kind, back) == ("signup", "http://localhost/auth/confirm")
    assert client.post("/api/auth/confirm", json={"access_token": token}).status_code == 200

    other = world.app.test_client()
    assert other.post("/api/auth/forgot", json={"email": "ravi@example.com"}).json == other.post("/api/auth/forgot", json={"email": "nobody@example.com"}).json
    kind, _, back, token = world.auth.mails[-1]
    assert (kind, back) == ("recovery", "http://localhost/reset-password")
    assert other.post("/api/auth/reset", json={"access_token": "x" * 30, "password": "second password"}).status_code == 401
    assert other.post("/api/auth/reset", json={"access_token": token, "password": "second password"}).status_code == 200
    assert client.get("/api/session").json["user"] is None                               # logged out everywhere else
    assert client.post("/api/auth/login", json={"email": "ravi@example.com", "password": "first password"}).status_code == 401


@needs_db
def test_profile_password_and_deleting_the_account(world):
    client = world.person()
    assert client.patch("/api/auth/profile", json={"name": "  Asha   Rao "}).json["user"]["name"] == "Asha Rao"
    assert client.post("/api/auth/password", json={"current": "nope", "password": "new password"}).status_code == 403
    assert client.post("/api/auth/password", json={"current": "correct horse", "password": "new password"}).status_code == 200
    row = world.finished(client, world.speak(client))
    folder = world.app.extensions["platform"].voices.audio_dir / client.get("/api/session").json["user"]["id"]
    assert row["status"] == "done" and list(folder.iterdir())
    world.buy(client, "pro")
    sub = next(iter(world.razor.subscriptions.values()))
    assert client.delete("/api/auth/account", json={"password": "bad"}).status_code == 403
    assert client.delete("/api/auth/account", json={"password": "new password"}).status_code == 200
    assert not folder.exists() and world.auth.people == {} and sub["status"] == "cancelled"  # no more payments
    assert world.db.one("select count(*) as n from studio.generations")["n"] == 0


@needs_db
def test_guessing_passwords_is_slowed_down(world):
    world.person()
    client = world.app.test_client()
    codes = [client.post("/api/auth/login", json={"email": "asha@example.com", "password": f"guess {i}"}).status_code for i in range(10)]
    assert codes[:8] == [401] * 8 and codes[8:] == [429] * 2


@needs_db
def test_other_websites_can_not_act_for_a_user(world):
    client = world.person()
    assert client.post("/api/auth/logout", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/billing/cancel", data="x=1").status_code == 415


# ---------- voices ----------
@needs_db
def test_voices_are_listed_without_their_ids(world):
    body = world.app.test_client().get("/api/voices")
    assert [v["ready"] for v in body.json["voices"]] == [True, True, True, False] and "voiceDan" not in body.text
    preview = world.app.test_client().get("/api/voices/dan/preview")
    assert preview.mimetype == "audio/mpeg" and preview.data == world.eleven.sound and not world.eleven.calls
    assert world.app.test_client().get("/api/voices/narrator/preview").json["error"]["code"] == "voice_not_configured"


@needs_db
def test_make_play_download_and_delete_a_recording(world):
    client = world.person()
    row = world.finished(client, world.speak(client, "Hello   world.\nBye.", speed=1.1, stability=0.3))
    assert row["status"] == "done" and row["characters"] == 19 and 1.3 < row["duration"] < 1.8
    call = world.eleven.calls[0]
    assert (call["voice"], call["format"], call["model_id"]) == ("voiceDan0000001", "mp3_44100_128", "eleven_multilingual_v2")
    assert call["voice_settings"]["speed"] == 1.1 and call["voice_settings"]["stability"] == 0.3
    audio = client.get(f"/api/generations/{row['id']}/audio")
    assert audio.data == world.eleven.sound
    assert client.get(f"/api/generations/{row['id']}/audio", headers={"Range": "bytes=0-99"}).status_code == 206
    assert client.get(f"/api/generations/{row['id']}/download").status_code == 402                 # not on the free plan
    world.buy(client, "pro")
    file = client.get(f"/api/generations/{row['id']}/download")
    assert file.data == world.eleven.sound and "attachment" in file.headers["Content-Disposition"] and ".mp3" in file.headers["Content-Disposition"]
    assert client.delete(f"/api/generations/{row['id']}").status_code == 200
    assert client.get(f"/api/generations/{row['id']}/audio").status_code == 404 and client.get("/api/generations").json["total"] == 0


@needs_db
def test_long_text_is_split_and_joined(world):
    client = world.person()
    world.buy(client, "premium")
    text = "This is a sentence that is repeated to make a long text. " * 150
    row = world.finished(client, world.speak(client, text))
    assert row["status"] == "done", row
    calls = world.eleven.calls
    assert len(calls) == 4 and "".join(c["text"] for c in calls) == text.strip() and all(c["text"].rstrip().endswith(".") for c in calls)
    assert "previous_text" not in calls[0] and calls[1]["previous_text"] == calls[0]["text"][-500:] and "next_text" not in calls[-1]
    assert abs(row["duration"] - 6) < 0.3                                                          # four parts of 1.5 seconds
    assert client.get(f"/api/billing").json["used"] == len(text.strip())


@pytest.mark.parametrize("text", ["word " * 2000, "x" * 7000, "One. Two! Three? " * 500, "First.\n\n" * 900, "Hi."])
def test_splitting_never_loses_text(text):
    parts = chunks.split(text, 5000)
    assert "".join(parts) == text.strip() and all(0 < len(p) <= 2500 for p in parts)


@needs_db
def test_characters_are_counted_and_limited(world):
    client = world.person()
    world.finished(client, world.speak(client, "a" * 900))
    world.finished(client, world.speak(client, "a" * 900))
    assert client.get("/api/billing").json["remaining"] == 200
    reply = world.speak(client, "a" * 201)
    assert reply.status_code == 402 and reply.json["error"]["code"] == "no_credits" and len(world.eleven.calls) == 2
    assert world.speak(client, "a" * 1001).json["error"]["code"] == "text_too_long"
    assert world.speak(client, "   ").json["error"]["code"] == "no_text"
    # Deleting a recording does not give characters back.
    for g in client.get("/api/generations").json["generations"]:
        client.delete(f"/api/generations/{g['id']}")
    assert client.get("/api/billing").json["remaining"] == 200


@needs_db
def test_simultaneous_requests_can_not_overspend(world):
    from concurrent.futures import ThreadPoolExecutor
    client = world.person()
    world.eleven.delay = 0.4
    cookie = client.get_cookie("swarline_session").value

    def go(_):
        c = world.app.test_client()
        c.set_cookie("swarline_session", cookie)
        return world.speak(c, "a" * 1000).status_code
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(go, range(8)))
    assert codes.count(202) == 2 and client.get("/api/billing").json["remaining"] == 0


@needs_db
def test_a_double_click_makes_one_recording(world):
    client = world.person()
    first, second = (world.speak(client, key="same-click-1") for _ in range(2))
    assert first.json["generation"]["id"] == second.json["generation"]["id"]
    world.finished(client, first)
    assert len(world.eleven.calls) == 1


@needs_db
def test_failures_give_the_characters_back(world):
    client = world.person()
    world.eleven.failures = [(401, "quota_exceeded")]
    row = world.finished(client, world.speak(client))
    assert row["status"] == "failed" and "not charged" in row["error"] and "quota" not in row["error"]
    assert client.get("/api/billing").json["used"] == 0
    world.eleven.failures = [(503, "busy"), (429, "too_many_concurrent_requests")]                  # briefly busy: tried again
    assert world.finished(client, world.speak(client))["status"] == "done"


@needs_db
def test_free_plan_limits(world):
    client = world.person()
    assert world.speak(client, voice="jarnathan").json["error"]["code"] == "upgrade_required"
    assert world.speak(client, voice="narrator").json["error"]["code"] == "voice_not_configured"
    assert world.speak(client, voice="someone").status_code == 404
    controls = client.get("/api/session").json["controls"]
    assert not controls["style"] and not controls["similarity"] and controls["style_supported"]
    world.finished(client, world.speak(client, style=1.0, similarity=0.1))                         # silently kept at the default
    assert "style" not in world.eleven.calls[0]["voice_settings"] and world.eleven.calls[0]["voice_settings"]["similarity_boost"] == 0.75
    assert world.speak(client, speed=5).status_code == 400
    for _ in range(9):
        world.finished(client, world.speak(client, "Hi."))
    assert world.speak(client, "Hi.").json["error"]["code"] == "no_generations"
    assert client.get("/api/generations").json["total"] == 5                                       # only the newest five


@needs_db
def test_interrupted_recordings_are_refunded(world):
    client = world.person()
    row = world.finished(client, world.speak(client))
    world.db.run("update studio.generations set status = 'processing' where id = %s", row["id"])
    service = world.app.extensions["platform"].voices
    service._started = False
    service.start()
    assert client.get(f"/api/generations/{row['id']}").json["generation"]["status"] == "failed" and client.get("/api/billing").json["used"] == 0


@needs_db
def test_people_can_not_reach_each_others_things(world):
    asha, ravi = world.person(), world.person("ravi@example.com")
    ident = world.finished(asha, world.speak(asha))["id"]
    project = upload(asha, SAMPLE).json["job"]["id"]
    for method, url in [("get", f"/api/generations/{ident}"), ("get", f"/api/generations/{ident}/audio"), ("get", f"/api/generations/{ident}/download"),
                        ("delete", f"/api/generations/{ident}"), ("get", f"/api/jobs/{project}"), ("get", f"/api/media/{project}/preview"), ("delete", f"/api/jobs/{project}")]:
        world.db.run("update studio.plans set downloads = true")
        assert getattr(ravi, method)(url).status_code == 404, url
        assert getattr(world.app.test_client(), method)(url).status_code == 401, url
    assert ravi.get("/api/generations").json["total"] == 0 and ravi.get("/api/jobs").json["jobs"] == []
    assert asha.get(f"/api/generations/{ident}/audio").status_code == 200


# ---------- payments ----------
@needs_db
def test_buying_a_plan(world):
    client = world.person()
    details, reply = world.buy(client, "pro")
    assert reply.json == {"ok": True, "status": "active"}
    billing = client.get("/api/billing").json
    assert billing["plan"]["id"] == "pro" and billing["limit"] == 20000 and billing["renews"]
    assert billing["payments"][0]["amount_paise"] == 29900 and billing["payments"][0]["status"] == "captured"
    assert world.speak(client, voice="jarnathan").status_code == 202
    assert client.post("/api/billing/checkout", json={"plan": "pro"}).json["error"]["code"] == "same_plan"
    plan = next(iter(world.razor.plans.values()))
    assert plan["period"] == "monthly" and plan["item"]["currency"] == "INR"


@needs_db
def test_a_plan_is_never_started_without_proof(world):
    client = world.person()
    sub = client.post("/api/billing/checkout", json={"plan": "premium"}).json["checkout"]["subscription_id"]
    good = world.razor.pay(sub, status="created")                                                 # signed, but Razorpay has no paid period
    assert client.post("/api/billing/confirm", json={**good, "razorpay_signature": "0" * 64}).status_code == 400
    assert client.post("/api/billing/confirm", json={**good, "razorpay_signature": "é"}).status_code == 400
    assert plan_of(client) == "free"
    assert client.post("/api/billing/confirm", json=good).json["status"] == "created" and plan_of(client) == "free"
    thief = world.person("thief@example.com")
    assert thief.post("/api/billing/confirm", json=good).status_code == 400 and plan_of(thief) == "free"
    body, headers = world.razor.message("subscription.charged", sub, secret="wrong")
    assert world.app.test_client().post("/api/webhooks/razorpay", data=body, headers=headers).status_code == 400
    assert world.app.test_client().post("/api/webhooks/razorpay", data=body).status_code == 400


@needs_db
def test_webhook_starts_and_renews(world):
    client = world.person()
    sub = client.post("/api/billing/checkout", json={"plan": "pro"}).json["checkout"]["subscription_id"]
    paid = world.razor.pay(sub)                                                                   # the browser was closed before it could report back
    assert world.hook("subscription.charged", sub, paid["razorpay_payment_id"]).status_code == 200
    assert plan_of(client) == "pro"
    first = client.get("/api/billing").json["period_end"]
    world.finished(client, world.speak(client, "a" * 500))
    world.db.run("update studio.usage set created_at = now() - interval '29 days'")
    world.db.run("update studio.subscriptions set period_start = now() - interval '30 days', period_end = now() - interval '1 minute'")
    renewed = world.razor.pay(sub, start=time.time() - 60)
    body, headers = world.razor.message("subscription.charged", sub, renewed["razorpay_payment_id"])
    for _ in range(3):                                                                            # Razorpay may send a message several times
        assert world.app.test_client().post("/api/webhooks/razorpay", data=body, headers=headers).status_code == 200
    billing = client.get("/api/billing").json
    assert billing["plan"]["id"] == "pro" and billing["used"] == 0 and billing["period_end"] >= first[:10] and len(billing["payments"]) == 2


@needs_db
def test_unpaid_renewal_ends_the_plan(world):
    client = world.person()
    world.buy(client, "pro")
    sub = next(iter(world.razor.subscriptions.values()))
    sub["status"] = "pending"
    world.db.run("update studio.subscriptions set period_start = now() - interval '31 days', period_end = now() - interval '1 day', synced_at = now() - interval '1 hour'")
    assert plan_of(client) == "pro" and client.get("/api/billing").json["payment_problem"]          # two days to fix the payment
    world.db.run("update studio.subscriptions set period_end = now() - interval '3 days'")
    assert plan_of(client) == "free"


@needs_db
def test_cancelling_keeps_the_paid_time(world):
    client = world.person()
    world.buy(client, "pro")
    assert client.post("/api/billing/cancel", json={}).status_code == 200
    billing = client.get("/api/billing").json
    assert billing["plan"]["id"] == "pro" and not billing["renews"] and next(iter(world.razor.subscriptions.values()))["ends"]
    assert client.post("/api/billing/cancel", json={}).status_code == 409
    sub = next(iter(world.razor.subscriptions))
    world.razor.subscriptions[sub]["status"] = "cancelled"
    world.hook("subscription.cancelled", sub)
    assert plan_of(client) == "pro"
    world.db.run("update studio.subscriptions set period_end = now() - interval '1 minute'")
    assert plan_of(client) == "free"


@needs_db
def test_upgrade_starts_now_and_stops_the_old_plan(world):
    client = world.person()
    world.buy(client, "pro")
    old = next(iter(world.razor.subscriptions.values()))
    _, reply = world.buy(client, "premium")
    assert reply.json["status"] == "active" and plan_of(client) == "premium" and old["status"] == "cancelled"
    assert client.get("/api/billing").json["renews"]


@needs_db
def test_old_plan_is_stopped_later_if_razorpay_was_down(world, monkeypatch):
    client = world.person()
    world.buy(client, "pro")
    old = next(iter(world.razor.subscriptions.values()))
    from app.billing.razorpay import Razorpay, RazorpayError

    def down(*a, **k):
        raise RazorpayError("down", 503)
    with monkeypatch.context() as m:
        m.setattr(Razorpay, "cancel", down)
        world.buy(client, "premium")
        assert old["status"] == "active" and plan_of(client) == "premium"
    world.db.run("update studio.subscriptions set synced_at = now() - interval '1 hour'")
    client.get("/api/billing")
    assert old["status"] == "cancelled"


@needs_db
def test_downgrade_starts_after_the_paid_time(world):
    client = world.person()
    world.buy(client, "premium")
    old = next(iter(world.razor.subscriptions.values()))
    end = client.get("/api/billing").json["period_end"]
    details, reply = world.buy(client, "pro")
    assert reply.json["status"] == "authenticated"
    billing = client.get("/api/billing").json
    assert billing["plan"]["id"] == "premium" and billing["planned"]["plan"] == "Pro" and billing["planned"]["starts_at"][:16] == end[:16]
    assert old["ends"] and old["status"] == "active"
    assert client.post("/api/billing/checkout", json={"plan": "premium"}).json["error"]["code"] == "change_scheduled"
    # The month is over. Razorpay charges the new plan.
    world.db.run("update studio.subscriptions set period_start = now() - interval '31 days', period_end = now() - interval '1 minute' where period_end is not null")
    assert plan_of(client) == "premium"                                                           # no gap while the first charge is on its way
    new = world.razor.subscriptions[details["razorpay_subscription_id"]]
    new["start_at"] = None
    world.hook("subscription.charged", new["id"], world.razor.pay(new["id"], start=time.time() - 30)["razorpay_payment_id"])
    assert plan_of(client) == "pro" and client.get("/api/billing").json["planned"] is None


@needs_db
def test_cancelling_a_planned_change(world):
    client = world.person()
    world.buy(client, "premium")
    details, _ = world.buy(client, "pro")
    assert client.post("/api/billing/cancel", json={}).status_code == 200
    assert world.razor.subscriptions[details["razorpay_subscription_id"]]["status"] == "cancelled"
    billing = client.get("/api/billing").json
    assert billing["planned"] is None and billing["plan"]["id"] == "premium" and not billing["renews"]


# ---------- admin ----------
@needs_db
def test_only_admins_reach_the_admin_pages(world):
    user, admin = world.person(), world.person("boss@example.com")
    rules = [r for r in world.app.url_map.iter_rules() if r.rule.startswith("/api/admin")]
    assert len(rules) >= 14
    for rule in rules:
        url = rule.rule.replace("<ident>", "free")
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            assert user.open(url, method=method, json={}).status_code == 404, (method, url)
            assert world.app.test_client().open(url, method=method, json={}).status_code == 401, (method, url)
    assert admin.get("/api/admin/overview").status_code == 200
    world.app.extensions["platform"].config.ADMIN_EMAILS.clear()                                  # taken off the list: access ends at once
    assert admin.get("/api/admin/overview").status_code == 404


@needs_db
def test_unconfirmed_email_never_becomes_admin(world):
    world.auth.confirm = True
    client = world.app.test_client()
    client.post("/api/auth/signup", json={"email": "boss@example.com", "password": "whatever 123"})
    accounts = world.app.extensions["platform"].accounts
    _, user = accounts.open_session({**world.auth.people["boss@example.com"]})
    assert user["role"] == "user"


@needs_db
def test_admin_manages_voices(world):
    admin = world.person("boss@example.com")
    found = admin.get("/api/admin/voices/search?text=narrator").json["voices"]
    assert found[0]["voice_id"] == "voiceNarrator001"
    assert admin.put("/api/admin/voices/narrator", json={"provider_voice_id": "madeUpVoiceId99"}).status_code == 503       # ElevenLabs doesn't know it
    assert admin.put("/api/admin/voices/narrator", json={"provider_voice_id": "../../etc"}).status_code == 422
    assert admin.put("/api/admin/voices/narrator", json={"provider_voice_id": "voiceNarrator001", "on_free_plan": True}).status_code == 200
    assert next(v for v in admin.get("/api/admin/voices").json["voices"] if v["id"] == "narrator")["provider_name"] == "Deep Narrator"
    assert world.finished(admin, world.speak(admin, voice="narrator"))["status"] == "done"
    assert admin.post("/api/admin/voices/dan/library", json={"owner_id": "owner0123456789", "voice_id": "voiceDan0000001", "name": "Dan"}).status_code == 200
    assert next(v for v in admin.get("/api/admin/voices").json["voices"] if v["id"] == "dan")["provider_voice_id"].startswith("added")
    new = {"id": "fifth", "name": "Fifth", "enabled": True}
    assert admin.post("/api/admin/voices", json=new).json["error"]["code"] == "too_many_voices"
    assert admin.put("/api/admin/voices/mark", json={"enabled": False}).status_code == 200
    assert admin.post("/api/admin/voices", json=new).status_code == 201
    names = [v["name"] for v in admin.get("/api/voices").json["voices"]]
    assert len(names) == 4 and "Fifth" in names and "Mark" not in names


@needs_db
def test_admin_manages_plans_users_and_settings(world):
    user, admin = world.person(), world.person("boss@example.com")
    me = user.get("/api/session").json["user"]["id"]
    assert admin.put("/api/admin/plans/free", json={"monthly_characters": 50, "price_inr": 10}).status_code == 200
    assert user.get("/api/billing").json["limit"] == 50 and user.get("/api/plans").json["plans"][0]["price_inr"] == 0
    assert admin.put("/api/admin/plans/pro", json={"monthly_characters": -5}).status_code == 422
    assert admin.patch(f"/api/admin/users/{me}", json={"bonus_characters": 100}).status_code == 200
    assert user.get("/api/billing").json["limit"] == 150
    world.buy(user, "pro")
    assert admin.put("/api/admin/plans/pro", json={"price_inr": 349}).status_code == 200                    # new customers get the new price
    other = world.person("new@example.com")
    world.buy(other, "pro")
    assert {p["item"]["amount"] for p in world.razor.plans.values()} >= {29900, 34900}
    listing = admin.get("/api/admin/users?search=asha@").json
    assert listing["total"] == 1 and listing["users"][0]["plan"] == "Pro"
    assert admin.get("/api/admin/payments").json["total"] == 2 and admin.get("/api/admin/subscriptions").json["total"] == 2
    assert admin.put("/api/admin/settings", json={"model": "eleven_flash_v2_5", "rate": 0.04}).status_code == 200
    assert admin.put("/api/admin/settings", json={"model": "made_up", "rate": 0.04}).status_code == 422
    assert not user.get("/api/session").json["controls"]["style_supported"]
    world.finished(user, world.speak(user, "a" * 1000))
    overview = admin.get("/api/admin/overview").json
    assert overview["totals"]["cost_usd"] == 0.04 and overview["totals"]["subscribers"] == 2 and overview["totals"]["revenue_paise"] == 64800
    assert overview["provider"]["limit"] == 100000 and len(overview["days"]) == 30
    assert admin.patch(f"/api/admin/users/{me}", json={"status": "disabled"}).status_code == 200
    assert user.get("/api/billing").status_code == 401
    assert user.post("/api/auth/login", json={"email": "asha@example.com", "password": "correct horse"}).status_code == 403
    assert admin.delete(f"/api/admin/users/{me}").status_code == 200
    boss = admin.get("/api/session").json["user"]["id"]
    assert admin.delete(f"/api/admin/users/{boss}").status_code == 409


@needs_db
def test_secrets_never_reach_the_browser(world):
    admin = world.person("boss@example.com")
    pages = [admin.get(u).text for u in ("/api/session", "/api/config", "/api/plans", "/api/billing", "/api/voices", "/api/admin/overview", "/api/admin/plans", "/api/admin/voices")]
    text = "".join(pages) + admin.post("/api/billing/checkout", json={"plan": "pro"}).text
    for secret in (world.auth.SECRET, world.eleven.KEY, world.razor.SECRET, world.razor.WEBHOOK, URL):
        assert secret not in text
