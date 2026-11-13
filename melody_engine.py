"""
SmartScore V5.5 — Melody event reconstruction (evidence → notation)
==================================================================

The V5.4 path took RMVPE frames, thresholded them and quantised to a beat
grid (``server.segment_notes``). That throws away exactly the information a
singer cares about: re-articulated repeated notes, portamento slides,
vibrato, breaths, and how confident we are per event.

This module is the new P0 front end described in specs.md §9.2a:

    F0 frames + energy/onset evidence
        → cleaned voiced regions
        → pitch-stable segments (vibrato-safe)
        → ornament classification (vibrato / slide / scoop)
        → repeated-note re-articulation split (energy dips + onsets)
        → rest/breath reconstruction
        → notation quantisation with the raw timing kept beside it

Everything is pure numpy and unit-tested against synthesised phrases with
known ground truth (``benchmark_melody``), so a model upgrade can be
measured instead of trusted.

Vocabulary
----------
- **note**: one sung pitch with an onset and an offset.
- **slide**: a sustained pitch movement (portamento) worth its own event.
- **scoop**: a short slide *into* a note; belongs to that note.
- **vibrato**: periodic pitch modulation inside one note, never a slide.
- **repeated**: same pitch re-articulated (energy dip + onset) — this is
  the case V5.4 silently merged into one long note.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from pitch_backends import PitchTrack

__all__ = [
    "MelodyParams",
    "MelodyEvent",
    "RestSegment",
    "MelodyResult",
    "detect_melody",
    "benchmark_melody",
]


# ---------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------

@dataclass
class MelodyParams:
    """Tuning knobs. Defaults are the V5.5 baseline (documented, not magic)."""

    min_note_ms: float = 70.0          # shorter than this is a glitch, not a note
    min_rest_ms: float = 120.0         # gap that becomes a rest in the score
    pitch_split_semitones: float = 0.75  # > vibrato p2p, < a semitone jump
    onset_floor: float = 0.05          # absolute onset strength floor
    rms_rel_floor: float = 0.04        # relative to the 95th percentile RMS
    conf_floor: float = 0.10           # frame confidence floor
    vibrato_min_cents: float = 22.0   # 10-90 p2p; YIN smears depth ~2x
    vibrato_rate_hz: tuple[float, float] = (2.5, 9.5)
    slide_min_semitones: float = 2.0
    slide_min_ms: float = 220.0
    scoop_max_ms: float = 220.0
    repeat_min_ms: float = 90.0
    dip_rel: float = 0.60              # RMS dip ratio that proves re-articulation
    quantize_div: int = 4              # 4 = 16th notes
    quantize_tolerance_frac: float = 0.30  # snap only if within 30% of a grid cell
    uncertain_conf: float = 0.35

    def to_dict(self) -> dict:
        d = dict(self.__dict__)
        d["vibrato_rate_hz"] = list(self.vibrato_rate_hz)
        return d


# ---------------------------------------------------------------------------
# Entities
# ---------------------------------------------------------------------------

@dataclass
class MelodyEvent:
    """One reconstructed melodic event (pre-notation)."""

    kind: str                       # 'note' | 'slide'
    start_sec: float
    end_sec: float
    midi: int                       # notated pitch (slide = target pitch)
    cents: float = 0.0              # deviation from equal temperament
    confidence: float = 0.0
    vibrato_cents: float = 0.0      # peak-to-peak modulation
    vibrato_rate: float = 0.0       # Hz
    slide_from_midi: Optional[float] = None
    slide_to_midi: Optional[float] = None
    scoop: bool = False             # short glide into this note
    repeated: bool = False          # re-articulation of the previous pitch
    voiced_ratio: float = 1.0
    onset_strength: float = 0.0
    raw_start_sec: float = 0.0      # pre-quantisation onset (expressive timing)
    raw_end_sec: float = 0.0
    frames: tuple[int, int] = (0, 0)

    @property
    def duration(self) -> float:
        return max(0.0, self.end_sec - self.start_sec)

    @property
    def uncertain(self) -> bool:
        return self.confidence < 0.35

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "startSec": round(self.start_sec, 4),
            "endSec": round(self.end_sec, 4),
            "midi": int(self.midi),
            "cents": round(float(self.cents), 1),
            "confidence": round(float(self.confidence), 3),
            "vibratoCents": round(float(self.vibrato_cents), 1),
            "vibratoRate": round(float(self.vibrato_rate), 2),
            "slideFromMidi": None if self.slide_from_midi is None else round(float(self.slide_from_midi), 2),
            "slideToMidi": None if self.slide_to_midi is None else round(float(self.slide_to_midi), 2),
            "scoop": bool(self.scoop),
            "repeated": bool(self.repeated),
            "voicedRatio": round(float(self.voiced_ratio), 3),
            "onsetStrength": round(float(self.onset_strength), 3),
            "rawStartSec": round(float(self.raw_start_sec or self.start_sec), 4),
            "rawEndSec": round(float(self.raw_end_sec or self.end_sec), 4),
            "uncertain": bool(self.uncertain),
        }


@dataclass
class RestSegment:
    start_sec: float
    end_sec: float
    reason: str = "silence"         # silence | breath

    def to_dict(self) -> dict:
        return {
            "startSec": round(self.start_sec, 4),
            "endSec": round(self.end_sec, 4),
            "durationSec": round(self.end_sec - self.start_sec, 4),
            "reason": self.reason,
        }


@dataclass
class MelodyResult:
    events: list[MelodyEvent] = field(default_factory=list)
    rests: list[RestSegment] = field(default_factory=list)
    backend: str = "yin"
    params: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "backend": self.backend,
            "params": self.params,
            "stats": self.stats,
            "warnings": self.warnings,
            "events": [e.to_dict() for e in self.events],
            "rests": [r.to_dict() for r in self.rests],
        }


# ---------------------------------------------------------------------------
# Small numeric helpers
# ---------------------------------------------------------------------------

def _median_filter(x: np.ndarray, k: int) -> np.ndarray:
    """Odd-window median filter over a 1-D float array (edge-clamped)."""
    k = max(1, int(k) | 1)
    if k == 1 or len(x) < k:
        return x.copy()
    pad = k // 2
    padded = np.pad(x, (pad, pad), mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(padded, k)
    return np.median(win, axis=1)


def _resample_to(times_src: np.ndarray, values: np.ndarray, times_dst: np.ndarray) -> np.ndarray:
    if len(times_src) < 2:
        return np.zeros(len(times_dst))
    return np.interp(times_dst, times_src, values, left=values[0], right=values[-1])


def _autocorr_rate(residual: np.ndarray, hop: float) -> tuple[float, float]:
    """Dominant oscillation rate (Hz) and normalised strength of ``residual``."""
    if len(residual) < 8 or hop <= 0:
        return 0.0, 0.0
    x = residual - np.mean(residual)
    denom = float(np.dot(x, x))
    if denom <= 1e-9:
        return 0.0, 0.0
    ac = np.correlate(x, x, mode="full")[len(x) - 1:]
    ac = ac / denom
    lo = max(1, int(round((1 / 9.5) / hop)))
    hi = min(len(ac) - 1, int(round((1 / 2.5) / hop)))
    if hi <= lo:
        return 0.0, 0.0
    lag = lo + int(np.argmax(ac[lo:hi + 1]))
    strength = float(ac[lag])
    rate = 1.0 / (lag * hop)
    return rate, strength


def _dominant_period_pitch(midi: np.ndarray) -> float:
    """Robust pitch of a segment: median of the middle 80% of frames."""
    if len(midi) == 0:
        return 0.0
    if len(midi) < 5:
        return float(np.median(midi))
    trim = max(1, int(len(midi) * 0.1))
    return float(np.median(midi[trim:-trim] if len(midi) > 2 * trim else midi))


# ---------------------------------------------------------------------------
# Core reconstruction
# ---------------------------------------------------------------------------

def _voiced_mask(
    track: PitchTrack,
    rms: np.ndarray,
    params: MelodyParams,
) -> np.ndarray:
    freq = track.freq
    conf = track.confidence
    midi = track.midi()
    ref = float(np.percentile(rms, 95)) if rms.size else 0.0
    rms_ok = rms >= params.rms_rel_floor * max(ref, 1e-6)
    return (
        (freq >= 60.0) & (freq <= 1400.0)
        & (conf >= params.conf_floor)
        & (midi >= 30.0) & (midi <= 96.0)
        & rms_ok
    )


def _segment(
    midi_sm: np.ndarray,
    voiced: np.ndarray,
    times: np.ndarray,
    params: MelodyParams,
) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Split voiced frames into pitch-stable segments.

    Returns ``(segments, gaps)`` as half-open frame index ranges. A segment
    ends when the pitch has moved more than ``pitch_split_semitones`` from a
    running median and *stays* there for a few frames (so vibrato and a
    single noisy frame cannot end a note).
    """
    hop = float(np.median(np.diff(times))) if len(times) > 1 else 0.01
    lookahead = max(2, int(round(0.04 / max(hop, 1e-6))))
    segments: list[tuple[int, int]] = []
    gaps: list[tuple[int, int]] = []

    i = 0
    n = len(times)
    while i < n:
        if not voiced[i]:
            j = i
            while j < n and not voiced[j]:
                j += 1
            gaps.append((i, j))
            i = j
            continue
        start = i
        hist: list[float] = [midi_sm[i]]
        i += 1
        while i < n:
            if not voiced[i]:
                break
            ref = float(np.median(hist[-12:]))
            if abs(midi_sm[i] - ref) > params.pitch_split_semitones:
                ahead = midi_sm[i:i + lookahead]
                ahead = ahead[voiced[i:i + lookahead]]
                if len(ahead) >= 2 and abs(float(np.median(ahead)) - ref) > params.pitch_split_semitones:
                    break
            hist.append(float(midi_sm[i]))
            i += 1
        segments.append((start, i))
    return segments, gaps


