"""
ScoreLocal — Shared I/O Schemas (Pydantic v2)
=============================================

Single source of truth for all analysis endpoints.
All endpoints (/api/analyze, /api/analyze/midi, /api/analyze/stem)
return the same AnalysisResponse shape so the frontend has ONE renderer.

Robustness:
- Tolerant MIDI parsing (handles SUNO's invalid key=16 sharps)
- Strict validation on output (frontend won't break on bad data)
- Backward compatible: extra fields ignored, missing optional fields defaulted
"""
from __future__ import annotations
import json
import math
import platform
import shutil
import subprocess
import uuid
from enum import Enum
from pathlib import Path
from typing import Optional, Literal

import numpy as np
from pydantic import BaseModel, Field, ConfigDict, field_validator

# ---------------------------------------------------------------------------
# NoteEvent — canonical entity (SSOT)
# ---------------------------------------------------------------------------

class NoteEvent(BaseModel):
    """One note in the score. All views (SVG, MIDI, MusicXML, PDF) project from this."""
    model_config = ConfigDict(extra='ignore')

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    startSample: int = Field(ge=0, description="Absolute sample @ project SR")
    endSample: int = Field(ge=0, description="Absolute sample @ project SR")
    midi: int = Field(ge=0, le=127, description="MIDI note number (C-1=0, C4=60)")
    pitchCents: float = Field(default=0.0, ge=-50.0, le=50.0, description="Deviation from equal temperament in cents")
    confidence: float = Field(ge=0.0, le=1.0, description="ML or MIDI-derived confidence")
    lyric: str = Field(default='', description="Attached syllable; empty = melisma/vocalise")
    source: Literal['AI_DRAFT', 'MIDI_IMPORT', 'STEM_ANALYSIS', 'USER_EDIT'] = 'AI_DRAFT'
    velocity: int = Field(default=80, ge=0, le=127, description="MIDI velocity (1-127)")
    channel: int = Field(default=0, ge=0, le=15, description="MIDI channel (0-15)")
    createdAt: int = Field(default_factory=lambda: int(__import__('time').time() * 1000))
    updatedAt: int = Field(default_factory=lambda: int(__import__('time').time() * 1000))

    # --- V5.5 expressive notation (specs.md §9.2a) -------------------------
    tier: Literal['certain', 'probable', 'uncertain'] = Field(
        default='certain',
        description="Evidence tier: certain = corroborated/clean, probable = single "
                    "backend, uncertain = review before trusting")
    reason: str = Field(default='', description="Why the tier is what it is (short, human)")
    vibratoCents: float = Field(default=0.0, ge=0.0, description="Measured vibrato depth (10-90 p2p cents)")
    vibratoRate: float = Field(default=0.0, ge=0.0, description="Measured vibrato rate (Hz)")
    slideFromMidi: Optional[float] = Field(default=None, description="Slide start pitch (glide into this note)")
    slideToMidi: Optional[float] = Field(default=None, description="Slide target pitch")
    kind: Literal['note', 'slide'] = Field(default='note', description="'slide' = portamento event")
    scoop: bool = Field(default=False, description="Short glide into this note (belongs to it, not a note)")
    repeated: bool = Field(default=False, description="Same pitch re-articulated after a dip (energy + onset evidence)")
    isRest: bool = Field(default=False, description="Rest event (no sung pitch) — editable like any other entity")
    rawStartSample: Optional[int] = Field(default=None, description="Pre-quantisation onset (expressive timing kept)")
    rawEndSample: Optional[int] = Field(default=None, description="Pre-quantisation offset")
    verse: int = Field(default=0, ge=0, description="0 = lyric line 1, 1 = line 2 (repeated melodies get their own words)")

    @field_validator('endSample')
    @classmethod
    def end_after_start(cls, v: int, info) -> int:
        if 'startSample' in info.data and v <= info.data['startSample']:
            raise ValueError(f'endSample ({v}) must be > startSample ({info.data["startSample"]})')
        return v


