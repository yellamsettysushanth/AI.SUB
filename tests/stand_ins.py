"""Stand-ins for Supabase Auth, ElevenLabs and Razorpay, for tests only.

They follow the published API formats, so the app's own code runs for real, including signatures, retries and
MP3 joining. They can't prove that your own keys and accounts work: README.md has a checklist for that.
"""
import hashlib
import hmac
import json
import subprocess
import threading
import time
import uuid

from flask import Flask, Response, jsonify, request
from werkzeug.serving import make_server

from app.media import ffmpeg


class StandIn:
    def __init__(self):
        self.app = Flask(type(self).__name__)
        self.routes(self.app)
        self.server = make_server("127.0.0.1", 0, self.app, threaded=True)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


class SupabaseStandIn(StandIn):
    PUBLIC, SECRET = "sb_publishable_test", "sb_secret_test"

    def __init__(self, confirm=False):
        self.people, self.tokens, self.confirm, self.mails = {}, {}, confirm, []
        super().__init__()

    def token(self, person):
        token = "access-" + uuid.uuid4().hex
        self.tokens[token] = person["email"]
        return token

    def routes(self, app):
        def fail(status, code):
            return jsonify(code=status, error_code=code, msg=code), status

        def public(p):
            return {k: v for k, v in p.items() if k != "password"}

        @app.before_request
        def key():
            if request.headers.get("apikey") not in (self.PUBLIC, self.SECRET):
                return fail(401, "no_api_key")

        @app.post("/auth/v1/signup")
        def signup():
            d = request.json
            if d["email"] in self.people:
                return (jsonify(id=str(uuid.uuid4()), email=d["email"], identities=[]), 200) if self.confirm else fail(422, "user_already_exists")
            p = {"id": str(uuid.uuid4()), "email": d["email"], "password": d["password"], "user_metadata": d["data"],
                 "email_confirmed_at": None if self.confirm else "2026-01-01T00:00:00Z"}
            self.people[d["email"]] = p
            if self.confirm:
                self.mails.append(("signup", d["email"], request.args["redirect_to"], self.token(p)))
                return public(p)
            return jsonify(access_token=self.token(p), user=public(p))

        @app.post("/auth/v1/token")
        def token():
            p = self.people.get(request.json["email"])
            if not p or p["password"] != request.json["password"]:
                return fail(400, "invalid_credentials")
            if not p["email_confirmed_at"]:
                return fail(400, "email_not_confirmed")
            return jsonify(access_token=self.token(p), user=public(p))

        @app.post("/auth/v1/recover")
        def recover():
            p = self.people.get(request.json["email"])
            if p:
                self.mails.append(("recovery", p["email"], request.args["redirect_to"], self.token(p)))
            return jsonify({})

        @app.post("/auth/v1/resend")
        def resend():
            return jsonify({})

        @app.route("/auth/v1/user", methods=["GET", "PUT"])
        def user():
            p = self.people.get(self.tokens.get(request.headers["Authorization"].removeprefix("Bearer ")))
            if not p:
                return fail(403, "bad_jwt")
            if request.method == "PUT":
                if p["password"] == request.json["password"]:
                    return fail(422, "same_password")
                p["password"] = request.json["password"]
            p["email_confirmed_at"] = p["email_confirmed_at"] or "2026-01-01T00:00:00Z"
            return public(p)

        @app.delete("/auth/v1/admin/users/<ident>")
        def delete(ident):
            if request.headers["apikey"] != self.SECRET:
                return fail(403, "not_admin")
            self.people = {e: p for e, p in self.people.items() if p["id"] != ident}
            return jsonify({})


