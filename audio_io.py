"""
SmartScore V5.5 — Audio I/O + frame evidence
============================================

Everything the melody engine needs that is *not* machine learning:
decoding to a mono signal at a known sample rate, a frame grid, an RMS
envelope and a spectral-flux onset envelope.

Why this module exists
----------------------
V5.4 decoded audio only through ``librosa`` inside ``server.rmvpe_track``,
so the MIDI/export paths worked but any pitch work needed librosa + RMVPE
present. V5.5 makes the pipeline runnable with numpy + soundfile alone
(``ffmpeg`` as the decoder of last resort), so a demo is possible on a
machine without the RMVPE weights — see ``pitch_backends``.

Design rules
------------
- No hidden state, no files written (callers own their temp dirs).
- Deterministic: same input bytes -> same frames.
- Everything returns plain numpy arrays so the melody engine can be
  unit-tested without audio files.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Optional

import numpy as np

__all__ = [
    "load_mono",
    "frame_signal",
    "onset_envelope",
    "estimate_tempo",
    "save_wav",
    "Peak",
    "pick_peaks",
]


# ---------------------------------------------------------------------------
# Decoding
# ---------------------------------------------------------------------------

def _load_wave(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        n_ch = w.getnchannels()
        width = w.getsampwidth()
        sr = w.getframerate()
        raw = w.readframes(w.getnframes())
    if width == 1:
        y = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 2:
        y = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        y = v.astype(np.float32) / float(1 << 23)
    elif width == 4:
        y = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:  # pragma: no cover - exotic widths
        raise ValueError(f"unsupported WAV sample width: {width} bytes")
    if n_ch > 1:
        y = y.reshape(-1, n_ch).mean(axis=1)
    return np.ascontiguousarray(y, dtype=np.float32), sr


def _resample_linear(y: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    """Linear resampler. Only used for the pure-numpy fallback path.

    Pitch tracking at 16 kHz is insensitive to the small aliasing this
    introduces above 8 kHz; the ffmpeg path (used whenever ffmpeg is on
    PATH) does a proper resample instead.
    """
    if sr_in == sr_out or len(y) == 0:
        return y.astype(np.float32, copy=False)
    n_out = int(round(len(y) * sr_out / sr_in))
    x_out = np.arange(n_out, dtype=np.float64) * (sr_in / sr_out)
    return np.interp(x_out, np.arange(len(y), dtype=np.float64), y).astype(np.float32)


def _load_ffmpeg(path: Path, sr: int) -> tuple[np.ndarray, int]:
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(path),
        "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError(
            "ffmpeg could not decode the file: "
            + proc.stderr.decode("utf-8", "replace")[-500:]
        )
    y = np.frombuffer(proc.stdout, dtype="<f4").astype(np.float32)
    return y, sr


def load_mono(path: str | Path, sr: int = 16000) -> tuple[np.ndarray, int]:
    """Decode ``path`` to a mono float32 signal at ``sr``.

    Order: soundfile (wav/flac/ogg) -> ffmpeg (mp3/m4a/anything) ->
    stdlib ``wave`` (plain PCM wav, no third-party deps).
    Raises ``RuntimeError`` with a readable message when none work, so the
    API can answer 503 with an actionable detail instead of a traceback.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"audio file not found: {path}")

    errors: list[str] = []
    try:
        import soundfile as sf
        data, sr_in = sf.read(str(path), dtype="float32", always_2d=True)
        y = data.mean(axis=1).astype(np.float32)
        return _resample_linear(y, int(sr_in), sr), sr
    except Exception as e:  # noqa: BLE001 - fall through to the next decoder
        errors.append(f"soundfile: {type(e).__name__}: {e}")

    if shutil.which("ffmpeg"):
        try:
            return _load_ffmpeg(path, sr)
        except Exception as e:  # noqa: BLE001
            errors.append(f"ffmpeg: {type(e).__name__}: {e}")
    else:
        errors.append("ffmpeg: not on PATH")

    try:
        y, sr_in = _load_wave(path)
        return _resample_linear(y, sr_in, sr), sr
    except Exception as e:  # noqa: BLE001
        errors.append(f"wave: {type(e).__name__}: {e}")

    raise RuntimeError("cannot decode audio (" + " | ".join(errors) + ")")


# ---------------------------------------------------------------------------
# Frame grid + envelopes
# ---------------------------------------------------------------------------

