import copy
import unittest
import numpy as np

from word_forced_alignment import align_words,ctc_path,transcript_tokens,lyrics_digest,acoustic_core


class ForcedAlignmentTest(unittest.TestCase):
    def test_distant_weak_intro_consonant_does_not_own_word_onset(self):
        centers=np.array([6.,24.18,24.20]);path=np.array([1,3,5]);labels=np.array([0,1,2])
        probs=np.array([[.15,.001,.001],[.001,.006,.001],[.001,.001,.96]])
        core,evidence=acoustic_core(np.arange(3),path,labels,np.log(probs),centers,{'text':'Lần'})
        self.assertEqual(list(core),[1,2]);self.assertEqual(evidence['status'],'localized')
        self.assertEqual(evidence['originalStartSeconds'],6.)

    def test_disconnected_weak_tokens_are_ambiguous_not_guessed(self):
        core,evidence=acoustic_core(np.arange(2),np.array([1,3]),np.array([0,1]),
                                   np.log(np.array([[.007,.001],[.001,.04]])),np.array([109.,111.]),{'text':'Lá'})
        self.assertEqual(list(core),[0,1]);self.assertEqual(evidence['status'],'ambiguous')

    def test_sustained_vowel_and_explicit_humming_are_not_trimmed(self):
        positions=np.arange(100);path=np.ones(100,dtype=int);labels=np.array([0])
        probs=np.log(np.full((100,1),.9))
        core,evidence=acoustic_core(positions,path,labels,probs,np.arange(100)*.02,{'text':'ai'})
        self.assertEqual(len(core),100);self.assertIsNone(evidence)
        core,evidence=acoustic_core(np.arange(2),np.array([1,3]),np.array([0,1]),
                                   np.log(np.array([[.01,.001],[.001,.9]])),np.array([268.,272.]),{'text':'hmm..hmm..'})
        self.assertEqual(list(core),[0,1]);self.assertIsNone(evidence)

    def test_locked_transcript_keeps_repeated_words_and_audio_padding(self):
        vocab={'a':0,'|':1,'<pad>':2};words=[{'id':'w1','text':'A'},{'id':'w2','text':'a'}]
        labels,owners=transcript_tokens(words,vocab)
        sequence=[2]*5+[0]*4+[2]*3+[1]*2+[2]*3+[0]*4+[2]*5
        probs=np.full((len(sequence),3),.005)
        probs[np.arange(len(sequence)),sequence]=.99
        before=copy.deepcopy(words)
        result=align_words(np.log(probs),np.arange(len(sequence))*.02+.01,words,vocab,2,
                           {'sampleRate':48000,'duration':1,'sha256':'audio'},'pinned')
        self.assertEqual(words,before)
        a,b=result['windows'];self.assertEqual(a['startSample'],4800)
        self.assertLessEqual(a['endSample'],b['startSample'])
        self.assertEqual([w['wordId'] for w in result['windows']],['w1','w2'])
        self.assertTrue(all(w['status']=='review' for w in result['windows']))
        self.assertEqual(owners,[0,None,1]);self.assertEqual(list(labels),[0,1,0])

    def test_repeat_char_requires_blank_and_cannot_skip_tokens(self):
        probs=np.log(np.array([[.9,.1],[.1,.9],[.9,.1]]))
        path=ctc_path(probs,np.array([0,0]),1)
        self.assertEqual(list(path),[1,2,3])
        with self.assertRaises(ValueError):ctc_path(probs[:2],np.array([0,0]),1)

    def test_user_pronunciation_does_not_change_lyrics_digest_or_ids(self):
        vocab={'n':0,'ă':1,'m':2,'|':3};words=[{'id':'five','text':'5'}]
        before=lyrics_digest(words)
        with self.assertRaises(ValueError):transcript_tokens(words,vocab)
        labels,owners=transcript_tokens(words,vocab,{'five':'năm'})
        self.assertEqual(list(labels),[0,1,2]);self.assertEqual(owners,[0,0,0])
        self.assertEqual(lyrics_digest(words),before)
        with self.assertRaises(ValueError):transcript_tokens(words,vocab,{'missing':'năm'})

    def test_weak_or_short_word_is_unresolved_not_silent_success(self):
        words=[{'id':'w','text':'a'}]
        r=align_words(np.log(np.array([[.01,.99],[.01,.99],[.01,.99]])),
                      np.array([.01,.03,.05]),words,{'a':0,'<pad>':1},1,
                      {'sampleRate':16000,'duration':1,'sha256':'audio'},'pinned')
        self.assertEqual(r['windows'][0]['status'],'unresolved')
        self.assertIn('weak_ctc_support',r['windows'][0]['reasons'])


if __name__=='__main__':unittest.main()
