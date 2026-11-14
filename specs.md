# ScoreLocal V5.4 — Active product specification and plan

**Updated:** 2026-11-13. This is the active product plan for the local score editor. The folder name `ScoreLocal_V5_2_macOS` is historical. The previous V5.2 blueprint has been removed from this active document; repository history retains prior revisions.

## 1. Product priorities

1. **P0 — Vocal stem to professional melody score.** Recover sung pitches, attacks, timing and durations, including melisma, slides, vibrato and repeated-note articulation. Preserve source performance timing and expose confidence/uncertain spans. Treat frame-level F0 as evidence, not finished notation.
2. **P0 — Fully editable score preview.** Every visible score item must be selectable and editable directly or through an inspector. Support drag reposition/resize, double-click create/edit, delete, undo/redo, persistence and consistent playback/exports.
3. **P1 — Lyrics.** Recognize lyrics with Whisper and align syllables as an independently editable layer. Transcript/count mismatches remain visible and must not fabricate or remove melody events.

Success is measured with annotated real vocal stems and musician review. Synthetic tones alone do not establish melody accuracy.

## 2. Verified project baseline

The local app reports V5.4.0 in `server.py` and `schemas.py`. The editor is a single-page SVG score UI with a FastAPI backend, sample-based project data, BS-RoFormer vocal separation, RMVPE pitch extraction, heuristic note segmentation, and MIDI/MusicXML export.

The current worktree also contains SheetSage2 and Whisper adapters, response models, dependencies, and `/api/analyze/sheetsage2`, `/api/analyze/whisper`, and `/api/analyze/combined` endpoints. They return separate response shapes. Source inspection shows no connection from those responses into the SVG editor's `AnalysisResponse` project state. The combined endpoint sends the same uploaded audio to both models and does not separate vocals first. These endpoints have not been validated in this review and are not evidence of professional vocal-stem transcription.

| Area | Existing capability | P0 gap |
|---|---|---|
| Melody | Full mix or pre-separated stem → BS-RoFormer/RMVPE → sample-timed notes with MIDI pitch, cents and confidence | Heuristic segmentation; no retained pitch/onset track, expressive gesture entity, annotated real-vocal benchmark, or measured professional accuracy |
| Notation | SVG treble-staff score; MIDI and MusicXML exports | No explicit score-event model for rests, ties/slurs, grace notes, tuplets, voice/staff or notated duration; engraving quality unverified |
| Editor | Note pitch/time editing, split/merge/add/delete; lyric editing/drag; chord/dynamic/tempo and metadata editing; undo/redo; IndexedDB autosave/reopen-last | Full object coverage is not established; note-duration resize and portable project-file import/export are not established |
| Lyrics | `LyricSyllable` links text to notes and represents extension/review flags; mismatch warnings exist | Current alignment is draft/time-based; Whisper route and combined result are not connected to score preview; Vietnamese quality/alignment unmeasured |
| SSOT/export | Sample-based note timeline and shared `AnalysisResponse`; server-side MIDI/MusicXML export | Parallel model responses need conversion into editor SSOT; expressive evidence needs schema/migration/export policy |

This baseline is a source review, not a test or inference result. V5.4 audit artifacts are historical and cover only their stated release scope.

## 3. User flow and failure handling

1. Open a full mix or vocal stem; show which input path is used. Separate vocals only for full mixes.
2. Analyze and render a draft. Show low-confidence or unvoiced spans for review; do not silently omit uncertain vocal regions or present invented notes as confident.
3. Play the source against the score and audition selected evidence/spans.
4. Edit score items in the preview. Each gesture is one undoable change to the canonical project state and updates preview, playback and exports.
5. Save/reopen and export. Re-analysis must not silently overwrite user edits; show a conflict choice to keep the edit, use the new result, or inspect.

Invalid audio, missing models, separation/pitch failure and export failure produce actionable errors while retaining the project/audio. Unassigned lyrics remain visible and recoverable.

## 4. Music and notation data contract

Keep performance evidence separate from engraved score events:

