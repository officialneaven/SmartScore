# Bar-Focused Refinement Plan

## User-facing plan: make bars the unit of review

The reference is a DAW-style arrangement view: one horizontal ruler for the entire song, vocal activity visible against bar numbers, and the selected bar inspectable without losing its relationship to the full arrangement. The purpose is to locate the first bad bar and correct that local region before lyrics or notation are redistributed downstream.

### What the user should see

1. **Whole-song bar overview:** a ruler with the observed count and the supplied expected count (currently `111 observed · 117 expected`), plus compact vocal waveform/activity and section markers. Clicking a bar selects it; playback follows the ruler.
2. **Selected-bar evidence:** one shared bar/beat axis for vocal waveform and silence, vocal spectral/F0 evidence, canonical MIDI attacks and durations, supplied lyric words, and chord changes. Previous/next bar context stays visible for transitions.
3. **A direct MIDI-vs-spectrum comparison:** MIDI pitches are drawn as the reference map; voiced spectral/F0 tracks are overlaid as evidence with confidence. The UI marks pitch, onset, duration, and word-link disagreements by bar. Spectral energy alone must not be converted into invented MIDI notes.
4. **Bar-local repair:** a review action is anchored to stable event IDs and the affected bar. The user can relink/reorder lyric words or review a MIDI event while preserving the supplied wording, MIDI provenance, and unaffected bars. Nothing silently shifts every later bar.
5. **Refined score output:** after review, notes, lyrics, chords, engraving, playback-follow, preview, and PDF all read the same refined flows and grid.

### Delivery order and gates

| Step | Work | Gate before moving on |
|---|---|---|
| 0. Freeze references | Identify the canonical MIDI, denoised vocal, supplied lyric text/line breaks, chord references, audio offset, tempo, and meter for the session | Each input has a source and revision; lyric spelling/order is unchanged |
| 1. Reconcile the bar grid | Compare MIDI ticks/tempo events, score endpoint, section plan, vocal offset, and the user's expected 117 bars; find the first divergence | Explain the 111-vs-117 difference and whether the MIDI is incomplete; do not pad empty bars or stretch time |
| 2. Build per-bar evidence | Index waveform activity/silence, spectral frames/F0, MIDI events, lyric targets, and chord events against stable bar boundaries | All lanes use the same score-time coordinates; audio offset is applied once; loading/failed evidence is explicit |
| 3. Surface local disagreements | Compare MIDI pitch/onset/duration to vocal evidence and compare every word target to its linked note interval and bar | A word link is only “aligned” when its time/bar agrees; mismatches appear on the bar that owns each side |
| 4. Correct the word/note flow | Preserve all supplied words and order; allow explicit break, merge, swap, and note-link edits; only share notes for supported melisma/belt cases | No unexplained orphan words/notes and no non-adjacent flow jumps; every edit is undoable and local |
| 5. Engrave from bars | Choose each bar's X/S/M/L width and note-spread template from the widest lyric/chord/notation requirement, then compact the rest consistently | No collisions; bar order, musical timing, and note durations are unchanged by visual spacing |
| 6. Verify the result | Reopen the session and inspect dense, silent, transition, and ending bars; compare playback-follow, A4 preview, and PDF | All consumers show the same refined output; the 117 reference is either reconciled or visibly unresolved with provenance |

### Key design decision

The bar grid is the shared address system, not a source of new musical content. MIDI establishes the initial note/pitch map and beat structure; waveform and spectral/F0 evidence verify vocal activity, likely attacks, and pitch agreement; supplied lyrics establish exact words and order; chord symbols establish harmonic references. The system may propose a local correction, but a proposal must show its evidence and must not mutate canonical events until reviewed. Any visual compression of confirmed vocal silence is a display transform only: audio keeps playing and the underlying score-time/bar mapping remains recoverable.

### Current known blockers for the first session

- The saved session reports 111 observed bars against the user's 117-bar reference; source MIDI events reach about bar 110 and the score endpoint about bar 111. The 117 count is a reference to reconcile, not permission to synthesize six bars.
- Bars 87–93 currently contain 36 lyric targets but no MIDI notes or detected vocal F0. Some words link to notes in other bars, so the global “all words linked” count is misleading. First establish where the word flow diverges and inspect the adjacent active bars before moving anything.
- The Bar Focus renderer previously positioned lyric chips by linked-note time even when their target belonged to another bar. The current working-tree change now renders a word at its target bar, marks cross-bar links amber, and reports target-bar link coverage separately. The current session audit reads `441/559` links in the target bar and `118` cross-bar links; those are review findings, not authorization for bulk relinking.
- Bar ruler word counts now follow lyric target ownership first and use linked-note ownership only when a target is absent. This prevents one word from inflating the count in both its target bar and its stale linked-note bar.

