"""
ScoreLocal V5.4 — Multi-format Score Engine (SheetSage2 + Whisper integrated)
=============================================================================

Endpoints (all return AnalysisResponse, see schemas.py):
  GET  /api/health           - engine readiness
  POST /api/analyze          - audio → BS-RoFormer + RMVPE → notes
  POST /api/analyze/stem     - pre-separated vocal stem → pitch → notes
  POST /api/analyze/midi     - MIDI file → notes directly (no ML)
  POST /api/analyze/reference-midi - audio playback + user-provided MIDI score
  POST /api/analyze/sheetsage2 - audio → SheetSage2 (MERT-v2-FullSong) → melody + chords + key + beats + structure
  POST /api/analyze/whisper    - audio → Whisper-small Vietnamese → timed lyrics
  POST /api/analyze/combined   - SheetSage2 + Whisper combined → score + Vietnamese lyrics
  POST /api/export/musicxml    - AnalysisResponse JSON → MusicXML
  POST /api/export/midi        - AnalysisResponse JSON → MIDI
  GET  /api/openapi.json       - auto-generated schema

All processing is 100% local. Audio never leaves the machine.
"""
from __future__ import annotations
import json
import math
import os
import shutil
import subprocess
import tempfile
import uuid
import hashlib
import platform
import sys
import importlib.util
import unicodedata
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import numpy as np
# NOTE (V5.4): librosa is imported lazily inside rmvpe_track()/robust_bpm()
# so the MIDI + export endpoints work on machines without librosa installed.
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from schemas import (
    NoteEvent, AudioMeta, PipelineInfo, QualityMetrics,
    AnalysisResponse, ErrorResponse, HealthResponse, HealthChecks, ErrorCode,
    ProjectMeta, TempoChange, LyricSyllable,
    SheetSage2Response, WhisperResponse, CombinedResponse,
    SheetSage2Note, SheetSage2Chord, SheetSage2Key, SheetSage2Structure, SheetSage2Beat,
    WhisperSegment, WhisperWord,
)
from sheetsage2_adapter import transcribe_audio as ss2_transcribe, SheetSage2Engine
from whisper_adapter import transcribe_audio as whisper_transcribe, WhisperLyricsEngine
from midi_parser import parse_midi
from lyric_align import align_lyrics
from export_musicxml import build_musicxml
from export_midi import build_midi

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'local_data'
MODELS = ROOT / 'models'
WORK.mkdir(exist_ok=True)
MODELS.mkdir(exist_ok=True)
app = FastAPI(
    title='ScoreLocal V5.4 Multi-format Engine',
    version='5.4.0',
    description='Local-first vocal transcription & sheet music workstation. WAV/MP3/MIDI → score.',
)

BS_MODEL = 'model_bs_roformer_ep_317_sdr_12.9755.ckpt'
_IS_WIN = platform.system() == 'Windows'
DEFAULT_SR = 44100


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def separator_cmd() -> list[str] | None:
    """Locate the audio-separator CLI for the mix fallback (/api/analyze).

    Root cause (F-09-mix, QC vòng 2): have('audio-separator') only checks
    PATH (shutil.which), but the server is usually launched as
    .venv/bin/python -m uvicorn from a shell whose PATH has no .venv/bin —
    so the check fails even though .venv/bin/audio-separator exists and
    torch imports fine. Check PATH first, then the console script next to
    sys.executable (the venv that runs this server).
    NOTE: `python -m audio_separator` is NOT a fallback — the package ships
    no __main__.py (verified 2026-11-12: site-packages/audio_separator/
    has no __main__.py).
    """
    exe = shutil.which('audio-separator')
    if exe:
        return [exe]
    # NOTE: do NOT .resolve() sys.executable — .venv/bin/python is a symlink
    # chain to /usr/bin/python3, so the resolved parent is /usr/bin (no
    # audio-separator there). Check the unresolved parent first.
    for d in (Path(sys.executable).parent, Path(sys.executable).resolve().parent):
        venv_exe = d / 'audio-separator'
        if venv_exe.is_file():
            return [str(venv_exe)]
    return None


def have_separator() -> bool:
    return separator_cmd() is not None


def _win_path(p: Path) -> str:
    return str(p).replace('\\', '/') if _IS_WIN else str(p)


def ffprobe(path: Path) -> dict:
    if not have('ffprobe'):
        return {}
    cmd = [
        'ffprobe', '-v', 'error',
        '-show_entries', 'format=duration,bit_rate:stream=codec_name,sample_rate,channels,bits_per_sample',
        '-select_streams', 'a:0', '-of', 'json', _win_path(path)
    ]
    try:
        d = json.loads(subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True))
        s = (d.get('streams') or [{}])[0]
        f = d.get('format') or {}
        return {
            'duration': float(f.get('duration') or 0),
            'sampleRate': int(s.get('sample_rate') or 0) or None,
            'channels': int(s.get('channels') or 0) or None,
            'codec': s.get('codec_name'),
            'bitrateKbps': round(int(f.get('bit_rate') or 0) / 1000) if f.get('bit_rate') else None,
            'bitDepth': int(s.get('bits_per_sample') or 0) or None,
        }
    except Exception:
        return {}


