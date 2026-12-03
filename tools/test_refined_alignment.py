import unittest

from refined_output import build_refined_output


class RefinedAlignmentTest(unittest.TestCase):
    def test_linked_word_far_from_audio_anchor_needs_review(self):
        project = {
            'id': 'alignment-fixture',
            'source': {'sampleRate': 1000, 'duration': 12},
            'analysis': {'manualBpm': 60, 'meter': '4/4'},
            'notes': [{'id': 'note-1', 'startSample': 8000,
                       'endSample': 8500, 'midi': 60}],
            'lyricsText': 'Em',
            'lyricsDocument': {'syllables': [{
                'id': 'word-1', 'text': 'Em', 'targetSample': 1000,
                'attachedNoteIds': ['note-1'],
            }]},
        }
        result = build_refined_output(project)
        validation = result['validation']
        self.assertEqual(validation['status'], 'REVIEW_REQUIRED')
        self.assertEqual(validation['timingMismatchCount'], 1)
        self.assertEqual(validation['timingMismatchSamples'][0]['deltaSeconds'], 7.0)
        self.assertEqual(validation['timingMismatchSamples'][0]['targetBar'], 1)
        self.assertEqual(validation['timingMismatchSamples'][0]['noteBar'], 3)
        self.assertTrue(validation['wordingMatchesSource'])

    def test_notes_without_lyrics_cannot_be_ready(self):
        project = {'id': 'no-lyrics', 'source': {'sampleRate': 1000, 'duration': 4},
                   'notes': [{'id': 'note-1', 'startSample': 1000,
                              'endSample': 1200, 'midi': 60}]}
        validation = build_refined_output(project)['validation']
        self.assertEqual(validation['status'], 'REVIEW_REQUIRED')
        self.assertTrue(validation['lyricsMissing'])

    def test_two_distinct_words_cannot_share_one_note_attack(self):
        project = {
            'id': 'shared-note-fixture',
            'source': {'sampleRate': 1000, 'duration': 4},
            'analysis': {'manualBpm': 60, 'meter': '4/4'},
            'notes': [{'id': 'note-1', 'startSample': 1000,
                       'endSample': 1500, 'midi': 60}],
            'lyricsText': 'Tim em',
            'lyricsDocument': {'syllables': [
                {'id': 'word-1', 'text': 'Tim', 'targetSample': 1000,
                 'attachedNoteIds': ['note-1']},
                {'id': 'word-2', 'text': 'em', 'targetSample': 1250,
                 'attachedNoteIds': ['note-1']},
            ]},
        }
        validation = build_refined_output(project)['validation']
        self.assertEqual(validation['status'], 'REVIEW_REQUIRED')
        self.assertEqual(validation['timingMismatchCount'], 0)
        self.assertEqual(validation['sharedNoteWordCount'], 1)
        self.assertEqual(validation['sharedNoteWordIds'], ['word-1', 'word-2'])
        self.assertEqual([word['wordId'] for word in
                          validation['sharedNoteWords'][0]['words']],
                         ['word-1', 'word-2'])

    def test_words_draft_does_not_snap_engraved_word_attack_to_barline(self):
        project={'source':{'sampleRate':1000,'duration':5},'analysis':{'manualBpm':120,'meter':'4/4'},
                 'project':{'editorMode':'words_draft','tempoMap':[{'startSample':0,'bpm':120}]},
                 'notes':[{'id':'n','startSample':1997,'endSample':2200,'midi':60}],
                 'lyricsDocument':{'syllables':[{'id':'w','text':'Em','targetSample':1997,'attachedNoteIds':['n']}]}}
        refined=build_refined_output(project)
        fragments=refined['notation']['noteFragments']
        self.assertEqual(min(n['startSample'] for n in fragments),1997)

    def test_audio_without_notes_is_not_ready(self):
        project = {'id': 'no-notes', 'source': {'sampleRate': 1000,
                                               'duration': 4}}
        validation = build_refined_output(project)['validation']
        self.assertEqual(validation['status'], 'REVIEW_REQUIRED')
        self.assertTrue(validation['notesMissing'])


if __name__ == '__main__':
    unittest.main()
