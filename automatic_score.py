"""Words-first draft construction and explicit human corrections; no inferred text."""
import copy
import re
import uuid

SECTION=re.compile(r'^\[[^\[\]]+\]$',re.S)


def lyric_document(text,session_id):
    if not isinstance(text,str) or not text.strip():raise ValueError('Nhập lời bài hát trước khi kí âm.')
    if len(text)>50000:raise ValueError('Lời quá dài; giới hạn 50.000 ký tự mỗi phiên.')
    def uid(key):return str(uuid.uuid5(uuid.NAMESPACE_URL,session_id+':'+key))
    doc={'parserVersion':'1.6','alignmentVersion':12,'timelineVersion':3,'rawSource':text,
         'sections':[],'phrases':[],'syllables':[],'cues':[]}
    section=None
    # PDF wraps bracketed production/section labels across physical lines/pages.
    # They are metadata, never words to be sung. Preserve the raw source verbatim.
    lines=[];pending=[];pending_start=0
    for line_no,line in enumerate(text.splitlines()):
        if pending:
            pending.append(line)
            if ']' in line:lines.append((pending_start,' '.join(s.strip() for s in pending)));pending=[]
        elif line.strip().startswith('[') and ']' not in line:
            pending=[line];pending_start=line_no
        else:lines.append((line_no,line))
    if pending:raise ValueError('Nhãn đoạn thiếu dấu ]. Kiểm tra lyrics trước khi chạy.')
    for line_no,line in lines:
        stripped=line.strip()
        if not stripped:continue
        if section is None or SECTION.fullmatch(stripped):
            section={'id':uid(f'section:{line_no}'),'name':stripped[1:-1] if SECTION.fullmatch(stripped) else 'Lời bài hát',
                     'order':len(doc['sections']),'phraseIds':[],'cueIds':[]}
            doc['sections'].append(section)
            if SECTION.fullmatch(stripped):continue
        phrase={'id':uid(f'phrase:{line_no}'),'sectionId':section['id'],'order':len(doc['phrases']),
                'raw':line,'syllableIds':[],'segments':[],'chordMarkers':[]}
        doc['phrases'].append(phrase);section['phraseIds'].append(phrase['id'])
        for token_no,token in enumerate(stripped.split()):
            kind='LEXICAL' if any(c.isalnum() for c in token) else 'PLACEHOLDER'
            if re.fullmatch(r'(?:h+m{2,}|m{3,}|a+h+|o+h+|u+h+)[.!…]*',token,re.I):kind='VOCALISE'
            word={'id':uid(f'word:{line_no}:{token_no}'),'text':token,'rawText':token,'normalizedText':token.lower(),
                  'singingParts':[token],'kind':kind,'order':token_no,'flowOrder':len(doc['syllables']),
                  'sectionId':section['id'],'phraseId':phrase['id'],'attachedNoteIds':[],'source':'USER',
                  'needs_review':kind!='PLACEHOLDER','unassigned':kind!='PLACEHOLDER'}
            doc['syllables'].append(word);phrase['syllableIds'].append(word['id'])
            phrase['segments'].append({'type':'SYLLABLE','syllableId':word['id']})
    count=sum(w['kind']!='PLACEHOLDER' for w in doc['syllables'])
    if not 0<count<=3000:raise ValueError('Lời cần có từ hát, tối đa 3.000 từ mỗi phiên.')
    return doc


