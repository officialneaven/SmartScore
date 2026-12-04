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
import base64
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import numpy as np
# NOTE (V5.4): librosa is imported lazily inside rmvpe_track()/robust_bpm()
# so the MIDI + export endpoints work on machines without librosa installed.
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request, Body, Header
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from starlette.background import BackgroundTask

from schemas import (
    NoteEvent, AudioMeta, PipelineInfo, QualityMetrics,
    AnalysisResponse, ErrorResponse, HealthResponse, HealthChecks, ErrorCode,
    ProjectMeta, TempoChange, LyricSyllable,
    SheetSage2Response, WhisperResponse, CombinedResponse,
    SheetSage2Note, SheetSage2Chord, SheetSage2Key, SheetSage2Structure, SheetSage2Beat,
    WhisperSegment, WhisperWord,
    # Khối C — Timestamp-linked Chords / Notes / Words
    TimestampAnchor, ChordLink, NoteLink, WordLink, TimestampLinkGroup,
    TimestampAnchorCreate, ChordLinkCreate, NoteLinkCreate, WordLinkCreate,
    TimestampLinkGroupCreate, TimestampLinkGroupUpdate, SwapGroupsRequest,
    VocalMelodyRequest, TimestampLinkGroupResponse,
)
from sheetsage2_adapter import transcribe_audio as ss2_transcribe, transcribe_with_chunking, SheetSage2Engine
from whisper_adapter import transcribe_audio as whisper_transcribe, WhisperLyricsEngine
from midi_parser import parse_midi
from lyric_align import align_lyrics
from pitch_segmentation import segment_notes, partition_pitch_evidence
from export_musicxml import build_musicxml
from export_midi import build_midi
from session_store import session_store, SessionStoreError
from db_store import db_store
from piano_banks import PianoBanks, MAX_BANK_BYTES

ROOT = Path(__file__).resolve().parent
WORK = Path(os.environ.get('SCORE_ENGINE_DATA_DIR', ROOT / 'local_data'))
MODELS = Path(os.environ.get('SCORELOCAL_MODELS_DIR', ROOT / 'models'))
WORK.mkdir(exist_ok=True)
MODELS.mkdir(exist_ok=True)
piano_banks = PianoBanks(ROOT.parent / 'soundfont', WORK / 'soundfonts')


def _analysis_job(session_id: str = '') -> tuple[Path, bool]:
    """Keep session-scoped processing scratch beside the session and remove it after use."""
    if session_id:
        detail = session_store.get(session_id)
        parent = Path(detail['folderPath']) / '.processing'
        parent.mkdir(parents=True, exist_ok=True)
        job = parent / str(uuid.uuid4())
        job.mkdir()
        return job, True
    job = WORK / str(uuid.uuid4())
    job.mkdir(parents=True)
    return job, False


def _cleanup_analysis_job(job: Path, session_scoped: bool) -> None:
    if not session_scoped:
        return
    shutil.rmtree(job, ignore_errors=True)
    try:
        job.parent.rmdir()
    except OSError:
        pass
app = FastAPI(
    title='ScoreLocal V5.4 Multi-format Engine',
    version='5.4.0',
    description='Local-first vocal transcription & sheet music workstation. WAV/MP3/MIDI → score.',
)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=['127.0.0.1', 'localhost', 'testserver'],
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=['http://127.0.0.1:5173', 'http://localhost:5173'],
    allow_credentials=False,
    allow_methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
    allow_headers=['*'],
)

# ---------------------------------------------------------------------------
# Khối B — SheetSage2 async job store (DB-backed via db_store)
# ---------------------------------------------------------------------------
import threading as _threading
from enum import Enum as _Enum


class JobStatus(_Enum):
    PENDING = 'pending'
    RUNNING = 'running'
    COMPLETED = 'completed'
    FAILED = 'failed'


def _run_sheetsage2_job(job_id: str) -> None:
    job = db_store.get_job(job_id)
    if not job:
        return
    db_store.update_job_status(job_id, JobStatus.RUNNING.value)
    try:
        result = transcribe_with_chunking(job["audio_path"])
        db_store.update_job_status(
            job_id,
            JobStatus.COMPLETED.value,
            result_json=result.model_dump_json(),
        )
    except Exception as exc:  # pragma: no cover - defensive
        db_store.update_job_status(job_id, JobStatus.FAILED.value, error=str(exc))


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
    # Invoke the installed console entry point in this Python environment.
    # Windows launcher stubs can be broken even while the package is healthy.
    if importlib.util.find_spec('audio_separator') is not None:
        return [sys.executable, '-c', 'from audio_separator.utils.cli import main; main()']
    exe = shutil.which('audio-separator')
    if exe:
        return [exe]
    # NOTE: do NOT .resolve() sys.executable — .venv/bin/python is a symlink
    # chain to /usr/bin/python3, so the resolved parent is /usr/bin (no
    # audio-separator there). Check the unresolved parent first.
    for d in (Path(sys.executable).parent, Path(sys.executable).resolve().parent):
        for name in ('audio-separator.exe', 'audio-separator') if os.name == 'nt' else ('audio-separator',):
            venv_exe = d / name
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
        raise RuntimeError(f'BS-RoFormer separation failed (exit {p.returncode}): ' + (p.stdout[-1800:] or 'Bộ tách vocal không khởi động được.'))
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


