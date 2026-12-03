"""Build the persisted, versioned score projection from canonical session data.

SQLite owns the durable session revision. ``refinedOutput`` is its backend
materialized score view: ordered note, lyric, and chord flows, a shared bar
grid, and notation-safe note fragments. The portable project JSON mirrors the
database snapshot; the browser must never persist engraving-only fields such
as ``_view``.
"""
from __future__ import annotations

from bisect import bisect_right
import copy
import hashlib
import json
import math
import re
import unicodedata
from typing import Any, Iterable


SCHEMA = "scorelocal.refined-output/v1"


def _number(value: Any, fallback: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return fallback
    return result if math.isfinite(result) else fallback


def _integer(value: Any, fallback: int = 0) -> int:
    number = _number(value, float(fallback))
    return int(round(number))


def _clean_note_views(project: dict[str, Any]) -> None:
    """Remove presentation cache data before a project can become durable."""
    for note in project.get("notes") or ():
        if isinstance(note, dict):
            note.pop("_view", None)


def _beats_per_bar(meter: Any) -> float:
    try:
        numerator, denominator = (int(part.strip()) for part in str(meter or "4/4").split("/", 1))
        if numerator > 0 and denominator > 0:
            return numerator * 4.0 / denominator
    except (TypeError, ValueError):
        pass
    return 4.0


def _tempo_points(project: dict[str, Any], sample_rate: int) -> list[tuple[int, float]]:
    analysis = project.get("analysis") or {}
    metadata = project.get("project") or {}
    manual_bpm = _number(analysis.get("manualBpm"))
    fallback = manual_bpm or _number(analysis.get("detectedBpm"), 120.0) or 120.0
    by_sample: dict[int, float] = {0: fallback}
    raw_tempo_map = metadata.get("tempoMap")
    tempo_map = raw_tempo_map if isinstance(raw_tempo_map, list) else []
    indexed = [(index, item) for index, item in enumerate(tempo_map) if isinstance(item, dict)]
    for _, item in sorted(indexed, key=lambda pair: (_integer(pair[1].get("startSample")), pair[0])):
        sample = max(0, _integer(item.get("startSample")))
        bpm = _number(item.get("bpm"), 0.0)
        if 20 <= bpm <= 400:
            by_sample[sample] = bpm
    if manual_bpm > 0:
        by_sample[0] = min(400.0, max(20.0, manual_bpm))
    elif not by_sample:
        by_sample[0] = 120.0
    return sorted(by_sample.items())


def _lyric_tokens_from_source(text: Any) -> list[str]:
    """Tokenize supplied words with the same structural/chord exclusions as the score parser."""
    tokens: list[str] = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line or re.match(r"^#{2,}\s*", line) or re.match(r"^#\s+", line):
            continue
        if re.match(r"^(?:##\s*)?\[[^\]]+\]$", line):
            continue
        for part in re.findall(r"\{[^{}]+\}|//|/|\||_{2,}|[^\s/|{}]+", raw_line):
            if part in {"//", "/", "|"} or re.fullmatch(r"_+", part):
                continue
            if part.startswith("{") and part.endswith("}"):
                continue
            pieces = re.split(r"(?:\.{2,}|…+)", part)
            for piece in pieces:
                word = re.sub(r"(?:_{2,}|-{2,}|—{2,})+", "", piece)
                word = re.sub(r"^[\s\"'“”‘’.,;:!?…]+|[\s\"'“”‘’.,;:!?…]+$", "", word).strip()
                if word:
                    tokens.append(word)
    return tokens


def _word_key(text: Any) -> str:
    value = unicodedata.normalize("NFC", str(text or "")).casefold()
    return "".join(char for char in value if char.isalnum() or char in "-—")


def _beat_at(sample: int, points: list[tuple[int, float]], sample_rate: int) -> float:
    total = 0.0
    previous_sample = 0
    previous_bpm = points[0][1]
    for point_sample, bpm in points[1:]:
        if point_sample >= sample:
            return total + (sample - previous_sample) * previous_bpm / (sample_rate * 60.0)
        total += (point_sample - previous_sample) * previous_bpm / (sample_rate * 60.0)
        previous_sample, previous_bpm = point_sample, bpm
    return total + (sample - previous_sample) * previous_bpm / (sample_rate * 60.0)


def _bar_grid(duration_samples: int, sample_rate: int, meter: Any,
              tempo_points: list[tuple[int, float]], grid_id: str) -> list[dict[str, Any]]:
    if duration_samples <= 0:
        return []
    points = tempo_points or [(0, 120.0)]
    point_samples = [point[0] for point in points]
    beats_per_bar = _beats_per_bar(meter)
    bars: list[dict[str, Any]] = []
    start = 0
    start_beat = 0.0
    guard = 0
    while start < duration_samples and guard < 100_000:
        guard += 1
        cursor = float(start)
        remaining_beats = beats_per_bar
        first_tempo_index = max(0, bisect_right(point_samples, start) - 1)
        bar_bpm = points[first_tempo_index][1]
        while remaining_beats > 1e-9 and cursor < duration_samples:
            tempo_index = max(0, bisect_right(point_samples, cursor) - 1)
            bpm = points[tempo_index][1]
            next_sample = points[tempo_index + 1][0] if tempo_index + 1 < len(points) else math.inf
            available_samples = min(duration_samples - cursor, next_sample - cursor)
            if available_samples <= 1e-7:
                if tempo_index + 1 < len(points):
                    cursor = float(points[tempo_index + 1][0])
                    continue
                break
            available_beats = available_samples * bpm / (sample_rate * 60.0)
            consumed = min(remaining_beats, available_beats)
            cursor += consumed * sample_rate * 60.0 / bpm
            remaining_beats -= consumed
        end = min(duration_samples, max(start + 1, int(round(cursor))))
        bars.append({
            "id": f"{grid_id}:bar:{len(bars) + 1}",
            "index": len(bars),
            "number": len(bars) + 1,
            "startSample": start,
            "endSample": end,
            "startTime": start / sample_rate,
            "endTime": end / sample_rate,
            "startBeat": start_beat,
            "endBeat": _beat_at(end, points, sample_rate),
            "bpm": bar_bpm,
            "meter": str(meter or "4/4"),
            "partial": end == duration_samples and remaining_beats > 1e-8,
        })
        start_beat = bars[-1]["endBeat"]
        start = end
    return bars


def _latest_score_event_end(project: dict[str, Any]) -> int | None:
    """Return the last score-time sample supported by a musical event.

    Source audio can contain padded digital silence after the vocal/MIDI ends.
    That silence belongs to the playback asset, not to the printed score grid.
    Keep real note sustains, unlinked lyric anchors, chord events, dynamics and
    tempo changes so intentional musical material still determines the tail.
    """
    events: list[int] = []
    notes = [item for item in project.get("notes") or () if isinstance(item, dict)]
    note_by_id = {str(item.get("id")): item for item in notes if item.get("id")}
    for note in notes:
        start = max(0, _integer(note.get("startSample")))
        end = max(start, _integer(note.get("endSample")))
        if end > start:
            events.append(end)
    document = project.get("lyricsDocument") or {}
    for word in document.get("syllables") or ():
        if not isinstance(word, dict):
            continue
        attached = [note_by_id.get(str(note_id)) for note_id in word.get("attachedNoteIds") or ()]
        if any(attached):
            continue
        target = _integer(word.get("targetSample"), -1)
        if target >= 0:
            events.append(target + 1)
    metadata = project.get("project") or {}
    for chord in metadata.get("chords") or ():
        if not isinstance(chord, dict):
            continue
        anchor = None if (project.get("project") or {}).get("editorMode") in ("strict", "words_draft") else note_by_id.get(str(chord.get("anchorNoteId") or ""))
        sample = _integer(anchor.get("startSample")) if anchor else _integer(chord.get("startSample"), -1)
        if sample >= 0:
            events.append(max(sample + 1, _integer(chord.get("endSample"))))
    for item in metadata.get("dynamics") or ():
        if not isinstance(item, dict):
            continue
        sample = _integer(item.get("startSample", item.get("sample")), -1)
        if sample >= 0:
            events.append(sample + 1)
    for item in metadata.get("tempoMap") or ():
        if isinstance(item, dict):
            sample = _integer(item.get("startSample"), -1)
            if sample >= 0:
                events.append(sample + 1)
    return max(events) if events else None


def _lyrics_in_source_order(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Return lyric events in the supplied document's section/phrase order.

    A word's `order` is local to its phrase. Sorting all words by that value
    interleaves every first syllable, then every second syllable, etc.
    Phrase membership is the canonical source order; unlisted/manual words
    follow in their stored document order.
    """
    document = project.get("lyricsDocument") or {}
    syllables = [item for item in document.get("syllables") or () if isinstance(item, dict)]
    by_id = {str(item.get("id")): item for item in syllables if item.get("id")}
    phrases = {str(item.get("id")): item for item in document.get("phrases") or ()
               if isinstance(item, dict) and item.get("id")}
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for section in sorted((item for item in document.get("sections") or () if isinstance(item, dict)),
                          key=lambda item: _integer(item.get("order"))):
        for phrase_id in section.get("phraseIds") or ():
            phrase = phrases.get(str(phrase_id))
            if not phrase:
                continue
            for event_id in phrase.get("syllableIds") or ():
                key = str(event_id)
                event = by_id.get(key)
                if event and key not in seen:
                    seen.add(key)
                    ordered.append(event)
    for event in syllables:
        key = str(event.get("id") or f"__anonymous_{len(ordered)}")
        if key not in seen:
            seen.add(key)
            ordered.append(event)
    return ordered


def _event_flows(project: dict[str, Any]) -> dict[str, Any]:
    notes = [item for item in project.get("notes") or () if isinstance(item, dict)]
    syllables = _lyrics_in_source_order(project)
    chords = [item for item in ((project.get("project") or {}).get("chords") or ())
              if isinstance(item, dict)]
    notes.sort(key=lambda item: (_integer(item.get("startSample")), str(item.get("id", ""))))
    syllables = [{**item, "flowOrder": index} for index, item in enumerate(syllables)]
    note_by_id = {str(item.get("id")): item for item in notes if item.get("id")}
    chords.sort(key=lambda item: (
        _integer(item.get("startSample") if (project.get("project") or {}).get("editorMode") in ("strict", "words_draft") else note_by_id.get(str(item.get("anchorNoteId")), {}).get("startSample", item.get("startSample"))),
        str(item.get("id", "")),
    ))
    return {
        "notes": {
            "events": copy.deepcopy(notes),
            "eventIds": [str(item["id"]) for item in notes if item.get("id")],
            "count": len(notes),
        },
        "lyrics": {
            "events": copy.deepcopy(syllables),
            "eventIds": [str(item["id"]) for item in syllables if item.get("id")],
            "count": len(syllables),
        },
        "chords": {
            "events": copy.deepcopy(chords),
            "eventIds": [str(item["id"]) for item in chords if item.get("id")],
            "count": len(chords),
        },
    }


def _musical_source(project: dict[str, Any]) -> dict[str, Any]:
    metadata = project.get("project") or {}
    source = project.get("source") or {}
    return {
        "source": {key: source.get(key) for key in (
            "sha256", "sampleRate", "duration", "scoreDurationSeconds",
            "untrimmedScoreDurationSeconds",
        )},
        "scoreAudioOffsetSamples": project.get("scoreAudioOffsetSamples", 0),
        "timelineShiftSamples": project.get("timelineShiftSamples", 0),
        "analysis": {key: (project.get("analysis") or {}).get(key)
                     for key in ("manualBpm", "detectedBpm", "meter", "key")},
        "meter": metadata.get("meter"),
        "tempoMap": metadata.get("tempoMap") or [],
        "notes": project.get("notes") or [],
        "lyrics": _lyrics_in_source_order(project),
        "chords": metadata.get("chords") or [],
        "scoreDurationPolicy": "through-last-event-full-bar/v1",
    }


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def build_refined_output(project: dict[str, Any], previous: dict[str, Any] | None = None) -> dict[str, Any]:
    from timeline_placement import placement_grid_info
    source = project.get("source") or {}
    sample_rate = max(1, _integer(source.get("sampleRate"), 44100))
    duration = _number(
        source.get("untrimmedScoreDurationSeconds"),
        _number(source.get("scoreDurationSeconds"), _number(source.get("duration"))),
    )
    duration_samples = max(0, int(round(duration * sample_rate))) + max(0, _integer(project.get("timelineShiftSamples")))
    metadata = project.get("project") or {}
    analysis = project.get("analysis") or {}
    duration_samples = max(duration_samples, max((_integer(chord.get('endSample'))
        for chord in metadata.get('chords') or [] if isinstance(chord, dict)
        and chord.get('arrangementVersion') == 1), default=0))
    meter = analysis.get("meter") or metadata.get("meter") or "4/4"
    points = _tempo_points(project, sample_rate)
    grid_inputs = {
        "sampleRate": sample_rate,
        "durationSamples": duration_samples,
        "meter": str(meter),
        "tempoPoints": points,
        "scoreAudioOffsetSamples": _integer(project.get("scoreAudioOffsetSamples")) - _integer(project.get("timelineShiftSamples")),
    }
    grid_id = f"{project.get('id') or project.get('sessionId') or 'score'}:grid:{_digest(grid_inputs)[:12]}"
    bars = _bar_grid(duration_samples, sample_rate, meter, points, grid_id)
    latest_event_end = _latest_score_event_end(project)
    if bars and latest_event_end is not None and 0 < latest_event_end < duration_samples:
        bar_starts = [bar["startSample"] for bar in bars]
        last_event_bar = max(0, bisect_right(bar_starts, latest_event_end - 1) - 1)
        event_bar_end = bars[last_event_bar]["endSample"]
        if 0 < event_bar_end < duration_samples:
            duration_samples = event_bar_end
            grid_inputs["durationSamples"] = duration_samples
            grid_id = f"{project.get('id') or project.get('sessionId') or 'score'}:grid:{_digest(grid_inputs)[:12]}"
            bars = _bar_grid(duration_samples, sample_rate, meter, points, grid_id)
    bar_starts = [bar["startSample"] for bar in bars]
    notes = [item for item in project.get("notes") or () if isinstance(item, dict)]
    notes.sort(key=lambda item: (_integer(item.get("startSample")), str(item.get("id", ""))))
    note_starts = [_integer(item.get("startSample")) for item in notes]
    syllables = [item for item in _lyrics_in_source_order(project)
                 if item.get("kind") != "PLACEHOLDER"]
    chords = [item for item in (metadata.get("chords") or ()) if isinstance(item, dict)]
    note_by_id = {str(note.get("id")): note for note in notes if note.get("id")}
    fragments: list[dict[str, Any]] = []
    note_display_samples: dict[str, int] = {}
    first_fragment_by_note_id: dict[str, dict[str, Any]] = {}
    bar_note_ids: list[set[str]] = [set() for _ in bars]
    out_of_range_notes: list[str] = []

    for note_index, note in enumerate(notes):
        note_id = str(note.get("id") or "")
        start = max(0, _integer(note.get("startSample")))
        end = max(start, _integer(note.get("endSample")))
        if not note_id or end <= start or start >= duration_samples or not bars:
            if note_id and (start >= duration_samples or end <= start):
                out_of_range_notes.append(note_id)
            continue
        clipped_end = min(end, duration_samples)
        first_bar = max(0, bisect_right(bar_starts, start) - 1)
        display_start = start
        current_bar = bars[first_bar]
        distance_to_barline = current_bar["endSample"] - start
        snap_window = max(1, int(round(sample_rate * 60.0 / current_bar["bpm"] / 64.0)))
        previous_attack_nearby = note_index > 0 and abs(note_starts[note_index - 1] - start) <= snap_window
        next_attack_nearby = note_index + 1 < len(note_starts) and abs(note_starts[note_index + 1] - start) <= snap_window
        if ((project.get('project') or {}).get('editorMode') not in ('strict','words_draft')
                and first_bar + 1 < len(bars) and 0 < distance_to_barline <= snap_window
                and end > current_bar["endSample"]
                and not previous_attack_nearby and not next_attack_nearby):
            # Snap an isolated, quantized boundary attack for engraving only.
            # If adjacent MIDI attacks share the snap window, keep both exact:
            # collapsing them to one sample breaks the monophonic note/word flow.
            display_start = current_bar["endSample"]
            first_bar += 1
            note_display_samples[note_id] = display_start
        index = first_bar
        note_fragment_indexes: list[int] = []
        while index < len(bars) and bars[index]["startSample"] < clipped_end:
            bar = bars[index]
            segment_start = max(display_start, bar["startSample"])
            segment_end = min(clipped_end, bar["endSample"])
            if segment_end > segment_start:
                fragment_index = len(note_fragment_indexes)
                fragment_id = f"{note_id}:bar-{bar['number']}:part-{fragment_index + 1}"
                fragments.append({
                    "id": fragment_id,
                    "sourceNoteId": note_id,
                    "barId": bar["id"],
                    "barIndex": index,
                    "barNumber": bar["number"],
                    "fragmentIndex": fragment_index,
                    "startSample": segment_start,
                    "endSample": segment_end,
                    "sourceStartSample": start,
                    "startBeat": _beat_at(segment_start, points, sample_rate),
                    "endBeat": _beat_at(segment_end, points, sample_rate),
                    "durationBeats": max(0.0, _beat_at(segment_end, points, sample_rate)
                                          - _beat_at(segment_start, points, sample_rate)),
                    "midi": _integer(note.get("midi")),
                    "attack": fragment_index == 0,
                    "tieFromPrevious": fragment_index > 0,
                    "tieToNext": segment_end < clipped_end,
                })
                if fragment_index == 0:
                    first_fragment_by_note_id[note_id] = {
                        "startSample": segment_start,
                        "endSample": segment_end,
                        "durationBeats": max(0.0, _beat_at(segment_end, points, sample_rate)
                                              - _beat_at(segment_start, points, sample_rate)),
                    }
                note_fragment_indexes.append(len(fragments) - 1)
                bar_note_ids[index].add(note_id)
            index += 1

    lyric_bars: list[set[str]] = [set() for _ in bars]
    lyric_display_samples: dict[str, int] = {}
    note_bar_by_id: dict[str, set[int]] = {}
    for fragment in fragments:
        note_bar_by_id.setdefault(fragment["sourceNoteId"], set()).add(fragment["barIndex"])
    unassigned_words: list[str] = []
    for word in syllables:
        word_id = str(word.get("id") or "")
        target = word.get("targetSample")
        bar_index: int | None = None
        if target is not None and bars:
            target_sample = _integer(target)
            if 0 <= target_sample < duration_samples:
                bar_index = max(0, bisect_right(bar_starts, target_sample) - 1)
                attached_ids = [str(item) for item in (word.get("attachedNoteIds") or ())]
                for note_id in attached_ids:
                    display_sample = note_display_samples.get(note_id)
                    linked_note = note_by_id.get(note_id)
                    if (display_sample is not None and linked_note
                            and abs(target_sample - _integer(linked_note.get("startSample")))
                            <= int(sample_rate * 0.08)):
                        target_sample = display_sample
                        bar_index = max(0, bisect_right(bar_starts, target_sample) - 1)
                        lyric_display_samples[word_id] = target_sample
                        break
        if bar_index is None:
            attached = [str(item) for item in (word.get("attachedNoteIds") or word.get("note_ids") or ())]
            linked_bars = sorted({idx for note_id in attached for idx in note_bar_by_id.get(note_id, set())})
            if linked_bars:
                bar_index = linked_bars[0]
        if bar_index is None:
            if word_id:
                unassigned_words.append(word_id)
            continue
        if word_id:
            lyric_bars[bar_index].add(word_id)

    note_ids_by_bar = [sorted(ids) for ids in bar_note_ids]
    word_ids_by_bar = [sorted(ids) for ids in lyric_bars]
    chord_ids_by_bar: list[set[str]] = [set() for _ in bars]
    for chord in chords:
        chord_id = str(chord.get("id") or "")
        anchor = None if (project.get("project") or {}).get("editorMode") in ("strict", "words_draft") else note_by_id.get(str(chord.get("anchorNoteId") or ""))
        sample = _integer(anchor.get("startSample")) if anchor else _integer(chord.get("startSample"), -1)
        if chord_id and bars and 0 <= sample < duration_samples:
            chord_bar = max(0, bisect_right(bar_starts, sample) - 1)
            chord_ids_by_bar[chord_bar].add(chord_id)

    for index, bar in enumerate(bars):
        bar["noteIds"] = note_ids_by_bar[index]
        bar["lyricWordIds"] = word_ids_by_bar[index]
        bar["chordIds"] = sorted(chord_ids_by_bar[index])

    input_digest = _digest(_musical_source(project))
    lyrics_text = project.get("lyricsText")
    if not isinstance(lyrics_text, str):
        lyrics_text = (project.get("lyricsDocument") or {}).get("rawSource") or ""
    supplied_words = _lyric_tokens_from_source(lyrics_text)
    flow_words = [item for item in syllables if item.get("kind") != "PLACEHOLDER"]
    source_keys = [_word_key(word) for word in supplied_words]
    flow_keys = [_word_key(word.get("text")) for word in flow_words]
    wording_mismatches = [
        {"index": index, "supplied": supplied_words[index] if index < len(supplied_words) else None,
         "flow": flow_words[index].get("text") if index < len(flow_words) else None,
         "wordId": flow_words[index].get("id") if index < len(flow_words) else None}
        for index in range(max(len(source_keys), len(flow_keys)))
        if (source_keys[index] if index < len(source_keys) else None)
        != (flow_keys[index] if index < len(flow_keys) else None)
    ]
    # A valid ID link does not imply that the lyric is synchronized with its
    # audio anchor. Whisper targets are evidence, not a reason to move MIDI.
    timing_mismatches: list[dict[str, Any]] = []
    missing_note_links: list[str] = []
    words_by_note: dict[str, list[dict[str, Any]]] = {}
    for index, word in enumerate(flow_words):
        word_id = str(word.get("id") or "")
        attached_ids = [str(item) for item in (word.get("attachedNoteIds") or ())]
        for note_id in set(attached_ids):
            if note_id in note_by_id:
                words_by_note.setdefault(note_id, []).append({
                    "wordId": word_id, "text": str(word.get("text") or ""),
                    "index": index,
                })
        linked = [note_by_id[note_id] for note_id in attached_ids if note_id in note_by_id]
        if not linked and word_id:
            missing_note_links.append(word_id)
        target = word.get("targetSample")
        if not linked or target is None:
            continue
        target_sample = _integer(target, -1)
        if not 0 <= target_sample < duration_samples:
            continue
        attack = min(linked, key=lambda note: _integer(note.get("startSample")))
        note_sample = _integer(attack.get("startSample"))
        delta_seconds = (note_sample - target_sample) / sample_rate
        if abs(delta_seconds) > 2.0:
            timing_mismatches.append({
                "index": index,
                "wordId": word_id,
                "text": str(word.get("text") or ""),
                "noteId": str(attack.get("id") or ""),
                "targetSeconds": round(target_sample / sample_rate, 3),
                "noteSeconds": round(note_sample / sample_rate, 3),
                "deltaSeconds": round(delta_seconds, 3),
                "targetBar": bisect_right(bar_starts, target_sample) if bars else None,
                "noteBar": bisect_right(bar_starts, note_sample) if bars else None,
            })
    # A single note attack cannot engrave two distinct lyric syllables. Keep
    # both source words intact and request an acoustic/MIDI review instead of
    # silently treating the second word as a melisma.
    shared_note_words = [
        {"noteId": note_id, "words": linked_words}
        for note_id, linked_words in words_by_note.items()
        if len(linked_words) > 1
    ]
    no_lyric_flow = bool(notes) and not flow_words
    no_note_flow = duration_samples > 0 and not notes
    old = previous or {}
    if old.get("schema") == SCHEMA and old.get("inputDigest") == input_digest:
        canonical_revision = max(1, _integer(old.get("revision"), 1))
    else:
        canonical_revision = max(1, _integer(old.get("revision")) + 1)
    return {
        "schema": SCHEMA,
        "revision": canonical_revision,
        "sourceProjectRevision": max(0, _integer(project.get("revision"))),
        "inputDigest": input_digest,
        "flows": _event_flows(project),
        "timeline": {
            "placementGrid": placement_grid_info(project),
            "sampleRate": sample_rate,
            "durationSamples": duration_samples,
            "durationSeconds": duration_samples / sample_rate,
            "durationPolicy": "through-last-event-full-bar/v1",
            "meter": str(meter),
            "beatsPerBar": _beats_per_bar(meter),
            "bars": bars,
            "barCount": len(bars),
            "barGrid": {
                "gridId": grid_id,
                "version": 1,
            "boundarySource": "project tempo map + meter + last linked event bar",
                "meter": str(meter),
                "observedBars": len(bars),
                "expectedBars": next((
                    _integer(value) for value in (
                        metadata.get("expectedBarCount"), metadata.get("arrangementBarCount"),
                        (project.get("lyricsDocument") or {}).get("expectedBarCount"),
                    ) if _integer(value) > 0
                ), None),
                "scoreDurationSeconds": duration_samples / sample_rate,
                "audioOffsetSamples": _integer(project.get("scoreAudioOffsetSamples")) - _integer(project.get("timelineShiftSamples")),
                "bars": bars,
            },
        },
        "notation": {
            "noteFragments": fragments,
            "fragmentCount": len(fragments),
            "firstFragmentByNoteId": first_fragment_by_note_id,
            "noteDisplaySampleById": note_display_samples,
            "lyricDisplaySampleById": lyric_display_samples,
        },
        "validation": {
            "status": "REVIEW_REQUIRED" if (unassigned_words or out_of_range_notes
                or wording_mismatches or timing_mismatches or missing_note_links
                or no_lyric_flow or no_note_flow or shared_note_words) else "READY",
            "unassignedWordIds": unassigned_words,
            "outOfRangeNoteIds": out_of_range_notes,
            "suppliedWordCount": len(supplied_words),
            "flowWordCount": len(flow_words),
            "wordingMatchesSource": not wording_mismatches,
            "wordingMismatchCount": len(wording_mismatches),
            "wordingMismatchSamples": wording_mismatches[:24],
            "timingMismatchCount": len(timing_mismatches),
            "timingMismatchWordIds": [item["wordId"] for item in timing_mismatches],
            "timingMismatchSamples": timing_mismatches[:48],
            "missingNoteLinkWordIds": missing_note_links,
            "sharedNoteWordCount": len(shared_note_words),
            "sharedNoteWordIds": [word["wordId"] for item in shared_note_words for word in item["words"]],
            "sharedNoteWords": shared_note_words[:48],
            "lyricsMissing": no_lyric_flow,
            "notesMissing": no_note_flow,
        },
        "provenance": {
            "pitch": "project MIDI/note events",
            "wording": "supplied lyrics document",
            "barGrid": "project tempo map, meter, and last linked event bar",
            "audioOffsetSamples": _integer(project.get("scoreAudioOffsetSamples")) - _integer(project.get("timelineShiftSamples")),
        },
    }


def prepare_project_for_storage(project: dict[str, Any], session_id: str | None = None) -> dict[str, Any]:
    """Return a normalized DB/API snapshot with backend-derived refined output."""
    normalized = copy.deepcopy(project)
    _clean_note_views(normalized)
    if session_id:
        normalized["sessionId"] = session_id
    normalized["refinedOutput"] = build_refined_output(normalized, normalized.get("refinedOutput"))
    return normalized
