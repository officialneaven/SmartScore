"""Durable local automatic transcription jobs; GPU work is serialized."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from session_store import SessionStoreError


class AutomaticJobs:
    def __init__(self,store,root,launch=True):
        self.store=store;self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.db=self.root/'jobs.sqlite3';self.lock=threading.Lock();self.pool=ThreadPoolExecutor(max_workers=1)
        self.launch=launch
        with closing(self.connect()) as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, session_id TEXT, fingerprint TEXT, status TEXT, body TEXT)')
            rows=conn.execute("SELECT id,body FROM jobs WHERE status IN ('queued','running')").fetchall()
            for rid,body in rows:
                value=json.loads(body);value.update(status='interrupted',message='Xử lý bị ngắt. Bấm thử lại để tiếp tục.',error='service_restarted')
                conn.execute('UPDATE jobs SET status=?,body=? WHERE id=?',('interrupted',json.dumps(value,ensure_ascii=False),rid))
            conn.commit()

    def connect(self):return sqlite3.connect(self.db,timeout=30)

    def latest(self,sid):
        self.store._find(sid)
        with closing(self.connect()) as conn:row=conn.execute('SELECT body FROM jobs WHERE session_id=? ORDER BY rowid DESC LIMIT 1',(sid,)).fetchone()
        return json.loads(row[0]) if row else None

    def start(self,sid,mode='AUDIO'):
        if mode not in ('AUDIO','STEM'):raise SessionStoreError('Loại audio không hợp lệ.',422)
        with self.lock:
            detail=self.store.get(sid);project=detail.get('project') or {};inputs=detail['inputs']
            if not inputs.get('audio') or not inputs.get('lyrics'):raise SessionStoreError('Cần audio và lời bài hát.',422)
            hashes={k:inputs[k]['sha256'] for k in ('audio','lyrics')}
            previous=self.latest(sid)
            if previous and previous['status'] in ('queued','running'):return previous
            if project.get('autoTranscription'):
                if previous and project['autoTranscription']['runId']==previous['id']:
                    previous.update(status='completed',progress=100,message='Bản nháp đã sẵn sàng.',revision=project['revision'])
                    return previous
                raise SessionStoreError('Phiên đã có bản kí âm. Mở để sửa hoặc tạo phiên mới.',409)
            if project.get('notes'):raise SessionStoreError('Phiên đã có nốt; không tự ghi đè chỉnh sửa.',409)
            revision=int(project.get('revision') or 0)
            fingerprint=hashlib.sha256(json.dumps([hashes,mode,revision],sort_keys=True).encode()).hexdigest()
            rid=str(uuid.uuid4());value={'id':rid,'sessionId':sid,'status':'queued','progress':0,'stage':'queued',
                'message':'Đang chờ xử lý…','mode':mode,'expectedRevision':revision,'inputHashes':hashes,'fingerprint':fingerprint}
            with closing(self.connect()) as conn:
                conn.execute('INSERT INTO jobs VALUES (?,?,?,?,?)',(rid,sid,fingerprint,'queued',json.dumps(value,ensure_ascii=False)));conn.commit()
            if self.launch:self.pool.submit(self._run,value)
            return value

    def _run(self,value):
        folder=self.root/value['id'];folder.mkdir(exist_ok=True)
        env=os.environ.copy();repo=Path(__file__).resolve().parent
        cuda=repo/'local_data/runtime/cu128'
        if cuda.is_dir():env['PYTHONPATH']=str(cuda)+os.pathsep+env.get('PYTHONPATH','')
        env['SCORE_ENGINE_SESSION_DIR']=str(self.store.root)
        try:
            with (folder/'worker.log').open('w',encoding='utf-8') as log:
                result=subprocess.run([sys.executable,str(repo/'automatic_worker.py'),'--jobs',str(self.db),'--run',value['id']],
                                      cwd=repo,env=env,stdout=log,stderr=subprocess.STDOUT)
            if result.returncode:job_update(self.db,value['id'],status='failed',message='Xử lý chưa hoàn tất. Có thể thử lại.',error='worker_exit')
        except Exception as error:
            job_update(self.db,value['id'],status='failed',message=str(error),error='worker_start')


def job_read(db,rid):
    with closing(sqlite3.connect(db,timeout=30)) as conn:
        row=conn.execute('SELECT body FROM jobs WHERE id=?',(rid,)).fetchone()
    if not row:raise ValueError('Job không tồn tại.')
    return json.loads(row[0])


def job_update(db,rid,**changes):
    with closing(sqlite3.connect(db,timeout=30)) as conn:
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute('SELECT status,body FROM jobs WHERE id=?',(rid,)).fetchone()
        if not row or row[0] not in ('queued','running'):return False
        value=json.loads(row[1]);value.update(changes)
        conn.execute('UPDATE jobs SET status=?,body=? WHERE id=?',(value['status'],json.dumps(value,ensure_ascii=False),rid));conn.commit()
    return True


def publish_job(db,rid,store,project):
    """Fence old workers against restart/retry while committing the draft.

    The job lock spans the session commit. If a process dies after the session
    commit, start() recovers its runId instead of creating a second draft.
    """
    with closing(sqlite3.connect(db,timeout=30)) as conn:
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute('SELECT status,body FROM jobs WHERE id=?',(rid,)).fetchone()
        if not row or row[0] not in ('queued','running'):raise ValueError('Job đã dừng; không ghi kết quả cũ.')
        spec=json.loads(row[1])
        result=store.apply_command(spec['sessionId'],spec['expectedRevision'],'auto-'+rid,{'type':'apply_auto_transcription',
            'payload':{'project':project,'expectedInputs':spec['inputHashes']}})
        spec.update(status='completed',progress=100,stage='completed',message='Bản kí âm nháp đã sẵn sàng.',
                    revision=result['revision'],notes=len(project['notes']),
                    words=sum(w['kind']!='PLACEHOLDER' for w in project['lyricsDocument']['syllables']),
                    pendingWords=project['autoTranscription']['pendingWords'])
        conn.execute('UPDATE jobs SET status=?,body=? WHERE id=?',('completed',json.dumps(spec,ensure_ascii=False),rid));conn.commit()
    return result