## Goal

Use one authoritative bar-and-beat grid for the whole song. Place MIDI events, vocal activity, spectral evidence, lyrics, and chord events on that grid so lyric rearrangement is constrained by actual musical bars instead of a loose whole-song sequence.

The rendered score must come from the refined output. Source lyrics remain the wording authority; reference MIDI remains the pitch and note-duration authority unless explicit cross-modal evidence justifies a reviewable correction.

## Findings to reconcile before changing the score

- The reprocessed Bông Hoa Mới session currently has a 314.469-second score timeline, 84 BPM, 4/4, 552 MIDI notes, and 559 supplied words. The current duration-based measure builder therefore produces about 111 measures, including a partial final measure.
- The user expects 117 bars; the supplied Suno ruler image shows tick labels through bar 113. Treat 117 as the expected count to reconcile against the MIDI tempo/time-signature events, pickup and ending bars, audio offset, and exact arrangement endpoint. Do not silently force any count.
- In the supplied Suno screenshot, the transport reads `05:20.000 · 113.1.1` at 84 BPM and 4/4. This confirms the arrangement is indexed through bar 113, but `113.1.1` is a play position and does not prove the song ends at 113 or 117. Keep the stated 117 as an expected reference until the actual arrangement endpoint is reconciled.
- The session has 228.6 seconds of leading audio offset. Audio time and score time must stay distinct: `audioTime = scoreTime + scoreAudioOffset`.
- The prior session contains 451 Whisper timing anchors for the exact same lyrics. A read-only waveform-envelope comparison between its MP3 and the reprocessed WAV segment gave 0.9951 correlation and a 0.28-second source shift. This is useful timing evidence, but it must retain provenance and remain a candidate until the per-bar evidence view confirms it.
- The 117-bar reference is now saved in the reprocessed project as `expectedBarCount=117` with `expectedBarCountSource=USER_REFERENCE` (revision 4). Reloading the session preserves the value, and Bar Focus displays `111 observed · 117 expected` without creating six synthetic bars.
- The live map shows bars 87–93 carry 36 lyric targets but zero MIDI notes and zero detected vocal-F0 frames. Bar 86 has 2 MIDI notes and 11 F0 frames; bar 94 has 5 notes and 16 F0 frames. This is a silent-region/word-target mismatch, not proof that 36 notes should be generated.
- The aggregate `559/559 lyrics linked to notes` metric is too weak to certify alignment: “mình” is targeted in bar 87 but links to a bar-85 MIDI note; “xu” is targeted in bar 87 but links to a bar-66 note. Bar Focus must compare both the existence and the time/bar of every note link.

The **117-bar value is an expected arrangement reference**, not yet the count produced by the stored MIDI. The UI now exposes the disagreement directly. The next implementation gate is to identify its source (missing/extra MIDI time, an unrepresented pickup or ending, tempo/meter interpretation, or a mismatched source range), and to inspect the separate bars 87–93 note gap against vocal evidence. It must not stretch 110/111 bars to 117 or silently shift the later lyrics.

## Why bar focus is the correction point

The current score renderer lays out notes from a global duration grid and then distributes words over the note flow. When one region has a bad onset, omitted event, leading-silence offset, or an incorrect section length, the global flow can keep assigning later words to later notes and hide where the drift began. A bar-focused view makes that first divergence local and inspectable: the user can compare the same numbered bar's beat grid, vocal activity, spectral/F0, MIDI attacks, and lyric/chord ownership before any downstream bar is rearranged.

The bar ruler is the navigation and alignment spine. The waveform and spectrum are evidence lanes; they do not independently define the musical bar grid. MIDI supplies the initial beat/pitch map, while explicit meter/tempo and reviewed arrangement boundaries resolve the count. Vocal waveform/spectral evidence can show that a MIDI event is missing, shifted, unvoiced, or pitch-inconsistent, but must not fabricate a canonical MIDI note or move every later bar to hide the mismatch.

