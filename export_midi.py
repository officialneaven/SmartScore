"""
SmartScore V5.4 — MIDI export with lyric meta events (R6, server-side)
========================================================================

Pure-stdlib SMF Type 1 writer (no mido dependency at export time):
- Track 0: conductor — track name, tempo, time signature, key signature.
- Track 1: notes — note on/off at 480 ticks/quarter, lyric text as
  meta event 0x05 (lyric) attached at the note-on tick, so a DAW /
  MuseScore shows the syllable on the right note.
- Melisma continuation notes (empty lyric) get no lyric meta event.

Projects from the SSOT (schemas.AnalysisResponse) like every other export.
"""
from __future__ import annotations

import struct
from typing import Any

TPQ = 480

# F-04 fix: key signature shares key_to_fifths() with the MusicXML export
# (single source of truth — enharmonic keys like G# map to Ab = -4).
# SMF has no charset field (F-11): lyric meta events are UTF-8 bytes;
# readers that default to latin-1 (mido's default) show mojibake, so a
# "Lyrics: UTF-8" text meta event is written at tick 0 as a hint and the
# bytes stay UTF-8. There is no standard-compliant way to declare the
# charset inside an SMF — this marker + UTF-8 bytes is the best available.
try:
    from export_musicxml import key_to_fifths as _key_to_fifths
except Exception:  # pragma: no cover - standalone use without the module
    _key_to_fifths = None


def _key_sig_bytes(key: str | None) -> int:
    if _key_to_fifths is not None:
        return _key_to_fifths(key)
    return 0


def _key_sig_is_minor(key: str | None) -> bool:
    if not key:
        return False
    k = str(key).strip()
    return k.endswith("m") or "minor" in k or "thứ" in k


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


def _midi_event(delta: int, status: int, data: bytes) -> bytes:
    return _vlq(delta) + bytes([status]) + data


def build_midi(analysis: Any) -> bytes:
    """analysis: schemas.AnalysisResponse (or any object with the same attrs)."""
    notes = sorted(analysis.notes, key=lambda n: (n.startSample, n.endSample))
    project = analysis.project
    pipeline = analysis.pipeline
    sr = analysis.source.sampleRate or 44100
    tempo_map = list(project.tempoMap) if project and project.tempoMap else []
    bpm = tempo_map[0].bpm if tempo_map else pipeline.bpm
    meter = (project.meter if project else None) or pipeline.meter or "4/4"
    try:
        num, den = (int(x) for x in meter.split("/"))
    except Exception:
        num, den = 4, 4
    key = (project.key if project else None) or pipeline.key
    title = (project.title if project else "") or "Untitled"

    usec_per_quarter = int(round(60_000_000 / max(1e-6, bpm)))
    sec_per_tick = (60.0 / max(1e-6, bpm)) / TPQ

    def tick_of(sample: int) -> int:
        return int(round((sample / sr) / sec_per_tick))

    # ---- Track 0: conductor ----
    t0 = bytearray()
    t0 += _meta(0, 0x03, title.encode("utf-8"))                       # track name
    t0 += _meta(0, 0x51, struct.pack(">I", usec_per_quarter)[1:])     # tempo
    den_pow = 0
    d = den
    while d > 1:
        d //= 2
        den_pow += 1
    t0 += _meta(0, 0x58, bytes([num, den_pow, 24, 8]))                # time sig
    # Key sig: fifths byte + mode byte (0 major / 1 minor). G# -> -4 (Ab).
    t0 += _meta(0, 0x59, bytes([_key_sig_bytes(key) & 0xFF,
                                1 if _key_sig_is_minor(key) else 0]))
    t0 += _meta(0, 0x2F, b"")                                         # end of track

    # ---- Track 1: notes + lyric meta ----
    events: list[tuple[int, int, bytes]] = []  # (tick, order, bytes-with-delta-0)
    # F-11: UTF-8 hint (see header comment — SMF has no charset field).
    events.append((0, -1, b"\xff\x01" + _vlq(len(b"Lyrics: UTF-8"))
                   + b"Lyrics: UTF-8"))
    for n in notes:
        # Rests are score entities, not sung pitch: a rest must never become
        # a note-on in the MIDI file (V5.5 regression found in audit).
        if getattr(n, "isRest", False):
            continue
        on = tick_of(n.startSample)
        off = tick_of(n.endSample)
        if off <= on:
            off = on + max(1, TPQ // 4)
        vel = max(1, min(127, n.velocity or 80))
        events.append((on, 0, bytes([0x90 | (n.channel & 0x0F), n.midi & 0x7F, vel])))
        lyric = (n.lyric or "").strip()
        if lyric:
            events.append((on, 1, b"\xff\x05" + _vlq(len(lyric.encode("utf-8")))
                           + lyric.encode("utf-8")))
        events.append((off, 2, bytes([0x80 | (n.channel & 0x0F), n.midi & 0x7F, 0])))
    events.sort(key=lambda e: (e[0], e[1]))

    t1 = bytearray()
    t1 += _meta(0, 0x03, b"Vocal")
    last = 0
    for tick, _order, payload in events:
        delta = tick - last
        last = tick
        if payload[0] == 0xFF:  # lyric meta: delta + payload as-is
            t1 += _vlq(delta) + payload
        else:
            t1 += _vlq(delta) + payload
    t1 += _meta(0, 0x2F, b"")

    header = b"MThd" + struct.pack(">IHHH", 6, 1, 2, TPQ)
    out = bytearray(header)
    out += b"MTrk" + struct.pack(">I", len(t0)) + bytes(t0)
    out += b"MTrk" + struct.pack(">I", len(t1)) + bytes(t1)
    return bytes(out)
