# ScoreLocal V5.4 — Active product specification and plan

**Updated:** 2026-11-16. This is the active product plan for the local score editor. The folder name `ScoreLocal_V5_2_macOS` is historical. The previous V5.2 blueprint has been removed from this active document; repository history retains prior revisions.

## 1. Product priorities

1. **P0 — Vocal stem to professional melody score.** Recover sung pitches, attacks, timing and durations, including melisma, slides, vibrato and repeated-note articulation. Preserve source performance timing and expose confidence/uncertain spans. Treat frame-level F0 as evidence, not finished notation.
2. **P0 — Fully editable score preview.** Every visible score item must be selectable and editable directly or through an inspector. Support drag reposition/resize, double-click create/edit, delete, undo/redo, persistence and consistent playback/exports.
3. **P1 — Lyrics.** Recognize lyrics with Whisper and align syllables as an independently editable layer. Transcript/count mismatches remain visible and must not fabricate or remove melody events.

Success is measured with annotated real vocal stems and musician review. Synthetic tones alone do not establish melody accuracy.

## 2. Verified project baseline

The local app reports V5.4.0 in `server.py` and `schemas.py`. The editor is a single-page SVG score UI with a FastAPI backend, sample-based project data, BS-RoFormer vocal separation, RMVPE pitch extraction, heuristic note segmentation, and MIDI/MusicXML export.

SheetSage2 and Whisper have separate response adapters and editor result handlers. A new **Transcribe lyrics · Whisper** action overlays Whisper lyric tokens on the current stem score while preserving its note events. The 2026-11-14 real-audio API run returned Vietnamese text and 569 timestamped segments over 538.2 seconds in 115 seconds on this CPU environment, with no word-level timestamps. In the real Edge flow, the button produced 569 tokens, marked 504 aligned and 65 for review, retained all 649 score notes, and showed local save completion at revision #2. Manual visual review found the Vietnamese transcript badly garbled, so automatic lyric quality failed review; persistence of that specific Whisper overlay remains unverified. A separate run pasted the source lyrics into the editor, aligned them over the same note draft, saved revision #3, and restored the audio, 649 notes and source lyrics after reload. Token times are estimated within Whisper segments before nearest-onset matching. The combined endpoint sends the same uploaded audio to both models and does not separate vocals first.

Recorded real-audio baseline: `Bông Hoa Mới Acapella.wav` (9:03.069, 48 kHz stereo) produced 649 RMVPE stem note events at a detected 117.5 BPM; 55 notes were low confidence. This is a working draft only. It is not a precision/recall result, and the reported BPM confidence is not calibrated against ground truth.

The SheetSage2 endpoint was exercised on the first 20 seconds of this stem after fixing its event-start grammar. It completed in 189.81 seconds on CPU and returned HTTP 200, but produced **0 melody notes, 19 chord changes, 0 beats and no key changes**, with warnings for token-limit coverage, an empty event and unavailable ABC. The adapter retains such partial results and marks them for review. This is evidence that the route runs, but it fails the P0 melody requirement. Headless Edge via DevTools verified the new input selector is visible and that STEM mode disables Whisper/combined engine choices; the warning result path was not exercised in the browser.

| Area | Existing capability | P0 gap |
|---|---|---|
| Melody | Pre-separated stem → RMVPE → sample-timed note draft with pitch and confidence; real 9:03 stem produced 649 notes. SheetSage2 stem route is selectable and returns partial events | SheetSage2 produced 0 melody notes in the bounded 20-second run; token coverage hit its limit. RMVPE remains heuristic; no retained pitch/onset track, expressive gesture entity, annotated real-vocal benchmark, or measured professional accuracy; 55 RMVPE notes need review |
| Notation | SVG treble-staff score; MIDI and MusicXML exports | No explicit score-event model for rests, ties/slurs, grace notes, tuplets, voice/staff or notated duration; engraving quality unverified |
| Editor | View/Edit modes; a note was dragged in the real score UI and the edit was undone; playback advanced in Edge; duration handle implemented; input selector is visible in Headless Edge and toggles supported engines | Partial-result warning display, duration persistence/export and full object coverage are not established; portable project-file import/export need acceptance coverage |
| Lyrics | Whisper endpoint/button ran on the real stem (569 tokens, 504 heuristic matches, 65 review items); source lyrics were parsed/aligned onto the 649-note score and restored after reload as revision #3 | Whisper transcript was badly garbled; automatic recognition and musical alignment fail acceptance; heuristic matches need listening review |
| SSOT/export | Sample-based timeline; audio, MIDI and Whisper now refine isolated candidates and promote only after validation plus local save | Parse/edit/export consistency, tempo-map fidelity and full forward/backward coverage still need acceptance review; expressive evidence needs schema/migration/export policy |

