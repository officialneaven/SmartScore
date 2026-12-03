import copy
import unittest

import numpy as np

from automatic_score import lyric_document,build_draft
from singing_pitch import arrange_words
from session_store import LocalSessionStore


class SingingPitchTest(unittest.TestCase):
    def setUp(self):
        self.source={'sampleRate':1000,'duration':4,'sha256':'source'}
        self.doc=lyric_document('Em sẽ','qa');self.words=self.doc['syllables']
        self.time=np.arange(0,4,.01)
        self.track={'time':self.time,'freq':np.full(len(self.time),440.),'confidence':np.zeros(len(self.time))}
        self.track['confidence'][(self.time>=.5)&(self.time<1.2)]=.9

    def window(self,i,start,end,status='review'):
        return {'wordId':self.words[i]['id'],'startSample':start,'endSample':end,'sourceHash':'source',
                'sampleRate':1000,'timeDomain':'source','status':status,'confidence':.2 if status=='unresolved' else .9,
                'reasons':['weak_ctc_support'] if status=='unresolved' else []}

    def draft(self,windows,words=None):
        arranged,pitches,extras=arrange_words(self.source,words or self.words,windows,self.track)
        p=build_draft('qa','QA',self.source,self.doc,arranged,pitches,'rmvpe')
        LocalSessionStore._validate_editor_snapshot({},p)
        return p,arranged,pitches,extras

    def test_weak_ctc_does_not_disable_measured_pitch_or_drop_word(self):
        before=copy.deepcopy(self.doc)
        p,arranged,pitches,_=self.draft([self.window(0,550,650,'unresolved'),self.window(1,900,1050)])
        self.assertEqual(len(p['notes']),2)
        self.assertEqual([n['midi'] for n in p['notes']],[69,69])
        self.assertEqual(p['lyricsDocument']['syllables'][0]['review']['status'],'needs_review')
        self.assertIn('approximate_timing',p['lyricsDocument']['syllables'][0]['review']['reasons'])
        self.assertEqual(self.doc,before)
        self.assertLessEqual(arranged[0]['endSample'],arranged[1]['startSample'])
        self.assertTrue(pitches[0]['pitchEvidence']['frames'])

    def test_ctc_peak_width_does_not_become_a_tiny_musical_note(self):
        p,_,_,_=self.draft([self.window(0,700,720,'unresolved')])
        self.assertEqual(len(p['notes']),1)
        self.assertGreater(p['notes'][0]['endSample']-p['notes'][0]['startSample'],100)
        self.assertEqual(len(p['lyricsDocument']['syllables']),2)

    def test_silence_and_distant_voice_never_fill_missing_words(self):
        p,_,_,_=self.draft([self.window(0,2000,2300),self.window(1,2500,2800)])
        self.assertEqual(p['notes'],[])

    def test_broad_or_ambiguous_anchor_cannot_borrow_intro_pitch(self):
        for window in (self.window(0,200,3500,'unresolved'),
                       {**self.window(0,500,1000,'unresolved'),'acousticCore':{'status':'ambiguous'}}):
            p,_,pitches,_=self.draft([window])
            self.assertEqual(p['notes'],[])
            self.assertEqual(pitches[0]['reason'],'ambiguous_word_anchor')
            self.assertEqual(len(p['lyricsDocument']['syllables']),2)
        self.assertEqual(p['autoTranscription']['pendingWords'],2)
        self.track['confidence'][:]=0
        p,_,_,_=self.draft([self.window(0,550,700)])
        self.assertEqual(p['notes'],[])

    def test_overlapping_or_wrong_clock_windows_cannot_claim_pitch(self):
        for windows in ([self.window(0,500,800),self.window(1,750,1000)],
                        [{**self.window(0,500,800),'sourceHash':'wrong'}]):
            p,_,_,_=self.draft(windows)
            self.assertEqual(p['notes'],[])

    def test_humming_contour_kept_without_inventing_extra_words(self):
        self.doc=lyric_document('hmmm','qa');self.words=self.doc['syllables']
        self.track['freq'][self.time>.8]=523.25
        p,_,_,_=self.draft([self.window(0,500,1150)])
        self.assertEqual(len(p['notes']),1)
        word=p['lyricsDocument']['syllables'][0]
        self.assertEqual(word['text'],'hmmm')
        self.assertIn('pitch_varies',word['review']['reasons'])
        self.assertGreater(len(word['acousticEvidence']['pitchEvidence']['frames']),40)

    def test_vocal_extras_are_unlabelled_evidence_not_auto_inserted_lyrics(self):
        p,_,_,extras=self.draft([])
        self.assertEqual(p['notes'],[])
        self.assertEqual(len(extras),1)
        self.assertIsNone(extras[0]['text'])
        self.assertEqual(extras[0]['status'],'needs_review')
        self.assertEqual([w['text'] for w in p['lyricsDocument']['syllables']],['Em','sẽ'])


if __name__=='__main__':unittest.main()
