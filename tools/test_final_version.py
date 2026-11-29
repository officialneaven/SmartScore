import copy
import json
import sqlite3
import unittest
from contextlib import closing
from tools import test_chord_arrangement as fixtures
from session_store import SessionStoreError


class FinalVersionTest(unittest.TestCase):
    setUp = fixtures.ChordArrangementTest.setUp
    command = fixtures.ChordArrangementTest.command

    def test_final_is_immutable_and_edits_return_to_draft(self):
        project=self.command('finalize_project',{'reviewed':True})
        self.assertTrue(self.store.list()[0]['finalized'])
        # An autosave with no musical changes does not remove final status.
        project=self.command('replace_project',project)
        self.assertTrue(self.store.list()[0]['finalized'])
        project['notes'][0]['midi']=61
        self.command('replace_project',project)
        self.assertFalse(self.store.list()[0]['finalized'])
        db,_=self.store._find(self.sid)
        with closing(sqlite3.connect(db)) as conn:
            rows=conn.execute('SELECT project_json FROM project_final_versions').fetchall()
        self.assertEqual(len(rows),1)
        self.assertEqual(json.loads(rows[0][0])['notes'][0]['midi'],60)

    def test_finalize_requires_review_and_nonoverlapping_notes(self):
        with self.assertRaises(SessionStoreError):self.command('finalize_project',{})
        overlap=copy.deepcopy(self.initial);overlap['notes'].append({'id':'overlap','midi':70,'startSample':49000,'endSample':61000})
        self.store.save_project(self.sid,overlap)
        with self.assertRaisesRegex(SessionStoreError,'overlap'):self.command('finalize_project',{'reviewed':True})
        self.assertEqual(self.store.get(self.sid)['project']['revision'],1)

    def test_snapshot_cannot_forge_final_status(self):
        candidate=copy.deepcopy(self.initial)
        candidate['finalization']={'revision':2,'contentHash':self.store._score_content_hash(candidate)}
        self.command('replace_project',candidate)
        self.assertFalse(self.store.list()[0]['finalized'])

    def test_finalize_retry_does_not_create_another_version(self):
        command={'type':'finalize_project','payload':{'reviewed':True}}
        saved=self.store.apply_command(self.sid,1,'same-final',command)
        self.assertEqual(saved,self.store.apply_command(self.sid,1,'same-final',command))
        db,_=self.store._find(self.sid)
        with closing(sqlite3.connect(db)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM project_final_versions').fetchone()[0],1)
