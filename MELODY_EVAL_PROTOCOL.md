# Vocal melody evaluation protocol — draft

**Status:** Draft for review; no corpus has been created or evaluated by this document.

## Purpose

Build an auditable, musician-reviewed benchmark for vocal-stem-to-score transcription. It evaluates the sung melody and expressive gestures separately from the readability of the engraved notation. Synthetic tones can remain useful unit fixtures, but they are not evidence of real-vocal accuracy.

## Dataset unit and provenance

The unit of split is the **song/performance**, never an audio crop. All crops and stems derived from one recording stay in the same split to prevent leakage. Each source entry records:

| Field | Required content |
|---|---|
| `recording_id` | Stable random identifier, unrelated to filename or artist identity |
| `source_hash` | SHA-256 of the original supplied audio; do not publish source audio without permission |
| `provenance` | Source/owner, acquisition date, license or consent, permitted use, attribution/retention terms |
| `source_type` | Full mix or pre-separated vocal stem; note separator/model/version if derived |
| `audio` | Sample rate, channels, duration, crop bounds, codec, stem path or protected reference |
| `language` | Language(s) if known; lyrics are optional labels and require rights to retain |
| `conditions` | Voice type/range when known, accompaniment leakage, noise/reverb, overlap/ad-libs, recording quality |
| `split` | Train/dev/test or benchmark-only; assigned at recording level |
| `annotation_version` | Protocol and label schema version |

Do not add a recording until its intended use and retention rights are documented. Keep identity and private metadata out of the benchmark artifact. Existing files such as `test_realistic_vocal.wav` and `tests/fixtures/acoustic-sample.wav` are **unverified fixtures** until provenance and labels are checked.

## Annotation layers

Annotate against the vocal stem while allowing the full mix as listening context. Use one shared clock in integer source samples and retain the exact sample rate.

### Phrase and voice track

- Mark phrase start/end, silence/breath spans, and each independently discernible vocal voice.
- Mark overlap, masking, separation artifacts, and ambiguous boundaries.
- Do not infer a sung note from accompaniment leakage.

### Melody events

For every sung note, label stable event ID, voice ID, onset sample, offset sample, sounding MIDI pitch, cents deviation where annotator can judge it, attack/re-attack, confidence, and evidence note. Repeated notes at the same pitch are distinct events only when a genuine re-attack or silence articulates them. A continuous sustained tone with vibrato remains one note.

For uncertain pitch or boundary, label an interval/range and uncertainty reason; do not force false precision. Annotate pitch-contour control points only where useful to distinguish a slide/bend from a stable pitch. Keep raw labels and adjudicated labels separately.

### Expressive gestures

Use a multi-label vocabulary: `slide_up`, `slide_down`, `portamento`, `vibrato`, `grace_note`, `turn`, `trill`, `scoop`, `falloff`, `breath`, `sustain`, `reattack`, `other`, `uncertain`. Record start/end samples, linked event IDs, direction/range if judged, and confidence. An event can have several gestures. The vocabulary describes audible performance; it does not prescribe a single notation glyph.

### Lyrics (optional secondary labels)

Store lyric syllables only where permitted. Link syllable ID to note/event IDs, mark melisma/extension, vocalise/non-lexical sounds, language, and uncertain word boundaries. Lyrics are evaluated separately from pitch and must not change the melody gold labels.

## Annotation and adjudication procedure

1. A trained annotator listens to the vocal stem and full mix, labels voice/phrase spans, note events, and expressive gestures, then reviews against a slowed playback without changing pitch.
2. A second annotator independently labels a blind subset of at least 20% and every known difficult category (melisma, slide, vibrato, repeated pitch, overlap, rough/breathy voice, leakage). The subset percentage may increase if agreement is weak.
3. A qualified musician adjudicates disagreements in event count, pitch, onset/offset, voice assignment, or gesture class. Preserve both original annotations and the adjudication rationale.
4. Record inter-annotator agreement and adjudication rate by label category. Revise the protocol before expanding the corpus if a category cannot be applied consistently.
5. Freeze the test split and labels before comparing candidate models. Any tuning uses train/dev only.

## Evaluation metrics

Report metrics per song and macro-averaged across songs, plus slices by language, vocal condition, source type, and gesture category. Publish counts and confidence intervals where sample size permits.

- **Pitch:** cents error on matched voiced frames/events; report octave-error rate separately.
- **Event detection:** note onset precision/recall/F1 under a declared onset tolerance; event matching must be one-to-one and tolerance is fixed before test evaluation.
- **Timing:** absolute onset and offset error in milliseconds for matched events; report medians and tail errors.
- **Duration:** duration error for matched events.
- **Contour:** contour similarity and direction/range error on annotated expressive spans; avoid collapsing contour to only a semitone-rounded pitch.
- **Gesture:** per-class precision/recall/F1 and confusion matrix, especially vibrato-vs-reattack and slide-vs-separate-note errors.
- **Coverage/confidence:** percentage of reference vocal time assigned to events or explicitly flagged uncertain; false confident coverage; uncertainty calibration where confidence is emitted.
- **Engraving review:** separate blind musician review for pitch spelling, rhythm readability, ornament representation, lyric placement and score consistency. Audio event metrics do not substitute for this review.

Set numerical pass thresholds after the first adjudicated baseline and musician review. Pre-register matching tolerances and the score rubric before comparing model candidates; do not tune these on the held-out test split.

## Required benchmark artifacts

- Versioned manifest with provenance and split assignments.
- Annotation guide and machine-readable schema with validation rules.
- Raw independent labels, adjudicated labels, and disagreement log.
- Baseline predictions and metric script version/configuration.
- Per-recording and aggregate reports with failure examples.
- Model/checkpoint, dependency, device, and inference settings for every run.

## Known limitations

Vibrato, breathy phonation, vocal fry, polyphonic overlap, and separator leakage can make a single “correct note” interpretation ambiguous. Adjudication must preserve ambiguity instead of presenting a subjective choice as certain ground truth. A vocal stem can differ from the original full-mix performance through separation artifacts; record that provenance and evaluate both pre-separated stems and separated full mixes as distinct slices.
