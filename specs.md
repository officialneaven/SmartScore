# ScoreLocal V5.2 — Comprehensive Specification

---

## 1. North-Star Workflow

### Product priorities (updated 2026-11-13)

1. **Professional vocal melody transcription (P0):** from an isolated vocal stem, recover the sung melody as a musically readable score, including pitch bends, slides, vibrato, melisma, repeated-note articulation, rests, timing, and note durations. Treat frame-level F0 as evidence, not as finished notation. Preserve expressive timing and provide confidence/uncertain spans for review.
2. **Fully editable score preview (P0):** every visible score object (notes, rests, lyrics, chords, barlines, markings, and layout-level elements) must map to an editable canonical entity. Select and drag to reposition/resize where meaningful; double-click to create, read, update, or delete through an inspector/context workflow. Edits must persist in the SSOT and support undo/redo.
3. Lyrics recognition/alignment (P1): Whisper transcript and syllable-to-note alignment support the score, but must not hide or fabricate melody events to force a match.

Acceptance should be measured against manually annotated vocal-stem excerpts and professional notation review, not synthetic sine-wave pitch checks alone. The current RMVPE → threshold segmentation path is a prototype baseline and does not yet meet the professional-melody target; the existing piano-roll/SVG editor also does not satisfy the all-score-object interaction target.

### Revised workflow

`Audio → vocal stem → expressive pitch/onset evidence → melody event reconstruction + confidence → notation quantization/engraving → editable score preview ↔ canonical SSOT → exports`

Whisper transcription and forced/phonetic alignment feed lyrics as a separate synchronized layer. Keep the source timing and raw pitch evidence available so notation choices remain reviewable and editable.

`
User drops folder → Desktop Launcher → FastAPI Service (Python 3.10+, CUDA/MPS)
    → BS-RoFormer (5-stem) → RMVPE (pitch) → Librosa (BPM, beats, key)
    → Segmentation (heuristic + ML) → Quality Gate
    → JSON (NoteEvent[] + LyricSyllable[] + ProjectMeta) → /analyze response
    → Frontend (React + Tone.js + VexFlow) renders piano-roll + lyrics + deck
`

- **Single Source of Truth (SSOT)**: /analyze response JSON is the only contract between backend and frontend.
- **No intermediate files** written to disk during analysis (except optional cache).
- **Deterministic IDs**: 
ote-{uuid}, syllable-{uuid}, section-{uuid}.

---

## 2. Architecture Comparison

| Layer          | V5 (Current)                    | V5.2 (Target)                              |
|----------------|----------------------------------|--------------------------------------------|
| Separation     | Spleeter (4-stem, CPU)           | **BS-RoFormer (5-stem, GPU/MPS)**          |
| Pitch          | CREPE (CPU, slow)                | **RMVPE (GPU/MPS, 10× faster)**            |
| Segmentation   | Librosa only (heuristic)         | **Heuristic + ML (boundary refinement)**   |
| BPM/Key        | Librosa (basic)                  | **Librosa + madmom (robust)**              |
| Quality Gate   | None                             | **MOS predictor + SNR/DR checks**          |
| API            | Flask, sync, no schema           | **FastAPI + Pydantic, OpenAPI, async**     |
| Frontend       | Vanilla JS, Canvas               | **React 18 + Vite + Tone.js + VexFlow**    |
| Launcher       | .bat + .sh (fragile)             | **Python launcher + PyInstaller onefile**  |
| GPU            | CUDA only (NVIDIA)               | **CUDA + MPS (Apple Silicon) + CPU fallback** |
| Config         | Hard-coded                       | **YAML + env overrides**                   |
| Tests          | None                             | **pytest (unit + contract + golden)**      |
| CI/CD          | None                             | **GitHub Actions (lint, type, test, build)** |

---

## 3. SSOT Entities (Pydantic Models)

