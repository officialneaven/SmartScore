"""Resumable current-session rerun: backup, fresh CTC v2, RMVPE, guarded apply."""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from automatic_score import build_draft
from ctc_service import infer_words
from singing_pitch import vocal_track,arrange_words,digest
from session_store import LocalSessionStore
from refined_output import _lyrics_in_source_order
from tools.rerun_all_sessions import clean_document,write
from tools.rerun_words_merge import merge_preserving_edits

RUN=ROOT/'local_data/rerun-current-2026-12-03'
SKIP='c9b2cb49-2ed4-459c-a6a1-2a58cb68ed90'
BASE='http://127.0.0.1:8769/api/sessions'

def get(suffix=''):
    r=requests.get(BASE+suffix,timeout=90);r.raise_for_status();return r.json()

def stable(project):
    value={k:v for k,v in project.items() if k!='refinedOutput'}
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def manifest():
    path=RUN/'manifest.json'
    if path.exists():return json.loads(path.read_text(encoding='utf8'))
    entries=[]
    for s in get()['sessions']:
        if s['id']==SKIP:continue
        d=get('/'+s['id']);p=d.get('project')or{}
        if (p.get('project')or{}).get('editorMode')!='words_draft':raise ValueError('Unclassified session: '+s['id'])
        entries.append({'sessionId':s['id'],'name':d['name'],'expectedRevision':p['revision'],'status':'pending'})
    skipped=get('/'+SKIP)['project']
    write(RUN/'skipped-project.json',skipped)
    return {'batch':'current-ctc-v2-2026-12-03','entries':entries,'skipped':{'sessionId':SKIP,'revision':skipped['revision'],'digest':stable(skipped)}}

def checkpoint(m):write(RUN/'manifest.json',m)

def backup(m):
    for e in m['entries']:
        if e.get('backupHash'):continue
        sid=e['sessionId'];d=get('/'+sid);p=d['project'];work=RUN/sid;work.mkdir(exist_ok=True)
        print('BACKUP '+e['name'],flush=True)
        r=requests.get(BASE+'/'+sid+'/export',timeout=240,stream=True);r.raise_for_status()
        target=work/'before-portable.json'
        with target.open('wb') as stream:
            for chunk in r.iter_content(1024*1024):stream.write(chunk)
        if stable(get('/'+sid)['project'])!=stable(p):raise ValueError('Session changed during backup; retry backup '+sid)
        write(work/'before-project.json',p);write(work/'before-detail.json',d)
        e.update(expectedRevision=p['revision'],snapshotDigest=stable(p),backupHash=digest(target),status='backed_up');checkpoint(m)

