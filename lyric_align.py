"""
SmartScore V5.4 — Time-based lyric alignment (R2)
==================================================

No forced-aligner ML model is available on this machine (no MMS/SOFA,
no Whisper lyric pipeline — Danny pastes the lyrics, we align to the
lyrics he gave). So alignment is **time-based and explicitly a DRAFT**:

1. Notes and syllables are both walked in time order.
2. Syllable boundaries are placed proportionally to *note duration*:
   syllable *k* of *N* starts when the cumulative sung duration reaches
   ``k * total_duration / N``. A syllable therefore lands on the note
   that is sounding at its proportional time, not by guessing phonemes.
3. Melisma: a syllable that spans more than one note keeps its text on
   the FIRST note; the following notes get ``lyric == ''`` and the
   syllable is flagged ``extend=True`` (MusicXML ``<extend/>``).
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
    if total <= 0:
        total = float(len(ordered))
        durations = [1.0] * len(ordered)

    n_syl = len(syllables)
    n_notes = len(ordered)

    # Cumulative duration at the END of each note.
    cum: list[float] = []
    acc = 0.0
    for d in durations:
        acc += d
        cum.append(acc)

    # Syllable k starts at proportional time k * total / n_syl.
    # It lands on the first note whose cumulative end passes that time.
    assigned_note_idx: list[int] = []
    for k in range(n_syl):
        if k >= n_notes and n_syl > n_notes:
            # More syllables than notes: handled below as unassigned.
            break
        boundary = (k * total) / n_syl
        idx = 0
        while idx < n_notes - 1 and cum[idx] <= boundary:
            idx += 1
        # Never assign two syllables to the same note when notes remain:
        # if the slot is taken, move to the next free note.
        while idx in assigned_note_idx and idx < n_notes - 1:
            idx += 1
        assigned_note_idx.append(idx)

    if n_syl > n_notes:
        # First n_notes syllables take the notes 1:1 in order; the rest
        # are unassigned and reported (never silently dropped).
        assigned_note_idx = list(range(n_notes))
        for s in syllables[n_notes:]:
            s.unassigned = True
            result.unassigned.append(s)
        result.warnings.append(
            f"{len(result.unassigned)} syllable(s) have no note left "
            f"({n_syl} syllables, {n_notes} notes) — review by hand"
        )

    for k, idx in enumerate(assigned_note_idx):
        syl = syllables[k]
        note = ordered[idx]
        note.lyric = syl.text
        syl.note_id = note.id
        # Melisma: syllable spans until the next syllable's note.
        next_idx = assigned_note_idx[k + 1] if k + 1 < len(assigned_note_idx) else None
        if next_idx is not None and next_idx > idx + 1:
            syl.extend = True
        elif next_idx is None and idx < n_notes - 1 and n_syl <= n_notes:
            # Last syllable held over trailing notes.
            syl.extend = True

    if n_syl < n_notes:
        result.warnings.append(
            f"{n_notes - n_syl} note(s) carry no syllable "
            f"(melisma tail — empty lyric, first note holds the text)"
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
