"""Read-only P5 readiness audit. Never enables strict mode or writes sessions."""
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from contextlib import closing

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from reonset import word_windows_from_ctc, word_windows_from_whisper, cross_check_word_windows
from refined_output import _lyrics_in_source_order

TARGETS={
    '02b7bf72-eae1-4e69-9ec2-5f68c2c668c3':'Bông Hoa Mới',
    '9c328c96-75bd-4fb7-b6a5-be51392887c9':'Chiều Buông',
    'd310d2fe-6497-440e-a0fb-978172f09187':'Tiến Lên Nào, Việt Nam',
}


def main():
    rows=[]
    for sid,name in TARGETS.items():
        db=ROOT/'sessions'/sid/'session.sqlite3'
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as conn:
            raw=conn.execute('SELECT project_json FROM session_info WHERE session_id=?',(sid,)).fetchone()[0]
        project=json.loads(raw)
        ctc=word_windows_from_ctc(project);fallback=word_windows_from_whisper(project)
        missing=cross_check_word_windows(project,ctc)
        pending=cross_check_word_windows(project,fallback)
        rows.append({'id':sid,'name':name,'revision':project.get('revision'),
                     'notes':len(project.get('notes',[])),
                     'words':sum(w.get('kind')!='PLACEHOLDER' for w in _lyrics_in_source_order(project)),
                     'ctcUnresolved':len(missing),'whisperUnresolved':len(pending),
                     'sourceHash':project['source'].get('sha256'),
                     'snapshotDigest':hashlib.sha256(raw.encode()).hexdigest(),
                     'readyToApply':False,'reason':'CTC engine/provenance and complete acoustic proposals must pass before P5; audit only.'})
    report={'sessions':rows,'skipped':['Mùa Muốn Yêu'],'sessionWrites':0}
    out=ROOT/'docs/plan/architect/evidence/strict-word-sessions-2026-12-02'
    out.mkdir(parents=True,exist_ok=True)
    (out/'readiness.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main()