`python
# backend/schemas.py
from pydantic import BaseModel, Field
from typing import List, Optional, Literal
from uuid import UUID, uuid4

class NoteEvent(BaseModel):
    id: str = Field(default_factory=lambda: f"note-{uuid4()}")
    pitch_midi: int = Field(ge=0, le=127)
    onset_sec: float = Field(ge=0)
    offset_sec: float = Field(ge=0)
    velocity: int = Field(default=64, ge=0, le=127)
    stem: Literal["vocals", "drums", "bass", "piano", "other"]
    confidence: float = Field(default=1.0, ge=0, le=1)
    track_index: int = Field(default=0, ge=0)

class LyricSyllable(BaseModel):
    id: str = Field(default_factory=lambda: f"syllable-{uuid4()}")
    text: str
    onset_sec: float = Field(ge=0)
    offset_sec: float = Field(ge=0)
    note_id: Optional[str] = None  # links to NoteEvent.id
    confidence: float = Field(default=1.0, ge=0, le=1)

class Section(BaseModel):
    id: str = Field(default_factory=lambda: f"section-{uuid4()}")
    label: Literal["intro", "verse", "chorus", "bridge", "outro", "pre-chorus", "post-chorus", "solo", "unknown"]
    onset_sec: float
    offset_sec: float
    confidence: float = Field(default=0.5, ge=0, le=1)

class ProjectMeta(BaseModel):
    version: str = "5.2"
    source_path: str
    duration_sec: float
    sample_rate: int = 44100
    bpm: float
    key: str  # e.g., "C# minor"
    time_signature: str = "4/4"
    stems: List[str] = ["vocals", "drums", "bass", "piano", "other"]
    quality_gate: dict  # {"passed": bool, "metrics": {...}}
    created_at: str  # ISO8601

class AnalyzeResponse(BaseModel):
    project: ProjectMeta
    notes: List[NoteEvent]
    syllables: List[LyricSyllable]
    sections: List[Section]
`

---

## 4. ML Pipeline Details

### 4.1 Stem Separation — BS-RoFormer
- **Model**: s_roformer_5stem (5 stems: vocals, drums, bass, piano, other)
- **Backend**: udio-separator lib (wraps ONNX + PyTorch)
- **Device selection**: cuda → mps → cpu
- **Chunking**: 10 s overlap-add (configurable)
- **Output**: 44.1 kHz float32 WAV per stem (in-memory, optional cache to ~/.scorelocal/cache/stems/)

### 4.2 Pitch Extraction — RMVPE
- **Model**: mvpe.pt (360 MB)
- **Input**: vocals stem only
- **Hop size**: 160 samples (2.9 ms @ 44.1 kHz)
- **Output**: F0 contour (Hz), voiced/unvoiced probability
- **Post-process**: median filter (3 frames), contour → MIDI note segmentation (minimum note 50 ms)

### 4.3 Segmentation (Structure)
1. **Heuristic**: Librosa segment.agglomerative on chroma + RMS + spectral centroid
2. **ML refinement**: music-segmentation (Transformer, 200 ms frames) → boundary probabilities
3. **Merge**: Viterbi alignment of heuristic + ML boundaries
4. **Label mapping**: heuristic rules + key/BPM context → canonical labels

### 4.4 BPM & Key
- **BPM**: librosa.beat.beat_track + madmom.DBNDownBeatTrackingProcessor (consensus)
- **Key**: librosa.key.key_estimate on chroma (Krumhansl-Schmuckler) + madmom key confirmation

### 4.5 Quality Gate
| Metric | Threshold | Action |
|--------|-----------|--------|
| MOS (DNSMOS) | ≥ 3.5 | Pass |
| SNR (vocals) | ≥ 15 dB | Pass |
| Dynamic Range | ≥ 6 dB | Pass |
| Stem separation SI-SDR | ≥ 7 dB | Pass |
| **Any fail** | — | Mark quality_gate.passed=false, include metrics, still return results |

---

## 5. API Contract (FastAPI)

`python
# backend/main.py
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from schemas import AnalyzeResponse
import uvicorn

app = FastAPI(title="ScoreLocal API", version="5.2.0")

@app.get("/health")
async def health():
    return {"status": "ok", "version": "5.2.0", "device": get_device()}

@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    folder: UploadFile = File(...),  # zip or multipart folder
    config: Optional[str] = None     # YAML override
):
    # 1. unzip to temp dir
    # 2. run pipeline (async, background task)
    # 3. return JSON
    pass

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8765)
`

- **Port**: 8765 (configurable via SCORELOCAL_PORT)
- **CORS**: Allow http://localhost:5173 (Vite dev) + 	auri://localhost (desktop)
- **Timeout**: 30 min (configurable)
- **Streaming**: Server-Sent Events /analyze/stream for progress updates

---

## 6. Frontend Capabilities & Gaps

