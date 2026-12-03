"""Local CTC prototype, three allowlisted sessions. Writes proposals only.

Run with local CUDA PYTHONPATH. Model must already exist; no remote code loading.
This model is CC-BY-NC-4.0: local evaluation only, not bundled for release.
"""
import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from contextlib import closing

import numpy as np
import soundfile as sf

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tools.audit_strict_readiness import TARGETS
from word_forced_alignment import align_words,lyrics_digest,ALGORITHM
from refined_output import _lyrics_in_source_order
from reonset import pitch_from_windows,cross_check_word_windows,whisper_word_frames


def write_json(path,value):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temp.replace(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session',choices=list(TARGETS),action='append')
    parser.add_argument('--sample-seconds',type=int,default=0,help='P0 decode smoke only; no full alignment')
    parser.add_argument('--pronunciations',type=Path,help='User-confirmed sessionId -> wordId -> spoken text JSON; display text is unchanged')
    args=parser.parse_args()
    pronunciation_maps=json.loads(args.pronunciations.read_text(encoding='utf-8-sig')) if args.pronunciations else {}
    import torch
    from transformers import Wav2Vec2FeatureExtractor
    from vietnamese_ctc_adapter import load_local_ctc
    folder=ROOT/'local_data/models/vietnamese-ctc';revision=(folder/'pinned_revision.txt').read_text().strip()
    model=load_local_ctc(folder)
    device='cuda' if torch.cuda.is_available() else 'cpu';model=model.to(device).eval()
    extractor=Wav2Vec2FeatureExtractor.from_pretrained(folder,local_files_only=True)
    vocab=json.loads((folder/'vocab.json').read_text(encoding='utf-8'));inverse={v:k for k,v in vocab.items()}
    blank=model.config.pad_token_id;output=ROOT/'local_data/strict-word-alignment-2026-12-02';output.mkdir(parents=True,exist_ok=True)
    print(json.dumps({'device':device,'modelRevision':revision,'weightsExact':True}),flush=True)
    for sid in args.session or TARGETS:
        session=ROOT/'sessions'/sid;db=session/'session.sqlite3'
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as conn:
            raw=conn.execute('SELECT project_json FROM session_info WHERE session_id=?',(sid,)).fetchone()[0]
            audio=conn.execute("SELECT relative_path FROM session_inputs WHERE kind='audio'").fetchone()[0]
        project=json.loads(raw);source=project['source'];asset=(session/audio).resolve()
        if session.resolve() not in asset.parents:raise ValueError('Audio outside session')
        with asset.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        if digest!=source.get('sha256'):raise ValueError('Source hash changed')
        all_words=[w for w in _lyrics_in_source_order(project) if w.get('kind')!='PLACEHOLDER']
        # Existing PDF parser can misclassify standalone parentheses as lexical words.
        # Preserve IDs/text as a proposed classification diff; never delete source text.
        punctuation=[w for w in all_words if str(w.get('text','')).strip() and all(
            unicodedata.category(c).startswith(('P','Z')) for c in w['text'])]
        punctuation_ids={w['id'] for w in punctuation}
        words=[w for w in all_words if w['id'] not in punctuation_ids]
        analysis_project=json.loads(raw)
        for w in (analysis_project.get('lyricsDocument') or {}).get('syllables',[]):
            if w['id'] in punctuation_ids:w['kind']='PLACEHOLDER'
        pronunciations=pronunciation_maps.get(sid,{})
        run=output/sid;run.mkdir(exist_ok=True)
        manifest={'sessionId':sid,'expectedRevision':project['revision'],'sourceHash':digest,
                  'snapshotDigest':hashlib.sha256(raw.encode()).hexdigest(),'lyricsDigest':lyrics_digest(words),
                  'modelRevision':revision,'algorithm':ALGORITHM,'modelLicense':'CC-BY-NC-4.0; evaluation only',
                  'status':'decoding','sessionWrites':0,'userConfirmedPronunciations':pronunciations,
                  'proposedNonSpokenTokens':[{'wordId':w['id'],'text':w['text'],'kind':'PLACEHOLDER'} for w in punctuation]}
        write_json(run/'manifest.json',manifest)
        with tempfile.TemporaryDirectory() as tmp:
            wav=Path(tmp)/'vocal.wav'
            subprocess.run(['ffmpeg','-v','error','-y','-i',str(asset),'-ar','16000','-ac','2',str(wav)],check=True)
            signal,rate=sf.read(wav,dtype='float32',always_2d=True)
        signal=signal[:,int(np.argmax(np.mean(signal.astype(np.float64)**2,axis=0)))]
        if args.sample_seconds:signal=signal[:args.sample_seconds*rate]
        key=hashlib.sha256(f'{digest}:{revision}:chunks20-context1-v1:{len(signal)}'.encode()).hexdigest()
        cache=run/(key+'.npz')
        if cache.exists():
            with np.load(cache) as data:log_probs=data['log_probs'];centers=data['centers']
        else:
            outputs=[];clocks=[];core=20*rate;context=rate
            for start in range(0,len(signal),core):
                end=min(start+core,len(signal));left=max(0,start-context);right=min(len(signal),end+context)
                inputs=extractor(signal[left:right],sampling_rate=rate,return_tensors='pt')
                with torch.inference_mode():emissions=model(inputs.input_values.to(device)).logits[0].log_softmax(-1).cpu().numpy()
                # Conv stack: stride 320, receptive field 400 samples (config verified).
                frame_centers=(left+np.arange(len(emissions))*320+199.5)/rate
                mask=(frame_centers>=start/rate)&(frame_centers<end/rate)
                outputs.append(emissions[mask]);clocks.append(frame_centers[mask])
                print(json.dumps({'session':sid,'decodedSeconds':round(end/rate,2)}),flush=True)
            log_probs=np.concatenate(outputs);centers=np.concatenate(clocks)
            np.savez_compressed(cache,log_probs=log_probs,centers=centers)
        if args.sample_seconds:
            ids=log_probs.argmax(axis=1);tokens=[int(v) for i,v in enumerate(ids) if v!=blank and (i==0 or ids[i-1]!=v)]
            decoded=''.join(inverse.get(v,'?') for v in tokens).replace('|',' ')
            manifest.update(status='smoke_only',seconds=args.sample_seconds,decodedText=decoded)
            write_json(run/'smoke.json',manifest);print(json.dumps(manifest,ensure_ascii=False),flush=True);continue
        try:
            evidence=align_words(log_probs,centers,words,vocab,blank,source,revision,pronunciations)
        except ValueError as error:
            manifest.update(status='unresolved_transcript',reason=str(error),words=len(words),readyToApply=False)
            write_json(run/'manifest.json',manifest);print(json.dumps(manifest,ensure_ascii=False),flush=True)
            continue
        windows=evidence['windows'];pitch=pitch_from_windows(analysis_project,windows,signal,rate)
        invalid={w['wordId'] for w in cross_check_word_windows(analysis_project,windows)}
        whisper=whisper_word_frames(project)
        for window,item in zip(windows,pitch):
            if window['wordId'] in invalid:window['reasons'].append('window_invalid_or_unresolved')
            if item['status']=='unresolved':
                window['reasons'].append('missing_or_ambiguous_f0' if 'pitchEvidence' in item else 'pitch_blocked_by_window')
            if frame:=whisper.get(window['wordId']):
                window['whisperOnsetDeltaMs']=round((window['startSample']/source['sampleRate']-frame['start'])*1000)
                if abs(window['whisperOnsetDeltaMs'])>250:window['reasons'].append('whisper_disagreement')
            window['status']='unresolved' if window['reasons'] else 'review'
        manifest.update(status='proposal_only',words=len(words),unresolved=sum(w['status']=='unresolved' for w in windows),
                        pitchUnresolved=sum(p['status']=='unresolved' for p in pitch),
                        review=sum(w['status']=='review' for w in windows),
                        requiresListening=True,readyToApply=False)
        write_json(run/'proposal.json',{'manifest':manifest,'alignment':evidence,'pitches':pitch})
        write_json(run/'manifest.json',manifest);print(json.dumps(manifest,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