This baseline combines a bounded source review, a real Edge UI smoke test, RMVPE and SheetSage2 stem inferences, and a Whisper API inference. It does not establish musical accuracy or release readiness. V5.4 audit artifacts are historical and cover only their stated release scope.

## 3. User flow and failure handling

1. Open a full mix or vocal stem; show which input path is used. Separate vocals only for full mixes.
2. Analyze and render a draft. Show low-confidence or unvoiced spans for review; do not silently omit uncertain vocal regions or present invented notes as confident.
3. Play the source against the score and audition selected evidence/spans.
4. Edit score items in the preview. Each gesture is one undoable change to the canonical project state and updates preview, playback and exports.
5. Save/reopen and export from the latest validated canonical snapshot. Re-analysis produces a separate candidate and must not silently overwrite the current snapshot or user edits.

Invalid audio, missing models, separation/pitch failure and export failure produce actionable errors while retaining the project/audio. Unassigned lyrics remain visible and recoverable.

### 3.1 Refined snapshot / SSOT contract

The session's **canonical project is the latest refined snapshot that passed validation**, not the first output returned by a model or parser. The original audio, MIDI and pasted lyrics stay stored as source inputs. Each processing run works on an isolated candidate; model stages may pass enriched results forward, but intermediate output cannot replace the canonical project.

1. Keep the supplied wording as the lyric source of truth. Parse it into structured sections/words; Whisper contributes timestamp evidence only and cannot replace, shorten or rewrite the supplied words.
2. Parse an uploaded MIDI guide into normalized note events and tempo data. Audio-derived note work requires a user-entered BPM; a model's guessed BPM is not enough to create the session's bar timeline.
3. Align the refined lyric tokens to note events. For a vocal score, every word must have one or two notes, and every vocal note must have one or two words. Instrumental events are identified separately. Missing or extra events, malformed timing/pitch, or invalid lyric links keep the candidate out of the canonical score.
4. Promote only after stage-appropriate validation succeeds **and** the local save succeeds. A lyrics-only promotion is marked `LYRICS_REFINED`; a score with note events and complete two-way lyric/note coverage is marked `SCORE_REFINED`. Record the refinement label, time, parent revision and word/note coverage. If inputs or canonical edits change during a run, discard the stale candidate.
5. Score rendering, playback, seek indicator, PDF/MusicXML/MIDI export and session save all read the same promoted project snapshot. Direct user edits remain canonical commands with undo/redo.

6. The refined project may also store `engravingLayout` (`version: 1`, `barOverrides` keyed by one-based bar number). This is user-authored presentation state within the refined snapshot; it must never rewrite note pitch, sample timing, lyric text/order, or source evidence.

### 3.2 Per-bar layout templates and safe edits

Each bar has two independent layout choices: **A · bar length** and **B · note spread**, each `Auto | X | S | M | L`. Auto uses the bar's note/chord/word content and measured lyric widths. For B, Auto picks the widest gap that fits the current A width target. Overrides persist with the project and are undoable. A changes the minimum width budget of that bar; B changes the minimum spacing between event anchors. The system allocator distributes remaining staff width by content weight and reduces bars per system when the minimum widths cannot fit. The same per-bar anchors map notes, lyrics, playback indicator, seeking, and drag coordinates so changing engraving geometry does not change audio timing. Browser visual verification of the new menu and dense-bar cases is still pending.

