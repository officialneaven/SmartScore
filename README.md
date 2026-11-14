# ScoreLocal V5.5 — self-diagnosing local engine

This build fixes the V5.1 bootstrap failure path. It will not start the UI as if the engine were ready until Python, FFmpeg, Audio Separator, RMVPE and model weights pass preflight.

## V5.5 in one screen

**One file = one session**: open an audio file (a vocal stem or a clean single-voice
recording), paste the lyrics or let Whisper transcribe them, and get one editable
score on the same timeline — notes, rests, glides, vibrato, re-articulated notes,
chords, structure and lyric verses — plus an **Evidence** panel that says which
engine produced each part.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m uvicorn server:app --host 0.0.0.0 --port 8765
#  → http://127.0.0.1:8765 → Open → tests/fixtures/vocal-phrase-v55.wav
```

Optional engines (chords, structure, automatic Vietnamese lyrics) — the
checkpoints now live in this repo under `models/` (Git LFS):

```bash
git lfs install && git lfs pull              # fetch models/ (~0.8 GB: Sheet Sage 2 229 MB + Whisper-small 563 MB)
pip install -r requirements-sheetsage.txt    # torch + transformers + safetensors
python check_models.py                       # are the WEIGHTS real? (catches LFS stubs)
python check_engine.py                       # is the RUNTIME ready? (torch/transformers/ffmpeg)
```

`check_models.py` exists because a clone without `git lfs pull` still has
`models/sheetsage2/model.safetensors` — a 130-byte pointer file. Both engines
now detect that and say `run git lfs pull` instead of a torch stack trace.
The UI has an engine selector (Auto · SheetSage2 · Whisper · Combined) so you
can run either engine alone on the same file and compare.

If you prefer the Hugging Face cache instead of `models/`:
`python setup_optional_models.py --all` (~2.8 GB download, CC BY-NC).

- Everything runs locally. No audio leaves the machine.
- Without those engines the app still produces a real score with the always-on
  numpy YIN backend, and every note is marked `certain / probable / uncertain`
  with the reason — see `V55-REPORT.md` for the measured numbers and the gaps.
- CLI: `python benchmark_melody.py` (melody metrics), `python setup_optional_models.py --check`.

The V5.2 design notes below still apply to the surrounding architecture.

## macOS Start
```bash
xattr -dr com.apple.quarantine .
chmod +x run_scorelocal_mac.sh diagnose_mac.sh
./run_scorelocal_mac.sh
```

## Windows Start
```
run_scorelocal.bat
```

First run needs internet only to install Python packages and download ML model weights. Song audio is processed locally through `127.0.0.1`.

### Windows Prerequisites
1. **Python 3.10-3.12** — Download from https://www.python.org/downloads/ and check "Add Python to PATH"
2. **FFmpeg** — Install with `winget install Gyan.FFmpeg` or download from https://www.gyan.dev/ffmpeg/builds/ and add to PATH

## Diagnostics
```bash
# macOS
./diagnose_mac.sh

# Windows
diagnose.bat
```
Then inspect `logs/engine_diagnostic.json` and `logs/launcher.log`.