| Feature | Status | Notes |
|---------|--------|-------|
| Piano Roll (Tone.js + VexFlow) | ✅ Core | NoteEvent rendering, zoom/pan, velocity color |
| Lyrics Timeline | ✅ Core | Syllable alignment, karaoke highlight |
| Section Deck | ✅ Core | Drag-reorder, label edit, export |
| Playback (Tone.js) | ✅ Core | Stems solo/mute, scrub, loop |
| MIDI Export | 🟡 Partial | NoteEvent → SMF Type 1 (missing meta) |
| MusicXML Export | ❌ Missing | VexFlow → MusicXML bridge needed |
| Project Save/Load | ❌ Missing | IndexedDB + File System Access API |
| Undo/Redo | ❌ Missing | Command pattern |

### Updated editing target

The P0 target is an **engraved score editor**, not only a piano roll. Every rendered item must have a stable entity ID and hit target, with direct manipulation and double-click CRUD. Define explicit editing semantics for pitch, onset, duration, lyric text/alignment, chord symbol, and notation attributes; route every operation through SSOT commands so save/load, undo/redo, playback, and exports agree. The current specification lists piano-roll editing but does not yet define this score-surface interaction contract.
| Keyboard Shortcuts | 🟡 Partial | Space=play, arrows=nav, missing zoom |
| Dark/Light Theme | ✅ Done | CSS variables |
| Responsive Layout | ✅ Done | Sidebar collapsible |
| Accessibility (ARIA) | 🟡 Partial | Focus management, labels |

---

## 7. Windows-Specific Requirements

| Issue | Fix |
|-------|-----|
| Launcher .bat fails on spaces in path | **Python launcher** (launcher.py) → PyInstaller --onefile --noconsole |
| Path length > 260 | Enable long paths (git config --system core.longpaths true), use \\?\ prefix |
| CUDA DLL hell | Vendor cudart64_110.dll, cublas64_11.dll in launcher bundle |
| MPS not available | Graceful fallback to CPU with warning toast |
| Firewall blocks localhost:8765 | Launcher adds 
etsh advfirewall rule on first run (admin) |
| Antivirus false positive | Code-sign launcher (signtool), notarize equivalent |
| Python embeddable | Use python-3.10-embed-amd64.zip + pip install --target |

---

## 8. File Structure

`
ScoreLocal_V5.2/
├── backend/
│   ├── main.py                 # FastAPI entry
│   ├── schemas.py              # Pydantic models (SSOT)
│   ├── pipeline/
│   │   ├── __init__.py
│   │   ├── separate.py         # BS-RoFormer wrapper
│   │   ├── pitch.py            # RMVPE wrapper
│   │   ├── segment.py          # Structure segmentation
│   │   ├── bpm_key.py          # BPM/Key consensus
│   │   ├── quality.py          # Quality gate
│   │   └── orchestrator.py     # Async pipeline coordinator
│   ├── config.yaml             # Default config
│   ├── requirements.txt        # Pinned deps
│   └── tests/
│       ├── test_schemas.py
│       ├── test_pipeline.py
│       └── golden/             # Golden JSON fixtures
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── main.tsx
│   │   ├── App.tsx
│   │   ├── components/
│   │   │   ├── PianoRoll.tsx
│   │   │   ├── LyricsTimeline.tsx
│   │   │   ├── SectionDeck.tsx
│   │   │   ├── PlaybackControls.tsx
│   │   │   └── Toolbar.tsx
│   │   ├── hooks/
│   │   │   ├── useAnalysis.ts
│   │   │   └── usePlayback.ts
│   │   ├── services/
│   │   │   └── api.ts
│   │   ├── store/
│   │   │   └── project.ts      # Zustand + persistence
│   │   └── styles/
│   │       └── globals.css
│   └── index.html
├── launcher/
│   ├── launcher.py             # Cross-platform GUI (Tkinter/CustomTkinter)
│   ├── build.spec              # PyInstaller spec
│   ├── assets/
│   │   └── icon.ico / icon.icns
│   └── requirements.txt
├── docker/
│   ├── Dockerfile.backend
│   ├── Dockerfile.frontend
│   └── docker-compose.yml
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── release.yml
├── config.yaml                 # Root config (merged with backend/config.yaml)
├── README.md
├── LICENSE
└── SPECS.md                    # This file
`

---

## 9. Acceptance Criteria

### 9.1 Bootstrap (P0)
- [ ] python -m venv .venv && pip install -r backend/requirements.txt succeeds on Windows/macOS/Linux
- [ ] cd frontend && npm ci && npm run build succeeds
- [ ] python launcher/launcher.py opens GUI, detects Python env, starts API on 8765
- [ ] /health returns {"status":"ok","device":"cuda|mps|cpu"}

