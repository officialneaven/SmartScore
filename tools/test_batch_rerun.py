import copy
import unittest
from automatic_score import build_draft
from session_store import LocalSessionStore
from tools.rerun_all_sessions import clean_document,merge_existing
from tools.test_strict_words import fixture


class BatchRerunTest(unittest.TestCase):
    def original(self):
        p=fixture();p['project'].pop('editorMode');p['lyricsText']='Em sẽ';p['timelineShiftSamples']=300
        p['source']['sha256']='original';p['lyricsDocument']['syllables'][0]['vocalTiming']={'startSample':9999}
        return p

    def test_pending_rebuild_does_not_retain_old_note_links(self):
        p=self.original();before=copy.deepcopy(p);doc=clean_document(p)
        draft=build_draft('qa','QA',p['source'],doc,[],[],'run')
        result=merge_existing(p,draft);LocalSessionStore._validate_editor_snapshot(p,result)
        self.assertEqual(result['notes'],[])
        self.assertTrue(all(not w.get('attachedNoteIds') for w in result['lyricsDocument']['syllables']))
        self.assertEqual(result['project']['chords'],before['project']['chords'])
        self.assertEqual(result['source'],before['source']);self.assertEqual(p,before)
        self.assertEqual([(w['id'],w.get('text')) for w in doc['syllables']],[(w['id'],w.get('text')) for w in p['lyricsDocument']['syllables']])

    def test_new_acoustic_times_follow_existing_timeline_placement(self):
        p=self.original();doc=clean_document(p)
        draft=build_draft('qa','QA',p['source'],doc,[{'wordId':'w1','startSample':1000,'endSample':1400,'confidence':.9}],
                          [{'wordId':'w1','status':'review','midi':65,'support':.9}],'run')
        result=merge_existing(p,draft);LocalSessionStore._validate_editor_snapshot(p,result)
        self.assertEqual(result['notes'][0]['startSample'],1300);self.assertEqual(result['notes'][0]['endSample'],1700)
        self.assertEqual(result['lyricsDocument']['syllables'][0]['review']['candidateStartSample'],1300)
        self.assertEqual(result['project']['chords'],p['project']['chords'])


if __name__=='__main__':unittest.main()
