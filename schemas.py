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
import base64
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
from pydantic import BaseModel, Field, ConfigDict, field_serializer, field_validator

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
    needs_review: bool = Field(default=False, description="Pitch segmentation needs listening review")
    reviewReasons: list[str] = Field(default_factory=list, description="Reasons retained from pitch segmentation")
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
    midiTimingShiftSeconds: float = Field(default=0.0, description="Constant timing correction applied to supplied MIDI notes, in seconds")
    midiTimingConfidence: float = Field(default=0.0, ge=0.0, le=1.0, description="Pitch-match confidence for the MIDI/audio timing correction")
    midiTimingMatchedFrames: int = Field(default=0, ge=0, description="Voiced pitch frames used to estimate MIDI/audio timing")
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
    ``note_id`` links to the primary NoteEvent; ``note_ids`` also records
    continuation notes for a melisma. ``None`` = unassigned (reported in
    AnalysisResponse.unassigned_syllables, never dropped).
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
    note_ids: list[str] = Field(default_factory=list, description="All NoteEvent IDs in this word's one- or two-note frame")
    unassigned: bool = Field(default=False, description="True when no note was left for it")


class ChordSymbol(BaseModel):
    """Ordered harmonic flow event anchored to a note/bar position."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    startSample: int = Field(ge=0, description="Position in samples @ project SR")
    endSample: Optional[int] = Field(default=None, ge=0)
    startBeat: Optional[float] = Field(default=None, ge=0)
    durationBeats: Optional[float] = Field(default=None, gt=0)
    arrangementVersion: Optional[int] = None
    isBlank: bool = False
    symbol: str = Field(default='', description="e.g. 'Am7', 'Gmaj7', 'F'")
    source: str = Field(default='ENGINE', description="Origin: USER_REFERENCE, SHEETSAGE2, or ENGINE")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    authoritative: bool = Field(default=False, description="User-supplied chord reference takes precedence over model candidates")
    flowOrder: Optional[int] = Field(default=None, ge=0, description="Chronological order in the canonical chord flow")
    anchorNoteId: Optional[str] = Field(default=None, description="MIDI note event this chord change is aligned with")
    manualPosition: bool = Field(default=False, description="Keep the user's adjusted note/bar placement during lyric resync")
    sourceRefKey: Optional[str] = Field(default=None, description="Stable link to a chord marker in supplied lyrics")
    authority: Optional[str] = Field(default=None, description="USER_REFERENCE or USER_EDIT")
    lyricPhraseId: Optional[str] = None
    lyricPhraseOrder: Optional[int] = None
    lyricSectionId: Optional[str] = None
    lyricMarkerIndex: Optional[int] = None
    lyricSyllableId: Optional[str] = None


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
    createdAt: int = Field(default_factory=lambda: int(__import__('time').time() * 1000))
    updatedAt: int = Field(default_factory=lambda: int(__import__('time').time() * 1000))


# ---------------------------------------------------------------------------
# Top-level response — same shape for all /api/analyze* endpoints
# ---------------------------------------------------------------------------

class AnalysisResponse(BaseModel):
    model_config = ConfigDict(extra='ignore')
    schema_version: int = Field(default=3, description="v3: syllables may link to multiple notes for melisma")
    source: AudioMeta
    project: Optional[ProjectMeta] = None
    pipeline: PipelineInfo
    notes: list[NoteEvent]
    pitch_evidence: list[NoteEvent] = Field(default_factory=list,
        description="Unresolved pitch fragments; retained for review, excluded from playable notes")
    quality: QualityMetrics
    syllables: list[LyricSyllable] = Field(default_factory=list, description="V5.4: aligned syllables (SSOT, same data as NoteEvent.lyric)")
    lyric_warnings: list[str] = Field(default_factory=list, description="V5.4: normalise/align warnings (dropped chars, repeats, melisma tail)")
    unassigned_syllables: list[str] = Field(default_factory=list, description="V5.4: syllable texts with no note left — review by hand, never dropped silently")
    lyric_method: Optional[str] = Field(default=None, description="V5.4: how lyrics were aligned (DRAFT time-based, no forced-aligner ML)")
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    server_version: str = '5.4.0'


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
    server_version: str = '5.4.0'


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
    engine: str = 'ScoreLocal V5.4 local'
    server_version: str = '5.4.0'


# =============================================================================
# SheetSage2 entities (V5.4, parallel engine alongside BS-RoFormer + RMVPE)
# =============================================================================

class SheetSage2Note(BaseModel):
    """One melody note from SheetSage2. Track 0 = vocal, Track 1 = instrumental."""
    model_config = ConfigDict(extra='ignore')
    startSample: int = Field(ge=0)
    endSample: int = Field(ge=0)
    midi: int = Field(ge=0, le=127)
    track: int = Field(default=0, ge=0, le=1, description="0 = vocal melody, 1 = instrumental melody")
    source: str = Field(default='vocal', description="'vocal' or 'instrumental'")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class SheetSage2Chord(BaseModel):
    """Chord change detected by SheetSage2, positioned by sample."""
    model_config = ConfigDict(extra='ignore')
    startSample: int = Field(ge=0)
    symbol: str = Field(default='', description="e.g. 'Am7', 'Gmaj7', 'F'")
    key: str = Field(default='', description="Local key at this chord (for enharmonic spelling)")


class SheetSage2Key(BaseModel):
    """Key signature change detected by SheetSage2."""
    model_config = ConfigDict(extra='ignore')
    startSample: int = Field(ge=0)
    key: str = Field(default='C', description="e.g. 'C', 'Em', 'Gm'")


class SheetSage2Structure(BaseModel):
    """Structure section (verse, chorus, bridge, etc.) detected by SheetSage2."""
    model_config = ConfigDict(extra='ignore')
    startSample: int = Field(ge=0)
    section: str = Field(default='', description="e.g. 'Verse', 'Chorus', 'Bridge', 'Intro'")


class SheetSage2Beat(BaseModel):
    """Beat / downbeat event from SheetSage2 rhythm detection."""
    model_config = ConfigDict(extra='ignore')
    time: float = Field(ge=0.0, description="Time in seconds")
    meter: list[int] = Field(default_factory=lambda: [4, 4], description="[numerator, denominator]")
    eighth_position: Optional[int] = Field(default=None, description="Eighth-note position in bar")


class SheetSage2Response(BaseModel):
    """Full SheetSage2 transcription response — parallel to AnalysisResponse."""
    model_config = ConfigDict(extra='ignore')
    schema_version: str = Field(default='5.4')
    engine: str = Field(default='SheetSage2 (MERT-v2-FullSong)')
    source_name: str = Field(default='', description="Original audio filename")
    duration_seconds: float = Field(ge=0.0)
    sample_rate: int = Field(default=24000)
    bpm: float = Field(ge=0, default=120.0)
    bpm_confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    meter: str = Field(default='4/4')
    key: str = Field(default='C')
    melody_notes: list[SheetSage2Note] = Field(default_factory=list)
    chord_changes: list[SheetSage2Chord] = Field(default_factory=list)
    key_changes: list[SheetSage2Key] = Field(default_factory=list)
    structure_sections: list[SheetSage2Structure] = Field(default_factory=list)
    beats: list[SheetSage2Beat] = Field(default_factory=list)
    abc: str = Field(default='', description="ABC notation text")
    midi: bytes = Field(default=b'', description="MIDI bytes (SMF Type 1)")
    playback: dict = Field(default_factory=dict)
    events: list[dict] = Field(default_factory=list, description="Raw decoded SheetSage2 events")
    vocal_note_count: int = Field(default=0, ge=0)
    instrumental_note_count: int = Field(default=0, ge=0)
    elapsed_seconds: float = Field(default=0.0, ge=0.0)
    warnings: list[str] = Field(default_factory=list)
    engine_note: str = Field(
        default='SheetSage2 transcription ran 100% locally on MERT-v2-FullSong. Audio never uploaded.',
    )

    @field_serializer('midi', when_used='json')
    def serialize_midi(self, value: bytes) -> str:
        """Expose binary SMF as JSON-safe base64."""
        return base64.b64encode(value).decode('ascii')


# =============================================================================
# Whisper Vietnamese lyrics entities (V5.4)
# =============================================================================

class WhisperWord(BaseModel):
    """One word with timestamp from Whisper."""
    model_config = ConfigDict(extra='ignore')
    start: float = Field(ge=0.0, description="Start time in seconds")
    end: float = Field(ge=0.0, description="End time in seconds")
    word: str = Field(default='', description="Word text")


class WhisperSegment(BaseModel):
    """One segment (phrase/sentence) with words."""
    model_config = ConfigDict(extra='ignore')
    start: float = Field(ge=0.0)
    end: float = Field(ge=0.0)
    text: str = Field(default='')
    words: list[WhisperWord] = Field(default_factory=list)


class WhisperResponse(BaseModel):
    """Whisper Vietnamese lyrics transcription response."""
    model_config = ConfigDict(extra='ignore')
    schema_version: str = Field(default='5.4')
    engine: str = Field(default='Whisper-small (Vietnamese lyrics)')
    source_name: str = Field(default='')
    language: str = Field(default='vi')
    text: str = Field(default='', description="Full transcription text")
    segments: list[WhisperSegment] = Field(default_factory=list)
    total_words: int = Field(default=0, ge=0)
    duration_seconds: float = Field(ge=0.0, default=0.0)
    elapsed_seconds: float = Field(ge=0.0, default=0.0)
    engine_note: str = Field(
        default='Whisper-small Vietnamese lyrics transcription ran 100% locally. Audio never uploaded.',
    )


# =============================================================================
# Combined response (SheetSage2 + Whisper)
# =============================================================================

class CombinedResponse(BaseModel):
    """SheetSage2 music + Whisper lyrics combined into one SSOT response."""
    model_config = ConfigDict(extra='ignore')
    schema_version: str = Field(default='5.4')
    source_name: str = Field(default='')
    duration_seconds: float = Field(ge=0.0, default=0.0)
    sample_rate: int = Field(default=24000)
    bpm: float = Field(ge=0, default=120.0)
    meter: str = Field(default='4/4')
    key: str = Field(default='C')
    melody_notes: list[SheetSage2Note] = Field(default_factory=list)
    chord_changes: list[SheetSage2Chord] = Field(default_factory=list)
    key_changes: list[SheetSage2Key] = Field(default_factory=list)
    structure_sections: list[SheetSage2Structure] = Field(default_factory=list)
    beats: list[SheetSage2Beat] = Field(default_factory=list)
    abc: str = Field(default='')
    midi: bytes = Field(default=b'')
    whisper_text: str = Field(default='')
    whisper_segments: list[WhisperSegment] = Field(default_factory=list)
    whisper_language: str = Field(default='vi')
    engine_note: str = Field(
        default='SheetSage2 + Whisper ran 100% locally. Audio never uploaded.',
    )

    @field_serializer('midi', when_used='json')
    def serialize_midi(self, value: bytes) -> str:
        """Expose binary SMF as JSON-safe base64."""
        return base64.b64encode(value).decode('ascii')


# =============================================================================
# Timestamp-linked Chords / Notes / Words (Khối C — V5.4)
# =============================================================================

class TimestampAnchor(BaseModel):
    """Neo trung tâm trên timeline. timestamp_seconds readonly sau khi tạo."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp_seconds: float = Field(ge=0.0, description="Vị trí giây trên timeline audio")
    audio_source_id: str = Field(description="ID nguồn âm thanh gắn với neo này")
    created_at: str = Field(default_factory=lambda: __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())


