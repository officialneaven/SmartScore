# Kí Âm PC độc lập

Chạy `quickstart.bat`: giao diện **http://localhost:5174**, backend **127.0.0.1:8769**.
Launcher chỉ chạy mã trong thư mục Kí Âm, không khởi chạy Denoise. Giao diện mới ở [desktop](desktop/README.md), dùng session/audio/backend hiện có của ScoreLocal.

Lần đầu cài giao diện: `cd desktop`, `npm ci`. Dữ liệu phiên giữ trong `sessions/`; các bản nháp chưa đồng bộ nằm trong trình duyệt tại đúng origin đang dùng. Không đổi localhost sang 127.0.0.1 nếu cần lấy bản nháp ở origin cũ.

---

# ScoreLocal V5.4 — local score editor

> The `ScoreLocal_V5_2_macOS` folder name is historical; the active server/schema is V5.4.0. This is an early local demo, not a professionally validated transcription system.

## Current demo flow

1. Open a pre-separated vocal stem, set **Input type** to **Pre-separated vocal stem**, and keep **RMVPE + BS-RoFormer** selected for the demo path. RMVPE pitch extraction renders a draft melody score.
2. Paste the supplied lyrics into **Raw lyrics** and choose **Parse + Align lyrics** for the current demo. Choose **Transcribe lyrics · Whisper** to try automatic recognition; this test's Vietnamese transcript was badly garbled.
3. Use **View/Edit** to play or edit notes in the preview. The score and audio use the same local project timeline.

On the supplied stem, Whisper returned 569 lyric tokens; the editor placed 504 and left 65 for review while preserving 649 notes. The transcript was badly garbled, so this run demonstrates local integration only. The source-lyrics path rendered lyrics on the score, saved revision #3 and restored the audio, 649 notes and lyrics after reload. RMVPE note segmentation is heuristic; the score does not yet represent every ornament, tie, rest or notational detail needed for a professional score. See [`specs.md`](specs.md) and [`DEMO_CHECKLIST.md`](DEMO_CHECKLIST.md) for current evidence and open work.

Full-mix analysis uses the Audio Separator fallback. In the 2026-11-14 demo environment that dependency was missing, so the full-mix route returned `SEPARATOR_MISSING`; the pre-separated vocal-stem route succeeded.

SheetSage2 is available as an experimental engine. A bounded real-audio request on the first 20 seconds of the supplied stem completed in about 190 seconds on CPU, but returned 0 melody notes, 19 chord changes and 0 beats, with token-limit/empty-event and ABC-unavailable warnings. It is not ready to drive the demo score; use RMVPE stem analysis for notes. Entered lyrics are parsed and aligned to notes when a result is applied; Whisper remains a separate overlay action and its tested Vietnamese text needs correction. The combined endpoint analyzes the uploaded audio directly and does not first isolate vocals.

Audio analysis is local through `127.0.0.1`. No cloud service is used by this demo flow.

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

First run may need internet to install Python packages and download model weights. Song audio is processed locally through `127.0.0.1`.

### Windows Prerequisites
1. **Python 3.10-3.12** — Download from https://www.python.org/downloads/ and check "Add Python to PATH"
2. **FFmpeg** — Install with `winget install Gyan.FFmpeg` or download from https://www.gyan.dev/ffmpeg/builds/ and add to PATH
3. **Audio Separator** — Required for full-mix separation; not required when the input is already a vocal stem. Confirm the launcher preflight on the target machine before using the full-mix path.

## Diagnostics
```bash
# macOS
./diagnose_mac.sh

# Windows
diagnose.bat
```
Then inspect `logs/engine_diagnostic.json` and `logs/launcher.log`.
