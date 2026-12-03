"""Atomic context-menu actions over explicit note IDs."""
import copy
import uuid
from melody_commands import overlaps


def apply_note_group(project, payload):
    if not isinstance(payload, dict):
        raise ValueError('Note group payload must be an object')
    ids = payload.get('noteIds')
    if not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Select one or more distinct notes')
    wanted = set(ids)
    notes = project['notes']
    selected = sorted((n for n in notes if n['id'] in wanted), key=lambda n:n['startSample'])
    if len(selected) != len(wanted):
        raise ValueError('Some selected notes no longer exist')
    action = payload.get('action')
    if (project.get('project') or {}).get('editorMode') in ('strict', 'words_draft') and action in {'split', 'duplicate', 'merge', 'delete', 'extend'}:
        raise ValueError('Chế độ 1 từ–1 nốt: không tách, nhân, gộp, xóa nốt hoặc nối thêm nốt vào từ. Hãy sửa lời có chủ ý.')
    metadata = project.setdefault('project', {})
    notation = metadata.setdefault('notationOverrides', {})
    if action == 'delete':
        project['notes'] = [n for n in notes if n['id'] not in wanted]
        for collection in ((project.get('lyricsDocument') or {}).get('syllables', []), project.get('syllables', [])):
            for word in collection:
                for key in ('attachedNoteIds', 'note_ids'):
                    if key in word:
                        word[key] = [i for i in word[key] if i not in wanted]
                if word.get('note_id') in wanted:
                    word['note_id'] = None
                if not (word.get('attachedNoteIds') or word.get('note_ids') or word.get('note_id')):
                    word.update(unassigned=True, needs_review=True)
        for chord in metadata.get('chords', []):
            if chord.get('anchorNoteId') in wanted:
                chord['anchorNoteId'] = None
                chord['manualPosition'] = True
        notation['durationByNoteId'] = {i:v for i,v in notation.get('durationByNoteId', {}).items() if i not in wanted}
        notation['tiePairs'] = [p for p in notation.get('tiePairs', []) if p.get('fromNoteId') not in wanted and p.get('toNoteId') not in wanted]
    elif action == 'duration':
        kind = payload.get('kind')
        if kind not in {'auto', 'eighth', 'black', 'white'}:
            raise ValueError('Invalid notation duration')
        values = notation.setdefault('durationByNoteId', {})
        for note in selected:
            if kind == 'auto':
                values.pop(note['id'], None)
            else:
                values[note['id']] = kind
    elif action == 'tie':
        if len(selected) < 2:
            raise ValueError('Chọn ít nhất hai nốt liên tiếp cùng cao độ để nối.')
        ordered = sorted(notes, key=lambda n:n['startSample'])
        positions = [ordered.index(n) for n in selected]
        if positions != list(range(positions[0], positions[0]+len(selected))) or any(
                a['midi'] != b['midi'] or not 0 <= b['startSample']-a['endSample'] <= project['source']['sampleRate']*.06
                for a,b in zip(selected,selected[1:])):
            raise ValueError('Chỉ nối các nốt liên tiếp, cùng cao độ và gần liền nhau.')
        pairs = notation.setdefault('tiePairs', [])
        for a,b in zip(selected,selected[1:]):
            pair = {'fromNoteId':a['id'], 'toNoteId':b['id']}
            if pair not in pairs:
                pairs.append(pair)
    elif action == 'duplicate':
        delta = max(n['endSample'] for n in selected)-selected[0]['startSample']
        before = overlaps(notes)
        copies = []
        for note in selected:
            item = copy.deepcopy(note)
            item.update(id=str(uuid.uuid4()), startSample=note['startSample']+delta,
                        endSample=note['endSample']+delta, source='USER_EDIT', lyric='',
                        lyricSyllableId=None, lyricSyllableIds=[])
            copies.append(item)
        combined = sorted(notes+copies,key=lambda n:n['startSample'])
        limit = round(project['source']['duration']*project['source']['sampleRate'])-int(project.get('scoreAudioOffsetSamples') or 0)+int(project.get('timelineShiftSamples') or 0)
        if any(n['endSample'] > limit for n in copies) or any(v > before.get(k,0) for k,v in overlaps(combined).items()):
            raise ValueError('Không đủ khoảng trống để nhân bản nhóm nốt; hãy tạo khoảng trống trước.')
        project['notes'] = combined
    else:
        raise ValueError('Unknown note group action')