| Layer | Required content and rule |
|---|---|
| Performance evidence | Timestamped pitch/voicing/confidence and onset evidence, source region, model/version and provenance. Link evidence spans to stable event IDs; uncertain spans stay explicit. |
| Score events | Stable note/rest IDs, voice, sounding pitch, exact `startSample`/`endSample`, confidence/provenance, written spelling and notated duration/measure position. Exact sample time remains authoritative; notation quantization is a reversible projection. |
| Expressive gestures | Slides/portamento, vibrato, grace/ornament, tie/slur, articulation and re-attack links with source spans. Vibrato alone is not split into rapid notes; a real re-attack may create a repeated-pitch event. |
| Annotations/layout | Lyrics, chords, tempo, dynamics, key/meter/clef, barlines, system/page breaks and title/credits placement resolve to stable semantic or layout entities. Renderer-only glyphs resolve to their owning entity. |

Preserve current V5.4 IDs and sample positions where possible. Version/migrate schemas before replacing the response contract. MIDI/MusicXML must state which gestures are preserved, approximated or omitted.

## 5. Score preview interaction contract

“Everything editable” means every visible item resolves to an editable semantic/layout object; raw SVG paths and staff-rule strokes need not become separate musical records. Every edit also has a keyboard or inspector path.

| Object | Drag / select | Double-click | Create / delete |
|---|---|---|---|
| Note | Vertical: pitch; horizontal: onset; edge handle: duration | Edit pitch spelling, timing, voice, articulation, ornament and evidence | Palette creates; explicit split/merge/duplicate; Delete is undoable |
| Rest | Move onset; resize duration | Edit duration/voice | Palette creates; Delete is undoable |
| Tie, slur, beam, tuplet, articulation, ornament | Select group; move meaningful endpoints | Edit type/anchors/display | Palette creates; Delete selected annotation |
| Lyric syllable/extension | Move to another note or placement; collision swaps or reports | Edit text, syllabic state, melisma and note link | Insert/delete without silently losing source text |
| Chord, dynamic, tempo | Move in time and valid staff placement | Edit symbol/value/scope | Palette creates; Delete selected item |
| Clef, key, meter, barline | Move to valid boundary with coherent measure updates | Edit value/effective range | Palette creates; invalid destructive changes are explained |
| Title/credits/page/system layout | Move in layout mode | Edit content/layout properties | Create/reset through layout controls |
| Staff/glyph geometry | Hit-testing selects owning note/group/staff | Open owner inspector/format controls | Change semantic owner; renderer regenerates geometry |

Double-clicking an existing object edits it; double-clicking an empty valid position creates the selected palette object. Delete is available from keyboard and an explicit action. Canceled edits do not mutate state. Prevent a drag from triggering double-click creation. All commands use stable IDs and update SSOT, playback, exports, persistence and undo/redo together.

## 6. P0 acceptance criteria

- Every audible vocal phrase maps to score events or a visibly flagged uncertain/unvoiced span; no unexplained omission.
- Event boundaries follow attacks/reattacks, not every pitch fluctuation. Sustained vibrato remains one note plus evidence unless re-attacked.
- User can review source pitch/ornament evidence and correct pitch, onset, duration, rests, lyrics, annotations and layout in preview without editing JSON/code.
- Every supported operation survives save/reopen and updates playback and applicable exports; stale exports are not presented as current.
- Report pitch error and octave errors, note-event precision/recall, onset/offset/duration error, contour/gesture metrics, coverage and confidence calibration on held-out annotated real vocal stems.
- Musician review separately scores pitch spelling, rhythm readability, ornament notation, lyrics and score consistency. Numeric thresholds are set after annotation and baseline review, not guessed in advance.

## 7. Delivery plan and status

