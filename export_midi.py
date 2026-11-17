"""MIDI export from the canonical sample-time project timeline."""
from __future__ import annotations

import struct
from typing import Any

from score_timeline import SampleTempoTimeline

TPQ = 480

try:
    from export_musicxml import key_to_fifths as _key_to_fifths
except Exception:  # pragma: no cover - standalone use without the module
    _key_to_fifths = None


def _value(item: Any, *names: str, default: Any = None) -> Any:
    for name in names:
        if isinstance(item, dict) and name in item:
            return item[name]
        if hasattr(item, name):
            return getattr(item, name)
    return default


def _key_sig_bytes(key: str | None) -> int:
    return _key_to_fifths(key) if _key_to_fifths is not None else 0


def _key_sig_is_minor(key: str | None) -> bool:
    if not key:
        return False
    value = str(key).strip().lower()
    return value.endswith("m") or "minor" in value or "thứ" in value


def _vlq(value: int) -> bytes:
    value = max(0, int(value))
    out = bytearray([value & 0x7F])
    value >>= 7
    while value:
        out.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(out))


def _meta(delta: int, mtype: int, payload: bytes) -> bytes:
    return _vlq(delta) + b"\xff" + bytes([mtype]) + _vlq(len(payload)) + payload


def _key_signature_payload(key: str | None) -> bytes:
    fifths = max(-7, min(7, int(_key_sig_bytes(key))))
    return bytes([fifths & 0xFF, 1 if _key_sig_is_minor(key) else 0])


def _track(events: list[tuple[int, int, bytes]], end_tick: int) -> bytes:
    """Encode absolute-tick events with deterministic ordering and EOT."""
    ordered = sorted(events, key=lambda item: (item[0], item[1]))
    out = bytearray()
    last_tick = 0
    for tick, _order, payload in ordered:
        tick = max(last_tick, int(tick))
        out += _vlq(tick - last_tick) + payload
        last_tick = tick
    out += _meta(max(0, int(end_tick) - last_tick), 0x2F, b"")
    return bytes(out)


def build_midi(analysis: Any) -> bytes:
    """Export the refined SSOT using piecewise sample→beat conversion."""
    notes = sorted(list(_value(analysis, "notes", default=[]) or []),
                   key=lambda n: (_value(n, "startSample", default=0),
                                  _value(n, "endSample", default=0)))
    project = _value(analysis, "project")
    pipeline = _value(analysis, "pipeline")
    source = _value(analysis, "source")
    sample_rate = _value(source, "sampleRate", default=44100) or 44100
    tempo_map = list(_value(project, "tempoMap", default=[]) or [])
    fallback_bpm = _value(pipeline, "bpm", default=120) or 120
    timeline = SampleTempoTimeline(sample_rate, tempo_map, fallback_bpm)
    meter = str(_value(project, "meter", default=None)
                or _value(pipeline, "meter", default="4/4") or "4/4")
    try:
        numerator, denominator = (int(part) for part in meter.split("/", 1))
        if numerator <= 0 or denominator <= 0 or denominator & (denominator - 1):
            raise ValueError
    except (TypeError, ValueError):
        numerator, denominator = 4, 4
    key = _value(project, "key") or _value(pipeline, "key")
    title = str(_value(project, "title", default="Untitled") or "Untitled")

    score_duration = _value(source, "scoreDurationSeconds")
    if score_duration is None:
        score_duration = _value(source, "duration", default=0)
    audio_end_sample = round(float(score_duration or 0) * float(sample_rate))
    max_sample = max([audio_end_sample, *[
        int(_value(n, "endSample", default=0) or 0) for n in notes], *[
        int(_value(item, "startSample", default=0) or 0)
        for item in (list(_value(project, "chords", default=[]) or [])
                     + list(_value(project, "dynamics", default=[]) or []))]])
    end_tick = max(0, int(round(timeline.sample_to_beats(max_sample) * TPQ)))

    # Track 0: tempo/time/key map, with every tempo change on its actual beat.
    conductor: list[tuple[int, int, bytes]] = [
        (0, -3, b"\xff\x03" + _vlq(len(title.encode("utf-8"))) + title.encode("utf-8")),
        (0, -2, b"\xff\x58\x04" + bytes([numerator,
                 int(round(__import__("math").log2(denominator))), 24, 8])),
        (0, -1, b"\xff\x59\x02" + _key_signature_payload(key)),
    ]
    for point in timeline.points:
        bpm = max(20.0, min(400.0, float(point.bpm)))
        usec = max(1, min(0xFFFFFF, int(round(60_000_000 / bpm))))
        conductor.append((int(round(point.beat * TPQ)), 0,
                          b"\xff\x51\x03" + usec.to_bytes(3, "big")))
    track0 = _track(conductor, end_tick)

    # Put canonical syllables on the first note in their frame. Continuation
    # notes never repeat the word; legacy note.lyric remains a fallback.
    lyrics_by_note: dict[str, list[tuple[int, str]]] = {}
    for syl in list(_value(analysis, "syllables", default=[]) or []):
        ids = list(_value(syl, "note_ids", default=[]) or [])
        primary = _value(syl, "note_id")
        if not ids and primary:
            ids = [str(primary)]
        if ids:
            text = str(_value(syl, "text", default="") or "").strip()
            if text:
                lyrics_by_note.setdefault(str(ids[0]), []).append((
                    int(_value(syl, "order", default=0) or 0), text))

    events: list[tuple[int, int, bytes]] = []
    marker = b"Lyrics: UTF-8"
    events.append((0, -100, b"\xff\x01" + _vlq(len(marker)) + marker))
    for note in notes:
        note_id = str(_value(note, "id", default=""))
        start_sample = int(_value(note, "startSample", default=0) or 0)
        end_sample = int(_value(note, "endSample", default=start_sample) or start_sample)
        on_tick = max(0, int(round(timeline.sample_to_beats(start_sample) * TPQ)))
        off_tick = max(on_tick + 1,
                       int(round(timeline.sample_to_beats(end_sample) * TPQ)))
        midi_note = max(0, min(127, int(_value(note, "midi", default=60) or 0)))
        channel = max(0, min(15, int(_value(note, "channel", default=0) or 0)))
        velocity = max(1, min(127, int(_value(note, "velocity", default=80) or 80)))
        events.append((off_tick, 0, bytes([0x80 | channel, midi_note, 0])))
        events.append((on_tick, 1, bytes([0x90 | channel, midi_note, velocity])))

        attached = sorted(lyrics_by_note.get(note_id, []), key=lambda item: item[0])
        texts = [text for _order, text in attached]
        if not texts:
            fallback = str(_value(note, "lyric", default="") or "").strip()
            if fallback:
                texts = [fallback]
        for index, text in enumerate(texts):
            encoded = text.encode("utf-8")
            events.append((on_tick, 2 + index,
                           b"\xff\x05" + _vlq(len(encoded)) + encoded))

    track1 = _track(events, end_tick)
    header = b"MThd" + struct.pack(">IHHH", 6, 1, 2, TPQ)
    return (header + b"MTrk" + struct.pack(">I", len(track0)) + track0
            + b"MTrk" + struct.pack(">I", len(track1)) + track1)