def make_error_response(code: ErrorCode, message: str, detail: Optional[str] = None) -> dict:
    """Build a structured error response dict."""
    err = ErrorResponse(error=code, message=message, detail=detail)
    return err.model_dump()


def http_error(code: ErrorCode, message: str, status: int, detail: Optional[str] = None) -> HTTPException:
    payload = make_error_response(code, message, detail)
    return HTTPException(status_code=status, detail=payload)


# ---------------------------------------------------------------------------
# ML Pipeline (audio → notes)
# ---------------------------------------------------------------------------

def separate_vocals(inp: Path, job: Path) -> tuple[Path, dict]:
    """Use BS-RoFormer through audio-separator. Never falls back silently."""
    if not have('ffmpeg'):
        raise RuntimeError('FFmpeg is missing. Install: winget install Gyan.FFmpeg or https://www.gyan.dev/ffmpeg/builds/')
    sep = separator_cmd()
    if not sep:
        raise RuntimeError('audio-separator is not installed; rerun run_scorelocal.bat')
    out = job / 'stems'
    out.mkdir(exist_ok=True)
    cmd = sep + [
        _win_path(inp),
        '--model_filename', BS_MODEL,
        '--model_file_dir', _win_path(MODELS / 'separator'),
        '--output_dir', _win_path(out),
        '--output_format', 'WAV',
        '--single_stem', 'Vocals'
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60 * 30)
    if p.returncode != 0:
        raise RuntimeError('BS-RoFormer separation failed: ' + p.stdout[-1800:])
    candidates = list(out.glob('*.wav')) + list(out.glob('*.WAV'))
    vocal = [x for x in candidates if 'vocal' in x.name.lower()]
    if not vocal and candidates:
        vocal = candidates
    if not vocal:
        raise RuntimeError('Vocal separator produced no vocal stem')
    return vocal[0], {'separator': 'BS-RoFormer', 'separatorModel': BS_MODEL}


def rmvpe_track(vocal_path: Path):
    try:
        import librosa
    except Exception as e:
        raise RuntimeError('librosa is not installed; install requirements.txt') from e
    try:
        from rmvpe_onnx import RMVPE
    except Exception as e:
        raise RuntimeError('rmvpe-onnx is not installed; rerun run_scorelocal.bat') from e
    y, sr = librosa.load(vocal_path, sr=16000, mono=True)
    model = RMVPE()
    time, freq, conf, *_ = model.predict(audio=y, sr=sr)
    time = np.asarray(time, dtype=float)
    freq = np.asarray(freq, dtype=float)
    conf = np.asarray(conf, dtype=float)
    if len(time) != len(freq):
        time = np.arange(len(freq), dtype=float) * 0.01
    return y, sr, time, freq, conf


def estimate_midi_timing_shift(audio_path: Path, notes: list[NoteEvent], sample_rate: int,
                               window_seconds: float = 24.0) -> tuple[float, float, int, str]:
    """Estimate one fixed MIDI/audio offset from the opening vocal phrase.

    The returned shift is added to MIDI note times. This compares RMVPE pitch
    frames from a short audio window with the supplied MIDI notes; it does not
    detect or alter BPM, key, or tempo changes.
    """
    if not notes:
        return 0.0, 0.0, 0, 'No MIDI notes to align.'
    try:
        import librosa
        from rmvpe_onnx import RMVPE
        y, sr = librosa.load(audio_path, sr=16000, mono=True, duration=window_seconds)
        if len(y) < int(sr * 2):
            return 0.0, 0.0, 0, 'Audio is too short for MIDI timing alignment.'
        time, freq, confidence, *_ = RMVPE().predict(audio=y, sr=sr)
        time = np.asarray(time, dtype=float)
        freq = np.asarray(freq, dtype=float)
        confidence = np.asarray(confidence, dtype=float)
    except Exception as exc:
        return 0.0, 0.0, 0, f'MIDI timing alignment unavailable: {type(exc).__name__}.'

    step = 0.01
    limit = min(window_seconds, len(y) / sr)
    grid_count = int(math.ceil(limit / step)) + 1
    midi_grid: list[list[int]] = [[] for _ in range(grid_count)]
    for note in notes:
        start = max(0.0, note.startSample / max(1, sample_rate))
        end = min(limit, note.endSample / max(1, sample_rate))
        if end <= start:
            continue
        first = max(0, int(math.ceil(start / step - 1e-7)))
        stop = min(grid_count, int(math.ceil(end / step - 1e-7)))
        for ix in range(first, stop):
            midi_grid[ix].append(int(note.midi))

    voiced = (freq >= 65) & (freq <= 1200) & (confidence >= 0.15) & (time < limit)
    frame_ids = np.flatnonzero(voiced)
    if len(frame_ids) < 100 or not any(midi_grid):
        return 0.0, 0.0, 0, 'Not enough overlapping vocal pitch and MIDI frames to align.'
    audio_midi = midi_from_hz(freq)
    offsets = np.arange(-0.80, 0.8001, step)
    scores: list[tuple[float, float, int, float]] = []
    for offset in offsets:
        errors: list[float] = []
        for frame in frame_ids:
            grid_ix = int(round((time[frame] + offset) / step))
            if 0 <= grid_ix < grid_count and midi_grid[grid_ix]:
                errors.append(min(abs(float(audio_midi[frame]) - pitch)
                                  for pitch in midi_grid[grid_ix]))
        if len(errors) >= 100:
            error_array = np.asarray(errors)
            scores.append((float(np.median(error_array)),
                           float(np.mean(error_array <= 1.0)), len(errors), float(offset)))
    if not scores:
        return 0.0, 0.0, 0, 'Not enough overlapping vocal pitch and MIDI frames to align.'

    best = min(scores, key=lambda item: (item[0], -item[1], -item[2]))
    baseline = min(scores, key=lambda item: abs(item[3]))
    moved = -best[3]  # note times move opposite the lookup offset
    improvement = (best[1] - baseline[1] >= 0.04 or
                   baseline[0] - best[0] >= 0.15)
    if abs(best[3]) > 0.75 or best[1] < 0.65 or best[0] > 0.9 or not improvement:
        return 0.0, round(best[1], 3), best[2], 'No reliable fixed MIDI/audio timing offset detected.'
    if abs(moved) < 0.08:
        return 0.0, round(best[1], 3), best[2], 'MIDI timing already matches the vocal.'
    return round(moved, 3), round(best[1], 3), best[2], 'MIDI timing aligned to vocal pitch.'


