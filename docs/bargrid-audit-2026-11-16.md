# BarGrid Audit — Bông Hoa Mới sessions

**Scope:** Read-only comparison of the two current Bông Hoa Mới session folders, their referenced MIDI, and the generated `final_kiam.mid`. During follow-up, the reprocessed session received only the user-supplied expected-bar reference; MIDI notes, lyrics, and score timing were not modified.

## Evidence

| Measure | Original session `234d37fe…` | Reprocessed session `8258206e…` | Reference MIDI / export |
|---|---:|---:|---:|
| Tempo / meter in project | 84 BPM / 4/4 | 84 BPM / 4/4 | Source MIDI has 125 tempo events near 84 BPM and no time-signature event; `final_kiam.mid` writes 84 BPM / 4/4 |
| Audio duration | 314.7755 s | 543.0689 s | — |
| Score duration | defaults to 314.7755 s | 314.4689 s | source MIDI 312.143 s; final export 314.469 s |
| Audio-to-score offset | 0 s | 228.6 s | — |
| Current note events | 557 | 552 | source MIDI 552 note-ons; final export 552 note-ons |
| Duration-derived bars | 111 including partial tail | 111 including partial tail | source MIDI 109.25 exact bars → 110 to cover the final event; final export 110.064 exact bars → 111 |
| Persisted lyrics timeline | Not checked | Stored v2: `plannedBars=109`, `audioBars=191`; clone migration to v3 recalculates `audioBars=111` | — |

The original and reprocessed sessions reference the same MIDI asset SHA-256. Their note counts differ by five, so note extraction/import history must be reconciled separately from the bar count.

The reprocessed session's persisted `audioBars=191` matches the **full 543.069-second audio** at 84 BPM / 4/4, which incorrectly counts its 228.6-second leading silence as score bars. The current renderer derives 111 bars from the 314.469-second score timeline. Re-running `syncSectionTimeline` on a clone changes `audioBars` from 191 to 111 and sets timeline version 3 without changing any MIDI note event, lyric word, or note-to-word relationship. This is a verified migration candidate; the actual session folder has not been rewritten by the audit. The lyric section plan itself sums to 109 bars and remains a separate discrepancy to resolve.

## Count discrepancy

The user-provided expected count is **117 bars**. At 84 BPM and 4/4, 117 full bars span 334.286 seconds. The reprocessed score timeline is 314.469 seconds, or 110.064 bars, leaving a 19.817-second difference (6.936 bars). The source MIDI's last event ends at 109.25 bars, so its final partial bar is followed by an export tail that rounds the project to bar 111.

The supplied Suno screenshot shows ruler ticks through bar 113. It does not establish the terminal bar by itself. Therefore the current evidence is:

- MIDI event endpoint: 110 bars when rounded up.
- Score duration endpoint: 111 bars when rounded up.
- Suno ruler image: visible through bar 113.
- User expected endpoint: 117 bars.

No one count can yet be declared the canonical refined bar count. The six-to-seven-bar conflict is material and should be resolved from an authoritative arrangement endpoint or a reviewed beat/bar map before altering engraving or moving lyrics.

## Follow-up: persisted reference and first local mismatch

- The reprocessed session now stores `expectedBarCount=117` with `expectedBarCountSource=USER_REFERENCE` at project revision 4. The value survives a browser reload, and the Info panel displays 117.
- Bar Focus reads that value from the same saved project and reports **111 observed · 117 expected**. It still renders only the 111 event/duration-derived bars; it does not pad six synthetic bars.
- Once the full vocal analysis completed, the cross-modal panel reported 498/552 MIDI notes with F0 support (90%), 42 pitch disagreements, 309 timing disagreements, 12 weak-F0 notes, and 559/559 words with at least one note ID.
- Bars 87–93 contain 36 supplied lyric targets but zero MIDI notes and zero detected vocal-F0 frames. The neighboring bars 86 and 94 contain two and five MIDI notes; they show 11 and 16 F0 frames respectively. The 7-bar region is therefore currently silent in both the note map and vocal-pitch map, not evidence for simply adding 36 notes.
- The global `559/559 lyrics linked to notes` metric hides bar-local drift: the word “mình” is targeted in bar 87 but its linked MIDI note is in bar 85; “xu” is targeted in bar 87 while its linked note is in bar 66. Existence of a note ID is not proof that the link agrees with the word's target time or bar.
- Bars 87–93 map to score time around 4:06–4:26 and vocal-audio time around 7:55–8:15 after the stored 228.6-second offset. The plot shows the lyric chips occupying a silent region, so the first repair should reconcile the target-time flow against the linked-note flow and the adjacent vocal phrases—not synthesize pitches from this silent span.

**Next audit action:** find the first bar-local divergence before bar 87 by comparing each word's target bar/time with the bar/time of its attached MIDI event; then inspect active vocal RMS/F0 and MIDI attacks at bars 84–86 and 94–96. Determine whether the silent block is a real instrumental section whose words were assigned into it, or a global offset/tempo-map problem. Separately reconcile the 117-bar endpoint from the MIDI tempo map and trusted arrangement endpoint; do not infer it from this internal silence.

## Follow-up: target-bar lyric ownership and visual check

- The cross-modal panel now distinguishes a valid note ID from a note link in the lyric's target bar. On the reprocessed session it reports **441/559 links in the target bar, 118 cross-bar links, and 0 words with no valid note ID**. This confirms why the former `559/559 linked` statistic hid substantial bar drift.
- In an isolated local browser tab, Bar 87 was visually checked after the renderer change. Its five target words are placed at their own target times across the bar; the blank MIDI/F0 lanes remain blank, and the words with cross-bar note links receive an amber warning. No MIDI, lyric, or session data was changed during this check.
- Ruler word counts now use `targetSample` as ownership when available; only words lacking a target fall back to linked-note ownership. A word with a cross-bar link is rendered once at its target bar rather than appearing as if it belongs to both bars.
- Cross-bar findings are individually clickable and jump to the target time/bar. The observed 118 links remain review-only; this change does not bulk-reassign any words or notes.

## Reproduction formulas

- `quarterBeats = seconds × BPM / 60` for a constant tempo.
- `exactBars = quarterBeats / 4` for 4/4.
- `displayBars = ceil(exactBars)` to include a partial final bar.
- MIDI event bars are computed from `maxEventTick / ticksPerQuarter / 4`; source MIDI uses 480 ticks per quarter and reaches 437 quarter-beats.

## Implications for Bar-Focus implementation

1. Do not derive the canonical endpoint from audio duration alone; the new vocal file includes 228.6 seconds of leading silence.
2. Do not infer 117 from spectral energy alone. Spectral/F0 can corroborate voice events and pitch; bar boundaries still need beat/meter evidence.
3. Preserve MIDI event samples and lyric wording while reconciling the endpoint. If the reviewed grid truly has 117 bars at this tempo/meter, identify where its additional 27.744 quarter-beats are represented rather than stretching the MIDI timeline invisibly.
4. Store the chosen grid source, partial/pickup bars, and any reviewed boundary overrides in the refined output so preview, playback, and export use the same result.
