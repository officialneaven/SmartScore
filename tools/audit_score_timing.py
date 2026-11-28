"""Read-only audio/sample/score timing evidence for one ScoreLocal session.

The report proposes places to listen. RMS and Whisper targets are evidence,
never permission to move the canonical MIDI or supplied lyrics automatically.
"""
from __future__ import annotations

from array import array
from bisect import bisect_right
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from refined_output import build_refined_output
from session_store import LocalSessionStore

from tools.audit_session import read_database_project


DECODE_RATE = 8000
ENERGY_WINDOW_SECONDS = 0.12


def _audio_samples(path: Path) -> array:
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
         "-ac", "1", "-ar", str(DECODE_RATE), "-f", "f32le", "pipe:1"],
        capture_output=True, check=True, timeout=180,
    )
    samples = array("f")
    samples.frombytes(result.stdout)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


def _rms_dbfs(samples: array, start_second: float, end_second: float) -> float:
    start = max(0, min(len(samples), round(start_second * DECODE_RATE)))
    end = max(start, min(len(samples), round(end_second * DECODE_RATE)))
    if end <= start:
        return -160.0
    power = math.fsum(value * value for value in samples[start:end]) / (end - start)
    return round(20 * math.log10(max(1e-8, math.sqrt(power))), 1)


def _source_audio(session_dir: Path) -> Path:
    manifest_path = (session_dir / LocalSessionStore.MANIFEST_DIR
                     / LocalSessionStore.MANIFEST_FILENAME)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    relative = manifest.get("inputs", {}).get("audio", {}).get("path")
    if not relative:
        raise ValueError("Session manifest has no audio input")
    audio = (session_dir / relative).resolve()
    if not audio.is_relative_to(session_dir.resolve()) or not audio.is_file():
        raise ValueError("Session audio path is missing or outside the session")
    return audio


def _bar_number(sample: int, starts: list[int], bars: list[dict]) -> int | None:
    if not bars:
        return None
    index = max(0, min(len(bars) - 1, bisect_right(starts, sample) - 1))
    return int(bars[index]["number"])


