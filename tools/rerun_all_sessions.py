"""User-authorized 2026-12-02 batch. Resume manifest; portable backups before writes."""
import copy
import hashlib
import json
import shutil
import sys
import uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from session_store import session_store as store
from session_portable import export_session
from automatic_score import lyric_document,build_draft
from ctc_service import infer_words
from reonset import pitch_from_windows
from refined_output import _lyrics_in_source_order
from server import ffprobe,separate_vocals,robust_bpm
from pypdf import PdfReader

RUN=ROOT/'local_data/batch-rerun-2026-12-02';FINAL=Path('E:/Suno & Copyright/FINAL')
EXISTING=[('02b7bf72-eae1-4e69-9ec2-5f68c2c668c3',None),
          ('9c328c96-75bd-4fb7-b6a5-be51392887c9','Chieu Buong- ANHTUtran.wav'),
          ('d310d2fe-6497-440e-a0fb-978172f09187','Tiến Lên Nào, Việt Nam FINAL.wav')]
NEW=[('Bông Hoa Mới FINAL','Bông Hoa Mới - ANHTUtran.wav','LYRICS_ BÔNG HOA MỚI.pdf'),
     ('Cứ Mãi Thế Thôi FINAL','Cứ Mãi Thế Thôi - ANHTUtran.wav','LYRICS_ CMTT.pdf')]

def digest(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def write(path,value):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)

def clean_document(original):
    doc=copy.deepcopy(original['lyricsDocument']);doc['rawSource']=original['lyricsText']
    for key in ('plannedBars','barPlan','sectionTimeline','alignmentEvidence'):doc.pop(key,None)
    for word in doc['syllables']:
        word.setdefault('kind','LEXICAL')
        for key in ('targetSample','vocalTiming','review','timing','mappingEvidence','acousticEvidence'):word.pop(key,None)
        word.update(attachedNoteIds=[],unassigned=word.get('kind')!='PLACEHOLDER')
        if word.get('text','').strip() and not any(c.isalnum() for c in word['text']):word['kind']='PLACEHOLDER';word['unassigned']=False
    return doc

def merge_existing(original,draft):
    result=copy.deepcopy(original)
    for key in ('notes','lyricsDocument','autoTranscription','unassignedSyllables','wordAlignment'):
        if key in draft:result[key]=draft[key]
    result['syllables']=[];result['project']['editorMode']='words_draft';result['status']='DRAFT'
    for key in ('refinedOutput','finalization','lyricCoverage','pitchReview','reonsetProposal'):result.pop(key,None)
    delta=int(result.get('timelineShiftSamples') or 0)-int(result.get('scoreAudioOffsetSamples') or 0)
    for note in result['notes']:note['startSample']+=delta;note['endSample']+=delta
    for word in result['lyricsDocument']['syllables']:
        if 'targetSample' in word:word['targetSample']+=delta
        for key in ('candidateStartSample','candidateEndSample'):
            if key in word.get('review',{}):word['review'][key]+=delta
    return result