def cross_modal_audio_features(audio_path: Path, midi_notes: list[dict], lyric_words: list[dict]) -> dict:
    """Create a compact, time-aligned pitch × spectrum × energy evidence map.

    MIDI and lyric events remain authoritative inputs. RMVPE pitch, the audio
    spectrum and RMS are evidence only; this function never edits score events.
    The spectral surface is quantized to 8-bit semitone bands to keep transfers
    small enough for a local interactive inspector.
    """
    try:
        import librosa
        from rmvpe_onnx import RMVPE
    except Exception as exc:
        raise RuntimeError(f'Cross-modal analysis requires librosa and RMVPE: {type(exc).__name__}') from exc

    sample_rate = 16000
    hop = 1600  # 10 evidence frames per second
    n_fft = 4096
    y, _ = librosa.load(audio_path, sr=sample_rate, mono=True)
    if len(y) < sample_rate:
        raise ValueError('Audio must be at least one second long for cross-modal analysis.')

    frame_count = max(1, int(math.ceil(len(y) / hop)))
    frame_times = np.arange(frame_count, dtype=np.float32) * (hop / sample_rate)
    stft = np.abs(librosa.stft(y=y, n_fft=n_fft, hop_length=hop, center=True)).astype(np.float32)
    frequencies = librosa.fft_frequencies(sr=sample_rate, n_fft=n_fft)
    # One band per equal-tempered pitch from C2 through B6. The surface's Y axis
    # is therefore musically readable and can be compared directly with MIDI.
    midi_bins = np.arange(36, 96, dtype=int)
    spectral = np.zeros((len(midi_bins), stft.shape[1]), dtype=np.float32)
    for row, midi in enumerate(midi_bins):
        low = 440.0 * (2.0 ** ((midi - 0.5 - 69) / 12.0))
        high = 440.0 * (2.0 ** ((midi + 0.5 - 69) / 12.0))
        band = np.flatnonzero((frequencies >= low) & (frequencies < high))
        if not len(band):
            band = np.asarray([int(np.argmin(np.abs(frequencies - 440.0 * (2.0 ** ((midi - 69) / 12.0)))))])
        spectral[row] = np.max(stft[band], axis=0)
    spectral_db = 20.0 * np.log10(np.maximum(spectral, 1e-8))
    peak_db = float(np.max(spectral_db)) if spectral_db.size else 0.0
    spectral_u8 = np.rint(np.clip((spectral_db - (peak_db - 60.0)) / 60.0, 0.0, 1.0) * 255).astype(np.uint8)
    # Return a frame-major byte matrix: each frame stores 60 pitch-band values.
    spectral_u8 = spectral_u8[:, :frame_count]
    if spectral_u8.shape[1] < frame_count:
        spectral_u8 = np.pad(spectral_u8, ((0, 0), (0, frame_count - spectral_u8.shape[1])))
    spectral_b64 = base64.b64encode(spectral_u8.T.copy(order='C').tobytes()).decode('ascii')

    rms = librosa.feature.rms(y=y, frame_length=n_fft, hop_length=hop, center=True)[0]
    rms_db = 20.0 * np.log10(np.maximum(rms, 1e-6))
    rms_db = np.interp(frame_times, np.arange(len(rms_db)) * hop / sample_rate, rms_db)
    rms_norm = np.clip((rms_db - max(float(np.max(rms_db)) - 54.0, -72.0)) / 54.0, 0.0, 1.0)

    times, freq, conf, *_ = RMVPE().predict(audio=y, sr=sample_rate)
    times = np.asarray(times, dtype=np.float32)
    freq = np.asarray(freq, dtype=np.float32)
    conf = np.asarray(conf, dtype=np.float32)
    pitch = np.zeros(frame_count, dtype=np.float32)
    confidence = np.zeros(frame_count, dtype=np.float32)
    valid_f0 = (freq >= 55.0) & (freq <= 1250.0) & np.isfinite(freq)
    if len(times) == len(freq) and len(freq):
        raw_midi = np.where(valid_f0, midi_from_hz(np.maximum(freq, 1e-6)), 0.0)
        pitch = np.interp(frame_times, times, raw_midi, left=0.0, right=0.0).astype(np.float32)
        confidence = np.interp(frame_times, times, conf, left=0.0, right=0.0).astype(np.float32)
        pitch[(pitch < 36.0) | (pitch > 96.0) | (confidence < 0.08)] = 0.0

    flux = np.mean(np.maximum(0.0, np.diff(spectral[:, :frame_count], axis=1, prepend=spectral[:, :1])), axis=0)
    flux_scale = float(np.percentile(flux, 98)) if len(flux) else 0.0
    flux_norm = np.clip(flux / max(flux_scale, 1e-8), 0.0, 1.0)

    words_by_note: dict[str, list[dict]] = {}
    unlinked_words = []
    for word in lyric_words[:10000]:
        text = str(word.get('text') or '').strip()
        ids = [str(value) for value in word.get('noteIds', []) if value]
        if not ids:
            unlinked_words.append(text)
        for note_id in ids:
            words_by_note.setdefault(note_id, []).append({
                'text': text,
                'whisperStart': word.get('whisperStart'),
                'whisperEnd': word.get('whisperEnd'),
            })

    note_reports = []
    matched_notes = 0
    for note in midi_notes[:20000]:
        note_id = str(note.get('id') or '')
        midi = int(note.get('midi') or 0)
        start = max(0.0, float(note.get('start') or 0.0))
        end = max(start, float(note.get('end') or start))
        first = max(0, int(np.searchsorted(frame_times, start, side='left')))
        stop = min(frame_count, max(first + 1, int(np.searchsorted(frame_times, end, side='left'))))
        local_pitch = pitch[first:stop]
        local_conf = confidence[first:stop]
        voiced = (local_pitch > 0) & (local_conf >= 0.18)
        coverage = float(np.mean(voiced)) if len(voiced) else 0.0
        detected = float(np.median(local_pitch[voiced])) if np.any(voiced) else None
        pitch_delta = (detected - midi) if detected is not None else None
        match_rate = float(np.mean(np.abs(local_pitch[voiced] - midi) <= 1.0)) if np.any(voiced) else 0.0
        energy = float(np.mean(rms_norm[first:stop])) if stop > first else 0.0
        search_left = max(0, int(np.searchsorted(frame_times, max(0.0, start - 0.45), side='left')))
        search_right = min(frame_count, int(np.searchsorted(frame_times, min(frame_times[-1], start + 0.55), side='right')))
        attack_candidates = np.arange(search_left, max(search_left, search_right), dtype=int)
        spectral_attack_frame = int(attack_candidates[np.argmax(flux_norm[attack_candidates])]) if len(attack_candidates) else None
        spectral_attack_delta = float(frame_times[spectral_attack_frame] - start) if spectral_attack_frame is not None else None
        evidence_left = max(0, int(np.searchsorted(frame_times, max(0.0, start - 0.45), side='left')))
        evidence_right = min(frame_count, int(np.searchsorted(frame_times, min(frame_times[-1], end + 0.55), side='right')))
        evidence_pitch = pitch[evidence_left:evidence_right]
        evidence_conf = confidence[evidence_left:evidence_right]
        evidence_times = frame_times[evidence_left:evidence_right]
        same_pitch = (evidence_pitch > 0) & (evidence_conf >= 0.18) & (np.abs(evidence_pitch - midi) <= 1.5)
        observed_start = float(evidence_times[np.flatnonzero(same_pitch)[0]]) if np.any(same_pitch) else None
        observed_end = float(evidence_times[np.flatnonzero(same_pitch)[-1]]) if np.any(same_pitch) else None
        start_delta = observed_start - start if observed_start is not None else None
        end_delta = observed_end - end if observed_end is not None else None
        timing_mismatch = ((start_delta is not None and abs(start_delta) > 0.22) or
                           (end_delta is not None and abs(end_delta) > 0.28))
        matched = detected is not None and abs(pitch_delta) <= 1.0 and coverage >= 0.2
        evidence_label = ('low-voicing' if coverage < 0.2 else
                          'pitch-mismatch' if pitch_delta is not None and abs(pitch_delta) > 1.0 else
                          'timing-mismatch' if timing_mismatch else 'matched')
        matched_notes += int(matched)
        linked_words = words_by_note.get(note_id, [])
        whisper_deltas = [start - float(word['whisperStart']) for word in linked_words
                          if word.get('whisperStart') is not None]
        note_reports.append({
            'id': note_id, 'start': start, 'end': end, 'midi': midi,
            'detectedMidi': round(detected, 2) if detected is not None else None,
            'pitchDelta': round(pitch_delta, 2) if pitch_delta is not None else None,
            'pitchMatchRate': round(match_rate, 3), 'voicedCoverage': round(coverage, 3),
            'energy': round(energy, 3), 'words': [word['text'] for word in linked_words],
            'spectralAttackDeltaSeconds': round(spectral_attack_delta, 3) if spectral_attack_delta is not None else None,
            'voicedStartDeltaSeconds': round(start_delta, 3) if start_delta is not None else None,
            'voicedEndDeltaSeconds': round(end_delta, 3) if end_delta is not None else None,
            'whisperWordStartDeltaSeconds': round(float(np.median(whisper_deltas)), 3) if whisper_deltas else None,
            'evidence': evidence_label,
        })

    return {
        'durationSeconds': round(len(y) / sample_rate, 3),
        'frameStepSeconds': hop / sample_rate,
        'frameCount': frame_count,
        'pitchRange': [36, 95],
        'pitchMidi': np.round(pitch, 2).tolist(),
        'pitchConfidence': np.round(confidence, 3).tolist(),
        'energy': np.round(rms_norm, 3).tolist(),
        'spectralFlux': np.round(flux_norm, 3).tolist(),
        'spectralBandsB64': spectral_b64,
        'spectralBandCount': len(midi_bins),
        'midiNotes': note_reports,
        'summary': {
            'midiNoteCount': len(note_reports),
            'pitchMatchedNotes': matched_notes,
            'pitchMatchRate': round(matched_notes / max(1, len(note_reports)), 3),
            'unlinkedLyrics': len(unlinked_words),
            'unlinkedLyricExamples': unlinked_words[:12],
            'lowEvidenceNotes': sum(item['evidence'] == 'low-voicing' for item in note_reports),
            'pitchMismatchNotes': sum(item['evidence'] == 'pitch-mismatch' for item in note_reports),
            'timingMismatchNotes': sum(item['evidence'] == 'timing-mismatch' for item in note_reports),
        },
        'provenance': {
            'pitch': 'RMVPE frame F0 and confidence',
            'spectrum': 'STFT magnitude aggregated into MIDI semitone bands',
            'energy': 'RMS waveform envelope',
            'score': 'Supplied canonical MIDI events; never modified by this analysis',
            'lyrics': 'Supplied canonical lyric-to-note links; never inferred as new wording',
        },
    }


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
    notes, pitch_evidence = partition_pitch_evidence(segment_notes(t, f, c, duration, sr_out), sr_out)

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
                note_ids=[s.note_id] if s.note_id else [],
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
        source=source, project=project, pipeline=pipeline, notes=notes, pitch_evidence=pitch_evidence,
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
        resp = await run_in_threadpool(audio_pipeline, inp, job, skip_separation=False, lyrics=lyrics)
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
    session_id: str = Form(''),
):
    """Pre-separated vocal stem → pitch → notes. Skips vocal separation step."""
    job, session_scoped = _analysis_job(session_id)
    safe_name = 'stem' + Path(audio.filename or '.wav').suffix.lower()
    inp = job / safe_name
    inp.write_bytes(await audio.read())
    try:
        resp = await run_in_threadpool(audio_pipeline, inp, job, skip_separation=True, lyrics=lyrics)
        if meter and meter != '4/4':
            resp.pipeline.meter = meter
        return resp
    except Exception as e:
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        code = ErrorCode.RMVPE_MISSING if 'rmvpe' in str(e).lower() else ErrorCode.PITCH_FAILED
        raise http_error(code, 'Stem analysis failed', 503, detail)
    finally:
        _cleanup_analysis_job(job, session_scoped)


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
                note_ids=[s.note_id] if s.note_id else [],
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
    session_id: str = Form(''),
):
    """Use supplied MIDI as the note source and audio as the playback clock.

    BPM/key are read from the provided MIDI (or explicit form overrides); no
    audio BPM or key detector runs on this path. Lyrics remain user-provided.
    """
    job, session_scoped = _analysis_job(session_id)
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
        media = ffprobe(audio_path)
        sample_rate = int(media.get('sampleRate') or DEFAULT_SR)
        notes, pipeline, quality = parse_midi(midi_path, sample_rate=sample_rate)
        timing_note = ''
        if align_midi:
            shift_seconds, timing_confidence, matched_frames, timing_note = await run_in_threadpool(
                estimate_midi_timing_shift, audio_path, notes, sample_rate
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
                    note_ids=[s.note_id] if s.note_id else [],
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
    finally:
        _cleanup_analysis_job(job, session_scoped)


@app.post('/api/analyze/cross-modal')
async def analyze_cross_modal(
    audio: UploadFile = File(...),
    canonical_notes: str = Form('[]'),
    lyric_words: str = Form('[]'),
):
    """Compare canonical MIDI/lyrics with vocal pitch, spectrum and waveform energy.

    The returned evidence is read-only: it never replaces note or lyric SSOT.
    The client uses the same sample-time events to draw an interactive time ×
    pitch × spectral-energy view and to seek the score/audio together.
    """
    try:
        notes_payload = json.loads(canonical_notes or '[]')
        words_payload = json.loads(lyric_words or '[]')
        if not isinstance(notes_payload, list) or not isinstance(words_payload, list):
            raise ValueError('Canonical notes and lyric words must be JSON arrays.')
        normalized_notes = []
        for item in notes_payload[:20000]:
            if not isinstance(item, dict):
                continue
            start, end, midi = float(item.get('start') or 0), float(item.get('end') or 0), int(item.get('midi') or 0)
            if not (0 <= start < end and 0 <= midi <= 127):
                continue
            normalized_notes.append({
                'id': str(item.get('id') or ''), 'start': start, 'end': end,
                'midi': midi,
            })
        if not normalized_notes:
            raise ValueError('Load a MIDI guide or create score notes before running cross-modal analysis.')
        if not audio.filename:
            raise ValueError('No audio file was supplied.')

        job = WORK / str(uuid.uuid4())
        job.mkdir(parents=True)
        audio_path = job / ('source' + Path(audio.filename).suffix.lower())
        audio_path.write_bytes(await audio.read())
        try:
            return await run_in_threadpool(cross_modal_audio_features, audio_path, normalized_notes, words_payload)
        finally:
            shutil.rmtree(job, ignore_errors=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise http_error(ErrorCode.PITCH_FAILED, 'Cross-modal audio analysis is unavailable', 503, str(exc)) from exc
    except Exception as exc:
        raise http_error(ErrorCode.INTERNAL_ERROR, 'Cross-modal comparison failed', 500,
                         f'{type(exc).__name__}: {exc}') from exc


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
        return await run_in_threadpool(ss2_transcribe,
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
    session_id: str = Form(''),
):
    """Whisper-small Vietnamese lyrics transcription with word timestamps."""
    job, session_scoped = _analysis_job(session_id)
    safe_name = 'source' + Path(audio.filename or '.wav').suffix.lower()
    inp = job / safe_name
    data = await audio.read()
    inp.write_bytes(data)
    try:
        return await run_in_threadpool(whisper_transcribe, inp, chunk_length_s=chunk_length_s)
    except Exception as e:
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        msg = str(e).lower()
        if 'not found' in msg:
            code = ErrorCode.MODEL_MISSING
        else:
            code = ErrorCode.INTERNAL_ERROR
        raise http_error(code, 'Whisper transcription failed', 503, detail)
    finally:
        _cleanup_analysis_job(job, session_scoped)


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
        ss2 = await run_in_threadpool(ss2_transcribe,
            inp, max_seconds=max_seconds, preset=preset,
            melody_only=(melody_only.lower() == 'true'),
        )
        wp = await run_in_threadpool(whisper_transcribe, inp, chunk_length_s=chunk_length_s)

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

# ---------------------------------------------------------------------------
# Khối B — SheetSage2 async endpoints (job queue + status polling + hủy)
# ---------------------------------------------------------------------------

@app.post('/api/analyze/sheetsage2/async')
async def analyze_sheetsage2_async(
    audio: UploadFile = File(...),
    session_id: str = Form(''),
):
    """Bắt đầu transcribe SheetSage2 bất đồng bộ. Trả về job_id để FE poll status."""
    job, session_scoped = _analysis_job(session_id)
    audio_name = 'source' + Path(audio.filename or '.wav').suffix.lower()
    audio_path = job / audio_name
    audio_data = await audio.read()
    audio_path.write_bytes(audio_data)

    job_id = str(uuid.uuid4())
    db_store.create_job(job_id, str(audio_path), session_id or None)
    thread = _threading.Thread(target=_run_sheetsage2_job, args=(job_id,), daemon=True)
    thread.start()
    return {'job_id': job_id, 'status': 'pending', 'session_scoped': session_scoped}


@app.get('/api/analyze/sheetsage2/status/{job_id}')
def sheetsage2_job_status(job_id: str):
    """Poll trạng thái job SheetSage2 async."""
    job = db_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail='Job không tồn tại')
    resp = {'job_id': job['job_id'], 'status': job['status']}
    if job['status'] == JobStatus.COMPLETED.value and job['result_json']:
        import json as _json
        resp['result'] = _json.loads(job['result_json'])
    if job['status'] == JobStatus.FAILED.value:
        resp['error'] = job['error']
    return resp


@app.delete('/api/analyze/sheetsage2/{job_id}')
def sheetsage2_job_cancel(job_id: str):
    """Hủy job SheetSage2 async (đánh dấu failed)."""
    job = db_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail='Job không tồn tại')
    if job['status'] in (JobStatus.COMPLETED.value, JobStatus.FAILED.value):
        return {'job_id': job_id, 'status': job['status'], 'message': 'Job đã kết thúc'}
    db_store.update_job_status(job_id, JobStatus.FAILED.value, error='Cancelled by user')
    return {'job_id': job_id, 'status': 'cancelled'}


