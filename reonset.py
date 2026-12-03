"""Conservative, review-only vocal onset proposals and atomic application.

All times in the proposal are score samples; evidence seconds use audio time.
Energy/periodicity are heuristics, not a claim of measured singing accuracy.
"""
import hashlib
import json
import math
import re
import subprocess
import tempfile
import uuid
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

from melody_commands import overlaps
from timeline_placement import audio_offset_samples
from refined_output import _lyrics_in_source_order
from session_store import SessionStoreError

ALGORITHM = 'words-first-vocal-onset/v2'


def fingerprint(project):
    fields = ('revision', 'source', 'notes', 'lyricsDocument', 'whisperTiming',
              'lyricTimingAnchors', 'scoreAudioOffsetSamples', 'timelineShiftSamples')
    return hashlib.sha256(json.dumps({k: project.get(k) for k in fields},
                                    sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def select_notes(project, payload):
    notes = sorted(project.get('notes') or [], key=lambda n: (n['startSample'], n['id']))
    ids = payload.get('noteIds')
    if payload.get('scope') == 'all':
        return notes
    if payload.get('scope') == 'range':
        start, end = payload.get('startTime'), payload.get('endTime')
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in (start, end)) or not 0 <= start < end:
            raise SessionStoreError('Vùng chọn không hợp lệ.', 422)
        rate = project['source']['sampleRate']; offset = audio_offset_samples(project)
        return [n for n in notes if start <= (n['startSample'] + offset) / rate < end]
    if not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids) or len(ids) != len(set(ids)):
        raise SessionStoreError('Chọn ít nhất một nốt, không lặp ID.', 422)
    selected = [n for n in notes if n['id'] in ids]
    if len(selected) != len(ids):
        raise SessionStoreError('Nốt đã thay đổi; tải lại bản nhạc.', 409)
    return selected


def whisper_word_frames(project):
    """Word windows come only from matched raw ASR, never existing MIDI events."""
    rate = project['source']['sampleRate']; offset = audio_offset_samples(project) / rate
    raw = (project.get('whisperTiming') or {}).get('words') or []
    words = [w for w in _lyrics_in_source_order(project) if w.get('kind') != 'PLACEHOLDER']
    def key(text):
        value = unicodedata.normalize('NFD', str(text or '').lower()).replace('đ', 'd')
        return re.sub('[^a-z0-9]', '', value)
    timing = project.get('lyricTimingAnchors') or {}
    if timing.get('signature') is not None and timing['signature'] != '\x1f'.join(key(w.get('text')) for w in words):
        return {}
    frames = {}
    finite = lambda v: type(v) in (int, float) and math.isfinite(v)
    for anchor in timing.get('items', []):
        index = anchor.get('lyricIndex')
        if type(index) is not int or not 0 <= index < len(words) or not finite(anchor.get('similarity')) or anchor['similarity'] < .7:
            continue
        start = anchor.get('audioStart', anchor.get('start'))
        end = anchor.get('audioEnd', anchor.get('end'))
        if not finite(start) or not finite(end):
            continue
        if 'audioStart' not in anchor: start += offset
        if 'audioEnd' not in anchor: end += offset
        if not 0 <= start < end <= project['source'].get('duration', float('inf')) + .02:
            continue
        if not any(finite(w.get('start')) and finite(w.get('end')) and abs(w['start']-start)<.005 and abs(w['end']-end)<.005 for w in raw):
            continue
        frames[index] = {'start':float(start), 'end':float(end), 'wordId':words[index]['id']}
    # Never search backwards through the song because ASR emitted reversed times.
    invalid = set(); ordered = sorted(frames)
    for left,right in zip(ordered,ordered[1:]):
        if frames[right]['start'] <= frames[left]['start']:
            invalid.update([left,right])
    return {words[i]['id']:frame for i,frame in frames.items() if i not in invalid}


