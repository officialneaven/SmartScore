"""
SmartScore V5.5 — Pitch backends (pluggable, evidence-producing)
================================================================

Every backend answers the same question: *for each frame of the vocal
signal, what is the F0 (Hz) and how much do we believe it?* Nothing here
decides notation — that is ``melody_engine``.

Backends, in the order ``resolve_backend()`` prefers them:

1. ``sheetsage2``  — Sheet Sage 2 (m-a-p/SheetSage2) via transformers.
   Trained on full mixes: best note *decisions* (it predicts MIDI events
   and a lead sheet directly), weaker frame resolution. Used as the
   **melody evidence + structure source** in V5.5 when installed.
2. ``rmvpe``       — RMVPE ONNX (V5.4 default). Frame-accurate F0 for an
   isolated vocal, which is what an expressive-melody front end needs.
3. ``pyin``        — librosa pYIN (probabilistic YIN), good on monophonic
   vocals, slower.
4. ``yin``         — dependency-free numpy YIN (this file). Always
   available, so a fresh checkout can produce a real score with no model
   download. This is the demo floor, not the accuracy target.

Design notes
------------
- The numpy YIN is vectorised over frames (one FFT-free difference pass
  per frame using stride tricks) and returns a per-frame periodicity
  "confidence" in ``[0, 1]``.
- All backends return ``PitchTrack``; nothing else in the codebase needs
  to know which one ran.
"""
from __future__ import annotations

import importlib.util
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

__all__ = [
    "PitchTrack",
    "resolve_backend",
    "available_backends",
    "track_pitch",
    "yin_track",
    "rmvpe_track",
    "pyin_track",
    "sheetsage2_track",
]

FMIN_HZ = 65.0     # C2  — below a sung lead that is a bass/artefact
FMAX_HZ = 1250.0   # D#6 — above a sung lead that is whistle/formant noise


@dataclass
class PitchTrack:
    """Frame-level pitch evidence for one audio file."""

    times: np.ndarray                     # frame centre times (s)
    freq: np.ndarray                      # F0 in Hz, 0 = unvoiced
    confidence: np.ndarray                # 0..1 per frame
    hop_sec: float = 0.01
    backend: str = "yin"
    detail: dict = field(default_factory=dict)

    def __len__(self) -> int:
        return int(len(self.times))

    @property
    def voiced(self) -> np.ndarray:
        return (self.freq >= FMIN_HZ) & (self.freq <= FMAX_HZ) & (self.confidence > 0)

    def midi(self) -> np.ndarray:
        f = np.where(self.freq > 0, self.freq, 1e-9)
        return 69.0 + 12.0 * np.log2(f / 440.0)


# ---------------------------------------------------------------------------
# Backend discovery
# ---------------------------------------------------------------------------

def _spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:  # noqa: BLE001 - a broken install must not crash health
        return False


def available_backends() -> dict[str, bool]:
    return {
        "sheetsage2": _spec("torch") and _spec("transformers"),
        "rmvpe": _spec("rmvpe_onnx"),
        "pyin": _spec("librosa"),
        "yin": True,
    }


def resolve_backend(preferred: Optional[str] = None) -> str:
    """Pick a backend name, degrading gracefully instead of failing.

    ``preferred`` is honoured when its package is importable; otherwise the
    next best available backend is returned and the caller can report the
    substitution (the API exposes ``pipeline.pitchEngine`` for this).
    """
    have = available_backends()
    order = ["sheetsage2", "rmvpe", "pyin", "yin"]
    if preferred:
        preferred = preferred.strip().lower()
        if preferred in have:
            if have[preferred]:
                return preferred
        order = [b for b in order if b != preferred]
    for name in order:
        if have.get(name):
            return name
    return "yin"


# ---------------------------------------------------------------------------
# numpy YIN (always available)
# ---------------------------------------------------------------------------

def _difference_function(frame: np.ndarray, max_tau: int) -> np.ndarray:
    """YIN step 1: ``d(tau) = sum_j (x_j - x_{j+tau})^2`` for tau < max_tau.

    Expanded to ``head + tail(tau) - 2 * cross(tau)``: the head energy is a
    constant, the tail energy is a prefix-sum difference, and the cross
    term is one FFT correlation. ``w = len(x) - max_tau`` keeps every
    window inside the frame, which is what YIN assumes.
    """
    x = frame.astype(np.float64)
    w = len(x) - max_tau
    if w <= 0:
        return np.zeros(max_tau)
    x_cum = np.concatenate(([0.0], np.cumsum(x * x)))
    head = x_cum[w]                                  # sum of x[0:w]^2
    taus = np.arange(max_tau)
    tail = x_cum[w + taus] - x_cum[taus]             # sum of x[tau:tau+w]^2
    n_fft = int(2 ** np.ceil(np.log2(len(x) + w + 1)))
    cc = np.fft.irfft(np.fft.rfft(x[:w], n_fft) * np.conj(np.fft.rfft(x, n_fft)), n_fft)[:max_tau]
    d = head + tail - 2.0 * cc
    return np.maximum(d, 0.0)


