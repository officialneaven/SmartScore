# ScoreLocal V5.4 — Current Demo Verification

> **Updated:** 2026-11-14
> **Status:** Partial local demo; not a professional transcription release.
> **Scope:** Windows / local Edge / `http://127.0.0.1:8765`

The former V5.2 checklist reported “DEMO READY” from a synthetic 10-note signal and is superseded. It did not verify a real vocal recording, Vietnamese Whisper quality, professional engraving, or complete score-object editing.

## Verified on the supplied vocal stem

| Check | Result | Evidence / limit |
|---|---|---|
| Load and identify audio | Pass | `Bông Hoa Mới Acapella.wav`, 9:03.069, 48 kHz, stereo, loaded through Edge UI |
| Analyze pre-separated stem | Pass | `/api/analyze/stem` returned 649 note events; detected BPM 117.5; 55 notes flagged low confidence |
| SheetSage2 stem inference | Failed melody acceptance; endpoint completed | First 20 seconds returned HTTP 200 in 189.81 s CPU, but 0 melody notes, 19 chord changes, 0 beats and no key changes. Warnings: token limit, empty event and ABC unavailable. The route now preserves partial events and flags review, but cannot provide a melody preview from this run. |
| Source mode / engine controls | Pass, bounded Headless Edge via DevTools | Input-type selector is visible; choosing STEM disables Whisper/combined engine options and selecting AUDIO re-enables them. Browser console had no messages on reload. |
| Full-mix fallback | Blocked in this environment | Auto mode returned `SEPARATOR_MISSING`; the supplied input is already a vocal stem, so stem mode succeeded |
| Score preview | Pass, bounded | Notes rendered in the score where the audio has vocal activity; long leading silence creates blank early measures |
| View/Edit and note correction | Pass, bounded | Earlier Edge run opened the note inspector; dragging changed onset and source to `USER_EDIT`; undo restored the previous revision. Duration handle is implemented but resize persistence has not been verified. |
| Playback | Pass, bounded | Play advanced the audio timeline in Edge; playback was paused after the check |
| Progress-bar ↔ score seek/follow | Pass, synthetic Edge browser check | With a 60 s silent WAV and 100 generated measures, scrubbing navigated to the matching score pages (45.7 s → page 7/9; 58.8 s → page 9/9); playback at 1.5× crossed to page 8/9, scrolled to the active system and kept the score playhead visible. No page exceptions. This verifies timeline wiring, not musical accuracy or the full 9:03 recording. |
| Whisper endpoint | Pass, API only | Real WAV returned language `vi`, 569 timestamped segments over 538.2 s, 2,360 transcript characters, elapsed 115 s on CPU; response contained no word-level timestamps |
| Whisper overlay button | Pass, bounded; lyric quality failed review | Real Edge action transcribed the loaded stem: 569 tokens, 504 aligned and 65 left for review; score remained at 649 notes and showed saved revision #2. The displayed Vietnamese text is visibly garbled, so alignment count does not mean lyric accuracy; Whisper revision restore was not confirmed. |
| Browser developer console | Pass, bounded | Edge DevTools first exposed `updatePlayhead` calling `setAttribute` on a missing SVG node. After adding null guards, playback on the 649-note project advanced to 35 s without that exception. After the inline favicon fix and reload, DevTools showed 0 console messages. A separate Auto-mode run earlier returned the expected `SEPARATOR_MISSING` 503. |
| Source lyrics alignment and restore | Pass, bounded | Copied the open source-lyrics document into Raw lyrics and used **Parse + Align** in Edge. The score rendered lyrics with 649 notes on page 8/14, saved as revision #3; after reload, **Recent** reopened revision #3 with the same audio, 649 notes and source lyrics. |

The 100% BPM confidence shown by the UI is not calibrated ground truth. The 649-note result is a draft, not an accuracy score. Whisper segments are converted to per-token approximate times when word-level timestamps are absent. This run's Vietnamese transcript is inaccurate enough to fail lyric acceptance; the 504 aligned-token count is only a heuristic placement result.

## Not verified / still open

- Melody attack boundaries, rests, vibrato versus re-attack, slides, melisma and ornament accuracy against musician-labeled ground truth.
- Correct Vietnamese lyric recognition and syllable-to-note alignment from Whisper; the tested transcript needs replacement or correction. Source-lyrics parse/align has a successful bounded UI run, but phrase-by-phrase timing still needs listening review.
- Every visible score element's drag, double-click CRUD, delete, undo/redo and export behavior; Whisper-overlay save/reopen is unconfirmed.
- Note duration resize and edits to rests, ties/slurs, beams, tuplets, articulation, clef, key, meter and page/system layout.
- SheetSage2 melody/beat quality beyond the bounded 20-second request; current run emitted no melody notes and exhausted its token budget. The warning display after a partial SheetSage2 result still needs browser verification.
- MusicXML/MIDI correctness for the current real-audio draft and round-trip playback in notation software.
- Launcher preflight on this machine with Audio Separator installed.

## Next acceptance gate

1. In Edge, choose pre-separated vocal stem + RMVPE, open the supplied WAV, and verify that entered lyrics align after the 649-note draft.
2. Keep DevTools open while playing and editing the score; verify no console exceptions, partial-result warning display, note resize, undo, save/reopen and export.
3. Repeat seek and automatic page-follow on the 9:03 Bông Hoa Mới score, including leading/trailing silence and after a tempo change; verify the playhead position against the audio and keep Follow score both enabled and disabled during manual seek.
4. Inspect SheetSage2 token-type counts and verify its time cutoff when timestamps are absent; do not mark its stem route accepted until notes render from a real phrase.
5. Compare Whisper's output against the provided source lyrics, correct recognition, and verify Whisper overlay token links through save/reopen.

## Historical V5.2 note

The previous checklist's synthetic 10-note signal and bootstrap checks remain in Git history. They were not a real-song acceptance run and must not be cited as proof of current demo readiness.