# ---------------------------------------------------------------------------
# Khối C — Timestamp-linked Chords / Notes / Words endpoints
# ---------------------------------------------------------------------------

@app.get('/api/timestamp-links')
def list_timestamp_links(audio_source_id: Optional[str] = None):
    """Lấy tất cả nhóm liên kết (lọc theo audio_source_id nếu cung cấp)."""
    groups = db_store.list_groups(audio_source_id)
    return {'groups': groups}


@app.post('/api/timestamp-links')
def create_timestamp_link(payload: TimestampLinkGroupCreate):
    """Tạo nhóm liên kết mới (neo + hợp âm / nốt / từ)."""
    from datetime import datetime as _dt

    now = _dt.now(_dt.timezone.utc).isoformat()

    # 1. Tạo anchor (timestamp_seconds sẽ được FE cập nhật sau nếu cần)
    anchor = TimestampAnchor(
        timestamp_seconds=0.0,
        audio_source_id=payload.timestamp_anchor_id,
        created_at=now,
        updated_at=now,
    )
    db_store.create_anchor(anchor)

    # 2. Tạo chord link (nếu có)
    chord = None
    if payload.chord_link:
        chord = ChordLink(
            timestamp_anchor_id=anchor.id,
            symbol=payload.chord_link.symbol,
            source=payload.chord_link.source,
            is_editable=payload.chord_link.is_editable,
            order_index=payload.chord_link.order_index,
        )
        db_store.create_chord_link(chord)

    # 3. Tạo note links
    notes: list[NoteLink] = []
    note_ids: list[str] = []
    for nl in payload.note_links:
        note = NoteLink(
            timestamp_anchor_id=anchor.id,
            midi=nl.midi,
            confidence=nl.confidence,
            volume=nl.volume,
            is_vocal_melody=nl.is_vocal_melody,
            slur_group_id=nl.slur_group_id,
            is_editable=nl.is_editable,
            order_index=nl.order_index,
        )
        db_store.create_note_link(note)
        notes.append(note)
        note_ids.append(note.id)

    # 4. Tạo word link (nếu có)
    word = None
    if payload.word_link:
        word = WordLink(
            timestamp_anchor_id=anchor.id,
            text=payload.word_link.text,
            source=payload.word_link.source,
            is_editable=payload.word_link.is_editable,
            order_index=payload.word_link.order_index,
        )
        db_store.create_word_link(word)

    # 5. Tạo group
    group = TimestampLinkGroup(
        timestamp_anchor_id=anchor.id,
        chord_link_id=chord.id if chord else None,
        note_link_ids=note_ids,
        word_link_id=word.id if word else None,
        created_at=now,
        updated_at=now,
    )
    db_store.create_group(group, note_ids)

    full = db_store.get_group_full(group.id)
    return TimestampLinkGroupResponse(**full)


