"""Downloads speech models once and keeps them in the models folder."""
import logging
import os
import threading
from pathlib import Path

from ..errors import AppError

log = logging.getLogger(__name__)
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
_lock = threading.Lock()


def is_ready(name: str, models_dir: Path) -> bool:
    return Path(name).is_dir() or (models_dir / name / ".complete").exists()


def _folder_mb(folder: Path) -> float:
    total = 0
    for path in folder.rglob("*"):
        try:
            total += path.stat().st_size if path.is_file() else 0
        except OSError:
            pass
    return total / 1024**2


def ensure(name: str, models_dir: Path, on_status=lambda text: None) -> str:
    """Return a local folder with the model, downloading it first if needed."""
    if Path(name).is_dir():
        return name
    target = models_dir / name
    with _lock:
        if (target / ".complete").exists():
            return str(target)
        from faster_whisper import available_models, download_model
        if name not in available_models() and "/" not in name:
            raise AppError("bad_model", "WHISPER_MODEL in the .env file is not a known model name.", 500)
        target.mkdir(parents=True, exist_ok=True)
        done = threading.Event()

        def report():
            while True:
                on_status(f"Downloading the {name} speech model (first time only): {_folder_mb(target):.0f} MB so far")
                if done.wait(1):
                    return

        threading.Thread(target=report, daemon=True).start()
        try:
            download_model(name, output_dir=str(target))
        except Exception as err:
            log.exception("Model download failed")
            if "space" in str(err).lower():
                raise AppError("disk_full", "There is not enough disk space for the speech model.", 507)
            raise AppError("model_download",
                           "The speech model could not be downloaded. Check your internet connection and try again.", 503)
        finally:
            done.set()
        (target / ".complete").write_text("ok", encoding="utf-8")
        return str(target)