## Task contract and user flow

**User outcome:** Open a vocal session and see a whole-song bar ruler immediately. Select any bar and compare vocal waveform activity, spectral pitch evidence, MIDI notes, supplied lyrics, and chords on one shared bar/beat axis. Review a local disagreement without silently rearranging later bars or losing the user’s words.

**Primary flow:**

1. Load the refined MIDI, vocal stem, supplied lyric flow, and chord references.
2. Build the canonical score-time grid from MIDI tempo events and meter. Keep audio time and the session’s leading vocal offset separate.
3. Show a whole-song bar overview immediately, then render MIDI/lyrics/chords for the focused bar; load vocal RMS, spectral bands, and F0 asynchronously for the selected range. The overview and focus share one bar-ID/time mapping, like a DAW arrangement ruler with a detailed selected region.
4. Select a bar by ruler, playback, or a review finding. Display that bar’s four beat positions for 4/4, including partial/pickup status and boundary provenance.
5. Compare evidence and list disagreements in the bar that owns them. A disagreement creates a review candidate; it does not automatically mutate canonical MIDI or move later words.
6. After an explicit review/refinement, regenerate the score from refined note, lyric, chord, and grid flows. Preview, playback, and PDF consume that same refined output.

**Data authority:** MIDI provides note identity, pitch, and duration; user lyrics provide exact wording and sequence; inline chord markers provide harmonic references. Vocal RMS/spectral/F0 can verify activity, attacks, and pitch, but do not by themselves define bar boundaries or silently replace MIDI. An audio offset is applied once at the score/audio conversion boundary.

## SSOT contract and service boundaries

The live session database is the durable authority. `project.json` is a portable snapshot for copying/recovery, not a second editable truth. Every saved project has a source revision; its versioned `refinedOutput` is rebuilt from that revision and includes ordered note/lyric/chord flows, the shared bar grid, notation fragments, provenance, and validation findings. The supplied MIDI and lyrics remain high-trust inputs with their original event IDs/wording; refinement records a reviewed result without silently rewriting those inputs.

The intended write path is: capture an explicit user edit → send a typed command with stable IDs and the expected source revision → validate and normalize on the backend → build `refinedOutput` → commit the project and projection atomically in SQLite → return the committed revision and read model. Session load, score preview, playback mapping, and exporters must consume that same committed projection. If a command is stale or invalid, the server returns a conflict/finding; the UI must not invent a replacement value or quietly apply a partial edit.

Current implementation status: `refined_output.py` builds the versioned backend projection; `session_store.py` strips note presentation caches and commits that projection with the project snapshot; session reads migrate old snapshots once; the score view binds its ordered event flows and bar grid from the projection when revisions match. This is a migration slice, not yet the finished command-only architecture: several edit handlers still mutate a browser-side project and save the whole snapshot, and the browser retains a compatibility layout fallback for stale/offline state. Those paths must be replaced before claiming that FE only captures/renders and that every displayed frame is guaranteed to be server-refined.

Latest render audit (2026-11-16, Cứ Mãi Thế Thôi): the vocal WAV has about 11.4 seconds of digital-zero tail. The audio asset keeps its full 284.422-second duration, while the backend refined score grid now ends at the full bar containing the last linked event (255.0 score seconds at 80 BPM/4/4). This removes three unsupported empty bars without changing note IDs, pitches, samples, lyric wording/order, or audio playback duration. The UI reads that endpoint from `refinedOutput.timeline`; it no longer independently derives the score endpoint for a current projection. Internal silence remains on the shared time map and is handled by the existing display mapping, not by moving source events.

Revision rule: any source edit invalidates the old projection immediately. The UI may show a pending state while the backend rebuilds it, but must not label stale data as refined. A successful response replaces the entire read model; it must not merge fragments from different revisions. Preview, PDF, MIDI/MusicXML export, score-follow, and bar-focus must all report or consume one matching `sourceProjectRevision`.

Recovery rule: on folder import, validate the SQLite snapshot against the portable project snapshot and input hashes before accepting either. Do not overwrite a newer database revision with an older mirror. If they disagree, preserve both copies and surface which revision/hash won and why; only an explicit recovery choice may replace the live authority.