@app.put('/api/timestamp-links/{group_id}')
def update_timestamp_link(group_id: str, payload: TimestampLinkGroupUpdate):
    """Cập nhật nhóm liên kết (swap, drag, CRUD các thực thể con)."""
    existing = db_store.get_group_full(group_id)
    if not existing:
        raise HTTPException(status_code=404, detail='Nhóm liên kết không tồn tại')

    group = existing['group']
    if payload.chord_link_id is not None:
        group.chord_link_id = payload.chord_link_id
    if payload.word_link_id is not None:
        group.word_link_id = payload.word_link_id

    ok = db_store.update_group_links(
        group_id,
        chord_link_id=payload.chord_link_id,
        word_link_id=payload.word_link_id,
    )
    if not ok:
        raise HTTPException(status_code=404, detail='Không thể cập nhật nhóm')

    if payload.note_link_ids is not None:
        if len(payload.note_link_ids) > 2:
            raise HTTPException(status_code=400, detail='Tối đa 2 note trong nhóm')
        db_store.set_group_notes(group_id, payload.note_link_ids)

    full = db_store.get_group_full(group_id)
    return TimestampLinkGroupResponse(**full)


@app.delete('/api/timestamp-links/{group_id}')
def delete_timestamp_link(group_id: str):
    """Xóa nhóm liên kết (không xóa dữ liệu đầu vào âm thanh/MIDI/lời thô)."""
    ok = db_store.delete_group(group_id)
    if not ok:
        raise HTTPException(status_code=404, detail='Nhóm liên kết không tồn tại')
    return {'deleted': True, 'id': group_id}


