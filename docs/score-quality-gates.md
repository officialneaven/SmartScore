# Score quality gates

This is the working rule for changes to ScoreLocal's refined score. A patch is not complete because it compiles or looks better in one crop. It must pass the relevant data and rendering gates below, and its before/after evidence must be recorded against the same session revision and input files.

## Evidence authority

| Concern | Trusted source | What a derived view may do |
|---|---|---|
| Word spelling and order | User-supplied lyrics | Reassign, split, merge, or relink only through an explicit reviewable edit; never silently rewrite or drop text |
| Audio timebase | Original audio asset and its decoded sample timeline | Immutable anchor. Every note, word, bar, and playhead position maps to this timeline; resampling/separation must preserve or explicitly record its offset. Never quantize audio-derived event samples to BPM. |
| Note pitch | User MIDI guide, cross-checked against vocal F0 and spectral evidence | Preserve pitch provenance and event IDs; do not let a pitch tracker silently overwrite the trusted guide. |
| Note attack and duration | Audio waveform / spectral attack evidence, with MIDI timing as a reference | Keep audio-derived timestamps on the source-audio timeline. Refined MIDI events may be edited explicitly; engraving can project them without mutating the audio source. |
| Vocal presence and silence | Vocal waveform, then spectral/voicing evidence | Silence can be an instrumental passage. It says no vocal is present at that time; it does not alone prove a score omission or a vocal rest. |
| Word timing | User lyrics for spelling/order; Whisper as a timing hint; audio for attack anchoring | Align supplied words monotonically to note events and audio; timing hints never rewrite wording or shift the audio anchor. |
| Bar count and page breaks | User/MIDI tempo and meter grid anchored at audio time zero, plus reviewed arrangement endpoint | Keep all bars on the audio timeline; preserve genuine instrumental gaps. Report disagreements with audio duration and user references; do not pad bars or stretch notes to make counts agree. |
| Chord placement | User chord reference, anchored to the shared bar grid | Move only as a flow event; do not invent additional beats or measures |

The browser is an input and display layer. The Notation Audio editor and the Transcription view must read and edit the same canonical project; neither may keep a shadow note/word model. Canonical edits are persisted by the backend; the refined output is rebuilt from canonical inputs; preview, playback and export consume the same refined output. An engraving-only adjustment must not modify the canonical event samples or IDs.

## Minimal, defensible vocal score

- Keep the notation intentionally small in scope: one vocal staff, MIDI-sourced pitches/onsets/durations, the supplied key/meter/tempo, barlines, and the user's lyric flow. Add only annotations the source or user supplied; do not infer a piano arrangement from a vocal stem.
- Count MIDI note events by stable event ID. A two-note tie or melisma remains two note events in the source count. A lyric frame may reference more than one event only when explicitly reviewed; a note/word count mismatch is a review signal, not permission to merge or drop events.
- Preserve every supplied lyric token and its order. If identical adjacent tokens are grouped as one repeated-duration figure, the engraved label must still show the complete token text; retain each token ID in the source flow. Never let a tie hide a lyric token.
- Automatic alignment is monotonic. Adjacent lyric tokens may share one MIDI attack only when the source has more lyric tokens than attacks; mark this as a placement decision and keep it reviewable. Multi-pitch melisma is not inferred from pitch contour alone.
- Keep exact MIDI samples and pitch in the canonical score. Engraving values are a notation projection; record any duration that cannot be represented faithfully by the chosen glyphs as unresolved rather than calling the PDF exact.
- For a result that may be presented or challenged later, retain the session ID/revision, source audio and MIDI hashes, lyric source hash, bar-grid source, counts, link validation, and unresolved review items alongside the exported PDF.

### Current MIDI-flow demo audit

Session `a360fc0d-95e1-460e-bf42-5246c4cf5e6b`, revision 2: 552 MIDI-imported note events, 559 supplied lyric tokens, 84 BPM, 4/4, B major, and 110 bars through the last MIDI event. All 559 tokens have valid note IDs; the lyric-to-note sequence is monotonic, with eight note events carrying two adjacent lyric tokens and one repeated `Hmm` group spanning two same-pitch contiguous MIDI events. These counts reconcile structurally, but do not prove the eight shared attacks are musically correct. The audio-to-word timing has not been reviewed against waveform/spectral attacks. The PDF's conventional duration glyphs approximate 18 event durations by more than 0.125 beat; exact MIDI samples remain unchanged. Therefore the demo is a MIDI-faithful placement draft, not a fully reviewed final transcription.

An audio-only RMVPE run against the same source hash produced 646 candidate note events (mean confidence 0.8378; 217.51 voiced seconds). The engine's audio BPM estimate was 117.45, conflicting with the trusted 84 BPM MIDI guide, so it is not used to place or shift canonical events. An ordered same-pitch onset comparison found 129/552 MIDI events within 0.20 s of a candidate (23.4%); this is a coarse disagreement indicator, not a validated note-accuracy score. The 646 events are a draft and must not replace the 552 MIDI IDs wholesale. The source waveform remains 314.7755 s at 44.1 kHz with SHA-256 `12b6c344a53aa8328a75135a248284e067575631ba16ce95418ced43390fc3a6`.

