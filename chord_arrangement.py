"""Bar-length chord arrangements; all musical placement is owned by backend."""
import math
import re
import uuid

from score_timeline import SampleTempoTimeline

COMMANDS = {'fill_chord_pattern', 'insert_chord_slot', 'update_chord_slot', 'delete_chord_slot'}


def repair_legacy_blank_states(project, persisted=None):
    """Repair only missing/null flags backed by a saved, named chord.

    Never coerce strings/numbers or guess whether an unnamed chord is blank.
    For editor snapshots, a new malformed chord is not a legacy migration.
    """
    saved = {c.get('id'): c for c in ((persisted or {}).get('project') or {}).get('chords', [])
             if isinstance(c, dict)} if persisted is not None else None
    repaired = []
    for chord in (project.get('project') or {}).get('chords') or []:
        if not isinstance(chord, dict) or chord.get('isBlank') is not None:
            continue
        old = saved.get(chord.get('id')) if saved is not None else chord
        if old is None or old.get('isBlank') is not None:
            continue
        try:
            _symbol(old.get('symbol'))
            _symbol(chord.get('symbol'))
        except ValueError:
            continue
        chord['isBlank'] = False
        repaired.append(chord.get('id'))
    return repaired


def validate_chord_slots(project):
    chords = (project.get('project') or {}).get('chords') or []
    if not isinstance(chords, list) or len(chords) > 4096:
        raise ValueError('Chords must be an array of at most 4096 slots')
    ids = set()
    for chord in chords:
        if not isinstance(chord, dict):
            raise ValueError('Chord must be an object')
        if chord.get('arrangementVersion') != 1:
            continue
        cid = chord.get('id')
        if not isinstance(cid, str) or not cid or cid in ids:
            raise ValueError('Chord slot IDs must be unique nonempty strings')
        ids.add(cid)
        start, end = chord.get('startSample'), chord.get('endSample')
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            raise ValueError('Chord slot must have a positive sample duration')
        if _number(chord.get('durationBeats'), 'durationBeats') <= 0:
            raise ValueError('Chord duration must be positive')
        if type(chord.get('isBlank')) is not bool:
            raise ValueError(f'Chord {cid}: isBlank must be true or false')
        try:
            _symbol(chord.get('symbol'), chord['isBlank'])
        except ValueError as error:
            raise ValueError(f'Chord {cid}: symbol — {error}') from error
        if chord['isBlank'] and chord.get('symbol') not in ('', None):
            raise ValueError(f'Chord {cid}: a blank slot cannot also contain a symbol')
    slots = sorted((c for c in chords if c.get('arrangementVersion') == 1),
                   key=lambda c: c['startSample'])
    for previous, current in zip(slots, slots[1:]):
        if previous['endSample'] > current['startSample']:
            raise ValueError(f"Chord {current['id']}: position overlaps chord {previous['id']}")


def _symbol(value, blank=False):
    if blank:
        return ''
    if not isinstance(value, str) or not re.fullmatch(r'[A-Ga-g][#b♯♭]?[A-Za-z0-9#b♯♭+°øΔ() /-]{0,30}', value.strip()):
        raise ValueError('Enter a chord symbol such as C, Am7, Fmaj7 or G/B')
    value = value.strip()
    return value[0].upper()+value[1:]


def _number(value, label):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError(f'{label} must be a finite number')
    return float(value)