@app.post('/api/timestamp-links/{group_id}/swap')
def swap_timestamp_links(group_id: str, req: SwapGroupsRequest):
    """Hoán đổi 2 nhóm liên kết trên timeline (cập nhật timestamp_seconds của anchor)."""
    entry_a = db_store.get_group_full(group_id)
    entry_b = db_store.get_group_full(req.group_id_b)
    if not entry_a or not entry_b:
        raise HTTPException(status_code=404, detail='Một trong hai nhóm không tồn tại')
    if not entry_a.get('anchor') or not entry_b.get('anchor'):
        raise HTTPException(status_code=400, detail='Một trong hai nhóm thiếu anchor')

    anchor_a = TimestampAnchor(**entry_a['anchor'])
    anchor_b = TimestampAnchor(**entry_b['anchor'])
    anchor_a.timestamp_seconds, anchor_b.timestamp_seconds = (
        anchor_b.timestamp_seconds,
        anchor_a.timestamp_seconds,
    )
    now = __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()
    anchor_a.updated_at = now
    anchor_b.updated_at = now
    db_store.update_anchor(anchor_a)
    db_store.update_anchor(anchor_b)
    db_store.update_group_links(group_id)
    db_store.update_group_links(req.group_id_b)

    full_a = db_store.get_group_full(group_id)
    full_b = db_store.get_group_full(req.group_id_b)
    return {
        'swapped': [group_id, req.group_id_b],
        'a': TimestampLinkGroupResponse(**full_a),
        'b': TimestampLinkGroupResponse(**full_b),
    }