def main():
    RUN.mkdir(parents=True,exist_ok=True);manifest_path=RUN/'manifest.json'
    manifest=json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {'batch':'rerun-2026-12-02','backups':{},'entries':[],
        'skipped':[{'id':'c9b2cb49-2ed4-459c-a6a1-2a58cb68ed90','name':'Mùa Muốn Yêu FINAL','reason':'User previously skipped; no authoritative lyrics/PDF'}]}
    def checkpoint():write(manifest_path,manifest)
    def progress(entry,stage,message):entry.update(stage=stage,message=message);checkpoint();print(entry.get('name','')+' · '+stage+' · '+message,flush=True)
    backup_dir=RUN/'backups';backup_dir.mkdir(exist_ok=True)
    # All pre-existing sessions, including the explicitly skipped one, are recoverable.
    for summary in store.list():
        sid=summary['id']
        if sid in {e.get('sessionId') for e in manifest['entries'] if e.get('new')}:continue
        if sid in manifest['backups']:continue
        print('Backup '+summary['name'],flush=True);detail=store.get(sid);p=detail.get('project')or{}
        exported=export_session(store,sid);destination=backup_dir/(sid+'.json');shutil.move(str(exported),str(destination))
        manifest['backups'][sid]={'path':str(destination),'sha256':digest(destination),'revision':p.get('revision'),
            'notes':len(p.get('notes',[])),'words':len((p.get('lyricsDocument')or{}).get('syllables',[]))}
        write(backup_dir/(sid+'-project.json'),p);checkpoint()
    if not manifest['entries']:
        for sid,filename in EXISTING:
            detail=store.get(sid);p=detail['project']
            if filename and digest(FINAL/filename)!=detail['inputs']['source_audio']['sha256']:raise ValueError('FINAL source differs: '+filename)
            manifest['entries'].append({'sessionId':sid,'name':detail['name'],'new':False,'status':'pending','runId':str(uuid.uuid4()),'expectedRevision':p['revision'],'finalFile':filename})
        for name,audio,pdf in NEW:manifest['entries'].append({'name':name,'new':True,'status':'pending','runId':str(uuid.uuid4()),'audio':audio,'pdf':pdf})
        checkpoint()
    for entry in manifest['entries']:
        if entry['status']=='completed':continue
        work=RUN/entry['runId'];work.mkdir(exist_ok=True)
        try:
            if entry['new'] and not entry.get('sessionId'):
                entry['sessionId']=store.create(entry['name'])['id'];entry['expectedRevision']=0;checkpoint()
            sid=entry['sessionId'];current=store.get(sid);p=current.get('project') or {}
            if (p.get('autoTranscription')or{}).get('runId')==entry['runId']:
                entry.update(status='completed',revision=p['revision'],notes=len(p['notes']),pendingWords=p['autoTranscription']['pendingWords']);checkpoint();continue
            if int(p.get('revision')or 0)!=entry['expectedRevision']:raise ValueError('Revision changed; preserving newer edits')
            entry['status']='running';progress(entry,'inputs','Đọc nguồn đã xác minh')
            if entry['new']:
                asset=FINAL/entry['audio'];pdf=FINAL/entry['pdf'];text='\n'.join(page.extract_text()or'' for page in PdfReader(pdf).pages)
                store.save_input(sid,'audio',asset.name,asset.read_bytes(),'audio/wav')
                store.save_input(sid,'lyrics','source lyrics',text.encode('utf-8'),'text/markdown; charset=utf-8')
                current=store.get(sid);folder=Path(current['folderPath'])/'references';folder.mkdir(exist_ok=True);shutil.copyfile(pdf,folder/pdf.name)
                source={**ffprobe(asset),'sha256':digest(asset),'name':asset.name,'format':'AUDIO_MIX'};doc=lyric_document(text,sid)
                progress(entry,'vocal','Tách vocal từ file FINAL đầy đủ')
                marker=work/'vocal-path.txt'
                if marker.exists() and Path(marker.read_text()).is_file():vocal=Path(marker.read_text())
                else:vocal,_=separate_vocals(asset,work);marker.write_text(str(vocal))
                try:bpm,_=robust_bpm(asset)
                except Exception:bpm=0
            else:
                p=json.loads((backup_dir/(sid+'-project.json')).read_text(encoding='utf-8'))
                source=p['source'];asset=store.get_input(sid,'audio')['path'];vocal=asset
                if digest(asset)!=source['sha256']:raise ValueError('Source hash changed')
                doc=clean_document(p);bpm=(p.get('analysis')or{}).get('manualBpm')or(p.get('analysis')or{}).get('detectedBpm')or 0
            entry['inputHashes']={k:v['sha256'] for k,v in current['inputs'].items() if k in ('audio','lyrics')}
            words=[w for w in _lyrics_in_source_order({'lyricsDocument':doc}) if w.get('kind')!='PLACEHOLDER']
            pronunciations={w['id']:{'5':'năm','6':'sáu'}[w['text']] for w in words if 'Bông Hoa' in entry['name'] and w['text'] in ('5','6')}
            candidate_path=work/'draft.json'
            if candidate_path.exists():candidate=json.loads(candidate_path.read_text(encoding='utf-8'))
            else:
                progress(entry,'alignment',f'Căn {len(words)} từ theo vocal')
                windows,signal,rate,evidence=infer_words(vocal,source,words,work,lambda f:progress(entry,'alignment',f'{round(f*100)}% acoustic frames'),pronunciations)
                progress(entry,'pitch','Đo cao độ trong từng word window')
                pitches=pitch_from_windows({'source':source,'lyricsDocument':doc},windows,signal,rate)
                draft=build_draft(sid,entry['name'],source,doc,windows,pitches,entry['runId'],bpm);draft['wordAlignment']=evidence
                draft['autoTranscription'].update(batch=manifest['batch'],analysisStemHash=digest(vocal))
                write(work/'evidence.json',{'alignment':evidence,'pitches':pitches})
                candidate=draft if entry['new'] else merge_existing(p,draft);write(candidate_path,candidate)
            progress(entry,'validating','Kiểm số từ, liên kết, source và hợp âm')
            store._validate_editor_snapshot(p,candidate)
            assert [(w['id'],w['text']) for w in candidate['lyricsDocument']['syllables']]==[(w['id'],w['text']) for w in doc['syllables']]
            count=sum(w.get('kind')!='PLACEHOLDER' for w in doc['syllables'])
            assert len(candidate['notes'])+candidate['autoTranscription']['pendingWords']==count
            if not entry['new']:assert candidate['project']['chords']==p['project']['chords']
            latest=store.get(sid)
            if {k:v['sha256'] for k,v in latest['inputs'].items() if k in ('audio','lyrics')}!=entry['inputHashes']:raise ValueError('Inputs changed during processing')
            command={'type':'apply_auto_transcription','payload':{'project':candidate,'expectedInputs':entry['inputHashes']}} if entry['new'] else {'type':'replace_project','payload':candidate}
            result=store.apply_command(sid,entry['expectedRevision'],'batch-'+entry['runId'],command)
            saved=store.get(sid)['project'];assert saved['notes']==result['project']['notes'];assert saved['lyricsDocument']==result['project']['lyricsDocument']
            entry.update(status='completed',revision=saved['revision'],notes=len(saved['notes']),words=count,totalTokens=len(doc['syllables']),
                         pendingWords=saved['autoTranscription']['pendingWords'],reviewWords=saved['autoTranscription']['reviewWords'])
            progress(entry,'completed',f"{entry['notes']} nốt / {entry['words']} từ; {entry['pendingWords']} từ chờ")
        except Exception as error:
            entry.update(status='failed',error=str(error));progress(entry,'failed',str(error))
            import traceback;traceback.print_exc()
    checkpoint();print('BATCH FINISHED',flush=True)

if __name__=='__main__':main()
