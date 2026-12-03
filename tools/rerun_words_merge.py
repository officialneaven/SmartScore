"""Merge new acoustic proposals without overwriting manual performance edits."""
import copy

from tools.rerun_all_sessions import merge_existing
from refined_output import _lyrics_in_source_order


def merge_preserving_edits(original,draft):
    result=merge_existing(original,draft)
    old_words={w['id']:w for w in original['lyricsDocument']['syllables']}
    old_notes={n['id']:n for n in original.get('notes',[])}
    fresh_notes={n['id']:n for n in result['notes']}
    ordered=[w for w in _lyrics_in_source_order(result) if w.get('kind')!='PLACEHOLDER']
    protected={}
    for word in ordered:
        old=old_words[word['id']];notes=[old_notes[n] for n in old.get('attachedNoteIds',[]) if n in old_notes]
        if notes and (old.get('review',{}).get('status')=='confirmed' or any(n.get('source') in ('USER_EDIT','MIDI_IMPORT') for n in notes)):
            if len(notes)!=1:raise ValueError('Manual word does not have exactly one note')
            protected[word['id']]=copy.deepcopy(notes[0])
            word.clear();word.update(copy.deepcopy(old))
    accepted=[];last_end=-float('inf');conflicts=[]
    for i,word in enumerate(ordered):
        wid=word['id']
        if wid in protected:
            note=protected[wid]
            if note['startSample']<last_end:raise ValueError('Existing manual word order overlaps')
        else:
            note=next((fresh_notes[n] for n in word.get('attachedNoteIds',[]) if n in fresh_notes),None)
            next_manual=next((protected[w['id']]['startSample'] for w in ordered[i+1:] if w['id'] in protected),float('inf'))
            if note and (note['startSample']<last_end or note['endSample']>next_manual):
                conflicts.append(wid);note=None;word['attachedNoteIds']=[];word['unassigned']=True;word['needs_review']=True
                word['review']['status']='pending'
                word['review']['reasons']=list(dict.fromkeys(word['review'].get('reasons',[])+['overlap','manual_anchor_conflict']))
        if note:accepted.append(note);last_end=note['endSample']
    result['notes']=accepted
    result['unassignedSyllables']=[w['text'] for w in ordered if not w.get('attachedNoteIds')]
    result['autoTranscription'].update(pendingWords=len(result['unassignedSyllables']),
        reviewWords=sum(bool(w.get('needs_review')) for w in ordered),protectedManualNotes=len(protected),manualAnchorConflicts=len(conflicts))
    # Acoustic metadata is source-clock evidence, independent of score placement.
    for key in ('pitchTrack','wordAlignment'):result[key]=copy.deepcopy(draft[key])
    old_extras={e['id']:e for e in original.get('vocalExtras',[]) if e.get('status') in ('accepted','dismissed')}
    result['vocalExtras']=[copy.deepcopy(old_extras.get(e['id'],e)) for e in draft.get('vocalExtras',[])]
    current_ids={e['id'] for e in result['vocalExtras']}
    result['vocalExtras'].extend(copy.deepcopy(e) for key,e in old_extras.items() if key not in current_ids)
    result.pop('timingAudit',None)
    return result,{'protectedWordIds':list(protected),'conflictingWordIds':conflicts}