| Step | Deliverable | Status / dependency |
|---|---|---|
| A. Baseline audit | Code-to-requirement audit of V5.4 pipeline, schemas, renderer, edits and QA artifacts | Initial audit drafted; per-SVG-object coverage remains open |
| B. Product/notation contract | User flow, event/evidence semantics, edit matrix and acceptance rules | Draft in this document; musician review and notation examples remain |
| C. Evaluation data | Provenance-checked vocal-stem manifest and adjudicated event/gesture labels | Protocol drafted in `MELODY_EVAL_PROTOCOL.md`; eligible corpus and labels not done |
| D. Benchmark | Compare RMVPE segmentation and suitable candidates, including SheetSage2 on vocal stems, using frozen held-out recordings | Not done; depends on C |
| E. Melody improvement | Better event reconstruction, retained evidence/uncertainty and readable engraving | Not done; depends on measured D results |
| F. Editor completion | Stable entity/action map; close resize/CRUD/coverage gaps with SSOT commands | Existing editor is partial against this contract; full P0 not done |
| G. Lyrics | Connect Whisper result to editor timeline and editable syllable alignment | API prototype exists; inference quality and UI integration are unverified; after E/F contracts |
| H. Release gate | Regression and independent forward/backward evidence audit | Historical V5.4 checks are not this gate; not done |

For each work item record WHAT, WHERE, WHEN, HOW/evidence and one WHO owner; report Missing, Bottleneck (with owner) and OK. Do not invent ship dates or model thresholds without a corpus and measured runtime/quality baseline.

## 8. Next work item — dataset eligibility

**WHAT:** verify provenance and create the first eligible-recording manifest. **WHERE:** project-local evaluation data area, created only for sources with confirmed use/retention rights. **HOW:** review provenance, source type and license/consent; hash eligible files; then annotate with `MELODY_EVAL_PROTOCOL.md`. **WHO:** Data owner with BA/Architect and musician review.

**Missing:** verified rights, gold annotations, musician-approved ornament examples and per-object editor coverage map. **Bottleneck:** no eligible annotated vocal-stem corpus is verified, so model comparisons and numeric thresholds cannot be grounded. **OK:** current architecture, P0 contract and annotation protocol are documented.

## 9. Evaluation protocol

See [`MELODY_EVAL_PROTOCOL.md`](MELODY_EVAL_PROTOCOL.md). It is a draft protocol, not evidence that recordings are licensed, annotated or scored. Existing `test_realistic_vocal.wav` and `tests/fixtures/acoustic-sample.wav` are unverified fixtures until provenance and labels are checked.

---

## V5.5.1 — models vendored in-repo (2026-11-13)

Upstream `master` (`f972d3f`, "Add all model files via Git LFS") brings the
checkpoints into the repo. Facts that matter for the one-file-one-session demo:

| Artifact | Path | Size | Note |
|---|---|---|---|
| Sheet Sage 2 | `models/sheetsage2/model.safetensors` + `config.json` | 229 MB | LFS; CC BY-NC 4.0 → non-commercial only |
| Whisper small (vi lyrics) | `models/whisper/` | 563 MB | LFS; base `openai/whisper-small`, fine-tuned trên ~550 h |
| BS-RoFormer separator | `models/separator/model_bs_roformer_ep_317_sdr_12.9755.ckpt` | LFS | only needed for full mixes |

Consequences, written down so nobody re-derives them:

- A clone **must** run `git lfs pull`; without it the `.safetensors` files are
  130-byte pointer text and both engines fail at load with a confusing error.
- `/api/capabilities` and `check_engine.py` now also look in `models/` before
  the Hugging Face cache, so a local checkout needs no download step.
- Python deps are still required (`torch`, `transformers`, `openmirlab
  sheetsage-infer`). Checkpoints alone do not make the engines runnable.

## V5.5 Addendum (2026-11-13, cycle-smartscore-v55)

Requirement from Danny: **mỗi 1 file = 1 session** (mỗi restart = 1 audio + 1
sheet editable) → melody must actually be correct, and **Sheet Sage 2 +
whisper-small-vietnamese-lyrics** must be in the pipeline so a demo exists.

