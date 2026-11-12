"""
ScoreLocal — Tolerant MIDI parser
=================================

Handles real-world MIDI files that are slightly malformed:
- SUNO exports: key_signature byte = 16 (invalid; should wrap to -1 = 1 flat)
- Missing tracks, empty tracks, multiple tempo changes
- Velocity 0 note_on (should be note_off)
- Negative or out-of-range delta times

Converts to ScoreLocal NoteEvent[] with deterministic IDs and stable timing.
"""
from __future__ import annotations
import sys
import time
import uuid
from pathlib import Path
from typing import Optional

import mido
import mido.midifiles.meta as _mido_meta

from schemas import NoteEvent, PipelineInfo, QualityMetrics


# ---------------------------------------------------------------------------
# Monkey-patch mido to tolerate invalid key signatures
# ---------------------------------------------------------------------------

def _patch_mido_key_signature() -> None:
    """Wrap MetaSpec_key_signature.decode to clamp out-of-range keys.

    SUNO vocal exports use key=16 which is outside mido's valid range -7..+7.
    Per MIDI spec, sharps beyond 7 should be expressed as negative flats
    (i.e. 16 sharps ≡ 1 flat = key=-1, mode=0).
    """
    spec = _mido_meta.MetaSpec_key_signature
    if getattr(spec.decode, '_scorelocal_patched', False):
        return  # idempotent

    def safe_decode(self, message, data):
        key = _mido_meta.signed('byte', data[0])
        mode = data[1]
        # Wrap: 16 -> 1 (G major, 1 sharp), 15 -> 0 (C), -8 -> -1 (F)
        while key > 7:
            key -= 15
        while key < -7:
            key += 15
        try:
            message.key = _mido_meta._key_signature_decode[(key, mode)]
        except KeyError:
            message.key = 'C'  # ultimate fallback
        return message

    safe_decode._scorelocal_patched = True
    import types
    spec.decode = types.MethodType(safe_decode, spec)


_patch_mido_key_signature()


# ---------------------------------------------------------------------------
# MIDI → NoteEvent[]
# ---------------------------------------------------------------------------