def robust_bpm(path: Path) -> tuple[float, float]:
    try:
        import librosa
    except Exception as e:
        raise RuntimeError('librosa is not installed; install requirements.txt') from e
    y, sr = librosa.load(path, sr=22050, mono=True)
    y_harm, y_perc = librosa.effects.hpss(y)
    onset = librosa.onset.onset_strength(y=y_perc, sr=sr)
    tempo = np.asarray(librosa.feature.tempo(onset_envelope=onset, sr=sr, aggregate=None), dtype=float)
    if tempo.size == 0:
        return 120.0, 0.0
    t = float(np.median(tempo[np.isfinite(tempo)]))
    if t < 55:
        t *= 2
    if t > 210:
        t /= 2
    mad = float(np.median(np.abs(tempo - np.median(tempo)))) if tempo.size > 2 else 20
    conf = float(max(0, min(1, 1 - mad / 35)))
    return round(t, 2), round(conf, 3)


def midi_from_hz(f):
    return 69 + 12 * np.log2(np.maximum(f, 1e-9) / 440.0)


def segment_notes(times, freq, conf, duration, sr_out, bpm) -> list[NoteEvent]:
    """Accuracy-first note segmentation. Returns list of NoteEvent objects."""
    voiced = (freq >= 65) & (freq <= 1200) & (conf >= 0.08)
    midi = midi_from_hz(freq)
    sm = midi.copy()
    try:
        from scipy.signal import medfilt
        vals = np.where(voiced, midi, np.nan)
        fill = np.where(np.isfinite(vals), vals, np.nanmedian(vals[np.isfinite(vals)]) if np.any(np.isfinite(vals)) else 60)
        sm = medfilt(fill, 5)
    except Exception:
        pass
    hop = float(np.median(np.diff(times))) if len(times) > 1 else .01
    max_gap = max(2, int(round(.065 / max(hop, 1e-3))))
    min_frames = max(4, int(round(.07 / max(hop, 1e-3))))
    segs = []
    i = 0
    while i < len(times):
        if not voiced[i]:
            i += 1
            continue
        st = i
        last = i
        pitch_hist = [sm[i]]
        gap = 0
        i += 1
        while i < len(times):
            if not voiced[i]:
                gap += 1
                if gap > max_gap:
                    break
                i += 1
                continue
            candidate = float(np.median(pitch_hist[-9:]))
            if abs(sm[i] - candidate) > 0.72:
                look = []
                for j in range(i, min(len(times), i + 4)):
                    if voiced[j]:
                        look.append(sm[j])
                if len(look) >= 2 and abs(float(np.median(look)) - candidate) > 0.72:
                    break
            gap = 0
            last = i
            pitch_hist.append(sm[i])
            i += 1
        if last - st + 1 >= min_frames:
            idx = np.arange(st, last + 1)
            idx = idx[voiced[idx]]
            if len(idx):
                med = float(np.median(midi[idx]))
                q = int(round(med))
                cents = (med - q) * 100
                c = float(np.median(conf[idx]))
                start = max(0, float(times[st]) - hop * .5)
                end = min(duration, float(times[last]) + hop * .5)
                if end - start >= .065:
                    segs.append({'start': start, 'end': end, 'midi': q, 'cents': round(cents, 1), 'confidence': round(c, 4)})
        if i == st:
            i += 1

    # Merge same-pitch neighbors
    merged = []
    for s in segs:
        if merged and s['midi'] == merged[-1]['midi'] and s['start'] - merged[-1]['end'] < 0.09:
            a = merged[-1]
            dur1 = a['end'] - a['start']
            dur2 = s['end'] - s['start']
            a['end'] = s['end']
            a['confidence'] = round((a['confidence'] * dur1 + s['confidence'] * dur2) / (dur1 + dur2), 4)
        else:
            merged.append(s)

    # Gentle beat quantization
    beat = 60 / max(1e-6, bpm)
    grid = beat / 4
    for s in merged:
        for k in ('start', 'end'):
            q = round(s[k] / grid) * grid
            delta = q - s[k]
            if abs(delta) <= 0.055 and s['confidence'] >= 0.18:
                s[k] = q
        if s['end'] <= s['start'] + .045:
            s['end'] = s['start'] + .05

    notes = []
    for s in merged:
        notes.append(NoteEvent(
            startSample=int(round(s['start'] * sr_out)),
            endSample=int(round(s['end'] * sr_out)),
            midi=int(s['midi']),
            pitchCents=s['cents'],
            confidence=float(s['confidence']),
            source='AI_DRAFT',
        ))
    return notes