def whisper_anchors(project):
    """Compatibility view only; acoustic search uses whisper_word_frames directly."""
    frames = whisper_word_frames(project); anchors = {}
    by_id = {n['id']:n for n in project['notes']}
    for word in _lyrics_in_source_order(project):
        frame = frames.get(word['id'])
        linked = [by_id[i] for i in word.get('attachedNoteIds',[]) if i in by_id]
        if frame and linked:
            first = min(linked,key=lambda n:n['startSample'])
            anchors.setdefault(first['id'],[]).append(frame['start'])
    return anchors


def word_windows_from_whisper(project):
    """Explicit fallback evidence, in SOURCE samples (never advertised as CTC)."""
    rate = int(project['source']['sampleRate'])
    words = [w for w in _lyrics_in_source_order(project) if w.get('kind') != 'PLACEHOLDER']
    frames = whisper_word_frames(project)
    windows = []
    for word in words:
        frame = frames.get(word['id'])
        windows.append({
            'wordId': word['id'],
            'wordText': str(word.get('text') or ''),
            'startSample': round(frame['start'] * rate) if frame is not None else None,
            'endSample': round(frame['end'] * rate) if frame is not None else None,
            'source': 'whisper_evidence',
            'sampleRate': rate, 'sourceHash': project['source'].get('sha256'),
            'timeDomain': 'source', 'algorithm': 'whisper-cross-check/v1',
        })
    return windows


def word_windows_from_ctc(project, samples=None):
    """Read verified CTC artifacts only. Provisioning the engine is still P0.

    Missing/stale CTC must stay unresolved, not silently use Whisper under a CTC name.
    ``samples`` is retained for call compatibility; it is not alignment evidence.
    """
    evidence = project.get('wordAlignment') or {}
    source = project['source']
    words = [w for w in _lyrics_in_source_order(project) if w.get('kind') != 'PLACEHOLDER']
    signature = hashlib.sha256(json.dumps([(w['id'], w.get('text', '')) for w in words],
                                        ensure_ascii=False).encode()).hexdigest()
    valid = (evidence.get('source') == 'ctc' and bool(source.get('sha256'))
             and evidence.get('sourceHash') == source['sha256']
             and evidence.get('sampleRate') == source['sampleRate']
             and evidence.get('lyricsDigest') == signature
             and bool(evidence.get('algorithm')) and bool(evidence.get('modelRevision')))
    rows = evidence.get('windows', []) if valid else []
    ids = [row.get('wordId') for row in rows]
    by_id = {row['wordId']: row for row in rows} if len(set(ids)) == len(ids) else {}
    windows = []
    for word in words:
        row = by_id.get(word['id'], {})
        windows.append({'wordId': word['id'], 'wordText': word.get('text', ''),
                        'startSample': row.get('startSample'), 'endSample': row.get('endSample'),
                        'source': 'ctc', 'timeDomain': 'source', 'sampleRate': source['sampleRate'],
                        'sourceHash': source.get('sha256'), 'algorithm': evidence.get('algorithm'),
                        'confidence': row.get('confidence'), 'status': row.get('status', 'unresolved'),
                        'reasons': row.get('reasons', [])})
    return windows


def cross_check_word_windows(project, windows):
    words = [w for w in _lyrics_in_source_order(project) if w.get('kind') != 'PLACEHOLDER']
    known = {w['id'] for w in words}; invalid = set(); by_id = {}
    limit = round(project['source']['sampleRate'] * project['source']['duration'])
    for i, window in enumerate(windows):
        start, end = window.get('startSample'), window.get('endSample')
        wid = window.get('wordId')
        if wid in by_id:
            invalid.update((i, by_id[wid]))
        by_id[wid] = i
        if (wid not in known or type(start) is not int or type(end) is not int
                or not 0 <= start < end <= limit
                or window.get('sampleRate') != project['source']['sampleRate']
                or window.get('sourceHash') != project['source'].get('sha256')
                or window.get('timeDomain') != 'source'
                or window.get('status') == 'unresolved'):
            invalid.add(i)
    prior = None
    for word in words:
        i = by_id.get(word['id'])
        if i is None or i in invalid:
            continue
        if prior is not None and windows[i]['startSample'] < windows[prior]['endSample']:
            invalid.update((prior, i))
        prior = i
    return ([windows[i] for i in sorted(invalid)] +
            [{'wordId': w['id'], 'reason': 'missing_window'} for w in words if w['id'] not in by_id])