### 9.2 Analysis (P1)
- [ ] Drop folder with 3–5 min stereo WAV/MP3 → /analyze returns valid AnalyzeResponse in < 60 s (GPU) / < 180 s (CPU)
- [ ] Output matches schemas.py exactly (validated by Pydantic)
- [ ] Stems: 5 files, 44.1 kHz, float32
- [ ] Pitch: RMVPE contour → NoteEvent[] (≤ 2% false positive rate on test set)
- [ ] Sections: ≥ 4 labels, boundaries ±1 s vs manual annotation
- [ ] BPM: ±2 BPM vs ground truth
- [ ] Key: exact match vs ground truth
- [ ] Quality gate metrics present, passed boolean correct

### 9.2a Vocal melody quality (P0)
- [ ] Evaluate on a representative, manually annotated vocal-stem set, including melisma, slides, vibrato, repeated pitches, breathy/rough vocals, and accompaniment leakage.
- [ ] Report note-level onset/offset and pitch metrics, event precision/recall, and melodic contour accuracy; separate expressive deviations from transcription errors.
- [ ] Retain source F0/onset evidence and confidence per event; uncertain regions remain reviewable rather than silently forced into notes.
- [ ] Engraved output preserves meaningful ornaments and expressive timing while producing readable notation; verify with musician review and MusicXML round-trip into notation software.

### 9.3 Frontend (P1)
- [ ] Piano roll renders all NoteEvents, zoom 0.1×–10×, pan, velocity heatmap
- [ ] Lyrics timeline highlights syllable on playback
- [ ] Section deck shows labels, drag-reorder persists in store
- [ ] Playback: solo/mute stems, scrub, loop region, 0.5×–2× speed
- [ ] MIDI export → valid SMF Type 1 playable in DAW
- [ ] Project save/load via File System Access API (Chrome/Edge) + IndexedDB fallback

### 9.3a Editable score preview (P0)
- [ ] Every visible score element is selectable and backed by a stable SSOT entity (including notation-only elements).
- [ ] Drag notes to change pitch/onset; drag handles to change duration; drag lyrics/chords to adjust alignment/placement.
- [ ] Double-click an empty staff position to create a note/rest or supported annotation; double-click an entity to edit; delete via keyboard/context action.
- [ ] All edits update playback and exports, persist across save/reopen, and support undo/redo.

## 9.4 Delivery plan using the instruction repo's planning gates

This plan applies the reference repository's 5W+3Q, forward/backward traceability, evidence-based status, and independent QC concepts to this desktop audio-to-score project. The reference repo is process guidance; its SaaS, production deployment, and eight-agent staffing assumptions are not product requirements here. No item below is marked complete without implementation evidence.

| Order | Work package / owner | Deliverable and acceptance evidence | Dependency / status |
|---|---|---|---|
| 0 | Architect + BA | Requirements split by melody, notation, editor, lyrics, exports; user flow including error/review paths; SSOT entity/command map; fixed scope and non-goals | Start here; ☐ Not done |
| 1 | Data + Architect | Annotated vocal-stem evaluation set, covering melisma, slides, vibrato, repeated notes, voice types and separation leakage; annotation guide and baseline metrics | Requires representative licensed audio and annotation decisions; ☐ Not done |
| 2 | BE/Data | Reproducible melody benchmark comparing pitch/onset/event reconstruction approaches; metrics for pitch, onset/offset, event P/R/F1 and contour; saved raw evidence/confidence | Depends on 1; no model selection by synthetic tones alone; ☐ Not done |
| 3 | BE/Data + QC | Improved event reconstruction and readable-notation stage, evaluated against the set; documented failure cases and uncertainty handling | Depends on 2; gate on measured gains plus musician review; ☐ Not done |
| 4 | Architect + FE + BE | Score-editor flow and data contract: stable IDs for every displayed object, drag semantics, double-click create/edit, delete, command history, selection and hit-testing | Can design alongside 1–3; ☐ Not done |
| 5 | FE + BE | Implement score-surface editing against SSOT; persistence, undo/redo, playback/export consistency | Depends on 4; demonstrate each entity/action in running preview; ☐ Not done |
| 6 | BE + FE + QC | Whisper transcript and syllable alignment as a separately editable layer; Vietnamese checks and mismatch/low-confidence review | After melody/editor contract; ☐ Not done |
| 7 | QC + independent reviewer | Forward trace from requirements to UI/engine and backward trace from “professional editable score” to required evidence; regression and import/export checks | Each release candidate; ☐ Not done |

