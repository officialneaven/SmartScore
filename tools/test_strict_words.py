"""Strict mode regression across persistence paths; fixtures only."""
import copy
import tempfile
import unittest
from pathlib import Path
from contextlib import closing

from session_store import LocalSessionStore, SessionStoreError
from session_portable import restore_version
from refined_output import build_refined_output


def fixture():
    return {'revision': 1, 'source': {'sampleRate': 1000, 'duration': 10},
            'project': {'editorMode': 'strict', 'title': 'Strict QA', 'bpm': 120,
                        'chords': [{'id': 'c', 'symbol': 'C', 'startSample': 100,
                                    'endSample': 2100, 'isBlank': False, 'anchorNoteId': 'a'}]},
            'notes': [{'id': 'a', 'startSample': 1000, 'endSample': 1400, 'midi': 60},
                      {'id': 'b', 'startSample': 2000, 'endSample': 2400, 'midi': 62}],
            'lyricsDocument': {'syllables': [
                {'id': 'w1', 'text': 'Em', 'attachedNoteIds': ['a']},
                {'id': 'w2', 'text': 'sẽ', 'attachedNoteIds': ['b']},
                {'id': 'placeholder', 'kind': 'PLACEHOLDER', 'attachedNoteIds': []}]}}


class StrictWordsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.store = LocalSessionStore(Path(self.tmp.name))
        self.sid = self.store.create('Strict QA')['id']
        self.store.save_project(self.sid, fixture())

    def rejected(self, command):
        before = self.store.get(self.sid)['project']
        with self.assertRaises(SessionStoreError) as caught:
            self.store.apply_command(self.sid, before['revision'], 'bad', command)
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(self.store.get(self.sid)['project'], before)

    def test_generic_note_update_cannot_bypass_overlap_or_lyric_order(self):
        self.rejected({'type': 'update_note', 'payload': {'noteId': 'a', 'changes': {'endSample': 2001}}})
        self.rejected({'type': 'update_note', 'payload': {'noteId': 'a', 'changes': {'startSample': 3000, 'endSample': 3500}}})

    def test_note_group_destructive_operations_reject_without_revision(self):
        for action in ('split', 'duplicate', 'merge', 'delete', 'extend'):
            with self.subTest(action=action):
                self.rejected({'type': 'edit_note_group', 'payload': {'action': action, 'noteIds': ['a']}})

    def test_invalid_links_order_ids_and_placeholders_reject(self):
        variants = []
        p=fixture();p['lyricsDocument']['syllables'][1]['attachedNoteIds']=['a'];variants.append(p)
        p=fixture();p['lyricsDocument']['syllables'][1]['attachedNoteIds']=['missing'];variants.append(p)
        p=fixture();p['lyricsDocument']['syllables'][0]['attachedNoteIds']=['a','b'];variants.append(p)
        p=fixture();p['lyricsDocument']['syllables'][2]['attachedNoteIds']=['a'];variants.append(p)
        p=fixture();p['notes'][0]['lyricSyllableIds']=['w2'];variants.append(p)
        p=fixture();p['lyricsDocument']['syllables'][1]['id']='w1';variants.append(p)
        p=fixture();p['notes'][0]['endSample']=1000;variants.append(p)
        p=fixture();p['lyricsDocument']['sections']=[{'id':'s','phraseIds':['p']}];p['lyricsDocument']['phrases']=[{'id':'p','syllableIds':['w2','w1']}];variants.append(p)
        for p in variants:
            with self.subTest(project=p):
                self.rejected({'type':'replace_project','payload':p})

    def test_put_cannot_bypass_strict_validation_or_disable_mode(self):
        for invalid in ('overlap','disable'):
            p=fixture()
            if invalid=='overlap':p['notes'][0]['endSample']=2001
            else:p['project'].pop('editorMode')
            with self.assertRaises(SessionStoreError):self.store.save_project(self.sid,p)
        self.assertEqual(self.store.get(self.sid)['project']['revision'],1)

    def test_pitch_move_and_resize_keep_chords_and_save_reload(self):
        before=self.store.get(self.sid)['project']
        result=self.store.apply_command(self.sid,1,'move',{'type':'move_note_flow','payload':{
            'noteId':'a','requestedSample':1200,'flowing':False,'midi':64}})
        self.assertEqual(result['project']['project']['chords'],before['project']['chords'])
        self.assertEqual(self.store.get(self.sid)['project']['notes'][0]['midi'],64)
        self.store.apply_command(self.sid,2,'resize',{'type':'move_note_flow','payload':{
            'noteId':'a','requestedEndSample':1600,'flowing':False}})
        self.assertEqual(self.store.get(self.sid)['project']['notes'][0]['endSample'],1625)
        self.assertEqual(restore_version(self.store,self.sid,1,3,'undo')['project']['notes'],before['notes'])

    def test_strict_downgrade_needs_saved_version_recovery(self):
        legacy=fixture();legacy['project'].pop('editorMode')
        sid=self.store.create('Legacy QA')['id'];self.store.save_project(sid,legacy)
        self.store.apply_command(sid,1,'strict',{'type':'replace_project','payload':fixture()})
        with self.assertRaises(SessionStoreError):
            self.store.apply_command(sid,2,'disable',{'type':'replace_project','payload':legacy})
        restored=restore_version(self.store,sid,1,2,'recovery')
        self.assertNotIn('editorMode',restored['project']['project'])
        self.assertEqual(restore_version(self.store,sid,1,2,'recovery'),restored)

    def test_restore_legacy_command_history_when_version_row_missing(self):
        self.store.apply_command(self.sid,1,'pitch',{'type':'update_note','payload':{'noteId':'a','changes':{'midi':65}}})
        self.store.apply_command(self.sid,2,'pitch-next',{'type':'update_note','payload':{'noteId':'a','changes':{'midi':67}}})
        db,_=self.store._find(self.sid)
        with closing(self.store._connect(db)) as conn:
            conn.execute('DELETE FROM project_versions WHERE revision=2');conn.commit()
        restored=restore_version(self.store,self.sid,2,3,'restore-command-only')
        self.assertEqual(restored['project']['notes'][0]['midi'],65)

    def test_refined_chord_bar_uses_chord_time_not_legacy_note_anchor(self):
        p=fixture();p['notes'][0].update(startSample=4000,endSample=4400)
        p['notes'][1].update(startSample=5000,endSample=5400)
        first=build_refined_output(p)
        p['notes'][0].update(startSample=6000,endSample=6400)
        second=build_refined_output(p)
        def chord_bars(value):
            return [bar['index'] for bar in value['timeline']['bars'] if 'c' in bar.get('chordIds',[])]
        self.assertEqual(chord_bars(first),chord_bars(second))


if __name__ == '__main__':
    unittest.main()
