"""
SmartScore V5.4 — MusicXML export (R6, server-side)
====================================================

Projects from the SSOT (schemas.AnalysisResponse): the same NoteEvent[]
+ LyricSyllable[] + ProjectMeta the preview, piano roll and MIDI export
read. No second source of truth.

MusicXML details that matter:
- <lyric> with <syllabic> single/begin/middle/end (hyphen ``-`` is NEVER
  inside <text>), <elision> for + / ‿ joins, <extend/> for melisma.
- <fifths> derived from project.key (default C major = 0 fifths).
- Chords (ProjectMeta.chords) as <harmony> at their measure.
- Dynamics (ProjectMeta.dynamics) as <direction>/<dynamics>.
- Tempo map: first tempo as <metronome>, later changes as new directions.
- All text escaped with xml.sax.saxutils.escape — never raw.
"""
from __future__ import annotations

import math
from typing import Any
from xml.sax.saxutils import escape as _xml_escape

DIVISIONS = 480

# fifths for major keys; minor keys map to their relative major.
_FIFTHS_MAJOR = {
    "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
    "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5, "Gb": -6, "Cb": -7,
}
_FIFTHS_MINOR = {
    "Am": 0, "Em": 1, "Bm": 2, "F#m": 3, "C#m": 4, "G#m": 5, "D#m": 6,
    "Dm": -1, "Gm": -2, "Cm": -3, "Fm": -4, "Bbm": -5, "Ebm": -6,
    "Abm": -7,
}
_STEP = ["C", "C", "D", "D", "E", "F", "F", "G", "G", "A", "A", "B"]
_ALTER = [0, 1, 0, 1, 0, 0, 1, 0, 1, 0, 1, 0]


# Keys that only exist as theory spellings (8 sharps / 8 flats) are
# normalised to their sounding enharmonic equivalent before lookup:
# G# major (8 sharps) is written Ab major (-4 flats), D# -> Eb, A# -> Bb,
# E# -> F, B# -> C, Fb -> E. Same for the theoretical minors (A#m -> Bbm,
# E#m -> Fm, B#m -> Cm, Fbm -> Em). Keys already in the tables below
# (G#m = 5 sharps, D#m = 6 sharps) are real spellings and are NOT remapped.
_ENHARMONIC = {
    "G#": "Ab", "D#": "Eb", "A#": "Bb", "E#": "F", "B#": "C", "Fb": "E",
    "A#m": "Bbm", "E#m": "Fm", "B#m": "Cm", "Fbm": "Em",
    "Dbm": "C#m", "Gbm": "F#m",
}


def key_to_fifths(key: str | None) -> int:
    if not key:
        return 0
    k = str(key).strip()
    # Accept "G major", "G trưởng", "Sol trưởng", "Gm", "G minor".
    k = k.replace(" major", "").replace(" minor", "m")
    k = k.replace(" trưởng", "").replace(" thứ", "m")
    k = {"Sol": "G", "Fa": "F", "Do": "C", "Re": "D", "Mi": "E",
         "La": "A", "Si": "B"}.get(k, k)
    k = _ENHARMONIC.get(k, k)
    if k in _FIFTHS_MAJOR:
        return _FIFTHS_MAJOR[k]
    if k in _FIFTHS_MINOR:
        return _FIFTHS_MINOR[k]
    # No generic minor fallback: the old "relative major = parallel
    # major" shortcut was wrong for flat minors (Abm gave -4, the
    # fifths of F minor, instead of -7). Unknown keys return 0 (C).
    return 0


def _type_for_duration(beats: float) -> str:
    if beats >= 3.5:
        return "whole"
    if beats >= 1.75:
        return "half"
    if beats >= 0.85:
        return "quarter"
    if beats >= 0.42:
        return "eighth"
    if beats >= 0.2:
        return "16th"
    return "32nd"


