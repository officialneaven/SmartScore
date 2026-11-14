"""
ScoreLocal V5.5 — Multi-format Score Engine
============================================

Endpoints (all return AnalysisResponse, see schemas.py):
  GET  /api/health           - engine readiness + which engines are installed
  GET  /api/capabilities     - Sheet Sage 2 / Whisper / pitch backends + how to enable
  POST /api/analyze          - audio file (wav/mp3/flac) → vocal separate → pitch → notes
                               (V5.4 threshold segmenter; kept for mixes / old clients)
  POST /api/analyze/stem     - pre-separated vocal stem → pitch → notes (faster, no separation)
  POST /api/session/analyze  - V5.5 one-file-one-session: audio (stem or mix) →
                               melody events + tiers + rests + lyrics (Whisper / Sheet Sage 2)
                               + chords/sections (Sheet Sage 2) → editable score
  POST /api/analyze/midi     - MIDI file → notes directly (no ML)
                               (legacy path: V5.4 lyric aligner, not the V5.5 tiers)
  POST /api/analyze/sheetsage2 - audio → SheetSage2 (MERT-v2-FullSong) → melody + chords
                               + key + beats + structure (local checkpoints in models/)
  POST /api/analyze/whisper  - audio → Whisper-small Vietnamese → timed lyrics
  POST /api/analyze/combined - SheetSage2 + Whisper combined → score + Vietnamese lyrics
  POST /api/export/musicxml  - SSOT → MusicXML (rests, slides, lyric verses)
  POST /api/export/midi      - SSOT → SMF Type 1
  GET  /api/openapi.json     - auto-generated schema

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
from pathlib import Path
from typing import Optional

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
import pipeline_v55
import pitch_backends
import sheetsage_adapter
import lyrics_aligner
from export_musicxml import build_musicxml
from export_midi import build_midi

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'local_data'
MODELS = ROOT / 'models'
WORK.mkdir(exist_ok=True)
MODELS.mkdir(exist_ok=True)
app = FastAPI(
    title='ScoreLocal V5.5 Multi-format Engine',
    version='5.5.0',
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
        # Audit fix: the legacy /api/analyze* path still uses the V5.4
        # threshold segmenter — it must NOT advertise the V5.5 melody engine.
        pitchEngine='RMVPE ONNX (legacy V5.4 segmenter — use /api/session/analyze for V5.5 melody)',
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
    have_backends = pitch_backends.available_backends()
    ss_ok, _ss_reason = sheetsage_adapter.sheetsage_available()
    wx_ok = lyrics_aligner.whisper_available()
    checks = HealthChecks(
        ffmpeg=have('ffmpeg'),
        ffprobe=have('ffprobe'),
        audio_separator=have_separator(),
        rmvpe=importlib.util.find_spec('rmvpe_onnx') is not None,
        sheetsage=ss_ok,
        whisper=wx_ok,
        yin=True,
        pitchBackend=pitch_backends.resolve_backend(),
        python=sys.version.split()[0],
        platform=platform.platform(),
    )
    if not checks.ffmpeg or not checks.ffprobe:
        # ffmpeg is only needed for mp3/m4a decoding; wav/flac decode with
        # soundfile, so this is a capability warning, not a blocker (V5.5).
        issues.append('FFmpeg/ffprobe missing (mp3/m4a decoding unavailable)')
    if not checks.audio_separator:
        issues.append('audio-separator missing (mix separation unavailable; '
                      'upload a pre-separated vocal stem instead)')
    if not checks.rmvpe:
        issues.append(f'rmvpe-onnx missing (melody falls back to '
                      f'{checks.pitchBackend})')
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



def _has_module(name: str) -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _weights_present(path: Path) -> bool:
    """True only for real weights — a Git LFS pointer file is ~130 bytes."""
    try:
        return path.exists() and path.stat().st_size > 10_000_000
    except OSError:
        return False


@app.get('/api/capabilities')
def capabilities():
    """What this install can do, and the exact command to enable the rest.

    The UI shows this so "Sheet Sage 2 is not installed" is never a mystery
    (specs.md V5.5 work package 7: evidence-based status, not claims).
    """
    backends = pitch_backends.available_backends()
    ss_ok, ss_reason = sheetsage_adapter.sheetsage_available()
    wx_ok = lyrics_aligner.whisper_available()
    return {
        'version': '5.5.0',
        'pitchBackends': backends,
        'pitchBackendDefault': pitch_backends.resolve_backend(),
        # V5.5.1: the checkpoints ship in models/ (Git LFS). Say whether the
        # *weights* are here separately from whether the runtime is installed,
        # because those need different fixes (`git lfs pull` vs `pip install`).
        'sheetsage2': {
            'available': ss_ok,
            'reason': ss_reason,
            'weightsPresent': _weights_present(ROOT / 'models' / 'sheetsage2' / 'model.safetensors'),
            'model': sheetsage_adapter.SHEETSAGE_MODEL,
            'provides': ['melody notes (cross-check)', 'chords', 'structure', 'ABC lead sheet', 'lyric syllables'],
            'enable': ('git lfs pull && pip install -r requirements-sheetsage.txt'
                       if not _weights_present(ROOT / 'models' / 'sheetsage2' / 'model.safetensors')
                       else 'pip install -r requirements-sheetsage.txt'),
        },
        'whisperLyrics': {
            'available': wx_ok,
            'reason': ('ready' if wx_ok else
                       'transformers missing — pip install -r requirements-sheetsage.txt'
                       if not _has_module('transformers') else
                       'weights not usable — run `git lfs pull` (models/whisper)'),
            'weightsPresent': _weights_present(ROOT / 'models' / 'whisper' / 'model.safetensors'),
            'model': lyrics_aligner.WHISPER_MODEL,
            'language': 'vi',
            'enable': ('git lfs pull && pip install -r requirements-sheetsage.txt'
                       if not _weights_present(ROOT / 'models' / 'whisper' / 'model.safetensors')
                       else 'pip install -r requirements-sheetsage.txt'),
        },
        'yin': {'available': True, 'note': 'numpy fallback, always on — the demo floor, not the accuracy target'},
        'separator': {'available': have_separator(), 'note': 'only needed for full mixes (/api/analyze)'},
        'decoder': {
            'ffmpeg': have('ffmpeg'),
            'note': ('wav/flac/aiff decode with soundfile; mp3/m4a/aac need FFmpeg'
                     if not have('ffmpeg') else 'ffmpeg present — mp3/m4a/aac supported'),
            'formats': (['wav', 'flac', 'aiff', 'mp3', 'm4a', 'aac'] if have('ffmpeg')
                        else ['wav', 'flac', 'aiff']),
        },
    }


@app.post('/api/session/analyze', response_model=AnalysisResponse)
async def session_analyze(
    audio: UploadFile = File(...),
    lyrics: str = Form(''),
    lyric_source: str = Form('auto'),
    language: str = Form('vi'),
    meter: str = Form('4/4'),
    title: str = Form(''),
    composer: str = Form(''),
    pitch_backend: str = Form(''),
    use_sheetsage: bool = Form(True),
    use_whisper: bool = Form(True),
    # NOTE: booleans arrive as form strings ("true"/"false"). FastAPI's parser
    # turns "false" into False correctly; this endpoint deliberately keeps the
    # defaults True so an older client that omits them still gets chords.  
    separation: str = Form('none'),
):
    """V5.5 — one file in, one editable score out (1 file = 1 session).

    Unlike ``/api/analyze`` this endpoint never requires the vocal separator:
    upload a pre-separated vocal stem (or a clean single-voice recording) and
    the melody engine runs on it directly. Chords/structure and the Vietnamese
    lyric transcript are added when Sheet Sage 2 / Whisper are installed; the
    response always states which of those actually ran (``melody.sheetsage``,
    ``lyrics.source``) and never silently substitutes a guess.
    """
    job = WORK / str(uuid.uuid4())
    job.mkdir(parents=True)
    suffix = Path(audio.filename or '.wav').suffix.lower() or '.wav'
    inp = job / ('stem' + suffix)
    inp.write_bytes(await audio.read())
    # The UI shows a progress bar from the moment bytes are sent; record the
    # stages as they happen so a slow Sheet Sage 2 / Whisper pass is
    # explainable instead of looking like a hang (docs, not a spinner lie).
    progress_path = job / 'progress.jsonl'

    def _stage(stage: str, done: int, total: int = 5) -> None:
        try:
            with progress_path.open('a', encoding='utf-8') as fh:
                fh.write(json.dumps({'stage': stage, 'step': done, 'of': total}) + '\n')
        except Exception:
            pass

    _stage('decode', 1)
    opts = pipeline_v55.PipelineOptions(
        prefer_backend=(pitch_backend or None),
        lyrics=lyrics,
        lyric_source=lyric_source,
        language=language,
        meter=meter or '4/4',
        title=title or Path(audio.filename or '').stem,
        composer=composer,
        use_sheetsage=bool(use_sheetsage),
        use_whisper=bool(use_whisper),
        separation=separation or 'none',
    )
    try:
        _stage('melody+lyrics+harmony', 2)
        result = pipeline_v55.run_audio_pipeline(inp, opts)
        _stage('done', 5)
    except FileNotFoundError as e:
        raise http_error(ErrorCode.INVALID_INPUT, str(e), 400)
    except RuntimeError as e:
        msg = str(e).lower()
        code = ErrorCode.FFMPEG_MISSING if 'decode' in msg else ErrorCode.PITCH_FAILED
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        raise http_error(code, 'Session analysis failed', 503, detail)
    except Exception as e:  # noqa: BLE001
        detail = f'{type(e).__name__}: {e}'
        (job / 'engine_error.txt').write_text(detail, encoding='utf-8')
        raise http_error(ErrorCode.INTERNAL_ERROR, 'Session analysis failed', 503, detail)
    if not result.response.notes:
        raise http_error(ErrorCode.NO_VOICED_FRAMES,
                         'No pitched notes were found in this file',
                         422,
                         'Try a vocal stem, check the level, or use the MIDI ' 
                         'import endpoint for a symbolic file.')
    return result.response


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
        # Audit: a Git LFS stub / missing torch is an install problem, not a
        # crash — classify on the message the adapter actually produces.
        msg = str(e).lower()
        if any(k in msg for k in ('not found', 'lfs', 'torch', 'transformers',
                                  'missing', 'unavailable')):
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
        # Audit: a Git LFS stub / missing torch is an install problem, not a
        # crash — classify on the message the adapter actually produces.
        msg = str(e).lower()
        if any(k in msg for k in ('not found', 'lfs', 'torch', 'transformers',
                                  'missing', 'unavailable')):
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

@app.post('/api/export/musicxml')
async def export_musicxml_endpoint(analysis: AnalysisResponse):
    """AnalysisResponse JSON → MusicXML file (lyrics with syllabic/elision/extend)."""
    try:
        xml = build_musicxml(analysis)
    except Exception as e:
        raise http_error(ErrorCode.INTERNAL_ERROR, 'MusicXML export failed', 500,
                         f'{type(e).__name__}: {e}')
    name = ((analysis.project.title if analysis.project else '') or 'score')
    safe = ''.join(c if c.isalnum() or c in ('-', '_') else '_' for c in name) or 'score'
    return Response(
        content=xml.encode('utf-8'),
        media_type='application/vnd.recordare.musicxml+xml',
        headers={'Content-Disposition': f'attachment; filename="{safe}.musicxml"'},
    )


@app.post('/api/export/midi')
async def export_midi_endpoint(analysis: AnalysisResponse):
    """AnalysisResponse JSON → SMF Type 1 with lyric meta events (0x05)."""
    try:
        data = build_midi(analysis)
    except Exception as e:
        raise http_error(ErrorCode.INTERNAL_ERROR, 'MIDI export failed', 500,
                         f'{type(e).__name__}: {e}')
    name = ((analysis.project.title if analysis.project else '') or 'score')
    safe = ''.join(c if c.isalnum() or c in ('-', '_') else '_' for c in name) or 'score'
    return Response(
        content=data,
        media_type='audio/midi',
        headers={'Content-Disposition': f'attachment; filename="{safe}.mid"'},
    )


# ---------------------------------------------------------------------------
# Static UI
# ---------------------------------------------------------------------------

@app.get('/')
def index():
    return FileResponse(ROOT / 'index.html')


app.mount('/static', StaticFiles(directory=ROOT), name='static')
