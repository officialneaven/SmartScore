"""
SmartScore V5.4 — Time-based lyric alignment (R2)
==================================================

No forced-aligner ML model is available on this machine (no MMS/SOFA,
no Whisper lyric pipeline — Danny pastes the lyrics, we align to the
lyrics he gave). So alignment is **sequential and explicitly a DRAFT**:

1. Notes and syllables are both walked in time order.
2. Syllable *k* attaches to note *k* (1:1 from the first note). This is
   the least-wrong default: pasted lyrics are a phrase that starts at
   the beginning of the audio, and for full-song lyrics the syllable
   count is close to the note count, so sequential ≈ any smarter split.
   (An earlier duration-proportional version spread a 7-syllable phrase
   over all 160 notes of an 80 s fixture — plainly wrong for a fragment.)
3. Melisma: only an explicit ``_`` in the lyric text marks a hold; the
   note after a held syllable stays empty and the next syllable shifts
   one note further down (one skipped note per ``_``). A syllable never
   silently claims notes the text did not mark.
4. More notes than syllables -> the extra notes stay empty (melisma tail).
   More syllables than notes -> the leftover syllables are reported in
   ``unassigned`` and on the response — never silently dropped.

Limits (stated, not hidden): rests, breaths and repeated notes inside
one syllable can shift everything by one note; Vietnamese tones are not
modelled; a real forced aligner (SOFA/MMS) would be needed for exact
timing. The UI therefore always shows the draft status and lets Danny
drag any syllable to another note (R4).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from lyric_normalize import LYRIC_METHOD_NOTE, Syllable

__all__ = ["AlignmentResult", "align_syllables_to_notes", "align_lyrics"]


@dataclass
class AlignmentResult:
    syllables: list[Syllable] = field(default_factory=list)
    unassigned: list[Syllable] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    method: str = LYRIC_METHOD_NOTE


def _note_times(note: Any, sample_rate: int) -> tuple[float, float]:
    sr = sample_rate or 44100
    return note.startSample / sr, note.endSample / sr


def align_syllables_to_notes(
    notes: list[Any],
    syllables: list[Syllable],
    sample_rate: int = 44100,
) -> AlignmentResult:
    """Assign each syllable to a note (in place: sets ``note.lyric``).

    ``notes`` are NoteEvent-like objects with ``startSample`` / ``endSample``
    / ``lyric`` / ``id`` attributes, sorted in place by start time.
    Returns the syllables with ``note_id`` filled plus unassigned ones.
    """
    result = AlignmentResult(method=LYRIC_METHOD_NOTE)
    ordered = sorted(notes, key=lambda n: (n.startSample, n.endSample))
    for n in ordered:
        n.lyric = ""

    if not syllables:
        return result
    if not ordered:
        for s in syllables:
            s.unassigned = True
            result.unassigned.append(s)
        result.warnings.append("lyrics provided but no notes to attach to")
        result.syllables = list(syllables)
        return result

    durations = [
        max(0.0, _note_times(n, sample_rate)[1] - _note_times(n, sample_rate)[0])
        for n in ordered
    ]
    total = sum(durations)

    n_syl = len(syllables)
    n_notes = len(ordered)

    # Sequential 1:1 in time order: syllable k -> next free note.
    # (Duration-proportional spreading was tried first and REJECTED:
    # a 7-syllable phrase over 160 notes landed one syllable per ~23
    # notes across the whole song — wrong for any pasted fragment.)
    # F-03 fix: a syllable with extend=True (explicit '_' melisma)
    # CONSUMES one extra note — the note after it stays empty, and the
    # next syllable moves one note further down. Before this fix the
    # pointer never skipped, so 'là_ b c' put 'b' on the held note
    # while MusicXML claimed note 0 had <extend/> — self-contradictory.
    idx = 0  # next free note index
    for k, syl in enumerate(syllables):
        if idx >= n_notes:
            syl.unassigned = True
            result.unassigned.append(syl)
            continue
        note = ordered[idx]
        note.lyric = syl.text
        syl.note_id = note.id
        idx += 1
        if syl.extend:
            idx += 1  # melisma hold: following note stays empty

    if result.unassigned:
        result.warnings.append(
            f"{len(result.unassigned)} syllable(s) have no note left "
            f"({n_syl} syllables, {n_notes} notes) — review by hand"
        )

    if idx < n_notes and not result.unassigned:
        result.warnings.append(
            f"{n_notes - idx} note(s) carry no syllable "
            f"(lyrics end at syllable {n_syl}; the rest stay empty)"
        )
    result.syllables = list(syllables)
    return result


def align_lyrics(
    notes: list[Any],
    raw_lyrics: str,
    sample_rate: int = 44100,
) -> AlignmentResult:
    """Convenience: normalise + align in one call (R2+R3 together)."""
    from lyric_normalize import parse_lyric_text

    parsed = parse_lyric_text(raw_lyrics or "")
    result = align_syllables_to_notes(notes, parsed.syllables, sample_rate)
    result.warnings = list(parsed.warnings) + result.warnings
    return result
