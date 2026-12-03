"""Measure new word-owned timing/pitch; real sessions are read-only."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from session_store import session_store as store
from singing_pitch import vocal_track,arrange_words
from automatic_score import build_draft
from tools.rerun_all_sessions import clean_document,merge_existing,write


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',action='append');args=parser.parse_args()
    batch=ROOT/'local_data/batch-rerun-2026-12-02';out=ROOT/'local_data/word-performance-2026-12-02';out.mkdir(exist_ok=True)
    manifest=json.loads((batch/'manifest.json').read_text(encoding='utf-8'))
    for entry in manifest['entries']:
        sid=entry['sessionId']
        if args.session and sid not in args.session:continue
        p=store.get(sid)['project'];source=p['source'];doc=clean_document(p)
        words=[w for w in doc['syllables'] if w['kind']!='PLACEHOLDER']
        old_work=batch/entry['runId'];evidence=json.loads((old_work/'evidence.json').read_text(encoding='utf-8'))
        alignment=evidence['alignment']
        if alignment['sourceHash']!=source['sha256']:raise ValueError('Alignment source changed')
        from word_forced_alignment import lyrics_digest
        if alignment['lyricsDigest']!=lyrics_digest(words):raise ValueError('Lyrics changed; realign before proposing')
        work=out/sid;work.mkdir(exist_ok=True)
        if (old_work/'vocal-path.txt').exists():vocal=Path((old_work/'vocal-path.txt').read_text())
        else:vocal=store.get_input(sid,'audio')['path']
        track,metadata=vocal_track(vocal,source,work,lambda f:print(entry['name']+' RMVPE '+str(round(f*100))+'%',flush=True))
        windows,pitches,extras=arrange_words(source,words,alignment['windows'],track)
        bpm=(p.get('analysis')or{}).get('manualBpm')or(p.get('analysis')or{}).get('detectedBpm')or 0
        draft=build_draft(sid,entry['name'],source,doc,windows,pitches,'word-rmvpe-'+sid,bpm)
        draft['wordAlignment']=alignment;candidate=merge_existing(p,draft)
        candidate['pitchTrack']=metadata;candidate['vocalExtras']=extras
        candidate['autoTranscription'].update(algorithm='audio-lyrics/rmvpe-v2',pitchEngine='RMVPE ONNX')
        store._validate_editor_snapshot(p,candidate)
        assert [(w['id'],w['text']) for w in p['lyricsDocument']['syllables']]==[(w['id'],w['text']) for w in candidate['lyricsDocument']['syllables']]
        assert store.get(sid)['project']==p
        report={'sessionId':sid,'name':entry['name'],'expectedRevision':p['revision'],
                'snapshotDigest':hashlib.sha256(json.dumps(p,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
                'words':len(words),'beforeNotes':len(p['notes']),'proposedNotes':len(candidate['notes']),
                'pending':candidate['autoTranscription']['pendingWords'],'review':candidate['autoTranscription']['reviewWords'],
                'vocalExtraCandidates':len(extras),'sessionWrites':0,'pitchEngine':metadata['engine']}
        write(work/'proposal.json',candidate);write(work/'evidence.json',{'windows':windows,'pitches':pitches,'vocalExtras':extras})
        write(work/'report.json',report);print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