## Audit mode: honest truth / ground truth / no bias

- **Ground truth:** inspect the original asset and canonical project fields, including units. Convert every sample coordinate to seconds with the rate stored in the project before comparing timelines.
- **Honest truth:** label findings as measured, inferred, or unknown. A plausible visual impression is not a measured cause; a successful render is not proof of correct timing.
- **No bias:** compare at least two independent sources where available (for example, MIDI duration and audio metadata), keep the exact session/revision fixed, and record contradictory evidence instead of forcing it to agree.
- **Change isolation:** one root cause per patch, preserve a before snapshot, and report the data fields changed. Do not promote a result when a source conflict remains unresolved.

## Acceptance gates

1. **Freeze the baseline.** Record session ID/revision, source file hashes, audio offset, MIDI identity, tempo/meter, lyric token count, and the current rendered endpoint before editing.
2. **Name the failed invariant.** Distinguish a source/data mismatch from an engraving collision. Give each failure a specific example with stable IDs and the responsible time/bar.
3. **Make one root-cause change.** Do not change note spacing, lyric assignment, page packing, and audio timing together. Preserve all unaffected event IDs, timing, pitch, and text.
4. **Measure the same output again.** Use the actual loaded font, scale, viewport, page size, and session revision. Record note/word counts, bar/system/page counts, link validity, label overlap, clipping, and browser errors.
5. **Inspect real images.** Compare the whole A4 page and representative dense, sparse, transition, and ending systems. Check preview and print/PDF parity. A numeric pass does not override visible collisions or bad engraving.
6. **Check behavior after layout.** Verify playback-follow, note highlight, seek, and edits still point to the same canonical note/word IDs. A layout-only change must not alter playback times.
7. **Report pass, fail, and unknown separately.** Never call a session polished while a relevant gate is failed or an authoritative input conflict is unresolved.

## Current baseline — 2026-11-16

Session `234d37fe-3ee4-4b2b-bb22-6ac68dd9c18d`, revision 67, was inspected before and after a targeted timebase repair. The audio input is 44,100 Hz and 314.7755 s; its MIDI guide is 312.142743 s. The score's existing note and lyric samples match the MIDI-derived 44,100 Hz timeline, but a browser reload had overwritten the project's canonical `source.sampleRate` with 48,000 Hz. The repair changed only that project field from 48,000 to 44,100; note/lyric/chord samples, IDs, pitches, text, and revision were preserved. The live user tab was refreshed after the backend restart and the resulting first page was visually inspected.

| Gate | Observed | Result |
|---|---|---|
| Source audio | 314.7755 s, 44.1 kHz (FFprobe) | Known |
| Source MIDI | 312.142743 s, 480 ticks/beat; 552 MIDI note-ons in the two note-bearing tracks | Known |
| Canonical score | 557 notes, last event at 13,767,645 samples = 312.191497 s at 44.1 kHz | 0.048754 s after the MIDI endpoint |
| User lyric words | 559 | Known |
| Refined preview | 110 bars, 6 pages; refreshed live tab shows bars 1–20 on page 1; an earlier clean preview showed 1–22 | Total bars agree with the MIDI endpoint; page packing differs between captures and needs investigation; the separate 117-bar arrangement reference remains unresolved |
| Audio after final note | 2.584003 s from last score event to media duration | Tail character not classified; do not infer silence from duration alone |
| Word-to-note links | 0 unlinked words and 0 invalid note IDs | Link existence passes; semantic alignment does not |
| Multi-note words | 48 words link to multiple notes: 39 pitch-changing candidates, 8 same-pitch contiguous tie candidates, 1 same-pitch gap case; 26 lack an explicit sustain/melisma flag | Needs bar-local waveform/spectral review; do not bulk relink |
| Multi-word notes | 49 notes link to multiple words; maximum 3 words on one note | Needs flow review against supplied lyrics and vocal events |
| Lyric typography | Actual computed font 16.25 px; 559 rendered labels | Confirmed |
| Lyric collisions | Not recomputed after the timebase repair | Unknown — requires fresh geometric measurement at the new layout |
| Notehead geometry | Not recomputed after the timebase repair | Unknown — visual inspection confirms the page renders, but does not prove clean engraving |
| Visual density | Refreshed page 1 inspected inline | Fail — note/lyric groups remain visibly dense and uneven; do not call this polished |
| Browser console | No errors reported in the earlier audit; not re-read after the live-tab refresh | Unknown for this reload |

The older `screenshot/visual-check-metrics-final.json` is superseded for this session: its 13 px lyric measurement and zero-overlap result do not match the rendered 16.25 px font. The pre-repair 101-bar / 27.950-second discrepancy in the first audit draft was also false: it divided 44.1 kHz sample coordinates by an incorrect 48 kHz project rate. Do not cite either earlier result as current truth.

## Current disposition

**Not accepted as polished.** The sample-rate mismatch is repaired and the refreshed preview includes 110 bars. The 117-bar reference remains unresolved, page packing differs across the two captures, the audio tail is not classified, and note/lyric many-to-many relationships still need musical review. The current screenshot was inspected inline but not persisted as an image file; fresh collision/geometry metrics and PDF parity remain unverified. Do not treat this timebase repair as acceptance of the notation layout.
