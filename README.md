# ScoreLocal V5.2 — self-diagnosing local engine

This build fixes the V5.1 bootstrap failure path. It will not start the UI as if the engine were ready until Python, FFmpeg, Audio Separator, RMVPE and model weights pass preflight.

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