def build_draft(session_id,title,source,doc,windows,pitches,run_id,bpm=0):
    project={'id':session_id,'sessionId':session_id,'source':copy.deepcopy(source),'lyricsText':doc['rawSource'],
             'lyricsDocument':copy.deepcopy(doc),'notes':[], 'syllables':[],
             'project':{'title':title,'editorMode':'words_draft','chords':[],'meter':'4/4',
                        'tempoMap':[{'startSample':0,'bpm':bpm}] if bpm else []},
             'analysis':{'detectedBpm':bpm,'bpmConfidence':0,'meter':'4/4','engine':'words-first-automatic'},
             'autoTranscription':{'runId':run_id,'status':'draft','algorithm':'audio-lyrics/v1'},
             'status':'DRAFT','unassignedSyllables':[]}
    by_window={w['wordId']:w for w in windows};by_pitch={p['wordId']:p for p in pitches};last_end=0
    for word in project['lyricsDocument']['syllables']:
        if word['kind']=='PLACEHOLDER':continue
        wid=word['id'];window=by_window.get(wid,{});pitch=by_pitch.get(wid,{})
        reasons=list(window.get('reasons',[]));start=window.get('startSample');end=window.get('endSample')
        valid=type(start) is int and type(end) is int and 0<=start<end<=round(source['sampleRate']*source['duration'])
        if not valid:reasons.append('missing_timing')
        if window.get('status')=='unresolved':reasons.append('uncertain_timing')
        if pitch.get('status')!='review' or type(pitch.get('midi')) is not int:reasons.append('missing_pitch')
        if valid and start<last_end:reasons.append('overlap')
        pending=any(r in reasons for r in ('missing_timing','uncertain_timing','missing_pitch','overlap'))
        review={'status':'pending' if pending else 'needs_review' if reasons or window.get('confidence',0)<.65 or pitch.get('support',0)<.7 else 'ready',
                'reasons':list(dict.fromkeys(reasons))}
        if pitch.get('source')=='rmvpe':
            review['pitchAttempted']=pitch.get('reason')!='invalid_word_clock'
            word['acousticEvidence']={'engine':'RMVPE ONNX','timeDomain':'source','sourceHash':source['sha256'],
                                     'pitchStatus':pitch.get('status'),'pitchReason':pitch.get('reason'),
                                     'ctcStartSample':window.get('ctcStartSample',start),
                                     'ctcEndSample':window.get('ctcEndSample',end),
                                     'pitchEvidence':copy.deepcopy(pitch.get('pitchEvidence'))}
        if valid:review.update(candidateStartSample=start,candidateEndSample=end);word['targetSample']=start
        if type(pitch.get('midi')) is int:review['candidateMidi']=pitch['midi']
        word['review']=review;word['needs_review']=review['status']!='ready'
        if not pending:
            nid=str(uuid.uuid5(uuid.NAMESPACE_URL,session_id+':note:'+wid))
            project['notes'].append({'id':nid,'startSample':start,'endSample':end,'midi':pitch['midi'],
                                     'pitchCents':pitch.get('pitchCents',0),'confidence':min(window.get('confidence',0),pitch.get('support',0)),
                                     'source':'STEM_ANALYSIS','lyric':word['text'],'lyricSyllableId':wid,'lyricSyllableIds':[wid],
                                     'needs_review':word['needs_review']})
            word['attachedNoteIds']=[nid];word['unassigned']=False;last_end=end
        else:project['unassignedSyllables'].append(word['text'])
    project['autoTranscription']['pendingWords']=len(project['unassignedSyllables'])
    project['autoTranscription']['reviewWords']=sum(w.get('needs_review',False) for w in project['lyricsDocument']['syllables'] if w.get('kind')!='PLACEHOLDER')
    return project


def resolve_word(project,payload):
    if (project.get('project') or {}).get('editorMode')!='words_draft':raise ValueError('Thao tác chỉ dùng cho bản nháp lời trước.')
    if not isinstance(payload,dict):raise ValueError('Thiếu thông tin từ cần sửa.')
    word=next((w for w in project['lyricsDocument']['syllables'] if w['id']==payload.get('wordId')),None)
    if not word or word.get('kind')=='PLACEHOLDER':raise ValueError('Từ không còn trong bản nhạc.')
    start,end,midi=[payload.get(k) for k in ('startSample','endSample','midi')]
    limit=round(project['source']['sampleRate']*project['source']['duration'])+int(project.get('timelineShiftSamples') or 0)
    if any(type(v) is not int for v in (start,end,midi)) or not 0<=midi<=127 or not 0<=start<end<=limit:
        raise ValueError('Nhập thời điểm bắt đầu/kết thúc hợp lệ và cao độ MIDI 0–127.')
    old=set(word.get('attachedNoteIds',[]));nid=next(iter(old),str(uuid.uuid5(uuid.NAMESPACE_URL,project['sessionId']+':note:'+word['id'])))
    notes=[n for n in project['notes'] if n['id'] not in old]
    if any(start<n['endSample'] and end>n['startSample'] for n in notes):raise ValueError('Nốt mới chồng thời gian với từ khác.')
    notes.append({'id':nid,'startSample':start,'endSample':end,'midi':midi,'confidence':1,'source':'USER_EDIT',
                  'lyric':word['text'],'lyricSyllableId':word['id'],'lyricSyllableIds':[word['id']]})
    project['notes']=sorted(notes,key=lambda n:n['startSample'])
    word.update(attachedNoteIds=[nid],targetSample=start,unassigned=False,needs_review=False,
                review={'status':'confirmed','reasons':[]})
    project['autoTranscription']['pendingWords']=sum(w.get('kind')!='PLACEHOLDER' and not w.get('attachedNoteIds') for w in project['lyricsDocument']['syllables'])
    project['autoTranscription']['reviewWords']=sum(w.get('needs_review',False) for w in project['lyricsDocument']['syllables'] if w.get('kind')!='PLACEHOLDER')
    project['unassignedSyllables']=[w['text'] for w in project['lyricsDocument']['syllables'] if w.get('kind')!='PLACEHOLDER' and not w.get('attachedNoteIds')]