@app.post('/api/timestamp-links/vocal-melody')
def mark_vocal_melody(req: VocalMelodyRequest):
    """Đánh dấu nốt vocal (confidence CAO NHẤT + volume LỚN NHẤT)."""
    groups = db_store.list_groups(audio_source_id=req.audio_id)
    candidates: list[NoteLink] = []
    for g in groups:
        candidates.extend(g.get('notes', []) or [])

    if not candidates:
        return {'marked': [], 'message': 'Không tìm thấy nốt cho audio này'}

    best_conf = max(candidates, key=lambda n: n.confidence)
    best_vol = max(candidates, key=lambda n: n.volume)
    marked_ids = {best_conf.id, best_vol.id}

    # Cập nhật is_vocal_melody cho các note được đánh dấu
    for g in groups:
        for n in g.get('notes', []) or []:
            if n.id in marked_ids and not n.is_vocal_melody:
                n.is_vocal_melody = True
                db_store.update_note_link(n)

    return {
        'marked': list(marked_ids),
        'confidence_threshold': req.confidence_threshold,
        'volume_threshold': req.volume_threshold,
        'total_candidates': len(candidates),
    }


def _session_api(action):
    try:
        return action()
    except SessionStoreError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.get('/api/sessions')
def list_local_sessions():
    # Session folders are portable SSOT. Reconcile them before rendering the
    # list so folders copied into the workspace appear without a manual sync.
    session_store.sync_from_folders()
    return {"sessions": session_store.list()}