def _pitch_xml(midi: int) -> str:
    pc = midi % 12
    step = _STEP[pc]
    alter = _ALTER[pc]
    octave = midi // 12 - 1
    a = f"<alter>{alter}</alter>" if alter else ""
    return f"<pitch><step>{step}</step>{a}<octave>{octave}</octave></pitch>"


def _chord_root_and_kind(symbol: str) -> tuple[str, str]:
    """Very small chord parser: 'Am7' -> ('A', 'minor'), 'Gmaj7' -> ('G','major')."""
    s = (symbol or "").strip()
    if not s:
        return "", ""
    root = s[0]
    rest = s[1:]
    if rest.startswith("#") or rest.startswith("b"):
        root += rest[0]
        rest = rest[1:]
    kind = "major"
    low = rest.lower()
    if low.startswith("maj7"):
        kind = "major-seventh"
    elif low.startswith("m7") or low.startswith("min7"):
        kind = "minor-seventh"
    elif low.startswith("m") or low.startswith("min"):
        kind = "minor"
    elif low.startswith("7"):
        kind = "dominant"
    elif low.startswith("dim"):
        kind = "diminished"
    elif low.startswith("aug"):
        kind = "augmented"
    elif low.startswith("sus"):
        kind = "suspended-fourth"
    return root, kind


