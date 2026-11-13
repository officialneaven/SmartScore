"""
SmartScore V5.5 — The per-file pipeline ("1 file = 1 session")
==============================================================

One uploaded audio file (or one vocal stem) goes in; one editable score comes
out, together with the evidence behind it. This module is the single place
that knows the order of the steps, so the server endpoint, the test suite and
the command-line harness all exercise exactly the same code.

    decode → frame evidence → melody events (+tiers) → tempo → lyrics
           → Sheet Sage 2 (chords/sections/cross-check) → SSOT response

Contract notes
--------------
- Every step degrades: a missing Sheet Sage 2 or Whisper install removes an
  enrichment, never the score. ``pipeline.warnings`` says what was skipped.
- Nothing is invented to fill a quota: rests are real silences, chords only
  exist when Sheet Sage 2 produced them, and notes carry ``tier``/``reason``
  so the review queue is meaningful.
- "1 file = 1 session": all identifiers, timings and edits of the result
  belong to that file only. The session id is derived from the file hash so
  reopening the same audio re-attaches to the same work.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np

import audio_io
import lyrics_aligner
import melody_engine
import pitch_backends
import sheetsage_adapter
from schemas import (
    AnalysisResponse, AudioMeta, ChordSymbol, DynamicMark, LyricSyllable,
    MelodyEvidence, LyricsInfo, NoteEvent, PipelineInfo, ProjectMeta,
    QualityMetrics, SectionSpan, TempoChange,
)

SAMPLE_RATE_OUT = 44100
ANALYSIS_SR = 16000

__all__ = ["PipelineOptions", "SessionResult", "run_audio_pipeline", "session_id_for"]


@dataclass
class PipelineOptions:
    prefer_backend: Optional[str] = None    # sheetsage2 | rmvpe | pyin | yin
    lyrics: str = ""                        # pasted lyrics override the transcript
    lyric_source: str = "auto"              # auto | whisper | sheetsage2 | manual | none
    language: str = "vi"
    separation: str = "none"                # pre-separated stem by default
    meter: str = "4/4"
    title: str = "Untitled"
    composer: str = ""
    use_sheetsage: bool = True
    use_whisper: bool = True
    cpu_budget_sec: Optional[float] = None  # informational, kept for the UI
    backend_trace: list = field(default_factory=list)


@dataclass
class SessionResult:
    response: AnalysisResponse
    melody: melody_engine.MelodyResult
    sheetsage: sheetsage_adapter.SheetSageResult
    lyrics: lyrics_aligner.LyricsResult
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "response": self.response.model_dump(),
            "melody": self.melody.to_dict(),
            "sheetsage": self.sheetsage.to_dict(),
            "lyrics": self.lyrics.to_dict(),
            "warnings": self.warnings,
        }


def session_id_for(data_sha256: str, extra: str = "") -> str:
    """Stable session id from the audio hash (1 file = 1 session)."""
    h = hashlib.sha256((data_sha256 + "|" + extra).encode("utf-8")).hexdigest()
    return f"session-{h[:12]}"


def _tier_for(event: melody_engine.MelodyEvent, corroborated: bool,
              backend: str) -> tuple[str, str]:
    """Evidence tier + a one-line human reason.

    Tiers follow specs.md §9.2a: a note is *certain* only when the signal was
    clean or a second system agrees; single-backend guesses stay *probable*;
    anything the gate could not confirm is *uncertain* and lands in review.
    """
    reasons: list[str] = []
    tier = "certain"
    if event.confidence < 0.30:
        tier = "uncertain"
        reasons.append(f"low frame confidence ({event.confidence:.2f})")
    elif event.confidence < 0.55:
        tier = "probable"
        reasons.append(f"moderate confidence ({event.confidence:.2f})")
    if event.voiced_ratio < 0.85:
        tier = "uncertain" if tier == "uncertain" else "probable"
        reasons.append(f"{round((1 - event.voiced_ratio) * 100)}% unvoiced frames")
    if event.kind == "slide":
        reasons.append("glide read as a slide")
        if tier == "certain":
            tier = "probable"
    if backend == "yin":
        reasons.append("fallback pitch engine")
        if tier == "certain":
            tier = "probable"
    if corroborated:
        reasons.append("corroborated by Sheet Sage 2")
        if tier == "uncertain" and event.confidence >= 0.25:
            tier = "probable"
    elif tier == "certain" and backend in ("rmvpe", "sheetsage2", "pyin"):
        reasons.append(f"clean {backend} evidence")
    return tier, "; ".join(reasons[:3])


def run_audio_pipeline(
    path: str | Path,
    options: Optional[PipelineOptions] = None,
) -> SessionResult:
    """Analyse one audio file into one editable-score response."""
    opts = options or PipelineOptions()
    path = Path(path)
    warnings: list[str] = []

    # ---- 1. decode -------------------------------------------------------
    y16, sr16 = audio_io.load_mono(path, sr=ANALYSIS_SR)
    duration = float(len(y16) / sr16)

    # ---- 2. frame evidence ----------------------------------------------
    frames = audio_io.frame_signal(y16, sr16)

    # ---- 3. tempo --------------------------------------------------------
    bpm, bpm_conf = audio_io.estimate_tempo(frames["times"], frames["flux"])
    try:
        import librosa  # noqa: PLC0415 - optional, better estimate only
        y22, sr22 = librosa.load(str(path), sr=22050, mono=True)
        onset = librosa.onset.onset_strength(y=y22, sr=sr22)
        tempo = np.atleast_1d(librosa.feature.tempo(onset_envelope=onset, sr=sr22))
        t = float(np.median(tempo[np.isfinite(tempo)])) if tempo.size else bpm
        if t and 40 <= t <= 240:
            bpm = round(t if t >= 55 else t * 2, 2)
            bpm_conf = max(bpm_conf, 0.6)
    except Exception:  # noqa: BLE001 - numpy tempo is good enough
        pass

    # ---- 4. pitch evidence + melody reconstruction ------------------------
    track = pitch_backends.track_pitch(y16, sr16, backend=opts.prefer_backend)
    if track.backend != (opts.prefer_backend or track.backend):
        warnings.append(
            f"pitch backend '{opts.prefer_backend}' unavailable — used "
            f"'{track.backend}' ({track.detail.get('fallback_reason', 'not installed')})")
    melody = melody_engine.detect_melody(track, frames, sr16, bpm=bpm)
    warnings.extend(melody.warnings)

    # ---- 5. Sheet Sage 2: chords / structure / cross-check ---------------
    ssa = sheetsage_adapter.SheetSageResult(
        available=False, reason="disabled for this run")
    agreement = None
    corroborated_idx: set[int] = set()
    if opts.use_sheetsage:
        try:
            y44, sr44 = audio_io.load_mono(path, sr=24000)
            ssa = sheetsage_adapter.transcribe(y44, sr44, duration)
        except Exception as e:  # noqa: BLE001
            ssa = sheetsage_adapter.SheetSageResult(
                available=False, reason=f"Sheet Sage 2 input failed: {e}")
        if ssa.available:
            # NOTE: computed against `notes` below, after tempo quantisation,
            # because the cross-check must describe the notes the user sees.
            pass
        else:
            warnings.append(ssa.reason)

    # ---- 6. lyrics -------------------------------------------------------
    lyric_res = lyrics_aligner.LyricsResult(source="none", language=opts.language)
    lyric_source = opts.lyric_source
    if lyric_source == "sheetsage2":
        # Sheet Sage 2 lyrics are position-based; align them to its own melody.
        if ssa.lyrics and ssa.melody:
            notes_like = [_SimpleNote(str(i), s * SAMPLE_RATE_OUT, e * SAMPLE_RATE_OUT)
                          for i, (s, e, _m) in enumerate(ssa.melody)]
            timed = [lyrics_aligner.WhisperLyric(text=t, start=ssa.melody[i][0],
                                                 end=max(ssa.melody[i][1], ssa.melody[i][0] + 0.05))
                     for i, t in enumerate(ssa.lyrics) if i < len(ssa.melody)]
            assign, lw, unassigned = lyrics_aligner.align_transcript_to_notes(
                notes_like, timed, SAMPLE_RATE_OUT)
            warnings.extend(lw)
            lyric_res = lyrics_aligner.LyricsResult(
                syllables=timed, source="sheetsage2", model=sheetsage_adapter.SHEETSAGE_MODEL,
                language=opts.language, warnings=lw)
    if lyric_res.source == "none" and lyric_source in ("auto", "whisper", "manual"):
        if opts.use_whisper or (opts.lyrics or "").strip():
            lyric_res = lyrics_aligner.transcribe_lyrics(
                y16, sr16, source=("manual" if (opts.lyrics or "").strip() else lyric_source),
                pasted=opts.lyrics, language=opts.language)
            warnings.extend(lyric_res.warnings)

    # ---- 7. build the SSOT ----------------------------------------------
    # 7a. Drop rests/zero-length events: a rest is silence, it must not become
    #     a pitched note card in the score (audit finding — every silence at
    #     the start of a phrase used to render as a G4 note).
    events_clean = [ev for ev in melody.events
                    if ev.kind == "slide" or ev.end_sec - ev.start_sec > 1e-4]

    notes: list[NoteEvent] = []
    for i, ev in enumerate(events_clean):
        tier, reason = _tier_for(ev, False, track.backend)
        notes.append(NoteEvent(
            startSample=int(round(ev.start_sec * SAMPLE_RATE_OUT)),
            endSample=int(round(max(ev.end_sec, ev.start_sec + 0.02) * SAMPLE_RATE_OUT)),
            midi=int(ev.midi),
            pitchCents=float(max(-50.0, min(50.0, ev.cents))),
            confidence=float(max(0.0, min(1.0, ev.confidence))),
            source="STEM_ANALYSIS" if track.backend != "sheetsage2" else "AI_DRAFT",
            tier=tier, reason=reason,
            vibratoCents=float(ev.vibrato_cents),
            vibratoRate=float(ev.vibrato_rate),
            slideFromMidi=ev.slide_from_midi,
            slideToMidi=ev.slide_to_midi,
            kind="slide" if ev.kind == "slide" else "note",
            scoop=bool(ev.scoop),
            repeated=bool(ev.repeated),
            rawStartSample=int(round((ev.raw_start_sec or ev.start_sec) * SAMPLE_RATE_OUT)),
            rawEndSample=int(round((ev.raw_end_sec or ev.end_sec) * SAMPLE_RATE_OUT)),
        ))

    # 7b. Exact duplicates: two SlideSage/segment paths must never emit the
    #     same (onset, pitch, kind) twice — that would inflate metrics and put
    #     two note heads on one card.
    seen: set[tuple[int, int, int, str]] = set()
    deduped: list[NoteEvent] = []
    for n in notes:
        key = (n.startSample, n.endSample, n.midi, n.kind)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(n)
    notes = deduped

    # 7c. Sheet Sage 2 cross-check on the FINAL notes (identity-matched, so a
    #     quick re-sung note cannot steal the corroboration of its neighbour).
    if ssa.available and ssa.melody and notes:
        corroborated_ids: set[int] = set()
        used_sheet: set[int] = set()
        for idx, n in enumerate(notes):
            onset = n.startSample / SAMPLE_RATE_OUT
            for j, (s2, _e2, m2) in enumerate(ssa.melody):
                if j in used_sheet:
                    continue
                if m2 == n.midi and abs(onset - s2) <= 0.12:
                    used_sheet.add(j)
                    corroborated_ids.add(id(n))
                    break
        agreement = round(
            len(corroborated_ids) / max(len(notes), len(ssa.melody)), 3)
        for n in notes:
            if id(n) in corroborated_ids:
                n.reason = (n.reason + "; corroborated by Sheet Sage 2").strip("; ")
                if n.tier == "uncertain" and n.confidence >= 0.25:
                    n.tier = "probable"
                elif n.tier == "probable" and n.confidence >= 0.5:
                    n.tier = "certain"

    # Rests: real silences become editable entities (spec §9.3a).
    rest_notes: list[NoteEvent] = []
    for r in melody.rests:
        if r.end_sec - r.start_sec < 0.09:
            continue
        rest_notes.append(NoteEvent(
            startSample=int(round(r.start_sec * SAMPLE_RATE_OUT)),
            endSample=int(round(r.end_sec * SAMPLE_RATE_OUT)),
            midi=60, confidence=1.0, source="USER_EDIT", isRest=True,
            tier="certain", reason=f"{r.reason} detected from silence",
        ))
    all_notes = sorted(notes + rest_notes, key=lambda n: (n.startSample, n.endSample))

    # Syllables: SSOT for words, aligned onto the *pitched* notes only.
    syllables_out: list[LyricSyllable] = []
    unassigned_texts: list[str] = []
    unassigned_objs: list[LyricSyllable] = []
    lyric_warnings = list(lyric_res.warnings)
    lyric_method = None
    if lyric_res.syllables:
        assignments, lw2, unassigned_texts = lyrics_aligner.align_transcript_to_notes(
            notes, lyric_res.syllables, SAMPLE_RATE_OUT)
        lyric_warnings.extend(lw2)
        by_id = {n.id: n for n in notes}
        for a in assignments:
            s = lyrics_aligner.assignments_to_syllables([a])[0]
            syllables_out.append(LyricSyllable(
                text=s.text, align_text=s.align_text, order=len(syllables_out),
                syllabic=s.syllabic, elision=s.elision, extend=s.extend,
                vocalise=s.vocalise, needs_review=s.needs_review,
                note_id=s.note_id, unassigned=False))
            n = by_id.get(a["note_id"] or "")
            if n is not None:
                n.lyric = s.text
        lyric_method = ("whisper-time-aligned" if lyric_res.source == "whisper"
                        else "sheetsage2-aligned" if lyric_res.source == "sheetsage2"
                        else "manual-sequential" if lyric_res.source == "manual"
                        else "none")
        # Audit fix: words that found no note were only listed as text, so the
        # score could not offer "drag this word onto that note". They are now
        # real LyricSyllable entities with unassigned=True (specs.md §9.3a:
        # every visible object maps to an editable canonical entity).
        for text in unassigned_texts:
            parsed = lyrics_aligner.parse_lyric_text(text)
            unassigned_objs.append(LyricSyllable(
                text=text,
                align_text=parsed.syllables[0].align_text if parsed.syllables else text,
                order=len(syllables_out) + len(unassigned_objs),
                note_id=None,
                unassigned=True,
                needs_review=True,
            ))

    # Chords / sections / key from Sheet Sage 2 when it ran.
    chords: list[ChordSymbol] = []
    for c in ssa.chords:
        if not c["symbol"]:
            continue
        chords.append(ChordSymbol(
            startSample=int(round(c["startSec"] * SAMPLE_RATE_OUT)),
            symbol=c["symbol"]))
    sections: list[SectionSpan] = []
    allowed_labels = {"intro", "verse", "pre-chorus", "chorus", "post-chorus",
                      "bridge", "solo", "outro", "unknown"}
    for s in ssa.sections:
        sections.append(SectionSpan(
            label=s.get("label") if s.get("label") in allowed_labels else "unknown",
            startSample=int(round(s["startSec"] * SAMPLE_RATE_OUT)),
            endSample=int(round(s["endSec"] * SAMPLE_RATE_OUT)),
            confidence=0.6))

    # Quality gate (same rule as V5.4, now also feeds the tier counts).
    confs = [n.confidence for n in notes]
    mean_conf = float(np.mean(confs)) if confs else 0.0
    low = sum(1 for c in confs if c < 0.15)
    voiced_seconds = sum((n.endSample - n.startSample) / SAMPLE_RATE_OUT for n in notes)
    allowed = bool(notes) and mean_conf >= 0.12 and voiced_seconds >= min(1.0, max(.25, duration * 0.02)) and (low / max(1, len(notes))) < 0.55
    tier_counts = {"certain": 0, "probable": 0, "uncertain": 0}
    for n in notes:
        tier_counts[n.tier] = tier_counts.get(n.tier, 0) + 1

    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    stat = melody.stats
    evidence = MelodyEvidence(
        pitchBackend=track.backend,
        backendsAvailable=pitch_backends.available_backends(),
        frameHopSec=float(stat.get("hopSec", 0.01)),
        voicedRatio=float(stat.get("voicedRatio", 0.0)),
        segments=int(stat.get("segments", 0)),
        slideCount=int(stat.get("slideCount", 0)),
        vibratoCount=int(stat.get("vibratoCount", 0)),
        repeatedCount=int(stat.get("repeatedCount", 0)),
        scoopCount=int(stat.get("scoopCount", 0)),
        restCount=int(stat.get("restCount", 0)),
        uncertainCount=int(stat.get("uncertainCount", 0)),
        tier_counts=tier_counts,
        sheetsage=ssa.to_dict(),
        sheetsageAgreement=agreement,
        warnings=list(dict.fromkeys(warnings))[:20],
    )
    lyrics_info = LyricsInfo(
        source=lyric_res.source if lyric_res.source in
        ("whisper", "sheetsage2", "manual", "none") else "none",
        model=lyric_res.model, language=lyric_res.language,
        text=lyric_res.text[:4000],
        timed=bool(lyric_res.syllables) and lyric_res.syllables[0].timed,
        warnings=list(dict.fromkeys(lyric_warnings))[:20],
    )

    project = ProjectMeta(
        title=opts.title or path.stem or "Untitled",
        composer=opts.composer,
        meter=opts.meter,
        key=ssa.key,
        tempoMap=[TempoChange(startSample=0, bpm=bpm)],
        chords=chords,
        dynamics=[],
        sections=sections,
    )
    pipeline_info = PipelineInfo(
        separator=("pre-separated" if opts.separation == "none" else opts.separation),
        separatorModel=None,
        pitchEngine=_engine_label(track.backend, ssa.available, lyric_res.source),
        bpm=bpm, bpmConfidence=bpm_conf, meter=opts.meter, key=ssa.key,
        engineNote=("Local-only: audio never leaves this machine. "
                    f"Melody: {track.backend}. Harmony/structure: "
                    f"{'Sheet Sage 2' if ssa.available else 'not installed'}. "
                    f"Lyrics: {lyric_res.source}."),
    )
    response = AnalysisResponse(
        source=AudioMeta(duration=duration, sampleRate=SAMPLE_RATE_OUT, channels=1,
                         codec=path.suffix.lstrip("."), sha256=sha),
        project=project,
        pipeline=pipeline_info,
        notes=all_notes,
        quality=QualityMetrics(
            draft_allowed=allowed, mean_confidence=round(mean_conf, 4),
            note_count=len(notes), low_confidence_count=low,
            voiced_seconds=round(voiced_seconds, 2)),
        syllables=syllables_out + unassigned_objs,
        lyric_warnings=list(dict.fromkeys(lyric_warnings))[:20],
        unassigned_syllables=unassigned_texts,
        lyric_method=lyric_method,
        lyrics=lyrics_info,
        melody=evidence,
        session_id=session_id_for(sha, opts.language),
    )
    return SessionResult(response=response, melody=melody, sheetsage=ssa,
                         lyrics=lyric_res, warnings=list(dict.fromkeys(warnings)))


def _engine_label(backend: str, ssa: bool, lyric_source: str) -> str:
    parts = [f"{backend.upper()} melody"]
    if ssa:
        parts.append("Sheet Sage 2 harmony")
    parts.append(f"lyrics:{lyric_source}")
    return " + ".join(parts)


class _SimpleNote:
    """Minimal NoteEvent-compatible object for aligning Sheet Sage lyrics."""

    __slots__ = ("id", "startSample", "endSample", "lyric")

    def __init__(self, nid: str, start: float, end: float):
        self.id = nid
        self.startSample = int(start)
        self.endSample = int(end)
        self.lyric = ""