@app.get('/api/sessions/trash')
def session_trash():
    from session_portable import list_trash
    return {'sessions': _session_api(lambda: list_trash(session_store))}


@app.post('/api/sessions/trash/{trash_id}/restore')
def restore_session_trash(trash_id: str):
    from session_portable import restore_session
    return _session_api(lambda: restore_session(session_store, trash_id))


@app.post('/api/sessions/import')
async def import_portable_session(file: UploadFile = File(...)):
    from session_portable import import_session, work_root, MAX_BYTES, MAX_METADATA
    path = work_root(session_store) / ('upload-' + str(uuid.uuid4()) + '.json')
    try:
        size = 0
        with path.open('wb') as stream:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES * 1.4 + MAX_METADATA:
                    raise HTTPException(413, 'Session JSON exceeds the import size limit')
                stream.write(chunk)
        return await run_in_threadpool(lambda: _session_api(lambda: import_session(session_store, path)))
    finally:
        path.unlink(missing_ok=True)


@app.get('/api/sessions/{session_id}/export')
def export_portable_session(session_id: str):
    from session_portable import export_session
    path = _session_api(lambda: export_session(session_store, session_id))
    return FileResponse(path, media_type='application/json', filename=f'kiam-{session_id}.json',
                        background=BackgroundTask(path.unlink, missing_ok=True))


@app.post('/api/sessions/{session_id}/export')
def prepare_portable_download(session_id: str):
    from session_portable import export_session
    path = _session_api(lambda: export_session(session_store, session_id))
    return {'downloadUrl': f'/api/session-downloads/{path.stem}', 'size': path.stat().st_size}


@app.get('/api/session-downloads/{token}')
def download_portable_session(token: str):
    from session_portable import work_root
    try:
        if str(uuid.UUID(token)) != token:
            raise ValueError()
    except ValueError:
        raise HTTPException(404, 'Download not found')
    path = work_root(session_store) / (token + '.json')
    if not path.is_file():
        raise HTTPException(404, 'Download expired; export again')
    return FileResponse(path, media_type='application/json', filename=f'kiam-session-{token}.json',
                        background=BackgroundTask(path.unlink, missing_ok=True))


@app.post('/api/sessions/{session_id}/duplicate')
def duplicate_portable_session(session_id: str):
    from session_portable import duplicate_session
    return _session_api(lambda: duplicate_session(session_store, session_id))


@app.get('/api/sessions/{session_id}/versions')
def list_session_versions(session_id: str):
    from session_portable import versions
    return {'versions': _session_api(lambda: versions(session_store, session_id))}


@app.post('/api/sessions/{session_id}/versions/{revision}/restore')
def restore_session_version(session_id: str, revision: int, payload: dict = Body(...)):
    from session_portable import restore_version
    return _session_api(lambda: restore_version(session_store, session_id, revision,
                                               payload.get('expectedRevision'), payload.get('commandId')))


@app.post('/api/sessions/sync')
def sync_local_session_folders():
    """Discover copied session-ID folders and refresh their local index."""
    result = session_store.sync_from_folders()
    return {"sync": result, "sessions": session_store.list()}


@app.post('/api/sessions')
def create_local_session(payload: dict = Body(...)):
    return _session_api(lambda: session_store.create(
        name=payload.get('name'), session_id=payload.get('id')
    ))


@app.get('/api/sessions/{session_id}')
def get_local_session(session_id: str):
    return _session_api(lambda: session_store.get(session_id))


@app.put('/api/sessions/{session_id}')
def rename_local_session(session_id: str, payload: dict = Body(...)):
    return _session_api(lambda: session_store.rename(session_id, payload.get('name', '')))


@app.delete('/api/sessions/{session_id}')
def delete_local_session(session_id: str):
    from session_portable import trash_session
    return _session_api(lambda: trash_session(session_store, session_id))


