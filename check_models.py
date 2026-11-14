#!/usr/bin/env python3
"""Verify the vendored model checkpoints (V5.5.1).

The weights live in this repo through Git LFS. That has one sharp edge: a
clone made without `git lfs pull` still contains files called
`model.safetensors`, except they are 130-byte text stubs. Every naive
`Path.exists()` check then says "model installed" and the failure shows up
later as a cryptic load error inside torch — which is exactly the kind of
mismatch this project keeps getting bitten by.

    python check_models.py            # human table + exit code
    python check_models.py --json     # machine readable
    python check_models.py --fix      # run `git lfs pull` for you

Exit code 0 = every present model is real (torch may still be missing; that is
a runtime dependency, reported separately), 1 = at least one model is a pointer
or corrupt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "models"

# Sizes/oids come from `git cat-file -p <blob>` on the LFS pointer files, so
# this can verify a checkout without any network access.
EXPECTED = {
    "sheetsage2/model.safetensors": {
        "name": "Sheet Sage 2 (MERT-v2-FullSong)",
        "sha256": "b235f68091a5f5b644000f2b5acb57d1e70432aca2b34ab1b9cf27236e1f4274",
        "bytes": 228_738_564,
        "licence": "CC BY-NC 4.0 (non-commercial)",
        "used_by": "chords / structure / melody cross-check in /api/session/analyze",
    },
    "whisper/model.safetensors": {
        "name": "Whisper small — Vietnamese lyrics",
        "sha256": "2c6a4fcad50ff747263ce32bc94212ec3483b467ec49d1a6c213f47e06c7f93e",
        "bytes": 563_189_936,
        "licence": "Apache-2.0 (base: openai/whisper-small)",
        "used_by": "automatic Vietnamese lyrics with word timings",
    },
    "separator/model_bs_roformer_ep_317_sdr_12.9755.ckpt": {
        "name": "BS-RoFormer vocal separator",
        "sha256": None,          # not recorded upstream
        "bytes": None,
        "licence": "see model card",
        "used_by": "mix → vocal stem (only for full mixes)",
    },
}

LFS_MAGIC = b"version https://git-lfs"


def _sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _is_pointer(path: Path) -> bool:
    if path.stat().st_size < 1024:
        return True
    with path.open("rb") as fh:
        return fh.read(64).startswith(LFS_MAGIC)


def inspect(rel: str, spec: dict, deep: bool = False) -> dict:
    path = MODELS / rel
    out = {"path": str(path.relative_to(ROOT)), "name": spec["name"],
           "used_by": spec["used_by"], "licence": spec["licence"],
           "present": path.exists(), "bytes": None, "state": "missing",
           "detail": ""}
    if not path.exists():
        out["detail"] = "file absent — models/ was not cloned"
        return out
    size = path.stat().st_size
    out["bytes"] = size
    if _is_pointer(path):
        out["state"] = "lfs-pointer"
        out["detail"] = ("Git LFS stub (130 B of text) — run `git lfs pull`; "
                         "the app would report the engine as unavailable")
        return out
    if spec["bytes"] and size != spec["bytes"]:
        out["state"] = "size-mismatch"
        out["detail"] = f"expected {spec['bytes']} B, found {size} B"
        return out
    if deep and spec["sha256"]:
        digest = _sha256(path)
        if digest != spec["sha256"]:
            out["state"] = "sha-mismatch"
            out["detail"] = f"sha256 {digest[:16]}… != {spec['sha256'][:16]}…"
            return out
    out["state"] = "ok"
    out["detail"] = "weights present" + (" and verified" if deep else "")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--deep", action="store_true", help="hash the weights (slow)")
    ap.add_argument("--fix", action="store_true", help="run git lfs pull when a stub is found")
    args = ap.parse_args()

    rows = [inspect(rel, spec, args.deep) for rel, spec in EXPECTED.items()]
    bad = [r for r in rows if r["state"] != "ok"]

    if args.fix and any(r["state"] == "lfs-pointer" for r in rows):
        if shutil.which("git"):
            print("→ git lfs pull", file=sys.stderr)
            subprocess.run(["git", "lfs", "pull"], cwd=ROOT, check=False)
            rows = [inspect(rel, spec, args.deep) for rel, spec in EXPECTED.items()]
            bad = [r for r in rows if r["state"] != "ok"]
        else:
            print("! git not found; cannot pull LFS objects", file=sys.stderr)

    try:  # runtime deps, reported but not fatal for this script's exit code
        import importlib.util
        have = {m: importlib.util.find_spec(m) is not None
                for m in ("torch", "transformers", "safetensors")}
    except Exception:  # noqa: BLE001
        have = {}

    if args.json:
        print(json.dumps({"models": rows, "runtime": have,
                          "ok": not bad}, indent=2, ensure_ascii=False))
        return 0 if not bad else 1

    if not any(r["present"] for r in rows):
        print("No models found under models/ — this checkout has no weights at all.")
    print(f"{'model':38} {'state':14} {'size':>12}  path")
    for r in rows:
        size = f"{r['bytes']:,} B" if r["bytes"] else "—"
        print(f"{r['name'][:38]:38} {r['state']:14} {size:>12}  {r['path']}")
        if r["state"] != "ok":
            print(f"    ↳ {r['detail']}")
    print()
    print("Runtime:", ", ".join(f"{k}={'✓' if v else '✗'}" for k, v in have.items())
          or "unknown")
    if not have.get("torch") or not have.get("transformers"):
        print("  → weights alone are not enough: pip install -r requirements-sheetsage.txt")
    if bad:
        print(f"\n{bad and len(bad)} model(s) not usable. "
              "Run `python check_models.py --fix` (needs git-lfs) or "
              "`pip install git-lfs` + `git lfs pull`.")
        return 1
    print("\nAll vendored weights are usable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
