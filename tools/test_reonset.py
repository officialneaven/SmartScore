import copy
import hashlib
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from reonset import propose, propose_from_samples, select_notes, whisper_anchors, word_windows_from_ctc, word_windows_from_whisper, cross_check_word_windows, pitch_from_windows, estimate_f0
from session_store import LocalSessionStore, SessionStoreError
from session_portable import restore_version


def fixture():
    rate = 16000
    samples = np.zeros((rate*3, 2), dtype=np.float32)
    for start, end in [(1., 1.5), (2., 2.5)]:
        length = round((end-start)*rate)
        voice = .2*np.sin(2*np.pi*220*np.arange(length)/rate)*np.minimum(1, np.arange(length)/160)
        samples[round(start*rate):round(end*rate)] = np.column_stack((voice, -voice))
    project = {'revision':1, 'source':{'sampleRate':rate,'duration':3,'format':'VOCAL_STEM'},
               'project':{'title':'Onset fixture','chords':[]},
               'notes':[{'id':'a','midi':57,'startSample':17600,'endSample':24000},
                        {'id':'b','midi':57,'startSample':33600,'endSample':40000}],
               'lyricsDocument':{'syllables':[{'id':'w1','text':'Em','order':0,'attachedNoteIds':['a']},
                                               {'id':'w2','text':'sẽ','order':1,'attachedNoteIds':['b']}]},
               'whisperTiming':{'words':[{'start':1.,'end':1.5},{'start':2.,'end':2.5}]},
               'lyricTimingAnchors':{'items':[{'lyricIndex':0,'start':1.,'end':1.5,'similarity':1},
                                               {'lyricIndex':1,'start':2.,'end':2.5,'similarity':1}]}}
    return project, samples, rate


class ReOnsetTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=LocalSessionStore(Path(self.temp.name)/'sessions');self.sid=self.store.create('ReOnset QA')['id']
        self.project,self.samples,self.rate=fixture()
        output=io.BytesIO();sf.write(output,self.samples,self.rate,format='WAV');self.data=output.getvalue()
        self.project['source']['sha256']=hashlib.sha256(self.data).hexdigest()
        self.store.save_input(self.sid,'audio','vocal.wav',self.data,'audio/wav')
        self.store.save_project(self.sid,self.project)

    def preview(self):
        return propose(self.store,self.sid,{'expectedRevision':1,'scope':'all'})

    def apply(self,proposal,ids=None,command_id='apply'):
        return self.store.apply_command(self.sid,1,command_id,{'type':'apply_reonset',
          'payload':{'proposalId':proposal['id'],'noteIds':ids or ['a','b'],'reviewed':True}})

    def test_real_decode_preview_apply_retry_and_undo(self):
        before=self.store.get(self.sid)['project'];proposal=self.preview()
        self.assertEqual(self.store.get(self.sid)['project'],before)
        self.assertEqual([r['status'] for r in proposal['items']],['review','review'])
        self.assertLess(abs(proposal['items'][0]['proposedStartSample']/self.rate-1),.02)
        result=self.apply(proposal);after=result['project']
        self.assertEqual(self.apply(proposal),result)
        self.assertEqual(after['source'],before['source'])
        self.assertEqual(after['whisperTiming'],before['whisperTiming'])
        self.assertEqual(after['project'],before['project'])
        for old,new in zip(before['notes'],after['notes']):
            self.assertEqual((old['id'],old['midi'],old['endSample']),(new['id'],new['midi'],new['endSample']))
        self.assertEqual(after['lyricsDocument']['syllables'][0]['targetSample'],after['notes'][0]['startSample'])
        restored=restore_version(self.store,self.sid,1,2,'undo')['project']
        self.assertEqual(restored['notes'],before['notes'])

    def test_missing_or_conflicting_raw_whisper_never_applies(self):
        for raw in [[],[{'start':.5,'end':1.5}]]:
            p=copy.deepcopy(self.project);p['whisperTiming']['words']=raw
            rows=propose_from_samples(p,p['notes'],self.samples,self.rate)
            self.assertTrue(all(r['status']=='unresolved' for r in rows))

    def test_anchor_indices_follow_document_and_reject_changed_lyrics(self):
        p=copy.deepcopy(self.project)
        p['lyricsDocument']['syllables'].reverse()
        p['lyricsDocument']['sections']=[{'id':'s','order':0,'phraseIds':['phrase']}]
        p['lyricsDocument']['phrases']=[{'id':'phrase','syllableIds':['w1','w2']}]
        p['lyricTimingAnchors']['signature']='em\x1fse'
        self.assertEqual(whisper_anchors(p),{'a':[1.0],'b':[2.0]})
        p['lyricsDocument']['syllables'][0]['text']='suy'
        self.assertEqual(whisper_anchors(p),{})

    def test_silence_and_constant_vibrato_have_no_attack(self):
        for signal in [np.zeros_like(self.samples), np.tile(.1*np.sin(2*np.pi*220*np.arange(len(self.samples))/self.rate)[:,None],(1,2))]:
            rows=propose_from_samples(self.project,self.project['notes'],signal,self.rate)
            self.assertTrue(all(r['status']=='unresolved' for r in rows))

    def test_audio_change_and_stale_revision_are_rejected(self):
        proposal=self.preview()
        self.store.save_input(self.sid,'audio','vocal.wav',self.data+b'changed','audio/wav')
        with self.assertRaises(SessionStoreError) as error:self.apply(proposal)
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(self.store.get(self.sid)['project']['revision'],1)
        self.store.apply_command(self.sid,1,'pitch',{'type':'edit_note_group','payload':{'action':'duration','kind':'eighth','noteIds':['a']}})
        with self.assertRaises(SessionStoreError):self.apply(proposal,command_id='stale')

    def test_unreviewable_note_and_invalid_subset_are_atomic(self):
        proposal=self.preview()
        with self.assertRaises(SessionStoreError):self.apply(proposal,['missing'])
        self.assertEqual(self.store.get(self.sid)['project']['revision'],1)

    def test_current_command_revision_cannot_apply_old_proposal(self):
        proposal=self.preview()
        self.store.apply_command(self.sid,1,'notation',{'type':'edit_note_group','payload':{'action':'duration','kind':'eighth','noteIds':['a']}})
        with self.assertRaises(SessionStoreError) as error:
            self.store.apply_command(self.sid,2,'old-proposal',{'type':'apply_reonset','payload':{'proposalId':proposal['id'],'noteIds':['a'],'reviewed':True}})
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(self.store.get(self.sid)['project']['notes'],self.project['notes'])

    def test_preexisting_overlap_blocks_batch_without_partial_changes(self):
        p=copy.deepcopy(self.project);p['notes'].append({'id':'c','midi':60,'startSample':35000,'endSample':38000})
        self.store.save_project(self.sid,p)
        proposal=self.preview();self.assertTrue(proposal['warnings'])
        with self.assertRaises(SessionStoreError):self.apply(proposal,['a'])
        self.assertEqual(self.store.get(self.sid)['project']['notes'],p['notes'])

    def test_range_offset_and_neighbor_bounds(self):
        self.assertEqual([n['id'] for n in select_notes(self.project,{'scope':'range','startTime':2,'endTime':2.2})],['b'])
        p=copy.deepcopy(self.project);p['notes'][0]['endSample']=32800
        rows=propose_from_samples(p,[p['notes'][1]],self.samples,self.rate)
        self.assertEqual(rows[0]['status'],'unresolved')
        p=copy.deepcopy(self.project);p['scoreAudioOffsetSamples']=8000
        for n in p['notes']:n['startSample']-=8000;n['endSample']-=8000
        for a in p['lyricTimingAnchors']['items']:a['start']-=.5;a['end']-=.5
        rows=propose_from_samples(p,p['notes'],self.samples,self.rate)
        self.assertEqual([r['status'] for r in rows],['review','review'])
        self.assertLess(abs(rows[0]['proposedStartSample']-8000),320)

    def test_full_mix_is_not_used_for_vocal_edits(self):
        p=copy.deepcopy(self.project);p['source']['format']='FULL_MIX'
        self.store.save_project(self.sid,p)
        with self.assertRaises(SessionStoreError):self.preview()

    def test_word_attack_is_invariant_when_old_note_moves_far_away(self):
        baseline=propose_from_samples(self.project,self.project['notes'],self.samples,self.rate)
        p=copy.deepcopy(self.project)
        # Both outside the old +/-450 ms search radius. The audio word remains 1 s.
        p['notes'][0].update(startSample=27200,endSample=31200)
        rows=propose_from_samples(p,p['notes'],self.samples,self.rate)
        self.assertEqual(rows[0]['candidateSample'],baseline[0]['candidateSample'])
        self.assertEqual(rows[0]['status'],'review')
        self.assertEqual(rows[0]['evidence']['searchWindow'],baseline[0]['evidence']['searchWindow'])

    def test_early_whisper_span_finds_voice_without_searching_near_midi(self):
        p=copy.deepcopy(self.project)
        p['whisperTiming']['words'][0]['start']=.1
        p['lyricTimingAnchors']['items'][0]['start']=.1
        p['notes'][0].update(startSample=4000,endSample=24000)
        rows=propose_from_samples(p,p['notes'],self.samples,self.rate)
        self.assertEqual(rows[0]['status'],'review')
        self.assertLess(abs(rows[0]['wordOnsetAudioSample']/self.rate-1),.02)

    def test_zero_duration_reversed_and_missing_words_never_fall_back_to_notes(self):
        p=copy.deepcopy(self.project)
        p['whisperTiming']['words'][0]['end']=1
        p['lyricTimingAnchors']['items'][0]['end']=1
        rows=propose_from_samples(p,p['notes'],self.samples,self.rate)
        self.assertIsNone(rows[0]['candidateSample'])
        p=copy.deepcopy(self.project)
        p['lyricTimingAnchors']['items'][0].update(start=2,end=2.5)
        p['lyricTimingAnchors']['items'][1].update(start=1,end=1.5)
        self.assertEqual(whisper_anchors(p),{})

    def test_unassigned_word_keeps_its_own_evidence_and_manual_notes_are_protected(self):
        p=copy.deepcopy(self.project)
        p['lyricsDocument']['syllables'][0]['attachedNoteIds']=[]
        p['notes'][1]['source']='USER_EDIT'
        rows=propose_from_samples(p,p['notes'],self.samples,self.rate,{'scope':'all'})
        self.assertEqual(rows[0]['wordId'],'w1')
        self.assertIsNone(rows[0]['noteId'])
        self.assertIsNone(rows[0]['oldStartSample'])
        self.assertIsNotNone(rows[0]['candidateSample'])
        self.assertEqual(rows[0]['status'],'unresolved')
        self.assertEqual(rows[1]['status'],'unresolved')
        self.assertIn('sửa tay',rows[1]['reason'])

    def test_competing_attacks_remain_ambiguous_even_when_midi_is_near_one(self):
        p=copy.deepcopy(self.project)
        p['lyricTimingAnchors']['items']=p['lyricTimingAnchors']['items'][:1]
        p['lyricTimingAnchors']['items'][0]['end']=2.5
        p['whisperTiming']['words']=[{'start':1,'end':2.5}]
        rows=propose_from_samples(p,p['notes'],self.samples,self.rate)
        self.assertEqual(rows[0]['status'],'unresolved')
        self.assertGreater(len(rows[0]['evidence']['attackCandidates']),1)

    def test_confirmed_word_anchor_survives_later_midi_edit(self):
        accepted=self.apply(self.preview())['project']
        anchor=copy.deepcopy(accepted['lyricsDocument']['syllables'][0]['vocalTiming'])
        self.assertEqual(anchor['sourceHash'],self.project['source']['sha256'])
        moved=copy.deepcopy(accepted);moved['notes'][0]['startSample']+=1000
        result=self.store.apply_command(self.sid,2,'later-midi-edit',{'type':'replace_project','payload':moved})['project']
        self.assertEqual(result['lyricsDocument']['syllables'][0]['vocalTiming'],anchor)
        self.assertNotEqual(result['notes'][0]['startSample'],anchor['onsetSample'])

    def test_whisper_fallback_uses_source_samples_and_reports_missing_evidence(self):
        windows = word_windows_from_whisper(self.project)
        self.assertEqual([w['wordId'] for w in windows], ['w1', 'w2'])
        self.assertEqual(windows[0]['startSample'], round(self.project['lyricTimingAnchors']['items'][0]['start'] * self.rate))
        self.assertEqual(windows[1]['startSample'], round(self.project['lyricTimingAnchors']['items'][1]['start'] * self.rate))
        self.assertEqual(cross_check_word_windows(self.project, windows), [])

        pending_source = copy.deepcopy(self.project)
        pending_source['lyricTimingAnchors']['items'] = []
        pending_source['whisperTiming']['words'] = []
        pending_windows = word_windows_from_whisper(pending_source)
        self.assertTrue(all(w['startSample'] is None for w in pending_windows))
        self.assertEqual(len(cross_check_word_windows(pending_source, pending_windows)), 2)

    def test_pitch_from_windows_uses_f0_and_marks_missing_evidence_unresolved(self):
        windows = word_windows_from_whisper(self.project)
        pitches = pitch_from_windows(self.project, windows, self.samples, self.rate)
        self.assertEqual(len(pitches), 2)
        self.assertEqual(pitches[0]['status'], 'review')
        self.assertIsNotNone(pitches[0]['midi'])
        self.assertGreater(pitches[0]['midi'], 0)
        self.assertEqual(pitches[0]['source'], 'whisper_evidence')
        self.assertAlmostEqual(estimate_f0(self.samples, self.rate, 16000, 24000), 220.0, delta=5.0)

        pending_source = copy.deepcopy(self.project)
        pending_source['lyricTimingAnchors']['items'] = []
        pending_source['whisperTiming']['words'] = []
        pending_windows = word_windows_from_whisper(pending_source)
        pending_pitches = pitch_from_windows(pending_source, pending_windows, self.samples, self.rate)
        self.assertTrue(all(item['status'] == 'unresolved' for item in pending_pitches))

    def test_ctc_missing_never_masquerades_whisper_as_forced_alignment(self):
        windows=word_windows_from_ctc(self.project,self.samples)
        self.assertEqual(len(cross_check_word_windows(self.project,windows)),2)
        self.assertTrue(all(w['startSample'] is None for w in windows))

    def test_pitch_windows_resample_source_clock_and_ignore_score_offset(self):
        p=copy.deepcopy(self.project);p['source']['sampleRate']=48000
        p['scoreAudioOffsetSamples']=12000
        for anchor in p['lyricTimingAnchors']['items']:
            anchor['audioStart']=anchor['start'];anchor['audioEnd']=anchor['end']
        windows=word_windows_from_whisper(p)
        self.assertEqual(windows[0]['startSample'],48000)
        result=pitch_from_windows(p,windows,self.samples,self.rate)
        self.assertEqual([item['midi'] for item in result],[57,57])
        self.assertTrue(result[0]['pitchEvidence']['frames'])

    def test_pitch_rejects_silence_noise_and_overlapping_windows(self):
        windows=word_windows_from_whisper(self.project)
        noise=np.random.default_rng(42).normal(0,.01,self.samples.shape)
        for signal in (np.zeros_like(self.samples),noise):
            self.assertTrue(all(p['status']=='unresolved' for p in pitch_from_windows(self.project,windows,signal,self.rate)))
        windows[1]['startSample']=windows[0]['endSample']-1
        self.assertEqual(len(cross_check_word_windows(self.project,windows)),2)
        self.assertTrue(all(p['status']=='unresolved' for p in pitch_from_windows(self.project,windows,self.samples,self.rate)))

    def test_quiet_residual_is_not_promoted_by_local_window_normalization(self):
        p=copy.deepcopy(self.project);signal=self.samples.copy()
        p['whisperTiming']['words'][0]['start']=.1
        p['lyricTimingAnchors']['items'][0]['start']=.1
        length=round(.2*self.rate)
        tail=.008*np.sin(2*np.pi*220*np.arange(length)/self.rate)
        signal[3200:3200+length]=np.column_stack((tail,-tail))
        rows=propose_from_samples(p,p['notes'],signal,self.rate)
        self.assertEqual(rows[0]['status'],'review')
        self.assertLess(abs(rows[0]['wordOnsetAudioSample']/self.rate-1),.02)


if __name__=='__main__':unittest.main()