**Known count conflict:** For this Bông Hoa Mới arrangement, 117 is the user-provided expected count. The currently loaded score/MIDI grid derives 111 bars, while the source MIDI events cover 110 full bars and the stored lyric section plan covers 109. The first acceptance gate is to reconcile those counts and identify the first divergent bar; the implementation must expose `111 observed · 117 expected` with provenance once the 117 reference is attached, without manufacturing six empty bars or stretching MIDI events.

### Delivery phases

| Phase | Deliverable | Exit condition |
|---|---|---|
| 0 · Reconcile | Read-only boundary report for MIDI, score duration, vocal offset, lyrics, and the 117-bar arrangement reference | First count divergence and its source are documented before any score redistribution |
| 1 · BarGrid | Shared stable bar IDs and score/audio-time conversion used by evidence, editing, playback, and engraving | MIDI events map once; 4/4 bars show beats 1–4; partial bars and tempo changes are explicit |
| 2 · Bar Focus | Whole-song ruler and one-bar synchronized view for waveform RMS, spectrum/F0, MIDI, words, and chords | MIDI/lyrics/chords appear before analysis completes; unavailable vocal evidence is clearly marked as loading/failed |
| 3 · Review | Per-bar findings and ordered, stable-ID repair actions | Every correction is reviewable, scoped to affected bars, undoable, and preserves supplied wording |
| 4 · Refined output | Score preview, audio-follow, A4 pages, MusicXML/MIDI/PDF consume the same refined flows | Reopen and export preserve the reviewed grid and note/word/chord links |
| 5 · Visual audit | Check representative dense, silent, transition, and final bars on desktop/mobile, then compare preview and PDF | No hidden page bars, lyric loss, cross-bar drift, or footer collisions |

**Implementation contract:** A spectral pitch surface can be projected onto MIDI pitch/time to compare evidence directly, but it remains a measurement layer. A candidate MIDI edit is emitted only when it is tied to stable event IDs and reviewed; the score’s `Refined Output` remains the sole display/export source.

The flow is also provided as an editable Draw.io diagram: [bars-focus-user-flow.drawio](bars-focus-user-flow.drawio).

## Bar-count reconciliation procedure

1. Record three independent endpoints: last MIDI event end, refined score timeline end, and trusted arrangement endpoint (117 expected bars, with its provenance). Also record the leading audio offset separately.
2. Convert each MIDI event and each evidence frame into score samples exactly once. Use `scoreSample = audioSample - scoreAudioOffsetSamples`; retain the original audio sample for playback and source inspection.
3. Build a piecewise beat map from the MIDI tempo events and project meter. Where the MIDI has no meter event, label the meter as project-inferred (currently 4/4), not MIDI-authored. Map each event to `(bar, beat, tick)` without rounding its source sample.
4. Compare the expected 117-bar boundaries against the event map and vocal evidence. Report the first divergence and cumulative drift by bar. Check for a missing section, a MIDI with only part of the arrangement, an offset applied twice, a tempo-map discontinuity, and partial pickup/final bars before changing any event.
5. Resolve the canonical endpoint only from reviewed evidence. If 117 is confirmed, add the missing time/events at their actual positions and preserve their provenance; do not append empty bars merely to make the count match. If it is not confirmed, show the observed count and why it differs from the ruler estimate.
6. Freeze the resolved grid as `gridVersion` plus ordered bar boundaries. Bar-number IDs are derived from that version; note, word, and chord IDs remain stable if a boundary is reviewed and the grid is rebuilt.

## Shared data model

Create one derived `BarGrid` from the refined MIDI/tempo map and meter. It is the common lookup for rendering and editing, not a second source of note events.

Each bar record should include:

- Stable bar ID and one-based display number.
- Score start/end samples and beat boundaries.
- Meter and tempo at the bar; partial/pickup status.
- Source and confidence for each boundary: explicit MIDI marker, tempo/meter calculation, or reviewed user boundary.
- Links to overlapping MIDI note IDs, lyric word IDs, and chord event IDs.
- Expected/observed bar-count comparison, confidence, and boundary provenance; a warning when the arrangement reference and event-derived endpoint disagree.

Relationship sketch (event IDs stay stable when an event changes bars):

