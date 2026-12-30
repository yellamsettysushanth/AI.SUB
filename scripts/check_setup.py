"""Checks that everything the app needs is installed:  python scripts/check_setup.py"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Config  # noqa: E402
from app.media import ffmpeg  # noqa: E402


def line(ok, name, detail):
    print(f"  {'OK     ' if ok else 'PROBLEM'}  {name}: {detail}")
    return ok


def check_ffmpeg():
    found = ffmpeg.find("ffmpeg"), ffmpeg.find("ffprobe")
    if not all(found):
        return line(False, "FFmpeg", "not found")
    version = subprocess.run([found[0], "-version"], capture_output=True, text=True).stdout.split("\n")[0].split(" Copyright")[0]
    if not ffmpeg.has_filter("ass"):
        return line(False, "FFmpeg", "found, but this build can't draw subtitles. On Windows install Gyan.FFmpeg, on a Mac run: brew install ffmpeg-full")
    return line(True, "FFmpeg", version)


def check_services(config):
    """Try the real keys. Nothing is changed, and no characters or money are used."""
    from app.accounts.db import Database
    from app.accounts.supabase import SupabaseAuth
    from app.billing.razorpay import Razorpay
    from app.voice.elevenlabs import ElevenLabs
    empty = config.missing()
    print("\n  Services")

    def attempt(name, names, work):
        if names:
            return print(f"  EMPTY    {name}: add {', '.join(names)} to .env")
        try:
            line(True, name, work())
        except Exception as err:
            line(False, name, getattr(err, "detail", "") or str(err).split("\n")[0])

    def database():
        db = Database(config.DATABASE_URL)
        try:
            return f"connected, {db.one('select count(*) as n from studio.users')['n']} accounts"
        finally:
            db.close()

    def accounts():
        auth = SupabaseAuth(config.SUPABASE_URL, config.SUPABASE_PUBLISHABLE_KEY, config.SUPABASE_SECRET_KEY)
        settings = auth._call("GET", "/settings")
        auth._call("GET", "/admin/users", key=config.SUPABASE_SECRET_KEY, params={"per_page": 1})
        return "both keys work" + ("" if settings.get("external", {}).get("email", True) else ", but email login is turned off in Supabase")

    def voices():
        client = ElevenLabs(config.ELEVENLABS_API_KEY, config.ELEVENLABS_URL)
        info = client.account()
        for name, ident in config.VOICE_IDS.items():
            if ident:
                print(f"           {name}: {client.voice(ident)['name']}")
        return f"{info['tier']} plan, {info['used']} of {info['limit']} characters used"

    def payments():
        Razorpay(config.RAZORPAY_KEY_ID, config.RAZORPAY_KEY_SECRET, config.RAZORPAY_WEBHOOK_SECRET, config.RAZORPAY_URL)._call("GET", "/v1/plans", params={"count": 1})
        return "test mode" if config.RAZORPAY_KEY_ID.startswith("rzp_test_") else "live mode, real money"

    attempt("Database", [n for n in empty["accounts"] if n == "DATABASE_URL"], database)
    attempt("Supabase login", [n for n in empty["accounts"] if n != "DATABASE_URL"], accounts)
    attempt("ElevenLabs", empty["voice"], voices)
    attempt("Razorpay", empty["payments"], payments)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ffmpeg-only", action="store_true")
    args = parser.parse_args()
    config = Config()
    ffmpeg.configure(config.FFMPEG_PATH)
    if args.ffmpeg_only:
        sys.exit(0 if check_ffmpeg() else 1)

    print("\nChecking this computer\n")
    good = line((3, 11) <= sys.version_info[:2] <= (3, 14), "Python", sys.version.split()[0])
    good &= check_ffmpeg()
    try:
        import ctranslate2
        import faster_whisper
        line(True, "Speech recognition", f"Faster-Whisper {faster_whisper.__version__}, CTranslate2 {ctranslate2.__version__}")
        from app.transcription.hardware import detect, make_plan, nvenc_works
        hw = detect()
        if hw.cuda:
            line(True, "Graphics card", f"{hw.gpu_name}, {hw.vram_gb} GB")
            import numpy as np
            try:
                # A tiny calculation on the card shows whether the CUDA files are really there.
                view = ctranslate2.StorageView.from_array(np.ones((2, 2), np.float32))
                view.to_device(ctranslate2.Device.cuda)
                import ctypes
                for name in (("cublas64_12.dll", "cudnn64_9.dll") if os.name == "nt" else ("libcublas.so.12", "libcudnn.so.9")):
                    ctypes.CDLL(name)
                line(True, "CUDA files", "found")
            except Exception:
                line(False, "CUDA files", "missing, so the app will use the processor. Run: pip install -r requirements-gpu.txt")
        else:
            line(True, "Graphics card", "no usable NVIDIA card, so the app will use the processor")
        line(True, "Video export", "NVIDIA encoder" if nvenc_works() else "processor (x264)")
        print("\n  Speech models for this computer")
        for quality in ("fast", "balanced", "best"):
            plan = make_plan(quality, config)
            print(f"    {quality:9} {plan.model} on {plan.device} ({plan.compute_type})")
    except Exception as err:
        good = line(False, "Speech recognition", f"{err}. Run setup.bat again")
    free = shutil.disk_usage(config.STORAGE_DIR).free / 1024**3
    good &= line(free > 5, "Free disk space", f"{free:.0f} GB")
    check_services(config)
    print("\n  The subtitle editor is ready. Voices, accounts and payments also need the services above.\n" if good else "\n  Fix the lines marked PROBLEM, then run this check again.\n")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
