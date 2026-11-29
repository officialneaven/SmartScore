import unittest

import numpy as np

from pitch_segmentation import segment_notes, partition_pitch_evidence


class PitchSegmentationTest(unittest.TestCase):
    def track(self, pitches, hop=.01, confidence=None):
        pitches = np.asarray(pitches, dtype=float)
        times = np.arange(len(pitches))*hop
        freq = 440*2**((pitches-69)/12)
        confidence = np.ones(len(times)) if confidence is None else confidence
        return segment_notes(times, freq, confidence, len(times)*hop, 44100)

    def test_six_repeated_notes_keep_silence_and_attacks(self):
        pitches = np.full(216, 69.)
        confidence = np.tile(np.r_[np.ones(30), np.zeros(6)], 6)
        notes = self.track(pitches, confidence=confidence)
        self.assertEqual(len(notes), 6)
        for i, note in enumerate(notes):
            self.assertAlmostEqual(note.startSample/44100, max(0, i*.36-.005), places=4)
            self.assertAlmostEqual(note.endSample/44100, i*.36+.295, places=4)

    def test_vibrato_is_one_note_across_rates_amplitudes_and_phases(self):
        for rate in (4, 5, 6, 8):
            for amplitude in (.5, .8, 1.):
                for phase in (0, np.pi/2, np.pi):
                    with self.subTest(rate=rate, amplitude=amplitude, phase=phase):
                        t = np.arange(300)*.01
                        notes = self.track(60+amplitude*np.sin(2*np.pi*rate*t+phase))
                        self.assertEqual(len(notes), 1)
                        self.assertEqual(notes[0].midi, 60)

    def test_semitone_steps_and_short_notes_are_not_vibrato(self):
        for frames in (6, 10, 30):
            with self.subTest(frames=frames):
                notes = self.track(np.repeat([60, 61, 60, 62], frames))
                self.assertEqual([note.midi for note in notes], [60, 61, 60, 62])
                self.assertEqual([note.startSample for note in notes[1:]],
                                 [round((frames*i*.01-.005)*44100) for i in (1, 2, 3)])

    def test_slide_preserves_all_voiced_time_and_is_reviewable(self):
        t = np.arange(230)*.01
        notes = self.track(np.where(t < 1, 60, np.where(t < 1.3, 60+(t-1)*7/.3, 67)))
        self.assertEqual(notes[0].startSample, 0)
        for first, second in zip(notes, notes[1:]):
            self.assertEqual(first.endSample, second.startSample)
        self.assertTrue(any('UNSTABLE_PITCH_OR_SLIDE' in note.reviewReasons for note in notes))
        self.assertEqual(notes[-1].midi, 67)

    def test_short_and_isolated_voiced_frames_are_not_discarded(self):
        notes = self.track([60, 60, 60, 60], confidence=[0, 1, 0, 1])
        self.assertEqual(len(notes), 2)
        self.assertTrue(all(note.needs_review for note in notes))
        active, evidence = partition_pitch_evidence(notes, 44100)
        self.assertEqual(active, [])
        self.assertEqual([n.id for n in evidence], [n.id for n in notes])
        self.assertTrue(all('INSUFFICIENT_PITCH_SUPPORT' in n.reviewReasons for n in evidence))

    def test_support_gate_keeps_fast_notes_and_never_edits_user_notes(self):
        notes = self.track(np.repeat([60, 62, 64], 6))
        active, evidence = partition_pitch_evidence(notes,44100)
        self.assertEqual(len(active),3)
        self.assertEqual(evidence,[])
        short = notes[0].model_copy(update={'endSample':notes[0].startSample+441,'source':'USER_EDIT'})
        self.assertEqual(partition_pitch_evidence([short],44100),([short],[]))

    def test_silence_cannot_supply_a_global_median_at_note_edges(self):
        notes = self.track([60]*10+[90]*3+[67]*10, confidence=[1]*10+[0]*3+[1]*10)
        self.assertEqual([note.midi for note in notes], [60, 67])
        self.assertEqual([note.pitchCents for note in notes], [0, 0])

    def test_a440_cents_and_audio_timestamps_are_preserved(self):
        notes = self.track([60.23]*10, hop=.013)
        self.assertEqual(notes[0].pitchCents, 23)
        self.assertEqual(notes[0].endSample, round((.117+.0065)*44100))

    def test_invalid_track_rejected_and_nonfinite_frames_unvoiced(self):
        self.assertEqual(segment_notes([], [], [], 0, 44100), [])
        with self.assertRaises(ValueError):
            segment_notes([0, 0], [440, 440], [1, 1], 1, 44100)
        with self.assertRaises(ValueError):
            segment_notes([0], [], [1], 1, 44100)
        self.assertEqual(len(self.track([60, np.nan, 60])), 2)


if __name__ == '__main__':
    unittest.main()