```mermaid
erDiagram
  PROJECT ||--|| BAR_GRID : owns
  BAR_GRID ||--|{ BAR : defines
  BAR ||--o{ NOTE_BAR_SPAN : contains
  MIDI_NOTE ||--|{ NOTE_BAR_SPAN : overlaps
  LYRIC_SECTION ||--|{ LYRIC_WORD : orders
  LYRIC_WORD ||--|{ WORD_NOTE_LINK : links
  MIDI_NOTE ||--|{ WORD_NOTE_LINK : carries
  BAR ||--o{ CHORD_EVENT : contains
  CHORD_EVENT }o--|| LYRIC_WORD : may_anchor_to
  BAR ||--o{ AUDIO_EVIDENCE_FRAME : indexes
  BAR ||--o{ SPECTRAL_EVIDENCE_FRAME : indexes
```

`NOTE_BAR_SPAN` allows a sustained MIDI event to cross a bar boundary without cloning its note ID. `WORD_NOTE_LINK` is ordered by lyric flow and constrained to one note or two adjacent notes per word; one note may carry one or two adjacent words only when the relationship is explicit in the refined output.

Keep audio time, score time, and display time as separate coordinates. Display time may compress long vocal-silent spans, but it must not change MIDI times, playback duration, measure numbers, or bar IDs. Vocal silence is established from the vocal stem waveform and spectral/voicing evidence; accompaniment energy must not be mistaken for a sung note.

## Evidence and authority rules

| Data | Authority | Use |
|---|---|---|
| User-pasted lyrics | Exact wording and token order | Never rewrite or discard words; allow explicit break/swap/edit actions |
| Refined MIDI | Pitch, note attacks, note durations, tempo/meter when present | Canonical note map and initial bar grid |
| Vocal waveform | Attack/silence timing and phrase activity | Confirm vocal onset, rests, and offset; keep audio playback continuous |
| Vocal spectral/F0 map | Pitch and voiced-span evidence | Cross-check MIDI pitch and candidate vocal note boundaries; do not invent a bar boundary from energy alone |
| Whisper word timing | Timing hints only | Align supplied words monotonically to MIDI within bars; keep unmatched words visible for review |
| Inline chord markers | Harmonic reference | Attach to the supplied word/note/bar-beat location; never use them to create extra beats |

## Processing flow

```mermaid
flowchart LR
  A[Refined MIDI + tempo/meter] --> B[Canonical BarGrid]
  C[Vocal waveform + silence] --> D[Audio/score offset and activity map]
  E[Vocal spectral frames + F0] --> F[Pitch/voicing evidence]
  B --> G[Per-bar event map]
  D --> G
  F --> G
  H[Supplied lyric flow + Whisper timing] --> I[Order-preserving word-to-note alignment]
  G --> I
  J[Chord flow] --> G
  I --> K[Refined notes + lyrics + MIDI + chords]
  K --> L[Bar-focused preview, edit, playback, PDF]
```

1. **Audit the current bar count.** Read explicit MIDI markers, tempo/meter changes, score duration, audio offset, and any trusted arrangement bar count. Report why they differ, then resolve the grid without changing note pitch or lyric wording.
2. **Build the shared BarGrid.** Use MIDI and the refined tempo map first. If explicit boundaries are missing, calculate beat/bar candidates and compare them with MIDI attacks, vocal onsets, repeated sections, and the trusted count. Keep boundary confidence and provenance.
3. **Map evidence per bar.** Index waveform RMS, vocal spectral frames/F0, MIDI note events, Whisper anchors, words, and chords by stable IDs. A note can span a bar line; record its overlap with both bars while keeping its single event ID. The spectral surface uses score time on X, MIDI pitch on Y, and spectral magnitude on Z/color; retain a toggle to inspect raw audio time when diagnosing the source offset.
4. **Align lyrics inside the grid.** Preserve global lyric order. First map high-confidence timed words, then interpolate only between adjacent anchors. Within each bar, allow a word to share an attack with one adjacent word or span at most two adjacent notes only when melisma/belt/timing evidence supports it. Keep all remaining discrepancies visible rather than assigning a distant note.
5. **Render from bars.** Lay out each bar as a unit. Choose the smallest X/S/M/L width and note spread template that fits its lyric, chord, and notation widths. Balance bars across each system using the widest required bar; do not stretch empty measures to fill space. Preserve page margins and footer room.
6. **Edit without breaking relationships.** Every note, word, and chord keeps its stable ID. Dragging a word changes the lyric flow and its note links; MIDI pitch/duration do not move. Dragging a note changes its event position and recomputes its bar. Dragging a chord moves that chord and following chord-flow events according to the existing flow rule. Break, merge, delete, and same-note word swap remain explicit actions.
7. **Synchronize playback.** Audio always plays on audio time. The score playhead follows mapped score time and holds during verified vocal silence, then resumes at the next vocal event. The display compression is visual only.
8. **Verify export parity.** Preview and PDF must share the same BarGrid, page breaks, fonts, chord placement, and footer. Reopening the session must restore the same refined output and evidence provenance.