def estimate_f0(samples, rate, start_sample, end_sample):
    """Conservative frame-based fallback; use retained F0 evidence for singing QC."""
    frames = pitch_frames(samples, rate, start_sample, end_sample)
    return float(np.median([f['f0Hz'] for f in frames])) if frames else None


def pitch_frames(samples, rate, start_sample, end_sample):
    start = max(0, int(round(start_sample)))
    end = min(len(samples), int(round(end_sample)))
    segment = samples[start:end]
    if not len(segment):
        return []
    if segment.ndim > 1:
        segment = segment[:, int(np.argmax(np.mean(segment.astype(np.float64) ** 2, axis=0)))]
    segment = np.asarray(segment, dtype=np.float64)
    if len(segment) < round(rate * .04) or not np.isfinite(segment).all():
        return []
    size = min(len(segment), round(rate * .06)); hop = max(1, round(rate * .02))
    low = max(2, int(rate / 1200)); high = min(int(rate / 55), size // 2)
    frames = []
    for pos in range(0, len(segment)-size+1, hop):
        frame = segment[pos:pos+size]; frame = frame-frame.mean()
        if np.sqrt(np.mean(frame**2)) < .003:
            continue
        fft_size = 1 << (size*2-1).bit_length()
        spectrum = np.fft.rfft(frame, n=fft_size)
        corr = np.fft.irfft(spectrum*spectrum.conj(), n=fft_size)[:high+1]
        energy = np.concatenate(([0.], np.cumsum(frame**2)))
        lags = np.arange(high+1)
        corr /= np.sqrt(np.maximum(energy[size-lags]*(energy[size]-energy[lags]), 1e-20))
        peaks = [lag for lag in range(low, high) if corr[lag] >= .65
                 and corr[lag] > corr[lag-1] and corr[lag] >= corr[lag+1]]
        if not peaks:
            continue
        best = max(corr[lag] for lag in peaks)
        lag = next(lag for lag in peaks if corr[lag] >= best*.95)
        frames.append({'audioSample': start+pos+size//2, 'f0Hz': round(rate/lag, 3),
                       'confidence': round(float(corr[lag]), 4)})
    return frames


def pitch_from_windows(project, windows, samples, audio_rate):
    rate = int(project['source']['sampleRate'])
    pitches = []
    invalid = {w['wordId'] for w in cross_check_word_windows(project, windows)}
    for window in windows:
        item = {'wordId': window['wordId'], 'midi': None, 'source': window['source']}
        start = window['startSample']
        end = window['endSample']
        if window['wordId'] in invalid or end*audio_rate/rate > len(samples):
            item['status'] = 'unresolved'
            item['reason'] = 'Thiếu mốc window hợp lệ để đo F0 cho từ này.'
            pitches.append(item)
            continue
        frames = pitch_frames(samples, audio_rate, round(start*audio_rate/rate), round(end*audio_rate/rate))
        item['pitchEvidence'] = {'sampleRate': audio_rate, 'timeDomain': 'source', 'frames': frames}
        if not frames:
            item['status'] = 'unresolved'
            item['reason'] = 'Không đo được F0 trong cửa sổ từ; không tạo nốt đoán.'
            pitches.append(item)
            continue
        values = np.array([69 + 12 * math.log2(frame['f0Hz']/440) for frame in frames])
        bins, counts = np.unique(np.rint(values).astype(int), return_counts=True)
        dominant = int(bins[np.argmax(counts)])
        support = int(counts.max())/len(frames)
        if support < .5 or not 0 <= dominant <= 127:
            item.update(status='unresolved', reason='Cao độ biến động/mơ hồ; cần rà contour trước khi chọn một nốt.')
        else:
            representative = float(np.median(values[np.rint(values) == dominant]))
            item.update(status='review', midi=dominant, pitchCents=round((representative-dominant)*100, 2),
                        f0_hz=round(440*2**((representative-69)/12), 2), support=round(support, 3))
        pitches.append(item)
    return pitches


def attack_candidate(samples, rate, center, minimum, maximum):
    hop = max(1, round(rate * .005))
    begin = max(0, math.ceil(max(center - .45, minimum) * rate / hop) * hop)
    end = min(len(samples), math.floor(min(center + .45, maximum) * rate))
    count = (end - begin) // hop
    if count < 12:
        return None
    frames = samples[begin:begin + count * hop].reshape(count, hop, -1)
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=(1, 2)))
    peak = float(rms.max())
    if peak < .003:
        return None
    candidates = []
    for i in range(4, len(rms) - 4):
        before = float(np.mean(rms[i-4:i-1])); after = float(np.mean(rms[i:i+3]))
        if after < peak * .18 or after < before * 1.8 or after - before < peak * .12:
            continue
        valley = max(0, i-8) + int(np.argmin(rms[max(0, i-8):i]))
        threshold = rms[valley] + (after - rms[valley]) * .12
        foot = valley
        while foot < i and rms[foot] < threshold:
            foot += 1
        time = (begin + foot * hop) / rate
        # A periodic post-attack window rejects many isolated clicks/breaths.
        pos = begin + i * hop
        segment = samples[pos:min(len(samples), pos + round(.04 * rate))]
        channel = int(np.argmax(np.mean(segment ** 2, axis=0)))
        voice = segment[:, channel].astype(np.float64); voice -= voice.mean()
        corr = np.correlate(voice, voice, mode='full')[len(voice)-1:]
        low, high = max(1, int(rate/1000)), min(len(corr), int(rate/65))
        periodicity = float(corr[low:high].max() / max(corr[0], 1e-12)) if high > low else 0
        # Positive spectral change is evidence, not a timestamp quantizer.
        width = min(round(.02 * rate), pos, len(samples)-pos)
        window = np.hanning(width)
        prior = np.abs(np.fft.rfft(samples[pos-width:pos, channel] * window))
        following = np.abs(np.fft.rfft(samples[pos:pos+width, channel] * window))
        flux = float(np.maximum(0, following-prior).sum() / max(following.sum(), 1e-12))
        candidates.append({'time': time, 'periodicity': round(periodicity, 3), 'spectralFlux': round(flux, 3),
                           'riseRatio': round(after/max(before, 1e-8), 2),
                           'score': (after-before)/(1+abs(time-center)*4)})
    return max(candidates, key=lambda c: c['score'], default=None)


