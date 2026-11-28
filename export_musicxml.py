"""MusicXML export from the canonical sample-time project timeline."""
from __future__ import annotations

import math
from fractions import Fraction
from typing import Any
from xml.sax.saxutils import escape as _xml_escape

from score_timeline import SampleTempoTimeline

DIVISIONS = 480  # MusicXML divisions per quarter note.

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
_ENHARMONIC = {
    "G#": "Ab", "D#": "Eb", "A#": "Bb", "E#": "F", "B#": "C", "Fb": "E",
    "A#m": "Bbm", "E#m": "Fm", "B#m": "Cm", "Fbm": "Em",
    "Dbm": "C#m", "Gbm": "F#m",
}
_DURATION_TYPES = (
    (8.0, "breve"), (4.0, "whole"), (2.0, "half"), (1.0, "quarter"),
    (0.5, "eighth"), (0.25, "16th"), (0.125, "32nd"), (0.0625, "64th"),
)


def _value(item: Any, *names: str, default: Any = None) -> Any:
    for name in names:
        if isinstance(item, dict) and name in item:
            return item[name]
        if hasattr(item, name):
            return getattr(item, name)
    return default


def key_to_fifths(key: str | None) -> int:
    if not key:
        return 0
    value = str(key).strip()
    value = value.replace(" major", "").replace(" minor", "m")
    value = value.replace(" trưởng", "").replace(" thứ", "m")
    value = {"Sol": "G", "Fa": "F", "Do": "C", "Re": "D",
             "Mi": "E", "La": "A", "Si": "B"}.get(value, value)
    value = _ENHARMONIC.get(value, value)
    return _FIFTHS_MAJOR.get(value, _FIFTHS_MINOR.get(value, 0))


def _duration_type(beats: float) -> tuple[str, int]:
    """Return a readable note value; exact timing remains in <duration>."""
    beats = max(1 / DIVISIONS, float(beats))
    # Choose nearest standard undotted or dotted value through 64th notes.
    choices: list[tuple[float, str, int]] = []
    for value, name in _DURATION_TYPES:
        choices.append((value, name, 0))
        choices.append((value * 1.5, name, 1))
        choices.append((value * 1.75, name, 2))
    _distance, name, dots = min(choices, key=lambda item: abs(item[0] - beats))
    return name, dots


def _pitch_xml(midi: int) -> str:
    pitch = max(0, min(127, int(midi)))
    pc = pitch % 12
    step = _STEP[pc]
    alter = _ALTER[pc]
    octave = pitch // 12 - 1
    accidental = f"<alter>{alter}</alter>" if alter else ""
    return f"<pitch><step>{step}</step>{accidental}<octave>{octave}</octave></pitch>"


def _rhythm_xml(units: int) -> str:
    """Keep written type/dots mathematically consistent with played duration.

    Arbitrary audio durations stay exact at export resolution. They must not
    masquerade as a different conventional note value; time-modification
    records the ratio without quantizing the project's sample timestamps.
    """
    name, dots = _duration_type(units / DIVISIONS)
    base = next(value for value, kind in _DURATION_TYPES if kind == name)
    written = Fraction(str(base)) * (2 - Fraction(1, 2**dots)) * DIVISIONS
    ratio = written / units
    out = f'<type>{name}</type>' + '<dot/>' * dots
    if ratio != 1:
        out += (f'<time-modification><actual-notes>{ratio.numerator}</actual-notes>'
                f'<normal-notes>{ratio.denominator}</normal-notes></time-modification>')
    return out


def _chord_root_and_kind(symbol: str) -> tuple[str, str]:
    value = (symbol or "").strip()
    if not value:
        return "", ""
    root, rest = value[0], value[1:]
    if rest.startswith(("#", "b")):
        root += rest[0]
        rest = rest[1:]
    low = rest.lower()
    if low.startswith("maj7"):
        kind = "major-seventh"
    elif low.startswith(("m7", "min7")):
        kind = "minor-seventh"
    elif low.startswith(("m", "min")):
        kind = "minor"
    elif low.startswith("7"):
        kind = "dominant"
    elif low.startswith("dim"):
        kind = "diminished"
    elif low.startswith("aug"):
        kind = "augmented"
    elif low.startswith("sus"):
        kind = "suspended-fourth"
    else:
        kind = "major"
    return root, kind


