"""Disposable real-API session for browser/audio/PDF acceptance; never touches user sessions."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='scorelocal-acceptance-') as folder:
        os.environ['SCORE_ENGINE_SESSION_DIR'] = str(Path(folder) / 'sessions')
        os.environ['SCORE_ENGINE_DATA_DIR'] = str(Path(folder) / 'data')
        from session_store import session_store
        snapshot = json.loads((ROOT / 'tmp/session-current.json').read_text(encoding='utf-8'))
        project = snapshot if 'notes' in snapshot else snapshot['project']
        audio = ROOT.parent / project['source']['name']
        assert audio.is_file(), audio
        import hashlib
        assert hashlib.sha256(audio.read_bytes()).hexdigest() == project['source']['sha256']
        session = session_store.create('Acceptance - real vocal audio')
        session_store.save_input(session['id'], 'audio', audio.name, audio.read_bytes(), 'audio/mpeg')
        session_store.save_project(session['id'], project)
        (ROOT / 'tmp/acceptance-session.json').write_text(json.dumps({'id':session['id'], 'folder':folder}), encoding='utf-8')
        import uvicorn
        import server
        uvicorn.run(server.app, host='127.0.0.1', port=8876)
