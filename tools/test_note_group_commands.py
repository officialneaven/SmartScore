import tempfile
import unittest
from pathlib import Path
from session_store import LocalSessionStore, SessionStoreError
from session_portable import versions, restore_version


class NoteGroupTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=LocalSessionStore(Path(self.temp.name)/'sessions');self.sid=self.store.create('Group test')['id']
        self.store.save_project(self.sid,{'revision':1,'source':{'sampleRate':8000,'duration':4},
            'project':{},'notes':[{'id':'a','midi':60,'startSample':1000,'endSample':2000},
                                {'id':'b','midi':60,'startSample':2000,'endSample':3000}],
            'lyricsDocument':{'syllables':[{'id':'w','text':'Em','attachedNoteIds':['a','b']}]}})

    def command(self,action,ids=None,**extra):
        return self.store.apply_command(self.sid,1,'group',{'type':'edit_note_group','payload':{'action':action,'noteIds':ids or ['a','b'],**extra}})

    def test_duration_does_not_change_audio_timing_and_restore_versions(self):
        before=self.store.get(self.sid)['project']
        changed=self.command('duration',kind='eighth')['project']
        self.assertEqual(before['notes'],changed['notes'])
        self.assertEqual(changed['project']['notationOverrides']['durationByNoteId'],{'a':'eighth','b':'eighth'})
        self.assertEqual(len(versions(self.store,self.sid)),2)
        restored=restore_version(self.store,self.sid,1,2,'restore')['project']
        self.assertEqual(restored['revision'],3)
        self.assertEqual(restored['notes'],before['notes'])
        self.assertNotIn('notationOverrides',restored['project'])

    def test_delete_retains_unassigned_words(self):
        project=self.command('delete')['project']
        self.assertEqual(project['notes'],[])
        self.assertEqual(project['lyricsDocument']['syllables'][0]['attachedNoteIds'],[])

    def test_duplicate_no_overlap(self):
        notes=self.command('duplicate')['project']['notes']
        self.assertEqual([(n['startSample'],n['endSample']) for n in notes],[(1000,2000),(2000,3000),(3000,4000),(4000,5000)])
        self.assertEqual(len(set(n['id'] for n in notes)),4)

    def test_duplicate_overlap_rejected_atomically(self):
        with self.assertRaises(SessionStoreError):self.command('duplicate',['a'])
        self.assertEqual(self.store.get(self.sid)['project']['revision'],1)

    def test_tie_and_stale_revision(self):
        value=self.command('tie')['project']
        self.assertEqual(value['project']['notationOverrides']['tiePairs'],[{'fromNoteId':'a','toNoteId':'b'}])
        with self.assertRaises(SessionStoreError):restore_version(self.store,self.sid,1,1,'stale')


if __name__=='__main__':unittest.main()