# ---------------------------------------------------------------------------
# Pipeline orchestration
# ---------------------------------------------------------------------------

def audio_pipeline(inp: Path, job: Path, skip_separation: bool = False,
                    lyrics: str = '') -> AnalysisResponse:
    """Full pipeline: separate (optional) → BPM → pitch → notes → lyrics.

    V5.4 (BUG-1 fix): ``lyrics`` is NO LONGER silently dropped. When the
    caller pastes lyrics they are normalised (R3) and time-aligned onto
    the notes (R2, DRAFT method — see lyric_align.py); the result lands in
    NoteEvent.lyric AND in AnalysisResponse.syllables (SSOT, R7).
    When lyrics == '' nothing lyric-related is filled and no warning is
    raised — the field is simply empty.
    """
    meta_raw = ffprobe(inp)
    duration = float(meta_raw.get('duration') or 0)
    sr_out = int(meta_raw.get('sampleRate') or DEFAULT_SR)
    sha = hashlib.sha256(inp.read_bytes()).hexdigest()

    if skip_separation:
        vocal = inp
        sep_info = {'separator': 'pre-separated', 'separatorModel': None}
    else:
        vocal, sep_info = separate_vocals(inp, job)

    bpm, bpm_conf = robust_bpm(inp)
    y16, sr16, t, f, c = rmvpe_track(vocal)
    if not duration:
        duration = float(len(y16) / sr16)
    notes = segment_notes(t, f, c, duration, sr_out, bpm)

    # --- V5.4 lyrics (R2/R3): normalise + time-align onto the notes ---
    syllables_out: list[LyricSyllable] = []
    lyric_warnings: list[str] = []
    unassigned_texts: list[str] = []
    lyric_method = None
    if (lyrics or '').strip():
        result = align_lyrics(notes, lyrics, sr_out)
        lyric_warnings = result.warnings
        lyric_method = result.method
        unassigned_texts = [s.text for s in result.unassigned]
        for s in result.syllables:
            syllables_out.append(LyricSyllable(
                text=s.text, align_text=s.align_text, order=s.order,
                section=s.section, syllabic=s.syllabic, elision=s.elision,
                extend=s.extend, vocalise=s.vocalise,
                needs_review=s.needs_review, note_id=s.note_id,
                unassigned=s.unassigned,
            ))

    # Quality gate
    confs = [n.confidence for n in notes]
    mean_conf = float(np.mean(confs)) if confs else 0.0
    low = sum(1 for x in confs if x < .15)
    voiced_seconds = sum((n.endSample - n.startSample) / sr_out for n in notes)
    allowed = bool(notes) and mean_conf >= 0.12 and voiced_seconds >= min(1.0, max(.25, duration * 0.02)) and (low / max(1, len(notes))) < 0.55

    # If source was pre-separated, mark notes accordingly
    if skip_separation:
        for n in notes:
            n.source = 'STEM_ANALYSIS'

    source = AudioMeta(
        duration=duration,
        sampleRate=sr_out,
        channels=int(meta_raw.get('channels') or 1),
        codec=meta_raw.get('codec'),
        bitrateKbps=meta_raw.get('bitrateKbps'),
        bitDepth=meta_raw.get('bitDepth'),
        sha256=sha,
    )
    pipeline = PipelineInfo(
        separator=sep_info['separator'],
        separatorModel=sep_info.get('separatorModel'),
        pitchEngine='RMVPE ONNX',
        bpm=bpm,
        bpmConfidence=bpm_conf,
        meter='4/4',
        key=None,
        engineNote='All inference ran on localhost. Audio never uploaded.' + (
            ' Pre-separated stem provided; no vocal separation needed.' if skip_separation else ''
        ),
    )
    quality = QualityMetrics(
        draft_allowed=allowed,
        mean_confidence=round(mean_conf, 4),
        note_count=len(notes),
        low_confidence_count=low,
        voiced_seconds=round(voiced_seconds, 2),
    )
    project = ProjectMeta(
        title='Untitled',
        composer='',
        tags=[],
        meter='4/4',
        key=None,
        tempoMap=[TempoChange(startSample=0, bpm=bpm)],
    )
    return AnalysisResponse(
        source=source, project=project, pipeline=pipeline, notes=notes,
        quality=quality, syllables=syllables_out,
        lyric_warnings=lyric_warnings,
        unassigned_syllables=unassigned_texts,
        lyric_method=lyric_method,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get('/api/health', response_model=HealthResponse)
def health():
    issues = []
    checks = HealthChecks(
        ffmpeg=have('ffmpeg'),
        ffprobe=have('ffprobe'),
        audio_separator=have_separator(),
        rmvpe=importlib.util.find_spec('rmvpe_onnx') is not None,
        python=sys.version.split()[0],
        platform=platform.platform(),
    )
    if not checks.ffmpeg or not checks.ffprobe:
        issues.append('FFmpeg/ffprobe missing')
    if not checks.audio_separator:
        issues.append('audio-separator missing')
    if not checks.rmvpe:
        issues.append('rmvpe-onnx missing')
    try:
        import onnxruntime as ort
        checks.onnxProviders = ort.get_available_providers()
    except Exception as e:
        issues.append('ONNX Runtime unavailable')
    try:
        import torch
        checks.torchVersion = torch.__version__
        if _IS_WIN:
            checks.cudaAvailable = bool(torch.cuda.is_available())
            if checks.cudaAvailable:
                checks.gpuName = torch.cuda.get_device_name(0)
        else:
            checks.mpsAvailable = bool(getattr(torch.backends, 'mps', None) and torch.backends.mps.is_available())
    except Exception:
        issues.append('PyTorch unavailable')
    # Check SheetSage2 + Whisper engine availability (V5.4)
    try:
        from sheetsage2_adapter import SheetSage2Engine
        _ss2 = SheetSage2Engine()
        if not _ss2.available:
            issues.append('SheetSage2 model not found')
    except Exception:
        issues.append('SheetSage2 unavailable')
    try:
        from whisper_adapter import WhisperLyricsEngine
        _whisper = WhisperLyricsEngine()
        if not _whisper.available:
            issues.append('Whisper model not found')
    except Exception:
        issues.append('Whisper unavailable')
    return HealthResponse(
        ok=not issues,
        ready=not issues,
        issues=issues,
        checks=checks,
    )


@app.post('/api/analyze', response_model=AnalysisResponse)
async def analyze(
    audio: UploadFile = File(...),
    lyrics: str = Form(''),
    meter: str = Form('4/4'),
):
    """Full pipeline: audio file (wav/mp3/flac) → vocal separate → pitch → notes."""
    job = WORK / str(uuid.uuid4())
    job.mkdir(parents=True)
    safe_name = 'source' + Path(audio.filename or '.wav').suffix.lower()
    inp = job / safe_name
    inp.write_bytes(await audio.read())
    try:
        resp = audio_pipeline(inp, job, skip_separation=False, lyrics=lyrics)
        # Override meter from form if provided
        if meter and meter != '4/4':
            resp.pipeline.meter = meter
        return resp
    except FileNotFoundError as e:
        raise http_error(ErrorCode.FFMPEG_MISSING, str(e), 503)
    except Exception as e:
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        # Map common error patterns
        msg = str(e).lower()
        if 'ffmpeg' in msg:
            code = ErrorCode.FFMPEG_MISSING
        elif 'audio-separator' in msg or 'separator' in msg:
            code = ErrorCode.SEPARATOR_MISSING
        elif 'rmvpe' in msg:
            code = ErrorCode.RMVPE_MISSING
        elif 'separation' in msg:
            code = ErrorCode.SEPARATION_FAILED
        else:
            code = ErrorCode.INTERNAL_ERROR
        raise http_error(code, 'Pipeline failed', 503, detail)


@app.post('/api/analyze/stem', response_model=AnalysisResponse)
async def analyze_stem(
    audio: UploadFile = File(...),
    lyrics: str = Form(''),
    meter: str = Form('4/4'),
):
    """Pre-separated vocal stem → pitch → notes. Skips vocal separation step."""
    job = WORK / str(uuid.uuid4())
    job.mkdir(parents=True)
    safe_name = 'stem' + Path(audio.filename or '.wav').suffix.lower()
    inp = job / safe_name
    inp.write_bytes(await audio.read())
    try:
        resp = audio_pipeline(inp, job, skip_separation=True, lyrics=lyrics)
        if meter and meter != '4/4':
            resp.pipeline.meter = meter
        return resp
    except Exception as e:
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        code = ErrorCode.RMVPE_MISSING if 'rmvpe' in str(e).lower() else ErrorCode.PITCH_FAILED
        raise http_error(code, 'Stem analysis failed', 503, detail)


@app.post('/api/analyze/midi', response_model=AnalysisResponse)
async def analyze_midi(
    midi: UploadFile = File(...),
    lyrics: str = Form(''),
):
    """MIDI file → notes directly. No ML inference needed.

    Tolerates malformed MIDI files including SUNO's invalid key=16 sharps.
    V5.4: optional ``lyrics`` form field is time-aligned onto the MIDI
    notes (same DRAFT method as the audio endpoints).
    """
    job = WORK / str(uuid.uuid4())
    job.mkdir(parents=True)
    safe_name = 'input' + Path(midi.filename or '.mid').suffix.lower()
    if not safe_name.endswith(('.mid', '.midi')):
        raise http_error(ErrorCode.UNSUPPORTED_FORMAT,
                         f'Expected .mid or .midi, got {safe_name}', 415)
    inp = job / safe_name
    data = await midi.read()
    inp.write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    try:
        notes, pipeline, quality = parse_midi(inp)
    except FileNotFoundError as e:
        raise http_error(ErrorCode.MIDI_PARSE_ERROR, str(e), 404)
    except ValueError as e:
        raise http_error(ErrorCode.MIDI_PARSE_ERROR, str(e), 400)
    except Exception as e:
        raise http_error(ErrorCode.MIDI_PARSE_ERROR, f'{type(e).__name__}: {e}', 400)

    # Estimate duration
    if notes:
        duration = max(n.endSample for n in notes) / DEFAULT_SR
    else:
        duration = 0.0
    source = AudioMeta(
        duration=duration,
        sampleRate=DEFAULT_SR,
        channels=1,
        codec='MIDI',
        bitrateKbps=None,
        bitDepth=None,
        sha256=sha,
    )
    # Override separator/pitchEngine for MIDI
    pipeline.separator = 'none'
    pipeline.pitchEngine = 'MIDI-direct'
    project = ProjectMeta(
        title='Untitled',
        composer='',
        tags=[],
        meter=pipeline.meter,
        key=pipeline.key,
        tempoMap=[TempoChange(startSample=0, bpm=pipeline.bpm)],
    )
    # V5.4: align optional lyrics onto the MIDI notes (DRAFT, time-based).
    syllables_out: list[LyricSyllable] = []
    lyric_warnings: list[str] = []
    unassigned_texts: list[str] = []
    lyric_method = None
    if (lyrics or '').strip():
        result = align_lyrics(notes, lyrics, DEFAULT_SR)
        lyric_warnings = result.warnings
        lyric_method = result.method
        unassigned_texts = [s.text for s in result.unassigned]
        for s in result.syllables:
            syllables_out.append(LyricSyllable(
                text=s.text, align_text=s.align_text, order=s.order,
                section=s.section, syllabic=s.syllabic, elision=s.elision,
                extend=s.extend, vocalise=s.vocalise,
                needs_review=s.needs_review, note_id=s.note_id,
                unassigned=s.unassigned,
            ))
    return AnalysisResponse(
        source=source,
        project=project,
        pipeline=pipeline,
        notes=notes,
        quality=quality,
        syllables=syllables_out,
        lyric_warnings=lyric_warnings,
        unassigned_syllables=unassigned_texts,
        lyric_method=lyric_method,
    )


@app.post('/api/analyze/reference-midi', response_model=AnalysisResponse)
async def analyze_reference_midi(
    audio: UploadFile = File(...),
    midi: UploadFile = File(...),
    lyrics: str = Form(''),
    meter: str = Form('4/4'),
    key: str = Form(''),
    align_midi: bool = Form(False),
):
    """Use supplied MIDI as the note source and audio as the playback clock.

    BPM/key are read from the provided MIDI (or explicit form overrides); no
    audio BPM or key detector runs on this path. Lyrics remain user-provided.
    """
    job = WORK / str(uuid.uuid4())
    job.mkdir(parents=True)
    audio_name = 'source' + Path(audio.filename or '.wav').suffix.lower()
    midi_name = 'reference' + Path(midi.filename or '.mid').suffix.lower()
    if not midi_name.endswith(('.mid', '.midi')):
        raise http_error(ErrorCode.UNSUPPORTED_FORMAT,
                         f'Expected .mid or .midi, got {midi_name}', 415)
    audio_path = job / audio_name
    midi_path = job / midi_name
    audio_data = await audio.read()
    midi_data = await midi.read()
    audio_path.write_bytes(audio_data)
    midi_path.write_bytes(midi_data)
    try:
        notes, pipeline, quality = parse_midi(midi_path)
        media = ffprobe(audio_path)
        sample_rate = int(media.get('sampleRate') or DEFAULT_SR)
        if sample_rate != DEFAULT_SR:
            scale = sample_rate / DEFAULT_SR
            for note in notes:
                note.startSample = int(round(note.startSample * scale))
                note.endSample = max(note.startSample + 1, int(round(note.endSample * scale)))
        timing_note = ''
        if align_midi:
            shift_seconds, timing_confidence, matched_frames, timing_note = estimate_midi_timing_shift(
                audio_path, notes, sample_rate
            )
            if shift_seconds:
                shift_samples = int(round(shift_seconds * sample_rate))
                for note in notes:
                    note.startSample = max(0, note.startSample + shift_samples)
                    note.endSample = max(note.startSample + 1, note.endSample + shift_samples)
            pipeline.midiTimingShiftSeconds = shift_seconds
            pipeline.midiTimingConfidence = timing_confidence
            pipeline.midiTimingMatchedFrames = matched_frames
            if shift_seconds:
                timing_note = f' Vocal pitch match applied a {shift_seconds:+.3f}s MIDI timing shift.'
            else:
                timing_note = f' Vocal pitch match: {timing_note}'
        if meter:
            pipeline.meter = meter
        if key.strip():
            pipeline.key = key.strip()
        duration = max(
            float(media.get('duration') or 0),
            max((n.endSample for n in notes), default=0) / sample_rate,
        )
        source = AudioMeta(
            duration=duration,
            sampleRate=sample_rate,
            channels=int(media.get('channels') or 1),
            codec=media.get('codec'),
            bitrateKbps=media.get('bitrateKbps'),
            bitDepth=media.get('bitDepth'),
            sha256=hashlib.sha256(audio_data).hexdigest(),
        )
        project = ProjectMeta(
            title=Path(audio.filename or 'Untitled').stem or 'Untitled',
            meter=pipeline.meter,
            key=pipeline.key,
            tempoMap=[TempoChange(startSample=0, bpm=pipeline.bpm)],
        )
        syllables_out: list[LyricSyllable] = []
        lyric_warnings: list[str] = []
        unassigned_texts: list[str] = []
        lyric_method = None
        if lyrics.strip():
            aligned = align_lyrics(notes, lyrics, sample_rate)
            lyric_warnings = aligned.warnings
            lyric_method = aligned.method
            unassigned_texts = [s.text for s in aligned.unassigned]
            for s in aligned.syllables:
                syllables_out.append(LyricSyllable(
                    text=s.text, align_text=s.align_text, order=s.order,
                    section=s.section, syllabic=s.syllabic, elision=s.elision,
                    extend=s.extend, vocalise=s.vocalise,
                    needs_review=s.needs_review, note_id=s.note_id,
                    unassigned=s.unassigned,
                ))
        pipeline.engineNote = (
            'User-provided MIDI supplies notes, tempo, and key; the audio is retained '
            'as the playback timeline. No audio BPM/key detector ran.' + timing_note
        )
        return AnalysisResponse(
            source=source, project=project, pipeline=pipeline, notes=notes,
            quality=quality, syllables=syllables_out,
            lyric_warnings=lyric_warnings,
            unassigned_syllables=unassigned_texts,
            lyric_method=lyric_method,
        )
    except Exception as e:
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        raise http_error(ErrorCode.MIDI_PARSE_ERROR,
                         'Could not build score from the supplied MIDI guide', 400, detail)


# ---------------------------------------------------------------------------
# V5.4 SheetSage2 + Whisper endpoints (parallel engines)
# ---------------------------------------------------------------------------

@app.post('/api/analyze/sheetsage2', response_model=SheetSage2Response)
async def analyze_sheetsage2(
    audio: UploadFile = File(...),
    max_seconds: Optional[float] = Form(None),
    preset: str = Form('default'),
    melody_only: str = Form('false'),
):
    """SheetSage2 full lead-sheet transcription: melody + chords + key + beats + structure + ABC + MIDI."""
    job = WORK / str(uuid.uuid4())
    job.mkdir(parents=True)
    safe_name = 'source' + Path(audio.filename or '.wav').suffix.lower()
    inp = job / safe_name
    data = await audio.read()
    inp.write_bytes(data)
    try:
        return ss2_transcribe(
            inp,
            max_seconds=max_seconds,
            preset=preset,
            melody_only=(melody_only.lower() == 'true'),
        )
    except Exception as e:
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        msg = str(e).lower()
        if 'not found' in msg:
            code = ErrorCode.MODEL_MISSING
        else:
            code = ErrorCode.INTERNAL_ERROR
        raise http_error(code, 'SheetSage2 transcription failed', 503, detail)


@app.post('/api/analyze/whisper', response_model=WhisperResponse)
async def analyze_whisper(
    audio: UploadFile = File(...),
    chunk_length_s: int = Form(30),
):
    """Whisper-small Vietnamese lyrics transcription with word timestamps."""
    job = WORK / str(uuid.uuid4())
    job.mkdir(parents=True)
    safe_name = 'source' + Path(audio.filename or '.wav').suffix.lower()
    inp = job / safe_name
    data = await audio.read()
    inp.write_bytes(data)
    try:
        return whisper_transcribe(inp, chunk_length_s=chunk_length_s)
    except Exception as e:
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        msg = str(e).lower()
        if 'not found' in msg:
            code = ErrorCode.MODEL_MISSING
        else:
            code = ErrorCode.INTERNAL_ERROR
        raise http_error(code, 'Whisper transcription failed', 503, detail)


@app.post('/api/analyze/combined', response_model=CombinedResponse)
async def analyze_combined(
    audio: UploadFile = File(...),
    max_seconds: Optional[float] = Form(None),
    preset: str = Form('default'),
    melody_only: str = Form('false'),
    chunk_length_s: int = Form(30),
):
    """SheetSage2 music + Whisper Vietnamese lyrics combined into one SSOT response."""
    job = WORK / str(uuid.uuid4())
    job.mkdir(parents=True)
    safe_name = 'source' + Path(audio.filename or '.wav').suffix.lower()
    inp = job / safe_name
    data = await audio.read()
    inp.write_bytes(data)
    try:
        ss2 = ss2_transcribe(
            inp, max_seconds=max_seconds, preset=preset,
            melody_only=(melody_only.lower() == 'true'),
        )
        wp = whisper_transcribe(inp, chunk_length_s=chunk_length_s)

        # Merge into CombinedResponse (SSOT)
        return CombinedResponse(
            source_name=ss2.source_name,
            duration_seconds=ss2.duration_seconds,
            sample_rate=ss2.sample_rate,
            bpm=ss2.bpm,
            meter=ss2.meter,
            key=ss2.key,
            melody_notes=ss2.melody_notes,
            chord_changes=ss2.chord_changes,
            key_changes=ss2.key_changes,
            structure_sections=ss2.structure_sections,
            beats=ss2.beats,
            abc=ss2.abc,
            midi=ss2.midi,
            whisper_text=wp.text,
            whisper_segments=wp.segments,
            whisper_language=wp.language,
            engine_note=(
                'SheetSage2 + Whisper ran 100% locally. '
                'Audio never uploaded to cloud.'
            ),
        )
    except Exception as e:
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        code = ErrorCode.INTERNAL_ERROR
        raise http_error(code, 'Combined transcription failed', 503, detail)


# ---------------------------------------------------------------------------
# V5.4 exports (R6) — project from the same SSOT as preview/piano roll
# ---------------------------------------------------------------------------

def _export_attachment_header(title: str | None, extension: str) -> str:
    """Build an RFC 5987 attachment filename while preserving Vietnamese titles."""
    stem = (title or 'score').strip() or 'score'
    unicode_name = f'{stem}.{extension}'
    ascii_stem = unicodedata.normalize('NFKD', stem).encode('ascii', 'ignore').decode('ascii')
    safe_stem = ''.join(c if c.isascii() and (c.isalnum() or c in ('-', '_')) else '_' for c in ascii_stem)
    safe_stem = safe_stem.strip('_') or 'score'
    ascii_name = f'{safe_stem}.{extension}'
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(unicode_name, safe='')}"


