"""Create a read-only listening packet; acoustic candidates are NOT gold labels.

Requires the normal NumPy/SciPy dependencies and optional matplotlib for plots.
Example: python tools/review_score_acoustics.py sessions/ID --output local_data/review/ID
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import wave

import numpy as np
from scipy.signal import find_peaks

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.audit_score_timing import DECODE_RATE, _audio_samples, audit_score_timing

HOP = 80  # 10 ms at the audit decoder's 8 kHz; all reported times are frame centers.
FRAME = 320  # 40 ms for periodicity; energy uses the central 20 ms.
MIN_PERIODICITY = .8


def acoustic_frames(samples, start_second: float, end_second: float,
                    energy_threshold: float) -> list[dict]:
    """Energy, spectral flux and normalized-autocorrelation pitch candidates.

    Periodicity is a correlation score, not calibrated voice confidence. A pure
    instrument tone can pass it; weak frames never receive a pitch. No padding
    is used at EOF, so short windows simply have no complete frames.
    """
    signal = np.asarray(samples, dtype=np.float64)
    if not (np.isfinite(start_second) and np.isfinite(end_second)
            and 0 <= start_second < end_second <= len(signal) / DECODE_RATE + 1e-9
            and np.isfinite(energy_threshold)):
        raise ValueError("Invalid acoustic window or energy threshold")
    if not np.all(np.isfinite(signal)):
        raise ValueError("Non-finite audio samples")
    first = max(FRAME // 2, int(np.ceil(start_second * DECODE_RATE / HOP)) * HOP)
    stop = min(len(signal) - FRAME // 2 + 1, int(np.ceil(end_second * DECODE_RATE)))
    previous = None
    rows = []
    for center in range(first, stop, HOP):
        frame = signal[center - FRAME // 2:center + FRAME // 2]
        energy_frame = frame[FRAME // 4:3 * FRAME // 4]
        rms = float(20 * np.log10(max(1e-8, np.sqrt(np.mean(energy_frame ** 2)))))
        centered = frame - frame.mean()
        spectrum = np.abs(np.fft.rfft(centered * np.hanning(FRAME))) / FRAME
        flux = None if previous is None else float(np.maximum(0, spectrum - previous).sum())
        previous = spectrum
        pitch = None
        periodicity = 0.0
        if rms >= energy_threshold:
            # Normalize each lag by both overlapping windows' energy. Select
            # the first strong local peak to avoid favoring octave subharmonics.
            lags = np.arange(int(np.ceil(DECODE_RATE / 1000)), int(DECODE_RATE / 70) + 1)
            correlations = np.array([
                np.dot(centered[:-lag], centered[lag:]) /
                max(1e-16, np.linalg.norm(centered[:-lag]) * np.linalg.norm(centered[lag:]))
                for lag in lags
            ])
            peaks, _ = find_peaks(correlations)
            eligible = [i for i in peaks if correlations[i] >= MIN_PERIODICITY]
            if eligible:
                peak = eligible[0]
                periodicity = float(correlations[peak])
                left, value, right = correlations[peak - 1:peak + 2]
                denominator = left - 2 * value + right
                shift = 0.0 if abs(denominator) < 1e-12 else .5 * (left - right) / denominator
                pitch = float(DECODE_RATE / (lags[peak] + np.clip(shift, -.5, .5)))
            elif correlations.size:
                periodicity = float(max(0, correlations.max()))
        rows.append({"audioSeconds": round(center / DECODE_RATE, 6),
                     "rmsDbfs": round(rms, 2),
                     "spectralFlux": None if flux is None else round(flux, 8),
                     "pitchCandidateHz": None if pitch is None else round(pitch, 2),
                     "periodicity": round(periodicity, 4)})
    return rows


def choose_review_notes(audit: dict, count: int = 20) -> list[dict]:
    """Keep all flagged notes, then named regressions and temporal coverage."""
    notes = audit["notes"]
    reasons = {}
    for item in audit["reviewQueue"]:
        reasons.setdefault(item["noteId"], []).append(item["reason"])
    selected = {note["noteId"]: note for note in notes if note["noteId"] in reasons}
    # Existing lyrics regression cases, when those words exist in this session.
    for word in audit["words"]:
        if word["text"].casefold() in {"nguôi", "tim"}:
            for note in notes:
                if note["noteId"] in word["noteIds"]:
                    selected[note["noteId"]] = note
                    reasons.setdefault(note["noteId"], []).append("LYRIC_REGRESSION")
    if notes:
        for note in (notes[0], notes[-1]):
            selected[note["noteId"]] = note
            reasons.setdefault(note["noteId"], []).append("FIRST_OR_LAST_ATTACK")
        # Widest uncovered time interval first, including long-gap boundaries.
        while len(selected) < min(count, len(notes)):
            remaining = [n for n in notes if n["noteId"] not in selected]
            note = max(remaining, key=lambda n: min(abs(n["audioStartSeconds"] - s["audioStartSeconds"])
                                                     for s in selected.values()))
            selected[note["noteId"]] = note
            reasons[note["noteId"]] = ["TEMPORAL_COVERAGE"]
    return [dict(note, reviewReasons=sorted(set(reasons[note["noteId"]])))
            for note in sorted(selected.values(), key=lambda n: (n["audioStartSample"], n["noteId"]))]


def build_packet(session_dir: Path, count: int = 20) -> tuple[dict, np.ndarray]:
    decoded = None

    def decode_verified(path):
        nonlocal decoded
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        decoded = _audio_samples(path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != before:
            raise ValueError("Audio changed during decoding")
        return decoded

    audit = audit_score_timing(session_dir, decode_audio=decode_verified)
    audio = np.asarray(decoded, dtype=np.float64)
    threshold = audit["energy"]["reviewThresholdDbfs"]
    entries = []
    for ordinal, note in enumerate(choose_review_notes(audit, count), 1):
        start = max(0.0, note["audioStartSeconds"] - 1.2)
        end = min(len(audio) / DECODE_RATE, note["audioStartSeconds"] + 1.8)
        frames = acoustic_frames(audio, start, end, threshold)
        attack = note["audioStartSeconds"]
        attack_frames = [f for f in frames if attack <= f["audioSeconds"] < attack + .12]
        periodic = [f for f in attack_frames if f["pitchCandidateHz"] is not None]
        # Flux peaks are merely candidates. Never designate the nearest one as
        # a confirmed onset, particularly across legato, breath, or silence.
        flux = np.array([f["spectralFlux"] or 0 for f in frames])
        peaks, _ = find_peaks(flux, distance=5, prominence=max(1e-6, float(np.median(flux)) * 3))
        onsets = [{"audioSample": round(frames[i]["audioSeconds"] * audit["source"]["sampleRate"]),
                   "audioSeconds": frames[i]["audioSeconds"],
                   "deltaFromMidiMs": round((frames[i]["audioSeconds"] - attack) * 1000, 1)}
                  for i in peaks if frames[i]["rmsDbfs"] >= threshold]
        expected_hz = 440 * 2 ** ((note["midi"] - 69) / 12)
        cents = [1200 * np.log2(f["pitchCandidateHz"] / expected_hz) for f in periodic]
        entries.append({
            "evidenceId": f"{audit['sessionId']}:r{audit['projectRevision']}:{note['noteId']}",
            "ordinal": ordinal, "note": note,
            "words": [w for w in audit["words"] if note["noteId"] in w["noteIds"]],
            "windowStartSeconds": start, "windowEndSeconds": end,
            "frames": frames, "spectralOnsetCandidates": onsets,
            "attackSummary": {"frameCount": len(attack_frames), "periodicFrameCount": len(periodic),
                              "medianPitchDeltaCents": None if not cents else round(float(np.median(cents)), 1),
                              "maxRmsDbfs": max((f["rmsDbfs"] for f in attack_frames), default=None)},
            "humanReview": {"status": "PENDING", "reviewer": None, "audioOnsetSample": None,
                            "uncertaintyMs": None, "decision": None, "comment": None},
            "plot": f"{ordinal:02d}.png", "audio": f"{ordinal:02d}.wav",
        })
    if audit_score_timing(session_dir, decode_audio=lambda _: decoded) != audit:
        raise ValueError("Session changed during acoustic analysis; regenerate from one revision")
    return {"schema": "scorelocal.acoustic-review/v1", "sessionId": audit["sessionId"],
            "projectRevision": audit["projectRevision"], "source": audit["source"],
            "analysis": {"decodeRate": DECODE_RATE, "hopMs": 10, "energyWindowMs": 20,
                         "pitchWindowMs": 40, "energyThresholdDbfs": threshold,
                         "minimumPeriodicity": MIN_PERIODICITY, "pitchRangeHz": [70, 1000],
                         "method": "normalized-autocorrelation-first-peak/v1",
                         "toolSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                         "limits": "Candidates only; periodicity is not voice probability. Octave errors, instruments, legato and breath require listening. No automatic edits. WAV is mono 8 kHz, original gain."},
            "reviewCount": len(entries), "humanReviewedCount": 0, "entries": entries}, audio


def render_plot(path: Path, audio: np.ndarray, packet: dict, entry: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    start, end = entry["windowStartSeconds"], entry["windowEndSeconds"]
    frames = entry["frames"]
    times = [f["audioSeconds"] for f in frames]
    fig, axes = plt.subplots(3, 1, figsize=(12, 7), sharex=True, layout="constrained")
    axes[0].plot(times, [f["rmsDbfs"] for f in frames], color="#187774", label="RMS (20 ms)")
    axes[0].axhline(packet["analysis"]["energyThresholdDbfs"], color="#888888", ls=":", label="Review threshold")
    axes[0].set(ylabel="dBFS", ylim=(-165, 0))
    axes[0].legend(loc="upper right", fontsize=8)
    clip = audio[round(start * DECODE_RATE):round(end * DECODE_RATE)]
    if len(clip) >= FRAME:
        windows = np.lib.stride_tricks.sliding_window_view(clip, FRAME)[::HOP]
        spectrum = np.abs(np.fft.rfft(windows * np.hanning(FRAME), axis=1)) / FRAME
        db = 20 * np.log10(np.maximum(spectrum, 1e-8))
        first_center = (round(start * DECODE_RATE) + FRAME / 2) / DECODE_RATE
        last_center = first_center + (len(windows) - 1) * HOP / DECODE_RATE
        axes[1].imshow(db.T, origin="lower", aspect="auto", cmap="magma", vmin=-110, vmax=-25,
                       extent=(first_center - HOP / DECODE_RATE / 2,
                               last_center + HOP / DECODE_RATE / 2,
                               -DECODE_RATE / FRAME / 2,
                               DECODE_RATE / 2 + DECODE_RATE / FRAME / 2))
    axes[1].set(ylabel="Spectrum (Hz)", ylim=(70, 1800))
    pitches = [(f["audioSeconds"], 69 + 12 * np.log2(f["pitchCandidateHz"] / 440))
               for f in frames if f["pitchCandidateHz"] is not None]
    if pitches:
        axes[2].scatter(*zip(*pitches), s=7, color="#187774", label="Pitch candidate")
    note = entry["note"]
    attack = note["audioStartSample"] / packet["source"]["sampleRate"]
    finish = attack + (note["endSample"] - note["startSample"]) / packet["source"]["sampleRate"]
    axes[2].plot([attack, min(end, finish)], [note["midi"]] * 2, color="#e06e24", lw=3, label="MIDI note")
    for axis in axes:
        axis.axvline(attack, color="#e06e24", lw=1)
        axis.set_xlim(start, end)
        axis.grid(alpha=.12)
    for onset in entry["spectralOnsetCandidates"]:
        axes[2].axvline(onset["audioSeconds"], color="#777777", alpha=.25, lw=.7)
    axes[2].set(ylabel="MIDI pitch", xlabel="Source audio time (s)")
    axes[2].legend(loc="upper right", fontsize=8)
    words = " / ".join(w["text"] for w in entry["words"]) or "no lyrics"
    fig.suptitle(f"Review {entry['ordinal']:02d} | r{packet['projectRevision']} | {attack:.3f} s | {words}\n"
                 "Acoustic candidates only - human review PENDING", fontsize=12)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def check_output(session_dir: Path, output: Path) -> None:
    # No generated file may enter any real session, including a sibling session.
    session = session_dir.resolve()
    destination = output.resolve()
    if destination.is_relative_to(session.parent):
        raise ValueError("Review output must be outside the sessions directory")
    if destination.exists():
        raise ValueError("Review output already exists; choose a new directory to preserve labels")


def write_packet(session_dir: Path, output: Path, count: int = 20) -> dict:
    check_output(session_dir, output)
    packet, audio = build_packet(session_dir, count)
    output.mkdir(parents=True, exist_ok=False)
    for entry in packet["entries"]:
        render_plot(output / entry["plot"], audio, packet, entry)
        clip = audio[round(entry["windowStartSeconds"] * DECODE_RATE):round(entry["windowEndSeconds"] * DECODE_RATE)]
        pcm = np.round(np.clip(clip, -1, 1 - 1 / 32768) * 32768).astype("<i2")
        with wave.open(str(output / entry["audio"]), "wb") as stream:
            stream.setparams((1, 2, DECODE_RATE, 0, "NONE", "not compressed"))
            stream.writeframes(pcm.tobytes())
    encoded = json.dumps(packet, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
    (output / "review.json.gz").write_bytes(gzip.compress(encoded, mtime=0))
    # Separate, editable labels retain source/revision and never modify evidence.
    labels = {"schema": "scorelocal.human-timing-labels/v1", "sessionId": packet["sessionId"],
              "projectRevision": packet["projectRevision"], "source": packet["source"],
              "labels": [{"evidenceId": e["evidenceId"], **e["humanReview"]} for e in packet["entries"]]}
    (output / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Acoustic listening packet", "", f"Session: {packet['sessionId']} / revision {packet['projectRevision']}",
             f"Source SHA-256: {packet['source']['sha256']}", "", packet["analysis"]["limits"], "",
             "All labels are PENDING. Enter listener identity, source-audio onset sample, uncertainty and decision in labels.json.",
             "Do not treat a missing pitch candidate as proof of missing vocals. No source session was edited.", "",
             "| # | Audio attack (s) | MIDI | Reasons | Plot | Listen |", "|---|---|---|---|---|---|"]
    for e in packet["entries"]:
        n = e["note"]
        lines.append(f"| {e['ordinal']} | {n['audioStartSeconds']:.3f} | {n['midi']} | {', '.join(n['reviewReasons'])} | [plot]({e['plot']}) | [audio]({e['audio']}) |")
    (output / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return packet


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session_dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--count", type=int, default=20, help="Minimum review count; flagged notes are never dropped")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    packet = write_packet(args.session_dir, args.output, args.count)
    print(json.dumps({"sessionId": packet["sessionId"], "reviewCount": packet["reviewCount"],
                      "humanReviewedCount": 0, "output": str(args.output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
