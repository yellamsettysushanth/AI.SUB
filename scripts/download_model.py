"""Download the speech model now instead of during the first video:  python scripts/download_model.py balanced"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Config  # noqa: E402
from app.errors import AppError  # noqa: E402
from app.transcription import models  # noqa: E402
from app.transcription.hardware import make_plan  # noqa: E402

quality = sys.argv[1] if len(sys.argv) > 1 else "balanced"
if quality not in ("fast", "balanced", "best"):
    raise SystemExit("Use fast, balanced or best.")
config = Config()
plan = make_plan(quality, config)
try:
    models.ensure(plan.model, config.MODELS_DIR, lambda text: print(f"\r{text}   ", end="", flush=True))
except AppError as err:
    raise SystemExit(f"\n{err.message}")
print(f"\n{plan.model} is ready.")
