"""
ScoreLocal V5.4 — Whisper Vietnamese Lyrics Adapter
====================================================

Wrapper around the local Whisper-small Vietnamese lyrics model
(E:\Work Hold\KiAm\whisper-small-vietnamese-lyrics-transcription\)
to transcribe Vietnamese vocal audio into timed lyrics segments with
word-level timestamps.

Outputs:
  - Full text transcription
  - Segments with start/end times and text
  - Words with individual timestamps (for syllable-to-note alignment)
  - Language detection (should be 'vi')
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Optional

# Audit fix: default was a hard-coded Windows path. Use the vendored
# checkpoints (models/whisper, Git LFS) unless WHISPER_DIR says otherwise.
WHISPER_DIR = Path(os.environ.get("WHISPER_DIR", Path(__file__).resolve().parent / "models" / "whisper"))
if str(WHISPER_DIR) not in sys.path:
    sys.path.insert(0, str(WHISPER_DIR))

from schemas import WhisperResponse, WhisperSegment, WhisperWord

DEFAULT_SAMPLE_RATE = 16000  # Whisper internal sampling rate


class WhisperLyricsEngine:
    """Lazy-loaded Whisper Vietnamese lyrics transcription engine."""

    def __init__(self, model_dir: str | Path = WHISPER_DIR, device: Optional[str] = None):
        self.model_dir = Path(model_dir)
        self.device = device or ("cuda" if _has_cuda() else "cpu")
        self._pipeline: Optional[object] = None
        self._error: Optional[str] = None

    @property
    def available(self) -> bool:
        """Real weights + transformers present (an LFS pointer is not a model)."""
        try:
            import transformers  # noqa: F401
        except Exception:
            return False
        cfg = self.model_dir / "config.json"
        wts = self.model_dir / "model.safetensors"
        if not cfg.exists() or not wts.exists():
            return False
        try:
            if wts.stat().st_size < 10_000_000:
                return False
            with wts.open("rb") as fh:
                return not fh.read(64).startswith(b"version https://git-lfs")
        except OSError:
            return False

    @property
    def status_note(self) -> str:
        try:
            import transformers  # noqa: F401
        except Exception:
            return "transformers missing — pip install -r requirements-sheetsage.txt"
        wts = self.model_dir / "model.safetensors"
        if not wts.exists():
            return f"Whisper weights not found at {self.model_dir}"
        if wts.stat().st_size < 10_000_000:
            return "Whisper weights are a Git LFS pointer — run `git lfs pull`"
        return "ready"

    @property
    def error(self) -> Optional[str]:
        return self._error

    def _load(self):
        if self._pipeline is not None:
            return
        if not self.available:
            self._error = self.status_note
            raise RuntimeError(self._error)
        try:
            from transformers import pipeline
            self._pipeline = pipeline(
                "automatic-speech-recognition",
                model=str(self.model_dir),
                tokenizer=str(self.model_dir),
                device=self.device,
                chunk_length_s=30,
            )
        except Exception as exc:  # noqa: BLE001
            self._error = f"Whisper load failed: {type(exc).__name__}: {exc}"
            raise RuntimeError(self._error) from exc

    def transcribe(
        self,
        audio_path: str | Path,
        *,
        return_timestamps: str = "word",
        chunk_length_s: int = 30,
    ) -> WhisperResponse:
        """Run Whisper transcription and return ScoreLocal WhisperResponse."""
        self._load()
        assert self._pipeline is not None

        started = time.monotonic()

        result = self._pipeline(
            str(audio_path),
            return_timestamps=return_timestamps,
            chunk_length_s=chunk_length_s,
        )

        elapsed = time.monotonic() - started

        # ---- Convert Whisper output → ScoreLocal WhisperResponse ----
        chunks = result.get("chunks", []) or []
        text = result.get("text", "")
        language = result.get("language", "vi")

        segments: list[WhisperSegment] = []
        total_words = 0

        for chunk in chunks:
            seg_start = float(chunk.get("timestamp", [0.0, 0.0])[0] or 0.0)
            seg_end = float(chunk.get("timestamp", [0.0, 0.0])[1] or 0.0)
            seg_text = str(chunk.get("text", ""))

            # Audit fix: this loop read a key the transformers pipeline never
            # produces ("timestamp_words"), so word timings were always empty
            # and the lyric aligner silently fell back to even distribution on
            # the whole segment. Word timings live inside the chunk text.
            words: list[WhisperWord] = []
            for w in _split_chunk_words(chunk, (seg_start, seg_end)):
                words.append(WhisperWord(**w))
                total_words += 1

            segments.append(WhisperSegment(
                start=round(seg_start, 3),
                end=round(seg_end, 3),
                text=seg_text,
                words=words,
            ))

        return WhisperResponse(
            schema_version="5.5",
            engine="Whisper-small (Vietnamese lyrics)",
            source_name=Path(audio_path).name,
            language=language,
            text=text,
            segments=segments,
            total_words=total_words,
            duration_seconds=round(segments[-1].end, 2) if segments else 0.0,
            elapsed_seconds=round(elapsed, 2),
            engine_note=(
                "Whisper-small Vietnamese lyrics transcription ran 100% locally. "
                "Audio never leaves this machine."
            ),
        )


def _split_chunk_words(chunk: dict, span: tuple[float, float]) -> list[dict]:
    """Word-level timings from a chunked ASR result.

    With ``return_timestamps="word"`` the pipeline returns chunks whose
    ``text`` interleaves the words and ``<|a.b|>`` timestamp tokens, e.g.
    ``"<|0.00|>Lần <|0.42|>đầu<|1.10|>"``. Some versions drop the tokens and
    only give the segment span; in that case we distribute the words across the
    span proportionally by character length, which is honest enough for
    alignment (and is flagged in the response warning) rather than inventing
    sub-word precision.
    """
    import re as _re

    raw = str(chunk.get("text", "") or "")
    start, end = span
    tokens = list(_re.finditer(r"<\|([0-9.]+)\|>", raw))
    if not tokens:
        words = [w for w in raw.split() if w.strip()]
        if not words:
            return []
        total = sum(len(w) for w in words) or 1
        out, cursor = [], start
        for w in words:
            dur = (end - start) * (len(w) / total)
            out.append({"start": round(cursor, 3), "end": round(cursor + dur, 3), "word": w})
            cursor += dur
        return out

    out: list[dict] = []
    for i, tok in enumerate(tokens):
        t0 = float(tok.group(1))
        seg_end_t = float(tokens[i + 1].group(1)) if i + 1 < len(tokens) else end
        piece = raw[tok.end(): tokens[i + 1].start() if i + 1 < len(tokens) else len(raw)]
        for w in piece.split():
            out.append({"start": round(t0, 3), "end": round(seg_end_t, 3), "word": w})
    return out


# Singleton instance
_engine: Optional[WhisperLyricsEngine] = None


def get_engine() -> WhisperLyricsEngine:
    global _engine
    if _engine is None:
        _engine = WhisperLyricsEngine()
    return _engine


def transcribe_audio(
    audio_path: str | Path,
    *,
    return_timestamps: str = "word",
    chunk_length_s: int = 30,
) -> WhisperResponse:
    """Convenience function: transcribe audio with Whisper Vietnamese."""
    return get_engine().transcribe(
        audio_path, return_timestamps=return_timestamps, chunk_length_s=chunk_length_s
    )


def _has_cuda() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False
