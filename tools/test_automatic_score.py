"""Automatic upload-to-draft contracts. Temporary stores; no real session writes."""
import copy
import tempfile
import unittest
from pathlib import Path

from automatic_score import lyric_document,build_draft
from automatic_jobs import AutomaticJobs,job_update,publish_job
from session_store import LocalSessionStore,SessionStoreError


class AutomaticScoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.store=LocalSessionStore(self.root/'sessions')
        self.sid=self.store.create('Automatic QA')['id'];self.text='[Verse 1]\nEm sẽ hát\n[Chorus]\nhmmm ( )'
        self.store.save_input(self.sid,'audio','voice.wav',b'qa-audio','audio/wav')
        self.store.save_input(self.sid,'lyrics','lyrics.txt',self.text.encode(),'text/plain')
        self.hashes={k:v['sha256'] for k,v in self.store.get(self.sid)['inputs'].items()}
        self.source={'sampleRate':1000,'duration':10,'sha256':self.hashes['audio']}
        self.doc=lyric_document(self.text,self.sid)

    def draft(self):
        words=self.doc['syllables'];windows=[{'wordId':words[0]['id'],'startSample':1000,'endSample':1400,'status':'review','confidence':.9,'reasons':[]},
            {'wordId':words[1]['id'],'startSample':2000,'endSample':2400,'status':'review','confidence':.4,'reasons':[]}]
        pitches=[{'wordId':words[0]['id'],'status':'review','midi':60,'support':.9},
                 {'wordId':words[1]['id'],'status':'review','midi':62,'support':.6}]
        return build_draft(self.sid,'Automatic QA',self.source,self.doc,windows,pitches,'qa',120)

    def publish(self,p=None,key='publish',expected=None):
        return self.store.apply_command(self.sid,0,key,{'type':'apply_auto_transcription',
            'payload':{'project':p or self.draft(),'expectedInputs':expected or self.hashes}})

    def test_parser_keeps_exact_text_repeats_and_sections(self):
        self.assertEqual(self.doc['rawSource'],self.text)
        self.assertEqual([w['text'] for w in self.doc['syllables']],['Em','sẽ','hát','hmmm','(',')'])
        self.assertEqual([s['name'] for s in self.doc['sections']],['Verse 1','Chorus'])
        self.assertEqual(self.doc,lyric_document(self.text,self.sid))
        words=lyric_document('ma ma am hmmm 5 6',self.sid)['syllables']
        self.assertEqual([w['kind'] for w in words],['LEXICAL']*3+['VOCALISE','LEXICAL','LEXICAL'])
        self.assertEqual(len(set(w['id'] for w in words)),6)

    def test_pdf_wrapped_prompts_are_metadata_not_sung_words(self):
        text='[Verse A — gentle piano,\nno drums]\nEm sẽ hát\n[Post-Chorus FINAL]\nEm\n[Drum enter]\nơi'
        doc=lyric_document(text,self.sid)
        self.assertEqual(doc['rawSource'],text)
        self.assertEqual([w['text'] for w in doc['syllables']],['Em','sẽ','hát','Em','ơi'])
        self.assertEqual(len(doc['sections']),3)
        with self.assertRaisesRegex(ValueError,'thiếu dấu'):lyric_document('[Verse\nEm hát',self.sid)

    def test_no_evidence_keeps_all_words_and_zero_notes(self):
        p=build_draft(self.sid,'Silent',self.source,self.doc,[],[],'empty')
        self.assertEqual(p['notes'],[]);self.assertEqual(p['autoTranscription']['pendingWords'],4)
        result=self.publish(p);self.assertEqual(result['project']['notes'],[])
        self.assertEqual(self.store.list()[0]['automaticDraft'],True)

    def test_valid_notes_review_flags_and_pending_roundtrip(self):
        p=self.publish()['project'];self.assertEqual(len(p['notes']),2)
        self.assertEqual([w.get('review',{}).get('status') for w in p['lyricsDocument']['syllables'][:4]],['ready','needs_review','pending','pending'])
        self.assertEqual(p['lyricsText'],self.text)
        self.assertEqual(self.store.get(self.sid)['project']['lyricsDocument'],p['lyricsDocument'])
        self.assertEqual(self.publish()['project'],p)  # same command is idempotent

    def test_unresolved_and_overlap_never_make_notes(self):
        words=self.doc['syllables'];windows=[{'wordId':w['id'],'startSample':1000,'endSample':1400,'status':'review','confidence':.9,'reasons':[]} for w in words[:3]]
        windows[0]['status']='unresolved'
        pitches=[{'wordId':w['id'],'status':'review','midi':60,'support':.9} for w in words[:3]]
        p=build_draft(self.sid,'QA',self.source,self.doc,windows,pitches,'qa')
        self.assertEqual(len(p['notes']),1);self.publish(p)

    def test_input_change_and_fake_source_reject_without_revision(self):
        p=self.draft();p['source']['sha256']='wrong'
        with self.assertRaises(SessionStoreError):self.publish(p)
        p=self.draft();p['lyricsText']='other'
        with self.assertRaises(SessionStoreError):self.publish(p)
        self.store.save_input(self.sid,'lyrics','lyrics.txt',b'changed','text/plain')
        with self.assertRaises(SessionStoreError):self.publish()
        self.assertFalse((self.store.get(self.sid)['project'] or {}).get('notes'))

    def test_vocal_extra_only_adds_a_word_after_explicit_confirmation(self):
        draft=self.draft();draft['vocalExtras']=[{'id':'extra','startSample':1600,'endSample':1900,'status':'needs_review','text':None}]
        p=self.publish(draft)['project'];old_words=[w['id'] for w in p['lyricsDocument']['syllables']]
        payload={'action':'accept','extraId':'extra','text':'hmm…','afterWordId':old_words[0],
                 'startSample':1600,'endSample':1900,'midi':64}
        result=self.store.apply_command(self.sid,p['revision'],'extra',{'type':'resolve_vocal_extra','payload':payload})['project']
        words=result['lyricsDocument']['syllables'];new=[w for w in words if w['id'] not in old_words]
        self.assertEqual(len(new),1);self.assertEqual(new[0]['text'],'hmm…');self.assertEqual(new[0]['source'],'USER_EDIT')
        self.assertEqual([w['id'] for w in words if w['id'] in old_words],old_words)
        self.assertEqual(result['lyricsDocument']['originalRawSource'],self.text)
        self.assertEqual(result['vocalExtras'][0]['status'],'accepted')
        self.assertEqual(len(result['notes']),3)
        self.assertEqual(self.store.apply_command(self.sid,p['revision'],'extra',{'type':'resolve_vocal_extra','payload':payload})['project'],result)

    def test_vocal_extra_overlap_and_wrong_order_fail_atomically_and_dismiss_adds_no_text(self):
        draft=self.draft();draft['vocalExtras']=[{'id':'extra','startSample':1600,'endSample':1900,'status':'needs_review','text':None}]
        p=self.publish(draft)['project']
        for label,a,b,after in [('overlap',1100,1300,self.doc['syllables'][0]['id']),('order',1600,1900,self.doc['syllables'][1]['id'])]:
            with self.assertRaises(SessionStoreError):self.store.apply_command(self.sid,p['revision'],label,{'type':'resolve_vocal_extra','payload':{
                'action':'accept','extraId':'extra','text':'hmm','afterWordId':after,'startSample':a,'endSample':b,'midi':64}})
            self.assertEqual(self.store.get(self.sid)['project'],p)
        result=self.store.apply_command(self.sid,p['revision'],'dismiss',{'type':'resolve_vocal_extra','payload':{'extraId':'extra','action':'dismiss'}})['project']
        self.assertEqual(result['lyricsText'],p['lyricsText']);self.assertEqual(result['notes'],p['notes'])
        self.assertEqual(result['vocalExtras'][0]['status'],'dismissed')

    def test_manual_resolution_final_gate_order_and_overlap(self):
        p=self.publish()['project'];wid=self.doc['syllables'][2]['id']
        with self.assertRaisesRegex(SessionStoreError,'Còn từ'):self.store.apply_command(self.sid,p['revision'],'final',{'type':'finalize_project','payload':{'reviewed':True}})
        for a,b in ((1200,1500),(1500,1700)):
            with self.assertRaises(SessionStoreError):self.store.apply_command(self.sid,p['revision'],f'bad-{a}',{'type':'resolve_draft_word','payload':{'wordId':wid,'startSample':a,'endSample':b,'midi':65}})
        result=self.store.apply_command(self.sid,p['revision'],'resolve',{'type':'resolve_draft_word','payload':{'wordId':wid,'startSample':3000,'endSample':3500,'midi':65}})['project']
        self.assertEqual(len(result['notes']),3);self.assertEqual(result['autoTranscription']['pendingWords'],1)
        self.assertEqual(result['lyricsDocument']['syllables'][2]['review']['status'],'confirmed')
        self.assertEqual([w['id'] for w in result['lyricsDocument']['syllables']],[w['id'] for w in self.doc['syllables']])

    def test_pending_cannot_hide_orphan_note_or_remove_review_reason(self):
        for change in ('orphan','no_reason','mode'):
            p=self.publish()['project'];bad=copy.deepcopy(p)
            if change=='orphan':bad['notes'].append({'id':'orphan','midi':60,'startSample':5000,'endSample':5500})
            elif change=='no_reason':bad['lyricsDocument']['syllables'][2]['review']['reasons']=[]
            else:bad['project']['editorMode']='legacy'
            with self.assertRaises(SessionStoreError):self.store.save_project(self.sid,bad)
            self.assertEqual(self.store.get(self.sid)['project']['revision'],p['revision'])

    def test_job_duplicate_restart_retry_and_stale_worker(self):
        jobs=AutomaticJobs(self.store,self.root/'jobs',launch=False);self.addCleanup(jobs.pool.shutdown)
        first=jobs.start(self.sid,'STEM');self.assertEqual(jobs.start(self.sid,'STEM'),first)
        self.assertTrue(job_update(jobs.db,first['id'],status='running',progress=40))
        restarted=AutomaticJobs(self.store,self.root/'jobs',launch=False);self.addCleanup(restarted.pool.shutdown)
        self.assertEqual(restarted.latest(self.sid)['status'],'interrupted')
        self.assertFalse(job_update(jobs.db,first['id'],status='completed'))
        with self.assertRaises(ValueError):publish_job(jobs.db,first['id'],self.store,self.draft())
        self.assertIsNone(self.store.get(self.sid)['project'])
        second=restarted.start(self.sid,'STEM');self.assertNotEqual(first['id'],second['id'])
        job_update(jobs.db,second['id'],status='failed',message='pitch failure')
        third=restarted.start(self.sid,'STEM');self.assertNotEqual(second['id'],third['id'])
        p=self.draft();p['autoTranscription']['runId']=third['id']
        publish_job(jobs.db,third['id'],self.store,p)
        self.assertEqual(restarted.latest(self.sid)['status'],'completed')
        self.assertEqual(restarted.start(self.sid,'STEM')['id'],third['id'])


if __name__=='__main__':unittest.main()
