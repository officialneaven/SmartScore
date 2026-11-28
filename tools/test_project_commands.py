import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from session_store import LocalSessionStore, SessionStoreError


class ProjectCommandsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = LocalSessionStore(Path(self.temp.name))
        self.session = self.store.create('Command test')['id']
        self.store.save_project(self.session, {
            'revision': 1, 'source': {'sampleRate': 1000, 'duration': 10},
            'project': {'title': 'Fixture', 'bpm': 120},
            'notes': [{'id': 'n1', 'startSample': 100, 'endSample': 500, 'midi': 60}],
        })

    def command(self, command_id='edit-1', revision=1, **changes):
        return self.store.apply_command(self.session, revision, command_id,
            {'type': 'update_note', 'payload': {'noteId': 'n1', 'changes': changes or {'midi': 62}}})

    def test_retry_and_conflict(self):
        result = self.command()
        self.assertEqual(result, self.command())
        self.assertEqual(result['revision'], 2)
        self.assertEqual(result['project']['notes'][0]['source'], 'USER_EDIT')
        with self.assertRaises(SessionStoreError) as caught:
            self.command(midi=64)
        self.assertEqual(caught.exception.status_code, 409)

    def test_editor_snapshot_derives_revision_and_preserves_audio(self):
        snapshot = self.store.get(self.session)['project']
        snapshot['revision'] = 900
        snapshot['notes'][0]['midi'] = 65
        snapshot['lyricsDraft'] = 'First line\nSecond line'
        result = self.store.apply_command(self.session, 1, 'snapshot', {'type':'replace_project','payload':snapshot})
        self.assertEqual(result['revision'], 2)
        self.assertEqual(result['project']['notes'][0]['midi'], 65)
        self.assertEqual(result['project']['refinedOutput']['revision'], 2)
        self.assertEqual(self.store.get_input(self.session, 'lyrics')['path'].read_text(encoding='utf8'), snapshot['lyricsDraft'])
        snapshot['source']['duration'] = 11
        with self.assertRaises(SessionStoreError) as error:
            self.store.apply_command(self.session, 2, 'bad-source', {'type':'replace_project','payload':snapshot})
        self.assertEqual(error.exception.status_code, 422)

    def test_snapshot_rejects_dangling_word_links(self):
        snapshot = self.store.get(self.session)['project']
        snapshot['lyricsDocument'] = {'syllables':[{'id':'w1','text':'Word','attachedNoteIds':['missing']}]}
        with self.assertRaises(SessionStoreError) as error:
            self.store.apply_command(self.session, 1, 'bad-link', {'type':'replace_project','payload':snapshot})
        self.assertEqual(error.exception.status_code, 422)
        self.assertEqual(self.store.get(self.session)['project']['revision'],1)

    def test_two_writers_only_one_commits(self):
        def write(key):
            try:
                return self.command(command_id=key)['revision']
            except SessionStoreError as error:
                return error.status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(write, ['a', 'b']))
        self.assertEqual(sorted(results), [2, 409])

    def test_invalid_note_does_not_commit(self):
        with self.assertRaises(SessionStoreError) as caught:
            self.command(endSample=20000)
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(self.command()['revision'], 2)

    def test_legacy_save_cannot_overwrite_command_revision(self):
        old = self.store.get(self.session)['project']
        result = self.command()
        old['notes'][0]['midi'] = 70
        old['revision'] = result['revision']
        with self.assertRaises(SessionStoreError) as caught:
            self.store.save_project(self.session, old)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(self.store.get(self.session)['project']['notes'][0]['midi'], 62)

    def test_stale_snapshot_with_multiple_local_edits_cannot_overwrite(self):
        old = self.store.get(self.session)['project']
        self.command()
        old['notes'][0]['midi'] = 70
        old['revision'] = 3
        with self.assertRaises(SessionStoreError) as caught:
            self.store.save_project(self.session, old)
        self.assertEqual(caught.exception.status_code, 409)

    def test_explicit_base_revision_allows_snapshot_after_command(self):
        current = self.command()['project']
        current['notes'][0]['midi'] = 67
        current['revision'] = 3
        saved = self.store.save_project(self.session, current, expected_revision=2)
        self.assertEqual(saved['project']['notes'][0]['midi'], 67)

    def test_first_snapshot_accepts_empty_session_with_expected_revision_zero(self):
        fresh = self.store.create('Empty session')['id']
        snapshot = self.store.get(self.session)['project']
        snapshot['revision'] = 1
        saved = self.store.save_project(fresh, snapshot, expected_revision=0)
        self.assertEqual(saved['project']['revision'], 1)
        self.assertEqual(self.store.get(fresh)['project']['notes'][0]['id'], 'n1')

    def test_precommit_failure_rolls_back(self):
        with patch('session_store.prepare_project_for_storage', side_effect=ValueError('injected')):
            with self.assertRaises(ValueError):
                self.command()
        self.assertEqual(self.command()['revision'], 2)

    def test_retry_repairs_failed_mirror(self):
        with patch.object(self.store, '_atomic_text', side_effect=OSError('injected')):
            result = self.command()
        self.assertTrue(result['mirrorPending'])
        retried = self.command()
        self.assertNotIn('mirrorPending', retried)
        snapshot = json.loads((Path(self.temp.name) / self.session / 'project.json').read_text(encoding='utf-8'))
        self.assertEqual(snapshot['revision'], 2)
        self.assertEqual(snapshot['notes'][0]['midi'], 62)

    def test_http_command_contract(self):
        import server
        from fastapi.testclient import TestClient
        body = {'commandId': 'http-edit', 'expectedRevision': 1,
                'command': {'type': 'update_note', 'payload': {'noteId': 'n1', 'changes': {'midi': 65}}}}
        with patch.object(server, 'session_store', self.store):
            client = TestClient(server.app)
            url = f'/api/sessions/{self.session}/commands'
            first = client.post(url, json=body)
            self.assertEqual(first.status_code, 200, first.text)
            self.assertEqual(first.json()['project']['notes'][0]['midi'], 65)
            self.assertEqual(client.post(url, json=body).json(), first.json())
            body['commandId'] = 'stale-edit'
            self.assertEqual(client.post(url, json=body).status_code, 409)
            self.assertEqual(client.post(url, json={}).status_code, 422)
            snapshot = first.json()['project']
            snapshot['revision'] = 3
            snapshot['notes'][0]['midi'] = 66
            save_url = f'/api/sessions/{self.session}/project'
            self.assertEqual(client.put(save_url, json=snapshot).status_code, 409)
            saved = client.put(save_url, json=snapshot, headers={'X-Project-Revision': '2'})
            self.assertEqual(saved.status_code, 200, saved.text)
            client.close()


if __name__ == '__main__':
    unittest.main()
