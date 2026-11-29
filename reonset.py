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

ALGORITHM = 'vocal-energy-whisper/v1'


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


def whisper_anchors(project):
    """Only accept matched anchors backed by unchanged raw Whisper timestamps."""
    rate = project['source']['sampleRate']; offset = (audio_offset_samples(project)) / rate
    raw = (project.get('whisperTiming') or {}).get('words') or []
    words = [w for w in _lyrics_in_source_order(project) if w.get('kind') != 'PLACEHOLDER']
    # Existing anchor indices refer to document flow, never phrase-local order.
    def comparison_key(text):
        value = unicodedata.normalize('NFD', str(text or '').lower()).replace('đ', 'd')
        return re.sub('[^a-z0-9]', '', value)
    stored_signature = (project.get('lyricTimingAnchors') or {}).get('signature')
    if stored_signature is not None and stored_signature != '\x1f'.join(comparison_key(w.get('text')) for w in words):
        return {}
    anchors = {}
    for anchor in (project.get('lyricTimingAnchors') or {}).get('items', []):
        index = anchor.get('lyricIndex')
        if type(index) is not int or not 0 <= index < len(words) or anchor.get('similarity', 0) < .7:
            continue
        start = anchor.get('audioStart', (anchor.get('start', 0) + offset))
        if not isinstance(start, (int, float)) or not math.isfinite(start):
            continue
        if not any(isinstance(w.get('start'), (int, float)) and abs(w['start'] - start) < .005 for w in raw):
            continue
        linked = words[index].get('attachedNoteIds') or []
        # A sustained word across several notes is not several word attacks.
        if linked:
            first = min((n for n in project['notes'] if n['id'] in linked), key=lambda n: n['startSample'], default=None)
            if first:
                anchors.setdefault(first['id'], []).append(float(start))
    return anchors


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


def propose_from_samples(project, selected, samples, audio_rate):
    rate = project['source']['sampleRate']; offset = int(audio_offset_samples(project))
    ordered = sorted(project['notes'], key=lambda n: (n['startSample'], n['id']))
    anchors = whisper_anchors(project); by_id = {n['id']: i for i, n in enumerate(ordered)}
    rows = []
    for note in selected:
        i = by_id[note['id']]; center = (note['startSample'] + offset) / rate
        lower = (ordered[i-1]['endSample'] + offset) / rate if i else offset/rate
        # Search by neighboring onsets, then validate against preceding duration.
        # Otherwise a late previous tail hides useful evidence from the review.
        search_lower = (ordered[i-1]['startSample'] + note['startSample'] + 2*offset)/(2*rate) if i else offset/rate
        upper = (note['endSample'] + offset - 1) / rate
        if i+1 < len(ordered):
            upper = min(upper, (note['startSample']+ordered[i+1]['startSample']+2*offset)/(2*rate))
        row = {'noteId': note['id'], 'oldStartSample': note['startSample'], 'endSample': note['endSample'],
               'midi': note['midi'], 'status': 'unresolved', 'proposedStartSample': None, 'evidence': {}}
        attack = attack_candidate(samples, audio_rate, center, search_lower, upper)
        if not attack:
            row['reason'] = 'Không có valley → attack rõ trong vùng hợp lệ.'
        else:
            sample = round(attack['time'] * rate) - offset
            row['evidence'] = {k: v for k, v in attack.items() if k != 'score'}
            row['candidateSample'] = sample
            whisper = anchors.get(note['id'], [])
            nearest = min(whisper, key=lambda t: abs(t-attack['time']), default=None)
            row['evidence']['whisperTime'] = nearest
            if sample < round(lower*rate)-offset or not 0 <= sample < note['endSample']:
                row['reason'] = 'Mốc đè lên đuôi nốt trước; cần sửa độ dài trước khi áp dụng.'
            elif attack['periodicity'] < .35 or attack['spectralFlux'] < .08:
                row['reason'] = 'Attack thiếu bằng chứng âm hữu thanh / thay đổi phổ.'
            elif nearest is None:
                row['reason'] = 'Thiếu mốc Whisper độc lập cho nốt này; cần nghe và đặt mốc thủ công.'
            elif abs(nearest-attack['time']) > .12:
                row['reason'] = 'Waveform và Whisper lệch trên 120 ms; cần kiểm tra.'
            elif abs(sample-note['startSample']) <= rate*.005:
                row.update(status='unchanged', reason='Onset hiện tại đã nằm trong 5 ms của attack.')
            else:
                row.update(status='review', proposedStartSample=sample,
                           deltaMs=round((sample-note['startSample'])*1000/rate, 1),
                           reason='Energy + phổ + tính chu kỳ + Whisper đồng thuận; nghe trước khi áp dụng.')
        rows.append(row)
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
    if not selected:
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
        rows = propose_from_samples(project, selected, samples, audio_rate)
    if file_hash(asset['path']) != digest or fingerprint(store.get(session_id)['project']) != fingerprint(project):
        raise SessionStoreError('Nguồn hoặc bản nhạc thay đổi trong lúc phân tích; chạy lại ReOnset.', 409)
    proposal = {'schema': 'kiam.reonset/v1', 'id': str(uuid.uuid4()), 'algorithm': ALGORITHM,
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
    by_id = {n['id']: n for n in project['notes']}
    for word in (project.get('lyricsDocument') or {}).get('syllables', []):
        linked = [by_id[i] for i in word.get('attachedNoteIds', []) if i in by_id]
        first = min(linked, key=lambda n: n['startSample'], default=None)
        if first and first['id'] in changes:
            word['targetSample'] = first['startSample']
    project['lastReOnset'] = {'proposalId': proposal_id, 'algorithm': ALGORITHM, 'noteIds': ids,
                             'sourceHash': proposal['sourceHash'], 'baseRevision': proposal['baseRevision']}