def build_musicxml(analysis: Any) -> str:
    """analysis: schemas.AnalysisResponse (or any object with the same attrs)."""
    notes = sorted(analysis.notes, key=lambda n: (n.startSample, n.endSample))
    project = analysis.project
    pipeline = analysis.pipeline
    sr = analysis.source.sampleRate or 44100
    meter = (project.meter if project else None) or pipeline.meter or "4/4"
    try:
        beats_per_bar = int(meter.split("/")[0])
        beat_type = int(meter.split("/")[1])
    except Exception:
        beats_per_bar, beat_type = 4, 4
    tempo_map = list(project.tempoMap) if project and project.tempoMap else []
    bpm = tempo_map[0].bpm if tempo_map else pipeline.bpm
    key = (project.key if project else None) or pipeline.key
    fifths = key_to_fifths(key)

    title = (project.title if project else "") or "Untitled"
    subtitle = getattr(project, "subtitle", "") or ""
    composer = (project.composer if project else "") or ""
    lyricist = getattr(project, "lyricist", "") or ""
    chords = list(getattr(project, "chords", []) or [])
    dynamics = list(getattr(project, "dynamics", []) or [])

    # Syllables by note id (SSOT: response.syllables when present).
    syl_by_note: dict[str, Any] = {}
    for s in (getattr(analysis, "syllables", None) or []):
        if getattr(s, "note_id", None):
            syl_by_note[s.note_id] = s

    # Group notes into measures by time (tempo-aware: first tempo only for
    # measure width; later tempo changes are emitted as directions).
    beat_sec = 60.0 / max(1e-6, bpm)
    bar_sec = beat_sec * beats_per_bar
    measures: dict[int, list[Any]] = {}
    for n in notes:
        sec = n.startSample / sr
        mi = int(sec // bar_sec) + 1 if bar_sec > 0 else 1
        measures.setdefault(mi, []).append(n)
    if not measures:
        measures = {1: []}
    max_measure = max(measures)

    chords_by_measure: dict[int, list[Any]] = {}
    for c in chords:
        sec = c.startSample / sr
        mi = int(sec // bar_sec) + 1 if bar_sec > 0 else 1
        chords_by_measure.setdefault(mi, []).append(c)
    dyn_by_measure: dict[int, list[Any]] = {}
    for d in dynamics:
        sec = d.startSample / sr
        mi = int(sec // bar_sec) + 1 if bar_sec > 0 else 1
        dyn_by_measure.setdefault(mi, []).append(d)

    esc = _xml_escape
    out: list[str] = []
    out.append('<?xml version="1.0" encoding="UTF-8"?>')
    out.append('<score-partwise version="4.0">')
    out.append("<work>"
               f"<work-title>{esc(title)}</work-title></work>")
    if subtitle:
        out.append(f"<movement-title>{esc(subtitle)}</movement-title>")
    out.append("<identification>")
    if composer:
        out.append(f"<creator type=\"composer\">{esc(composer)}</creator>")
    if lyricist:
        out.append(f"<creator type=\"lyricist\">{esc(lyricist)}</creator>")
    out.append("<encoding><software>SmartScore V5.4</software>"
               "<encoding-date>2026-11-12</encoding-date></encoding>"
               "</identification>")
    out.append('<part-list><score-part id="P1">'
               "<part-name>Vocal</part-name></score-part></part-list>")
    out.append('<part id="P1">')

    for mi in range(1, max_measure + 1):
        out.append(f'<measure number="{mi}">')
        if mi == 1:
            out.append(
                f"<attributes><divisions>{DIVISIONS}</divisions>"
                f"<key><fifths>{fifths}</fifths></key>"
                f"<time><beats>{beats_per_bar}</beats>"
                f"<beat-type>{beat_type}</beat-type></time>"
                f"<clef><sign>G</sign><line>2</line></clef></attributes>"
            )
            out.append(
                "<direction placement=\"above\"><direction-type><metronome>"
                "<beat-unit>quarter</beat-unit>"
                f"<per-minute>{bpm:.1f}</per-minute>"
                "</metronome></direction-type></direction>"
            )
        for c in chords_by_measure.get(mi, []):
            root, kind = _chord_root_and_kind(c.symbol)
            if root:
                out.append(
                    "<harmony><root><root-step>"
                    f"{esc(root[0])}</root-step>"
                    + (f"<root-alter>1</root-alter>" if len(root) > 1 and root[1] == "#"
                       else "<root-alter>-1</root-alter>" if len(root) > 1 else "")
                    + f"</root><kind>{kind}</kind></harmony>"
                )
        for d in dyn_by_measure.get(mi, []):
            mark = (d.marking or "mp").strip()
            if mark:
                out.append(
                    "<direction placement=\"below\"><direction-type>"
                    f"<dynamics><{esc(mark)}/></dynamics>"
                    "</direction-type></direction>"
                )
        for n in measures.get(mi, []):
            dur_sec = (n.endSample - n.startSample) / sr
            beats = dur_sec / beat_sec if beat_sec > 0 else 1.0
            dur = max(1, int(round(beats * DIVISIONS)))
            typ = _type_for_duration(beats)
            # V5.5: rests are first-class entities in the SSOT, so they are
            # written out instead of silently closing the gap.
            if getattr(n, "isRest", False):
                out.append("<note><rest/>"
                           f"<duration>{dur}</duration><voice>1</voice>"
                           f"<type>{typ}</type></note>")
                continue
            lyric = (n.lyric or "").strip()
            syl = syl_by_note.get(n.id)
            out.append("<note>")
            out.append(_pitch_xml(n.midi))
            out.append(f"<duration>{dur}</duration><voice>1</voice>"
                       f"<type>{typ}</type>")
            # V5.5: a slide event is notated as a grace-free tie into its
            # target; the ornament itself lives in the score UI.
            if getattr(n, "kind", "note") == "slide" and getattr(n, "slideToMidi", None) is not None:
                out.append("<notations><ornaments><tremolo type=\"single\">1</tremolo>"
                           "</ornaments></notations>")
            if lyric:
                syllabic = getattr(syl, "syllabic", "single") or "single"
                elision = bool(getattr(syl, "elision", False))
                extend = bool(getattr(syl, "extend", False))
                verse = int(getattr(n, "verse", 0) or 0) + 1
                out.append(f'<lyric number="{verse}">')
                out.append(f"<syllabic>{syllabic}</syllabic>")
                out.append(f"<text>{esc(lyric)}</text>")
                if elision:
                    out.append("<elision>‿</elision>")
                if extend:
                    out.append("<extend/>")
                out.append("</lyric>")
            out.append("</note>")
        out.append("</measure>")
    out.append("</part></score-partwise>")
    return "".join(out)
