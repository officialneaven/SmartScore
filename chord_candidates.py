"""Convert recognizer intervals into editable, explicitly unverified chord slots."""
import re
import uuid

from score_timeline import SampleTempoTimeline
from timeline_placement import audio_offset_samples


def chord_symbol(raw):
    if raw in {'N', 'N.C.', 'no_chord'}:
        return ''
    match = re.fullmatch(r'([A-G][#b]?):(maj|min|maj7|min7|7|dim|dim7|hdim7|aug|sus2|sus4|sus4\(b7\)|maj6|min6|9|min9|maj9)(?:/([b#]?)([1-7]))?', raw)
    if not match:
        raise ValueError(f'Unsupported recognized chord: {raw}')
    root, quality, accidental, degree = match.groups()
    symbol = root + {'maj':'','min':'m','maj7':'maj7','min7':'m7','7':'7',
                   'dim':'dim','dim7':'dim7','hdim7':'m7b5','aug':'aug','sus2':'sus2',
                   'sus4':'sus4','sus4(b7)':'7sus4','maj6':'6','min6':'m6','9':'9','min9':'m9','maj9':'maj9'}[quality]
    if degree:
        pc = {'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}[root[0]]
        pc += 1 if '#' in root else -1 if 'b' in root else 0
        bass = (pc+[0,2,4,5,7,9,11][int(degree)-1]+({'b':-1,'#':1}.get(accidental,0))) % 12
        names = ['C','Db','D','Eb','E','F','Gb','G','Ab','A','Bb','B'] if 'b' in root else ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
        symbol += '/'+names[bass]
    return symbol


def build_candidates(project, report):
    rate = project['source']['sampleRate']
    if report['sampleRate'] != rate:
        raise ValueError('Chord/source sample rates differ')
    tempo = (project.get('project') or {}).get('tempoMap') or []
    analysis = project.get('analysis') or {}
    bpm = analysis.get('manualBpm') or analysis.get('detectedBpm') or 120
    if analysis.get('manualBpm'):
        tempo = [{'startSample':0,'bpm':bpm}, *[t for t in tempo if t['startSample']>0]]
    timeline = SampleTempoTimeline(rate, tempo, bpm)
    offset = audio_offset_samples(project)
    chords, unsupported = [], []
    for segment in report['segments']:
        try:
            symbol = chord_symbol(segment['rawSymbol'])
        except ValueError:
            unsupported.append(segment)
            continue
        start, end = segment['startSample']-offset, segment['endSample']-offset
        if start < 0 or end <= start:
            raise ValueError('Recognized interval cannot map to this score')
        if chords and start < chords[-1]['endSample']:
            raise ValueError('Recognized chords overlap')
        beat = timeline.sample_to_beats(start)
        chords.append({'id':str(uuid.uuid5(uuid.NAMESPACE_URL,
                       f"{report['sourceHash']}:{start}:{end}:{segment['rawSymbol']}")),
                       'symbol':symbol,'rawSymbol':segment['rawSymbol'], 'isBlank':not symbol,
                       'startSample':start,'endSample':end,'startBeat':beat,
                       'durationBeats':timeline.sample_to_beats(end)-beat,
                       'arrangementVersion':1,'flowOrder':len(chords),
                       'source':'AUTO_CANDIDATE','authoritative':False,'needs_review':True,
                       'evidence':{'engine':report['engine'],'audioHash':report['sourceHash'],
                                   'startSample':segment['startSample'],'endSample':segment['endSample']}})
    return chords, unsupported