@app.post('/api/export/musicxml')
async def export_musicxml_endpoint(analysis: AnalysisResponse):
    """AnalysisResponse JSON → MusicXML file (lyrics with syllabic/elision/extend)."""
    try:
        xml = build_musicxml(analysis)
    except Exception as e:
        raise http_error(ErrorCode.INTERNAL_ERROR, 'MusicXML export failed', 500,
                         f'{type(e).__name__}: {e}')
    title = analysis.project.title if analysis.project else ''
    return Response(
        content=xml.encode('utf-8'),
        media_type='application/vnd.recordare.musicxml+xml',
        headers={'Content-Disposition': _export_attachment_header(title, 'musicxml')},
    )


@app.post('/api/export/midi')
async def export_midi_endpoint(analysis: AnalysisResponse):
    """AnalysisResponse JSON → SMF Type 1 with lyric meta events (0x05)."""
    try:
        data = build_midi(analysis)
    except Exception as e:
        raise http_error(ErrorCode.INTERNAL_ERROR, 'MIDI export failed', 500,
                         f'{type(e).__name__}: {e}')
    title = analysis.project.title if analysis.project else ''
    return Response(
        content=data,
        media_type='audio/midi',
        headers={'Content-Disposition': _export_attachment_header(title, 'mid')},
    )


# ---------------------------------------------------------------------------
# Static UI
# ---------------------------------------------------------------------------

@app.get('/')
def index():
    return FileResponse(ROOT / 'index.html')


app.mount('/static', StaticFiles(directory=ROOT), name='static')