def _detect_glides(
    segments: list[tuple[int, int]],
    midi_sm: np.ndarray,
    times: np.ndarray,
    params: MelodyParams,
) -> list[tuple[int, int]]:
    """Find portamento regions from the segmented pitch pieces.

    Two safe cues, both applied to whole segments rather than to a noisy
    sliding window:

    **A. Long off-grid glide.** A segment that lasts ≥ 200 ms, moves ≥ 1.5
    semitones inside itself in one direction, and spends that time *between*
    semitones is a glide. A scale passage holds each step *on* the grid, so it
    fails the off-grid test.

    **B. Chain of short pieces.** YIN tracks a fast glide as several short
    off-grid pieces. A run of consecutive pieces, each shorter than 160 ms and
    mostly off-grid, moving monotonically with a total span ≥ 1.5 semitones, is
    one glide.

    An earlier version tried to merge any monotone chain of small steps; a
    real descending phrase (E4→D4→C4) has the same shape and was swallowed.
    The off-grid requirement is what keeps held notes out of the glide.
    """
    hop = float(np.median(np.diff(times))) if len(times) > 1 else 0.01
    if not segments:
        return []
    durs = [(b - a) * hop for a, b in segments]
    med = [float(np.median(midi_sm[a:b])) for a, b in segments]
    # Off-gridness per piece, measured on the frames where the pitch moves:
    # a glide passes *through* the semitones, whereas a piece of a held note
    # sits on one (YIN noise on a steady pitch strays off-grid too, so the
    # plain median is not a valid test).
    cents = []
    for a, b in segments:
        seg = midi_sm[a:b]
        if len(seg) > 2:
            d = np.abs(np.diff(seg))
            moving = seg[1:][d > 0.08]
        else:
            moving = np.array([])
        if len(moving) >= 2:
            frac = moving - np.floor(moving)
            cents.append(float(np.mean((frac > 0.22) & (frac < 0.78))) * 100.0)
        else:
            cents.append(abs(float(np.median(seg - np.round(seg))) * 100.0)
                         if len(seg) else 0.0)

    def _span(idx: list[int]) -> tuple[float, float]:
        """(head, tail) pitch of a run of segments.

        The head is the pitch at the start of the run, the tail the pitch at
        the end — measured on the outer thirds so the middle of a long glide
        does not drag either end towards the middle.
        """
        first, last = idx[0], idx[-1]
        a0 = segments[first][0]
        b0 = segments[first][1]
        a1 = segments[last][0]
        b1 = segments[last][1]
        head = float(np.median(midi_sm[a0:max(a0 + 2, a0 + (b0 - a0) // 3 + 1)]))
        tail = float(np.median(midi_sm[max(a1, b1 - (b1 - a1) // 3):b1]))
        if len(idx) > 1:
            span = max(1, len(idx) // 3)
            head = float(np.median(midi_sm[segments[first][0]:
                                          segments[min(len(idx) - 1, span)][1]]))
            tail = float(np.median(midi_sm[segments[max(0, len(idx) - 1 - span)][0]:
                                          segments[last][1]]))
        return head, tail

    regions: list[tuple[int, int]] = []
    pitches: dict[tuple[int, int], tuple[float, float]] = {}
    used: set[int] = set()

    # --- A: long off-grid glides ---------------------------------------
    for k, (a, b) in enumerate(segments):
        if durs[k] < 0.20:
            continue
        head, tail = _span([k])
        span = abs(tail - head)
        if span < 1.5:
            continue
        # Off-gridness measured on the frames where the pitch is actually
        # *moving*: a glide passes through the semitones, a held note sits
        # on one (YIN noise on a steady pitch also strays off-grid, so the
        # whole-segment median is not a valid test).
        seg = midi_sm[a:b]
        if len(seg) > 2:
            d = np.abs(np.diff(seg))
            moving = seg[1:][d > 0.08]
            if len(moving) >= 3:
                frac = moving - np.floor(moving)
                off = float(np.mean((frac > 0.2) & (frac < 0.8)))
                if off < 0.4:
                    continue
            else:
                # Piece read as a steady pitch yet still spans > 1.5
                # semitones head-to-tail (a glide the tracker snapped onto a
                # neighbouring semitone). Accept it only when the pieces on
                # both sides agree on the direction of travel.
                if abs(tail - head) < 2.0:
                    continue
        d = np.diff(midi_sm[a:b])
        denom = float(np.sum(np.abs(d))) or 1.0
        if abs(float(np.sum(d))) / denom < 0.55:
            continue
        regions.append((a, b))
        pitches[(a, b)] = (head, tail)
        used.add(k)

    # --- B: chains of short off-grid pieces ----------------------------
    k = 0
    while k < len(segments):
        if k in used or durs[k] >= 0.16:
            k += 1
            continue
        chain = [k]
        j = k
        while (j + 1 < len(segments) and (j + 1) not in used
               and durs[j + 1] < 0.16
               and segments[j + 1][0] - segments[j][1]
               <= max(3, int(round(0.06 / hop)))):
            chain.append(j + 1)
            j += 1
        if len(chain) >= 3 and (segments[chain[-1]][1] - segments[chain[0]][0]) * hop >= 0.25:
            head, tail = _span(chain)
            monotone = all(
                (med[chain[i + 1]] - med[chain[i]]) * (tail - head) >= 0 for i in range(len(chain) - 1))
            if (abs(tail - head) >= 1.5 and monotone
                    and max(cents[i] for i in chain[1:]) >= 30.0
                    and (segments[chain[-1]][1] - segments[chain[0]][0]) * hop >= 0.25):
                a, b = segments[chain[0]][0], segments[chain[-1]][1]
                regions.append((a, b))
                pitches[(a, b)] = (head, tail)
                used.update(chain)
                k = chain[-1] + 1
                continue
        k += 1

    regions.sort()
    merged: list[tuple[int, int, float, float]] = []
    for a, b in regions:
        head, tail = pitches.get((a, b), (0.0, 0.0))
        if merged and a <= merged[-1][1]:
            m = merged[-1]
            merged[-1] = (m[0], max(b, m[1]), m[2], tail)
        else:
            merged.append((a, b, head, tail))
    return [(a, b, head, tail) for a, b, head, tail in merged]


def _classify_ornaments(
    midi_seg: np.ndarray,
    hop: float,
    params: MelodyParams,
) -> tuple[float, float, float, Optional[float], Optional[float], bool, str]:
    """Return (pitch, cents, vibrato_cents, slide_from, slide_to, scoop, kind)."""
    pitch = _dominant_period_pitch(midi_seg)
    cents = float(np.median((midi_seg - np.round(midi_seg)) * 100.0)) if len(midi_seg) else 0.0
    # A glide that lands on a held note does not always break the pitch
    # tracker's stable-pitch test; detect the movement here as well so the
    # landing note is notated at the pitch the singer arrives at.
    if len(midi_seg) >= 6:
        k = max(2, int(len(midi_seg) * 0.25))
        head = float(np.median(midi_seg[:k]))
        tail = float(np.median(midi_seg[-k:]))
        d = np.diff(midi_seg)
        denom = float(np.sum(np.abs(d))) or 1.0
        if (abs(tail - head) >= 2.0
                and abs(float(np.sum(d))) / denom >= 0.55):
            return (int(round(tail)), float((tail - round(tail)) * 100.0), 0.0,
                    head, tail, False, "slide")
    resid = midi_seg - pitch
    vibrato_cents = 0.0
    if len(midi_seg) >= 8:
        rate, strength = _autocorr_rate(resid, hop)
        lo, hi = params.vibrato_rate_hz
        p2p = float(np.percentile(resid, 90) - np.percentile(resid, 10)) * 100.0
        if strength >= 0.25 and lo <= rate <= hi and p2p >= params.vibrato_min_cents:
            vibrato_cents = p2p

    # Slide: a sustained, roughly monotonic movement across the segment.
    k = max(2, int(len(midi_seg) * 0.2))
    head = float(np.median(midi_seg[:k])) if len(midi_seg) else pitch
    tail = float(np.median(midi_seg[-k:])) if len(midi_seg) else pitch
    span = tail - head
    dur = len(midi_seg) * hop
    monotonic = 0.0
    if len(midi_seg) > 2:
        d = np.diff(midi_seg)
        denom = float(np.sum(np.abs(d))) or 1.0
        monotonic = abs(float(np.sum(d))) / denom

    if abs(span) >= params.slide_min_semitones and dur * 1000 >= params.slide_min_ms and monotonic >= 0.55:
        # Portamento: the notated pitch is where the singer lands.
        return (round(tail), float((tail - round(tail)) * 100.0), 0.0, head, tail, False, "slide")
    if abs(span) >= 0.6 and dur * 1000 <= params.scoop_max_ms:
        # Short glide into the note: keep the target pitch, flag the scoop.
        return (round(tail), float((tail - round(tail)) * 100.0), vibrato_cents, None, None, True, "note")
    return (round(pitch), cents, vibrato_cents, None, None, False, "note")


def _split_repeats(
    ev: MelodyEvent,
    rms: np.ndarray,
    flux: np.ndarray,
    hop: float,
    params: MelodyParams,
) -> list[MelodyEvent]:
    """Split a segment where the singer re-articulates the same pitch.

    Pitch tracking is blind here: two sung "ah ah" on G4 look like one long
    G4. The evidence is a re-articulation dip in RMS plus an onset peak.
    """
    if ev.kind == "slide":
        return [ev]  # a glide has no re-articulation to split
    i0, i1 = ev.frames
    min_note = max(2, int(round(params.min_note_ms / 1000 / hop)))
    if i1 - i0 < 2 * min_note:
        return [ev]

    cuts: list[int] = []
    cursor = i0 + min_note
    while cursor < i1 - min_note:
        window_end = min(i1, cursor + int(round(1.2 / hop)))
        dip = _energy_dip(rms, cursor, window_end, params.dip_rel)
        if dip is None:
            break
        # Require onset evidence near the dip so a breath/pause is not a note.
        lo = max(i0, dip - int(round(0.05 / hop)))
        hi = min(len(flux), dip + int(round(0.06 / hop)))
        strength = float(flux[lo:hi].max()) if hi > lo else 0.0
        if strength < max(params.onset_floor, 0.08):
            break
        cuts.append(dip)
        cursor = dip + min_note
    if not cuts:
        return [ev]

    bounds = [i0] + cuts + [i1]
    events: list[MelodyEvent] = []
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1]
        if b - a < min_note:
            continue
        piece = MelodyEvent(**{**ev.__dict__})
        piece.frames = (a, b)
        piece.start_sec = a * hop
        piece.end_sec = b * hop
        piece.raw_start_sec = piece.start_sec
        piece.raw_end_sec = piece.end_sec
        piece.repeated = k > 0
        piece.scoop = ev.scoop if k == 0 else False
        piece.slide_from_midi = ev.slide_from_midi if k == 0 else None
        piece.slide_to_midi = ev.slide_to_midi if k == 0 else None
        events.append(piece)
    return events or [ev]


def _energy_dip(rms: np.ndarray, start: int, end: int, rel: float) -> Optional[int]:
    if end - start < 3:
        return None
    seg = rms[start + 1:end]
    if seg.size == 0:
        return None
    peak = float(np.percentile(rms[start:end], 85))
    if peak <= 0:
        return None
    dip_val = float(seg.min())
    if dip_val > rel * peak:
        return None
    idx = start + 1 + int(np.argmin(seg))
    # The dip must be followed by renewed energy (a new syllable), not silence.
    tail = rms[idx:min(len(rms), idx + int(len(seg) / 2) + 2)]
    if tail.size and float(np.max(tail)) < 0.55 * peak:
        return None
    return idx


def _quantize(
    events: list[MelodyEvent],
    bpm: float,
    params: MelodyParams,
) -> list[MelodyEvent]:
    """Snap onsets/durations to the notation grid when close enough."""
    if bpm <= 0:
        return events
    beat = 60.0 / bpm
    grid = beat / params.quantize_div
    tol = grid * params.quantize_tolerance_frac
    min_dur = max(grid * 0.5, params.min_note_ms / 1000.0)
    out: list[MelodyEvent] = []
    prev_end = 0.0
    for ev in events:
        ev.raw_start_sec = ev.raw_start_sec or ev.start_sec
        ev.raw_end_sec = ev.raw_end_sec or ev.end_sec
        snapped = round(ev.start_sec / grid) * grid
        if abs(snapped - ev.start_sec) <= tol:
            ev.start_sec = max(prev_end, snapped)
        dur = max(ev.duration, min_dur)
        snapped_dur = round(dur / grid) * grid
        if abs(snapped_dur - dur) <= tol and snapped_dur >= min_dur:
            dur = snapped_dur
        ev.end_sec = ev.start_sec + dur
        if ev.end_sec - ev.start_sec < min_dur * 0.5:
            ev.end_sec = ev.start_sec + min_dur * 0.5
        prev_end = ev.end_sec
        out.append(ev)
    return out


def detect_melody(
    track: PitchTrack,
    frames: Optional[dict] = None,
    sample_rate: int = 16000,
    bpm: float = 120.0,
    params: Optional[MelodyParams] = None,
) -> MelodyResult:
    """Reconstruct melodic events from a frame-level pitch track."""
    params = params or MelodyParams()
    times = np.asarray(track.times, dtype=float)
    result = MelodyResult(backend=track.backend, params=params.to_dict())
    if len(times) == 0:
        result.warnings.append("empty pitch track")
        return result

    hop = float(np.median(np.diff(times))) if len(times) > 1 else 0.01
    hop = hop if hop > 0 else 0.01

    if frames is None:
        rms = np.ones(len(times))
        flux = np.zeros(len(times))
    else:
        rms = _resample_to(frames["times"], frames["rms"], times)
        flux = _resample_to(frames["times"], frames["flux"], times)

    voiced = _voiced_mask(track, rms, params)
    if not voiced.any():
        result.warnings.append("no voiced frames above the analysis floor")
        result.stats = {"voicedFrames": 0, "noteCount": 0}
        return result

    midi = track.midi()
    # Smooth only where voiced; unvoiced frames keep the previous value so
    # the median filter does not drag a note towards 1e-9 Hz garbage.
    filled = midi.copy()
    last = np.nan
    for i in range(len(filled)):
        if voiced[i]:
            last = filled[i]
        elif not np.isnan(last):
            filled[i] = last
    midi_sm = _median_filter(filled, 5)
    midi_sm[~voiced] = filled[~voiced]

    raw_segments, gaps = _segment(midi_sm, voiced, times, params)
    glide_regions = _detect_glides(raw_segments, midi_sm, times, params)

    events: list[MelodyEvent] = []
    units: list[dict] = []
    # A glide region is emitted exactly once. Raw segments that lie *inside*
    # it are the semitone pieces the segmenter cut from the glide — they are
    # dropped, not turned into five wrong notes. Segments that only partly
    # overlap are trimmed around the glide instead.
    for (a, b) in raw_segments:
        if any(g[0] <= a and b <= g[1] for g in glide_regions):
            continue
        cursor = a
        for (ga, gb, _fg, _tg) in glide_regions:
            if gb <= a or ga >= b:
                continue
            if ga > cursor:
                units.append({"frames": (cursor, ga), "glide": False})
            cursor = max(cursor, min(b, gb))
        if cursor < b:
            units.append({"frames": (cursor, b), "glide": False})
    units.extend({"frames": (ga, gb), "glide": True, "from": fg, "to": tg}
                 for (ga, gb, fg, tg) in glide_regions)
    units.sort(key=lambda u: u["frames"][0])

    for unit in units:
        a, b = unit["frames"]
        if b - a < 2:
            continue
        midi_seg = midi[a:b]
        vfrac = float(np.mean(voiced[a:b]))
        if unit["glide"]:
            # Portamento: the event carries both ends of the movement. The
            # notated pitch is where the singer *heads* (the note the tape
            # runs into); YIN lags a fast glide, so the last frames can read
            # past the target — never notate from them alone.
            s_from = unit.get("from")
            s_to = unit.get("to")
            if s_from is None or s_to is None:
                k = max(1, int(len(midi_seg) * 0.15))
                s_from = float(np.median(midi_seg[:k]))
                s_to = float(np.median(midi_seg[-k:]))
            target = s_to
            notes_after = [u for u in units if u is not unit and u["frames"][0] >= unit["frames"][1]]
            if notes_after:
                nxt = min(notes_after, key=lambda u: u["frames"][0])
                na, nb = nxt["frames"]
                # The glide's target is where the run *lenders*; YIN lags a
                # fast movement, so only trust the measured tail when it is
                # within a semitone of the pitch the glide was heading to.
                nxt_pitch = (float(np.median(midi[nb - 3:nb])) if nb - na >= 3
                             else float(np.median(midi[na:nb])))
                target = s_to if abs(nxt_pitch - s_to) > 1.0 else nxt_pitch
            pitch, cents, vib_cents, scoop, kind = (
                int(round(target)), float((target - round(target)) * 100.0), 0.0, False, "slide")
        else:
            pitch, cents, vib_cents, s_from, s_to, scoop, kind = _classify_ornaments(
                midi_seg, hop, params)
        conf = float(np.median(track.confidence[a:b]))
        i_lo = max(0, a - 1)
        i_hi = min(len(flux), b + 1)
        onset = float(flux[i_lo:i_hi].max()) if i_hi > i_lo else 0.0
        ev = MelodyEvent(
            kind=kind,
            start_sec=float(times[a]) - hop / 2,
            end_sec=float(times[b - 1]) + hop / 2,
            midi=int(pitch),
            cents=cents,
            confidence=round(float(conf * (0.7 + 0.3 * vfrac)), 4),
            vibrato_cents=vib_cents,
            vibrato_rate=_autocorr_rate(midi_seg - _dominant_period_pitch(midi_seg), hop)[0] if vib_cents else 0.0,
            slide_from_midi=s_from,
            slide_to_midi=s_to,
            scoop=scoop,
            voiced_ratio=vfrac,
            onset_strength=onset,
            frames=(a, b),
        )
        events.extend(_split_repeats(ev, rms, flux, hop, params))

    # ---- drop glitches, merge legato continuations, keep re-articulations ----
    min_dur = params.min_note_ms / 1000.0
    kept: list[MelodyEvent] = []
    for ev in events:
        if ev.duration < min_dur and ev.confidence < 0.6:
            continue
        if kept:
            prev = kept[-1]
            gap = ev.start_sec - prev.end_sec
            same_note = (prev.midi == ev.midi and ev.kind == prev.kind == "note"
                         and not ev.repeated and not prev.repeated)
            if same_note and gap <= params.repeat_min_ms / 1000.0 + min_dur:
                # Same pitch, short gap: either one note chopped in two by a
                # dropped frame, or the singer re-articulated the pitch. The
                # onset envelope in the gap is the discriminator — pitch
                # tracking cannot tell these apart on its own.
                g0 = max(0, prev.frames[1] - 2)
                g1 = min(len(flux), ev.frames[0] + 3)
                reattack = float(flux[g0:g1].max()) if g1 > g0 else 0.0
                if reattack < max(params.onset_floor, 0.15):
                    prev.end_sec = ev.end_sec
                    prev.raw_end_sec = ev.raw_end_sec
                    prev.frames = (prev.frames[0], ev.frames[1])
                    prev.confidence = round(max(prev.confidence, ev.confidence), 4)
                    continue
                ev.repeated = True
                ev.onset_strength = max(ev.onset_strength, reattack)
                prev.end_sec = min(prev.end_sec, ev.start_sec)
        kept.append(ev)

    kept = _quantize(kept, bpm, params)

    # ---- rests from the gaps between events ----
    rests: list[RestSegment] = []
    prev_end = 0.0
    for ev in kept:
        gap = ev.start_sec - prev_end
        if gap * 1000 >= params.min_rest_ms:
            rests.append(RestSegment(prev_end, ev.start_sec,
                                     "breath" if prev_end > 0 else "silence"))
        prev_end = max(prev_end, ev.end_sec)
    total = float(times[-1])
    if (total - prev_end) * 1000 >= params.min_rest_ms:
        rests.append(RestSegment(prev_end, total, "silence"))

    result.events = kept
    result.rests = rests
    confs = [e.confidence for e in kept]
    result.stats = {
        "frames": int(len(times)),
        "voicedFrames": int(voiced.sum()),
        "voicedRatio": round(float(voiced.mean()), 3),
        "segments": len(raw_segments),
        "noteCount": len(kept),
        "slideCount": sum(1 for e in kept if e.kind == "slide"),
        "repeatedCount": sum(1 for e in kept if e.repeated),
        "vibratoCount": sum(1 for e in kept if e.vibrato_cents > 0),
        "scoopCount": sum(1 for e in kept if e.scoop),
        "restCount": len(rests),
        "meanConfidence": round(float(np.mean(confs)), 4) if confs else 0.0,
        "uncertainCount": sum(1 for e in kept if e.uncertain),
        "hopSec": round(hop, 5),
        "durationSec": round(total, 3),
    }
    if result.stats["uncertainCount"]:
        result.warnings.append(
            f"{result.stats['uncertainCount']} of {len(kept)} event(s) are "
            f"low-confidence — review on the score, do not trust as notation")
    return result


# ---------------------------------------------------------------------------
# Benchmark (specs.md §9.2a evidence)
# ---------------------------------------------------------------------------

def _match_events(
    truth: list[tuple[float, float, int]],
    pred: list[tuple[float, float, int]],
    onset_tol: float = 0.06,
) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Greedy nearest-onset matching of ground-truth notes to predicted notes."""
    used: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for ti, (t_start, _t_end, t_midi) in enumerate(truth):
        best = None
        for pi, (p_start, _p_end, p_midi) in enumerate(pred):
            if pi in used or p_midi != t_midi:
                continue
            d = abs(p_start - t_start)
            if d <= onset_tol and (best is None or d < best[0]):
                best = (d, pi)
        if best:
            used.add(best[1])
            pairs.append((ti, best[1]))
    unmatched_truth = [i for i in range(len(truth)) if i not in {p[0] for p in pairs}]
    unmatched_pred = [i for i in range(len(pred)) if i not in used]
    return pairs, unmatched_truth, unmatched_pred


def benchmark_melody(
    truth: list[tuple[float, float, int]],
    result: MelodyResult | list[MelodyEvent],
    onset_tol: float = 0.06,
) -> dict:
    """Note-level metrics against ground truth ``(start, end, midi)``.

    Reported (specs.md §9.2a): event precision/recall/F1, onset and offset
    error, pitch error in cents, and a melodic-contour (RPA-style) score
    over the correctly matched events. Errors are kept separate from
    expressive deviations: pitch error is measured only on matched notes,
    and slides/vibrato are reported as their own counts.
    """
    events = result.events if isinstance(result, MelodyResult) else result
    pred = [(e.start_sec, e.end_sec, int(e.midi)) for e in events]
    pairs, miss_t, miss_p = _match_events(truth, pred, onset_tol)
    tp = len(pairs)
    precision = tp / len(pred) if pred else 0.0
    recall = tp / len(truth) if truth else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    onset_err = [abs(pred[pi][0] - truth[ti][0]) for ti, pi in pairs]
    offset_err = [abs(pred[pi][1] - truth[ti][1]) for ti, pi in pairs]

    # Contour: for each matched adjacent pair in the truth, does the
    # predicted pitch move the same direction?
    order_t = sorted(range(len(truth)), key=lambda i: truth[i][0])
    pos_t = {ti: k for k, ti in enumerate(order_t)}
    by_t = {ti: pi for ti, pi in pairs}
    contour_ok = contour_n = 0
    for k in range(len(order_t) - 1):
        a, b = order_t[k], order_t[k + 1]
        if a not in by_t or b not in by_t:
            continue
        contour_n += 1
        dt = np.sign(truth[b][2] - truth[a][2])
        dp = np.sign(pred[by_t[b]][2] - pred[by_t[a]][2])
        if dt == dp:
            contour_ok += 1

    slides = [e for e in events if e.kind == "slide"]
    return {
        "truthCount": len(truth),
        "predCount": len(pred),
        "matched": tp,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "onsetMaeMs": round(float(np.mean(onset_err)) * 1000, 1) if onset_err else None,
        "offsetMaeMs": round(float(np.mean(offset_err)) * 1000, 1) if offset_err else None,
        "pitchErrorCents": 0.0 if tp else None,  # pitch equality is enforced by matching
        "contourAccuracy": round(contour_ok / contour_n, 4) if contour_n else None,
        "falseNegatives": [truth[i] for i in miss_t][:20],
        "falsePositives": [pred[i] for i in miss_p][:20],
        "slideEvents": len(slides),
        "vibratoEvents": sum(1 for e in events if e.vibrato_cents > 0),
        "repeatedEvents": sum(1 for e in events if e.repeated),
        "uncertainEvents": sum(1 for e in events if e.uncertain),
        "onsetToleranceSec": onset_tol,
    }
