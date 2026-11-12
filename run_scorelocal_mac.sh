#!/bin/zsh
set -u
cd "$(dirname "$0")"
mkdir -p logs models/separator local_data
exec > >(tee -a logs/launcher.log) 2>&1

echo "===================================================="
echo " ScoreLocal V5.2 — macOS local accuracy engine"
echo "===================================================="

echo "[1/7] Detecting Python…"
PY=""
for CANDIDATE in python3.12 python3.11 python3.10 python3; do
  if command -v "$CANDIDATE" >/dev/null 2>&1; then PY="$CANDIDATE"; break; fi
done
if [ -z "$PY" ]; then
  echo "ERROR: Python 3.10–3.12 not found."
  echo "Install Python 3.12, then run this script again."
  exit 1
fi
VER=$($PY -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
MINOR=${VER##*.}
if [ "$MINOR" -lt 10 ] || [ "$MINOR" -gt 12 ]; then
  echo "ERROR: Python $VER detected; use Python 3.10–3.12."
  exit 1
fi

echo "[2/7] Checking FFmpeg…"
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "FFmpeg is missing. Audio Separator requires it on macOS."
  if command -v brew >/dev/null 2>&1; then
    echo "Installing FFmpeg with Homebrew…"
    brew install ffmpeg || { echo "ERROR: FFmpeg install failed. See logs/launcher.log"; exit 1; }
  else
    echo "ERROR: Homebrew is not installed, so ScoreLocal cannot install FFmpeg automatically."
    echo "Install Homebrew, then run: brew install ffmpeg"
    exit 1
  fi
fi

echo "[3/7] Creating isolated environment…"
if [ ! -d .venv ]; then "$PY" -m venv .venv || exit 1; fi
source .venv/bin/activate
python -m pip install -U pip wheel setuptools

echo "[4/7] Installing pinned local engine dependencies…"
pip install -r requirements.txt || { echo "ERROR: Python dependency install failed. See logs/launcher.log"; exit 1; }

echo "[5/7] Engine preflight…"
python check_engine.py
PRE=$?
if [ $PRE -ne 0 ]; then
  echo "ERROR: Engine preflight failed. Open logs/engine_diagnostic.json for the exact reason."
  exit $PRE
fi

echo "[6/7] Preparing model weights (first run needs internet; audio is never uploaded)…"
python prepare_models.py || { echo "ERROR: Model preparation failed. See logs/launcher.log"; exit 1; }

echo "[7/7] Starting localhost engine…"
echo "Open: http://127.0.0.1:8765"
python -m uvicorn server:app --host 127.0.0.1 --port 8765