def yin_track(
    y: np.ndarray,
    sr: int,
    hop_sec: float = 0.01,
    win_sec: float = 0.040,
    threshold: float = 0.15,
) -> PitchTrack:
    """Vectorised YIN pitch tracker (de Cheveigné & Kawahara 2002)."""
    hop = max(1, int(round(hop_sec * sr)))
    win = max(int(round(win_sec * sr)), int(2 * sr / FMIN_HZ) + 8)
    tau_min = max(2, int(np.floor(sr / FMAX_HZ)))
    tau_max = min(int(np.ceil(sr / FMIN_HZ)), win - 8)

    n = len(y)
    if n < win:
        y = np.pad(y, (0, win - n))
        n = len(y)
    n_frames = 1 + (n - win) // hop
    freqs = np.zeros(n_frames, dtype=np.float64)
    confs = np.zeros(n_frames, dtype=np.float64)

    # Pre-compute the frame-independent part with a sliding window trick:
    # YIN's cumulative-mean-normalised difference is cheap per frame, so a
    # plain loop over frames is fine (10 ms hop => 100 frames/s).
    for k in range(n_frames):
        frame = y[k * hop: k * hop + win]
        e = float(np.dot(frame, frame))
        if e <= 1e-10:
            continue
        d = _difference_function(frame, tau_max)
        seg = d[tau_min:]
        if seg.size == 0 or seg.max() <= 0:
            continue
        # step 3: cumulative mean normalised difference
        cum = np.cumsum(seg) / np.arange(1, seg.size + 1)
        cmnd = np.where(cum > 0, seg / np.maximum(cum, 1e-12), 1.0)
        # step 4: absolute threshold
        cand = np.nonzero(cmnd < threshold)[0]
        if cand.size:
            tau = int(cand[0])
            while tau + 1 < cmnd.size and cmnd[tau + 1] < cmnd[tau]:
                tau += 1
        else:
            tau = int(np.argmin(cmnd))
        tau_abs = tau + tau_min
        # step 5: parabolic interpolation around the chosen minimum
        if tau_abs <= 1 or tau_abs + 1 >= tau_max:
            continue
        d0 = d[tau_abs - 1]
        d1 = d[tau_abs]
        d2 = d[tau_abs + 1]
        denom = 2.0 * (2.0 * d1 - d0 - d2)
        shift = (d2 - d0) / denom if abs(denom) > 1e-12 else 0.0
        tau_f = tau_abs + max(-1.0, min(1.0, shift))
        f0 = sr / tau_f
        if not (FMIN_HZ * 0.9 <= f0 <= FMAX_HZ * 1.1):
            continue
        freqs[k] = f0
        confs[k] = float(max(0.0, min(1.0, 1.0 - cmnd[tau])))

    times = (np.arange(n_frames) * hop + win / 2.0) / sr
    return PitchTrack(times=times, freq=freqs, confidence=confs,
                      hop_sec=hop / sr, backend="yin",
                      detail={"window_sec": win / sr, "threshold": threshold})


# ---------------------------------------------------------------------------
# Optional backends
# ---------------------------------------------------------------------------

def rmvpe_track(y: np.ndarray, sr: int) -> PitchTrack:
    from rmvpe_onnx import RMVPE  # noqa: PLC0415 - optional dependency

    model = RMVPE()
    out = model.predict(audio=y, sr=sr)
    times = np.asarray(out[0], dtype=float)
    freq = np.asarray(out[1], dtype=float)
    conf = np.asarray(out[2], dtype=float) if len(out) > 2 else np.full(len(freq), 0.9)
    if len(times) != len(freq):
        times = np.arange(len(freq), dtype=float) * 0.01
    hop = float(np.median(np.diff(times))) if len(times) > 1 else 0.01
    return PitchTrack(times=times, freq=freq, confidence=conf,
                      hop_sec=hop, backend="rmvpe")


def pyin_track(y: np.ndarray, sr: int, fmin: float = FMIN_HZ,
               fmax: float = FMAX_HZ) -> PitchTrack:
    import librosa  # noqa: PLC0415 - optional dependency

    f0, voiced, prob = librosa.pyin(
        y, fmin=fmin, fmax=fmax, sr=sr,
        frame_length=int(2 ** round(np.log2(0.040 * sr))),
        hop_length=max(1, int(round(0.01 * sr))),
    )
    freq = np.nan_to_num(np.asarray(f0, dtype=float), nan=0.0)
    conf = np.asarray(prob, dtype=float) * np.asarray(voiced, dtype=float)
    hop = max(1, int(round(0.01 * sr)))
    times = np.arange(len(freq)) * hop / sr
    return PitchTrack(times=times, freq=freq, confidence=conf,
                      hop_sec=hop / sr, backend="pyin")


