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


class ProjectMeta(BaseModel):
    """Thông tin dự án — SSOT cho metadata bài hát."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str = Field(default='Untitled', description="Tên bài hát")
    composer: str = Field(default='', description="Tác giả / nghệ sĩ")
    tags: list[str] = Field(default_factory=list, description="Tags phân loại (ví dụ: pop, ballad, V-pop)")
    meter: str = Field(default='4/4', description="Chỉ meters time signature, e.g. '4/4', '3/4'")
    key: Optional[str] = Field(default=None, description="Khóa nhạc, e.g. 'C', 'Em'")
    tempoMap: list[TempoChange] = Field(default_factory=list, description="Bản đồ tempo thay đổi theo thời gian")
    createdAt: int = Field(default_factory=lambda: int(__import__('time').time() * 1000))
    updatedAt: int = Field(default_factory=lambda: int(__import__('time').time() * 1000))


# ---------------------------------------------------------------------------
# Top-level response — same shape for all /api/analyze* endpoints
# ---------------------------------------------------------------------------

class AnalysisResponse(BaseModel):
    model_config = ConfigDict(extra='ignore')
    schema_version: int = Field(default=1, description="Bump when response shape changes")
    source: AudioMeta
    project: Optional[ProjectMeta] = None
    pipeline: PipelineInfo
    notes: list[NoteEvent]
    quality: QualityMetrics
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    server_version: str = '5.3.0'


# ---------------------------------------------------------------------------
# Error response
# ---------------------------------------------------------------------------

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
    server_version: str = '5.3.0'


# ---------------------------------------------------------------------------
# Health response
# ---------------------------------------------------------------------------

class HealthChecks(BaseModel):
    model_config = ConfigDict(extra='ignore')
    ffmpeg: bool
    ffprobe: bool
    audio_separator: bool
    rmvpe: bool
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
    engine: str = 'ScoreLocal V5.3 local'
    server_version: str = '5.3.0'