### Work-item contract and progress report

Before implementation, each work item records: **What** deliverable, **Where** modules/screens, **When** milestone/gate, **How** approach and evidence, **Who** single owner. Progress and handoff record **Missing**, **Bottleneck** (with responsible owner), and **OK** (verified work). QC asks why each item is unfinished and checks both requirement-to-result and acceptance-to-evidence paths. Use project-specific build/run commands; derive them from the actual launcher and package files rather than copying commands from the instruction repository. Do not report a feature complete from a plan, checklist, or synthetic-only demonstration.

### 9.4 Robustness (P2)
- [ ] 10 consecutive analyses without memory leak (monitor RSS)
- [ ] Cancel analysis mid-flight → clean temp dir, API returns 499
- [ ] Corrupt audio → 400 with error detail, no crash
- [ ] Missing model weights → auto-download with progress, retry 3×
- [ ] GPU OOM → auto fallback to CPU, retry once

---

## 10. Migration Roadmap

| Phase | Scope | Target |
|-------|-------|--------|
| **P0** | Repo skeleton, CI, config, schemas, health endpoint | Week 1 |
| **P1** | BS-RoFormer + RMVPE pipeline, /analyze contract, golden tests | Week 2–3 |
| **P2** | Segmentation + BPM/Key + Quality Gate | Week 3–4 |
| **P3** | Frontend: Piano Roll, Lyrics, Sections, Playback, MIDI export | Week 4–6 |
| **P4** | Launcher (PyInstaller), Windows code-sign, macOS notarize | Week 6–7 |
| **P5** | MusicXML export, Project save/load, Undo/Redo, Accessibility polish | Week 7–8 |
| **P0-A** | Melody research/evaluation: compare vocal multipitch/onset methods; build annotated set and error dashboard; improve expressive-event reconstruction before notation quantization | Next |
| **P0-B** | Score-surface editing contract and implementation: stable entities, selection/hit-testing, drag semantics, double-click CRUD, SSOT commands, undo/redo | After entity contract |
| **P1** | Whisper Vietnamese transcription quality and syllable alignment; keep independent from melody extraction and allow manual correction | Following P0 baseline |

---

## 11. Immediate Action Plan (Next 4 Hours)

1. **Create repo skeleton** (this spec + directory structure)
2. **Add ackend/requirements.txt** with pinned versions:
   `
   fastapi==0.111.0
   uvicorn[standard]==0.30.1
   pydantic==2.8.2
   pydantic-settings==2.4.0
   audio-separator==0.1.3
   torch==2.4.0
   torchaudio==2.4.0
   librosa==0.10.2
   madmom==0.16.1
   dnsmos==1.0.0
   pyyaml==6.0.1
   pytest==8.2.2
   pytest-asyncio==0.23.3
   `
3. **Add rontend/package.json** (React 18, Vite, Tone.js, VexFlow, Zustand, Axios)
4. **Write ackend/schemas.py** (SSOT models)
5. **Write ackend/main.py** (FastAPI + /health + stub /analyze)
6. **Write ackend/config.yaml** (device, model paths, thresholds)
7. **Run pytest backend/tests/test_schemas.py -v** → green
8. **Run 
pm run dev in frontend** → Vite loads

---

## 12. Prerequisites Table

| Tool | Version | Install |
|------|---------|---------|
| Python | 3.10–3.11 | winget install Python.Python.3.11 / rew install python@3.11 |
| Node.js | 20 LTS | winget install OpenJS.NodeJS.LTS / rew install node@20 |
| Git | 2.45+ | winget install Git.Git / rew install git |
| FFmpeg | 7.0 | winget install Gyan.FFmpeg / rew install ffmpeg |
| CUDA Toolkit | 11.8 (if NVIDIA) | NVIDIA dev site |
| PyInstaller | 6.8 | pip install pyinstaller |
| signtool | Windows SDK | Windows SDK install |

---

## 13. Commands Reference

`ash
# Backend
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
pytest -v
uvicorn main:app --reload --port 8765

# Frontend
cd frontend
npm ci
npm run dev        # http://localhost:5173
npm run build      # dist/

# Launcher
cd launcher
pip install -r requirements.txt
python launcher.py          # dev
pyinstaller build.spec      # dist/ScoreLocal.exe

# Docker (optional)
docker compose -f docker/docker-compose.yml up --build

# Full stack test
# 1. Start backend
# 2. Start frontend
# 3. Open launcher → drop folder → verify JSON → verify UI
`

