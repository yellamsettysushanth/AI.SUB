"""Finds FFmpeg and runs it safely (argument lists only, never a shell)."""
import functools
import glob
import logging
import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path

from ..config import BASE_DIR
from ..errors import AppError

log = logging.getLogger(__name__)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # hides console pop-ups on Windows
_custom_path = ""


def configure(path: str):
    global _custom_path
    _custom_path = path
    find.cache_clear()


@functools.lru_cache(maxsize=None)
def find(tool: str) -> str | None:
    """Look in FFMPEG_PATH, then the project's ffmpeg folder, then Homebrew's full build, then PATH, then where winget installs it."""
    exe = tool + (".exe" if os.name == "nt" else "")
    folders = []
    if _custom_path:
        custom = Path(_custom_path)
        folders.append(custom if custom.is_dir() else custom.parent)
        folders.append(custom / "bin")
    folders += [BASE_DIR / "ffmpeg" / "bin", BASE_DIR / "ffmpeg"]
    for folder in folders:
        if (folder / exe).is_file():
            return str(folder / exe)
    # Homebrew keeps the build with subtitle support outside PATH.
    for keg in ("/opt/homebrew/opt/ffmpeg-full/bin", "/usr/local/opt/ffmpeg-full/bin"):
        if (Path(keg) / exe).is_file():
            return str(Path(keg) / exe)
    on_path = shutil.which(tool)
    if on_path:
        return on_path
    local = os.getenv("LOCALAPPDATA")
    if local:
        base = os.path.join(local, "Microsoft", "WinGet")
        found = glob.glob(os.path.join(base, "Links", exe)) + glob.glob(
            os.path.join(base, "Packages", "*FFmpeg*", "**", exe), recursive=True
        )
        if found:
            return found[0]
    return None


def require(tool: str) -> str:
    path = find(tool)
    if not path:
        raise AppError(
            "ffmpeg_missing",
            "FFmpeg is not installed. Follow the FFmpeg steps in README.md, then restart the app.", 503,
        )
    return path


@functools.lru_cache(maxsize=None)
def has_filter(name: str) -> bool:
    try:
        out = subprocess.run([require("ffmpeg"), "-hide_banner", "-filters"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=30,
                             creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError, AppError):
        return False
    return any(line.split()[1:2] == [name] for line in out.splitlines())


def _friendly(stderr: str) -> AppError:
    text = stderr.lower()
    if "no space left" in text or "not enough space" in text:
        return AppError("disk_full", "The disk is full. Free up some space and try again.", 507)
    if "invalid data found" in text or "moov atom not found" in text:
        return AppError("bad_video", "This video is damaged or incomplete and can't be read.", 422)
    if "no such filter" in text:
        return AppError("ffmpeg_filter", "This FFmpeg build can't draw subtitles. See the FFmpeg steps in README.md.", 503)
    return AppError("ffmpeg_failed", "FFmpeg could not process this video.", 500)


def run(args: list, token, cwd: Path, duration: float | None = None, on_progress=None):
    """Run FFmpeg and report real progress, taken from its own `-progress` output."""
    cmd = [require("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
           "-progress", "pipe:1", "-nostats", *map(str, args)]
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                            creationflags=NO_WINDOW)
    token.attach(proc)
    errors: queue.SimpleQueue = queue.SimpleQueue()
    reader = threading.Thread(target=lambda: errors.put(proc.stderr.read()[-20000:]), daemon=True)
    reader.start()
    try:
        for line in proc.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and value.lstrip("-").isdigit() and duration and on_progress:
                on_progress(max(0.0, min(1.0, int(value) / 1e6 / duration)))
        code = proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        token.detach(proc)
        reader.join(timeout=5)
        proc.stdout.close()
        proc.stderr.close()
    token.check()
    if code != 0:
        stderr = errors.get() if not errors.empty() else ""
        log.error("FFmpeg failed (%s): %s\n%s", code, " ".join(cmd), stderr)
        raise _friendly(stderr)
