"""
SmartScore V5.5 — Automatic lyrics (Whisper) + syllable↔note alignment
=====================================================================

V5.4 required Danny to paste the lyrics and then attached syllable *k* to
note *k*. For the new "one file = one session" workflow the lyrics must
come from the audio, so this module adds the two lyric sources the demo
needs:

``whisper``
    ``kelvinbksoh/whisper-small-vietnamese-lyrics-transcription``
    (282 M params, fine-tuned on ~8 000 Vietnamese songs; WER 30.7 % on
    their benchmark, see the model card). Word-level timestamps give the
    syllable timings we align on. Model id is overridable with
    ``SMARTSCORE_WHISPER_MODEL`` (e.g. the ``medium``/``large-v2`` variants
    of the same collection) and the download is done ahead of time by
    ``setup_optional_models.py`` — analysis never blocks on a download.

``sheetsage2``
    Sheet Sage 2 returns an ABC lead sheet whose ``w:`` lines are already
    syllable-aligned to its predicted melody. We read those syllables and
    align them to the melody events by time (using Sheet Sage's own MIDI).

``manual``
    The V5.4 pasted-lyrics path (``lyric_align.align_lyrics``), kept as an
    override and as the offline fallback.

Alignment is *time-based and monotonic*: both sides are walked in order and
each syllable claims the nearest still-free note onset within a tolerance.
This is what makes a melisma (one syllable over several notes) and a
syllable split across a repeated note fall on the right notes instead of
shifting everything by one — the failure mode documented in V5.4.

Nothing is ever dropped: syllables with no note land in ``unassigned`` and
are surfaced on the response for review.
"""
from __future__ import annotations

from pathlib import Path

import os
import re
from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence

import numpy as np

from lyric_normalize import Syllable, parse_lyric_text

__all__ = [
    "WhisperLyric",
    "LyricsResult",
    "transcribe_lyrics",
    "align_transcript_to_notes",
    "parse_abc_lyrics",
    "whisper_available",
    "WHISPER_MODEL",
]

DEFAULT_WHISPER_MODEL = "kelvinbksoh/whisper-small-vietnamese-lyrics-transcription"
WHISPER_MODEL = os.environ.get("SMARTSCORE_WHISPER_MODEL", DEFAULT_WHISPER_MODEL)

_WHISPER_CACHE: dict[str, object] = {}


def whisper_available() -> bool:
    """True when transformers + a locally cached Whisper checkpoint exist."""
    try:
        import importlib.util
        if importlib.util.find_spec("transformers") is None:
            return False
    except Exception:  # noqa: BLE001
        return False
    # V5.5.1: vendored checkpoints first (models/whisper, Git LFS).
    vendored = Path(__file__).resolve().parent / "models" / "whisper"
    if (vendored / "config.json").exists():
        wts = vendored / "model.safetensors"
        try:
            return wts.exists() and wts.stat().st_size > 10_000_000
        except OSError:
            return False   # LFS pointer / unreadable -> not usable
    try:
        from transformers.utils import cached_file  # noqa: PLC0415
        cached_file(WHISPER_MODEL, "config.json", local_files_only=True)
        return True
    except Exception:  # noqa: BLE001 - not cached (or offline) -> unavailable
        return False


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

@dataclass
class WhisperLyric:
    text: str
    start: float
    end: float
    confidence: float = 0.8
    timed: bool = True     # False = pasted text spread evenly (no real timing)

    def to_dict(self) -> dict:
        return {"text": self.text, "start": round(self.start, 3),
                "end": round(self.end, 3), "confidence": self.confidence,
                "timed": self.timed}


@dataclass
class LyricsResult:
    syllables: list[WhisperLyric] = field(default_factory=list)
    source: str = "none"          # whisper | sheetsage2 | manual | none
    warnings: list[str] = field(default_factory=list)
    model: Optional[str] = None
    language: str = "vi"

    @property
    def text(self) -> str:
        return " ".join(s.text for s in self.syllables)

    def to_dict(self) -> dict:
        return {"source": self.source, "model": self.model,
                "language": self.language, "text": self.text,
                "warnings": self.warnings,
                "syllables": [s.to_dict() for s in self.syllables]}


# ---------------------------------------------------------------------------
# Whisper
# ---------------------------------------------------------------------------

