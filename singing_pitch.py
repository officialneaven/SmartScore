"""Full-vocal RMVPE evidence, then word-owned timing/pitch proposals.

No old MIDI events or lyric rewrites are inputs. Low CTC support is a review
flag, not a reason to skip pitch inference. Missing acoustic evidence stays pending.
"""
import copy
import hashlib
import json
from pathlib import Path

import numpy as np
from word_forced_alignment import is_vocalise

ALGORITHM='word-vocal-rmvpe/v1'
MODEL_SHA256='5370e71ac80af8b4b7c793d27efd51fd8bf962de3a7ede0766dac0befa3660fd'


def digest(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def vocal_track(vocal,source,work,progress=lambda fraction:None):
    import librosa
    from rmvpe_onnx import RMVPE,default_model_path
    model_path=default_model_path()
    if not model_path.is_file() or digest(model_path)!=MODEL_SHA256:
        raise RuntimeError('Thiếu model RMVPE đã xác minh; không thay bằng bộ đo cao độ khác.')
    metadata={'algorithm':ALGORITHM,'engine':'RMVPE ONNX 0.2.3','modelHash':MODEL_SHA256,
              'stemHash':digest(vocal),'sourceHash':source['sha256'],'sampleRate':source['sampleRate'],
              'duration':source['duration'],'timeDomain':'source','chunkSeconds':20,'contextSeconds':1}
    work=Path(work);work.mkdir(parents=True,exist_ok=True)
    key=hashlib.sha256(json.dumps(metadata,sort_keys=True).encode()).hexdigest()
    cache=work/('rmvpe-'+key+'.npz')
    if cache.is_file():
        with np.load(cache,allow_pickle=False) as data:
            track={name:data[name].copy() for name in ('time','freq','confidence')}
        progress(1);return track,metadata
    signal,rate=librosa.load(vocal,sr=16000,mono=True)
    if abs(len(signal)/rate-source['duration'])>.1:
        raise ValueError('Thời lượng vocal không khớp nguồn; không ghép sai clock.')
    # CPU execution keeps inference independent of the CTC GPU allocator.
    # Same pinned model as the original pipeline; context prevents hard chunk cuts.
    model=RMVPE(model_path=model_path,device='cpu');tracks=[];core=20*rate
    for start in range(0,len(signal),core):
        end=min(len(signal),start+core);left=max(0,start-rate);right=min(len(signal),end+rate)
        times,freq,conf,*_=model.predict(signal[left:right],rate)
        times=np.asarray(times)+left/rate
        mask=(times>=start/rate)&(times<end/rate)
        tracks.append((times[mask],np.asarray(freq)[mask],np.asarray(conf)[mask]))
        progress(end/len(signal))
    track={name:np.concatenate([row[i] for row in tracks]) for i,name in enumerate(('time','freq','confidence'))}
    temp=cache.with_suffix('.tmp.npz');np.savez_compressed(temp,**track);temp.replace(cache)
    return track,metadata


def _islands(indices,times,gap=.05):
    if not len(indices):return []
    return np.split(indices,np.flatnonzero(np.diff(times[indices])>gap)+1)


def arrange_words(source,words,windows,track):
    """Measure near each acoustic anchor inside disjoint word ownership cells.

    The search extends at most 180ms beyond CTC. It cannot leap over an adjacent
    word or borrow a distant vocal event to improve completion statistics.
    """
    rate=source['sampleRate'];limit=round(rate*source['duration'])
    times,freq,conf=(np.asarray(track[k],dtype=float) for k in ('time','freq','confidence'))
    if any(a.ndim!=1 for a in (times,freq,conf)) or not len(times)==len(freq)==len(conf):
        raise ValueError('Invalid RMVPE frame vectors')
    if not np.isfinite(times).all() or np.any(np.diff(times)<=0):raise ValueError('Invalid RMVPE source clock')
    by_id={w['wordId']:w for w in windows}
    if len(by_id)!=len(windows):raise ValueError('Duplicate word window')
    if set(by_id)-{w['id'] for w in words}:raise ValueError('Unknown word in acoustic windows')
    valid={}
    for word in words:
        window=by_id.get(word['id'],{});a=window.get('startSample');b=window.get('endSample')
        if (type(a) is int and type(b) is int and 0<=a<b<=limit
                and window.get('sourceHash')==source['sha256'] and window.get('sampleRate')==rate
                and window.get('timeDomain')=='source'):
            valid[word['id']]=(a,b)
    ordered=[word['id'] for word in words if word['id'] in valid]
    invalid=set()
    for first,second in zip(ordered,ordered[1:]):
        if valid[first][1]>valid[second][0]:invalid.update((first,second))
    voiced=np.isfinite(freq)&np.isfinite(conf)&(freq>=65)&(freq<=1200)&(conf>=.08)&(times>=0)&(times<source['duration'])
    result=[];pitches=[];used=np.zeros(len(times),dtype=bool)
    for word in words:
        wid=word['id'];original=by_id.get(wid,{});window=copy.deepcopy(original)
        window.setdefault('wordId',wid);window.setdefault('reasons',[])
        pitch={'wordId':wid,'source':'rmvpe','status':'unresolved','midi':None}
        result.append(window);pitches.append(pitch)
        if wid not in valid or wid in invalid:
            window['status']='unresolved';pitch['reason']='invalid_word_clock';continue
        a,b=valid[wid];index=ordered.index(wid)
        if (original.get('acousticCore',{}).get('status')=='ambiguous'
                or (b-a>2*rate and not is_vocalise(word))):
            # A broad CTC envelope is not evidence that any pitch inside belongs
            # to this word (e.g. an intro consonant 18 seconds before its vowel).
            window['status']='unresolved';pitch['reason']='ambiguous_word_anchor'
            window['reasons']=list(dict.fromkeys(window['reasons']+['fragmented_ctc_anchor']))
            continue
        left=max(0,a-round(.18*rate));right=min(limit,b+round(.18*rate))
        if index:left=max(left,(valid[ordered[index-1]][1]+a)//2)
        if index+1<len(ordered):right=min(right,(b+valid[ordered[index+1]][0])//2)
        candidates=np.flatnonzero(voiced&(times>=left/rate)&(times<right/rate))
        islands=_islands(candidates,times)
        if not islands:
            pitch['reason']='no_voiced_frames_near_word';continue
        # Prefer real support inside the supplied anchor, then nearest voiced island.
        def rank(indices):
            overlap=np.sum((times[indices]>=a/rate)&(times[indices]<b/rate))
            distance=max(a/rate-times[indices[-1]],times[indices[0]]-b/rate,0)
            return (int(overlap),-distance,len(indices))
        chosen=max(islands,key=rank)
        if len(chosen)<4:
            pitch['reason']='insufficient_voiced_support';continue
        start=max(left,round((times[chosen[0]]-.005)*rate))
        end=min(right,round((times[chosen[-1]]+.005)*rate))
        # Include consonant evidence only when adjacent to the measured vowel.
        if 0<=start-a<=round(.08*rate):start=a
        if 0<=b-end<=round(.08*rate):end=b
        if end-start<round(.04*rate):pitch['reason']='insufficient_duration';continue
        values=69+12*np.log2(freq[chosen]/440);rounded=np.rint(values).astype(int)
        bins=np.unique(rounded);weights=np.array([conf[chosen][rounded==v].sum() for v in bins])
        midi=int(bins[np.argmax(weights)])
        if not 0<=midi<=127:continue
        support=float(np.sum(rounded==midi)/len(chosen))
        cents=float(np.median(values[rounded==midi])-midi)*100
        reasons=list(window['reasons'])
        approximate=window.get('status')=='unresolved' or start!=a or end!=b
        if approximate:reasons.append('approximate_timing')
        if support<.7 or np.ptp(values)>1.4:reasons.append('pitch_varies')
        window.update(startSample=start,endSample=end,status='approximate' if approximate else 'review',
                      reasons=list(dict.fromkeys(reasons)),ctcStartSample=a,ctcEndSample=b,
                      algorithm=ALGORITHM)
        pitch.update(status='review',midi=midi,pitchCents=round(cents,2),support=round(support,3),
                     pitchEvidence={'source':'rmvpe','sampleRate':rate,'timeDomain':'source',
                                    'sourceHash':source['sha256'],'frames':[
                                        {'audioSample':round(times[i]*rate),'f0Hz':round(float(freq[i]),3),
                                         'confidence':round(float(conf[i]),4)} for i in chosen]})
        used[chosen]=True
    extras=[]
    for indices in _islands(np.flatnonzero(voiced&~used),times,gap=.06):
        if len(indices)<12:continue
        extras.append({'startSample':max(0,round((times[indices[0]]-.005)*rate)),
                       'endSample':min(limit,round((times[indices[-1]]+.005)*rate)),
                       'status':'needs_review','source':'rmvpe','timeDomain':'source',
                       'reason':'vocal_outside_placed_words','text':None})
    for extra in extras:
        extra['id']=hashlib.sha256(f"{source['sha256']}:{extra['startSample']}:{extra['endSample']}".encode()).hexdigest()[:24]
    return result,pitches,extras