class ChordLink(BaseModel):
    """Hợp âm gắn với một TimestampAnchor."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp_anchor_id: str = Field(description="ID neo thời gian chứa hợp âm này")
    symbol: str = Field(default='', description="Ký hiệu hợp âm, ví dụ 'Am7', 'Gmaj7', 'F'")
    source: Literal['LYRICS_TEXT', 'AUDIO_DETECT', 'USER_EDIT'] = Field(default='USER_EDIT')
    is_editable: bool = Field(default=True)
    order_index: int = Field(default=0, ge=0)


class NoteLink(BaseModel):
    """Nốt nhạc gắn với một TimestampAnchor (tối đa 2 note cùng slur_group nếu luyến)."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp_anchor_id: str = Field(description="ID neo thời gian chứa nốt này")
    midi: int = Field(ge=0, le=127, description="Số MIDI nốt (C-1=0, C4=60)")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    volume: float = Field(default=0.0, ge=0.0, le=1.0, description="RMS volume 0-1")
    is_vocal_melody: bool = Field(default=False)
    slur_group_id: Optional[str] = Field(default=None, description="Nhóm luyến nếu có; 2 note cùng nhóm → luyến")
    is_editable: bool = Field(default=True)
    order_index: int = Field(default=0, ge=0)


class WordLink(BaseModel):
    """Từ / âm tiết lời bài hát gắn với một TimestampAnchor."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp_anchor_id: str = Field(description="ID neo thời gian chứa từ này")
    text: str = Field(default='', description="Nội dung từ / âm tiết")
    source: Literal['USER_PASTE', 'WHISPER', 'ALIGN_HEURISTIC'] = Field(default='USER_PASTE')
    is_editable: bool = Field(default=True)
    order_index: int = Field(default=0, ge=0)


class TimestampLinkGroup(BaseModel):
    """Nhóm liên kết trung tâm: một neo kèm theo hợp âm / nốt / từ tại cùng thời điểm."""
    model_config = ConfigDict(extra='ignore')
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp_anchor_id: str = Field(description="ID neo thời gian gốc của nhóm")
    chord_link_id: Optional[str] = Field(default=None, description="ID hợp âm trong nhóm (tùy chọn)")
    note_link_ids: list[str] = Field(default_factory=list, description="Tối đa 2 ID nốt; nếu 2 note phải cùng slur_group_id")
    word_link_id: Optional[str] = Field(default=None, description="ID từ trong nhóm (tùy chọn)")
    created_at: str = Field(default_factory=lambda: __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())


# ---------------------------------------------------------------------------
# Request / response bodies for timestamp-links endpoints
# ---------------------------------------------------------------------------

class TimestampAnchorCreate(BaseModel):
    timestamp_seconds: float = Field(ge=0.0)
    audio_source_id: str


class ChordLinkCreate(BaseModel):
    timestamp_anchor_id: str
    symbol: str = Field(default='')
    source: Literal['LYRICS_TEXT', 'AUDIO_DETECT', 'USER_EDIT'] = Field(default='USER_EDIT')
    is_editable: bool = Field(default=True)
    order_index: int = Field(default=0, ge=0)


class NoteLinkCreate(BaseModel):
    timestamp_anchor_id: str
    midi: int = Field(ge=0, le=127)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    volume: float = Field(default=0.0, ge=0.0, le=1.0)
    is_vocal_melody: bool = Field(default=False)
    slur_group_id: Optional[str] = Field(default=None)
    is_editable: bool = Field(default=True)
    order_index: int = Field(default=0, ge=0)


class WordLinkCreate(BaseModel):
    timestamp_anchor_id: str
    text: str = Field(default='')
    source: Literal['USER_PASTE', 'WHISPER', 'ALIGN_HEURISTIC'] = Field(default='USER_PASTE')
    is_editable: bool = Field(default=True)
    order_index: int = Field(default=0, ge=0)


class TimestampLinkGroupCreate(BaseModel):
    timestamp_anchor_id: str
    chord_link: Optional[ChordLinkCreate] = None
    note_links: list[NoteLinkCreate] = Field(default_factory=list)
    word_link: Optional[WordLinkCreate] = None


class TimestampLinkGroupUpdate(BaseModel):
    chord_link_id: Optional[str] = None
    note_link_ids: Optional[list[str]] = None
    word_link_id: Optional[str] = None
    chord: Optional[ChordLinkCreate] = None
    notes: Optional[list[NoteLinkCreate]] = None
    word: Optional[WordLinkCreate] = None


class SwapGroupsRequest(BaseModel):
    group_id_a: str
    group_id_b: str


class VocalMelodyRequest(BaseModel):
    audio_id: str
    confidence_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    volume_threshold: float = Field(default=0.5, ge=0.0, le=1.0)


class TimestampLinkGroupResponse(BaseModel):
    """Độ mở rộng: nhóm liên kết kèm theo chi tiết các thực thể con."""
    group: TimestampLinkGroup
    anchor: TimestampAnchor
    chord: Optional[ChordLink] = None
    notes: list[NoteLink] = Field(default_factory=list)
    word: Optional[WordLink] = None