---

## 14. Risk Register

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| BS-RoFormer ONNX export fails | Medium | High | Keep PyTorch fallback, test ONNX early |
| RMVPE model license (non-commercial) | Low | High | Verify license, swap to crepe-tiny if needed |
| Windows GPU detection flaky | Medium | Medium | Explicit 	orch.cuda.is_available() + 	orch.backends.mps.is_available() |
| Large audio (>30 min) OOM | Medium | Medium | Chunked processing, streaming JSON response |
| Frontend bundle > 2 MB | Low | Medium | Code-split, lazy-load VexFlow |
| Antivirus blocks launcher | Medium | Low | Code-sign, submit to MS Defender portal |

---

## 15. Definition of Done (per story)

- [ ] Code compiles / type-checks (mypy --strict backend/, 	sc --noEmit frontend/)
- [ ] Unit tests pass (pytest -x, 
pm test)
- [ ] Contract test passes (schema validation against golden files)
- [ ] Manual QA on Windows 10/11 + macOS 14+ (Apple Silicon + Intel)
- [ ] Documentation updated (README, API docs via /openapi.json)
- [ ] No TODO/FIXME in merged code
- [ ] Performance budget met (analysis < 60 s GPU, bundle < 2 MB gzipped)

---

*Generated for ScoreLocal V5.2 — Single Source of Truth for all implementation decisions.*

---

## V5.4 Addendum (2026-11-12, cycle-smartscore-v54-2026-11-12)

One vocal stem + pasted lyrics → editable score like Songscription (ref: 4 screenshots, Acoustic [0m00s-4m43s], ANHTUtran, G major, ♩=91→79).

| Feature | Status (V5.4) | Notes |
|---------|---------------|-------|
| Vocal-stem input (`/api/analyze/stem` primary, no separation) | ✅ Done | `/api/analyze` kept as fallback for mixes (R1) |
| Lyrics match per note | ✅ Done (DRAFT) | Sequential 1:1 in time order; melisma only via explicit `_`; excess syllables reported, never dropped (R2). NO forced-aligner ML (no MMS/SOFA) — draft needs hand review |
| Special-char handling (NFC, hyphen/elision/extend, markers, emoji dropped+logged, XML escape, display+align forms) | ✅ Done | `lyric_normalize.py` (R3); frontend renders with `textContent` |
| CRUD + drag-to-fix + double-click edit everything on preview | ✅ Done | Title/subtitle/credits, tempo per segment, key + transpose by semitone, chords, lyric syllables (editor popup + shortcuts Space/-/_/Alt+Space/Alt+-/Ctrl+V/Enter/Esc), notes (drag time + pitch), dynamics; Inspector kept as secondary channel (R4) |
| Paged score view | ✅ Done | 3/5/8 systems per page, page + measure-range labels, zoom 50–150%, view-all toggle; per-system x layout (R5) |
| Export PDF (print CSS @page A4) + MusicXML + MIDI | ✅ Done | Server `POST /api/export/musicxml` (syllabic/elision/extend, fifths from key) + `POST /api/export/midi` (SMF Type 1, lyric meta 0x05); client MusicXML fallback upgraded the same way (R6) |
| SSOT | ✅ Done | `schemas.py` v2: `LyricSyllable`, `ChordSymbol`, `DynamicMark`, `ProjectMeta.subtitle/lyricist/chords/dynamics`; all views + exports project from one `AnalysisResponse` (R7) |
| MusicXML Export | ✅ Done | Was ❌ Missing in §6 |
| MIDI Export | ✅ Done | Was 🟡 Partial (missing meta); now includes lyric meta |
| Project Save/Load | ❌ Still missing | IndexedDB autosave exists (V5.3); no file save/load UI in V5.4 scope |
| Undo/Redo | ✅ Present (Ctrl+Z/Y + buttons) | Was ❌ Missing in §6; drag operations now push proper pre-drag snapshots |

**Known gaps (open, for QC/next round):** `/api/analyze` + `/api/analyze/stem` need RMVPE/BS-RoFormer — honestly 503 on this VM (no models); no vocal stem + lyric fixture from Danny yet (synth/MIDI fixtures only); lyrics overlap when notes are dense; mobile 390px overflows (workspace min 640px, pre-existing); Impeccable exit 2 with 59 findings, all pre-existing V5.3 debt (undersized 9–10.5px text, muted-text contrast) — V5.4 added 0 new findings.
