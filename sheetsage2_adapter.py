"""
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
# Audit fix: the default used to be a hard-coded Windows path from the author's
# machine. The vendored checkpoints (models/sheetsage2, Git LFS) come first.
_HERE = Path(__file__).resolve().parent
SHEETSAGE2_DIR = Path(os.environ.get("SHEETSAGE2_DIR", _HERE / "models" / "sheetsage2"))
if str(SHEETSAGE2_DIR) not in sys.path:
    sys.path.insert(0, str(SHEETSAGE2_DIR))

# Audit fix (merge): `import torch` at module scope made the WHOLE server
# unimportable on a machine without torch — every endpoint (even /api/health and
# /api/session/analyze, which never need Sheet Sage 2) returned 500. The
# optional engine is now imported lazily and reports itself as unavailable.
try:  # optional heavy dependency
    import torch  # noqa: F401
    _TORCH_ERROR = None
except Exception as _exc:  # pragma: no cover - depends on the machine
    torch = None
    _TORCH_ERROR = f"PyTorch missing ({_exc.__class__.__name__})"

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
        """True only if torch is importable AND the weights look like real
        weights.

        Audit fix: the old check used `Path.exists()`, so an un-pulled Git LFS
        pointer file (130 bytes of text) counted as "available" and the failure
        surfaced much later as a confusing load error.
        """
        if torch is None:
            return False
        cfg = self.model_dir / "config.json"
        wts = self.model_dir / "model.safetensors"
        if not cfg.exists() or not wts.exists():
            return False
        try:
            if wts.stat().st_size < 10_000_000:   # LFS pointer, not weights
                return False
            with wts.open("rb") as fh:
                head = fh.read(64)
            return not head.startswith(b"version https://git-lfs")
        except OSError:
            return False

    @property
    def status_note(self) -> str:
        """Why the engine cannot run, in one sentence for /api/capabilities."""
        if torch is None:
            return f"PyTorch missing — {_TORCH_ERROR}; pip install torch"
        if not (self.model_dir / "config.json").exists():
            return f"Sheet Sage 2 config not found at {self.model_dir}"
        wts = self.model_dir / "model.safetensors"
        if not wts.exists():
            return f"Sheet Sage 2 weights not found at {wts}"
        if wts.stat().st_size < 10_000_000:
            return "Sheet Sage 2 weights are a Git LFS pointer — run `git lfs pull`"
        return "ready"

    @property
    def error(self) -> Optional[str]:
        return self._error

    def _load(self):
        if self._model is not None:
            return
        if not self.available:
            # Say *why*: "not found" was wrong for a Git LFS stub and sent
            # people looking for a missing download instead of `git lfs pull`.
            self._error = self.status_note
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
            # Model loaded but token decoding failed (grammar constraint violation
            # during generation). Return empty result with warning instead of crash.
            elapsed = time.monotonic() - started
            return SheetSage2Response(
                schema_version="5.4",
                engine="SheetSage2 (MERT-v2-FullSong)",
                source_name=Path(audio_path).name,
                duration_seconds=0.0,
                sample_rate=DEFAULT_SAMPLE_RATE,
                bpm=120.0,
                bpm_confidence=0.0,
                meter="4/4",
                key="C",
                melody_notes=[],
                chord_changes=[],
                key_changes=[],
                structure_sections=[],
                beats=[],
                abc="",
                midi=b"",
                playback={},
                events=[],
                vocal_note_count=0,
                instrumental_note_count=0,
                elapsed_seconds=round(elapsed, 2),
                warnings=[f"SheetSage2 token-decode failed: {exc}"],
            engine_note=(
                "SheetSage2 model loaded but token decoding failed. "
                "Model may need full MERT-v2 parent weights merged. "
                "Audio never leaves this machine."
            ),
        )

        elapsed = time.monotonic() - started

        # ---- Convert SheetSage2 events → ScoreLocal SSOT entities ----
        events = result.get("events", [])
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
                    start_sample=start_sample,
                    end_sample=end_sample,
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
                    start_sample=int(round(t * sr)),
                    symbol=str(values["chord"]),
                    key=str(values.get("key", "")),
                ))

            # Key changes
            if "key" in values and values["key"]:
                key_changes.append(SheetSage2Key(
                    start_sample=int(round(t * sr)),
                    key=str(values["key"]),
                ))

            # Structure sections
            if "structure" in values and values["structure"]:
                structure_sections.append(SheetSage2Structure(
                    start_sample=int(round(t * sr)),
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
            abc=result.get("abc", ""),
            midi=result.get("midi", b""),
            playback=result.get("playback", {}),
            events=events,
            vocal_note_count=vocal_count,
            instrumental_note_count=inst_count,
            elapsed_seconds=round(elapsed, 2),
            warnings=result.get("warnings", []),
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
