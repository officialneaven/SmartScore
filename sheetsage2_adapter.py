r"""
ScoreLocal V5.4 — SheetSage2 Adapter
====================================

Wrapper around the local SheetSage2 model (E:\Work Hold\KiAm\SheetSage2\)
to provide full lead-sheet transcription as an alternative engine alongside
the existing BS-RoFormer + RMVPE pipeline.

SheetSage2 outputs:
  - Melody notes (vocal track 0, instrumental track 1) with pitch, start, end
  - Chord changes with key-aware spelling
  - Key changes
  - Beat / downbeat / meter
  - Structure sections (verse, chorus, bridge, etc.)
  - ABC notation text
  - MIDI bytes (melody + chords + playback)

Converts SheetSage2 events into ScoreLocal SSOT entities:
  NoteEvent, ChordChange, KeyChange, StructureSection
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Optional

import numpy as np

# Ensure SheetSage2 package is importable
SHEETSAGE2_DIR = Path(os.environ.get("SHEETSAGE2_DIR", r"E:\Work Hold\KiAm\SheetSage2"))
if str(SHEETSAGE2_DIR) not in sys.path:
    sys.path.insert(0, str(SHEETSAGE2_DIR))

import torch

from schemas import (
    NoteEvent, SheetSage2Note, SheetSage2Chord, SheetSage2Key,
    SheetSage2Structure, SheetSage2Beat, SheetSage2Response,
)

DEFAULT_SAMPLE_RATE = 24000  # SheetSage2 internal sampling rate


class SheetSage2Engine:
    """Lazy-loaded SheetSage2 transcription engine."""

    def __init__(self, model_dir: str | Path = SHEETSAGE2_DIR, dtype: str = "bf16"):
        self.model_dir = Path(model_dir)
        self.dtype = dtype
        self._model: Optional[object] = None
        self._device: Optional[str] = None
        self._error: Optional[str] = None

    @property
    def available(self) -> bool:
        """True if the model directory exists and has config.json + model.safetensors."""
        return (self.model_dir / "config.json").exists() and (self.model_dir / "model.safetensors").exists()

    @property
    def error(self) -> Optional[str]:
        return self._error

    def _load(self):
        if self._model is not None:
            return
        if not self.available:
            self._error = f"SheetSage2 model not found at {self.model_dir}"
            raise RuntimeError(self._error)
        try:
            import torch
            import json
            from safetensors.torch import load_file
            # Import SheetSage2 model as a package to resolve relative imports
            sys.path.insert(0, str(self.model_dir.parent))
            import SheetSage2.configuration_mert2 as cfg_mod
            import SheetSage2.modeling_sheetsage2 as ss2_mod
            MERT2Config = cfg_mod.MERT2Config
            SheetSage2Model = ss2_mod.SheetSage2Model
            device = "cuda" if torch.cuda.is_available() else "cpu"
            self._device = device
            # Build config manually from local JSON
            config = MERT2Config()
            config_json_path = self.model_dir / "config.json"
            if config_json_path.exists():
                config_data = json.loads(config_json_path.read_text(encoding="utf-8"))
                for k, v in config_data.items():
                    if k in ("_name_or_path", "base_model_name_or_path"):
                        continue
                    try:
                        setattr(config, k, v)
                    except AttributeError:
                        pass  # skip attributes the config class rejects
            # Add attributes expected by newer transformers versions
            extra_attrs = {
                "encoder_attn_implementation": "sdpa",
                "attn_implementation": "sdpa",
                "input_audio_length": None,
                "output_attentions": False,
                "output_hidden_states": False,
                "return_dict": True,
                "torchscript": False,
                "use_bfloat16": False,
                "use_cache": True,
                "add_cross_attention": False,
                "tie_word_embeddings": True,
                "pruned_heads": {},
                "tie_encoder_decoder": False,
                "decoder_start_token_id": None,
                "eos_token_id": None,
                "bos_token_id": None,
                "pad_token_id": None,
                "sep_token_id": None,
                "cls_token_id": None,
                "mask_token_id": None,
                "additional_special_tokens": [],
                "num_labels": 2,
                "problem_type": None,
                "classifier_dropout": None,
                "max_length": 2048,
                "gradient_checkpointing": False,
                "use_return_dict": True,
            }
            for attr, default_val in extra_attrs.items():
                if not hasattr(config, attr):
                    setattr(config, attr, default_val)
            # Instantiate model and load state dict directly (bypasses from_pretrained issues)
            # Note: weights_format="adapter" sets self.encoder=None; we override to "full"
            # so the encoder is created from backbone_config, then mark LoRA as merged.
            config.weights_format = "full"
            model = SheetSage2Model(config)
            state_dict = load_file(str(self.model_dir / "model.safetensors"))
            model.load_state_dict(state_dict, strict=False)
            model.lora_merged = True
            model.eval().to(device)
            if self.dtype == "bf16" and device == "cuda":
                model = model.to(dtype=torch.bfloat16)
            self._model = model
        except Exception as exc:  # noqa: BLE001
            self._error = f"SheetSage2 load failed: {type(exc).__name__}: {exc}"
            raise RuntimeError(self._error) from exc

    def transcribe(
        self,
        audio_path: str | Path,
        *,
        max_seconds: Optional[float] = None,
        preset: str = "default",
        melody_only: bool = False,
    ) -> SheetSage2Response:
        """Run SheetSage2 transcription and return ScoreLocal SSOT response."""
        self._load()
        assert self._model is not None

        started = time.monotonic()
        progress_events: list[dict] = []

        def report(stage: str, **fields):
            progress_events.append(dict(stage=stage, **fields))

        partial_warnings: list[str] = []
        try:
            result = self._model.transcribe(
                str(audio_path),
                output_dir=None,
                max_seconds=max_seconds,
                preset=preset,
                melody_only=melody_only,
                progress=report,
            )
        except ValueError as exc:
            # A token grammar/decode failure must not masquerade as a successful
            # empty transcription.
            raise RuntimeError(f"SheetSage2 token-decode failed: {exc}") from exc
        except RuntimeError as exc:
            # SheetSage2 can finish decoding useful events while declining to
            # build ABC because rhythm output is too sparse. Keep those events
            # for the editable score; report the notation limitation explicitly.
            partial = getattr(exc, "result", None)
            if not isinstance(partial, dict) or not partial.get("events"):
                raise
            result = partial
            reason = result.get("abc_error") or str(exc)
            partial_warnings.append(f"ABC unavailable; decoded events retained: {reason}")

        elapsed = time.monotonic() - started

        # ---- Convert SheetSage2 events → ScoreLocal SSOT entities ----
        events = result.get("events") or []
        duration = float(result.get("duration_seconds", 0.0))
        sr = DEFAULT_SAMPLE_RATE

        melody_notes: list[SheetSage2Note] = []
        chord_changes: list[SheetSage2Chord] = []
        key_changes: list[SheetSage2Key] = []
        structure_sections: list[SheetSage2Structure] = []
        beats: list[SheetSage2Beat] = []

        vocal_count = 0
        inst_count = 0

        for ev in events:
            t = float(ev.get("time", 0.0))
            values = ev.get("values", {})

            # Melody notes
            for note in values.get("melody", ()):
                pitch = int(note.get("pitch", 60))
                end_time = float(note.get("end_time", t + 0.04))
                track = int(note.get("track", 0))
                start_sample = int(round(t * sr))
                end_sample = int(round(end_time * sr))
                if end_sample <= start_sample:
                    end_sample = start_sample + int(round(0.04 * sr))
                sn = SheetSage2Note(
                    startSample=start_sample,
                    endSample=end_sample,
                    midi=pitch,
                    track=track,
                    source="vocal" if track == 0 else "instrumental",
                    confidence=float(note.get("confidence", 1.0)),
                )
                melody_notes.append(sn)
                if track == 0:
                    vocal_count += 1
                else:
                    inst_count += 1

            # Chord changes
            if "chord" in values:
                chord_changes.append(SheetSage2Chord(
                    startSample=int(round(t * sr)),
                    symbol=str(values["chord"]),
                    key=str(values.get("key", "")),
                ))

            # Key changes
            if "key" in values and values["key"]:
                key_changes.append(SheetSage2Key(
                    startSample=int(round(t * sr)),
                    key=str(values["key"]),
                ))

            # Structure sections
            if "structure" in values and values["structure"]:
                structure_sections.append(SheetSage2Structure(
                    startSample=int(round(t * sr)),
                    section=str(values["structure"]),
                ))

            # Beats / downbeats
            rhythm = values.get("rhythm", {})
            if rhythm:
                beats.append(SheetSage2Beat(
                    time=t,
                    meter=rhythm.get("meter", [4, 4]),
                    eighth_position=rhythm.get("eighth_position"),
                ))

        # ---- Derive BPM from beats ----
        bpm = 120.0
        bpm_conf = 0.5
        beat_times = [b.time for b in beats]
        if len(beat_times) >= 2:
            intervals = np.diff(beat_times)
            intervals = intervals[intervals > 0]
            if len(intervals):
                median_iv = float(np.median(intervals))
                bpm = 60.0 / median_iv if median_iv > 0 else 120.0
                bpm_conf = min(1.0, 1.0 / (1.0 + float(np.std(intervals)) / max(median_iv, 1e-6)))

        # Use first key change as project key, default C
        project_key = key_changes[0].key if key_changes else "C"
        project_meter = "4/4"
        if beats:
            m = beats[0].meter
            if isinstance(m, (list, tuple)) and len(m) == 2:
                project_meter = f"{int(m[0])}/{int(m[1])}"

        ss2_response = SheetSage2Response(
            schema_version="5.4",
            engine="SheetSage2 (MERT-v2-FullSong)",
            source_name=Path(audio_path).name,
            duration_seconds=duration,
            sample_rate=sr,
            bpm=round(bpm, 2),
            bpm_confidence=round(bpm_conf, 3),
            meter=project_meter,
            key=project_key,
            melody_notes=melody_notes,
            chord_changes=chord_changes,
            key_changes=key_changes,
            structure_sections=structure_sections,
            beats=beats,
            abc=result.get("abc") or "",
            midi=result.get("midi") or b"",
            playback=result.get("playback") or {},
            events=events,
            vocal_note_count=vocal_count,
            instrumental_note_count=inst_count,
            elapsed_seconds=round(elapsed, 2),
            warnings=[*(result.get("warnings") or []), *partial_warnings],
            engine_note=(
                "SheetSage2 transcription ran 100% locally on MERT-v2-FullSong. "
                "Audio never leaves this machine."
            ),
        )
        return ss2_response


# Singleton instance
_engine: Optional[SheetSage2Engine] = None


def get_engine() -> SheetSage2Engine:
    global _engine
    if _engine is None:
        _engine = SheetSage2Engine()
    return _engine


def transcribe_audio(
    audio_path: str | Path,
    *,
    max_seconds: Optional[float] = None,
    preset: str = "default",
    melody_only: bool = False,
) -> SheetSage2Response:
    """Convenience function: transcribe audio with SheetSage2."""
    return get_engine().transcribe(
        audio_path, max_seconds=max_seconds, preset=preset, melody_only=melody_only
    )


# ---------------------------------------------------------------------------
# Khối B — SheetSage2 chunking để vượt quá giới hạn token (V5.4)
# ---------------------------------------------------------------------------

import soundfile as sf  # noqa: E402


def _merge_melody_notes(
    notes: list[dict], boundary_tolerance_seconds: float = 0.05, sample_rate: int = 24000
) -> list[dict]:
    """Gộp danh sách nốt từ nhiều chunk, loại trùng tại ranh giới.

    Hai nốt được coi là trùng nếu khoảng cách startSample < boundary_tolerance_seconds
    và cùng midi. Giữ nốt có confidence cao hơn.
    """
    if not notes:
        return []
    tol_samples = int(round(boundary_tolerance_seconds * sample_rate))
    sorted_notes = sorted(notes, key=lambda n: (int(n.get("startSample", 0)), int(n.get("midi", 0))))
    merged: list[dict] = []
    for note in sorted_notes:
        if merged:
            last = merged[-1]
            if (
                abs(int(note.get("startSample", 0)) - int(last.get("startSample", 0))) <= tol_samples
                and int(note.get("midi", 0)) == int(last.get("midi", 0))
            ):
                if float(note.get("confidence", 0.0)) > float(last.get("confidence", 0.0)):
                    merged[-1] = note
                merged[-1]["endSample"] = max(int(last.get("endSample", 0)), int(note.get("endSample", 0)))
                continue
        merged.append(dict(note))
    return merged


def transcribe_with_chunking(
    audio_path: str | Path,
    *,
    chunk_seconds: float = 15.0,
    overlap_seconds: float = 2.0,
    retry_seconds: float = 7.5,
    max_seconds: Optional[float] = None,
    preset: str = "default",
    melody_only: bool = False,
) -> SheetSage2Response:
    """Transcribe audio bằng SheetSage2 với cơ chế chunking để tránh token-limit."""
    audio_path = Path(audio_path)
    info = sf.info(str(audio_path))
    sample_rate = int(info.samplerate)
    total_frames = int(info.frames)
    duration = total_frames / sample_rate
    if max_seconds is not None:
        duration = min(duration, max_seconds)
        total_frames = int(duration * sample_rate)
    chunk_frames = int(round(chunk_seconds * sample_rate))
    retry_frames = int(round(retry_seconds * sample_rate))
    all_notes: list[dict] = []
    all_chords: list[dict] = []
    all_keys: list[dict] = []
    all_beats: list[dict] = []
    warnings: list[str] = []
    elapsed_total = 0.0
    start_frame = 0
    while start_frame < total_frames:
        end_frame = min(start_frame + chunk_frames, total_frames)
        chunk_path = audio_path.with_name(f".chunk_{start_frame}_{end_frame}.wav")
        try:
            data, _sr = sf.read(str(audio_path), frames=end_frame - start_frame, start=start_frame)
            if data.ndim > 1:
                data = data.mean(axis=1)
            sf.write(str(chunk_path), data, sample_rate)
        except Exception as exc:
            warnings.append(f"Không thể đọc chunk {start_frame}-{end_frame}: {exc}")
            start_frame = end_frame
            continue
        try:
            import time as _time
            t0 = _time.time()
            response = get_engine().transcribe(chunk_path, max_seconds=None, preset=preset, melody_only=melody_only)
            elapsed_total += _time.time() - t0
        except RuntimeError as exc:
            msg = str(exc)
            if "token" in msg.lower() or "limit" in msg.lower():
                sub_frame = start_frame
                while sub_frame < end_frame:
                    sub_end = min(sub_frame + retry_frames, end_frame)
                    sub_path = audio_path.with_name(f".retry_{sub_frame}_{sub_end}.wav")
                    try:
                        sdata, _ = sf.read(str(audio_path), frames=sub_end - sub_frame, start=sub_frame)
                        if sdata.ndim > 1:
                            sdata = sdata.mean(axis=1)
                        sf.write(str(sub_path), sdata, sample_rate)
                        t0 = _time.time()
                        sub_resp = get_engine().transcribe(sub_path, max_seconds=None, preset=preset, melody_only=melody_only)
                        elapsed_total += _time.time() - t0
                        all_notes.extend([n.model_dump() for n in sub_resp.melody_notes])
                        all_chords.extend([c.model_dump() for c in sub_resp.chord_changes])
                        all_keys.extend([k.model_dump() for k in sub_resp.key_changes])
                        all_beats.extend([b.model_dump() for b in sub_resp.beats])
                        warnings.extend(sub_resp.warnings)
                    except Exception as sub_exc:
                        warnings.append(f"Sub-chunk {sub_frame}-{sub_end} thất bại: {sub_exc}")
                    finally:
                        try:
                            sub_path.unlink(missing_ok=True)
                        except OSError:
                            pass
                    sub_frame = sub_end
            else:
                warnings.append(f"Chunk {start_frame}-{end_frame} thất bại: {msg}")
        else:
            all_notes.extend([n.model_dump() for n in response.melody_notes])
            all_chords.extend([c.model_dump() for c in response.chord_changes])
            all_keys.extend([k.model_dump() for k in response.key_changes])
            all_beats.extend([b.model_dump() for b in response.beats])
            warnings.extend(response.warnings)
        finally:
            try:
                chunk_path.unlink(missing_ok=True)
            except OSError:
                pass
        start_frame = end_frame

    merged_notes = _merge_melody_notes(all_notes, sample_rate=sample_rate)

    def _rebuild_notes(raw: list[dict]) -> list:
        from schemas import SheetSage2Note

        return [
            SheetSage2Note(
                startSample=int(n.get("startSample", 0)),
                endSample=int(n.get("endSample", 0)),
                midi=int(n.get("midi", 0)),
                track=int(n.get("track", 0)),
                source=str(n.get("source", "vocal")),
                confidence=float(n.get("confidence", 1.0)),
            )
            for n in raw
        ]

    def _rebuild_chords(raw: list[dict]) -> list:
        from schemas import SheetSage2Chord

        return [
            SheetSage2Chord(
                startSample=int(c.get("startSample", 0)),
                symbol=str(c.get("symbol", "")),
                key=str(c.get("key", "")),
            )
            for c in raw
        ]

    def _rebuild_keys(raw: list[dict]) -> list:
        from schemas import SheetSage2Key

        return [
            SheetSage2Key(startSample=int(k.get("startSample", 0)), key=str(k.get("key", "C")))
            for k in raw
        ]

    bpm = 120.0
    beat_times = [b.get("time", 0.0) for b in all_beats if isinstance(b, dict)]
    if len(beat_times) >= 2:
        import numpy as _np

        intervals = _np.diff(sorted(beat_times))
        intervals = intervals[intervals > 0]
        if len(intervals):
            median_iv = float(_np.median(intervals))
            bpm = 60.0 / median_iv if median_iv > 0 else 120.0

    meter = "4/4"
    key = "C"
    if all_keys and isinstance(all_keys[0], dict):
        key = str(all_keys[0].get("key", "C"))
    if all_beats and isinstance(all_beats[0], dict):
        m = all_beats[0].get("meter", [4, 4])
        if isinstance(m, (list, tuple)) and len(m) == 2:
            meter = f"{int(m[0])}/{int(m[1])}"

    from schemas import SheetSage2Response

    return SheetSage2Response(
        schema_version="5.4",
        engine="SheetSage2 (MERT-v2-FullSong, chunked)",
        source_name=audio_path.name,
        duration_seconds=duration,
        sample_rate=sample_rate,
        bpm=round(bpm, 2),
        bpm_confidence=0.5,
        meter=meter,
        key=key,
        melody_notes=_rebuild_notes(merged_notes),
        chord_changes=_rebuild_chords(all_chords),
        key_changes=_rebuild_keys(all_keys),
        structure_sections=[],
        beats=[],
        abc="",
        midi=b"",
        playback={},
        events=[],
        vocal_note_count=sum(1 for n in merged_notes if int(n.get("track", 0)) == 0),
        instrumental_note_count=sum(1 for n in merged_notes if int(n.get("track", 0)) == 1),
        elapsed_seconds=round(elapsed_total, 2),
        warnings=warnings,
        engine_note=(
            "SheetSage2 transcription ran 100% locally with chunking. Audio never leaves this machine."
        ),
    )
