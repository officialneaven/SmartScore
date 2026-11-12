"""
SmartScore V5.4 — Lyric normalisation (R3)
===========================================

Pure-Python, no ML. One job: turn the raw lyric string the user pastes
into clean, alignable syllables while KEEPING the original text for display.

Rules (CYCLE.md §4, agreed with Danny):
- Unicode NFC at the gate, UTF-8 throughout; Vietnamese diacritics never stripped.
- Punctuation that is not sung (``. , ! ? ; : … —``): dropped from the
  *align* text, kept attached to the last syllable for *display*.
- Hyphen ``-`` splits syllables; ``_`` = melisma / extend previous syllable;
  ``+`` and ``‿`` (U+203F) = elision; in MusicXML ``-`` never sits inside
  <text> — it is encoded as <syllabic> single/begin/middle/end.
- Curly quote ``’`` -> ``'`` for align, original kept for display.
- Markers ``[Verse]`` / ``[Chorus]`` / ``(x2)`` / ``{repeat}`` -> sections,
  never lyrics; ``(ah)`` / ``(oh)`` are real sung vocalisations — kept.
- Numbers / abbreviations are kept as tokens + flagged for manual review.
- Emoji / decorative chars are dropped + logged (never silently).
- BOM / CRLF / tab / NBSP / zero-width chars are cleaned before splitting.
- ``& < > " '`` are escaped on MusicXML/JSON export; the frontend renders
  with ``textContent``, never ``innerHTML``.
- BOTH the original (display) and the normalised (align) form are kept;
  syllables that could not be attached are reported, never silently dropped.

Method note (R2): there is NO forced-aligner ML model in this module.
Alignment is time-based (see lyric_align.py) and the result is a DRAFT
that Danny must review by hand. Nothing here pretends to be exact.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

__all__ = [
    "Syllable",
    "ParsedLyrics",
    "clean_raw",
    "parse_lyric_text",
    "LYRIC_METHOD_NOTE",
]

LYRIC_METHOD_NOTE = (
    "DRAFT sequential alignment (no forced-aligner ML): syllables attach "
    "to notes in time order, one syllable per note starting from the first "
    "note. Extra notes stay empty (melisma tail — first note holds the "
    "text only when '_' marks it). More syllables than notes -> the "
    "leftovers are reported unassigned, never dropped. Review by hand "
    "before trusting it — this is not exact."
)

# Characters removed before tokenising (invisible / formatting junk).
_ZERO_WIDTH = ("​", "‌", "‍", "﻿", "⁠")
_NBSP = " "

# Punctuation that is not sung. Kept on the display form, dropped for align.
# F-06/F-13 fix: em-dash '—', en-dash '–', '&' and '-' as standalone
# tokens are not sung either (CYCLE §4 lists '—' among non-sung
# punctuation). '&' inside a word (e.g. 'R&B') survives because strip
# only trims leading/trailing punctuation; a lone '&' normalises to ''
# and lands on the previous syllable's display form, never as a syllable.
_TRAILING_PUNCT = ".,!?:;…—–&-\"»«“”‘’()[]{}"
_LEADING_PUNCT = ".,!?:;…—–&-\"»«“”‘’([{"


def _is_emoji(ch: str) -> bool:
    cp = ord(ch)
    return (
        0x1F000 <= cp <= 0x1FAFF
        or 0x2600 <= cp <= 0x27BF
        or 0x2B00 <= cp <= 0x2BFF
        or 0xFE00 <= cp <= 0xFE0F
        or 0x1F1E6 <= cp <= 0x1F1FF
        or cp in (0x2764, 0x266A, 0x266B, 0x266C, 0x266D, 0x266E, 0x266F)
    )


def _is_decorative(ch: str) -> bool:
    # Dingbats / symbols that are never sung. Letters, marks, digits kept.
    if _is_emoji(ch):
        return True
    return unicodedata.category(ch) in ("So", "Sk", "Sm") and ch not in ("+",)


@dataclass
class Syllable:
    """One singable unit. ``text`` = display (original), ``align_text`` = normalised."""

    text: str                    # display form (original spelling, punctuation kept)
    align_text: str              # normalised form used for matching / export
    order: int = 0
    section: str = ""
    syllabic: str = "single"     # single | begin | middle | end (MusicXML)
    elision: bool = False        # joined to next syllable with + / ‿
    extend: bool = False         # melisma: held over following notes
    vocalise: bool = False       # (ah) / (oh) / la-la — sung sound, not a word
    needs_review: bool = False   # number / abbreviation / odd token — check by hand
    note_id: str | None = None   # filled by lyric_align
    unassigned: bool = False     # True when no note was left for this syllable

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "align_text": self.align_text,
            "order": self.order,
            "section": self.section,
            "syllabic": self.syllabic,
            "elision": self.elision,
            "extend": self.extend,
            "vocalise": self.vocalise,
            "needs_review": self.needs_review,
            "note_id": self.note_id,
            "unassigned": self.unassigned,
        }


@dataclass
class ParsedLyrics:
    raw_original: str = ""       # exactly as pasted (after NFC + line-ending cleanup)
    syllables: list[Syllable] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dropped_chars: list[str] = field(default_factory=list)


_SECTION_RE = re.compile(r"^\s*\[(?P<name>[^\]]+)\]\s*$")
_REPEAT_RE = re.compile(r"^\s*(\(x\d+\)|\{[^}]*\}|x\d+\s*)$", re.IGNORECASE)
_VOCALISE_RE = re.compile(r"^\((ah+|oh+|o+h+|a+h+|uh+|la+|na+)\)$", re.IGNORECASE)
_NUMBER_OR_ABBR_RE = re.compile(r"\d")
_ABBR_RE = re.compile(r"^[A-ZÀ-Ỹ][a-zà-ỹ]*\.$")


def clean_raw(text: str) -> str:
    """Gate cleanup: BOM / CRLF / NBSP / zero-width / tabs -> normalised form.

    Returns NFC text with ``\\n`` line endings. Vietnamese diacritics untouched.
    """
    if text is None:
        return ""
    t = str(text)
    t = t.replace("﻿", "")                    # BOM (U+FEFF)
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    for zw in _ZERO_WIDTH:
        t = t.replace(zw, "")
    t = t.replace(_NBSP, " ").replace("\t", " ")
    t = unicodedata.normalize("NFC", t)
    return t


def _strip_emoji_and_decorative(token: str, warnings: list[str], dropped: list[str]) -> str:
    kept = []
    for ch in token:
        if _is_decorative(ch):
            if ch not in dropped:
                dropped.append(ch)
            warnings.append(f"dropped decorative char {ch!r} (U+{ord(ch):04X}) from {token!r}")
        else:
            kept.append(ch)
    return "".join(kept)


def _split_token_on_hyphen(token: str) -> list[str]:
    """``yêu-thương`` -> [``yêu``, ``thương``]; plain token -> [token]."""
    parts = [p for p in token.split("-") if p != ""]
    return parts or [token]


def _normalise_align_text(display: str) -> str:
    """Align form: NFC, curly quote -> straight, surrounding punctuation off."""
    t = unicodedata.normalize("NFC", display)
    t = t.replace("’", "'").replace("‘", "'")
    t = t.strip(_LEADING_PUNCT).strip(_TRAILING_PUNCT)
    return t


def parse_lyric_text(raw: str) -> ParsedLyrics:
    """Parse raw lyric text into sections + syllables.

    One whitespace-separated token = one Vietnamese syllable. Hyphenated
    tokens split into several syllables with begin/middle/end marking.
    """
    cleaned = clean_raw(raw or "")
    out = ParsedLyrics(raw_original=cleaned)
    current_section = ""
    order = 0

    def _new_section(name: str) -> None:
        nonlocal current_section
        current_section = name.strip()
        if current_section not in out.sections:
            out.sections.append(current_section)

    for line_no, raw_line in enumerate(cleaned.split("\n"), start=1):
        line = raw_line.strip()
        if not line:
            continue
        m = _SECTION_RE.match(line)
        if m:
            _new_section(m.group("name"))
            continue
        if _REPEAT_RE.match(line):
            out.warnings.append(
                f"line {line_no}: repeat marker {line!r} treated as section "
                f"marker, not a lyric"
            )
            _new_section(f"repeat {line}")
            continue
        # Whole-line vocalise / cue in parentheses, e.g. "(ah)" — kept.
        if _VOCALISE_RE.match(line):
            text = line[1:-1]
            out.syllables.append(Syllable(
                text=text, align_text=_normalise_align_text(text),
                order=order, section=current_section, vocalise=True,
            ))
            order += 1
            continue

        for token in line.split():
            # Standalone "_" = extend previous syllable (melisma hold).
            if token.strip("_") == "" and "_" in token:
                if out.syllables:
                    out.syllables[-1].extend = True
                else:
                    out.warnings.append(
                        f"line {line_no}: leading '_' with no previous "
                        f"syllable — ignored"
                    )
                continue
            # F-07 fix: section marker ANYWHERE in a line, not just a
            # whole line on its own — "[Chorus]" mid-line is a section,
            # never a lyric. Trailing punctuation (e.g. "[Chorus],")
            # is stripped before matching.
            _sec = re.match(r"^\[([^\]]+)\]$", token.strip(".,!?:;"))
            if _sec:
                _new_section(_sec.group(1))
                out.warnings.append(
                    f"line {line_no}: inline section marker "
                    f"{token!r} treated as section, not a lyric"
                )
                continue
            # "(x2)" / "{repeat}" inline -> not a lyric.
            if _REPEAT_RE.match(token):
                out.warnings.append(
                    f"line {line_no}: repeat marker {token!r} skipped"
                )
                continue
            # "(ah)" inline vocalise — kept as a sung syllable.
            vm = _VOCALISE_RE.match(token)
            if vm:
                text = vm.group(1)
                out.syllables.append(Syllable(
                    text=text, align_text=_normalise_align_text(text),
                    order=order, section=current_section, vocalise=True,
                ))
                order += 1
                continue

            token = _strip_emoji_and_decorative(token, out.warnings, out.dropped_chars)
            if not token:
                continue

            # Elision: "a+b" or "a‿b" -> two syllables, first flagged elision.
            # F-12 fix: elision parts are NOT a hyphenated word — each
            # part is syllabic 'single' (with <elision/> on the join),
            # never begin/end. Hyphen splits INSIDE one elision part
            # still get begin/middle/end within that part only.
            elision_parts: list[str] | None = None
            if "+" in token:
                elision_parts = [p for p in token.split("+") if p]
            elif "‿" in token:
                elision_parts = [p for p in token.split("‿") if p]

            # Trailing "_" = this syllable is held (melisma).
            extend = token.endswith("_")
            core = token.rstrip("_")

            # Groups of hyphen-split sub-tokens: one group per elision
            # part, or a single group for a plain/hyphenated token.
            if elision_parts:
                groups: list[list[str]] = [
                    _split_token_on_hyphen(part) for part in elision_parts
                ]
            else:
                groups = [_split_token_on_hyphen(core)]
            total_subs = sum(len(g) for g in groups)

            for gi, group in enumerate(groups):
                n = len(group)
                for i, sub in enumerate(group):
                    global_i = sum(len(g) for g in groups[:gi]) + i
                    if len(groups) == 1:
                        # Plain or hyphenated token: syllabic by position.
                        if n == 1:
                            syllabic = "single"
                        elif i == 0:
                            syllabic = "begin"
                        elif i == n - 1:
                            syllabic = "end"
                        else:
                            syllabic = "middle"
                    else:
                        # Elision part: 'single' unless the part itself
                        # is hyphenated (then begin/middle/end in-part).
                        if n == 1:
                            syllabic = "single"
                        elif i == 0:
                            syllabic = "begin"
                        elif i == n - 1:
                            syllabic = "end"
                        else:
                            syllabic = "middle"
                    align = _normalise_align_text(sub)
                    if not align:
                        # Token was pure punctuation (e.g. "...", "—",
                        # "&") — keep on the previous syllable's display
                        # form, do not create one.
                        if out.syllables:
                            out.syllables[-1].text += sub
                        else:
                            out.warnings.append(
                                f"line {line_no}: punctuation-only token "
                                f"{sub!r} dropped (nothing to attach to)"
                            )
                        continue
                    is_elision = bool(elision_parts) and global_i < total_subs - 1
                    needs_review = bool(_NUMBER_OR_ABBR_RE.search(sub)) or bool(
                        _ABBR_RE.match(sub)
                    )
                    out.syllables.append(Syllable(
                        text=sub,
                        align_text=align,
                        order=order,
                        section=current_section,
                        syllabic=syllabic,
                        elision=is_elision,
                        extend=extend and gi == len(groups) - 1 and i == n - 1,
                        needs_review=needs_review,
                    ))
                    order += 1

    if not out.sections and out.syllables:
        out.sections = [""]
    return out
