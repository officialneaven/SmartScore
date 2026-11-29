"""Conservative F0 segmentation on the original audio clock.

No tempo quantization or same-pitch merging. A voiced run is evidence, not a
promise of a discrete musical note: short/unstable events remain reviewable.
"""
from __future__ import annotations

import numpy as np

from schemas import NoteEvent


def partition_pitch_evidence(notes: list[NoteEvent], sample_rate: int):
    """An isolated 1–3 frame F0 estimate is evidence, not a playable vocal note.

    Preserve every rejected event, including ID/pitch/source time. This is a
    conservative support gate, not a claim that short musical ornaments cannot
    exist. Four or more 10ms frames can remain short notes for listening review.
    User/MIDI notes are never subject to this automatic-analysis gate.
    """
    if sample_rate <= 0:
        raise ValueError('Invalid sample rate')
    active, evidence = [], []
    for note in notes:
        if (note.source in {'AI_DRAFT', 'STEM_ANALYSIS'}
                and note.endSample-note.startSample < round(.04*sample_rate)-1):
            candidate = note.model_copy(deep=True)
            candidate.needs_review = True
            candidate.reviewReasons = list(dict.fromkeys([
                *candidate.reviewReasons, 'INSUFFICIENT_PITCH_SUPPORT']))
            evidence.append(candidate)
        else:
            active.append(note)
    return active, evidence


def segment_notes(times, freq, conf, duration, sr_out) -> list[NoteEvent]:
    times, freq, conf = (np.asarray(value, dtype=float) for value in (times, freq, conf))
    if any(value.ndim != 1 for value in (times, freq, conf)) or not (len(times) == len(freq) == len(conf)):
        raise ValueError('Pitch time, frequency and confidence must be equal-length vectors')
    if not np.isfinite(duration) or duration < 0 or sr_out <= 0:
        raise ValueError('Invalid audio duration or sample rate')
    if not len(times):
        return []
    if not np.all(np.isfinite(times)) or np.any(np.diff(times) <= 0):
        raise ValueError('Pitch timestamps must be finite and strictly increasing')
    hop = float(np.median(np.diff(times))) if len(times) > 1 else .01
    voiced = (np.isfinite(freq) & np.isfinite(conf) & (freq >= 65) & (freq <= 1200)
              & (conf >= .08) & (times >= 0) & (times < duration))
    midi = 69 + 12 * np.log2(np.maximum(np.where(voiced, freq, 440), 1e-9) / 440)
    # A missing frame always ends a run. F0 alone cannot distinguish a tracker
    # dropout from a re-attack, so do not bridge either silently.
    edges = np.flatnonzero(np.diff(np.r_[False, voiced, False]))
    notes: list[NoteEvent] = []
    stable_frames = max(3, int(round(.12 / hop)))
    cycle_frames = max(stable_frames, int(round(.25 / hop)))
    short_frames = max(2, int(round(.04 / hop)))
    for run_start, run_end in zip(edges[::2], edges[1::2]):
        # Edge padding uses only this voiced island, never global pitch/silence.
        raw = midi[run_start:run_end]
        smooth = np.median(np.lib.stride_tricks.sliding_window_view(
            np.pad(raw, (1, 1), mode='edge'), 3), axis=1)
        cuts = [0]
        reference = float(np.median(smooth[:cycle_frames]))
        for i in range(1, len(smooth)):
            # A sharp, sustained step also keeps short repeated melodic notes.
            before, after = smooth[max(cuts[-1], i-short_frames):i], smooth[i:i+short_frames]
            step = (len(before) >= short_frames and len(after) >= short_frames
                    and abs(smooth[i] - smooth[i-1]) > .72
                    and np.ptp(before) < .35 and np.ptp(after) < .35)
            if not step and abs(smooth[i] - reference) <= .72:
                continue
            future = smooth[i:i + stable_frames]
            plateau = (len(future) >= stable_frames
                       and np.ptp(future) < .35
                       and abs(float(np.median(future)) - reference) > .72)
            long_future = smooth[i:i+cycle_frames]
            direction = np.sign(smooth[i] - reference)
            sustained = (len(long_future) >= cycle_frames
                         and np.quantile((long_future-reference)*direction, .2) > .72)
            if plateau or step or sustained:
                cuts.append(i)
                reference = float(np.median(smooth[i:i+cycle_frames]))
        cuts.append(len(raw))
        for left, right in zip(cuts, cuts[1:]):
            first, stop = run_start+left, run_start+right
            # Midpoints preserve the source frame clock, including irregular
            # frame intervals; adjacent events share exactly one boundary.
            start = (times[first-1]+times[first])/2 if first else times[first]-hop/2
            end = (times[stop-1]+times[stop])/2 if stop < len(times) else times[stop-1]+hop/2
            start_sample = max(0, round(start*sr_out))
            end_sample = min(round(duration*sr_out), round(end*sr_out))
            if end_sample <= start_sample:
                continue
            values = raw[left:right]
            center = float(np.median(values))
            pitch = int(round(center))
            reasons = []
            if (end_sample-start_sample)/sr_out < .07:
                reasons.append('SHORT_VOICED_EVENT')
            if np.ptp(values) > 1.4:
                reasons.append('UNSTABLE_PITCH_OR_SLIDE')
            if abs(center-pitch) > .35:
                reasons.append('PITCH_BETWEEN_SEMITONES')
            notes.append(NoteEvent(
                startSample=start_sample, endSample=end_sample, midi=pitch,
                pitchCents=round((center-pitch)*100, 1),
                confidence=float(np.clip(np.median(conf[first:stop]), 0, 1)),
                needs_review=bool(reasons), reviewReasons=reasons, source='AI_DRAFT',
            ))
    return notes
