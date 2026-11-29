import copy
import tempfile
import unittest
from pathlib import Path

from session_store import LocalSessionStore, SessionStoreError
from score_timeline import SampleTempoTimeline


class ChordArrangementTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=LocalSessionStore(Path(self.temp.name))
        self.sid=self.store.create('Chord fixture')['id']
        self.initial={'revision':1,'source':{'sampleRate':48000,'duration':12,'sha256':'fixture'},
                      'analysis':{'manualBpm':120,'meter':'4/4'},
                      'project':{'tempoMap':[{'startSample':0,'bpm':120},{'startSample':240000,'bpm':90}]},
                      'notes':[{'id':'n','startSample':48000,'endSample':60000,'midi':60}],
                      'lyricsText':'Qua','lyricsDocument':{'syllables':[{'id':'w','text':'Qua','attachedNoteIds':['n']}]}}
        self.store.save_project(self.sid,self.initial);self.revision=1
        self.initial=self.store.get(self.sid)['project']

    def command(self,kind,payload):
        result=self.store.apply_command(self.sid,self.revision,f'command-{self.revision}',{'type':kind,'payload':payload})
        self.revision=result['revision'];return result['project']

    def fill(self):
        return self.command('fill_chord_pattern',{'symbols':['C','Am','F','G'],'requestedSample':72000})

    def test_fill_starts_at_cursor_and_spans_tempo_change(self):
        project=self.fill();chords=project['project']['chords']
        self.assertEqual(chords[0]['startSample'],72000) # beat 3, not bar start
        self.assertEqual([c['symbol'] for c in chords],['C','Am','F','G','C'])
        self.assertEqual(chords[-1]['endSample'],576000)
        for first,second in zip(chords,chords[1:]):self.assertEqual(first['endSample'],second['startSample'])
        timeline=SampleTempoTimeline(48000,self.initial['project']['tempoMap'])
        for c in chords[:-1]:self.assertAlmostEqual(timeline.beats_between(c['startSample'],c['endSample']),4,places=4)
        for key in ('notes','source','lyricsDocument','lyricsText'):self.assertEqual(project[key],self.initial[key])

    def test_six_actions_drag_reload_and_undo(self):
        filled=self.fill();chord=filled['project']['chords'][1]
        for side in ('left','right'):
            for blank in (False,True):
                before=self.store.get(self.sid)['project'];count=len(before['project']['chords'])
                project=self.command('insert_chord_slot',{'chordId':chord['id'],'side':side,'symbol':'Dm7','isBlank':blank})
                self.assertEqual(len(project['project']['chords']),count+1)
                self.assertGreater(project['refinedOutput']['timeline']['durationSeconds'],12)
                added=next(c for c in project['project']['chords'] if c['id'] not in {old['id'] for old in before['project']['chords']})
                self.assertEqual(added['isBlank'],blank)
        edited=self.command('update_chord_slot',{'chordId':chord['id'],'symbol':'Fmaj7'})
        self.assertEqual(next(c for c in edited['project']['chords'] if c['id']==chord['id'])['symbol'],'Fmaj7')
        first=edited['project']['chords'][0];moved=self.command('update_chord_slot',{'chordId':first['id'],'requestedSample':96000})
        self.assertEqual(moved['project']['chords'][0]['startSample'],96000)
        self.assertEqual(self.store.get(self.sid)['project']['project']['chords'],moved['project']['chords'])
        deleted=self.command('delete_chord_slot',{'chordId':chord['id']})
        self.assertNotIn(chord['id'],[c['id'] for c in deleted['project']['chords']])
        restored=self.command('replace_project',copy.deepcopy(filled))
        self.assertEqual(restored['project']['chords'],filled['project']['chords'])
        self.assertEqual(restored['source'],self.initial['source'])

    def test_retry_conflict_and_invalid_commands_leave_revision_unchanged(self):
        payload={'symbols':['C'],'requestedSample':0};command={'type':'fill_chord_pattern','payload':payload}
        result=self.store.apply_command(self.sid,1,'retry',command)
        self.assertEqual(result,self.store.apply_command(self.sid,1,'retry',command))
        with self.assertRaises(SessionStoreError) as caught:self.store.apply_command(self.sid,1,'stale',command)
        self.assertEqual(caught.exception.status_code,409)
        for bad in ({'symbols':[],'requestedSample':0},{'symbols':['<script>'],'requestedSample':0},
                    {'symbols':['C'],'requestedSample':-1},{'symbols':['C'],'requestedSample':float('nan')},payload):
            with self.assertRaises(SessionStoreError) as caught:
                self.store.apply_command(self.sid,2,'bad',{'type':'fill_chord_pattern','payload':bad})
            self.assertEqual(caught.exception.status_code,422)
        self.assertEqual(self.store.get(self.sid)['project']['revision'],2)

    def test_six_eight_has_three_quarter_beats_per_slot(self):
        self.initial['analysis']['meter']='6/8';self.store.save_project(self.sid,self.initial)
        project=self.fill()
        self.assertEqual(project['project']['chords'][0]['durationBeats'],3)

    def test_snapshot_cannot_drop_slot_duration_or_duplicate_id(self):
        project=self.fill()
        bad=copy.deepcopy(project);bad['project']['chords'][0]['endSample']=0
        with self.assertRaises(SessionStoreError):self.command('replace_project',bad)
        bad=copy.deepcopy(project);bad['project']['chords'][1]['id']=bad['project']['chords'][0]['id']
        with self.assertRaises(SessionStoreError):self.command('replace_project',bad)

    def test_legacy_promotion_can_save_again_and_keeps_migration_backup(self):
        self.initial['project']['chords']=[{'id':'legacy','symbol':'C','startSample':48000}]
        self.store.save_project(self.sid,self.initial)
        result=self.command('insert_chord_slot',{'chordId':'legacy','side':'right','symbol':'G'})
        self.assertTrue(all(type(c['isBlank']) is bool for c in result['project']['chords']))
        result=self.command('replace_project',result)
        self.assertEqual(result['project']['chords'][0]['id'],'legacy')
        import sqlite3,json
        from contextlib import closing
        db,_=self.store._find(self.sid)
        with closing(sqlite3.connect(db)) as conn:
            rows=conn.execute('SELECT before_json FROM project_migrations').fetchall()
        self.assertEqual(len(rows),1)
        self.assertNotIn('isBlank',json.loads(rows[0][0])['project']['chords'][0])

    def test_previously_saved_broken_slot_recovers_on_next_save(self):
        self.initial['project']['chords']=[{'id':'broken','symbol':'Am7','startSample':48000,
            'endSample':144000,'durationBeats':4,'arrangementVersion':1,'isBlank':None}]
        self.store.save_project(self.sid,self.initial)
        saved=self.command('replace_project',self.store.get(self.sid)['project'])
        self.assertIs(saved['project']['chords'][0]['isBlank'],False)
        self.assertEqual(saved['project']['chords'][0]['symbol'],'Am7')

    def test_new_invalid_flags_are_not_coerced_and_transaction_rolls_back(self):
        project=self.fill()
        for value in (None,'false',0):
            bad=copy.deepcopy(project);bad['project']['chords'][0]['isBlank']=value
            with self.assertRaisesRegex(SessionStoreError,'isBlank'):
                self.command('replace_project',bad)
        self.assertEqual(self.store.get(self.sid)['project']['revision'],self.revision)

    def test_overlap_and_blank_with_symbol_are_rejected(self):
        project=self.fill()
        bad=copy.deepcopy(project);bad['project']['chords'][1]['startSample']-=1
        with self.assertRaisesRegex(SessionStoreError,'overlaps'):self.command('replace_project',bad)
        bad=copy.deepcopy(project);bad['project']['chords'][0]['isBlank']=True
        with self.assertRaisesRegex(SessionStoreError,'blank slot'):self.command('replace_project',bad)

    def test_ambiguous_legacy_chord_not_silently_erased(self):
        self.initial['project']['chords']=[{'id':'unknown','symbol':'','startSample':48000}]
        self.store.save_project(self.sid,self.initial)
        with self.assertRaises(SessionStoreError):
            self.command('insert_chord_slot',{'chordId':'unknown','side':'right','symbol':'G'})
        self.assertEqual(self.store.get(self.sid)['project']['revision'],1)

if __name__=='__main__':unittest.main()
