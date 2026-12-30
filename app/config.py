"""All settings live here. Every value can be changed in the .env file."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(os.getenv(name, "").strip() or default)
    except ValueError:
        value = default
    return max(low, min(high, value))


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    return default if not raw else raw in ("1", "true", "yes", "on")


def _path(name: str, default: str) -> Path:
    path = Path(os.getenv(name, "").strip() or default)
    return path if path.is_absolute() else BASE_DIR / path


class Config:
    """Read once when the app is created."""

    def __init__(self, **overrides):
        self.BRAND_NAME = os.getenv("BRAND_NAME", "").strip() or "Swarline"
        self.HOST = os.getenv("HOST", "").strip() or "127.0.0.1"
        self.PORT = _int("PORT", 5050, 1, 65535)
        self.OPEN_BROWSER = _bool("OPEN_BROWSER", True)
        self.COOKIE_SECURE = _bool("COOKIE_SECURE", False)

        self.STORAGE_DIR = _path("STORAGE_DIR", "storage")
        self.MODELS_DIR = _path("MODELS_DIR", "models")
        self.JOB_RETENTION_HOURS = _int("JOB_RETENTION_HOURS", 24, 1, 24 * 365)

        self.MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 4096, 1, 1024 * 1024)
        self.UPLOAD_CHUNK_MB = _int("UPLOAD_CHUNK_MB", 8, 1, 64)
        self.MIN_FREE_DISK_MB = _int("MIN_FREE_DISK_MB", 1024, 0, 1024 * 1024)

        # "auto" picks a model for this computer. A model name or a folder also works.
        self.WHISPER_MODEL = os.getenv("WHISPER_MODEL", "").strip() or "auto"
        self.WHISPER_DEVICE = (os.getenv("WHISPER_DEVICE", "").strip() or "auto").lower()
        self.WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "").strip() or "auto"
        self.TRANSCRIBE_WORKERS = _int("TRANSCRIBE_WORKERS", 1, 1, 4)
        self.EXPORT_WORKERS = _int("EXPORT_WORKERS", 1, 1, 4)
        self.VIDEO_ENCODER = (os.getenv("VIDEO_ENCODER", "").strip() or "auto").lower()
        self.FFMPEG_PATH = os.getenv("FFMPEG_PATH", "").strip()

        # Accounts (Supabase). Without these, only the subtitle editor works, and only on this computer.
        self.APP_URL = (os.getenv("APP_URL", "").strip() or f"http://127.0.0.1:{self.PORT}").rstrip("/")
        self.TRUST_PROXY = _int("TRUST_PROXY", 0, 0, 5)
        self.DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
        self.SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
        self.SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
        self.SUPABASE_SECRET_KEY = os.getenv("SUPABASE_SECRET_KEY", "").strip()
        self.ADMIN_EMAILS = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}
        self.SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "").strip()

        # Voices (ElevenLabs)
        self.ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "").strip()
        self.ELEVENLABS_URL = "https://api.elevenlabs.io"
        self.VOICE_WORKERS = _int("VOICE_WORKERS", 2, 1, 15)
        self.VOICE_IDS = {name: os.getenv(f"VOICE_ID_{name.upper()}", "").strip() or None for name in ("jarnathan", "dan", "mark", "narrator")}

        # Payments (Razorpay)
        self.RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "").strip()
        self.RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
        self.RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
        self.RAZORPAY_URL = "https://api.razorpay.com"

        for key, value in overrides.items():
            setattr(self, key, value)

        self.JOBS_DIR = Path(self.STORAGE_DIR) / "jobs"
        self.JOBS_DIR.mkdir(parents=True, exist_ok=True)
        self.SECRET_KEY = os.getenv("SECRET_KEY", "").strip() or self._saved_secret()

    def missing(self) -> dict[str, list[str]]:
        """Names of settings that are still empty. Only names, never values."""
        def empty(*names):
            return [n for n in names if not getattr(self, n)]
        return {
            "accounts": empty("DATABASE_URL", "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SECRET_KEY"),
            "voice": empty("ELEVENLABS_API_KEY"),
            "payments": empty("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"),
        }

    def _saved_secret(self) -> str:
        """Create a random key on first run and reuse it, so projects survive restarts."""
        path = Path(self.STORAGE_DIR) / ".secret_key"
        if not path.exists():
            path.write_text(secrets.token_hex(32), encoding="utf-8")
            try:
                path.chmod(0o600)
            except OSError:
                pass
        return path.read_text(encoding="utf-8").strip()