Dragging a note is a transaction over stable note IDs. Commit only when changed events remain within the audio duration and no new lyric-flow invariant is broken; otherwise restore the complete pre-drag snapshot and explain why. Lyric movement remains a separate command that preserves word order and note events. A failed move must not silently detach, drop, fabricate, or reorder words/notes. `docs/score-layout-and-flow.drawio` records this flow and the data relations.

Implemented in the current client: raw lyrics are stored separately from the last parsed score wording; audio, MIDI-guide, Whisper and Parse + Align now mutate isolated candidates; failed/stale runs leave the previous score in place; lyrics-only candidates and full score candidates have distinct refinement states. A score candidate requires explicit BPM for audio analysis, structurally valid note events, complete word-to-note and vocal-note-to-word links, and a successful local save. This is a persistence boundary, not evidence of professional transcription accuracy. Raw input files are saved independently so a failed run can be retried.

## 4. Music and notation data contract

Keep performance evidence separate from engraved score events:

| Layer | Required content and rule |
|---|---|
| Performance evidence | Timestamped pitch/voicing/confidence, waveform energy/attack, spectral energy, source region, model/version and provenance. Link evidence spans to stable event IDs; uncertain spans stay explicit. |
| Score events | Stable note/rest IDs, voice, sounding pitch, exact `startSample`/`endSample`, confidence/provenance, written spelling and notated duration/measure position. Exact sample time remains authoritative; notation quantization is a reversible projection. |
| Expressive gestures | Slides/portamento, vibrato, grace/ornament, tie/slur, articulation and re-attack links with source spans. Vibrato alone is not split into rapid notes; a real re-attack may create a repeated-pitch event. |
| Annotations/layout | Lyrics, chords, tempo, dynamics, key/meter/clef, barlines, system/page breaks and title/credits placement resolve to stable semantic or layout entities. Renderer-only glyphs resolve to their owning entity. |

Preserve current V5.4 IDs and sample positions where possible. Version/migrate schemas before replacing the response contract. MIDI/MusicXML must state which gestures are preserved, approximated or omitted.

### 4.1 Cross-modal verification view

The read-only **Cross-modal check** takes the current audio source, refined MIDI note events and canonical lyric-to-note links from the same project revision. It must expose one synchronized **time × pitch × spectral-energy** view: MIDI note rails, RMVPE F0/confidence, semitone-banded STFT energy, RMS waveform energy and supplied lyric words share the same time window. The user can rotate the 3D projection, seek from it and follow audio playback without changing the score.

For each MIDI note, report pitch agreement, voiced coverage, waveform/spectral attack timing and voiced end timing. For each lyric word, preserve the pasted text and show its attached note(s), plus Whisper timing evidence when available. Flag disagreements for review; do not automatically move MIDI events, rewrite supplied lyrics or treat low F0 confidence as proof that a note is absent. Re-run evidence analysis when the canonical note/lyric revision changes. A separate full-mix versus vocal-stem comparison requires both source assets; a single input session must be labelled as the one source actually analyzed.

The cross-modal report is evidence, not SSOT. Score playback, editing and exports continue to read the refined canonical project. A user action is required before promoting any proposed score correction.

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
- The cross-modal view can inspect the whole input by scrolling its 16-second window and align MIDI pitch, RMVPE F0, STFT spectral energy, waveform RMS/attacks and supplied lyrics to the exact same audio time; note pitch/timing disagreements remain reviewable without mutating the score.
- Progress-bar scrubbing and playback share the audio sample timeline with the score playhead; seeking navigates to the corresponding measure/page, including silence, and playback follows the active system when Follow score is enabled.
- Event boundaries follow attacks/reattacks, not every pitch fluctuation. Sustained vibrato remains one note plus evidence unless re-attacked.
- User can review source pitch/ornament evidence and correct pitch, onset, duration, rests, lyrics, annotations and layout in preview without editing JSON/code.
- Every supported operation survives save/reopen and updates playback and applicable exports; stale exports are not presented as current.
- Report pitch error and octave errors, note-event precision/recall, onset/offset/duration error, contour/gesture metrics, coverage and confidence calibration on held-out annotated real vocal stems.
- Musician review separately scores pitch spelling, rhythm readability, ornament notation, lyrics and score consistency. Numeric thresholds are set after annotation and baseline review, not guessed in advance.

## 7. Delivery plan and status

