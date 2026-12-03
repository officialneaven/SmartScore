"""Isolated automatic transcription worker. Never finalizes or overwrites edits."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

from automatic_jobs import job_read,job_update,publish_job
from automatic_score import lyric_document,build_draft


def run(db,rid):
    from server import session_store,ffprobe,separate_vocals,robust_bpm
    from ctc_service import infer_words
    from singing_pitch import vocal_track,arrange_words
    spec=job_read(db,rid);sid=spec['sessionId'];work=Path(db).parent/rid;work.mkdir(exist_ok=True)
    def progress(stage,value,message):
        if not job_update(db,rid,status='running',stage=stage,progress=value,message=message):raise RuntimeError('Job đã dừng hoặc được thay thế.')
    try:
        progress('inputs',3,'Đang đọc audio và lời bài hát…')
        detail=session_store.get(sid)
        if {k:detail['inputs'][k]['sha256'] for k in ('audio','lyrics')}!=spec['inputHashes']:raise ValueError('Nguồn đã thay đổi. Thử lại với nguồn mới.')
        asset=session_store.get_input(sid,'audio')['path'];local=work/('source'+asset.suffix);shutil.copyfile(asset,local)
        lyric_bytes=session_store.get_input(sid,'lyrics')['path'].read_bytes()
        if hashlib.sha256(local.read_bytes()).hexdigest()!=spec['inputHashes']['audio'] or hashlib.sha256(lyric_bytes).hexdigest()!=spec['inputHashes']['lyrics']:
            raise ValueError('Nguồn thay đổi trong khi đọc. Thử lại với nguồn mới.')
        lyrics=lyric_bytes.decode('utf-8')
        doc=lyric_document(lyrics,sid);meta=ffprobe(local)
        if not 0<float(meta.get('duration') or 0)<=1200:raise ValueError('Audio cần có thời lượng từ trên 0 đến 20 phút.')
        source={**meta,'name':asset.name,'sha256':spec['inputHashes']['audio'],'format':'AUDIO_MIX' if spec['mode']=='AUDIO' else 'VOCAL_STEM'}
        progress('vocal',10,'Đang tách giọng hát…' if spec['mode']=='AUDIO' else 'Đang chuẩn bị vocal…')
        vocal,_=separate_vocals(local,work) if spec['mode']=='AUDIO' else (local,{})
        progress('alignment',35,'Đang căn từng từ theo giọng hát…')
        words=[w for w in doc['syllables'] if w['kind']!='PLACEHOLDER']
        windows,signal,rate,evidence=infer_words(vocal,source,words,work,lambda fraction:progress('alignment',35+round(fraction*35),'Đang căn từng từ theo giọng hát…'))
        progress('pitch',72,'Đang đo cao độ RMVPE trên toàn bộ vocal…')
        track,pitch_metadata=vocal_track(vocal,source,work,lambda fraction:progress('pitch',72+round(fraction*14),'Đang đo cao độ RMVPE trên toàn bộ vocal…'))
        arranged,pitches,extras=arrange_words(source,words,windows,track)
        progress('draft',88,'Đang tạo bản nháp và đánh dấu phần cần rà…')
        try:bpm,_=robust_bpm(local)
        except Exception:bpm=0
        project=build_draft(sid,detail['name'],source,doc,arranged,pitches,rid,bpm)
        project['wordAlignment']=evidence
        project['vocalExtras']=extras
        project['pitchTrack']=pitch_metadata
        project['autoTranscription'].update(algorithm='audio-lyrics/rmvpe-v2',pitchEngine='RMVPE ONNX')
        project['autoTranscription']['analysisStemHash']=hashlib.sha256(vocal.read_bytes()).hexdigest()
        (work/'evidence.json').write_text(json.dumps({'alignment':evidence,'arrangedWindows':arranged,'pitches':pitches,'pitchTrack':pitch_metadata,'vocalExtras':extras},ensure_ascii=False),encoding='utf-8')
        progress('saving',95,'Đang lưu bản nháp…')
        publish_job(db,rid,session_store,project)
    except Exception as error:
        job_update(db,rid,status='failed',message=str(error),error=type(error).__name__)
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--jobs',required=True);parser.add_argument('--run',required=True)
    args=parser.parse_args();run(args.jobs,args.run)