@app.put('/api/sessions/{session_id}/project')
def save_local_session_project(session_id: str, project: dict = Body(...),
                               expected_revision: Optional[int] = Header(None, alias='X-Project-Revision')):
    return _session_api(lambda: session_store.save_project(session_id, project, expected_revision))


@app.post('/api/sessions/{session_id}/commands')
def apply_session_command(session_id: str, payload: dict = Body(...)):
    return _session_api(lambda: session_store.apply_command(
        session_id, payload.get('expectedRevision'), payload.get('commandId'), payload.get('command')
    ))


@app.post('/api/sessions/{session_id}/reonset/propose')
def propose_reonset(session_id: str, payload: dict = Body(...)):
    from reonset import propose
    return _session_api(lambda: propose(session_store, session_id, payload))


_automatic_jobs = None


def automatic_jobs():
    global _automatic_jobs
    if _automatic_jobs is None:
        from automatic_jobs import AutomaticJobs
        _automatic_jobs=AutomaticJobs(session_store,WORK/'automatic-jobs')
    return _automatic_jobs


@app.post('/api/sessions/{session_id}/automatic')
def start_automatic_transcription(session_id: str,payload: dict = Body(...)):
    return _session_api(lambda: automatic_jobs().start(session_id,payload.get('mode','AUDIO')))


@app.get('/api/sessions/{session_id}/automatic')
def automatic_transcription_status(session_id: str):
    return _session_api(lambda: {'job':automatic_jobs().latest(session_id)})


@app.post('/api/lyrics/read')
async def read_lyrics_upload(file: UploadFile = File(...)):
    data=await file.read(10*1024*1024+1)
    if len(data)>10*1024*1024:raise HTTPException(422,'File lời tối đa 10 MB.')
    suffix=Path(file.filename or '').suffix.lower()
    try:
        if suffix=='.pdf':
            import io
            from pypdf import PdfReader
            pdf=PdfReader(io.BytesIO(data))
            if pdf.is_encrypted or len(pdf.pages)>100:raise ValueError('PDF cần không có mật khẩu và tối đa 100 trang.')
            text='\n'.join(page.extract_text() or '' for page in pdf.pages)
        elif suffix in ('.txt','.md'):
            text=data.decode('utf-8-sig')
        else:raise ValueError('Chọn file TXT, MD hoặc PDF có văn bản.')
        if not text.strip():raise ValueError('Không đọc được lời. Với PDF scan, hãy dán lời dạng văn bản.')
        if len(text)>50000:raise ValueError('Lời vượt giới hạn 50.000 ký tự.')
        return {'text':text,'name':file.filename}
    except (ValueError,UnicodeError) as error:raise HTTPException(422,str(error)) from error
    except Exception as error:raise HTTPException(422,'Không đọc được file lời; hãy kiểm tra file hoặc dán lời trực tiếp.') from error


@app.post('/api/sessions/{session_id}/inputs/{kind}')
async def save_local_session_input(session_id: str, kind: str, file: UploadFile = File(...)):
    data = await file.read()
    return _session_api(lambda: session_store.save_input(
        session_id, kind, file.filename or 'input', data,
        file.content_type or 'application/octet-stream'
    ))


@app.delete('/api/sessions/{session_id}/inputs/{kind}')
def delete_local_session_input(session_id: str, kind: str):
    _session_api(lambda: session_store.delete_input(session_id, kind))
    return {"deleted": True, "id": session_id, "kind": kind}


@app.put('/api/sessions/{session_id}/inputs/lyrics')
def save_local_session_lyrics(session_id: str, lyrics: str = Body(..., media_type='text/plain')):
    return _session_api(lambda: session_store.save_input(
        session_id, 'lyrics', 'source lyrics', lyrics.encode('utf-8'), 'text/markdown; charset=utf-8'
    ))


@app.get('/api/sessions/{session_id}/inputs/{kind}/file')
def get_local_session_input(session_id: str, kind: str):
    item = _session_api(lambda: session_store.get_input(session_id, kind))
    return FileResponse(item['path'], media_type=item['mimeType'], filename=item['name'])

@app.get('/')
def index():
    return FileResponse(ROOT / 'index.html')


@app.get('/api/piano/banks')
def list_piano_banks():
    return {'banks': piano_banks.list()}


@app.get('/api/piano/banks/{bank_id}')
def get_piano_bank(bank_id: str):
    try:
        return FileResponse(piano_banks.file(bank_id), media_type='application/octet-stream')
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post('/api/piano/banks')
async def import_piano_bank(file: UploadFile = File(...)):
    try:
        data = await file.read(MAX_BANK_BYTES + 1)
        return await run_in_threadpool(piano_banks.import_bank, data, file.filename)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        await file.close()


app.mount('/static/assets', StaticFiles(directory=ROOT / 'assets'), name='assets')


@app.on_event('startup')
def migrate_legacy_session_folders():
    automatic_jobs()
    result = session_store.migrate_legacy_folders()
    if result['moved'] or result['skipped']:
        print(f"Session folder migration: moved={result['moved']} skipped={result['skipped']}")
