"""Audit all lyric tokens; propose only measured local corrections, no writes."""
import copy
import json
import sys
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from word_forced_alignment import align_words,is_vocalise
from singing_pitch import arrange_words
from session_store import LocalSessionStore

def main():
    work=ROOT/'local_data/cmtt-timing-audit-2026-12-03'
    p=json.loads((ROOT/'local_data/cmtt-audit-current.json').read_text(encoding='utf8'))
    candidate=copy.deepcopy(p);words=p['lyricsDocument']['syllables'];source=p['source'];rate=source['sampleRate']
    vocab=json.loads((ROOT/'local_data/models/vietnamese-ctc/vocab.json').read_text(encoding='utf8'))
    with np.load(work/'ctc-emissions.npz') as data:
        evidence=align_words(data['log_probs'],data['centers'],words,vocab,vocab['<pad>'],source,p['wordAlignment']['modelRevision'])
    cache=next((ROOT/'local_data/word-performance-2026-12-02'/p['sessionId']).glob('rmvpe-*.npz'))
    with np.load(cache) as data:track={k:data[k] for k in ('time','freq','confidence')}
    arranged,pitches,_=arrange_words(source,words,evidence['windows'],track)
    by_word={w['id']:w for w in candidate['lyricsDocument']['syllables']}
    notes={n['id']:n for n in candidate['notes']};delta=int(p.get('timelineShiftSamples')or 0)-int(p.get('scoreAudioOffsetSamples')or 0)
    changed=[];uncertain=[]
    for raw,window,pitch in zip(evidence['windows'],arranged,pitches):
        core=raw.get('acousticCore')
        if not core:continue
        word=by_word[raw['wordId']];attached=[notes[i] for i in word['attachedNoteIds']]
        if word.get('review',{}).get('status')=='confirmed' or any(n.get('source') in ('USER_EDIT','MIDI_IMPORT') for n in attached):
            uncertain.append({'word':word['text'],'wordId':word['id'],'reason':'preserved_user_edit'});continue
        word.setdefault('review',{})['acousticCore']=core
        if core['status']=='localized' and pitch.get('midi') is not None and len(attached)==1:
            note=attached[0];before=copy.deepcopy(note)
            note.update(startSample=window['startSample']+delta,endSample=window['endSample']+delta,
                        midi=pitch['midi'],pitchCents=pitch['pitchCents'],needs_review=True)
            word['targetSample']=note['startSample']
            word['review'].update(status='needs_review',reasons=window['reasons'],candidateStartSample=note['startSample'],
                                  candidateEndSample=note['endSample'],candidateMidi=note['midi'])
            word['acousticEvidence'].update(ctcStartSample=raw['startSample'],ctcEndSample=raw['endSample'],
                                           pitchEvidence=pitch['pitchEvidence'],acousticCore=core)
            changed.append({'word':word['text'],'wordId':word['id'],'before':before,'after':copy.deepcopy(note)})
        else:
            # Keep existing draft/user work. This audit has insufficient evidence
            # to move these words; flag them instead of silently replacing notes.
            word['needs_review']=True;word['review']['status']='needs_review'
            word['review']['reasons']=list(dict.fromkeys(word['review'].get('reasons',[])+['fragmented_ctc_anchor']))
            for note in attached:note['needs_review']=True
            uncertain.append({'word':word['text'],'wordId':word['id'],'startSeconds':raw['startSample']/rate,
                              'endSeconds':raw['endSample']/rate,'reason':'fragmented_ctc_anchor'})
    candidate['wordAlignment']=evidence
    candidate['timingAudit']={'algorithm':'ctc-local-core/v2','words':len(words),'corrected':changed,'uncertain':uncertain}
    candidate.pop('refinedOutput',None)
    LocalSessionStore._validate_editor_snapshot(p,candidate)
    assert [(w['id'],w['text']) for w in candidate['lyricsDocument']['syllables']]==[(w['id'],w['text']) for w in words]
    report={'sessionId':p['sessionId'],'expectedRevision':p['revision'],'words':len(words),'corrected':changed,
            'uncertain':uncertain,'vocaliseReview':[w['text'] for w in words if is_vocalise(w)],
            'shortNotesUnder100ms':[{'word':n['lyric'],'seconds':(n['endSample']-n['startSample'])/rate} for n in candidate['notes'] if n['endSample']-n['startSample']<.1*rate]}
    for name,value in [('proposal.json',candidate),('report.json',report),('alignment-v2.json',evidence)]:
        (work/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
