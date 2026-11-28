"""Browser checks for composite note presentation against a running ScoreLocal.

Real sessions are GET-only. Edits use a new disposable session, removed on exit.
Run with system Python (Playwright installed): python tools/check_composite_audio_flow.py
"""
import argparse
import copy
import hashlib
import io
import json
from pathlib import Path
import urllib.request
import wave

from playwright.sync_api import sync_playwright

REAL_SESSIONS = [
    ('bong', '02b7bf72-eae1-4e69-9ec2-5f68c2c668c3'),
    ('cu-mai', '41458bed-19e3-49e1-9a40-0c1670e10012'),
]


def request(base, path, method='GET', payload=None):
    body = None if payload is None else json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(base + path, data=body, method=method,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def fixture_project(template):
    project = copy.deepcopy(template)
    project['revision'] = 1
    project.pop('refinedOutput', None)
    project.pop('lyricsDraft', None)
    project['source'] = {'name': 'Composite fixture', 'sampleRate': 8000, 'duration': 4}
    project['scoreAudioOffsetSamples'] = 0
    project['analysis'] = {'manualBpm': 120, 'meter': '4/4', 'key': 'D major'}
    project['project'] = {'title': 'Composite fixture', 'bpm': 120, 'meter': '4/4',
                          'key': 'D major', 'tempoMap': [{'startSample': 0, 'bpm': 120}],
                          'chords': [], 'structure_sections': [], 'notationOverrides': {}}
    project['notes'] = [{'id': f'n{i+1}', 'midi': 74, 'startSample': start,
                         'endSample': end, 'source': 'MIDI_IMPORT'}
                        for i, (start, end) in enumerate([(8000, 11200), (11200, 14400),
                                                         (16000, 20000), (20000, 24000)])]
    words = [{'id': f'w{i+1}', 'phraseId': 'p1', 'sectionId': 's1', 'order': i,
              'flowOrder': i, 'rawText': text, 'text': text, 'normalizedText': text.lower(),
              'singingParts': [text], 'kind': 'LEXICAL', 'sustainHint': False,
              'attachedNoteIds': ids, 'source': 'USER', 'needs_review': False}
             for i, (text, ids) in enumerate([('Qua', ['n1']), ('Phố', ['n2']),
                                              ('ngân', ['n3', 'n4']), ('mãi', ['n3']), ('chờ', [])])]
    raw = 'Qua Phố ngân mãi chờ'
    project['lyricsText'] = raw
    project['lyricsDocument'] = {
        'parserVersion': '1.6', 'alignmentVersion': 11, 'timelineVersion': 3,
        'title': '', 'rawSource': raw, 'cues': [], 'sections': [], 'syllables': words,
        'phrases': [{'id': 'p1', 'sectionId': 's1', 'order': 0, 'raw': raw,
                     'segments': [{'type': 'SYLLABLE', 'syllableId': w['id']} for w in words],
                     'syllableIds': [w['id'] for w in words], 'chordMarkers': []}],
    }
    return project


def upload_fixture_audio(base, session_id):
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as stream:
        stream.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
        stream.writeframes(bytes(4 * 8000 * 2))
    audio = buffer.getvalue()
    boundary = 'scorelocal-composite-qa'
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="fixture.wav"\r\n'
            'Content-Type: audio/wav\r\n\r\n').encode() + audio + f'\r\n--{boundary}--\r\n'.encode()
    req = urllib.request.Request(base + f'/api/sessions/{session_id}/inputs/audio', data=body,
                                 headers={'Content-Type': 'multipart/form-data; boundary=' + boundary}, method='POST')
    with urllib.request.urlopen(req, timeout=30) as response:
        json.load(response)
    return hashlib.sha256(audio).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://localhost:8767')
    parser.add_argument('--output', type=Path, default=Path('local_data/qa/composite-2026-11-28'))
    parser.add_argument('--freeze-real-snapshots', action='store_true', help='Use captured GET snapshots while the user edits live sessions; fixture writes still use the real API')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    base = args.base_url.rstrip('/')
    details = {sid: request(base, '/api/sessions/' + sid) for _, sid in REAL_SESSIONS}
    originals = {sid: detail['project'] for sid, detail in details.items()}
    errors, writes, results = [], [], []
    source_changes = []
    temporary = None
    try:
        with sync_playwright() as engine:
            browser = engine.chromium.launch(channel='msedge', headless=True)
            page = browser.new_page(viewport={'width': 1366, 'height': 768})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('console', lambda message: errors.append(message.text) if message.type == 'error' else None)

            def protect_real_sessions(route):
                if route.request.method != 'GET' and any(sid in route.request.url for _, sid in REAL_SESSIONS):
                    writes.append(route.request.url)
                    return route.abort()
                if args.freeze_real_snapshots:
                    for sid, detail in details.items():
                        if route.request.url.rstrip('/') == base + '/api/sessions/' + sid:
                            return route.fulfill(json=detail)
                return route.continue_()

            page.route('**/api/**', protect_real_sessions)
            def instrument(route):
                response = route.fetch()
                html = response.text()
                marker = 'const state={'
                assert html.count(marker) == 1
                # Test-only observation hooks; no application behavior is mocked.
                hooks = 'window.__compositeQA={get state(){return state},get audio(){return audio},setAudioFlowZoom,syncAudioFlowScroll,focusAudioRollNote,updateAudioFlowPlayhead};'
                route.fulfill(response=response, body=html.replace(marker, hooks + marker, 1))

            page.route(base + '/', instrument)
            for name, sid in REAL_SESSIONS:
                page.goto('about:blank')
                page.goto(base + '/#/sessions/' + sid)
                page.wait_for_function('''count => document.querySelectorAll('#audioRollNotes .audio-roll-note').length === count''', arg=len(originals[sid]['notes']))
                page.wait_for_function("() => document.querySelector('#audio').readyState >= 2")
                page.wait_for_function("() => !!window.__compositeQA.state.audioBuffer")
                for width, height in [(1366, 768), (1920, 1080), (390, 844)]:
                    page.set_viewport_size({'width': width, 'height': height})
                    page.wait_for_timeout(150)
                    geometry = page.evaluate('''() => {
                      const lanes=[...document.querySelectorAll('[data-flow-scroll]')].filter(x=>x.getClientRects().length);
                      const represented=new Set([...document.querySelectorAll('.audio-roll-note')].flatMap(n=>JSON.parse(n.dataset.wordIds)));
                      for(const n of document.querySelectorAll('#audioUnlinkedWordList button'))represented.add(n.dataset.flowWordId);
                      return {lanes:lanes.map(x=>x.dataset.flowScroll),pageWidth:document.documentElement.scrollWidth,representedWords:represented.size,
                        noteCount:document.querySelectorAll('.audio-roll-note').length,
                        rowHeight:document.querySelector('.audio-pitch-label').getBoundingClientRect().height,
                        status:document.querySelector('#audioFlowStatus').textContent};
                    }''')
                    assert geometry['lanes'] == ['ruler', 'roll', 'chords', 'wave'], geometry
                    assert geometry['pageWidth'] <= width, geometry
                    assert geometry['representedWords'] == len(originals[sid].get('lyricsDocument', {}).get('syllables', [])), geometry
                    assert geometry['rowHeight'] == 36, geometry
                    assert not page.locator('.transport').is_visible()
                    assert page.locator('#volumeSlider,#muteBtn').count() == 0
                    if width == 390:
                        assert not page.locator('#projectSidebar').is_visible()
                        page.locator('#audioProjectToggle').click()
                        assert page.locator('#projectSidebar').is_visible()
                        page.keyboard.press('Escape')
                        assert not page.locator('#projectSidebar').is_visible()
                    page.screenshot(path=str(args.output / f'{name}-{width}.png'))
                    results.append({'session': sid, 'width': width, **geometry})
                page.set_viewport_size({'width': 1366, 'height': 768})
                for zoom in (12, 72, 288):
                    page.evaluate('zoom => window.__compositeQA.setAudioFlowZoom(zoom)', zoom)
                    page.wait_for_timeout(100)
                    measurements = page.evaluate('''() => {
                      const p=window.__compositeQA.state.project,zoom=window.__compositeQA.state.audioFlowZoom,roll=document.querySelector('#audioRollScroll');
                      let maxError=0;
                      for(const note of p.notes){const node=window.__compositeQA.state._audioFlowNoteChips.get(note.id);maxError=Math.max(maxError,Math.abs(parseFloat(node.style.left)-(86+(note.startSample+(p.scoreAudioOffsetSamples||0))/p.source.sampleRate*zoom)),Math.abs(node.getBoundingClientRect().width-(note.endSample-note.startSample)/p.source.sampleRate*zoom));}
                      const drifts=[];for(const left of [0,roll.scrollWidth/2,roll.scrollWidth]){window.__compositeQA.syncAudioFlowScroll(roll,left);const offsets=[...document.querySelectorAll('[data-flow-scroll]')].filter(x=>x.getClientRects().length).map(x=>x.scrollLeft);drifts.push(Math.max(...offsets)-Math.min(...offsets));}
                      return {zoom,maxError,drifts};
                    }''')
                    assert measurements['maxError'] <= 1.05, measurements
                    assert max(measurements['drifts']) <= 1, measurements
                    results.append({'session': sid, 'geometry': measurements})
                for lane in ('ruler', 'roll', 'wave'):
                    page.evaluate('window.__compositeQA.setAudioFlowZoom(72);window.__compositeQA.syncAudioFlowScroll(document.querySelector("#audioRollScroll"),500)')
                    host = page.locator(f'[data-flow-scroll="{lane}"]')
                    host.scroll_into_view_if_needed()
                    box = host.bounding_box()
                    pointer_x = box['x'] + box['width'] * .6
                    pointer_y = box['y'] + box['height'] / 2
                    expression = '''({lane,x}) => {const el=document.querySelector(`[data-flow-scroll="${lane}"]`);return (el.scrollLeft+x-el.getBoundingClientRect().left-86)/window.__compositeQA.state.audioFlowZoom}'''
                    before = page.evaluate(expression, {'lane': lane, 'x': pointer_x})
                    page.mouse.move(pointer_x, pointer_y)
                    page.keyboard.down('Control')
                    page.mouse.wheel(0, -120)
                    page.keyboard.up('Control')
                    page.wait_for_timeout(150)
                    after = page.evaluate(expression, {'lane': lane, 'x': pointer_x})
                    zoom = page.evaluate('window.__compositeQA.state.audioFlowZoom')
                    assert zoom > 72, (lane, zoom)
                    drift = abs(before-after) * zoom
                    assert drift <= 1, (lane, drift)
                    assert page.evaluate('window.visualViewport.scale') == 1
                    results.append({'session': sid, 'wheelLane': lane, 'zoom': zoom, 'anchorDriftPx': drift})
                page.evaluate('window.__compositeQA.setAudioFlowZoom(72);window.__compositeQA.syncAudioFlowScroll(document.querySelector("#audioRollScroll"),0)')
                # The only visible waveform seeks and owns keyboard focus.
                wave_host = page.locator('[data-flow-scroll="wave"]')
                wave_host.scroll_into_view_if_needed()
                wave_box = wave_host.bounding_box()
                page.mouse.click(wave_box['x'] + 86 + 72 * 2, wave_box['y'] + wave_box['height'] / 2)
                cursor = page.evaluate('audio.currentTime')
                assert abs(cursor - 2) < .03, cursor
                assert page.evaluate('document.activeElement.id') == 'audioFlowWave'
                page.keyboard.press('Space')
                page.wait_for_timeout(350)
                assert not page.evaluate('audio.paused')
                assert page.evaluate('audio.currentTime') > cursor + .15
                page.keyboard.press('Space')
                assert page.evaluate('audio.paused')
                results.append({'session': sid, 'singleWaveformAndSpacePlayback': 'pass'})
                # Actual source audio clock and composite highlight, no session write.
                first = originals[sid]['notes'][0]
                page.evaluate('''sample => {audio.currentTime=sample/window.__compositeQA.state.project.source.sampleRate+.03;window.__compositeQA.updateAudioFlowPlayhead(audio.currentTime)}''', first['startSample'])
                assert page.locator('.audio-roll-note.playing').count() == 1
                started = page.evaluate('''async () => {await audio.play();return audio.currentTime}''')
                page.wait_for_timeout(550)
                ended = page.evaluate('''() => {audio.pause();return audio.currentTime}''')
                assert ended > started + .2, (started, ended)
                if name == 'bong':
                    page.locator('#audioFlowReviewJump').click()
                    assert page.locator('.audio-roll-note.selected').count() >= 1
                    assert page.locator('#audioSelectedWord option').count() >= 1
                page.locator('#mainTabTranscription').click()
                page.locator('#scoreSvg').wait_for(state='visible')
                page.locator('#mainTabNotation').click()
                assert page.locator('.audio-roll-note').count() == len(originals[sid]['notes'])
                results.append({'session': sid, 'sourcePlaybackSeconds': round(ended-started, 3), 'tabs': 'pass'})
            # A real persisted fixture exercises the existing command path from
            # the new presentation. Never mutate a source project in the browser.
            created = request(base, '/api/sessions', 'POST', {'name': 'Disposable composite UI QA'})
            temporary = created['id']
            fixture = fixture_project(originals[REAL_SESSIONS[0][1]])
            fixture['sessionId'] = temporary
            fixture['source']['sha256'] = upload_fixture_audio(base, temporary)
            request(base, f'/api/sessions/{temporary}/project', 'PUT', fixture)
            page.goto('about:blank')
            page.goto(base + '/#/sessions/' + temporary)
            page.wait_for_function("() => document.querySelectorAll('.audio-roll-note').length===4")
            page.evaluate('window.__compositeQA.setAudioFlowZoom(288);window.__compositeQA.focusAudioRollNote("n1")')
            page.wait_for_timeout(150)
            qua = page.locator('.audio-roll-note[data-flow-note-id="n1"]')
            pho = page.locator('.audio-roll-note[data-flow-note-id="n2"]')
            assert qua.inner_text() == 'Qua'
            assert pho.inner_text() == 'Phố'
            a, b = qua.bounding_box(), pho.bounding_box()
            assert abs(a['y'] - b['y']) < 1
            assert abs(a['x'] + a['width'] - b['x']) < 1
            assert page.locator('#audioUnlinkedWords').is_visible()
            assert page.locator('#audioUnlinkedWordList button').text_content() == 'chờ'
            assert page.locator('.audio-roll-note[data-flow-note-id="n4"]').inner_text().startswith('↳')
            page.locator('.audio-roll-note[data-flow-note-id="n3"]').click()
            assert page.locator('#audioSelectedWord option').count() == 2
            qua.click()
            page.screenshot(path=str(args.output / 'qua-pho.png'))
            # Changing row height must preserve one-semitone drag geometry.
            point = qua.bounding_box()
            page.mouse.move(point['x'] + point['width']/2, point['y'] + point['height']/2)
            page.mouse.down()
            page.mouse.move(point['x'] + point['width']/2, point['y'] + point['height']/2 - 36, steps=6)
            page.mouse.up()
            assert page.evaluate('window.__compositeQA.state.project.notes.find(n=>n.id==="n1").midi') == 75
            page.keyboard.press('Control+z')
            assert page.evaluate('window.__compositeQA.state.project.notes.find(n=>n.id==="n1").midi') == 74
            handle = qua.locator('.audio-roll-resize').bounding_box()
            page.mouse.move(handle['x'] + handle['width']/2, handle['y'] + handle['height']/2)
            page.mouse.down()
            page.mouse.move(handle['x'] + handle['width']/2 - 28.8, handle['y'] + handle['height']/2, steps=6)
            page.mouse.up()
            assert abs(page.evaluate('window.__compositeQA.state.project.notes.find(n=>n.id==="n1").endSample') - 10400) <= 1
            assert page.evaluate('window.__compositeQA.state.project.notes.find(n=>n.id==="n2").startSample') == 11200
            page.keyboard.press('Control+z')
            assert page.evaluate('window.__compositeQA.state.project.notes.find(n=>n.id==="n1").endSample') == 11200
            results.append({'legacyDragAndResize': '36px = one semitone; resize keeps next note; undo pass'})
            qua.click()
            page.locator('#audioEditWord').click()
            # Typing spaces into the actual lyric editor must not start audio.
            page.keyboard.press('Space')
            assert page.evaluate('audio.paused')
            page.locator('#editPopup input').first.fill('Qua!')
            page.locator('#editPopup [data-act=ok]').click()
            page.wait_for_function("() => document.querySelector('.audio-roll-note[data-flow-note-id=n1] .audio-note-lyric').textContent==='Qua!'")
            page.wait_for_function('''() => !window.__compositeQA.state._autoSaveRunning && window.__compositeQA.state.project.revision > 1''')
            page.wait_for_timeout(700)
            saved = request(base, f'/api/sessions/{temporary}')['project']
            assert saved['lyricsDocument']['syllables'][0]['text'] == 'Qua!', saved['revision']
            assert saved['lyricsDocument']['syllables'][1]['text'] == 'Phố'
            assert saved['notes'][1] == fixture['notes'][1] or saved['notes'][1]['startSample'] == 11200
            page.locator('#mainTabTranscription').click()
            assert 'Qua!' in page.locator('#scoreSvg').text_content()
            page.reload()
            page.locator('.audio-roll-note[data-flow-note-id="n1"]').wait_for(state='attached')
            assert page.locator('.audio-roll-note[data-flow-note-id="n1"]').inner_text() == 'Qua!'
            results.append({'fixture': 'Qua/Phố + shared + melisma + unlinked', 'adjacentGeometry': 'pass', 'editWordReloadAndScore': 'pass', 'savedRevision': saved['revision']})
            page.wait_for_function("() => document.querySelector('#audio').readyState >= 2")
            page.evaluate('window.__compositeQA.setAudioFlowZoom(180);window.__compositeQA.syncAudioFlowScroll(document.querySelector("#audioRollScroll"),0)')
            page.locator('.audio-bar-cell[data-bar-index="1"]').click()
            page.locator('#editPopup .popup-extra-actions').get_by_role('button', name='Chorus', exact=True).click()
            page.wait_for_function("() => !window.__compositeQA.state._barTagSaving && !!document.querySelector('.audio-bar-tag')")
            tagged = request(base, f'/api/sessions/{temporary}')['project']
            assert tagged['project']['barTags'][0]['label'] == 'Chorus'
            assert tagged['notes'] == saved['notes']
            assert tagged['source'] == saved['source']
            page.evaluate('audio.currentTime=0;audio.pause()')
            tag = page.locator('.audio-bar-cell.tagged')
            tag.click()
            assert abs(page.evaluate('audio.currentTime') - 2) < .02
            assert page.evaluate('audio.paused')
            page.evaluate('audio.currentTime=0;audio.play()')
            tag.click()
            assert 2 <= page.evaluate('audio.currentTime') < 2.3
            assert not page.evaluate('audio.paused')
            page.evaluate('audio.pause()')
            tag.dblclick()
            page.locator('#editPopup input[data-key=label]').fill('Điệp khúc')
            page.locator('#editPopup [data-act=ok]').click()
            page.wait_for_function("() => !window.__compositeQA.state._barTagSaving && document.querySelector('.audio-bar-tag')?.textContent==='Điệp khúc'")
            page.screenshot(path=str(args.output / 'bar-tag.png'))
            page.reload()
            page.locator('.audio-bar-tag').wait_for(state='attached')
            assert page.locator('.audio-bar-tag').text_content() == 'Điệp khúc'
            page.locator('.audio-bar-cell.tagged').dblclick()
            page.locator('#editPopup [data-act=delete]').click()
            page.wait_for_function("() => !window.__compositeQA.state._barTagSaving && !document.querySelector('.audio-bar-tag')")
            page.keyboard.press('Control+z')
            page.locator('.audio-bar-tag').wait_for(state='attached')
            page.wait_for_timeout(700)
            restored = request(base, f'/api/sessions/{temporary}')['project']
            assert restored['project']['barTags'][0]['label'] == 'Điệp khúc'
            assert restored['project']['barTags'][0]['id'] == tagged['project']['barTags'][0]['id']
            results.append({'barTags': 'create/rename/seek-paused/seek-playing/reload/delete/undo pass',
                            'preservedNotesAndSource': True})
            browser.close()
        for _, sid in REAL_SESSIONS:
            current = request(base, '/api/sessions/' + sid)['project']
            if current != originals[sid]:
                source_changes.append({'sessionId': sid, 'capturedRevision': originals[sid]['revision'], 'currentRevision': current['revision']})
                assert args.freeze_real_snapshots, source_changes
        assert not errors, errors
        assert not writes, writes
    finally:
        if temporary:
            request(base, '/api/sessions/' + temporary, 'DELETE')
        (args.output / 'browser.json').write_text(json.dumps({'results': results, 'pageErrors': errors, 'blockedRealWrites': writes,
            'realSessionMode': 'captured GET snapshots + live audio' if args.freeze_real_snapshots else 'live GET',
            'inputRevisions': {sid: p['revision'] for sid, p in originals.items()}, 'externalSourceChanges': source_changes}, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'checks': len(results), 'pageErrors': errors, 'blockedRealWrites': writes, 'output': str(args.output)}))


if __name__ == '__main__':
    main()
