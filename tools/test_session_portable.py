import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from session_store import LocalSessionStore, SessionStoreError
from session_portable import export_session, import_session, duplicate_session, trash_session, list_trash, restore_session


class PortableTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = LocalSessionStore(Path(self.temp.name) / 'sessions')
        self.sid = self.store.create('Bài thử')['id']
        output = io.BytesIO()
        with wave.open(output, 'wb') as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(8000)
            audio.writeframes(b'\0\0' * 16000)
        data = output.getvalue()
        self.store.save_input(self.sid, 'audio', 'nguồn.wav', data, 'audio/wav')
        self.store.save_project(self.sid, {'id':self.sid,'sessionId':self.sid,'revision':1,
            'source':{'sampleRate':8000,'duration':2,'sha256':hashlib.sha256(data).hexdigest()},
            'project':{'title':'Bài thử','barTags':[{'id':'intro','barIndex':0,'label':'Intro'}]},
            'notes':[{'id':'n1','startSample':800,'endSample':2400,'midi':60}],
            'lyricsText':'Em','lyricsDocument':{'syllables':[{'id':'w1','text':'Em','attachedNoteIds':['n1']}]}})
        self.store.apply_command(self.sid,1,'final',{'type':'finalize_project','payload':{'reviewed':True}})

    def test_roundtrip_preserves_assets_notes_history_final_and_new_identity(self):
        before = self.store.get(self.sid)
        path = export_session(self.store,self.sid)
        copied = import_session(self.store,path)
        self.assertNotEqual(copied['id'],self.sid)
        self.assertEqual(copied['project']['notes'],before['project']['notes'])
        self.assertEqual(copied['project']['project'],before['project']['project'])
        self.assertEqual(copied['project']['source'],before['project']['source'])
        self.assertEqual(copied['project']['id'],copied['id'])
        for kind,item in before['inputs'].items():
            self.assertEqual(item['sha256'],copied['inputs'][kind]['sha256'])
        reopened = LocalSessionStore(self.store.root).get(copied['id'])
        self.assertEqual(reopened['project']['revision'],2)
        self.assertIn('finalization',reopened['project'])
        from contextlib import closing
        with closing(self.store._connect(Path(copied['databasePath']))) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM project_final_versions').fetchone()[0],1)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM project_versions').fetchone()[0],2)
        self.assertEqual(self.store.get(self.sid)['project'],before['project'])

    def test_monitor_settings_roundtrip_preserves_final_music_hash(self):
        before = self.store.get(self.sid)['project']
        digest = self.store._score_content_hash(before)
        settings = {'version':2, 'layers':{'source':True,'notes':True,'chords':False},
                    'levels':{'source':80,'notes':40,'chords':20},'speed':.75,
                    'piano':{'id':'a'*64,'name':'Local piano',
                             'preset':{'name':'Grand','program':0,'bankMSB':0,'bankLSB':0}}}
        before['auditionSettings'] = settings
        result = self.store.apply_command(self.sid, before['revision'], 'monitor-settings',
                                         {'type':'replace_project','payload':before})
        self.assertEqual(self.store._score_content_hash(result['project']), digest)
        self.assertEqual(result['project']['finalization']['contentHash'], digest)
        copied = import_session(self.store, export_session(self.store,self.sid))
        reopened = LocalSessionStore(self.store.root).get(copied['id'])['project']
        self.assertEqual(reopened['auditionSettings'], settings)
        self.assertEqual(reopened['notes'], before['notes'])
        self.assertEqual(reopened['source'], before['source'])
        self.assertEqual(self.store._score_content_hash(reopened), digest)

    def mutate_reject(self,mutate):
        path=export_session(self.store,self.sid)
        value=json.loads(path.read_text(encoding='utf-8'));mutate(value)
        path.write_text(json.dumps(value),encoding='utf-8')
        with self.assertRaises(SessionStoreError):import_session(self.store,path)
        self.assertEqual([s['id'] for s in self.store.list()],[self.sid])
        self.assertFalse(list((self.store.root.parent/'sessions-portable').glob('import-*')))

    def test_corrupt_audio(self):
        self.mutate_reject(lambda value:value['chunks'][0].update(data=base64.b64encode(b'bad').decode()))

    def test_traversal(self):
        self.mutate_reject(lambda value:value['manifest']['assets'][0].update(path='../escape'))

    def test_missing_asset(self):
        self.mutate_reject(lambda value:value.update(chunks=[]))

    def test_unsupported_version(self):
        self.mutate_reject(lambda value:value['manifest'].update(schema='kiam.session/v99'))

    def test_invalid_project_links(self):
        def mutate(value):
            row=value['manifest']['tables']['session_info'][0]
            project=json.loads(row['project_json']);project['lyricsDocument']['syllables'][0]['attachedNoteIds']=['missing']
            row['project_json']=json.dumps(project)
        self.mutate_reject(mutate)

    def test_duplicate_trash_restore(self):
        copied=duplicate_session(self.store,self.sid)
        self.assertIn('bản sao',copied['name'])
        deleted=trash_session(self.store,copied['id'])
        self.assertEqual(len(self.store.list()),1)
        self.assertEqual(list_trash(self.store)[0]['id'],copied['id'])
        restored=restore_session(self.store,deleted['trashId'])
        self.assertEqual(restored['project'],copied['project'])
        self.assertEqual(list_trash(self.store),[])

    def test_locked_delete_is_atomic(self):
        before=self.store.get(self.sid)
        with patch('session_portable.os.rename',side_effect=PermissionError('locked')):
            with self.assertRaises(SessionStoreError) as caught:trash_session(self.store,self.sid)
        self.assertEqual(caught.exception.status_code,409)
        self.assertEqual(self.store.get(self.sid)['project'],before['project'])
        self.assertEqual(list_trash(self.store),[])

    def test_legacy_history_is_preserved_but_invalid_restore_is_rejected(self):
        from contextlib import closing
        from session_portable import versions, restore_version
        project=self.store.get(self.sid)['project']
        project['revision']=99
        project['notes'][0]['endSample']=999999
        with closing(self.store._connect(Path(self.store.get(self.sid)['databasePath']))) as conn:
            conn.execute('INSERT INTO project_commands VALUES (?,?,?,?)',
                         ('old-invalid','archive-only',99,json.dumps({'id':self.sid,'project':project})))
            conn.commit()
        copy=import_session(self.store,export_session(self.store,self.sid))
        self.assertIn(99,[item['revision'] for item in versions(self.store,copy['id'])])
        with self.assertRaises(SessionStoreError):
            restore_version(self.store,copy['id'],99,2,'restore-invalid')
        self.assertEqual(self.store.get(copy['id'])['project']['revision'],2)


if __name__=='__main__':unittest.main()
