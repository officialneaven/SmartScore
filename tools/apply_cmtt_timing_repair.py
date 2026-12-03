"""Back up and atomically apply the audited revision, preserving other edits."""
import json
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'local_data/cmtt-timing-audit-2026-12-03'
BASE='http://127.0.0.1:8769/api/sessions/'

def main():
    before=json.loads((ROOT/'local_data/cmtt-audit-current.json').read_text(encoding='utf8'))
    proposal=json.loads((WORK/'proposal.json').read_text(encoding='utf8'));sid=before['sessionId']
    r=requests.get(BASE+sid,timeout=60);r.raise_for_status();current=r.json()['project']
    assert current==before,'Session changed; preserve newer edits and rebuild proposal'
    export=requests.get(BASE+sid+'/export',timeout=180);export.raise_for_status()
    (WORK/'before-portable.json').write_bytes(export.content)
    (WORK/'before-project.json').write_text(json.dumps(before,ensure_ascii=False,indent=2),encoding='utf8')
    for key in ('source','lyricsText','project','timelineShiftSamples','scoreAudioOffsetSamples'):
        assert proposal.get(key)==before.get(key),key
    changed_ids={c['after']['id'] for c in proposal['timingAudit']['corrected']}
    for old,new in zip(before['notes'],proposal['notes']):
        if old['id'] not in changed_ids:assert old==new,'Unrelated note changed'
    r=requests.post(BASE+sid+'/commands',timeout=60,json={'expectedRevision':before['revision'],
        'commandId':'cmtt-local-ctc-core-v2-r'+str(before['revision']),
        'command':{'type':'replace_project','payload':proposal}})
    r.raise_for_status()
    r=requests.get(BASE+sid,timeout=60);r.raise_for_status();saved=r.json()['project']
    assert saved['notes']==proposal['notes'];assert saved['lyricsDocument']==proposal['lyricsDocument']
    (WORK/'applied.json').write_text(json.dumps({'sessionId':sid,'beforeRevision':before['revision'],
        'revision':saved['revision'],'changedNotes':len(changed_ids),'words':len(saved['lyricsDocument']['syllables'])},indent=2),encoding='utf8')
    print((WORK/'applied.json').read_text())

if __name__=='__main__':main()
