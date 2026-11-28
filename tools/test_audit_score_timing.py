import hashlib
import json
import math
import sqlite3
import struct
import tempfile
import unittest
import wave
from contextlib import closing
from pathlib import Path

from tools.audit_score_timing import audit_score_timing


class TimingAuditTest(unittest.TestCase):
    def test_audio_energy_and_word_delta_are_reported_without_writing_session(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / ".scorelocal").mkdir()
            audio = folder / "voice.wav"
            rate = 8000
            samples = [int(12000 * math.sin(2 * math.pi * 440 * frame / rate))
                       if 4000 <= frame < 6000 else 0 for frame in range(rate * 2)]
            with wave.open(str(audio), "wb") as stream:
                stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
                stream.writeframes(struct.pack(f"<{len(samples)}h", *samples))
            audio_hash = hashlib.sha256(audio.read_bytes()).hexdigest()
            project = {
                "id": "fixture", "sessionId": "fixture", "revision": 2,
                "source": {"sampleRate": rate, "duration": 2, "sha256": audio_hash},
                "analysis": {"manualBpm": 120, "meter": "4/4"},
                "project": {"tempoMap": [{"startSample": 0, "bpm": 120}]},
                "notes": [
                    {"id": "n1", "midi": 69, "startSample": 4000, "endSample": 6000},
                    {"id": "n2", "midi": 69, "startSample": 8000, "endSample": 10000},
                ],
                "lyricsText": "Qua Pho",
                "lyricsDocument": {"syllables": [
                    {"id": "w1", "text": "Qua", "attachedNoteIds": ["n1"],
                     "targetSample": 4000},
                    {"id": "w2", "text": "Pho", "attachedNoteIds": ["n2"],
                     "targetSample": 4000},
                ]},
            }
            (folder / "project.json").write_text(json.dumps(project), encoding="utf-8")
            (folder / ".scorelocal" / "session.json").write_text(json.dumps({
                "sessionId": "fixture", "inputs": {"audio": {"path": "voice.wav"}},
            }), encoding="utf-8")
            with closing(sqlite3.connect(folder / "session.sqlite3")) as connection:
                connection.execute("CREATE TABLE session_info(session_id TEXT, project_json TEXT)")
                connection.execute("INSERT INTO session_info VALUES (?, ?)",
                                   ("fixture", json.dumps(project)))
                connection.commit()

            def file_hashes():
                return {str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in folder.rglob("*") if path.is_file()}

            before = file_hashes()
            report = audit_score_timing(folder)
            self.assertEqual(before, file_hashes())
            self.assertEqual(report["source"]["sha256"], audio_hash)
            self.assertEqual(report["score"]["barCount"], 1)
            self.assertGreater(report["notes"][0]["rmsAfterDbfs"], -30)
            self.assertLess(report["notes"][1]["rmsAfterDbfs"], -100)
            self.assertEqual(report["words"][1]["targetToNoteDeltaMs"], 500)
            reasons = {item["reason"] for item in report["reviewQueue"]}
            self.assertIn("LOW_ENERGY_AT_MIDI_ATTACK", reasons)
            self.assertIn("WORD_TARGET_DIFFERS_FROM_LINKED_ATTACK", reasons)
            audio.write_bytes(audio.read_bytes() + b"changed")
            with self.assertRaisesRegex(ValueError, "Audio hash differs"):
                audit_score_timing(folder)

    def test_snapshot_mismatch_blocks_an_audit(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "project.json").write_text('{"revision": 2}', encoding="utf-8")
            with closing(sqlite3.connect(folder / "session.sqlite3")) as connection:
                connection.execute("CREATE TABLE session_info(session_id TEXT, project_json TEXT)")
                connection.execute("INSERT INTO session_info VALUES (?, ?)",
                                   (folder.name, '{"revision": 1}'))
                connection.commit()
            with self.assertRaisesRegex(ValueError, "snapshot differ"):
                audit_score_timing(folder)


if __name__ == "__main__":
    unittest.main()
