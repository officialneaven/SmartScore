"""
SmartScore V5.5 — Sheet Sage 2 adapter (optional, never required)
=================================================================

Sheet Sage 2 (``m-a-p/SheetSage2``, 229 MB MERT backbone) is a symbolic
transcriber: audio in, lead sheet out (ABC + MIDI + timed events). It is a
different kind of evidence from frame-level F0, and V5.5 uses it for exactly
what it is best at:

1. **Harmony** — chord symbols it predicts become ``ChordSymbol`` entities on
   the editable score (first time the score gets chords automatically).
2. **Structure** — its section labels become score sections.
3. **Cross-check** — its melody notes are compared to our own event
   reconstruction; agreement raises confidence, disagreement is listed for
   review (specs.md §9.2a "uncertain regions remain reviewable").

It is deliberately **not** the sole melody source: 229 MB trained on mixes
gives cleaner *decisions* but coarser expressive detail than frame-level F0
on an isolated stem, which is what the P0 melody target is about.

Everything here degrades to ``available = False`` with an actionable message
when the model is not installed, so the app runs (and the demo works) with
numpy alone. Enable with ``pip install -r requirements-sheetsage.txt`` then
``python setup_optional_models.py --sheetsage``.
"""
from __future__ import annotations

from pathlib import Path

import importlib.util
import re
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

__all__ = [
    "SheetSageResult",
    "sheetsage_available",
    "transcribe",
    "confidence_overlap",
    "SHEETSAGE_MODEL",
]

SHEETSAGE_MODEL = "m-a-p/SheetSage2"

_CHORD_RE = re.compile(
    r"^[A-G][#b]?(?:maj|min|m|dim|aug|sus|add|M)?\d*(?:[#b]\d+)?(?:/[A-G][#b]?)?$")

# Section words Sheet Sage 2 emits (and the Vietnamese labels we show).
_SECTION_WORDS = {
    "intro": "intro", "verse": "verse", "chorus": "chorus", "bridge": "bridge",
    "outro": "outro", "pre-chorus": "pre-chorus", "prechorus": "pre-chorus",
    "post-chorus": "post-chorus", "solo": "solo", "instrumental": "solo",
    "refrain": "chorus", "hook": "chorus", "điệp khúc": "chorus",
}


@dataclass
class SheetSageResult:
    available: bool = False
    reason: str = ""
    abc: str = ""
    chords: list[dict] = field(default_factory=list)      # {startSec, symbol, confidence}
    sections: list[dict] = field(default_factory=list)    # {startSec, endSec, label}
    melody: list[tuple[float, float, int]] = field(default_factory=list)
    key: Optional[str] = None
    tempo: Optional[float] = None
    lyrics: list[str] = field(default_factory=list)
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return {
            "available": self.available,
            "reason": self.reason,
            "chordCount": len(self.chords),
            "sectionCount": len(self.sections),
            "melodyNoteCount": len(self.melody),
            "key": self.key,
            "tempo": self.tempo,
            "lyricCount": len(self.lyrics),
            "confidence": round(self.confidence, 3),
        }


def _spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:  # noqa: BLE001
        return False


def sheetsage_available() -> tuple[bool, str]:
    """``(available, reason)`` — reason is user-facing and actionable."""
    if not _spec("torch"):
        return False, "PyTorch is not installed (pip install -r requirements-sheetsage.txt)"
    if not _spec("transformers"):
        return False, "transformers is not installed (pip install -r requirements-sheetsage.txt)"
    # V5.5.1: the checkpoints are vendored in this repo (models/, Git LFS), so
    # look there first; the Hugging Face cache remains the fallback for people
    # who ran setup_optional_models.py instead.
    vendored = Path(__file__).resolve().parent / "models" / "sheetsage2"
    if (vendored / "config.json").exists():
        wts = vendored / "model.safetensors"
        if not wts.exists():
            return False, f"Sheet Sage 2 weights missing at {wts}"
        try:
            if wts.stat().st_size < 10_000_000:
                return False, ("Sheet Sage 2 weights in models/ are Git LFS pointers — "
                               "run `git lfs pull` (≈229 MB)")
        except OSError as exc:
            return False, f"Sheet Sage 2 weights unreadable: {exc}"
        return True, "ready (vendored in models/sheetsage2)"
    try:
        from transformers.utils import cached_file  # noqa: PLC0415
        cached_file(SHEETSAGE_MODEL, "config.json", local_files_only=True)
    except Exception:  # noqa: BLE001
        return False, (f"{SHEETSAGE_MODEL} weights are not cached — clone with "
                       f"`git lfs pull`, or run `python setup_optional_models.py --sheetsage` "
                       f"(≈2.8 GB, one time)")
    return True, "ready (Hugging Face cache)"


