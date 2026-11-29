import copy
import io
import unittest

from tools import test_reonset
from reonset import propose
from timeline_placement import audio_offset_samples
from session_portable import export_session, import_session, restore_version


class PlacementTest(unittest.TestCase):
    # Reuse audio/session fixture, not the inherited ReOnset test cases.
    def command(self, payload, revision=1, cid='place'):
        return self.store.apply_command(self.sid,revision,cid,{'type':'place_audio_timeline','payload':payload})['project']

    def setUp(self):
        test_reonset.ReOnsetTest.setUp(self)
        self.project['analysis']={'manualBpm':120,'meter':'4/4'}
        self.project['project'].update(tempoMap=[{'startSample':0,'bpm':120}],
            chords=[{'id':'chord','startSample':16000,'endSample':24000,'startBeat':2,'durationBeats':1,
                     'symbol':'Am','isBlank':False,'arrangementVersion':1}],
            barTags=[{'id':'tag','barIndex':0,'label':'Intro'}],
            structure_sections=[{'startSample':16000,'section':'Verse'}])
        self.project['lyricsDocument']['syllables'][0]['targetSample']=17600
        self.project['lyricsDocument']['sections']=[{'id':'section','order':0,'phraseIds':[],
            'name':'Verse','barCount':1,'startSample':0,'endSample':32000,'startBar':0,'endBar':1}]
        self.project['project']['dynamics']=[{'id':'dyn','startSample':16000,'marking':'mf'}]
        self.store.save_project(self.sid,self.project)

    def test_whole_song_shift_keeps_audio_clock_and_fixed_grid(self):
        before=self.store.get(self.sid)['project'];after=self.command({'targetStartBar':2})
        self.assertEqual(after['timelineShiftSamples'],32000)
        self.assertEqual(after['source'],before['source'])
        self.assertEqual(after['whisperTiming'],before['whisperTiming'])
        self.assertEqual(after['project']['tempoMap'],before['project']['tempoMap'])
        for a,b in zip(before['notes'],after['notes']):
            self.assertEqual(b['startSample'],a['startSample']+32000)
            self.assertEqual(b['endSample'],a['endSample']+32000)
            self.assertEqual(b['midi'],a['midi'])
            self.assertEqual(b['startSample']+audio_offset_samples(after),a['startSample']+audio_offset_samples(before))
        self.assertEqual(after['project']['chords'][0]['startSample'],48000)
        self.assertEqual(after['project']['chords'][0]['startBeat'],6)
        self.assertEqual(after['project']['barTags'][0]['barIndex'],1)
        self.assertEqual(after['project']['structure_sections'][0]['startSample'],48000)
        self.assertEqual(after['lyricsDocument']['syllables'][0]['targetSample'],49600)
        self.assertEqual(after['lyricsDocument']['sections'][0]['placementStartSample'],32000)
        self.assertEqual(after['lyricsDocument']['sections'][0]['placementEndSample'],64000)
        self.assertEqual(after['project']['dynamics'][0]['startSample'],48000)
        self.assertEqual(after['refinedOutput']['timeline']['bars'][1]['startSample'],32000)
        restored=restore_version(self.store,self.sid,1,2,'undo-placement')['project']
        self.assertEqual(restored['notes'],before['notes'])

    def test_snap_beat_roundtrip_and_portable(self):
        shifted=self.command({'requestedShiftSamples':11200,'snapMode':'beat'})
        self.assertEqual(shifted['timelineShiftSamples'],8000)
        self.assertEqual(shifted['project']['barTags'][0]['startSample'],8000)
        imported=import_session(self.store,export_session(self.store,self.sid))['project']
        self.assertEqual(imported['timelineShiftSamples'],8000)
        self.assertEqual(imported['notes'],shifted['notes'])
        reset=self.command({'requestedShiftSamples':0},2,'reset')
        self.assertEqual(reset['notes'],self.project['notes'])

    def test_reonset_after_placement_uses_raw_audio_time(self):
        shifted=self.command({'targetStartBar':2})
        proposal=propose(self.store,self.sid,{'scope':'all','expectedRevision':shifted['revision']})
        self.assertEqual(proposal['offsetSamples'],-32000)
        self.assertEqual([r['status'] for r in proposal['items']],['review','review'])
        self.assertLess(abs(proposal['items'][0]['proposedStartSample']-48000),320)

    def test_legacy_audio_offset_and_fractional_grid_phase_are_preserved(self):
        p=copy.deepcopy(self.project);p['scoreAudioOffsetSamples']=4000
        self.store.save_project(self.sid,p)
        shifted=self.command({'targetStartBar':2})
        self.assertEqual(shifted['timelineShiftSamples'],36000)
        self.assertEqual(shifted['notes'][0]['startSample']+audio_offset_samples(shifted),21600)
        again=self.command({'requestedShiftSamples':68001},2,'phase')
        self.assertEqual(again['timelineShiftSamples'],68000)

    def test_midi_export_contains_leading_bar_and_unchanged_durations(self):
        import mido
        from export_midi import build_midi
        def events(project):
            clock=0;result=[]
            for message in mido.MidiFile(file=io.BytesIO(build_midi(project))):
                clock+=message.time
                if message.type in {'note_on','note_off'}:
                    result.append((message.type,message.note,round(clock,5)))
            return result
        before=events(self.project);after=events(self.command({'targetStartBar':2}))
        self.assertEqual(len(before),len(after))
        for old,new in zip(before,after):
            self.assertEqual(old[:2],new[:2]);self.assertAlmostEqual(new[2]-old[2],2,places=4)

    def test_invalid_or_varying_tempo_has_no_partial_changes(self):
        from session_store import SessionStoreError
        with self.assertRaises(SessionStoreError):self.command({'requestedShiftSamples':-1})
        p=copy.deepcopy(self.project);p['project']['tempoMap'].append({'startSample':16000,'bpm':140})
        self.store.save_project(self.sid,p)
        with self.assertRaises(SessionStoreError):self.command({'targetStartBar':2})
        self.assertEqual(self.store.get(self.sid)['project']['notes'],p['notes'])


if __name__=='__main__':unittest.main()