def apply_chord_command(project, command):
    payload = command.get('payload')
    if not isinstance(payload, dict):
        raise ValueError('Chord payload must be an object')
    repair_legacy_blank_states(project)
    metadata = project.setdefault('project', {})
    analysis = project.get('analysis') or {}
    source = project.get('source') or {}
    rate = int(source.get('sampleRate') or 44100)
    duration = float(source.get('duration') or 0)
    offset = int(project.get('scoreAudioOffsetSamples') or 0)
    audio_end = max(0, round(duration*rate)-offset+int(project.get('timelineShiftSamples') or 0))
    tempo = list(metadata.get('tempoMap') or [])
    bpm = analysis.get('manualBpm') or analysis.get('detectedBpm')
    if not tempo and not bpm:
        raise ValueError('Enter the song BPM before filling chords')
    if analysis.get('manualBpm'):
        tempo = [item for item in tempo if item.get('startSample') != 0]
        tempo.insert(0, {'startSample':0, 'bpm':analysis['manualBpm']})
    timeline = SampleTempoTimeline(rate, tempo, bpm)
    try:
        numerator, denominator = map(int, str(analysis.get('meter') or metadata.get('meter') or '4/4').split('/'))
        if numerator <= 0 or denominator <= 0:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError('Invalid time signature') from None
    bar_beats = numerator*4/denominator
    end_beat = timeline.sample_to_beats(audio_end)
    max_beat = end_beat+bar_beats*128  # explicit user outro, bounded allocation
    kind = command['type']
    chords = [dict(chord) for chord in metadata.get('chords') or []]
    chords.sort(key=lambda chord: (chord.get('startSample',0), chord.get('flowOrder',0)))

    def locate(sample):
        sample = _number(sample, 'requestedSample')
        if sample < 0 or timeline.sample_to_beats(sample) > max_beat:
            raise ValueError('Chord position is outside the arrangement')
        return timeline.sample_to_beats(sample)

    def new_slot(symbol, start, length, blank=False):
        return {'id':str(uuid.uuid4()), 'symbol':_symbol(symbol, blank),
                'startBeat':start, 'durationBeats':length, 'isBlank':blank,
                'source':'USER_EDIT', 'authoritative':True, 'arrangementVersion':1}

    if kind == 'fill_chord_pattern':
        pattern = payload.get('symbols')
        if not isinstance(pattern, list) or not 1 <= len(pattern) <= 32:
            raise ValueError('A chord loop must contain 1–32 symbols')
        pattern = [_symbol(symbol) for symbol in pattern]
        start = locate(payload.get('requestedSample'))
        if start >= end_beat:
            raise ValueError('Place the cursor before the end of the audio')
        if chords and payload.get('replaceExisting') is not True:
            raise ValueError('Confirm replacement of the existing chord arrangement')
        count = math.ceil((end_beat-start)/bar_beats-1e-10)
        if count > 4096:
            raise ValueError('Arrangement exceeds 4096 chord slots')
        chords = [new_slot(pattern[index % len(pattern)], start+index*bar_beats,
                           min(bar_beats, end_beat-start-index*bar_beats)) for index in range(count)]
    else:
        target_id = payload.get('chordId')
        index = next((i for i, chord in enumerate(chords) if chord.get('id') == target_id), None)
        if index is None:
            raise ValueError('Chord no longer exists; reload the session')
        # Legacy chords are promoted explicitly by a user chord command only.
        for i, chord in enumerate(chords):
            # Keep the exact beat phase: sample->beat->sample rounding otherwise
            # makes contiguous slots overlap by a sample after inserting a blank.
            beat = chord.get('startBeat')
            if not isinstance(beat, (int, float)) or abs(timeline.beats_to_sample(beat)-chord.get('startSample',0)) > 1:
                beat = timeline.sample_to_beats(chord.get('startSample',0))
            chord['startBeat'] = beat
            next_beat = timeline.sample_to_beats(chords[i+1].get('startSample',0)) if i+1<len(chords) else end_beat
            chord['durationBeats'] = (float(chord['durationBeats']) if chord.get('arrangementVersion') == 1
                                      else max(.25,min(bar_beats,next_beat-chord['startBeat'])))
            chord['arrangementVersion'] = 1
            if chord.get('source') != 'AUTO_CANDIDATE':
                chord.update(source='USER_EDIT', authoritative=True)
            chord.pop('anchorNoteId', None)
        selected = chords[index]
        if kind == 'delete_chord_slot':
            chords.pop(index)
        elif kind == 'insert_chord_slot':
            side = payload.get('side')
            if side not in {'left','right'} or type(payload.get('isBlank', False)) is not bool:
                raise ValueError('Choose left/right and a valid blank state')
            blank = payload.get('isBlank',False)
            position = selected['startBeat']+(selected['durationBeats'] if side=='right' else 0)
            at = index+(side=='right')
            for chord in chords[at:]:
                chord['startBeat'] += bar_beats
            chords.insert(at,new_slot(payload.get('symbol'),position,bar_beats,blank))
        elif kind == 'update_chord_slot':
            if 'symbol' in payload:
                selected['symbol'] = _symbol(payload['symbol'])
                selected['isBlank'] = False
                selected.update(source='USER_EDIT', authoritative=True, needs_review=False)
            if 'requestedSample' in payload:
                target = selected['startBeat']+round((locate(payload['requestedSample'])-selected['startBeat'])*4)/4
                if index and target < chords[index-1]['startBeat']+chords[index-1]['durationBeats']-1e-8:
                    raise ValueError('Chord would overlap the previous slot')
                delta = target-selected['startBeat']
                flowing = payload.get('flowing', True)
                if type(flowing) is not bool:
                    raise ValueError('Flowing must be true or false')
                for chord in (chords[index:] if flowing else [selected]):
                    chord['startBeat'] += delta
            if not any(key in payload for key in ('symbol','requestedSample')):
                raise ValueError('Provide a chord symbol or position')
        else:
            raise ValueError('Unknown chord command')
    if len(chords) > 4096:
        raise ValueError('Arrangement exceeds 4096 chord slots')
    for i, chord in enumerate(chords):
        if chord['startBeat'] < 0 or chord['startBeat']+chord['durationBeats'] > max_beat+1e-8:
            raise ValueError('Arrangement can extend at most 128 bars beyond the audio')
        chord['startSample'] = timeline.beats_to_sample(chord['startBeat'])
        chord['endSample'] = timeline.beats_to_sample(chord['startBeat']+chord['durationBeats'])
        chord['flowOrder'] = i
    metadata['chords'] = chords
    validate_chord_slots(project)