def word_attack_candidates(samples, rate, start, end):
    """Search the ASR word window, independent of where its MIDI note is now.

    A broad ASR span may contain several attacks: retain that ambiguity instead
    of choosing the attack closest to the old note and calling it ground truth.
    """
    if end-start > 6:
        return []
    # Local subwindows can make a tiny residual tail look like a large attack.
    # Compare support with the whole word window, not with each quiet subwindow.
    hop=max(1,round(rate*.005));start_index=max(0,round((start-.12)*rate))
    region=samples[start_index:min(len(samples),round(end*rate))]
    count=len(region)//hop
    if not count:
        return []
    energy=np.sqrt(np.mean(region[:count*hop].reshape(count,hop,-1).astype(np.float64)**2,axis=(1,2)))
    reference=float(np.quantile(energy,.95))
    candidates = []
    for center in np.arange(start, end + .001, .35):
        attack = attack_candidate(samples, rate, float(center), max(0,start-.12), end)
        if not attack or attack['periodicity'] < .35 or attack['spectralFlux'] < .08:
            continue
        pos=max(0,round(attack['time']*rate));following=samples[pos:min(len(samples),pos+round(.04*rate))]
        support=float(np.sqrt(np.mean(following.astype(np.float64)**2))) if len(following) else 0
        if support < max(.003,reference*.18):
            continue
        attack['wordEnergyRatio']=round(support/max(reference,1e-12),3)
        if any(abs(a['time']-attack['time']) < .06 for a in candidates):
            continue
        candidates.append(attack)
    return sorted(candidates,key=lambda a:a['time'])


