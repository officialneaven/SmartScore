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

WHISPER_DIR = Path(os.environ.get("WHISPER_DIR", r"E:\Work Hold\KiAm\whisper-small-vietnamese-lyrics-transcription"))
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
        return (self.model_dir / "config.json").exists() and (self.model_dir / "model.safetensors").exists()

    @property
    def error(self) -> Optional[str]:
        return self._error

    def _load(self):
        if self._pipeline is not None:
            return
        if not self.available:
            self._error = f"Whisper model not found at {self.model_dir}"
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

        previous_end = 0.0
        for chunk in chunks:
            timestamp = chunk.get("timestamp", [previous_end, previous_end]) or [previous_end, previous_end]
            seg_start = float(timestamp[0]) if len(timestamp) > 0 and timestamp[0] is not None else previous_end
            seg_end = float(timestamp[1]) if len(timestamp) > 1 and timestamp[1] is not None else seg_start
            seg_text = str(chunk.get("text", ""))

            words: list[WhisperWord] = []
            for w in chunk.get("timestamp_words", []) or []:
                w_start = float(w[0]) if w[0] is not None else seg_start
                w_end = float(w[1]) if w[1] is not None else seg_end
                w_text = str(w[2]).strip()
                if w_text:
                    words.append(WhisperWord(
                        start=round(w_start, 3),
                        end=round(w_end, 3),
                        word=w_text,
                    ))

            # Transformers' `return_timestamps="word"` emits one `{text, timestamp}`
            # chunk per word. V5.4 used `timestamp_words`, which is not a Transformers
            # output key, so the old adapter returned hundreds of segments but zero
            # timed words. Preserve that native word-level timestamp as a real word.
            word_text = seg_text.strip()
            if not words and word_text and seg_end >= seg_start:
                words.append(WhisperWord(
                    start=round(seg_start, 3),
                    end=round(seg_end, 3),
                    word=word_text,
                ))
            total_words += len(words)
            previous_end = max(previous_end, seg_end)

            segments.append(WhisperSegment(
                start=round(seg_start, 3),
                end=round(seg_end, 3),
                text=seg_text,
                words=words,
            ))

        return WhisperResponse(
            schema_version="5.4",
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