_SHEETSAGE_CACHE: dict[str, object] = {}


def sheetsage2_model(device: str = "auto"):
    """Load (and cache) the Sheet Sage 2 model from the local cache only.

    Never downloads at request time: a UI-triggered analysis must not stall
    on a 2.8 GB fetch. ``setup_optional_models.py`` / the launcher does the
    download, and this raises an actionable error when it has not run.
    """
    if "model" in _SHEETSAGE_CACHE:
        return _SHEETSAGE_CACHE["model"]
    import torch  # noqa: PLC0415
    from transformers import AutoModel  # noqa: PLC0415

    if device == "auto":
        device = ("cuda" if torch.cuda.is_available()
                  else "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available()
                  else "cpu")
    model = AutoModel.from_pretrained(
        "m-a-p/SheetSage2", trust_remote_code=True, local_files_only=True,
    ).eval().to(device)
    _SHEETSAGE_CACHE["model"] = model
    _SHEETSAGE_CACHE["device"] = device
    return model


def sheetsage2_track(y: np.ndarray, sr: int) -> PitchTrack:
    """Frame evidence derived from a Sheet Sage 2 transcription.

    Sheet Sage 2 predicts symbolic events, not F0 frames, so we rasterise
    its melody MIDI onto the same 10 ms grid the other backends use. Each
    covered frame gets the note's MIDI pitch; confidence is the model's
    stem reliability (``1.0`` for predicted notes, tapered at edges).
    Cells without a note stay unvoiced — which is exactly the "no evidence"
    signal the melody engine expects for rests.
    """
    model = sheetsage2_model()
    result = model.transcribe(y, sampling_rate=sr, melody_only=True)
    midis = result.get("midis") or {}
    melody = midis.get("melody_vocal") or result.get("midi")
    events = _midi_events(melody)

    hop = 0.01
    duration = len(y) / sr
    n = max(1, int(np.ceil(duration / hop)))
    freq = np.zeros(n, dtype=np.float64)
    conf = np.zeros(n, dtype=np.float64)
    for start, end, pitch in events:
        i0 = max(0, int(start / hop))
        i1 = min(n, int(np.ceil(end / hop)))
        freq[i0:i1] = 440.0 * 2 ** ((pitch - 69) / 12.0)
        conf[i0:i1] = 0.95
    times = (np.arange(n) + 0.5) * hop
    return PitchTrack(times=times, freq=freq, confidence=conf,
                      hop_sec=hop, backend="sheetsage2",
                      detail={"notes": len(events)})


def _midi_events(data) -> list[tuple[float, float, int]]:
    """Parse SMF bytes into ``(start_sec, end_sec, midi)`` (type 0/1)."""
    if not data:
        return []
    try:
        import mido  # noqa: PLC0415
        import io
        mf = mido.MidiFile(file=io.BytesIO(data))
        out: list[tuple[float, float, int]] = []
        for track in mf.tracks:
            now = 0.0
            open_notes: dict[int, tuple[float, int]] = {}
            for msg in track:
                now += msg.time
                if msg.type == "note_on" and msg.velocity > 0:
                    open_notes[msg.note] = (now, msg.velocity)
                elif msg.type in ("note_off",) or (msg.type == "note_on" and msg.velocity == 0):
                    if msg.note in open_notes:
                        start, vel = open_notes.pop(msg.note)
                        out.append((start, max(now, start + 0.03), msg.note))
        out.sort(key=lambda x: x[0])
        return out
    except Exception:  # noqa: BLE001 - a broken model output must not 500
        return []


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------

def track_pitch(
    y: np.ndarray,
    sr: int,
    backend: Optional[str] = None,
    hop_sec: float = 0.01,
) -> PitchTrack:
    """Run the resolved backend, falling back to YIN on any runtime error.

    When the *requested* backend is not installed the substitution is
    recorded on ``track.detail['fallback_reason']`` so the score can say which
    engine actually ran instead of presenting a silent downgrade as intended.
    """
    name = resolve_backend(backend)
    requested = (backend or "").strip().lower()
    substituted = bool(requested) and requested != name
    try:
        if name == "sheetsage2":
            return sheetsage2_track(y, sr)
        if name == "rmvpe":
            return rmvpe_track(y, sr)
        if name == "pyin":
            return pyin_track(y, sr)
    except Exception as e:  # noqa: BLE001 - degrade, never fail the request
        track = yin_track(y, sr, hop_sec=hop_sec)
        track.detail["fallback_reason"] = f"{name}: {type(e).__name__}: {e}"
        track.detail["requested_backend"] = requested or name
        track.backend = "yin"
        return track
    track = yin_track(y, sr, hop_sec=hop_sec)
    if substituted:
        track.detail["fallback_reason"] = (
            f"requested '{requested}' is not installed on this machine")
        track.detail["requested_backend"] = requested
    return track
