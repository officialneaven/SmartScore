"""Move audio and its score events together against a fixed musical grid."""
import math
import re


def shift_samples(project):
    return int(project.get('timelineShiftSamples') or 0)


def audio_offset_samples(project):
    return int(project.get('scoreAudioOffsetSamples') or 0) - shift_samples(project)


def placement_grid(project):
    rate = project['source']['sampleRate']
    meta = project.get('project') or {}; analysis = project.get('analysis') or {}
    points = meta.get('tempoMap') or []
    bpm = analysis.get('manualBpm') or (points[0].get('bpm') if points else None) or analysis.get('detectedBpm')
    if type(bpm) not in (int, float) or not math.isfinite(bpm) or not 20 <= bpm <= 400:
        raise ValueError('Nhập BPM trước khi dịch cả bài theo lưới.')
    if any(abs(float(point.get('bpm', bpm))-bpm) > 1e-6 for point in points[1:]):
        raise ValueError('Dịch cả bài hiện cần BPM cố định; bản nhạc này có nhiều tempo.')
    match = re.fullmatch(r'(\d+)/(\d+)', str(analysis.get('meter') or meta.get('meter') or '4/4'))
    if not match or not all(int(v) > 0 for v in match.groups()):
        raise ValueError('Nhịp không hợp lệ.')
    beats_per_bar = int(match[1])*4/int(match[2]); samples_per_beat = rate*60/bpm
    return {'bpm':bpm, 'beatsPerBar':beats_per_bar, 'samplesPerBeat':samples_per_beat,
            'samplesPerBar':samples_per_beat*beats_per_bar, 'supported':True}


def placement_grid_info(project):
    try:
        return placement_grid(project)
    except (ValueError, TypeError, KeyError, ZeroDivisionError) as error:
        return {'supported':False, 'reason':str(error)}


def apply_placement(project, payload):
    if not isinstance(payload, dict):
        raise ValueError('Thiếu vị trí dịch cả bài.')
    grid = placement_grid(project)
    bpm, beats_per_bar, samples_per_beat = grid['bpm'], grid['beatsPerBar'], grid['samplesPerBeat']
    rate = project['source']['sampleRate']; meta = project.setdefault('project', {})
    mode = payload.get('snapMode', 'bar')
    if mode not in {'bar', 'beat'}:
        raise ValueError('Snap phải là bar hoặc phách.')
    requested = payload.get('requestedShiftSamples')
    if 'targetStartBar' in payload:
        bar = payload['targetStartBar']
        if type(bar) is not int or bar < 1:
            raise ValueError('Bar bắt đầu phải là số nguyên từ 1.')
        requested = (bar-1)*beats_per_bar*samples_per_beat + int(project.get('scoreAudioOffsetSamples') or 0)
    if type(requested) not in (int, float) or not math.isfinite(requested) or requested < 0 or requested > rate*3600:
        raise ValueError('Vị trí audio phải từ 0 đến 60 phút trên timeline.')
    step = samples_per_beat*(beats_per_bar if mode == 'bar' else 1)
    previous = shift_samples(project)
    if 'targetStartBar' in payload or requested == 0:
        target = round(requested)
    else:
        target = previous + round(math.floor((requested-previous)/step+.5)*step)
    if not 0 <= target <= rate*3600:
        raise ValueError('Vị trí sau snap vượt giới hạn timeline.')
    delta = target-previous
    delta_seconds = delta/rate; delta_beats = delta/samples_per_beat
    if not delta:
        return
    def move(item, fields):
        for field in fields:
            value = item.get(field)
            if type(value) in (int, float):
                result = value+delta
                if result < 0:
                    raise ValueError('Dịch sang trái sẽ đưa dữ liệu trước đầu timeline. Hãy chọn vị trí muộn hơn.')
                item[field] = round(result)
    for note in project.get('notes', []):
        move(note, ('startSample', 'endSample'))
    for chord in meta.get('chords', []):
        move(chord, ('startSample', 'endSample'))
        if type(chord.get('startBeat')) in (int, float):
            chord['startBeat'] += delta_beats
    for collection in ('structure_sections', 'dynamics', 'key_changes'):
        for event in meta.get(collection, []):
            move(event, ('startSample', 'endSample'))
    document = project.get('lyricsDocument') or {}
    for section in document.get('sections', []):
        move(section, ('startSample', 'endSample', 'nominalStartSample', 'nominalEndSample',
                       'lyricStartSample', 'lyricEndSample', 'manualStartSample'))
        if type(section.get('startSample')) is int:
            section['placementStartSample'] = section['startSample']
            section['placementEndSample'] = section.get('endSample')
            section['startBar'] = max(0, math.floor(section['startSample']/grid['samplesPerBar']+1e-8))
            if 'manualStartBar' in section:
                section['manualStartBar'] = section['startBar']
            section['startBarLabel'] = section['plannedStartBarLabel'] = section['startBar']+1
        if type(section.get('endSample')) is int:
            section['endBar'] = section['endBarLabel'] = math.ceil(section['endSample']/grid['samplesPerBar']-1e-8)
    for cue in document.get('cues', []):
        move(cue, ('startSample', 'endSample', 'targetSample'))
    for word in (project.get('lyricsDocument') or {}).get('syllables', []):
        move(word, ('targetSample', 'startSample', 'endSample'))
    for tag in meta.get('barTags', []):
        tag['startSample'] = int(tag.get('startSample', round(tag['barIndex']*beats_per_bar*samples_per_beat)))
        move(tag, ('startSample',))
        tag['barIndex'] = max(0, math.floor(tag['startSample']/samples_per_beat/beats_per_bar+1e-8))
    timing = project.get('lyricTimingAnchors')
    if timing:
        for item in timing.get('items', []):
            for key in ('start', 'end'):
                if type(item.get(key)) in (int, float):
                    item[key] += delta_seconds
        timing['scoreOffsetSeconds'] = (int(project.get('scoreAudioOffsetSamples') or 0)-target)/rate
    project['timelineShiftSamples'] = target
    project['timelinePlacement'] = {'version':1, 'snapMode':mode, 'bpm':bpm,
                                    'lastDeltaSamples':delta, 'previousShiftSamples':previous}