## Bar-Focus interface

- Add a compact whole-song bar ruler with observed/expected total bars (for example, `111 observed · 117 expected` until resolved) and confidence/source markers. Clicking a bar or ruler mismatch seeks the focus view to that location.
- Under the ruler, show a lightweight whole-song vocal activity/spectral overview so silent gaps, repeated sections, and the final active bar can be located without loading the entire song into one large SVG. Treat this overview as navigation; detailed evidence is loaded for the focused bar.
- Selecting a bar opens a focused lane with beat numbers, waveform, vocal spectral/F0, canonical MIDI notes, supplied lyric chips, and chord events on a shared horizontal axis.
- Keep a whole-song overview available for navigation; default focus is the currently playing or selected bar.
- Show mismatches on the bar that owns the evidence: missing word, unowned vocal note, MIDI/F0 pitch difference, uncertain onset, bar-count mismatch, or chord anchor mismatch.
- Provide filters for waveform, spectral/F0, MIDI, lyrics, and chords without changing their shared time scale.
- Show the previous/next bar context at the focus boundary so a cross-bar melisma or lyric flow is understandable without loading the whole song into one oversized SVG.
- Load/render spectral frames for the visible bar range on demand and cache by audio hash, offset, and analysis settings; keep continuous audio playback independent of the focused-bar viewport.

## Acceptance criteria

- The resolved BarGrid explains the expected 117 bars or documents the evidence-based corrected count; no duration-only silent truncation.
- Every bar boundary maps consistently across waveform, spectral frames, MIDI events, lyrics, chords, playback indicator, preview, and PDF; the 228.6-second audio offset is applied once and is visibly diagnosable.
- Every MIDI note has a stable ID and exactly one score-time interval. Every supplied word remains in order and is attached to one note or a supported two-note melisma; the linked note's bar/time must agree with the reviewed word target. Shared-note words are limited to adjacent words. No unexplained orphan or cross-bar link.
- Per-bar alignment has zero global word-order inversions, zero non-adjacent melisma frames, and no note/word frame above the supported 1–2 relationship.
- Audio offset is applied exactly once. Whisper/audio timestamps and MIDI score samples agree after conversion.
- Waveform silence, vocal F0, and MIDI disagreement are inspectable together at bar and whole-song scale.
- Editing a word does not alter MIDI events; editing a note recomputes only affected links and bars; moving a chord preserves chord-flow order.
- The preview uses bar-width templates without lyric or chord collisions, and A4/PDF output matches the preview.
- Reopen/save round-trip preserves bar IDs, stable event IDs, word order, timing provenance, and refined relationships.

## Implementation sequence

1. Add a read-only BarGrid audit and export its count/boundary discrepancies for the current two sessions.
2. Resolve the 117-versus-110/111/109 discrepancy for the current song and persist the reviewed grid provenance before using it to redistribute any lyrics.
3. Add the BarGrid domain/helper and focused data lookup; prove audio/score/display time conversions separately.
4. Add the bar evidence overlay using the existing waveform, spectral/F0, MIDI, Whisper, and lyric data.
5. Move the current alignment repair into the per-bar constrained aligner; keep the old refined snapshot recoverable.
6. Route score layout, player indicator, chord anchors, and PDF through the same BarGrid.
7. Add bar-aware edit operations and X/S/M/L template selection with stable IDs and undo/redo.
8. Audit the two reprocessed sessions, reopen them, inspect representative dense/silent/transition bars, and compare preview with PDF before marking this feature complete.

## Out of scope for the first implementation

- Using spectral energy alone as a replacement for MIDI pitch.
- Changing audio playback speed or trimming the stored vocal file to make the score fit.
- Silently changing the supplied lyrics, deleting unmatched events, or fabricating notes to satisfy a count.
- Treating display-compressed silence as shorter musical time.
