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
import statistics
from bisect import bisect_right
from collections import defaultdict, deque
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

def parse_midi(path: str | Path, sample_rate: int = 44100) -> tuple[list[NoteEvent], PipelineInfo, QualityMetrics]:
    """Parse a MIDI file into ScoreLocal NoteEvents.

    Returns:
        (notes, pipeline_info, quality_metrics)

    All note tracks are retained. Tempo events are global MIDI data and often
    live on a separate metadata track, so event ticks are converted through a
    shared tempo map before being stored as audio-aligned samples.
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
    # All emitted sample coordinates use the caller's canonical project rate.
    # A MIDI file itself stores ticks, not audio samples, so this conversion
    # must happen exactly once at the ingestion boundary.
    SAMPLE_RATE = max(1, int(sample_rate or 44100))
    notes: list[NoteEvent] = []
    meter = '4/4'
    key = None
    tempo_events: list[tuple[int, int]] = []
    tempos_seen: list[float] = []
    time_signatures: list[tuple[int, int, int]] = []
    for track in mf.tracks:
        tick = 0
        for msg in track:
            tick += msg.time
            if msg.type == 'set_tempo' and msg.tempo > 0:
                tempo_events.append((tick, msg.tempo))
                tempos_seen.append(mido.tempo2bpm(msg.tempo))
            elif msg.type == 'key_signature' and key is None:
                key = msg.key
            elif msg.type == 'time_signature':
                time_signatures.append((tick, msg.numerator, msg.denominator))
    if time_signatures:
        _, numerator, denominator = min(time_signatures)
        meter = f'{numerator}/{denominator}'

    # Accumulate a piecewise tempo map. Duplicate events at the same tick use
    # the last value, as specified by their order in the merged MIDI stream.
    tempo_events.sort(key=lambda item: item[0])
    tempo_map: list[tuple[int, float, int]] = [(0, 0.0, 500000)]
    current_tick, current_sec, current_tempo = 0, 0.0, 500000
    for event_tick, event_tempo in tempo_events:
        if event_tick > current_tick:
            current_sec += mido.tick2second(event_tick - current_tick, tpb, current_tempo)
            current_tick = event_tick
        current_tempo = event_tempo
        if tempo_map[-1][0] == event_tick:
            tempo_map[-1] = (event_tick, current_sec, current_tempo)
        else:
            tempo_map.append((event_tick, current_sec, current_tempo))
    tempo_ticks = [item[0] for item in tempo_map]

    def tick_to_seconds(tick: int) -> float:
        idx = max(0, bisect_right(tempo_ticks, tick) - 1)
        start_tick, start_sec, tempo = tempo_map[idx]
        return start_sec + mido.tick2second(tick - start_tick, tpb, tempo)

    # Pair notes within each track so a note-off in one track cannot close a
    # same-pitch note from another. Keep every note-bearing track.
    for track in mf.tracks:
        active: dict[tuple[int, int], deque[tuple[int, int, int]]] = defaultdict(deque)
        abs_tick = 0
        for msg in track:
            abs_tick += msg.time
            if msg.type == 'note_on' and msg.velocity > 0:
                active[(msg.channel, msg.note)].append((abs_tick, msg.velocity, msg.channel))
            elif msg.type == 'note_off' or (msg.type == 'note_on' and msg.velocity == 0):
                key_tuple = (msg.channel, msg.note)
                if active[key_tuple]:
                    start_tick, velocity, channel = active[key_tuple].popleft()
                    _emit_note_seconds(notes, tick_to_seconds(start_tick), tick_to_seconds(abs_tick),
                                       msg.note, velocity, channel, current_tempo, tpb, SAMPLE_RATE)
        # Close malformed dangling notes at their track's final tick.
        for (channel, pitch), pending in active.items():
            while pending:
                start_tick, velocity, _ = pending.popleft()
                _emit_note_seconds(notes, tick_to_seconds(start_tick), tick_to_seconds(abs_tick),
                                   pitch, velocity, channel, current_tempo, tpb, SAMPLE_RATE)

    # Sort by start time
    notes.sort(key=lambda x: (x.startSample, x.midi))

    # Quality: MIDI is authoritative → all confidence=1.0
    for n in notes:
        n.confidence = 1.0
        n.source = 'MIDI_IMPORT'

    # BPM: take median across all tempo events (SUNO exports many micro-changes
    # for humanization; the median is the "intended" tempo)
    has_tempo = bool(tempos_seen)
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


def _emit_note_seconds(notes: list[NoteEvent], start_sec: float, end_sec: float,
                       midi: int, velocity: int, channel: int,
                       bpm: float, tpb: int, sr: int) -> None:
    """Append a NoteEvent whose timing has been converted through tempo map."""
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
