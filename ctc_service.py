"""Local pinned CTC inference with transcript-locked output, no session writes."""
import json
import subprocess
from pathlib import Path
import numpy as np
import soundfile as sf

from vietnamese_ctc_adapter import load_local_ctc
from word_forced_alignment import align_words,transcript_tokens


def infer_words(vocal,source,words,work,progress,pronunciations=None):
    import torch
    from transformers import Wav2Vec2FeatureExtractor
    root=Path(__file__).resolve().parent;folder=root/'local_data/models/vietnamese-ctc'
    if not (folder/'pinned_revision.txt').is_file():raise RuntimeError('Chưa có model căn lời tiếng Việt trên máy.')
    revision=(folder/'pinned_revision.txt').read_text().strip();vocab=json.loads((folder/'vocab.json').read_text(encoding='utf-8'))
    usable=[];unsupported=[];pronunciations=pronunciations or {}
    if set(pronunciations)-{w['id'] for w in words}:raise ValueError('Pronunciation mapping refers to missing words')
    for word in words:
        try:transcript_tokens([word],vocab,{word['id']:pronunciations[word['id']]} if word['id'] in pronunciations else None);usable.append(word)
        except ValueError:unsupported.append(word)
    decoded=work/'vocal-16k.wav'
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(vocal),'-ar','16000','-ac','2',str(decoded)],check=True,timeout=180)
    audio,rate=sf.read(decoded,dtype='float32',always_2d=True)
    signal=audio[:,int(np.argmax(np.mean(audio.astype(np.float64)**2,axis=0)))]
    if abs(len(signal)/rate-source['duration'])>.1:raise ValueError('Thời lượng vocal khác audio gốc; chưa thể căn chung timeline.')
    if not usable:return [],signal,rate,{'modelRevision':revision,'unsupportedWordIds':[w['id'] for w in unsupported]}
    model=load_local_ctc(folder);device='cuda' if torch.cuda.is_available() else 'cpu';model=model.to(device).eval()
    extractor=Wav2Vec2FeatureExtractor.from_pretrained(folder,local_files_only=True)
    outputs=[];clocks=[];core=20*rate;context=rate
    stride=1;receptive=1
    for kernel,step in zip(model.config.conv_kernel,model.config.conv_stride):receptive+=(kernel-1)*stride;stride*=step
    for start in range(0,len(signal),core):
        end=min(start+core,len(signal));left=max(0,start-context);right=min(len(signal),end+context)
        part=signal[left:right]
        if len(part)<receptive:raise ValueError('Audio quá ngắn để căn lời.')
        inputs=extractor(part,sampling_rate=rate,return_tensors='pt')
        with torch.inference_mode():logits=model(inputs.input_values.to(device)).logits[0].log_softmax(-1).cpu().numpy()
        centers=(left+np.arange(len(logits))*stride+(receptive-1)/2)/rate
        mask=(centers>=start/rate)&(centers<end/rate);outputs.append(logits[mask]);clocks.append(centers[mask])
        progress(end/len(signal))
    emissions=np.concatenate(outputs);centers=np.concatenate(clocks)
    if emissions.shape[0]*(sum(len(w['text']) for w in usable)*2+1)>200_000_000:raise ValueError('Bài quá dài để căn trong một lượt; hãy chia audio và lời thành các phần.')
    evidence=align_words(emissions,centers,usable,vocab,model.config.pad_token_id,source,revision,{w['id']:pronunciations[w['id']] for w in usable if w['id'] in pronunciations})
    evidence['unsupportedWordIds']=[w['id'] for w in unsupported]
    # Omitting an unsupported pronunciation from acoustic matching must be visible.
    if unsupported:
        for window in evidence['windows']:
            window['reasons'].append('unsupported_words_in_transcript')
    del model
    if torch.cuda.is_available():torch.cuda.empty_cache()
    return evidence['windows'],signal,rate,evidence