def beep(seconds, pitch=220) -> bytes:
    """A real MP3 in the format ElevenLabs sends: 44.1 kHz, 128 kbit/s."""
    return subprocess.run([ffmpeg.require("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", f"sine=f={pitch}:r=44100:d={seconds}", "-c:a", "libmp3lame",
                           "-b:a", "128k", "-ac", "1", "-f", "mp3", "-"], capture_output=True, check=True).stdout


class ElevenLabsStandIn(StandIn):
    KEY = "test-key"

    def __init__(self):
        self.calls, self.failures, self.delay, self.sound = [], [], 0, beep(1.5)
        self.voices = {"voiceJarnathan01": "Jarnathan - Confident", "voiceDan0000001": "Dan - Science", "voiceMark000001": "Mark - Casual", "voiceNarrator001": "Deep Narrator"}
        super().__init__()

    def routes(self, app):
        @app.before_request
        def key():
            if request.path != "/sample.mp3" and request.headers.get("xi-api-key") != self.KEY:
                return jsonify(detail={"status": "invalid_api_key", "message": "Invalid API key"}), 401

        @app.get("/sample.mp3")
        def sample():
            assert "xi-api-key" not in request.headers, "the key must not be sent to other addresses"
            return Response(self.sound, mimetype="audio/mpeg")

        @app.post("/v1/text-to-speech/<voice>")
        def speech(voice):
            self.calls.append({"voice": voice, "format": request.args.get("output_format"), **request.json})
            time.sleep(self.delay)
            if self.failures:
                status, code = self.failures.pop(0)
                return jsonify(detail={"status": code, "message": code}), status
            if voice not in self.voices:
                return jsonify(detail={"status": "voice_not_found", "message": "A voice was not found"}), 404
            if len(request.json["text"]) > 10000:
                return jsonify(detail={"status": "max_character_limit_exceeded"}), 400
            return Response(self.sound, mimetype="audio/mpeg")

        @app.get("/v1/models")
        def models():
            return jsonify([{"model_id": "eleven_multilingual_v2", "can_do_text_to_speech": True, "can_use_style": True, "can_use_speaker_boost": True, "maximum_text_length_per_request": 10000},
                            {"model_id": "eleven_flash_v2_5", "can_do_text_to_speech": True, "can_use_style": False, "can_use_speaker_boost": False, "maximum_text_length_per_request": 40000}])

        @app.get("/v1/voices/<voice>")
        def one(voice):
            if voice not in self.voices:
                return jsonify(detail={"status": "voice_not_found", "message": "A voice was not found"}), 404
            return jsonify(voice_id=voice, name=self.voices[voice], preview_url=f"{self.url}/sample.mp3")

        @app.get("/v2/voices")
        @app.get("/v1/shared-voices")
        def search():
            found = [{"voice_id": k, "name": v, "description": "A voice", "preview_url": f"{self.url}/sample.mp3", "public_owner_id": "owner0123456789"}
                     for k, v in self.voices.items() if request.args.get("search", "").lower() in v.lower()]
            return jsonify(voices=found, has_more=False)

        @app.post("/v1/voices/add/<owner>/<voice>")
        def add(owner, voice):
            self.voices["added" + voice[:12]] = request.json["new_name"]
            return jsonify(voice_id="added" + voice[:12])

        @app.get("/v1/user/subscription")
        def subscription():
            return jsonify(tier="creator", character_count=1200, character_limit=100000, next_character_count_reset_unix=1800000000)


class RazorpayStandIn(StandIn):
    KEY, SECRET, WEBHOOK = "rzp_test_key", "rzp-secret", "hook-secret"

    def __init__(self):
        self.plans, self.subscriptions, self.payments, self.broken = {}, {}, {}, False
        super().__init__()

    def routes(self, app):
        def fail(text):
            return jsonify(error={"code": "BAD_REQUEST_ERROR", "description": text}), 400

        @app.before_request
        def key():
            a = request.authorization
            if not a or (a.username, a.password) != (self.KEY, self.SECRET):
                return jsonify(error={"description": "Authentication failed"}), 401
            if self.broken:
                return jsonify(error={"description": "Down"}), 500

        @app.post("/v1/plans")
        def plan():
            ident = f"plan_{uuid.uuid4().hex[:14]}"
            self.plans[ident] = request.json
            return jsonify(id=ident, entity="plan", **request.json)

        @app.post("/v1/subscriptions")
        def create():
            d, ident = request.json, f"sub_{uuid.uuid4().hex[:14]}"
            if d["plan_id"] not in self.plans:
                return fail("The id provided does not exist")
            self.subscriptions[ident] = {"id": ident, "entity": "subscription", "plan_id": d["plan_id"], "status": "created", "current_start": None, "current_end": None,
                                         "start_at": d.get("start_at"), "paid_count": 0, "notes": d["notes"]}
            return jsonify(self.subscriptions[ident])

        @app.get("/v1/subscriptions/<ident>")
        def get(ident):
            return jsonify(self.subscriptions[ident]) if ident in self.subscriptions else fail("The id provided does not exist")

        @app.post("/v1/subscriptions/<ident>/cancel")
        def cancel(ident):
            s = self.subscriptions[ident]
            if s["status"] in ("cancelled", "completed", "expired"):
                return fail(f"Subscription is not cancellable in {s['status']} status.")
            if request.json["cancel_at_cycle_end"]:
                if s["status"] != "active":
                    return fail("Subscription is not active")
                s["ends"] = True
            else:
                s["status"] = "cancelled"
            return jsonify(s)

        @app.get("/v1/payments/<ident>")
        def payment(ident):
            return jsonify(self.payments[ident]) if ident in self.payments else fail("The id provided does not exist")

    # ---------- what a customer or time does ----------
    def pay(self, subscription_id, start=None, status="active"):
        """The customer pays in Checkout. Returns what Checkout hands to the browser."""
        s = self.subscriptions[subscription_id]
        ident = f"pay_{uuid.uuid4().hex[:14]}"
        begin = int(start or time.time())
        amount = self.plans[s["plan_id"]]["item"]["amount"]
        if s["start_at"] and s["start_at"] > time.time():
            s["status"], amount = "authenticated", 500
        else:
            s.update(status=status)
            if status == "active":
                s.update(current_start=begin, current_end=begin + 30 * 86400, paid_count=s["paid_count"] + 1)
        self.payments[ident] = {"id": ident, "entity": "payment", "amount": amount, "currency": "INR", "status": "captured", "method": "upi", "created_at": int(time.time())}
        signature = hmac.new(self.SECRET.encode(), f"{ident}|{subscription_id}".encode(), hashlib.sha256).hexdigest()
        return {"razorpay_payment_id": ident, "razorpay_subscription_id": subscription_id, "razorpay_signature": signature}

    def message(self, event, subscription_id, payment_id=None, secret=None):
        """A webhook, signed like Razorpay signs it: (body, headers)."""
        payload = {"subscription": {"entity": self.subscriptions[subscription_id]}}
        if payment_id:
            payload["payment"] = {"entity": self.payments[payment_id]}
        body = json.dumps({"entity": "event", "event": event, "contains": list(payload), "payload": payload}).encode()
        return body, {"X-Razorpay-Signature": hmac.new((secret or self.WEBHOOK).encode(), body, hashlib.sha256).hexdigest(),
                      "X-Razorpay-Event-Id": uuid.uuid4().hex, "Content-Type": "application/json"}
