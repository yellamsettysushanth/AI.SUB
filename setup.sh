#!/usr/bin/env bash
# Setup for macOS and Linux. On Windows, use setup.bat.
set -e
cd "$(dirname "$0")"

# The python3 that comes with macOS is too old, so look for a newer one.
PY=""
for name in python3.13 python3.12 python3.11 python3.14 python3; do
  if command -v "$name" >/dev/null && "$name" -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,14) else 1)'; then PY="$name"; break; fi
done
if [ -z "$PY" ]; then
  echo "Python 3.11 to 3.14 is needed."
  [ "$(uname)" = Darwin ] && echo "Install it with:  brew install python@3.13"
  exit 1
fi

echo "[1/3] Installing packages. This can take a few minutes."
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
if command -v nvidia-smi >/dev/null; then REQ=requirements-gpu.txt; else REQ=requirements.txt; fi
.venv/bin/python -m pip install --quiet -r "$REQ"
[ -f .env ] || cp .env.example .env

echo "[2/3] Checking FFmpeg"
if ! .venv/bin/python scripts/check_setup.py --ffmpeg-only; then
  if [ "$(uname)" = Darwin ] && command -v brew >/dev/null; then
    # Homebrew's normal ffmpeg can't draw subtitles. This one can, and the app finds it by itself.
    brew install ffmpeg-full
  else
    echo "Install FFmpeg, then run this again."
    [ "$(uname)" = Darwin ] && echo "Get Homebrew from https://brew.sh, then run:  brew install ffmpeg-full" || echo "On Ubuntu or Debian:  sudo apt install ffmpeg"
    exit 1
  fi
fi

echo "[3/3] Final check"
.venv/bin/python scripts/check_setup.py || true
echo "Start the app with:  ./run.sh"
