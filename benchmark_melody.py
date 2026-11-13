"""
SmartScore V5.5 — melody benchmark harness (evidence, not a claim)
==================================================================

Runs the melody engine over fixtures with *known* ground truth and writes a
report next to the results. specs.md §9.2a asks for measured evidence and for
expressive deviation to be separated from errors; this script produces both:

    python benchmark_melody.py                  # bundled fixtures
    python benchmark_melody.py --audio x.wav --truth x.truth.txt
    python benchmark_melody.py --json out.json

Truth file format (one event per line, seconds):
    0.000 0.450 A3          # a note, scientific pitch name
    3.550 3.950 SLIDE       # a portamento; matched as an event kind, not pitch

Every metric in the report is computed from the audio by the same code path
the app uses (``pipeline_v55``), so the numbers describe the product, not a
notebook.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import audio_io  # noqa: E402
import melody_engine  # noqa: E402
import pipeline_v55  # noqa: E402

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FIXTURES = ROOT / "tests" / "fixtures"


def name_to_midi(name: str) -> int:
    """'A3' -> 57, 'C#4' -> 61."""
    name = name.strip()
    letter = name[0].upper()
    base = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[letter]
    rest = name[1:]
    alter = 0
    while rest and rest[0] in "#b":
        alter += 1 if rest[0] == "#" else -1
        rest = rest[1:]
    if not rest:
        raise ValueError(f"missing octave in {name!r}")
    octave = int(rest)
    return 12 * (octave + 1) + base + alter


def load_truth(path: Path) -> tuple[list[tuple[float, float, int | None]], list[int]]:
    """Return (notes, slide indices) from a truth file."""
    notes: list[tuple[float, float, int | None]] = []
    slides: list[int] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#")[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        start, end = float(parts[0]), float(parts[1])
        label = parts[2].upper()
        if label == "SLIDE":
            slides.append(len(notes))
            notes.append((start, end, None))
        else:
            notes.append((start, end, name_to_midi(label)))
    return notes, slides


def run_case(wav: Path, truth_path: Path, lyrics: str = "") -> dict:
    notes_truth, slide_idx = load_truth(truth_path)
    res = pipeline_v55.run_audio_pipeline(
        wav,
        pipeline_v55.PipelineOptions(lyrics=lyrics, use_sheetsage=False,
                                     use_whisper=False),
    )
    pitched = [n for n in res.response.notes if not n.isRest]
    pred_notes = [(e.start_sec, e.end_sec, e.midi) for e in res.melody.events
                  if e.kind == "note"]
    pred_slides = [e for e in res.melody.events if e.kind == "slide"]

    truth_pitched = [(a, b, m) for (a, b, m) in notes_truth if m is not None]
    # Score note metrics on note events only: a slide is judged by slide
    # recall below, not as a wrong pitch.
    note_only = melody_engine.MelodyResult(
        events=[e for e in res.melody.events if e.kind == "note"],
        backend=res.melody.backend)
    metrics = melody_engine.benchmark_melody(truth_pitched, note_only)

    # Slide recall: does a truth slide overlap a predicted slide?
    slide_hits = 0
    for i in slide_idx:
        a, b, _ = notes_truth[i]
        if any(e.start_sec < b and e.end_sec > a for e in pred_slides):
            slide_hits += 1
    metrics["slideTruth"] = len(slide_idx)
    metrics["slideRecall"] = round(slide_hits / len(slide_idx), 4) if slide_idx else None
    metrics["restTruth"] = None
    metrics["restCount"] = len([n for n in res.response.notes if n.isRest])
    metrics["tierCounts"] = res.response.melody.tier_counts if res.response.melody else {}
    metrics["vibratoCents"] = [round(e.vibrato_cents, 1) for e in res.melody.events
                               if e.vibrato_cents > 0]
    metrics["slideFromTo"] = [[round(e.slide_from_midi or 0, 2), round(e.slide_to_midi or 0, 2)]
                              for e in pred_slides]
    metrics["noteCount"] = len(pitched)
    metrics["backend"] = res.response.melody.pitchBackend if res.response.melody else ""
    metrics["bpm"] = res.response.pipeline.bpm
    return metrics


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--audio", type=Path, help="audio file (default: bundled fixture)")
    ap.add_argument("--truth", type=Path, help="ground-truth file")
    ap.add_argument("--lyrics", default="", help="lyrics to align (optional)")
    ap.add_argument("--json", type=Path, help="write the metrics here")
    args = ap.parse_args(argv)

    wav = args.audio or (FIXTURES / "vocal-phrase-v55.wav")
    truth = args.truth or (FIXTURES / "vocal-phrase-v55.truth.txt")
    if not wav.exists() or not truth.exists():
        raise SystemExit(f"missing fixture: {wav} / {truth}")

    m = run_case(wav, truth, args.lyrics)
    report = {"audio": wav.name, "truth": truth.name, "metrics": m}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.json:
        args.json.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
