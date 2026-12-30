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
        self.BRAND_NAME = os.getenv("BRAND_NAME", "").strip() or "Subtitle Tool"
        self.HOST = os.getenv("HOST", "").strip() or "127.0.0.1"
        self.PORT = _int("PORT", 5000, 1, 65535)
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

        for key, value in overrides.items():
            setattr(self, key, value)

        self.JOBS_DIR = Path(self.STORAGE_DIR) / "jobs"
        self.JOBS_DIR.mkdir(parents=True, exist_ok=True)
        self.SECRET_KEY = os.getenv("SECRET_KEY", "").strip() or self._saved_secret()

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