| Step | Deliverable | Status / dependency |
|---|---|---|
| A. Baseline audit | Code-to-requirement audit plus local real-audio, SheetSage2 and Edge UI smoke checks | ◐ In progress; a real Edge browser check with a 60 s synthetic audio track and 100 measures verified manual seek across pages and playback auto-follow across a page boundary with no JS exceptions. Recheck against the full 9:03 score; bounded SheetSage2 run returned 0 melody notes, and partial-result warning display remains unverified |
| B. Product/notation contract | User flow, event/evidence semantics, edit matrix and acceptance rules | Draft in this document; musician review and notation examples remain |
| C. Evaluation data | Provenance-checked vocal-stem manifest and adjudicated event/gesture labels | Protocol drafted in `MELODY_EVAL_PROTOCOL.md`; eligible corpus and labels not done |
| D. Benchmark | Compare RMVPE segmentation and suitable candidates, including SheetSage2 on vocal stems, using frozen held-out recordings | Not done; depends on C |
| E. Melody improvement | Better event reconstruction, retained evidence/uncertainty and readable engraving | Not done; depends on measured D results |
| F. Editor completion | Stable entity/action map; close resize/CRUD/coverage gaps with SSOT commands | ◐ Partial; View/Edit, note drag and undo were observed in Edge; progress-bar seek now maps to score measures and pages, and playback follows the system across pages. Duration handle and visible input-type selection are implemented; full object coverage and real-song seek QA remain open |
| G. Lyrics | Connect Whisper result to editor timeline and editable syllable alignment | ◐ Source-lyrics parse/align/save/reopen passed on the real score; SheetSage2 handler aligns entered lyrics when melody notes exist; Whisper recognition failed review and its overlay restore is unconfirmed. Whisper remains a separate overlay action and nearest-onset matches need listening QA |
| H. Release gate | Regression and independent forward/backward evidence audit | Historical V5.4 checks are not this gate; not done |

For each work item record WHAT, WHERE, WHEN, HOW/evidence and one WHO owner; report Missing, Bottleneck (with owner) and OK. Do not invent ship dates or model thresholds without a corpus and measured runtime/quality baseline.

## 8. Next work item — SheetSage2 melody, Whisper accuracy and full editor coverage

**WHAT:** fix SheetSage2's zero-melody/token-limit behavior on vocal stems; improve Whisper's sung-Vietnamese result; verify Whisper save/reopen; expand score editing coverage. **WHERE:** SheetSage2 generation/pipeline, its ScoreLocal adapter and `index.html`, using the real stem and source lyrics. **WHEN:** next demo gate; no ship date is set. **HOW:** retain inspectable token traces, count pitch/rhythm/timestamp/chord token types, and check whether the time cutoff is missed when no timestamp reaches the requested duration; then compare with RMVPE and source lyrics. Also verify Whisper text/timing and exercise drag, resize, double-click create/edit, delete, undo and export for supported entities. **WHO:** pipeline/FE owner plus independent music/QC reviewer.

**Missing:** SheetSage2 melody notes on the tested stem, accurate Whisper transcript, Whisper-overlay restore, phrase-level timing audit, complete score-object interaction coverage, and musician review. **Bottleneck:** SheetSage2 emitted no melody notes in the bounded run and hit its token limit; sung-Vietnamese recognition is visibly inaccurate; lyric-to-onset matching is heuristic. **OK:** RMVPE source-lyrics draft saved/reopened with 649 notes; Whisper overlay preserved those notes and reported 569 tokens / 504 matched / 65 for review. The patched playhead survived bounded Edge playback, and the earlier post-fix reload showed no DevTools console messages.

After this acceptance, continue with dataset eligibility: verify provenance, create an eligible-recording manifest, then annotate using `MELODY_EVAL_PROTOCOL.md`.

## 9. Evaluation protocol

See [`MELODY_EVAL_PROTOCOL.md`](MELODY_EVAL_PROTOCOL.md). It is a draft protocol, not evidence that recordings are licensed, annotated or scored. Existing `test_realistic_vocal.wav` and `tests/fixtures/acoustic-sample.wav` are unverified fixtures until provenance and labels are checked.
