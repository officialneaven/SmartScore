import copy
import unittest

from chord_candidates import build_candidates, chord_symbol
from chord_arrangement import apply_chord_command, validate_chord_slots
from pitch_review import review_pitch_events
from schemas import SheetSage2Response, SheetSage2Note, SheetSage2Chord, SheetSage2Beat
from sheetsage2_adapter import offset_chunk_response


class AnalysisReviewTest(unittest.TestCase):
    def fixture(self):
        return {'source':{'sampleRate':44100,'duration':10},'analysis':{'manualBpm':120},
                'project':{'tempoMap':[{'startSample':0,'bpm':120}]},
                'notes':[{'id':'fragment','startSample':44100,'endSample':44541,'midi':60,'source':'STEM_ANALYSIS'},
                         {'id':'normal','startSample':50000,'endSample':60000,'midi':60,'source':'STEM_ANALYSIS'},
                         {'id':'manual','startSample':70000,'endSample':70441,'midi':60,'source':'USER_EDIT'}],
                'lyricsDocument':{'syllables':[{'id':'word','text':'Không','attachedNoteIds':['fragment']}]}}

    def test_quarantine_preserves_evidence_words_and_user_notes_then_restores(self):
        p=self.fixture();before=copy.deepcopy(p)
        review_pitch_events(p,{'action':'quarantine'})
        self.assertEqual([n['id'] for n in p['notes']],['normal','manual'])
        self.assertEqual(p['pitchEvidence'][0]['id'],'fragment')
        self.assertEqual(p['lyricsDocument']['syllables'][0]['text'],'Không')
        self.assertEqual(p['lyricsDocument']['syllables'][0]['attachedNoteIds'],[])
        review_pitch_events(p,{'action':'quarantine'})
        self.assertEqual(len(p['pitchEvidence']),1)
        review_pitch_events(p,{'action':'restore','noteId':'fragment'})
        self.assertEqual(p['pitchEvidence'],[])
        self.assertEqual(p['lyricsDocument']['syllables'][0]['attachedNoteIds'],['fragment'])
        self.assertEqual(p['source'],before['source'])
        self.assertEqual(p['notes'][1:],before['notes'][1:])

    def test_restore_does_not_replace_a_word_user_relinked(self):
        p=self.fixture();review_pitch_events(p,{'action':'quarantine'})
        p['lyricsDocument']['syllables'][0]['attachedNoteIds']=['normal']
        review_pitch_events(p,{'action':'restore','noteId':'fragment'})
        self.assertEqual(p['lyricsDocument']['syllables'][0]['attachedNoteIds'],['normal'])

    def test_chunk_offsets_rescale_every_timing_field_without_mutating_input(self):
        response=SheetSage2Response(duration_seconds=2,sample_rate=24000,
            melody_notes=[SheetSage2Note(startSample=24000,endSample=36000,midi=60)],
            chord_changes=[SheetSage2Chord(startSample=24000,symbol='D:min7')],
            beats=[SheetSage2Beat(time=1)])
        projected=offset_chunk_response(response,441000,44100)
        self.assertEqual(projected.melody_notes[0].startSample,485100)
        self.assertEqual(projected.melody_notes[0].endSample,507150)
        self.assertEqual(projected.chord_changes[0].startSample,485100)
        self.assertEqual(projected.beats[0].time,11)
        self.assertEqual(response.melody_notes[0].startSample,24000)

    def test_chords_keep_measured_phase_and_unverified_status_after_drag(self):
        p=self.fixture();report={'sampleRate':44100,'sourceHash':'source','engine':'test','segments':[
            {'startSample':44100,'endSample':132300,'rawSymbol':'D:min7'},
            {'startSample':132300,'endSample':220500,'rawSymbol':'G:min7'}]}
        chords,unknown=build_candidates(p,report);p['project']['chords']=chords
        self.assertFalse(unknown);self.assertEqual(chords[0]['symbol'],'Dm7')
        self.assertEqual(chords[0]['startSample'],44100);validate_chord_slots(p)
        apply_chord_command(p,{'type':'update_chord_slot','payload':{'chordId':chords[0]['id'],'requestedSample':50000,'flowing':True}})
        self.assertTrue(all(c['needs_review'] and not c['authoritative'] for c in p['project']['chords']))
        with self.assertRaises(ValueError):chord_symbol('C:unknown')
        self.assertEqual(chord_symbol('N'),'')
        self.assertEqual(chord_symbol('A:7/5'),'A7/E')
        self.assertEqual(chord_symbol('C:maj7/7'),'Cmaj7/B')
        self.assertEqual(chord_symbol('D:sus4(b7)'),'D7sus4')


if __name__=='__main__':unittest.main()
