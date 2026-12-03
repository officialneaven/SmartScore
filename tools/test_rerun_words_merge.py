import copy
import unittest
from tools.test_singing_pitch import SingingPitchTest
from tools.rerun_words_merge import merge_preserving_edits
from session_store import LocalSessionStore


class RerunMergeTest(unittest.TestCase):
    def fixture(self):
        helper=SingingPitchTest();helper.setUp()
        original,*_=helper.draft([helper.window(0,550,650),helper.window(1,900,1050)])
        original['pitchTrack']={};original['wordAlignment']={}
        original['project']['tempoMap']=[{'startSample':0,'bpm':80}]
        original['notes'][1].update(startSample=950,endSample=1200,source='USER_EDIT',midi=72)
        original['lyricsDocument']['syllables'][1]['review']['status']='confirmed'
        return original

    def test_preserves_manual_pitch_timing_id_and_project_settings(self):
        old=self.fixture();before=copy.deepcopy(old);draft=copy.deepcopy(old)
        draft['notes'][1].update(startSample=1000,endSample=1100,midi=60,source='STEM_ANALYSIS')
        new,report=merge_preserving_edits(old,draft)
        self.assertEqual(new['notes'][1],old['notes'][1]);self.assertEqual(old,before)
        self.assertEqual(new['project'],old['project']);self.assertEqual(len(report['protectedWordIds']),1)
        LocalSessionStore._validate_editor_snapshot(old,new)

    def test_auto_overlap_with_manual_note_keeps_word_pending(self):
        old=self.fixture();draft=copy.deepcopy(old);draft['notes'][0]['endSample']=1000
        new,report=merge_preserving_edits(old,draft)
        self.assertEqual(len(new['notes']),1);self.assertEqual(new['notes'][0],old['notes'][1])
        self.assertEqual(len(new['lyricsDocument']['syllables']),2)
        self.assertEqual(new['autoTranscription']['pendingWords'],1);self.assertEqual(len(report['conflictingWordIds']),1)
        LocalSessionStore._validate_editor_snapshot(old,new)

if __name__=='__main__':unittest.main()