# ---------------------------------------------------------------------------
# Audio source metadata
# ---------------------------------------------------------------------------

class AudioMeta(BaseModel):
    model_config = ConfigDict(extra='ignore')
    duration: float = Field(ge=0, description="Duration in seconds")
    sampleRate: int = Field(ge=8000, description="Sample rate in Hz")
    channels: int = Field(ge=1, le=8, description="Channel count")
    codec: Optional[str] = None
    bitrateKbps: Optional[int] = None
    bitDepth: Optional[int] = None
    sha256: Optional[str] = None


# ---------------------------------------------------------------------------
# Analysis result envelope
# ---------------------------------------------------------------------------

class PipelineInfo(BaseModel):
    model_config = ConfigDict(extra='ignore')
    separator: str = Field(description="e.g. 'BS-RoFormer', 'pre-separated', 'none'")
    separatorModel: Optional[str] = None
    pitchEngine: str = Field(description="e.g. 'RMVPE ONNX', 'MIDI-direct'")
    bpm: float = Field(ge=0, description="Detected or MIDI tempo")
    bpmConfidence: float = Field(ge=0.0, le=1.0)
    meter: str = Field(default='4/4', description="Time signature, e.g. '4/4', '3/4'")
    key: Optional[str] = Field(default=None, description="Detected key signature, e.g. 'C', 'Gm'")
    engineNote: str = Field(
        default='All inference ran on localhost. Audio never uploaded.',
        description="User-facing privacy/attribution note"
    )


class QualityMetrics(BaseModel):
    model_config = ConfigDict(extra='ignore')
    draft_allowed: bool
    mean_confidence: float = Field(ge=0.0, le=1.0)
    note_count: int = Field(ge=0)
    low_confidence_count: int = Field(ge=0)
    voiced_seconds: float = Field(ge=0.0)


# ---------------------------------------------------------------------------
# Project metadata — SSOT for song info (composer, tags, title, tempo map)
# ---------------------------------------------------------------------------

class TempoChange(BaseModel):
    """Một điểm thay đổi tempo trên timeline (sample-based)."""
    model_config = ConfigDict(extra='ignore')
    startSample: int = Field(ge=0, description="Vị trí mẫu bắt đầu áp dụng tempo này")
    bpm: float = Field(ge=20, le=400, description="Tempo tại điểm này (BPM)")
    updatedAt: int = Field(default_factory=lambda: int(__import__('time').time() * 1000))


class LyricSyllable(BaseModel):
    """One singable syllable (V5.4, R2/R3). SSOT for lyrics everywhere.

    ``text`` = display form (original spelling, punctuation kept);
    ``align_text`` = normalised form used for matching/export.
    ``note_id`` links to the NoteEvent carrying it; ``None`` = unassigned
    (reported in AnalysisResponse.unassigned_syllables, never dropped).
    """
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    text: str = Field(default='', description="Display form (original)")
    align_text: str = Field(default='', description="Normalised form for matching")
    order: int = Field(default=0, ge=0)
    section: str = Field(default='', description="Section label, e.g. 'Verse'")
    syllabic: str = Field(default='single', description="MusicXML syllabic: single|begin|middle|end")
    elision: bool = Field(default=False, description="Joined to next syllable (+ / ‿)")
    extend: bool = Field(default=False, description="Melisma: held over following notes")
    vocalise: bool = Field(default=False, description="(ah)/(oh)/la — sung sound, not a word")
    needs_review: bool = Field(default=False, description="Number/abbreviation — check by hand")
    note_id: Optional[str] = Field(default=None, description="NoteEvent.id carrying this syllable")
    unassigned: bool = Field(default=False, description="True when no note was left for it")