# ---------------------------------------------------------------------------
# ABC parsing (chords + sections + key/tempo)
# ---------------------------------------------------------------------------

def _strip_quoted_chords(abc: str) -> tuple[str, list[str]]:
    """Remove ``"Gmaj7"`` annotations, returning the chord sequence."""
    out: list[str] = []
    chords: list[str] = []
    i = 0
    while i < len(abc):
        ch = abc[i]
        if ch == '"':
            j = abc.find('"', i + 1)
            if j == -1:
                out.append(abc[i:])
                break
            token = abc[i + 1:j].strip()
            if _CHORD_RE.match(token):
                chords.append(token)
            i = j + 1
            continue
        out.append(ch)
        i += 1
    return "".join(out), chords


def parse_abc_metadata(abc: str) -> dict:
    """Key, tempo, chord sequence and section labels from an ABC lead sheet."""
    meta: dict = {"key": None, "tempo": None, "chords": [], "sections": []}
    if not abc:
        return meta
    for line in abc.splitlines():
        line = line.strip()
        if line.startswith("K:"):
            key = line[2:].strip()
            # ABC writes modes as K:Em; the score schema wants "Em".
            meta["key"] = key.split()[0] if key else None
        elif line.startswith("Q:"):
            # Q:1/4=91 means 91 quarter notes per minute; Q:91 means
            # 91 beats per minute. Read the value after '=' when present.
            m = re.search(r"=\s*(\d+(?:\.\d+)?)", line) or re.search(r"(\d+(?:\.\d+)?)", line[2:])
            if m:
                meta["tempo"] = float(m.group(1))
        elif line.startswith("P:"):
            label = _SECTION_WORDS.get(line[2:].strip().lower())
            if label:
                meta["sections"].append(label)
        elif line.startswith("%%"):
            low = line.lower()
            for word, label in _SECTION_WORDS.items():
                if word in low:
                    meta["sections"].append(label)
                    break
    _text, chords = _strip_quoted_chords(abc)
    meta["chords"] = chords
    return meta


# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------

_MODEL_CACHE: dict[str, object] = {}


def _model():
    if "m" in _MODEL_CACHE:
        return _MODEL_CACHE["m"]
    import torch  # noqa: PLC0415
    from transformers import AutoModel  # noqa: PLC0415

    device = "cuda" if torch.cuda.is_available() else (
        "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu")
    model = AutoModel.from_pretrained(
        SHEETSAGE_MODEL, trust_remote_code=True, local_files_only=True,
    ).eval().to(device)
    _MODEL_CACHE["m"] = model
    return model


