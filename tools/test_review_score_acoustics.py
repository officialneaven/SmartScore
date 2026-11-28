import gzip
import hashlib
import json
import sqlite3
import tempfile
import unittest
import wave
from contextlib import closing
from pathlib import Path

import numpy as np

from tools.review_score_acoustics import (
    DECODE_RATE, acoustic_frames, check_output, choose_review_notes, write_packet,
)


class AcousticReviewTest(unittest.TestCase):
    def test_silence_and_quiet_tone_never_claim_pitch(self):
        t = np.arange(DECODE_RATE) / DECODE_RATE
        for signal in (np.zeros(DECODE_RATE), 1e-5 * np.sin(2 * np.pi * 440 * t)):
            frames = acoustic_frames(signal, 0, 1, -58)
            self.assertTrue(frames)
            self.assertTrue(all(f["pitchCandidateHz"] is None for f in frames))

    def test_tone_pitch_and_known_attack_preserve_absolute_time(self):
        t = np.arange(2 * DECODE_RATE) / DECODE_RATE
        signal = np.where(t >= .8, .4 * np.sin(2 * np.pi * 440 * t), 0)
        frames = acoustic_frames(signal, .5, 1.5, -58)
        stable = [f["pitchCandidateHz"] for f in frames if 1 < f["audioSeconds"] < 1.4]
        self.assertTrue(stable)
        self.assertTrue(all(abs(hz - 440) < 2 for hz in stable))
        peak = max(frames, key=lambda f: f["spectralFlux"] or 0)
        self.assertLessEqual(abs(peak["audioSeconds"] - .8), .02)
        self.assertEqual(frames[0]["audioSeconds"], .5)

    def test_noise_is_not_generally_periodic_and_eof_is_unpadded(self):
        noise = np.random.default_rng(42).normal(0, .1, DECODE_RATE)
        frames = acoustic_frames(noise, 0, 1, -58)
        self.assertTrue(all(f["pitchCandidateHz"] is None for f in frames))
        self.assertEqual(acoustic_frames(np.zeros(80), 0, .01, -58), [])
        self.assertLessEqual(frames[-1]["audioSeconds"], .98)
        for start, end in ((-1, 1), (0, 2), (.5, .4), (0, float("nan"))):
            with self.assertRaises(ValueError):
                acoustic_frames(noise, start, end, -58)

    def test_selection_keeps_flags_and_deduplicates_notes(self):
        notes = [{"noteId": str(i), "audioStartSeconds": i, "audioStartSample": i * 8000} for i in range(50)]
        audit = {"notes": notes, "words": [], "reviewQueue": [
            {"noteId": "4", "reason": "LOW"}, {"noteId": "4", "reason": "WORD"},
            {"noteId": "7", "reason": "SHARED"}]}
        selected = choose_review_notes(audit, 20)
        self.assertEqual(len(selected), 20)
        by_id = {n["noteId"]: n for n in selected}
        self.assertEqual(len(by_id), 20)
        self.assertTrue({"0", "49", "4", "7"} <= by_id.keys())
        self.assertEqual(by_id["4"]["reviewReasons"], ["LOW", "WORD"])
        self.assertGreaterEqual(len(choose_review_notes(audit, 1)), 4)

    def test_packet_is_read_only_offset_aware_and_labels_stay_pending(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            session = root / "sessions" / "fixture"
            session.mkdir(parents=True)
            (session / ".scorelocal").mkdir()
            t = np.arange(2 * DECODE_RATE) / DECODE_RATE
            pcm = (np.where((t >= .7) & (t < 1), .3 * np.sin(2 * np.pi * 440 * t), 0) * 32767).astype("<i2")
            with wave.open(str(session / "voice.wav"), "wb") as stream:
                stream.setparams((1, 2, DECODE_RATE, 0, "NONE", "not compressed"))
                stream.writeframes(pcm.tobytes())
            project = {"id": "fixture", "sessionId": "fixture", "revision": 2,
                       "source": {"sampleRate": DECODE_RATE, "duration": 2,
                                  "sha256": hashlib.sha256((session / "voice.wav").read_bytes()).hexdigest()},
                       "scoreAudioOffsetSamples": 1600,
                       "analysis": {"manualBpm": 120, "meter": "4/4"},
                       "project": {"tempoMap": [{"startSample": 0, "bpm": 120}]},
                       "notes": [{"id": "n1", "midi": 69, "startSample": 4000, "endSample": 6400}]}
            (session / "project.json").write_text(json.dumps(project), encoding="utf-8")
            (session / ".scorelocal" / "session.json").write_text(json.dumps({
                "inputs": {"audio": {"path": "voice.wav"}}}), encoding="utf-8")
            with closing(sqlite3.connect(session / "session.sqlite3")) as connection:
                connection.execute("CREATE TABLE session_info(session_id TEXT, project_json TEXT)")
                connection.execute("INSERT INTO session_info VALUES (?, ?)", ("fixture", json.dumps(project)))
                connection.commit()
            def hashes():
                return {p.relative_to(session): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in session.rglob("*") if p.is_file()}
            before = hashes()
            output = root / "review"
            packet = write_packet(session, output, 1)
            self.assertEqual(before, hashes())
            self.assertEqual(packet["entries"][0]["note"]["audioStartSeconds"], .7)
            self.assertEqual(packet["humanReviewedCount"], 0)
            self.assertIsNone(packet["entries"][0]["humanReview"]["audioOnsetSample"])
            saved = json.loads(gzip.decompress((output / "review.json.gz").read_bytes()))
            self.assertEqual(packet, saved)
            self.assertGreater((output / "01.png").stat().st_size, 1000)
            with wave.open(str(output / "01.wav")) as stream:
                self.assertEqual(stream.getframerate(), DECODE_RATE)
                self.assertEqual(stream.getnframes(), len(pcm))
            with self.assertRaisesRegex(ValueError, "already exists"):
                write_packet(session, output, 1)
            with self.assertRaisesRegex(ValueError, "outside"):
                check_output(session, session / "review")
            with self.assertRaisesRegex(ValueError, "outside"):
                check_output(session, session.parent / "other-session")


if __name__ == "__main__":
    unittest.main()