def _xml_offset(beat: float) -> str:
    return f"<offset>{max(0, int(round(beat * DIVISIONS)))}</offset>"


def _lyric_element(text: str = "", *, syllabic: str = "single",
                   elision: bool = False, extend_type: str | None = None,
                   extend_legacy: bool = False) -> str:
    content = ["<lyric>"]
    if text:
        valid = syllabic if syllabic in {"single", "begin", "middle", "end"} else "single"
        content.extend((f"<syllabic>{valid}</syllabic>",
                        f"<text>{_xml_escape(text)}</text>"))
        if elision:
            content.append("<elision>‿</elision>")
    if extend_type in {"start", "continue", "stop"}:
        content.append(f'<extend type="{extend_type}"/>')
    elif extend_legacy:
        content.append("<extend/>")
    content.append("</lyric>")
    return "".join(content)


def build_musicxml(analysis: Any) -> str:
    """Export notes, rests, lyrics and directions on a tempo-aware beat grid."""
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
        numerator, denominator = (int(value) for value in meter.split("/", 1))
        if numerator <= 0 or denominator <= 0:
            raise ValueError
    except (TypeError, ValueError):
        numerator, denominator = 4, 4
    beats_per_bar = numerator * 4.0 / denominator
    bar_units = int(round(beats_per_bar * DIVISIONS))

    key = _value(project, "key") or _value(pipeline, "key")
    title = str(_value(project, "title", default="Untitled") or "Untitled")
    subtitle = str(_value(project, "subtitle", default="") or "")
    composer = str(_value(project, "composer", default="") or "")
    lyricist = str(_value(project, "lyricist", default="") or "")
    chords = list(_value(project, "chords", default=[]) or [])
    dynamics = list(_value(project, "dynamics", default=[]) or [])
    syllables = list(_value(analysis, "syllables", default=[]) or [])

    audio_end = round(float(_value(source, "duration", default=0) or 0)
                      * float(sample_rate))
    max_sample = max([audio_end, *[
        int(_value(n, "endSample", default=0) or 0) for n in notes], *[
        int(_value(item, "startSample", default=0) or 0)
        for item in chords + dynamics], *[
        int(_value(chord, "endSample", default=0) or 0) for chord in chords]])
    total_beats = max(0.0, timeline.sample_to_beats(max_sample))
    measure_count = max(1, int(math.ceil(total_beats / beats_per_bar - 1e-10)))
    total_units = measure_count * bar_units

    # Convert the project events to the exact beat grid once and keep their
    # voice, lyrics and tie relationships attached to their canonical IDs.
    note_records: list[dict[str, Any]] = []
    active_voice_ends: list[float] = []
    for note in notes:
        note_id = str(_value(note, "id", default=""))
        start_sample = int(_value(note, "startSample", default=0) or 0)
        end_sample = int(_value(note, "endSample", default=start_sample) or start_sample)
        start = max(0.0, timeline.sample_to_beats(start_sample))
        end = max(start + 1 / DIVISIONS,
                  timeline.sample_to_beats(end_sample))
        voice = next((index for index, voice_end in enumerate(active_voice_ends)
                      if voice_end <= start + 1e-8), len(active_voice_ends))
        if voice == len(active_voice_ends):
            active_voice_ends.append(end)
        else:
            active_voice_ends[voice] = end
        note_records.append({"model": note, "id": note_id, "start": start,
                             "end": end, "voice": voice + 1})
    voice_count = max((record["voice"] for record in note_records), default=1)

    lyrics_by_note: dict[str, list[dict[str, Any]]] = {}
    for syl in sorted(syllables, key=lambda item: int(_value(item, "order", default=0) or 0)):
        note_ids = [str(value) for value in (_value(syl, "note_ids", default=[]) or []) if value]
        primary = _value(syl, "note_id")
        if not note_ids and primary:
            note_ids = [str(primary)]
        text = str(_value(syl, "text", default="") or "").strip()
        if not text or not note_ids:
            continue
        syllabic = str(_value(syl, "syllabic", default="single") or "single")
        elision = bool(_value(syl, "elision", default=False))
        if len(note_ids) == 1:
            lyrics_by_note.setdefault(note_ids[0], []).append({
                "text": text, "syllabic": syllabic, "elision": elision,
                "legacy_extend": bool(_value(syl, "extend", default=False)),
                "extend_type": None,
            })
        else:
            for index, note_id in enumerate(note_ids):
                lyrics_by_note.setdefault(note_id, []).append({
                    "text": text if index == 0 else "",
                    "syllabic": syllabic, "elision": elision if index == 0 else False,
                    "legacy_extend": False,
                    "extend_type": ("start" if index == 0 else
                                    "stop" if index == len(note_ids) - 1 else "continue"),
                })

    def lyrics_for(note_id: str, model: Any) -> list[str]:
        linked = lyrics_by_note.get(note_id, [])
        if linked:
            return [_lyric_element(item["text"], syllabic=item["syllabic"],
                                   elision=item["elision"],
                                   extend_type=item["extend_type"],
                                   extend_legacy=item["legacy_extend"])
                    for item in linked]
        fallback = str(_value(model, "lyric", default="") or "").strip()
        return [_lyric_element(fallback)] if fallback else []

    out: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<score-partwise version="4.0">',
        f"<work><work-title>{_xml_escape(title)}</work-title></work>",
    ]
    if subtitle:
        out.append(f"<movement-title>{_xml_escape(subtitle)}</movement-title>")
    out.append("<identification>")
    if composer:
        out.append(f'<creator type="composer">{_xml_escape(composer)}</creator>')
    if lyricist:
        out.append(f'<creator type="lyricist">{_xml_escape(lyricist)}</creator>')
    out.append("<encoding><software>ScoreLocal</software></encoding></identification>")
    out.append('<part-list><score-part id="P1"><part-name>Vocal</part-name>'
               '</score-part></part-list><part id="P1">')

    note_fragments: list[list[dict[str, Any]]] = [[] for _ in range(measure_count)]
    for record in note_records:
        first_measure = max(0, int(math.floor(record["start"] / beats_per_bar)))
        last_measure = min(measure_count - 1,
                           max(first_measure, int(math.floor((record["end"] - 1e-10)
                                                             / beats_per_bar))))
        for measure_index in range(first_measure, last_measure + 1):
            measure_start = measure_index * beats_per_bar
            start = max(record["start"], measure_start)
            end = min(record["end"], measure_start + beats_per_bar)
            if end <= start:
                continue
            note_fragments[measure_index].append({
                **record, "local_start": start - measure_start,
                "local_end": end - measure_start,
                "tie_in": start > record["start"] + 1e-8,
                "tie_out": end < record["end"] - 1e-8,
            })

    chords_by_measure: dict[int, list[tuple[float, Any]]] = {}
    for chord in chords:
        beat = max(0.0, timeline.sample_to_beats(
            int(_value(chord, "startSample", default=0) or 0)))
        mi = min(measure_count - 1, int(beat // beats_per_bar))
        chords_by_measure.setdefault(mi, []).append((beat - mi * beats_per_bar, chord))
    dynamics_by_measure: dict[int, list[tuple[float, Any]]] = {}
    for dynamic in dynamics:
        beat = max(0.0, timeline.sample_to_beats(
            int(_value(dynamic, "startSample", default=0) or 0)))
        mi = min(measure_count - 1, int(beat // beats_per_bar))
        dynamics_by_measure.setdefault(mi, []).append((beat - mi * beats_per_bar, dynamic))
    tempos_by_measure: dict[int, list[tuple[float, float]]] = {}
    for point in timeline.points:
        mi = min(measure_count - 1, int(point.beat // beats_per_bar))
        tempos_by_measure.setdefault(mi, []).append(
            (point.beat - mi * beats_per_bar, point.bpm))

    def emit_rest(units: int, voice: int) -> str:
        if units <= 0:
            return ""
        return (f"<note><rest/><duration>{units}</duration><voice>{voice}</voice>"
                + _rhythm_xml(units) + "</note>")

    for measure_index in range(measure_count):
        out.append(f'<measure number="{measure_index + 1}">')
        if measure_index == 0:
            out.append(
                f"<attributes><divisions>{DIVISIONS}</divisions>"
                f"<key><fifths>{key_to_fifths(key)}</fifths></key>"
                f"<time><beats>{numerator}</beats><beat-type>{denominator}</beat-type></time>"
                "<clef><sign>G</sign><line>2</line></clef></attributes>"
            )
        for local_beat, bpm in sorted(tempos_by_measure.get(measure_index, [])):
            per_minute = f"{float(bpm):.3f}".rstrip("0").rstrip(".")
            offset = _xml_offset(local_beat) if local_beat > 1e-8 else ""
            out.append(
                "<direction placement=\"above\"><direction-type><metronome>"
                f"<beat-unit>quarter</beat-unit><per-minute>{per_minute}</per-minute>"
                f"</metronome></direction-type>{offset}<sound tempo=\"{per_minute}\"/>"
                "</direction>"
            )
        for local_beat, chord in sorted(chords_by_measure.get(measure_index, []),
                                        key=lambda item: item[0]):
            symbol = str(_value(chord, "symbol", default="") or "")
            root, kind = _chord_root_and_kind(symbol)
            if not root:
                continue
            root_step = root[0].upper()
            root_alter = ("<root-alter>1</root-alter>" if len(root) > 1 and root[1] == "#"
                          else "<root-alter>-1</root-alter>" if len(root) > 1 and root[1] == "b"
                          else "")
            offset = _xml_offset(local_beat) if local_beat > 1e-8 else ""
            out.append(
                f"<harmony><root><root-step>{_xml_escape(root_step)}</root-step>"
                f"{root_alter}</root><kind text=\"{_xml_escape(symbol)}\">{kind}</kind>"
                f"{offset}</harmony>"
            )
        for local_beat, dynamic in sorted(dynamics_by_measure.get(measure_index, []),
                                          key=lambda item: item[0]):
            marking = str(_value(dynamic, "marking", default="mp") or "mp").strip()
            if marking:
                safe_mark = "".join(char for char in marking if char.isalpha()) or "mp"
                offset = _xml_offset(local_beat) if local_beat > 1e-8 else ""
                out.append(
                    f"<direction placement=\"below\"><direction-type><dynamics>"
                    f"<{safe_mark}/></dynamics></direction-type>{offset}</direction>"
                )

        by_voice: dict[int, list[dict[str, Any]]] = {voice: []
                                                     for voice in range(1, voice_count + 1)}
        for fragment in note_fragments[measure_index]:
            by_voice[fragment["voice"]].append(fragment)
        for voice in range(1, voice_count + 1):
            if voice > 1:
                out.append(f"<backup><duration>{bar_units}</duration></backup>")
            fragments = sorted(by_voice[voice], key=lambda item: (item["local_start"],
                                                                  item["local_end"],
                                                                  item["id"]))
            cursor = 0
            for fragment in fragments:
                start_unit = max(0, min(bar_units - 1, int(round(fragment["local_start"] * DIVISIONS))))
                end_unit = max(start_unit + 1,
                               min(bar_units, int(round(fragment["local_end"] * DIVISIONS))))
                if start_unit > cursor:
                    out.append(emit_rest(start_unit - cursor, voice))
                    cursor = start_unit
                elif start_unit < cursor:
                    # Voice coloring should avoid overlap inside one voice;
                    # if an imported file violates it, rewind to its onset.
                    out.append(f"<backup><duration>{cursor - start_unit}</duration></backup>")
                    cursor = start_unit
                duration = max(1, end_unit - start_unit)
                model = fragment["model"]
                out.append("<note>")
                out.append(_pitch_xml(_value(model, "midi", default=60)))
                out.append(f"<duration>{duration}</duration>")
                if fragment["tie_in"]:
                    out.append('<tie type="stop"/>')
                if fragment["tie_out"]:
                    out.append('<tie type="start"/>')
                out.append(f"<voice>{voice}</voice>" + _rhythm_xml(duration))
                out.append("<stem>up</stem>")
                if fragment["tie_in"] or fragment["tie_out"]:
                    out.append("<notations>")
                    if fragment["tie_in"]:
                        out.append('<tied type="stop"/>')
                    if fragment["tie_out"]:
                        out.append('<tied type="start"/>')
                    out.append("</notations>")
                if not fragment["tie_in"]:
                    out.extend(lyrics_for(fragment["id"], model))
                out.append("</note>")
                cursor = max(cursor, end_unit)
            if cursor < bar_units:
                out.append(emit_rest(bar_units - cursor, voice))
        out.append("</measure>")
    out.append("</part></score-partwise>")
    return "".join(out)