def propose_from_samples(project, selected, samples, audio_rate, scope=None):
    rate = project['source']['sampleRate']; offset = int(audio_offset_samples(project))
    ordered = sorted(project['notes'], key=lambda n:(n['startSample'],n['id']))
    by_id = {n['id']:n for n in ordered}; selected_ids = {n['id'] for n in selected}
    words = [w for w in _lyrics_in_source_order(project) if w.get('kind') != 'PLACEHOLDER']
    frames = whisper_word_frames(project); owners = {}
    for word in words:
        for nid in word.get('attachedNoteIds',[]): owners.setdefault(nid,[]).append(word['id'])
    rows = []; covered = set(); scope = scope or {}
    for word in words:
        frame = frames.get(word['id']); ids = word.get('attachedNoteIds',[])
        if scope.get('scope') == 'range':
            if not frame or not scope['startTime'] <= frame['start'] < scope['endTime']: continue
        elif scope.get('scope') != 'all' and not selected_ids.intersection(ids):
            continue
        linked = sorted((by_id[i] for i in ids if i in by_id),key=lambda n:n['startSample'])
        note = linked[0] if linked else None
        covered.update(ids)
        old_start = note['startSample'] if note else None
        row = {'wordId':word['id'], 'wordText':word.get('text',''), 'noteId':note['id'] if note else None,
               'oldStartSample':old_start, 'endSample':note['endSample'] if note else round(frame['end']*rate)-offset if frame else None,
               'midi':note.get('midi') if note else None, 'status':'unresolved', 'proposedStartSample':None,
               'candidateSample':None, 'evidence':{}, 'whisperStart':frame['start'] if frame else None}
        rows.append(row)
        if not frame:
            row['reason']='Từ chưa có mốc Whisper hợp lệ; không lấy vị trí nốt thay thế.';continue
        attacks = word_attack_candidates(samples,audio_rate,frame['start'],frame['end'])
        row['evidence']={'whisperTime':frame['start'],'whisperEnd':frame['end'],
                         'searchWindow':[max(0,frame['start']-.12),frame['end']],
                         'attackCandidates':[{k:v for k,v in a.items() if k!='score'} for a in attacks]}
        if not attacks:
            row['reason']='Chưa thấy attack vocal đủ rõ trong khung từ; cần nghe lại.';continue
        if len(attacks)>1:
            row['reason']='Khung từ có nhiều attack cạnh tranh; cần xác định mốc hát, không chọn theo nốt cũ.';continue
        attack=attacks[0];sample=round(attack['time']*rate)-offset
        row['evidence'].update({k:v for k,v in attack.items() if k!='score'})
        row['candidateSample']=sample
        row['wordOnsetAudioSample']=round(attack['time']*rate)
        if not note:
            row['reason']='Đã có ứng viên mốc từ nhưng chưa gắn nốt; cần xác định cao độ/nốt cho từ này.';continue
        if scope.get('scope') not in ('all','range') and note['id'] not in selected_ids:
            row['reason']='Đây là nốt luyến tiếp theo; chọn nốt đầu của từ để căn onset.';continue
        if note.get('source') in ('USER_EDIT','MIDI_IMPORT'):
            row['reason']='Nốt đã sửa tay hoặc nhập MIDI được giữ nguyên; mốc từ chỉ để đối chiếu.';continue
        if len(owners.get(note['id'],[]))>1:
            row['reason']='Nhiều từ đang chung một nốt; cần tách/ghép khung từ trước khi căn nốt.';continue
        if not 0 <= sample < note['endSample']:
            row['reason']='Mốc hát nằm ngoài độ dài nốt hiện tại; cần sửa khung nốt, không kéo lời về nốt.';continue
        if any(other['id']!=note['id'] and sample<other['endSample'] and note['endSample']>other['startSample'] for other in ordered):
            row['reason']='Nốt theo mốc từ sẽ chồng nốt khác; cần sửa độ dài/khung nốt trước.';continue
        row.update(status='review',proposedStartSample=sample,deltaMs=round((sample-note['startSample'])*1000/rate,1),
                   reason='Mốc từ lấy từ vocal trong vùng Whisper. Nghe xác nhận để nốt theo mốc từ; giữ cao độ và đuôi nốt.')
    if scope.get('scope') != 'range':
        for note in selected:
            if note['id'] in covered: continue
            rows.append({'wordId':None,'wordText':'Chưa gắn lời','noteId':note['id'],
                         'oldStartSample':note['startSample'],'endSample':note['endSample'],'midi':note['midi'],
                         'status':'unresolved','proposedStartSample':None,'candidateSample':None,'evidence':{},
                         'reason':'Chưa có từ dẫn đường cho nốt; không suy mốc hát từ nốt MIDI.'})
    return rows


