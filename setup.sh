#!/usr/bin/env bash
# Setup for macOS and Linux. On Windows, use setup.bat.
set -e
cd "$(dirname "$0")"
python3 -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,14) else 1)' || { echo "Python 3.11 to 3.14 is needed."; exit 1; }
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
if command -v nvidia-smi >/dev/null; then .venv/bin/pip install -r requirements-gpu.txt; else .venv/bin/pip install -r requirements.txt; fi
[ -f .env ] || cp .env.example .env
.venv/bin/python scripts/check_setup.py
echo "Start the app with:  .venv/bin/python run.py"