class ChordSymbol(BaseModel):
    """Chord above the staff (V5.4, R4). Positioned by sample, like a note."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    startSample: int = Field(ge=0, description="Position in samples @ project SR")
    symbol: str = Field(default='', description="e.g. 'Am7', 'Gmaj7', 'F'")


class DynamicMark(BaseModel):
    """Dynamics marking (V5.4, R4): mp, f, cresc. etc., positioned by sample."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    startSample: int = Field(ge=0, description="Position in samples @ project SR")
    marking: str = Field(default='mp', description="e.g. 'pp','p','mp','mf','f','ff'")


class ProjectMeta(BaseModel):
    """Thông tin dự án — SSOT cho metadata bài hát."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str = Field(default='Untitled', description="Tên bài hát")
    subtitle: str = Field(default='', description="Tiêu đề phụ (V5.4)")
    composer: str = Field(default='', description="Tác giả / nghệ sĩ")
    lyricist: str = Field(default='', description="Người viết lời (V5.4)")
    tags: list[str] = Field(default_factory=list, description="Tags phân loại (ví dụ: pop, ballad, V-pop)")
    meter: str = Field(default='4/4', description="Chỉ meters time signature, e.g. '4/4', '3/4'")
    key: Optional[str] = Field(default=None, description="Khóa nhạc, e.g. 'C', 'Em'")
    tempoMap: list[TempoChange] = Field(default_factory=list, description="Bản đồ tempo thay đổi theo thời gian")
    chords: list[ChordSymbol] = Field(default_factory=list, description="Hợp âm trên khuông nhạc (V5.4)")
    dynamics: list[DynamicMark] = Field(default_factory=list, description="Dấu dynamics (V5.4)")
    sections: list[SectionSpan] = Field(default_factory=list, description="Cấu trúc bài (V5.5, Sheet Sage 2)")
    createdAt: int = Field(default_factory=lambda: int(__import__('time').time() * 1000))
    updatedAt: int = Field(default_factory=lambda: int(__import__('time').time() * 1000))


# ---------------------------------------------------------------------------
# Top-level response — same shape for all /api/analyze* endpoints
# ---------------------------------------------------------------------------

class LyricsInfo(BaseModel):
    """V5.5: where the words came from and how sure we are (R8)."""
    model_config = ConfigDict(extra='ignore')
    source: Literal['whisper', 'sheetsage2', 'manual', 'none'] = 'none'
    model: Optional[str] = None
    language: str = 'vi'
    text: str = ''
    timed: bool = Field(default=False, description="True when the syllables carry real audio timing")
    warnings: list[str] = Field(default_factory=list)


class MelodyEvidence(BaseModel):
    """V5.5: summary of the evidence the notes were reconstructed from.

    Kept on the response so a reviewer can see *why* a note exists and which
    backend produced it — specs.md §9.2a requires the raw evidence to stay
    available next to the notation.
    """
    model_config = ConfigDict(extra='ignore')
    pitchBackend: str = 'yin'
    backendsAvailable: dict[str, bool] = Field(default_factory=dict)
    frameHopSec: float = 0.01
    voicedRatio: float = 0.0
    segments: int = 0
    slideCount: int = 0
    vibratoCount: int = 0
    repeatedCount: int = 0
    scoopCount: int = 0
    restCount: int = 0
    uncertainCount: int = 0
    tier_counts: dict[str, int] = Field(default_factory=dict)
    sheetsage: dict = Field(default_factory=dict, description="Sheet Sage 2 summary (available/reason/chords/sections)")
    sheetsageAgreement: Optional[float] = Field(default=None, description="Fraction of events Sheet Sage 2 corroborates")
    qcBpmError: Optional[float] = Field(default=None, description="Self QCs: |bpm/2 - bpm| if half-time was likely")
    warnings: list[str] = Field(default_factory=list)


class AnalysisResponse(BaseModel):
    model_config = ConfigDict(extra='ignore')
    schema_version: int = Field(default=3, description="v3: V5.5 melody evidence, rests, chords from Sheet Sage 2, lyric provenance")
    source: AudioMeta
    project: Optional[ProjectMeta] = None
    pipeline: PipelineInfo
    notes: list[NoteEvent]
    quality: QualityMetrics
    syllables: list[LyricSyllable] = Field(default_factory=list, description="V5.4: aligned syllables (SSOT, same data as NoteEvent.lyric)")
    lyric_warnings: list[str] = Field(default_factory=list, description="V5.4: normalise/align warnings (dropped chars, repeats, melisma tail)")
    unassigned_syllables: list[str] = Field(default_factory=list, description="V5.4: syllable texts with no note left — review by hand, never dropped silently")
    lyric_method: Optional[str] = Field(default=None, description="V5.4: how lyrics were aligned (DRAFT time-based, no forced-aligner ML)")
    session_id: Optional[str] = Field(default=None, description="V5.5: 1 file = 1 session id (hash of the audio)")
    lyrics: Optional[LyricsInfo] = Field(default=None, description="V5.5: lyric provenance (whisper / sheetsage2 / manual)")
    melody: Optional[MelodyEvidence] = Field(default=None, description="V5.5: melody reconstruction evidence")
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    server_version: str = '5.5.0'


# ---------------------------------------------------------------------------
# Error response
# ---------------------------------------------------------------------------

class SectionSpan(BaseModel):
    """V5.5: song structure on the score (intro/verse/chorus...)."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    label: Literal['intro', 'verse', 'pre-chorus', 'chorus', 'post-chorus',
                   'bridge', 'solo', 'outro', 'unknown'] = 'unknown'
    startSample: int = Field(ge=0)
    endSample: int = Field(ge=0)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class ErrorCode(str, Enum):
    INVALID_INPUT = 'INVALID_INPUT'
    UNSUPPORTED_FORMAT = 'UNSUPPORTED_FORMAT'
    FFMPEG_MISSING = 'FFMPEG_MISSING'
    SEPARATOR_MISSING = 'SEPARATOR_MISSING'
    RMVPE_MISSING = 'RMVPE_MISSING'
    MODEL_MISSING = 'MODEL_MISSING'
    MIDI_PARSE_ERROR = 'MIDI_PARSE_ERROR'
    SEPARATION_FAILED = 'SEPARATION_FAILED'
    PITCH_FAILED = 'PITCH_FAILED'
    NO_VOICED_FRAMES = 'NO_VOICED_FRAMES'
    INTERNAL_ERROR = 'INTERNAL_ERROR'


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra='ignore')
    schema_version: int = 1
    error: ErrorCode
    message: str
    detail: Optional[str] = None
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    server_version: str = '5.5.0'


# ---------------------------------------------------------------------------
# Health response
# ---------------------------------------------------------------------------

class HealthChecks(BaseModel):
    model_config = ConfigDict(extra='ignore')
    ffmpeg: bool
    ffprobe: bool
    audio_separator: bool
    rmvpe: bool
    # --- V5.5 capabilities (see /api/health.capabilities) -----------------
    sheetsage: bool = Field(default=False, description="Sheet Sage 2 weights + deps present")
    whisper: bool = Field(default=False, description="Vietnamese Whisper checkpoint cached")
    yin: bool = Field(default=True, description="numpy YIN backend (always available)")
    pitchBackend: str = Field(default='yin', description="Backend that will be used by default")
    onnxProviders: list[str] = Field(default_factory=list)
    torchVersion: Optional[str] = None
    cudaAvailable: bool = False
    mpsAvailable: bool = False
    gpuName: Optional[str] = None
    python: str = ''
    platform: str = ''


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra='ignore')
    schema_version: int = 1
    ok: bool
    ready: bool
    issues: list[str] = Field(default_factory=list)
    checks: HealthChecks
    engine: str = 'ScoreLocal V5.5 local'
    server_version: str = '5.5.0'
