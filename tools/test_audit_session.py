from contextlib import closing
import hashlib
import json
import sqlite3
import tempfile
import unittest
import wave
from pathlib import Path

from tools.audit_session import audit_session, read_database_project


class AuditSessionTest(unittest.TestCase):
    def test_reads_committed_wal_without_changing_source_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / 'session.sqlite3'
            with closing(sqlite3.connect(db)) as connection:
                connection.execute('PRAGMA journal_mode=WAL')
                connection.execute('CREATE TABLE session_info(session_id TEXT, project_json TEXT)')
                connection.commit()
                connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                connection.execute('INSERT INTO session_info VALUES (?,?)', ('fixture', '{"revision":2}'))
                connection.commit()
                before = {p.name: p.read_bytes() for p in db.parent.iterdir()}
                self.assertEqual(read_database_project(db, 'fixture'), {'revision': 2})
                self.assertEqual(before, {p.name: p.read_bytes() for p in db.parent.iterdir()})

    def test_reports_missing_link_and_outside_audio_without_modification(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / '.scorelocal').mkdir()
            audio = folder / 'audio.wav'
            with wave.open(str(audio), 'wb') as stream:
                stream.setparams((2, 2, 1000, 0, 'NONE', 'not compressed'))
                stream.writeframes(bytes(4000))
            project = {'revision': 1, 'source': {'sampleRate': 1000, 'duration': 1},
                       'project': {'bpm': 120, 'meter': '4/4'},
                       'notes': [{'id': 'n1', 'startSample': 100, 'endSample': 200, 'midi': 60},
                                 {'id': 'n2', 'startSample': 800, 'endSample': 1200, 'midi': 62}],
                       'lyricsDocument': {'syllables': [
                           {'id': 'w1', 'text': 'Tim', 'attachedNoteIds': ['n1']},
                           {'id': 'w2', 'text': 'em', 'attachedNoteIds': ['missing']},
                           {'id': 'w3', 'text': 'thoi', 'attachedNoteIds': ['n2']}]}}
            (folder / 'project.json').write_text(json.dumps(project), encoding='utf-8')
            manifest = {'sessionId': 'fixture', 'inputs': {'audio': {'path': 'audio.wav'}}}
            (folder / '.scorelocal/session.json').write_text(json.dumps(manifest), encoding='utf-8')
            with closing(sqlite3.connect(folder / 'session.sqlite3')) as connection:
                connection.execute('CREATE TABLE session_info(session_id TEXT, project_json TEXT)')
                connection.execute('INSERT INTO session_info VALUES (?,?)', ('fixture', json.dumps(project)))
                connection.commit()
            def hashes():
                return {str(f.relative_to(folder)): hashlib.sha256(f.read_bytes()).hexdigest()
                        for f in folder.rglob('*') if f.is_file()}
            before = hashes()
            report = audit_session(folder)
            self.assertEqual(report, audit_session(folder))
            self.assertEqual(before, hashes())
            self.assertEqual(report['audio']['frameCount'], 1000)
            self.assertEqual(report['audio']['durationSeconds'], 1)
            self.assertIn({'code': 'missing_note_link', 'field': 'lyricsDocument.syllables',
                           'id': 'w2', 'noteId': 'missing'}, report['issues'])
            self.assertIn({'code': 'note_outside_audio', 'field': 'notes', 'id': 'n2',
                           'startSample': 800, 'endSample': 1200, 'audioEndSample': 1000}, report['issues'])


if __name__ == '__main__':
    unittest.main()