| Feature | Status (V5.5) | Evidence |
|---|---|---|
| Per-file session contract (`POST /api/session/analyze`, `session_id` = hash of the audio) | ✅ Done | `TestSession`, `TestSessionApi`; same file → same session id |
| Melody reconstruction (segments → ornaments → repeats → rests → quantise) | ✅ Done | `melody_engine.py`, 15 tests, `benchmark_melody.py` |
| Repeated-note re-articulation (RMS dip + onset, not pitch) | ✅ Done | `TestRepeatedNote` (F1 1.0 on the annotated phrase) |
| Portamento as one `slide` event with from/to | ✅ Done | `TestSlides`, slide recall 1.0 |
| Vibrato measured (`vibratoCents`, `vibratoRate`), not split into notes | ✅ Done | `TestVibrato` — 34 cents @ ~5.9 Hz on fixture |
| Rests / breaths as editable entities, never consuming a syllable | ✅ Done | `TestRestsAndLyrics` |
| Evidence tiers + reason per note, raw timing kept beside quantised | ✅ Done | `test_notes_carry_tier_and_reason`, `test_raw_timing_is_preserved_...` |
| Pitch backends: YIN (always) → pYIN → RMVPE → Sheet Sage 2, degrade with reason | ✅ Done | `TestBackendResolution`, `/api/capabilities` |
| Sheet Sage 2 in pipeline: chords, structure, key/tempo, ABC lyrics, melody cross-check | 🟡 Adapter done, model not installed on the VM | `TestSheetSageAdapter`, `TestAbcLyrics`; run `setup_optional_models.py --sheetsage` |
| Whisper Vietnamese lyric transcription + time-based monotonic alignment (melisma, unassigned never dropped) | 🟡 Code done, checkpoint not cached on the VM | `TestLyricAlignment`; run `setup_optional_models.py --whisper` |
| Editable V5.5 objects on the score (rests, section labels, tier/lyric fields) + Evidence panel + engine selector (Auto/SheetSage2/Whisper/Combined) | ✅ Done | `tests/fe-v55.mjs` 42/42 |
| Exports carry rests + lyric verses + slide marks | ✅ Done | `TestExports` (MusicXML v3, MIDI SMF-1) |
| **Annotated real-vocal benchmark set (specs §9.4 WP1)** | ☐ Not done | Only a synthesised fixture with known truth exists; no licensed vocal set has been annotated |
| Sheet Sage 2 / Whisper executed on real audio | ☐ Not done | VM has no torch / no cached checkpoints |
| Multi-verse lyrics builder (verse 2 across the whole score) | 🟡 Field + editor exist, no bulk UI |
| F-20 project save/load to file, 58 typography/contrast findings | ☐ Out of scope this cycle (waiver F-15 still active) |
| **V5.5 audit** — một ngữ nghĩa cho "nốt" (rest ≠ nốt hát) | Ô nghỉ là entity riêng: không vào MIDI, không vào piano roll/synth, không tính `note_count`; vẫn vẽ trên khuông | `TestAuditMismatches::test_rest_never_becomes_a_midi_note`, `AUDIT-FE-2a/2c` |
| **V5.5 audit** — từ chưa gán nốt là entity | Mọi syllable trả về đều có `id` + `unassigned`; không chỉ là chuỗi trong `unassigned_syllables` | `test_unassigned_syllables_are_entities_not_just_text` |
| **V5.5 audit** — một binder lời duy nhất | Cả `/api/session/analyze` và đường cũ đều bind từ `response.syllables`; không map theo index đè lên | `AUDIT-FE-1`, `AUDIT-FE-1b` |
| **V5.5 audit** — export client = export server | Cùng meter, tempo map, trường độ thật, rest, verse 1+2 | `AUDIT-FE-5a…5e` |
| **V5.5 audit** — số hiệu phiên bản một nguồn | `5.5.0` ở `/api/health`, `/api/capabilities`, `<title>` | `test_capabilities_declares_decoder_formats` |

Measured on `tests/fixtures/vocal-phrase-v55.wav` (YIN): note P/R/F1 = 1.00,
onset MAE 16 ms, contour 100 %, slide recall 1.0, vibrato 34 cents @ 5.9 Hz,
1 rest. Full write-up, including what these numbers do **not** prove:
`V55-REPORT.md`.