def resolve_vocal_extra(project,payload):
    """Only explicit human confirmation adds text to the authoritative transcript."""
    from refined_output import _lyrics_in_source_order
    if (project.get('project') or {}).get('editorMode')!='words_draft':raise ValueError('Chỉ dùng cho bản nháp lời trước.')
    if not isinstance(payload,dict):raise ValueError('Thiếu đề xuất vocal.')
    extra=next((e for e in project.get('vocalExtras',[]) if e.get('id')==payload.get('extraId')),None)
    if not extra or extra.get('status')!='needs_review':raise ValueError('Đề xuất đã xử lý hoặc không còn tồn tại.')
    if payload.get('action')=='dismiss':extra['status']='dismissed';return
    if payload.get('action')!='accept':raise ValueError('Chọn xác nhận hoặc bỏ qua.')
    text=payload.get('text')
    if not isinstance(text,str) or len(text.strip().split())!=1 or len(text)>64 or not any(c.isalnum() for c in text):
        raise ValueError('Nhập một từ/âm đã nghe được, tối đa 64 ký tự; nhiều từ cần căn riêng.')
    text=text.strip();doc=project['lyricsDocument'];ordered=[w for w in _lyrics_in_source_order(project) if w.get('kind')!='PLACEHOLDER']
    after=payload.get('afterWordId');anchor=next((w for w in ordered if w['id']==after),None)
    if after and not anchor:raise ValueError('Từ đứng trước không còn tồn tại.')
    phrase=next((p for p in doc['phrases'] if p['id']==(anchor or ordered[0])['phraseId']),None)
    if not phrase:raise ValueError('Không tìm thấy câu để thêm âm.')
    token=lyric_document(text,project['sessionId'])['syllables'][0]
    wid=str(uuid.uuid5(uuid.NAMESPACE_URL,project['sessionId']+':extra:'+extra['id']))
    token.update(id=wid,source='USER_EDIT',phraseId=phrase['id'],sectionId=phrase['sectionId'],
                 review={'status':'pending','reasons':['user_vocal_addition']})
    position=phrase['syllableIds'].index(anchor['id'])+1 if anchor else 0
    phrase['syllableIds'].insert(position,wid)
    segment_position=max((i+1 for i,s in enumerate(phrase.get('segments',[])) if anchor and s.get('syllableId')==anchor['id']),default=0)
    phrase.setdefault('segments',[]).insert(segment_position,{'type':'SYLLABLE','syllableId':wid})
    doc['syllables'].insert(doc['syllables'].index(anchor)+1 if anchor else 0,token)
    by_id={w['id']:w for w in doc['syllables']}
    for i,wid_in_phrase in enumerate(phrase['syllableIds']):by_id[wid_in_phrase]['order']=i
    for i,word in enumerate(_lyrics_in_source_order(project)):word['flowOrder']=i
    phrase['raw']=' '.join(by_id[wid_in_phrase]['text'] for wid_in_phrase in phrase['syllableIds'])
    doc.setdefault('originalRawSource',doc.get('rawSource',project.get('lyricsText','')))
    phrases={p['id']:p for p in doc['phrases']};lines=[]
    for section in sorted(doc['sections'],key=lambda s:s.get('order',0)):
        lines.append('['+section.get('name','Lời bài hát')+']')
        lines.extend(phrases[pid]['raw'] for pid in section['phraseIds'] if pid in phrases)
    doc['rawSource']='\n'.join(lines);project['lyricsText']=doc['rawSource']
    resolve_word(project,{**payload,'wordId':wid})
    extra.update(status='accepted',wordId=wid,text=text)
    project.setdefault('lyricAmendments',[]).append({'wordId':wid,'extraId':extra['id'],'text':text,'source':'USER_EDIT'})
    if project.get('wordAlignment'):project['wordAlignment']['stale']=True
