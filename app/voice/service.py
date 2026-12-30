"""Creates recordings: checks the plan, reserves the characters, and does the work in the background."""
import itertools
import json
import logging
import queue
import threading
import uuid
from pathlib import Path

from ..errors import AppError
from ..jobs.manager import CancelToken
from . import chunks
from .elevenlabs import SPEED, VOICE_ID

log = logging.getLogger(__name__)
MOST_VOICES = 4


class VoiceService:
    def __init__(self, db, provider, billing, audio_dir: Path, env_voices: dict, workers: int):
        self.db, self.provider, self.billing, self.audio_dir, self.env_voices = db, provider, billing, audio_dir, env_voices
        self._queue: queue.PriorityQueue = queue.PriorityQueue()
        self._order = itertools.count()
        self._previews: dict[str, bytes] = {}
        self._workers = workers
        self._started = False
        self._start_lock = threading.Lock()
        self._stop = CancelToken()

    # ---------- voices ----------
    def voices(self, everything: bool = False) -> list[dict]:
        rows = self.db.all("select * from studio.voices" + ("" if everything else " where enabled") + " order by position, id")
        for row in rows:
            row["effective_voice_id"] = row["provider_voice_id"] or self.env_voices.get(row["id"])
        return rows if everything else rows[:MOST_VOICES]

    def find_voice(self, voice_id) -> dict:
        voice = next((v for v in self.voices() if v["id"] == voice_id), None)
        if not voice:
            raise AppError("unknown_voice", "Choose one of the voices.", 404)
        return voice

    def require_provider(self):
        if self.provider is None:
            raise AppError("voice_not_configured", "Voice generation isn't set up yet. The site owner has to add ELEVENLABS_API_KEY.", 503)
        return self.provider

    def _provider_id(self, voice: dict) -> str:
        if not voice["effective_voice_id"]:
            raise AppError("voice_not_configured", f"{voice['name']} isn't set up yet. The site owner has to add a voice ID for it.", 503)
        return voice["effective_voice_id"]

    def preview(self, slug: str) -> bytes:
        """ElevenLabs' own sample of this voice. It costs no characters."""
        voice, provider = self.find_voice(slug), self.require_provider()
        provider_id = self._provider_id(voice)
        if provider_id not in self._previews:
            url = provider.voice(provider_id)["preview_url"]
            if not url:
                raise AppError("no_preview", "There is no preview for this voice.", 404)
            if len(self._previews) > 20:
                self._previews.clear()
            self._previews[provider_id] = provider.preview(url)
        return self._previews[provider_id]

    def controls(self, plan: dict) -> dict:
        """The settings this person may change: what the model supports, limited by the plan."""
        able = self.provider.abilities(self.db.setting("model")) if self.provider else {"style": False}
        return {"speed": {"min": SPEED[0], "max": SPEED[1], "default": 1.0}, "stability": True,
                "similarity": plan["premium_controls"], "style": plan["premium_controls"] and able["style"],
                "style_supported": able["style"]}

    # ---------- a new recording ----------
    def create(self, user: dict, data: dict) -> dict:
        provider = self.require_provider()
        text, key = data.get("text"), data.get("request_key")
        if not isinstance(text, str) or not text.strip():
            raise AppError("no_text", "Write or paste some text first.")
        text = text.replace("\r\n", "\n").replace("\x00", "").strip()
        if not isinstance(key, str) or not 8 <= len(key) <= 64:
            raise AppError("bad_request", "The request is incomplete. Reload the page.")
        same = self.db.one("select * from studio.generations where user_id = %s and request_key = %s", user["id"], key)
        if same:
            return same                                        # the same click arrived twice
        voice = self.find_voice(data.get("voice"))
        provider_id = self._provider_id(voice)
        plan = self.billing.status(user)["plan"]
        if not plan["all_voices"] and not voice["on_free_plan"]:
            raise AppError("upgrade_required", f"{voice['name']} is part of the paid plans.", 402)
        if len(text) > plan["max_characters"]:
            raise AppError("text_too_long", f"Your plan allows up to {plan['max_characters']:,} characters at a time. This text has {len(text):,}.", 422)
        settings, model = self._settings(data.get("settings"), plan), self.db.setting("model")
        self.start()

        with self.db.transaction() as conn:
            # Locking the user means two requests at the same moment can't both use the last characters.
            conn.execute("select 1 from studio.users where id = %s for update", (user["id"],))
            status = self.billing.status(user, conn)
            if conn.execute("select count(*) as n from studio.generations where user_id = %s and status in ('queued', 'processing')", (user["id"],)).fetchone()["n"] >= 2:
                raise AppError("already_running", "Two recordings are already being made. Wait until one is finished.", 409)
            if status["generations_left"] == 0:
                raise AppError("no_generations", "You have used all recordings of this month. Upgrade, or wait for the next month.", 402)
            if len(text) > status["remaining"]:
                raise AppError("no_credits", f"This text needs {len(text):,} characters. You have {status['remaining']:,} left this month.", 402)
            row = conn.execute(
                "insert into studio.generations (id, user_id, request_key, voice_id, voice_name, provider_voice_id, text, characters, settings, model, status)"
                " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'queued') on conflict (user_id, request_key) do nothing returning *",
                (uuid.uuid4(), user["id"], key, voice["id"], voice["name"], provider_id, text, len(text), json.dumps(settings), model)).fetchone()
            if row is None:
                return conn.execute("select * from studio.generations where user_id = %s and request_key = %s", (user["id"], key)).fetchone()
            conn.execute("insert into studio.usage (user_id, generation_id, voice_id, characters) values (%s, %s, %s, %s)", (user["id"], row["id"], voice["id"], len(text)))
        self._queue.put((-plan["priority"], next(self._order), row["id"]))
        return row

    def _settings(self, raw, plan: dict) -> dict:
        raw, allowed = raw if isinstance(raw, dict) else {}, self.controls(plan)

        def number(name, default, low, high):
            value = raw.get(name, default)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise AppError("bad_settings", f"The value for {name} is not allowed.")
            return round(float(value), 2)

        settings = {"speed": number("speed", 1.0, *SPEED), "stability": number("stability", 0.5, 0, 1),
                    "similarity_boost": number("similarity", 0.75, 0, 1) if allowed["similarity"] else 0.75}
        if allowed["style"]:
            settings["style"] = number("style", 0.0, 0, 1)
        return settings

    # ---------- background work ----------
    def start(self):
        with self._start_lock:
            if self._started:
                return
            self._started = True
            # Work that was interrupted by a restart: say so, and give the characters back.
            with self.db.transaction() as conn:
                rows = conn.execute("update studio.generations set status = 'failed', finished_at = now(), error = 'The server restarted while this recording was being made. Your characters were returned.'"
                                    " where status in ('queued', 'processing') returning id").fetchall()
                for row in rows:
                    conn.execute("update studio.usage set characters = 0 where generation_id = %s", (row["id"],))
            for number in range(self._workers):
                threading.Thread(target=self._loop, name=f"voice-{number}", daemon=True).start()

    def stop(self):
        self._stop.cancel()
        for _ in range(self._workers):
            self._queue.put((-10**6, next(self._order), None))

    def _loop(self):
        while True:
            generation_id = self._queue.get()[2]
            if generation_id is None:
                return
            try:
                self._make(generation_id)
            except Exception:
                log.exception("Recording %s could not be finished", generation_id)

    def _make(self, generation_id):
        row = self.db.one("update studio.generations set status = 'processing' where id = %s and status = 'queued' returning *", generation_id)
        if row is None:
            return                                             # deleted while waiting
        folder = self.audio_dir / str(row["user_id"])
        folder.mkdir(parents=True, exist_ok=True)
        files, sent = [], 0
        try:
            parts = chunks.split(row["text"], self.provider.abilities(row["model"])["max_characters"])
            for i, part in enumerate(parts):
                sent += len(part)
                sound = self.provider.speech(row["provider_voice_id"], part, row["model"], row["settings"],
                                             parts[i - 1][-500:] if i else "", parts[i + 1][:500] if i + 1 < len(parts) else "")
                files.append(folder / f"{row['id']}.part{i}.mp3")
                files[-1].write_bytes(sound)
                self.db.run("update studio.generations set progress = %s where id = %s", (i + 1) / (len(parts) + 1), row["id"])
            output = folder / f"{row['id']}.mp3"
            duration = chunks.join(files, output, self._stop)
            with self.db.transaction() as conn:
                conn.execute("update studio.usage set provider_characters = %s where generation_id = %s", (sent, row["id"]))
                done = conn.execute("update studio.generations set status = 'done', progress = 1, duration = %s, bytes = %s, finished_at = now() where id = %s",
                                    (duration, output.stat().st_size, row["id"])).rowcount
            if not done:
                output.unlink(missing_ok=True)                 # deleted while it was being made
        except Exception as err:
            known = isinstance(err, AppError)
            if not known:
                log.exception("Recording %s failed", row["id"])
            with self.db.transaction() as conn:
                conn.execute("update studio.generations set status = 'failed', finished_at = now(), error = %s, error_detail = %s where id = %s",
                             ((err.message if known else "Something went wrong.") + " You were not charged any characters.", getattr(err, "detail", "") or type(err).__name__, row["id"]))
                conn.execute("update studio.usage set characters = 0, provider_characters = %s where generation_id = %s", (sent, row["id"]))
        finally:
            for file in files:
                file.unlink(missing_ok=True)

    # ---------- history ----------
    def history(self, user: dict, plan: dict, limit: int, offset: int) -> tuple[list[dict], int]:
        most = plan["history_limit"]
        total = self.db.one("select count(*) as n from studio.generations where user_id = %s", user["id"])["n"]
        visible = min(total, most) if most else total
        limit = max(0, min(limit, visible - offset))
        rows = self.db.all("select * from studio.generations where user_id = %s order by created_at desc, id limit %s offset %s", user["id"], limit, offset) if limit else []
        return rows, visible

    def get(self, user: dict, generation_id: str) -> dict:
        """Someone else's recording gives the same answer as one that doesn't exist."""
        try:
            ident = uuid.UUID(generation_id)
        except (ValueError, AttributeError, TypeError):
            ident = None
        row = ident and self.db.one("select * from studio.generations where id = %s and user_id = %s", ident, user["id"])
        if not row:
            raise AppError("not_found", "This recording does not exist or was deleted.", 404)
        return row

    def file(self, row: dict) -> Path:
        path = self.audio_dir / str(row["user_id"]) / f"{row['id']}.mp3"
        if row["status"] != "done" or not path.is_file():
            raise AppError("not_found", "This recording is not available any more.", 404)
        return path

    def delete(self, user: dict, generation_id: str):
        row = self.get(user, generation_id)
        self.db.run("delete from studio.generations where id = %s", row["id"])
        (self.audio_dir / str(row["user_id"]) / f"{row['id']}.mp3").unlink(missing_ok=True)


def valid_voice_id(value) -> bool:
    return isinstance(value, str) and bool(VOICE_ID.match(value))

