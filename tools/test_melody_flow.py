import copy
import unittest
from tools import test_chord_arrangement as fixtures
from session_store import SessionStoreError
from melody_commands import overlaps


class MelodyFlowTest(unittest.TestCase):
    setUp=fixtures.ChordArrangementTest.setUp
    command=fixtures.ChordArrangementTest.command

    def setup_notes(self):
        p=copy.deepcopy(self.initial)
        p['notes']=[{'id':f'n{i}', 'midi':60+i, 'startSample':start, 'endSample':start+24000}
                    for i,start in enumerate([48000,96000,144000])]
        p['lyricsDocument']['syllables'][0].update(attachedNoteIds=['n1'],targetSample=96000)
        p['lyricTimingAnchors']={'items':[{'lyricIndex':0,'start':2.,'end':2.4}]}
        self.store.save_project(self.sid,p)
        return self.store.get(self.sid)['project']

    def test_flow_moves_followers_and_links_but_preserves_asr(self):
        original=self.setup_notes()
        p=self.command('move_note_flow',{'noteId':'n1','requestedSample':108000,'midi':67})
        self.assertEqual([n['startSample'] for n in p['notes']],[48000,108000,156000])
        self.assertEqual(p['notes'][1]['midi'],67)
        self.assertEqual(p['lyricsDocument']['syllables'][0]['targetSample'],108000)
        for key in ['source','lyricTimingAnchors']:self.assertEqual(p[key],original[key])
        self.command('replace_project',original)
        self.assertEqual([n['startSample'] for n in self.store.get(self.sid)['project']['notes']],[48000,96000,144000])

    def test_flow_off_and_invalid_move_rolls_back(self):
        self.setup_notes()
        p=self.command('move_note_flow',{'noteId':'n1','requestedSample':108000,'flowing':False})
        self.assertEqual(p['notes'][2]['startSample'],144000)
        for value in [140000,-1000,600000]:
            with self.assertRaises(SessionStoreError):self.command('move_note_flow',{'noteId':'n1','requestedSample':value,'flowing':False})
            self.assertEqual(self.store.get(self.sid)['project']['revision'],2)

    def test_resize_snaps_and_pushes_followers(self):
        self.setup_notes()
        p=self.command('move_note_flow',{'noteId':'n1','requestedEndSample':131000})
        self.assertEqual(p['notes'][1]['endSample'],132000) # quarter beat = 6000 samples
        self.assertEqual(p['notes'][2]['startSample'],156000)

    def test_trim_is_explicit_and_final_can_save(self):
        p=self.setup_notes();p['notes'][0]['endSample']=150000
        self.store.save_project(self.sid,p)
        with self.assertRaises(SessionStoreError):self.command('finalize_project',{'reviewed':True})
        with self.assertRaises(SessionStoreError):self.command('trim_note_overlaps',{})
        p=self.command('trim_note_overlaps',{'reviewed':True})
        self.assertFalse(overlaps(p['notes']))
        self.command('finalize_project',{'reviewed':True})
        self.assertTrue(self.store.list()[0]['finalized'])

    def test_blank_at_fractional_beat_retains_contiguous_slots(self):
        p=copy.deepcopy(self.initial);p['source'].update(sampleRate=44100,duration=40)
        p['analysis']['manualBpm']=86;p['project']['tempoMap']=[{'startSample':0,'bpm':86}]
        self.store.save_project(self.sid,p)
        p=self.command('fill_chord_pattern',{'symbols':['C#m7','F#','D#m7','G#m7'],'requestedSample':137768})
        before=copy.deepcopy(p['project']['chords']);target=before[4]
        p=self.command('insert_chord_slot',{'chordId':target['id'],'side':'left','isBlank':True})
        after=p['project']['chords'];self.assertTrue(after[4]['isBlank'])
        self.assertEqual(after[5]['id'],target['id'])
        self.assertEqual([c['symbol'] for c in after[5:9]],['C#m7','F#','D#m7','G#m7'])
        for a,b in zip(after,after[1:]):self.assertEqual(a['endSample'],b['startSample'])
        self.assertAlmostEqual(after[5]['startBeat']-target['startBeat'],4)
        self.command('replace_project',p)

    def test_chord_flow_off_rejects_next_overlap(self):
        p=self.command('fill_chord_pattern',{'symbols':['C','G'],'requestedSample':72000})
        c=p['project']['chords'][0]
        with self.assertRaises(SessionStoreError):self.command('update_chord_slot',{'chordId':c['id'],'requestedSample':c['startSample']+6000,'flowing':False})