def propose(store, session_id, payload):
    detail = store.get(session_id); project = detail.get('project')
    if not project or payload.get('expectedRevision') != project.get('revision'):
        raise SessionStoreError('Bản nhạc đã thay đổi; tải lại trước khi ReOnset.', 409)
    if project.get('source', {}).get('format') != 'VOCAL_STEM':
        raise SessionStoreError('ReOnset cần vocal stem đã xác định; chưa dùng full mix có trống để sửa nốt.', 422)
    if not 0 < project['source'].get('duration', 0) <= 1800:
        raise SessionStoreError('ReOnset hiện hỗ trợ audio tối đa 30 phút.', 422)
    selected = select_notes(project, payload)
    if not selected and payload.get('scope') not in ('all','range'):
        raise SessionStoreError('Không có onset nốt trong phạm vi đã chọn.', 422)
    asset = store.get_input(session_id, 'audio'); digest = file_hash(asset['path'])
    if digest != project['source'].get('sha256'):
        raise SessionStoreError('Audio không khớp hash nguồn bản nhạc; cần chọn lại đúng nguồn.', 409)
    with tempfile.TemporaryDirectory(prefix='kiam-onset-') as temp:
        output = Path(temp) / 'vocal.wav'
        try:
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(asset['path']), '-t', '1801',
                            '-ar', '16000', '-ac', '2', '-c:a', 'pcm_f32le', str(output)],
                           check=True, capture_output=True, timeout=180)
            samples, audio_rate = sf.read(output, dtype='float32', always_2d=True)
        except (OSError, subprocess.SubprocessError, RuntimeError) as error:
            raise SessionStoreError('Không đọc được vocal audio để tìm onset.', 422) from error
        duration = len(samples)/audio_rate
        if abs(duration-project['source']['duration']) > .1:
            raise SessionStoreError('Thời lượng audio không khớp timeline của bản nhạc.', 422)
        rows = propose_from_samples(project, selected, samples, audio_rate, payload)
    if file_hash(asset['path']) != digest or fingerprint(store.get(session_id)['project']) != fingerprint(project):
        raise SessionStoreError('Nguồn hoặc bản nhạc thay đổi trong lúc phân tích; chạy lại ReOnset.', 409)
    proposal = {'schema': 'kiam.reonset/v2', 'id': str(uuid.uuid4()), 'algorithm': ALGORITHM,
                'sessionId': session_id, 'baseRevision': project['revision'], 'fingerprint': fingerprint(project),
                'sourceHash': digest, 'sampleRate': project['source']['sampleRate'],
                'offsetSamples': audio_offset_samples(project), 'items': rows,
                'createdAt': store._now(), 'scope': payload.get('scope', 'notes'),
                'warnings': ['Bản nhạc còn nốt chồng thời gian. Sửa overlap trước khi áp dụng; các mốc hiện chỉ để đối chiếu.'] if overlaps(project['notes']) else []}
    path = Path(detail['folderPath']) / 'annotations' / 'reonset' / (proposal['id'] + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    store._atomic_text(path, json.dumps(proposal, ensure_ascii=False))
    return proposal


def apply_proposal(project, payload, folder, conn):
    if not isinstance(payload, dict) or payload.get('reviewed') is not True:
        raise SessionStoreError('Nghe và chọn các mốc trước khi áp dụng ReOnset.', 422)
    try:
        proposal_id = str(uuid.UUID(payload.get('proposalId', '')))
        proposal = json.loads((folder / 'annotations' / 'reonset' / (proposal_id + '.json')).read_text(encoding='utf-8'))
    except (ValueError, TypeError, OSError) as error:
        raise SessionStoreError('Không tìm thấy bản đề xuất ReOnset.', 422) from error
    if proposal.get('algorithm') != ALGORITHM:
        raise SessionStoreError('Đề xuất dùng thuật toán cũ; chạy lại ReOnset theo mốc lời.', 409)
    if proposal['fingerprint'] != fingerprint(project):
        raise SessionStoreError('Đề xuất đã cũ; chạy ReOnset lại trên bản nhạc hiện tại.', 409)
    asset = conn.execute("SELECT relative_path, sha256 FROM session_inputs WHERE kind='audio'").fetchone()
    if not asset:
        raise SessionStoreError('Vocal audio đã bị gỡ.', 409)
    path = (folder / asset['relative_path']).resolve()
    if folder.resolve() not in path.parents or not path.is_file() or asset['sha256'] != proposal['sourceHash'] or file_hash(path) != proposal['sourceHash']:
        raise SessionStoreError('Vocal audio đã thay đổi; không áp dụng đề xuất cũ.', 409)
    ids = payload.get('noteIds')
    if not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids) or len(ids) != len(set(ids)):
        raise SessionStoreError('Chọn ít nhất một đề xuất hợp lệ.', 422)
    changes = {r['noteId']: r for r in proposal['items'] if r['status'] == 'review' and r['noteId'] in ids}
    if len(changes) != len(ids):
        raise SessionStoreError('Không áp dụng nốt chưa có đề xuất rõ ràng.', 422)
    for note in project['notes']:
        if note['id'] in changes:
            note.update(startSample=changes[note['id']]['proposedStartSample'], source='USER_EDIT')
    if overlaps(project['notes']):
        raise SessionStoreError('Các nốt còn chồng thời gian; xử lý overlap trước khi áp dụng ReOnset.', 422)
    changes_by_word = {r['wordId']:r for r in changes.values()}
    for word in (project.get('lyricsDocument') or {}).get('syllables', []):
        row = changes_by_word.get(word['id'])
        if row:
            # Independent source-audio anchor, never copied back from MIDI.
            word['vocalTiming'] = {'onsetSample':row['wordOnsetAudioSample'],
                'sampleRate':proposal['sampleRate'], 'sourceHash':proposal['sourceHash'],
                'text':word['text'], 'status':'USER_CONFIRMED', 'algorithm':ALGORITHM,
                'whisperStart':row['evidence']['whisperTime'], 'whisperEnd':row['evidence']['whisperEnd']}
            word['targetSample'] = row['wordOnsetAudioSample']-proposal['offsetSamples']
    project['lastReOnset'] = {'proposalId': proposal_id, 'algorithm': ALGORITHM, 'noteIds': ids,
                             'sourceHash': proposal['sourceHash'], 'baseRevision': proposal['baseRevision']}
