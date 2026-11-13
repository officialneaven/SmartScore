# ScoreLocal V5.4 — self-diagnosing local score editor

> The `ScoreLocal_V5_2_macOS` folder name is historical. The active server/schema version is V5.4.0. This README documents the local BS-RoFormer/RMVPE editor path; the optional SheetSage2 and Whisper analysis endpoints are described in `specs.md` and are not yet wired into the SVG editor's shared project workflow.

This build fixes the V5.1 bootstrap failure path. It will not start the UI as if the engine were ready until Python, FFmpeg, Audio Separator, RMVPE and model weights pass preflight.

The API source also contains optional `/api/analyze/sheetsage2`, `/api/analyze/whisper`, and `/api/analyze/combined` endpoints. They are separate from the established BS-RoFormer/RMVPE editor workflow; the combined endpoint processes the uploaded audio directly and does not first isolate vocals. They are not yet represented as results in the SVG score editor, and this README does not claim their inference has been validated.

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