def analyze(m):
    old_batch=ROOT/'local_data/batch-rerun-2026-12-02'
    old={e['sessionId']:e for e in json.loads((old_batch/'manifest.json').read_text(encoding='utf8'))['entries']}
    for e in m['entries']:
        if e['status'] in ('proposed','applied'):continue
        sid=e['sessionId'];work=RUN/sid;p=json.loads((work/'before-project.json').read_text(encoding='utf8'))
        d=json.loads((work/'before-detail.json').read_text(encoding='utf8'));source=p['source']
        asset=Path(d['folderPath'])/d['inputs']['audio']['path']
        if digest(asset)!=source['sha256']:raise ValueError('Source hash mismatch: '+e['name'])
        marker=old_batch/old[sid]['runId']/'vocal-path.txt'
        vocal=Path(marker.read_text()) if marker.exists() else asset
        doc=clean_document(p);words=[w for w in _lyrics_in_source_order({'lyricsDocument':doc}) if w.get('kind')!='PLACEHOLDER']
        pronunciations={w['id']:{'5':'năm','6':'sáu'}[w['text']] for w in words if 'Bông Hoa' in e['name'] and w['text'] in ('5','6')}
        print('CTC v2 '+e['name']+' '+str(len(words))+' words',flush=True)
        windows,_,_,alignment=infer_words(vocal,source,words,work,lambda f:print('  CTC '+str(round(f*100))+'%',flush=True),pronunciations)
        previous=ROOT/'local_data/word-performance-2026-12-02'/sid
        for cache in previous.glob('rmvpe-*.npz'):
            if not (work/cache.name).exists():shutil.copyfile(cache,work/cache.name)
        track,metadata=vocal_track(vocal,source,work,lambda f:print('  RMVPE '+str(round(f*100))+'%',flush=True))
        arranged,pitches,extras=arrange_words(source,words,windows,track)
        draft=build_draft(sid,p['project'].get('title',e['name']),source,doc,arranged,pitches,m['batch']+'-'+sid)
        draft.update(wordAlignment=alignment,pitchTrack=metadata,vocalExtras=extras)
        draft['autoTranscription'].update(algorithm='audio-lyrics/ctc-local-core-rmvpe-v3',pitchEngine='RMVPE ONNX',analysisStemHash=digest(vocal))
        candidate,merge_report=merge_preserving_edits(p,draft)
        LocalSessionStore._validate_editor_snapshot(p,candidate)
        assert [(w['id'],w['text']) for w in p['lyricsDocument']['syllables']]==[(w['id'],w['text']) for w in candidate['lyricsDocument']['syllables']]
        for key in ('project','analysis','source','lyricsText','timelineShiftSamples','scoreAudioOffsetSamples','engravingLayout'):
            assert p.get(key)==candidate.get(key),key
        assert len(candidate['notes'])+candidate['autoTranscription']['pendingWords']==len(words)
        write(work/'proposal.json',candidate)
        write(work/'evidence.json',{'alignment':alignment,'arrangedWindows':arranged,'pitches':pitches,'pitchTrack':metadata,'merge':merge_report})
        e.update(status='proposed',words=len(words),notes=len(candidate['notes']),pending=candidate['autoTranscription']['pendingWords'],
                 protectedManualNotes=candidate['autoTranscription']['protectedManualNotes'],manualAnchorConflicts=candidate['autoTranscription']['manualAnchorConflicts'])
        checkpoint(m);print('PROPOSED '+json.dumps(e,ensure_ascii=False),flush=True)

def apply(m):
    for e in m['entries']:
        if e['status']=='applied':continue
        if e['status']!='proposed':raise ValueError('Proposal missing')
        sid=e['sessionId'];work=RUN/sid;d=get('/'+sid);p=d['project']
        if p['revision']!=e['expectedRevision'] or stable(p)!=e['snapshotDigest']:
            raise ValueError('Newer edits preserved; proposal must be rebuilt for '+e['name'])
        original=json.loads((work/'before-detail.json').read_text(encoding='utf8'))
        assert {k:v['sha256'] for k,v in d['inputs'].items()}=={k:v['sha256'] for k,v in original['inputs'].items()}
        candidate=json.loads((work/'proposal.json').read_text(encoding='utf8'))
        r=requests.post(BASE+'/'+sid+'/commands',timeout=120,json={'expectedRevision':p['revision'],
            'commandId':m['batch']+'-'+sid,'command':{'type':'replace_project','payload':candidate}})
        r.raise_for_status();saved=get('/'+sid)['project']
        assert saved['notes']==candidate['notes'];assert saved['lyricsDocument']==candidate['lyricsDocument']
        e.update(status='applied',revision=saved['revision']);checkpoint(m)
        print('APPLIED '+json.dumps(e,ensure_ascii=False),flush=True)
    assert stable(get('/'+SKIP)['project'])==m['skipped']['digest'],'Skipped session changed'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',choices=['backup','analyze','apply','all'],default='all');args=parser.parse_args()
    RUN.mkdir(exist_ok=True);m=manifest();checkpoint(m)
    if args.phase in ('backup','all'):backup(m)
    if args.phase in ('analyze','all'):analyze(m)
    if args.phase in ('apply','all'):apply(m)

if __name__=='__main__':main()
