"""Resumable, explicit chord analysis; --apply publishes review candidates only."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import requests


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def request(path, **kwargs):
    response = requests.request(kwargs.pop('method', 'GET'),
                                'http://127.0.0.1:8769/api' + path, timeout=120, **kwargs)
    response.raise_for_status()
    return response.json()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('session_id')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    sid = str(uuid.UUID(args.session_id))
    folder = ROOT / 'local_data' / 'session-chords-2026-12-03' / sid
    folder.mkdir(parents=True, exist_ok=True)
    detail = request('/sessions/' + sid)
    source = Path(detail['folderPath']) / detail['inputs']['audio']['path']
    source_hash = digest(source)
    assert source_hash == detail['inputs']['audio']['sha256']
    save(folder / 'analysis-input.json', detail)
    report_path = folder / 'chord-candidates.json'
    if not report_path.exists():
        import soundfile as sf
        from server import separator_cmd, BS_MODEL, MODELS
        stems = folder / 'stems'
        stems.mkdir(exist_ok=True)
        marker = folder / 'stem-source.json'
        candidates = list(stems.glob('*Instrumental*.wav'))
        if not marker.exists():
            command = separator_cmd() + [str(source), '--model_filename', BS_MODEL,
                '--model_file_dir', str(MODELS / 'separator'), '--output_dir', str(stems),
                '--output_format', 'WAV', '--single_stem', 'Instrumental']
            print('Separating instrumental', flush=True)
            with (folder / 'separation.log').open('w', encoding='utf-8') as log:
                subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=1800)
            candidates = list(stems.glob('*Instrumental*.wav'))
            assert len(candidates) == 1
            save(marker, {'sourceHash':source_hash, 'stemHash':digest(candidates[0])})
        assert len(candidates) == 1
        instrumental = candidates[0]
        stem_hash = digest(instrumental)
        assert json.loads(marker.read_text(encoding='utf-8')) == {'sourceHash':source_hash, 'stemHash':stem_hash}
        info = sf.info(instrumental)
        rate = detail['project']['source']['sampleRate']
        if info.samplerate != rate:
            from scipy.signal import resample_poly
            import math
            audio, stem_rate = sf.read(instrumental)
            divisor = math.gcd(rate, stem_rate)
            converted = folder / 'instrumental-source-clock.wav'
            sf.write(converted, resample_poly(audio, rate//divisor, stem_rate//divisor, axis=0), rate, subtype='FLOAT')
            instrumental = converted
            stem_hash = digest(instrumental)
            info = sf.info(instrumental)
        total = info.frames
        assert abs(total / rate - detail['project']['source']['duration']) < .1
        os.environ.setdefault('SHEETSAGE2_DIR', str(ROOT.parent / 'SheetSage2'))
        from sheetsage2_adapter import SheetSage2Engine, offset_chunk_response
        engine = SheetSage2Engine(ROOT.parent / 'SheetSage2')
        chunks = folder / 'chunks'
        chunks.mkdir(exist_ok=True)
        segments = []
        for start in range(0, total, 24 * rate):
            end = min(total, start + 24 * rate)
            left, right = max(0, start - 3 * rate), min(total, end + 3 * rate)
            target = chunks / f'{start}-{end}.json'
            if target.exists():
                result = json.loads(target.read_text(encoding='utf-8'))
                assert result['sourceHash'] == stem_hash
            else:
                audio, _ = sf.read(instrumental, start=left, frames=right-left)
                clip = chunks / 'chunk.wav'
                sf.write(clip, audio, rate)
                response = offset_chunk_response(engine.transcribe(clip, melody_only=False), left, rate)
                result = {'sourceHash':stem_hash, 'sampleRate':rate, 'core':[start,end],
                          'response':response.model_dump(mode='json')}
                save(target, result)
            events = sorted(result['response']['chord_changes'], key=lambda c:c['startSample'])
            for index, event in enumerate(events):
                a = max(start, event['startSample'])
                b = min(end, events[index+1]['startSample'] if index+1 < len(events) else right)
                if b <= a:
                    continue
                entry = {'startSample':a, 'endSample':b, 'rawSymbol':event['symbol']}
                if segments and segments[-1]['rawSymbol'] == entry['rawSymbol'] and segments[-1]['endSample'] == a:
                    segments[-1]['endSample'] = b
                else:
                    segments.append(entry)
            print(f'{end/rate:.1f}/{total/rate:.1f}s: {len(segments)} chord intervals', flush=True)
        save(report_path, {'engine':'SheetSage2 pinned MERT FP32 adapter merge',
            'sourceHash':stem_hash, 'audioSourceHash':source_hash, 'sampleRate':rate,
            'durationSamples':total, 'segments':segments, 'reviewRequired':True,
            'inputKind':('Source minus saved BS-RoFormer vocal residual; not individual instrument stems'
                         if (folder / 'residual-provenance.json').exists() else
                         'BS-RoFormer instrumental, not individual instrument stems')})
    report = json.loads(report_path.read_text(encoding='utf-8'))
    assert report['audioSourceHash'] == source_hash
    from chord_candidates import build_candidates
    from chord_arrangement import validate_chord_slots
    latest = request('/sessions/' + sid)
    assert latest['inputs']['audio']['sha256'] == source_hash
    before = latest['project']
    if before['project'].get('chords'):
        raise RuntimeError('Existing chords preserved; refusing to overwrite')
    project = copy.deepcopy(before)
    chords, unsupported = build_candidates(project, report)
    assert chords and not unsupported, unsupported
    project['project']['chords'] = chords
    project['chordRecognition'] = {k:v for k,v in report.items() if k != 'segments'}
    project['chordRecognition']['count'] = len(chords)
    validate_chord_slots(project)
    save(folder / 'proposal.json', project)
    if not args.apply:
        print('Analysis complete; proposal saved, session unchanged.', flush=True)
        return
    save(folder / f'before-v{before["revision"]}.json', latest)
    request('/sessions/' + sid + '/commands', method='POST', json={
        'expectedRevision':before['revision'], 'commandId':str(uuid.uuid4()),
        'command':{'type':'replace_project', 'payload':project}})
    after = request('/sessions/' + sid)['project']
    for key in before:
        if key not in {'revision', 'project', 'refinedOutput', 'chordRecognition', 'updatedAt'}:
            assert after.get(key) == before[key], key
    for key in before['project']:
        if key != 'chords':
            assert after['project'].get(key) == before['project'][key], key
    assert after['project']['chords'] == chords
    save(folder / 'applied.json', {'sessionId':sid, 'revision':after['revision'],
        'chords':len(chords), 'symbols':sorted({c['symbol'] for c in chords}),
        'sourceNotesLyricsPreserved':True, 'reviewRequired':True})
    print('Published', len(chords), 'review candidates; revision', after['revision'], flush=True)


if __name__ == '__main__':
    main()
