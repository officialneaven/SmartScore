"""
SmartScore V5.5 — one-time setup for the two *optional* engines
=========================================================================

This is separate from ``setup_optional_models.py`` on purpose: that script downloads
the core engine weights (RMVPE + BS-RoFormer) and must keep working exactly as
it does today. This script only adds the V5.5 enrichments:

    Sheet Sage 2          chords, structure, a second opinion on the melody
    Whisper (Vietnamese)  automatic lyric transcription

The app never downloads a model while a user is waiting: a 2.8 GB fetch in the
middle of "open file → get score" would break the one-file-one-session flow.
This script does the downloads, prints exactly what is ready, and
``/api/capabilities`` reports the same facts at runtime.

    python setup_optional_models.py --check         # what is installed now
    python setup_optional_models.py --sheetsage     # Sheet Sage 2 (≈2.8 GB)
    python setup_optional_models.py --whisper       # Vietnamese Whisper small (≈1 GB)
    python setup_optional_models.py --whisper-medium
    python setup_optional_models.py --all           # both

Licensing (read before shipping):
- Sheet Sage 2 / MERT weights: CC BY-NC 4.0 — non-commercial use only.
- whisper-small-vietnamese-lyrics-transcription (kelvinbksoh): fine-tuned from
  openai/whisper-small (MIT); check the model card before redistribution.
"""
from __future__ import annotations

import argparse
import importlib.util
import sys

SHEETSAGE_MODEL = "m-a-p/SheetSage2"
WHISPER_MODELS = {
    "whisper": "kelvinbksoh/whisper-small-vietnamese-lyrics-transcription",
    "whisper-medium": "kelvinbksoh/whisper-medium-vietnamese-lyrics-transcription",
    "whisper-large": "kelvinbksoh/whisper-large-v2-vietnamese-lyrics-transcription",
}


def _has(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except Exception:  # noqa: BLE001
        return False


def check() -> dict:
    """Facts only — no downloads, no imports that cost time."""
    import os
    out: dict = {"torch": _has("torch"), "transformers": _has("transformers")}
    try:
        from transformers.utils import cached_file  # noqa: PLC0415
        for name, repo in {"sheetsage2": SHEETSAGE_MODEL,
                           "whisper": os.environ.get("SMARTSCORE_WHISPER_MODEL",
                                                     WHISPER_MODELS["whisper"])}.items():
            try:
                cached_file(repo, "config.json", local_files_only=True)
                out[name] = True
            except Exception:  # noqa: BLE001
                out[name] = False
    except Exception:  # noqa: BLE001
        out["sheetsage2"] = False
        out["whisper"] = False
    return out


def download_sheetsage() -> None:
    if not (check()["torch"] and check()["transformers"]):
        sys.exit("torch + transformers are required:\n"
                 "  pip install -r requirements-sheetsage.txt")
    from huggingface_hub import snapshot_download  # noqa: PLC0415
    print(f"Downloading {SHEETSAGE_MODEL} (≈2.8 GB, CC BY-NC 4.0)…")
    path = snapshot_download(SHEETSAGE_MODEL, allow_patterns=[
        "*.json", "*.py", "*.txt", "*.safetensors", "*.bin", "*.model", "*.yaml",
    ])
    print(f"  ✓ {SHEETSAGE_MODEL} -> {path}")


def download_whisper(which: str = "whisper") -> None:
    repo = WHISPER_MODELS.get(which, which)
    if not check()["transformers"]:
        sys.exit("transformers is required:\n"
                 "  pip install -r requirements-sheetsage.txt")
    from huggingface_hub import snapshot_download  # noqa: PLC0415
    print(f"Downloading {repo} (≈1 GB)…")
    path = snapshot_download(repo, allow_patterns=[
        "*.json", "*.txt", "*.safetensors", "*.bin", "*.model",
    ])
    print(f"  ✓ {repo} -> {path}")
    print(f"    Set SMARTSCORE_WHISPER_MODEL={repo} to use it.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="report what is installed")
    ap.add_argument("--sheetsage", action="store_true", help="download Sheet Sage 2")
    ap.add_argument("--whisper", action="store_true", help="download Vietnamese Whisper small")
    ap.add_argument("--whisper-medium", action="store_true", help="download the medium variant")
    ap.add_argument("--whisper-large", action="store_true", help="download the large-v2 variant")
    ap.add_argument("--all", action="store_true", help="Sheet Sage 2 + Whisper small")
    args = ap.parse_args(argv)

    if not any(vars(args).values()):
        args.check = True

    if args.sheetsage or args.all:
        download_sheetsage()
    if args.whisper or args.all:
        download_whisper("whisper")
    if args.whisper_medium:
        download_whisper("whisper-medium")
    if args.whisper_large:
        download_whisper("whisper-large")

    state = check()
    print("\nStatus")
    for k, v in state.items():
        print(f"  {'✓' if v else '✗'} {k}")
    if not state.get("sheetsage2"):
        print("  → melody still works: V5.5 falls back to the numpy YIN engine "
              "and says so on every score (see the Evidence panel).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
