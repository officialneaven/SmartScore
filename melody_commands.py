"""User-directed melody timing edits. Never change source audio or ASR evidence."""
import math
from score_timeline import SampleTempoTimeline


def overlaps(notes):
    ordered = sorted(notes, key=lambda n: (n['startSample'], n['endSample'], n['id']))
    result = {}
    for i, first in enumerate(ordered):
        for second in ordered[i+1:]:
            if second['startSample'] >= first['endSample']:
                break
            result[tuple(sorted((first['id'], second['id'])))] = min(first['endSample'], second['endSample'])-second['startSample']
    return result


def apply_melody_command(project, command):
    payload = command.get('payload') or {}
    if not isinstance(payload, dict):
        raise ValueError('Melody payload must be an object')
    notes = project.get('notes') or []
    before = overlaps(notes)
    if command['type'] == 'trim_note_overlaps':
        if payload.get('reviewed') is not True:
            raise ValueError('Confirm trimming overlapping note ends')
        ordered = sorted(notes, key=lambda n: n['startSample'])
        if any(a['startSample'] == b['startSample'] for a,b in zip(ordered,ordered[1:])):
            raise ValueError('Có nốt cùng onset; chọn nốt cần giữ hoặc sửa riêng trước khi rút đuôi.')
        for a,b in zip(ordered,ordered[1:]):
            if a['endSample'] > b['startSample']:
                a.update(endSample=b['startSample'], source='USER_EDIT')
        return
    selected = next((n for n in notes if n['id'] == payload.get('noteId')), None)
    if selected is None:
        raise ValueError('Note no longer exists')
    flowing = payload.get('flowing', True)
    if type(flowing) is not bool:
        raise ValueError('Flowing must be true or false')
    rate = project['source']['sampleRate']
    limit = round(project['source']['duration']*rate)-int(project.get('scoreAudioOffsetSamples') or 0)+int(project.get('timelineShiftSamples') or 0)
    start, end = selected['startSample'], selected['endSample']
    resize = 'requestedEndSample' in payload
    value = payload.get('requestedEndSample' if resize else 'requestedSample')
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('Provide a finite sample position')
    target = round(value)
    if resize:
        analysis=project.get('analysis') or {}; meta=project.get('project') or {}
        tempo=list(meta.get('tempoMap') or [])
        if analysis.get('manualBpm'):
            tempo=[t for t in tempo if t.get('startSample')!=0]+[{'startSample':0,'bpm':analysis['manualBpm']}]
        timeline=SampleTempoTimeline(rate,tempo,analysis.get('manualBpm') or analysis.get('detectedBpm') or 120)
        target=timeline.beats_to_sample(round(timeline.sample_to_beats(target)*4)/4)
        if target <= start:
            raise ValueError('Độ dài nốt phải lớn hơn 0 sau khi snap 1/16.')
    delta=target-(end if resize else start)
    affected=[n for n in notes if n is selected or flowing and n['startSample']>start]
    shifts={}
    for note in affected:
        if resize and note is selected:
            note['endSample']=target
        else:
            note['startSample']+=delta;note['endSample']+=delta;shifts[note['id']]=delta
        note['source']='USER_EDIT'
        if note['startSample']<0 or note['endSample']>limit:
            raise ValueError('Không thể kéo các nốt vượt đầu/cuối audio. Tắt Flowing hoặc kéo gần hơn.')
    if 'midi' in payload:
        midi=payload['midi']
        if type(midi) is not int or not 0<=midi<=127:
            raise ValueError('Invalid MIDI pitch')
        selected['midi']=midi
    if any(amount>before.get(pair,0) for pair,amount in overlaps(notes).items()):
        raise ValueError('Vị trí mới làm nốt chồng lên nốt khác. Rút đuôi hoặc kéo ra khoảng trống.')
    for word in (project.get('lyricsDocument') or {}).get('syllables',[]):
        ids=word.get('attachedNoteIds') or []
        if ids and all(i in shifts for i in ids) and type(word.get('targetSample')) in (int,float):
            word['targetSample']=max(0,word['targetSample']+delta)
