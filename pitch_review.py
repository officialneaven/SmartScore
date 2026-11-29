"""Keep unsupported automatic F0 fragments outside the playable vocal melody."""
from copy import deepcopy


def review_pitch_events(project, payload):
    if not isinstance(payload, dict) or payload.get('action') not in {'quarantine', 'restore'}:
        raise ValueError('Choose quarantine or restore')
    rate = project['source']['sampleRate']
    notes = project.get('notes') or []
    evidence = project.setdefault('pitchEvidence', [])
    words = (project.get('lyricsDocument') or {}).get('syllables') or []
    if payload['action'] == 'quarantine':
        ids = {n['id'] for n in notes if n.get('source') in {'AI_DRAFT', 'STEM_ANALYSIS'}
               and n['endSample']-n['startSample'] < round(.04*rate)-1}
        for note in notes:
            if note['id'] not in ids:
                continue
            item = deepcopy(note)
            item.update(needs_review=True, evidenceOnly=True,
                        linkedWordIds=[w['id'] for w in words if note['id'] in w.get('attachedNoteIds', [])])
            item['reviewReasons'] = list(dict.fromkeys([*item.get('reviewReasons', []), 'INSUFFICIENT_PITCH_SUPPORT']))
            if not any(e.get('id') == item['id'] for e in evidence):
                evidence.append(item)
        project['notes'] = [n for n in notes if n['id'] not in ids]
        for word in [*words, *(project.get('syllables') or [])]:
            affected = bool(ids.intersection(word.get('attachedNoteIds', []) + word.get('note_ids', []))) or word.get('note_id') in ids
            if not affected:
                continue
            for key in ('attachedNoteIds', 'note_ids'):
                if key in word:
                    word[key] = [n for n in word[key] if n not in ids]
            if word.get('note_id') in ids:
                word['note_id'] = next(iter(word.get('note_ids', [])), None)
            word['needs_review'] = True
            word['unassigned'] = not (word.get('attachedNoteIds') or word.get('note_ids'))
            word['timingReviewReason'] = 'SHORT_PITCH_FRAGMENT_REQUIRES_LISTENING'
            for key in ('frameStartSample','frameEndSample','frame_start_sample','frame_end_sample'):
                word.pop(key, None)
    else:
        item = next((e for e in evidence if e.get('id') == payload.get('noteId')), None)
        if item is None:
            raise ValueError('Pitch fragment no longer exists')
        if any(n['startSample'] < item['endSample'] and item['startSample'] < n['endSample'] for n in notes):
            raise ValueError('Restoring this fragment would overlap a note')
        restored = deepcopy(item)
        restored.pop('evidenceOnly', None)
        word_ids = restored.pop('linkedWordIds', [])
        restored['source'] = 'USER_EDIT'
        restored['reviewReasons'] = [r for r in restored.get('reviewReasons', []) if r != 'INSUFFICIENT_PITCH_SUPPORT']
        restored['needs_review'] = bool(restored['reviewReasons'])
        notes.append(restored)
        project['notes'] = sorted(notes, key=lambda n: (n['startSample'], n['id']))
        evidence.remove(item)
        for word in words:
            if word['id'] in word_ids and not word.get('attachedNoteIds'):
                word['attachedNoteIds'] = [restored['id']]
                word['unassigned'] = False
    project['pitchEvidence'] = sorted(evidence, key=lambda e: (e['startSample'], e['id']))