def transcribe(
    y: np.ndarray,
    sr: int,
    duration: float,
    melody_only: bool = False,
) -> SheetSageResult:
    """Run Sheet Sage 2 on a mono signal; never raises."""
    ok, reason = sheetsage_available()
    if not ok:
        return SheetSageResult(available=False, reason=reason)
    try:
        model = _model()
        kwargs = {"sampling_rate": sr, "melody_only": melody_only}
        try:
            out = model.transcribe(y, **kwargs)
        except TypeError:
            # Some revisions take a path or a tensor only; retry with tensor.
            import torch  # noqa: PLC0415
            out = model.transcribe(torch.from_numpy(np.asarray(y))[None, :], **kwargs)

        abc = out.get("abc") or ""
        events = out.get("events") or []
        result = SheetSageResult(available=True, reason="ok", abc=abc)

        meta = parse_abc_metadata(abc)
        result.key = meta["key"]
        result.tempo = meta["tempo"]

        # Chords: prefer the timed event stream, fall back to the ABC order
        # spread evenly so the score still shows harmony.
        timed_chords = [e for e in events if str(e.get("type", "")).lower().startswith("chord")]
        if timed_chords:
            for e in timed_chords:
                result.chords.append({
                    "startSec": float(e.get("start", e.get("time", 0.0))),
                    "symbol": str(e.get("label") or e.get("value") or "").strip(),
                    "confidence": float(e.get("confidence", 0.8) or 0.8),
                })
        elif meta["chords"]:
            step = duration / max(1, len(meta["chords"]))
            for k, sym in enumerate(meta["chords"]):
                result.chords.append({"startSec": round(k * step, 3),
                                      "symbol": sym, "confidence": 0.5})

        # Structure: timed sections if present, otherwise label evenly.
        timed_sections = [e for e in events if str(e.get("type", "")).lower() in
                          ("section", "structure", "segment")]
        if timed_sections:
            for e in timed_sections:
                label = _SECTION_WORDS.get(str(e.get("label", "")).lower(), "unknown")
                result.sections.append({
                    "startSec": float(e.get("start", 0.0)),
                    "endSec": float(e.get("end", duration)),
                    "label": label,
                })
        elif meta["sections"]:
            step = duration / len(meta["sections"])
            for k, label in enumerate(meta["sections"]):
                result.sections.append({"startSec": round(k * step, 3),
                                        "endSec": round((k + 1) * step, 3),
                                        "label": label})

        # Melody from the returned MIDI (bytes or dict of parts).
        midis = out.get("midis") or {}
        melody_bytes = None
        if isinstance(midis, dict):
            melody_bytes = midis.get("melody_vocal") or midis.get("melody_instrumental")
        melody_bytes = melody_bytes or out.get("midi")
        result.melody = _midi_events(melody_bytes)

        from lyrics_aligner import parse_abc_lyrics  # noqa: PLC0415 - local import
        result.lyrics = parse_abc_lyrics(abc)

        # Aggregate confidence: how much of the song we could label at all.
        covered = sum(max(0.0, s["endSec"] - s["startSec"]) for s in result.sections)
        result.confidence = float(min(1.0, (covered / duration) if duration else 0.5))
        return result
    except Exception as e:  # noqa: BLE001 - never break the request
        return SheetSageResult(available=False,
                               reason=f"Sheet Sage 2 failed: {type(e).__name__}: {e}")


def _midi_events(data) -> list[tuple[float, float, int]]:
    if not data:
        return []
    try:
        import io
        import mido  # noqa: PLC0415
        mf = mido.MidiFile(file=io.BytesIO(data))
        out: list[tuple[float, float, int]] = []
        for track in mf.tracks:
            now = 0.0
            open_notes: dict[int, float] = {}
            for msg in track:
                now += msg.time
                if msg.type == "note_on" and msg.velocity > 0:
                    open_notes[msg.note] = now
                elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                    if msg.note in open_notes:
                        start = open_notes.pop(msg.note)
                        out.append((start, max(now, start + 0.03), msg.note))
        out.sort(key=lambda x: x[0])
        return out
    except Exception:  # noqa: BLE001
        return []


# ---------------------------------------------------------------------------
# Agreement with our own reconstruction
# ---------------------------------------------------------------------------

def confidence_overlap(
    ours: list[tuple[float, float, int]],
    theirs: list[tuple[float, float, int]],
    onset_tol: float = 0.12,
    pitch_tol: int = 0,
) -> dict:
    """How many of our events Sheet Sage 2 corroborates (and vice versa).

    Used to raise per-note confidence honestly: agreement of two independent
    systems is evidence; disagreement is a review flag, never a silent edit.
    """
    if not ours or not theirs:
        return {"agreement": 0.0, "matched": 0, "oursCount": len(ours),
                "theirCount": len(theirs)}
    used: set[int] = set()
    matched = 0
    for (s, _e, m) in ours:
        for j, (s2, _e2, m2) in enumerate(theirs):
            if j in used:
                continue
            if abs(m - m2) <= pitch_tol and abs(s - s2) <= onset_tol:
                used.add(j)
                matched += 1
                break
    agreement = matched / max(len(ours), len(theirs))
    return {"agreement": round(float(agreement), 3), "matched": matched,
            "oursCount": len(ours), "theirCount": len(theirs)}