def _whisper_pipe():
    if "pipe" in _WHISPER_CACHE:
        return _WHISPER_CACHE["pipe"]
    import torch  # noqa: PLC0415
    from transformers import pipeline  # noqa: PLC0415

    device = 0 if torch.cuda.is_available() else (
        "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else -1)
    pipe = pipeline(
        "automatic-speech-recognition",
        model=WHISPER_MODEL,
        tokenizer=WHISPER_MODEL,
        chunk_length_s=30,
        stride_length_s=(5, 5),
        device=device,
        model_kwargs={"local_files_only": True},
    )
    _WHISPER_CACHE["pipe"] = pipe
    return pipe


def _chunks_from_whisper(output: dict) -> list[WhisperLyric]:
    """Word-level chunks → one syllable per chunk (Vietnamese = syllables)."""
    out: list[WhisperLyric] = []
    for chunk in output.get("chunks") or []:
        text = (chunk.get("text") or "").strip()
        ts = chunk.get("timestamp") or (None, None)
        if not text:
            continue
        start = float(ts[0]) if ts[0] is not None else 0.0
        end = float(ts[1]) if ts[1] is not None else start + 0.2
        if end <= start:
            end = start + 0.15
        out.append(WhisperLyric(text=text, start=start, end=end))
    return out


def transcribe_whisper(
    y: np.ndarray,
    sr: int,
    language: str = "vi",
) -> LyricsResult:
    """Run Vietnamese lyric transcription on a 16 kHz mono signal."""
    res = LyricsResult(source="none", model=WHISPER_MODEL, language=language)
    if not whisper_available():
        res.warnings.append(
            f"Whisper model {WHISPER_MODEL} is not cached locally — run "
            f"`python setup_optional_models.py --whisper` once, or paste the lyrics.")
        return res
    try:
        pipe = _whisper_pipe()
        out = pipe(
            {"array": np.asarray(y, dtype=np.float32), "sampling_rate": sr},
            return_timestamps="word",
            generate_kwargs={"language": language, "task": "transcribe"},
        )
        if isinstance(out, list):
            out = out[0] if out else {}
        chunks = _chunks_from_whisper(out if isinstance(out, dict) else {})
        # Normalise each transcribed word exactly like pasted lyrics, so the
        # same diacritic/punctuation rules apply to both sources.
        prepared: list[WhisperLyric] = []
        for c in chunks:
            parsed = parse_lyric_text(c.text)
            if not parsed.syllables:
                continue
            span = max(0.05, c.end - c.start)
            for k, syl in enumerate(parsed.syllables):
                prepared.append(WhisperLyric(
                    text=syl.text,
                    start=c.start + span * k / len(parsed.syllables),
                    end=c.start + span * (k + 1) / len(parsed.syllables),
                ))
        res.syllables = prepared
        res.source = "whisper" if prepared else "none"
        if not prepared:
            res.warnings.append("Whisper returned no lyrics (instrumental or too quiet?)")
    except Exception as e:  # noqa: BLE001 - never break the analysis request
        res.warnings.append(f"Whisper failed: {type(e).__name__}: {e}")
    return res


# ---------------------------------------------------------------------------
# Sheet Sage 2 ABC lyrics
# ---------------------------------------------------------------------------

_W_LINE = re.compile(r"^\s*w:\s*(?P<body>.*)$")
_NOTE_TOKEN = re.compile(r"[A-Ga-g][,']*|z|x|\||\[|\]|\d+/|/+|[<>]", re.UNICODE)


def parse_abc_lyrics(abc: str) -> list[str]:
    """Syllables from the ``w:`` lines of an ABC lead sheet.

    ABC convention: a token ``-`` extends the previous syllable (melisma),
    ``*`` skips a note, ``|`` and ``z`` restart at the bar/silence. We only
    keep real syllables; melisma is expressed by returning the same syllable
    once and marking nothing, so callers align by position, not by count.
    """
    if not abc:
        return []
    syllables: list[str] = []
    in_tune = False
    for raw in abc.splitlines():
        line = raw.rstrip()
        m = _W_LINE.match(line)
        if m:
            in_tune = True
            body = m.group("body")
            for tok in body.split():
                if tok in ("-", "_", "~"):
                    continue          # melisma / tie / slur continuation
                if tok in ("|", "|]", "||", "*"):
                    continue
                clean = parse_lyric_text(tok)
                if clean.syllables:
                    syllables.append(clean.syllables[0].text)
            continue
        if line.startswith(("X:", "T:", "%")) or not line.strip():
            continue
        if in_tune and line and not line[0].isalpha():
            in_tune = False
    return syllables


# ---------------------------------------------------------------------------
# Alignment
# ---------------------------------------------------------------------------

def align_transcript_to_notes(
    notes: Sequence,
    lyrics: Iterable[WhisperLyric],
    sample_rate: int = 44100,
    tolerance: float = 0.45,
) -> tuple[list[dict], list[str], list[str]]:
    """Monotonic nearest-onset alignment of timed syllables onto notes.

    Returns ``(assignments, warnings, unassigned_texts)`` where each
    assignment is ``{"note_id", "text", "start", "end"}``. A syllable may
    share a note with an earlier one only when the note is much longer than
    the syllable (melisma on a repeated pitch); those cases are reported in
    ``warnings`` so the score can show them as ties rather than silently
    dropping a word.
    """
    warnings: list[str] = []
    unassigned: list[str] = []
    syls = [s for s in lyrics if (s.text or "").strip()]
    if not syls:
        return [], warnings, unassigned
    # Rests are first-class score entities but they are not sung, so they
    # must never consume a syllable.
    ordered = sorted((n for n in notes if not getattr(n, "isRest", False)),
                     key=lambda n: (n.startSample, n.endSample))
    if not ordered:
        return [], ["lyrics found but the melody has no notes"], [s.text for s in syls]

    starts = [n.startSample / sample_rate for n in ordered]
    ends = [n.endSample / sample_rate for n in ordered]
    used: set[int] = set()
    assignments: list[dict] = []
    cursor = 0
    multi = 0
    sil = [s for s in sorted(syls, key=lambda s: s.start)]

    if not any(s.timed for s in sil):
        # Pasted lyrics carry no timing. Keep the V5.4 sequential semantics
        # (syllable k -> next free note) because it is reviewable and never
        # claims notes the text did not mark; the UI lets Danny drag any
        # syllable. Reported honestly on the response.
        warnings.append("pasted lyrics have no timing — aligned sequentially "
                        "(syllable k -> note k); drag on the score to correct")
        idx = 0
        for syl in sil:
            if idx >= len(ordered):
                unassigned.append(syl.text)
                continue
            assignments.append({"note_id": ordered[idx].id, "text": syl.text,
                                "start": syl.start, "end": syl.end,
                                "melisma": False})
            idx += 1
        return assignments, warnings, unassigned

    for syl in sil:
        best = None
        for i in range(cursor, len(ordered)):
            if i in used:
                continue
            if starts[i] - syl.end > tolerance:
                break
            d = abs(starts[i] - syl.start)
            if d <= tolerance and (best is None or d < best[0]):
                best = (d, i)
            # also allow a note that already started but is still sounding
            if starts[i] <= syl.start <= ends[i] and (best is None or d < best[0]):
                best = (d, i)
        if best is None:
            # A long held note that covers this syllable is a melisma, not a
            # new note: report it so the UI can show it as a lyric tie.
            covering = [i for i in range(cursor, len(ordered))
                        if starts[i] <= syl.start <= ends[i]]
            if covering:
                multi += 1
                assignments.append({
                    "note_id": ordered[covering[0]].id,
                    "text": syl.text,
                    "start": syl.start,
                    "end": syl.end,
                    "melisma": True,
                })
                continue
            unassigned.append(syl.text)
            continue
        i = best[1]
        used.add(i)
        cursor = i
        assignments.append({
            "note_id": ordered[i].id,
            "text": syl.text,
            "start": syl.start,
            "end": syl.end,
            "melisma": False,
        })

    if unassigned:
        warnings.append(
            f"{len(unassigned)} transcribed syllable(s) had no note within "
            f"{tolerance:.2f}s — listed for review, not dropped")
    if multi:
        warnings.append(
            f"{multi} syllable(s) share a held note (melisma) — shown as "
            f"lyric ties")
    if len(used) < len(ordered):
        warnings.append(
            f"{len(ordered) - len(used)} note(s) carry no syllable "
            f"(instrumental fill or unvoiced words)")
    return assignments, warnings, unassigned


def assignments_to_syllables(
    assignments: list[dict],
    source: str = "whisper",
) -> list[Syllable]:
    """Convert aligner output into the SSOT ``Syllable`` dataclass."""
    out: list[Syllable] = []
    for k, a in enumerate(assignments):
        out.append(Syllable(
            text=a["text"],
            align_text=(parse_lyric_text(a["text"]).syllables[0].align_text
                        if parse_lyric_text(a["text"]).syllables else a["text"]),
            order=k,
            note_id=a.get("note_id"),
            extend=bool(a.get("melisma")),
            needs_review=bool(a.get("melisma")),
        ))
    return out


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------

def transcribe_lyrics(
    y: np.ndarray,
    sr: int,
    source: str = "auto",
    pasted: str = "",
    language: str = "vi",
) -> LyricsResult:
    """Best available lyric source: pasted -> Whisper -> empty."""
    if (pasted or "").strip():
        parsed = parse_lyric_text(pasted)
        res = LyricsResult(source="manual", model=None, language=language)
        # Pasted lyrics have no timing; use a monotonic 0.3 s spread so the
        # same time-based aligner can place them.
        for k, s in enumerate(parsed.syllables):
            res.syllables.append(WhisperLyric(text=s.text, start=k * 0.3,
                                              end=k * 0.3 + 0.28, timed=False))
        res.warnings = list(parsed.warnings)
        return res
    if source in ("auto", "whisper"):
        res = transcribe_whisper(y, sr, language=language)
        if res.syllables:
            return res
        if source == "whisper":
            return res
    return LyricsResult(source="none", language=language)