def audit_score_timing(session_dir: Path, *, decode_audio=_audio_samples) -> dict:
    """Return evidence without writing to the project, DB or audio source."""
    folder = Path(session_dir).resolve()
    project = json.loads((folder / LocalSessionStore.PROJECT_FILENAME).read_text(encoding="utf-8"))
    stored = read_database_project(folder / LocalSessionStore.DB_FILENAME,
                                   project.get("sessionId") or folder.name)
    if stored != project:
        raise ValueError("project.json and SQLite snapshot differ; choose one revision first")
    audio_path = _source_audio(folder)
    with audio_path.open("rb") as stream:
        audio_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    source = project.get("source") or {}
    if source.get("sha256") and source["sha256"] != audio_hash:
        raise ValueError("Audio hash differs from the project source")
    sample_rate = int(source.get("sampleRate") or 0)
    if sample_rate <= 0:
        raise ValueError("Project source sample rate is missing")
    offset = max(0, int(project.get("scoreAudioOffsetSamples") or 0))
    refined = build_refined_output(project)
    bars = refined.get("timeline", {}).get("bars") or []
    starts = [int(bar["startSample"]) for bar in bars]
    decoded = decode_audio(audio_path)
    audio_duration = len(decoded) / DECODE_RATE
    stored_duration = float(source.get("duration") or 0)
    if abs(audio_duration - stored_duration) > 0.1:
        raise ValueError("Decoded audio duration differs from project source by >100 ms")

    notes = []
    note_by_id = {}
    for note in sorted(project.get("notes") or [], key=lambda item: (item["startSample"], item["id"])):
        start = int(note["startSample"])
        end = int(note["endSample"])
        audio_time = (start + offset) / sample_rate
        item = {
            "noteId": str(note["id"]), "midi": int(note["midi"]),
            "startSample": start, "endSample": end,
            "audioStartSample": start + offset,
            "audioStartSeconds": round(audio_time, 6),
            "bar": _bar_number(start, starts, bars),
            "rmsBeforeDbfs": _rms_dbfs(decoded, audio_time - ENERGY_WINDOW_SECONDS, audio_time),
            "rmsAfterDbfs": _rms_dbfs(decoded, audio_time, audio_time + ENERGY_WINDOW_SECONDS),
        }
        notes.append(item)
        note_by_id[item["noteId"]] = item

    words = []
    for index, word in enumerate(refined.get("flows", {}).get("lyrics", {}).get("events") or []):
        linked = [note_by_id[str(note_id)] for note_id in word.get("attachedNoteIds") or []
                  if str(note_id) in note_by_id]
        target = word.get("targetSample")
        attack = min(linked, key=lambda item: item["startSample"]) if linked else None
        delta_ms = None if attack is None or target is None else round(
            (attack["startSample"] - int(target)) * 1000 / sample_rate, 1)
        words.append({
            "wordId": str(word.get("id") or ""), "ordinal": index,
            "text": str(word.get("text") or ""),
            "noteIds": [item["noteId"] for item in linked],
            "targetSample": None if target is None else int(target),
            "linkedAttackSample": attack["startSample"] if attack else None,
            "targetToNoteDeltaMs": delta_ms,
        })

    # This relative threshold only prioritizes listening. Hiss, breath, and
    # sustained vowels can invalidate a simple low-energy interpretation.
    reference_levels = sorted(_rms_dbfs(decoded, second, second + ENERGY_WINDOW_SECONDS)
                              for second in range(0, max(1, int(audio_duration))))
    p90 = reference_levels[min(len(reference_levels) - 1, int(len(reference_levels) * .9))]
    low_energy_threshold = max(-58.0, p90 - 35.0)
    queue = []
    for item in notes:
        if item["rmsAfterDbfs"] < low_energy_threshold:
            queue.append({"reason": "LOW_ENERGY_AT_MIDI_ATTACK", "noteId": item["noteId"],
                          "bar": item["bar"], "audioSeconds": item["audioStartSeconds"],
                          "evidenceDbfs": item["rmsAfterDbfs"]})
    for item in words:
        if item["targetToNoteDeltaMs"] is not None and abs(item["targetToNoteDeltaMs"]) >= 300:
            queue.append({"reason": "WORD_TARGET_DIFFERS_FROM_LINKED_ATTACK",
                          "wordId": item["wordId"], "text": item["text"],
                          "noteId": item["noteIds"][0] if item["noteIds"] else None,
                          "deltaMs": item["targetToNoteDeltaMs"]})
    for item in refined.get("validation", {}).get("sharedNoteWords") or []:
        queue.append({"reason": "MULTIPLE_WORDS_ON_ONE_ATTACK", "noteId": item["noteId"],
                      "words": item["words"]})
    return {
        "schema": "scorelocal.timing-audit/v1", "sessionId": folder.name,
        "projectRevision": project.get("revision"),
        "source": {"sha256": audio_hash, "sampleRate": sample_rate,
                   "durationSeconds": stored_duration, "scoreAudioOffsetSamples": offset},
        "score": {"durationSamples": refined["timeline"]["durationSamples"],
                  "barCount": len(bars),
                  "bars": [{"number": bar["number"], "startSample": bar["startSample"],
                            "endSample": bar["endSample"]} for bar in bars]},
        "energy": {"decodeRate": DECODE_RATE, "windowMs": round(ENERGY_WINDOW_SECONDS * 1000),
                   "referenceP90Dbfs": p90, "reviewThresholdDbfs": low_energy_threshold,
                   "meaning": "Review candidate only; not a vocal onset detector"},
        "notes": notes, "words": words, "reviewQueue": queue,
        "summary": {"noteCount": len(notes), "wordCount": len(words),
                    "reviewCandidateCount": len(queue),
                    "lowEnergyAttackCount": sum(item["reason"] == "LOW_ENERGY_AT_MIDI_ATTACK" for item in queue),
                    "wordTargetDeltaCount": sum(item["reason"] == "WORD_TARGET_DIFFERS_FROM_LINKED_ATTACK" for item in queue),
                    "sharedAttackWordCount": sum(item["reason"] == "MULTIPLE_WORDS_ON_ONE_ATTACK" for item in queue)},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("session_dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    encoded = json.dumps(audit_score_timing(args.session_dir), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        if args.output.suffix == ".gz":
            with args.output.open("wb") as stream:
                with gzip.GzipFile(filename="", mode="wb", fileobj=stream,
                                   compresslevel=9, mtime=0) as compressed:
                    compressed.write(encoded.encode("utf-8"))
        else:
            args.output.write_text(encoded, encoding="utf-8")
    else:
        print(encoded)


if __name__ == "__main__":
    main()
