"""Apply verified word/RMVPE proposals with backups and optimistic revisions."""
import hashlib
import json
import shutil
import sys
from contextlib import closing
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from session_store import session_store as store
from session_portable import export_session
from tools.rerun_all_sessions import write,digest

RUN=ROOT/'local_data/word-performance-2026-12-02'


def repair_legacy_newlines(sid,backup):
    """Only repair the proven Windows text-mirror bug, never arbitrary file changes."""
    detail=store.get(sid);folder=Path(detail['folderPath']);p=detail['project']
    with closing(store._connect(folder/store.DB_FILENAME)) as conn:
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute("SELECT * FROM session_inputs WHERE kind='lyrics'").fetchone()
        if row:
            path=folder/row['relative_path'];actual=path.read_bytes();expected=p.get('lyricsDraft',p['lyricsText']).encode('utf-8')
            if hashlib.sha256(actual).hexdigest()!=row['sha256']:
                if hashlib.sha256(expected).hexdigest()!=row['sha256'] or actual!=expected.replace(b'\n',b'\r\n'):
                    raise ValueError('Lyrics asset differs beyond the known newline bug; preserving it')
                raw_backup=backup/(sid+'-lyrics-before-newline-repair.bin')
                if not raw_backup.exists():raw_backup.write_bytes(actual)
                store._atomic_text(path,expected.decode('utf-8'))
                conn.execute("UPDATE session_inputs SET file_mtime_ns=? WHERE kind='lyrics'",(path.stat().st_mtime_ns,))
        conn.commit()


def main():
    backup=RUN/'backups-before-apply';backup.mkdir(exist_ok=True)
    record=RUN/'applied.json';results=json.loads(record.read_text(encoding='utf-8')) if record.exists() else []
    completed={r['sessionId'] for r in results}
    folders=[p.parent for p in RUN.glob('*/report.json')]
    # Back up every target before applying the first musical change.
    for folder in folders:
        report=json.loads((folder/'report.json').read_text(encoding='utf-8'));sid=report['sessionId']
        if sid in completed:continue
        current=store.get(sid)['project']
        if current['revision']!=report['expectedRevision']:raise ValueError('Session changed; rebuild proposal: '+sid)
        portable=backup/(sid+'.json')
        if not portable.exists():
            write(backup/(sid+'-project.json'),current)
            repair_legacy_newlines(sid,backup)
            exported=export_session(store,sid);shutil.move(str(exported),str(portable))
        print('Backed up '+report['name'],flush=True)
    for folder in folders:
        report=json.loads((folder/'report.json').read_text(encoding='utf-8'));sid=report['sessionId']
        if sid in completed:continue
        before=store.get(sid)['project'];candidate=json.loads((folder/'proposal.json').read_text(encoding='utf-8'))
        if before['revision']!=report['expectedRevision']:raise ValueError('Newer edit exists; preserving it: '+sid)
        if hashlib.sha256(json.dumps(before,sort_keys=True,ensure_ascii=False).encode()).hexdigest()!=report['snapshotDigest']:
            raise ValueError('Snapshot differs; rebuild proposal: '+sid)
        store._validate_editor_snapshot(before,candidate)
        for key in ('source','lyricsText','timelineShiftSamples','scoreAudioOffsetSamples'):assert before.get(key)==candidate.get(key),key
        for key in ('chords','barTags','tempoMap'):assert before['project'].get(key)==candidate['project'].get(key),key
        assert [(w['id'],w['text']) for w in before['lyricsDocument']['syllables']]==[(w['id'],w['text']) for w in candidate['lyricsDocument']['syllables']]
        result=store.apply_command(sid,before['revision'],'word-rmvpe-v2-'+sid,{'type':'replace_project','payload':candidate})
        saved=store.get(sid)['project'];assert saved['notes']==result['project']['notes']
        assert saved['lyricsDocument']==result['project']['lyricsDocument']
        item={**report,'revision':saved['revision'],'sessionWrites':1,'backup':str(backup/(sid+'.json')),'backupHash':digest(backup/(sid+'.json'))}
        results.append(item);write(record,results);print('Applied '+json.dumps(item,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
