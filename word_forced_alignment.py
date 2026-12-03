"""Transcript-locked CTC alignment. No word rewriting or legacy note input.

Model emissions are supplied by the local runner; this module has no network,
model dependency, or session writes. Low-confidence paths remain unresolved.
"""
import hashlib
import json
import unicodedata

import numpy as np

ALGORITHM='vi-ctc-locked-transcript/v2'


def is_vocalise(word):
    text=''.join(c for c in word.get('text','').lower() if c.isalpha())
    return word.get('kind')=='VOCALISE' or (len(text)>=3 and set(text)<=set('hm'))


def acoustic_core(positions,path,labels,log_probs,centers,word):
    """Reject a distant weak consonant as the start of an otherwise local word.

    CTC can place one character in instrumental bleed and the rest much later.
    Keep the original path for audit; only a dominant, supported local cluster
    can supply a narrower anchor. Sustained contiguous tokens and humming are
    not shortened by this guard. These thresholds produce review candidates.
    """
    groups=np.split(positions,np.flatnonzero(np.diff(centers[positions])>.6)+1)
    if len(groups)==1 or is_vocalise(word):return positions,None
    evidence=[]
    for group in groups:
        token_scores=[]
        for state in np.unique(path[group]):
            frames=group[path[group]==state]
            token_scores.append(float(np.exp(log_probs[frames,labels[(state-1)//2]]).max()))
        evidence.append({'startSeconds':float(centers[group[0]]),'endSeconds':float(centers[group[-1]]),
                         'support':sum(token_scores),'peak':max(token_scores)})
    ranked=sorted(range(len(groups)),key=lambda i:evidence[i]['support'],reverse=True)
    best,second=ranked[:2];winner=evidence[best]
    selected=winner['peak']>=.35 and winner['support']>=2*evidence[second]['support']
    detail={'status':'localized' if selected else 'ambiguous','clusters':evidence,
            'originalStartSeconds':float(centers[positions[0]]),'originalEndSeconds':float(centers[positions[-1]])}
    return (groups[best] if selected else positions),detail


def lyrics_digest(words):
    return hashlib.sha256(json.dumps([(w['id'],w.get('text','')) for w in words],
                                    ensure_ascii=False).encode()).hexdigest()


def transcript_tokens(words,vocab,pronunciations=None):
    labels=[];owners=[];unsupported=[]
    pronunciations=pronunciations or {}
    if set(pronunciations)-{w['id'] for w in words}:
        raise ValueError('Pronunciation mapping refers to missing word IDs')
    for index,word in enumerate(words):
        text=unicodedata.normalize('NFC',pronunciations.get(word['id'],word.get('text',''))).lower()
        text=''.join(c for c in text if not unicodedata.category(c).startswith(('P','Z')))
        if not text or any(c not in vocab for c in text):
            unsupported.append(word['id']);continue
        if labels:labels.append(vocab['|']);owners.append(None)
        labels.extend(vocab[c] for c in text);owners.extend([index]*len(text))
    if unsupported:
        raise ValueError('Unsupported transcript tokens; keep lyrics unchanged and review: '+', '.join(unsupported))
    return np.array(labels,dtype=np.int32),owners


def ctc_path(log_probs,labels,blank):
    """Full CTC Viterbi with blank/repeated-label constraints, O(T*L).

    Leading/trailing blank audio is allowed. Every supplied token must be visited;
    no optional token deletions, inserted lexical words, or forced pitch evidence.
    """
    if log_probs.ndim!=2 or not len(labels) or not np.isfinite(log_probs).all():
        raise ValueError('Invalid CTC emissions or empty transcript')
    expanded=np.full(len(labels)*2+1,blank,dtype=np.int32);expanded[1::2]=labels
    if len(log_probs)<len(labels)+int(np.sum(labels[1:]==labels[:-1])):
        raise ValueError('Audio has too few CTC frames for the locked transcript')
    size=len(expanded);scores=np.full(size,-np.inf,dtype=np.float32);scores[0]=0
    history=np.zeros((len(log_probs),size),dtype=np.uint8)
    skip=np.zeros(size,dtype=bool)
    skip[2:]=(expanded[2:]!=blank)&(expanded[2:]!=expanded[:-2])
    for t,frame in enumerate(log_probs):
        one=np.r_[-np.inf,scores[:-1]];two=np.r_[-np.inf,-np.inf,scores[:-2]]
        two[~skip]=-np.inf
        choice=np.argmax(np.stack((scores,one,two)),axis=0).astype(np.uint8)
        history[t]=choice
        scores=np.maximum(np.maximum(scores,one),two)+frame[expanded]
    state=size-1 if scores[-1]>=scores[-2] else size-2
    if not np.isfinite(scores[state]):raise ValueError('No complete CTC path')
    path=np.empty(len(log_probs),dtype=np.int32)
    for t in range(len(log_probs)-1,-1,-1):
        path[t]=state;state-=int(history[t,state])
    return path


def align_words(log_probs,frame_centers,words,vocab,blank,source,model_revision,pronunciations=None):
    labels,owners=transcript_tokens(words,vocab,pronunciations)
    path=ctc_path(log_probs,labels,blank)
    if len(frame_centers)!=len(path) or np.any(np.diff(frame_centers)<=0):
        raise ValueError('CTC frame clock must be strictly increasing')
    windows=[];rate=source['sampleRate'];limit=round(rate*source['duration'])
    for index,word in enumerate(words):
        token_indices=[i for i,owner in enumerate(owners) if owner==index]
        positions=np.flatnonzero(np.isin(path,[i*2+1 for i in token_indices]))
        if not len(positions):raise ValueError('CTC path omitted a transcript word')
        positions,core=acoustic_core(positions,path,labels,log_probs,frame_centers,word)
        # Mean token support avoids letting one long vowel hide a missing consonant.
        supports=[float(np.exp(log_probs[path==i*2+1,labels[i]].mean())) for i in token_indices]
        confidence=float(np.mean(supports));start=max(0,round((frame_centers[positions[0]]-.01)*rate))
        end=min(limit,round((frame_centers[positions[-1]]+.01)*rate))
        reasons=[]
        if core:reasons.append('fragmented_ctc_anchor' if core['status']=='ambiguous' else 'localized_ctc_anchor')
        if confidence<.35 or min(supports)<.03:reasons.append('weak_ctc_support')
        if end-start<rate*.06:reasons.append('short_word_window')
        if word.get('kind')=='VOCALISE':reasons.append('vocalise_review')
        windows.append({'wordId':word['id'],'wordText':word.get('text',''),
                        'startSample':start,'endSample':end,'source':'ctc',
                        'sampleRate':rate,'sourceHash':source.get('sha256'),'timeDomain':'source',
                        'algorithm':ALGORITHM,'confidence':round(confidence,4),
                        'minimumTokenSupport':round(min(supports),4),
                        'status':'unresolved' if reasons else 'review','reasons':reasons})
        if core:windows[-1]['acousticCore']=core
    return {'source':'ctc','algorithm':ALGORITHM,'modelRevision':model_revision,
            'sourceHash':source.get('sha256'),'sampleRate':rate,
            'lyricsDigest':lyrics_digest(words),'pronunciations':pronunciations or {},'windows':windows}