def frame_signal(
    y: np.ndarray,
    sr: int,
    hop_sec: float = 0.01,
    win_sec: float = 0.032,
) -> dict:
    """Split ``y`` into overlapping frames and return the evidence arrays.

    Returns a dict with:
      ``times``   centre time of each frame (seconds)
      ``rms``     root-mean-square amplitude per frame
      ``flux``    half-wave-rectified spectral flux (onset strength)
      ``hop``     hop length in samples
    All arrays share the same length so they can be indexed together with
    the pitch track.
    """
    hop = max(1, int(round(hop_sec * sr)))
    win = max(hop, int(round(win_sec * sr)))
    n = len(y)
    if n < win:
        pad = np.zeros(win, dtype=np.float32)
        pad[:n] = y
        y = pad
        n = len(y)
    n_frames = 1 + (n - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n_frames)[:, None]
    frames = y[idx]

    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1)).astype(np.float64)

    # Spectral flux: magnitude spectrum of each frame, positive differences.
    window = np.hanning(win).astype(np.float32)
    spec = np.abs(np.fft.rfft(frames * window, axis=1))
    # Group bins ~ one per 80 Hz so the envelope follows onsets, not hiss.
    bin_hz = sr / win
    group = max(1, int(round(80.0 / max(bin_hz, 1e-9))))
    n_bins = (spec.shape[1] // group) * group
    band = spec[:, :n_bins].reshape(spec.shape[0], -1, group).mean(axis=2)
    # Log compression keeps quiet breathy onsets visible.
    band = np.log1p(1000.0 * band)
    diff = np.diff(band, axis=0, prepend=band[:1])
    flux = np.maximum(diff, 0.0).sum(axis=1)
    if flux.size and flux.max() > 0:
        flux = flux / flux.max()

    times = (np.arange(n_frames) * hop + win / 2.0) / sr
    return {
        "times": times,
        "rms": rms,
        "flux": flux.astype(np.float64),
        "hop": hop,
        "win": win,
    }


def onset_envelope(
    y: np.ndarray,
    sr: int,
    hop_sec: float = 0.01,
) -> tuple[np.ndarray, np.ndarray]:
    """Convenience wrapper: ``(times, normalised_onset_strength)``."""
    f = frame_signal(y, sr, hop_sec=hop_sec)
    return f["times"], f["flux"]


# ---------------------------------------------------------------------------
# Peak picking (used for repeated-note splitting)
# ---------------------------------------------------------------------------

class Peak(tuple):
    """``(index, time, value)`` triple with named accessors."""

    __slots__ = ()

    def __new__(cls, index: int, time: float, value: float):
        return super().__new__(cls, (index, time, value))

    index = property(lambda self: self[0])
    time = property(lambda self: self[1])
    value = property(lambda self: self[2])


def pick_peaks(
    values: np.ndarray,
    times: np.ndarray,
    *,
    min_value: float = 0.12,
    min_distance_sec: float = 0.09,
    rel_threshold: float = 0.35,
) -> list[Peak]:
    """Pick local maxima above a fraction of the running maximum.

    ``rel_threshold`` is relative to the 95th percentile of the envelope so
    a single loud transient cannot swallow every other peak. A peak must be
    the largest value within ``min_distance_sec`` on both sides.
    """
    if values is None or len(values) == 0:
        return []
    v = np.asarray(values, dtype=np.float64)
    t = np.asarray(times, dtype=np.float64)
    hop = float(np.median(np.diff(t))) if len(t) > 1 else 0.01
    dist = max(1, int(round(min_distance_sec / max(hop, 1e-6))))
    ref = float(np.percentile(v, 95)) if len(v) else 0.0
    thr = max(min_value, rel_threshold * ref)
    peaks: list[Peak] = []
    for i in range(1, len(v) - 1):
        if v[i] < thr:
            continue
        if v[i] < v[i - 1] or v[i] < v[i + 1]:
            continue
        lo, hi = max(0, i - dist), min(len(v), i + dist + 1)
        if v[i] < v[lo:hi].max():
            continue
        if peaks and i - peaks[-1].index < dist:
            if v[i] > peaks[-1].value:
                peaks[-1] = Peak(i, t[i], float(v[i]))
            continue
        peaks.append(Peak(i, float(t[i]), float(v[i])))
    return peaks


def energy_dips_across(
    rms: np.ndarray,
    start: int,
    end: int,
    *,
    rel: float = 0.45,
) -> Optional[int]:
    """Index of the deepest RMS dip strictly inside ``(start, end)``.

    Used to confirm a repeated note: two sung notes of the same pitch are
    separated by a re-articulation dip that pitch tracking cannot see.
    Returns ``None`` when the window has no genuine dip (legato held note).
    """
    if end - start < 3:
        return None
    seg = rms[start + 1:end]
    if seg.size == 0:
        return None
    lo = float(seg.min())
    peak = float(np.percentile(rms[start:end], 85))
    if peak <= 0 or lo > rel * peak:
        return None
    return int(start + 1 + int(np.argmin(seg)))


# ---------------------------------------------------------------------------
# Tempo (no librosa needed)
# ---------------------------------------------------------------------------

def estimate_tempo(
    times: np.ndarray,
    flux: np.ndarray,
    bpm_min: float = 55.0,
    bpm_max: float = 200.0,
) -> tuple[float, float]:
    """Autocorrelation tempo estimate from the onset envelope.

    Returns ``(bpm, confidence)``. Confidence is the autocorrelation peak
    height relative to the zero-lag value, so a flat envelope returns a low
    number instead of a confident wrong tempo. Used when librosa is absent;
    the server still prefers librosa's tempo when it is installed.
    """
    if flux is None or len(flux) < 16:
        return 120.0, 0.0
    hop = float(np.median(np.diff(times))) if len(times) > 1 else 0.01
    x = np.asarray(flux, dtype=np.float64)
    x = x - x.mean()
    if not np.any(x):
        return 120.0, 0.0
    ac = np.correlate(x, x, mode="full")[len(x) - 1:]
    if ac[0] <= 0:
        return 120.0, 0.0
    ac = ac / ac[0]
    lo = max(1, int(round((60.0 / bpm_max) / hop)))
    hi = min(len(ac) - 1, int(round((60.0 / bpm_min) / hop)))
    if hi <= lo:
        return 120.0, 0.0
    # Prefer the strongest peak in range, then fold it into a singable tempo.
    lag = lo + int(np.argmax(ac[lo:hi + 1]))
    bpm = 60.0 / (lag * hop)
    while bpm < 70:
        bpm *= 2
    while bpm > 190:
        bpm /= 2
    conf = float(max(0.0, min(1.0, ac[lag])))
    return round(float(bpm), 2), round(conf, 3)


def save_wav(path: str | Path, y: np.ndarray, sr: int) -> Path:
    """Write a mono/stereo float signal to 16-bit PCM WAV (stdlib only)."""
    path = Path(path)
    data = np.asarray(y)
    if data.ndim == 1:
        data = data[:, None]
    channels = data.shape[1]
    clipped = np.clip(data, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path
