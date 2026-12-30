"""Accounts, voices and payments, created once per app. Each part is None until its settings are filled in."""
from pathlib import Path

from .accounts.db import Database
from .accounts.limits import RateLimiter
from .accounts.service import Accounts
from .accounts.supabase import SupabaseAuth
from .billing.razorpay import Razorpay
from .billing.service import Billing
from .voice.elevenlabs import ElevenLabs
from .voice.service import VoiceService


class Platform:
    def __init__(self, config):
        self.config = config
        self.limits = RateLimiter()
        self.missing = config.missing()
        self.db = self.accounts = self.billing = self.voices = None
        self.provider = ElevenLabs(config.ELEVENLABS_API_KEY, config.ELEVENLABS_URL) if not self.missing["voice"] else None
        self.razorpay = Razorpay(config.RAZORPAY_KEY_ID, config.RAZORPAY_KEY_SECRET, config.RAZORPAY_WEBHOOK_SECRET,
                                 config.RAZORPAY_URL) if not self.missing["payments"] else None
        if not self.missing["accounts"]:
            audio = Path(config.STORAGE_DIR) / "voice"
            audio.mkdir(parents=True, exist_ok=True)
            self.db = Database(config.DATABASE_URL)
            auth = SupabaseAuth(config.SUPABASE_URL, config.SUPABASE_PUBLISHABLE_KEY, config.SUPABASE_SECRET_KEY)
            self.accounts = Accounts(self.db, auth, config.ADMIN_EMAILS, audio)
            self.billing = Billing(self.db, self.razorpay)
            self.voices = VoiceService(self.db, self.provider, self.billing, audio, config.VOICE_IDS, config.VOICE_WORKERS)

    def close(self):
        if self.voices:
            self.voices.stop()
        if self.db:
            self.db.close()