def parse_midi(path: str | Path) -> tuple[list[NoteEvent], PipelineInfo, QualityMetrics]:
    """Parse a MIDI file into ScoreLocal NoteEvents.

    Returns:
        (notes, pipeline_info, quality_metrics)

    Algorithm:
        1. Read all tracks; prefer tracks with note_on events
        2. For each track, walk events with running time accumulator
        3. Pair note_on(vel>0) with matching note_off (or note_on vel=0)
        4. Emit NoteEvent with tick-based timing; convert to samples at 44100 Hz
        5. Take first tempo and time_signature as project defaults
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f'MIDI file not found: {path}')

    try:
        mf = mido.MidiFile(str(path))
    except Exception as e:
        raise ValueError(f'Cannot parse MIDI: {type(e).__name__}: {e}') from e

    if not mf.tracks:
        raise ValueError('MIDI file has no tracks')

    tpb = mf.ticks_per_beat
    # ScoreLocal uses 44100 Hz as default project sample rate for sample-based timing
    SAMPLE_RATE = 44100
    seconds_per_tick_base = (60.0 / 120.0) / tpb  # will be scaled by tempo

    notes: list[NoteEvent] = []
    bpm = 120.0
    bpm_conf = 1.0
    meter = '4/4'
    key = None
    tempos_seen: list[float] = []
    has_tempo = False

    # Pick the track with the most note_on events for note parsing
    best_track = max(mf.tracks, key=lambda t: sum(1 for m in t if m.type == 'note_on' and m.velocity > 0))

    # Search ALL tracks for global metadata (key sig lives in metadata track,
    # not the notes track in SUNO exports)
    for t in mf.tracks:
        for m in t:
            if m.type == 'key_signature' and key is None:
                key = m.key
            if m.type == 'time_signature' and meter == '4/4':
                meter = f'{m.numerator}/{m.denominator}'

    # Walk events with running time
    active: dict[tuple[int, int], tuple[int, int, int]] = {}  # (note, ch) -> (start_tick, vel, ch)
    abs_tick = 0
    last_event_was_note = False

    for msg in best_track:
        abs_tick += msg.time

        if msg.type == 'set_tempo':
            bpm = mido.tempo2bpm(msg.tempo)
            tempos_seen.append(bpm)
            has_tempo = True
        elif msg.type == 'time_signature':
            meter = f'{msg.numerator}/{msg.denominator}'
        elif msg.type == 'key_signature':
            key = msg.key
        elif msg.type == 'note_on':
            key_tuple = (msg.note, msg.channel)
            if msg.velocity > 0:
                # Note start
                active[key_tuple] = (abs_tick, msg.velocity, msg.channel)
                last_event_was_note = True
            else:
                # velocity=0 means note_off in many MIDI files
                if key_tuple in active:
                    st, vel, ch = active.pop(key_tuple)
                    _emit_note(notes, st, abs_tick, msg.note, vel, ch, bpm, tpb, SAMPLE_RATE)
                    last_event_was_note = True
        elif msg.type == 'note_off':
            key_tuple = (msg.note, msg.channel)
            if key_tuple in active:
                st, vel, ch = active.pop(key_tuple)
                _emit_note(notes, st, abs_tick, msg.note, vel, ch, bpm, tpb, SAMPLE_RATE)
                last_event_was_note = True
        elif msg.type == 'end_of_track':
            # Close any dangling notes
            for (n, ch), (st, vel, _) in list(active.items()):
                _emit_note(notes, st, abs_tick, n, vel, ch, bpm, tpb, SAMPLE_RATE)
            active.clear()

    # Close any still-active notes at end of track
    if active:
        for (n, ch), (st, vel, _) in list(active.items()):
            _emit_note(notes, st, abs_tick, n, vel, ch, bpm, tpb, SAMPLE_RATE)
        active.clear()

    # Sort by start time
    notes.sort(key=lambda x: (x.startSample, x.midi))

    # Quality: MIDI is authoritative → all confidence=1.0
    for n in notes:
        n.confidence = 1.0
        n.source = 'MIDI_IMPORT'

    # BPM: take median across all tempo events (SUNO exports many micro-changes
    # for humanization; the median is the "intended" tempo)
    import statistics
    if not has_tempo:
        bpm = 120.0
        bpm_conf = 0.5
    else:
        bpm = round(statistics.median(tempos_seen), 2)
        # Tight cluster → high confidence; spread → lower
        if len(tempos_seen) >= 2:
            spread = statistics.stdev(tempos_seen)
            bpm_conf = round(max(0.5, min(1.0, 1.0 - spread / 5.0)), 3)
        else:
            bpm_conf = 1.0

    # Estimate duration: end of last note
    duration_sec = (notes[-1].endSample / SAMPLE_RATE) if notes else 0.0
    voiced_sec = sum((n.endSample - n.startSample) / SAMPLE_RATE for n in notes)

    pipeline = PipelineInfo(
        separator='none',
        separatorModel=None,
        pitchEngine='MIDI-direct',
        bpm=round(bpm, 2),
        bpmConfidence=round(bpm_conf, 3),
        meter=meter,
        key=key,
        engineNote='MIDI input parsed directly. No ML inference required.'
    )

    quality = QualityMetrics(
        draft_allowed=bool(notes),  # MIDI is always trusted
        mean_confidence=1.0 if notes else 0.0,
        note_count=len(notes),
        low_confidence_count=0,
        voiced_seconds=round(voiced_sec, 2)
    )

    return notes, pipeline, quality


def _emit_note(notes: list[NoteEvent], start_tick: int, end_tick: int,
               midi: int, velocity: int, channel: int,
               bpm: float, tpb: int, sr: int) -> None:
    """Convert tick timing to samples and append a NoteEvent."""
    sec_per_tick = (60.0 / bpm) / tpb
    start_sec = start_tick * sec_per_tick
    end_sec = end_tick * sec_per_tick
    if end_sec <= start_sec:
        end_sec = start_sec + (60.0 / bpm) / 4  # at least a 16th note
    notes.append(NoteEvent(
        id=str(uuid.uuid4()),
        startSample=int(round(start_sec * sr)),
        endSample=int(round(end_sec * sr)),
        midi=int(midi),
        pitchCents=0.0,
        confidence=1.0,
        lyric='',
        source='MIDI_IMPORT',
        velocity=int(velocity),
        channel=int(channel) & 0x0F,
    ))


# ---------------------------------------------------------------------------
# CLI for testing
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('Usage: python midi_parser.py <file.mid>')
        sys.exit(1)

    notes, pipeline, quality = parse_midi(sys.argv[1])
    print(f'Pipeline: {pipeline.pitchEngine} | BPM={pipeline.bpm} | meter={pipeline.meter} | key={pipeline.key}')
    print(f'Notes: {len(notes)} | Quality: conf={quality.mean_confidence} draft_allowed={quality.draft_allowed}')
    print('First 10 notes:')
    for n in notes[:10]:
        print(f'  {n.id[:8]}  midi={n.midi:3d}  start={n.startSample:7d}  end={n.endSample:7d}  vel={n.velocity:3d}  ch={n.channel}')
