"""Lyric correction UI on isolated 8768/5175 services. No real session writes."""
import json
import sys
import time
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.check_composite_audio_flow import fixture_project, upload_fixture_audio

BASE = 'http://127.0.0.1:8768'
OUT = ROOT / 'local_data/qa/note-lyrics'


def request(path, method='GET', **kwargs):
    response = requests.request(method, BASE + path, timeout=30, **kwargs)
    response.raise_for_status()
    return response.json()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sid = request('/api/sessions', 'POST', json={'name': 'QA explicit note lyrics'})['id']
    p = fixture_project({'id': sid})
    p['notes'] = [{'id': f'n{i+1}', 'startSample': 4000 + 4800*i, 'endSample': 8000 + 4800*i,
                   'midi': 62, 'source': 'MIDI_IMPORT'} for i in range(5)]
    words = p['lyricsDocument']['syllables'][:4]
    for word, text, ids, target in zip(words, ['Em', 'sẽ', 'thôi', 'Không'], [['n1'], [], ['n4'], ['n5']], [4000, 8800, 18400, 23200]):
        word.update(text=text, rawText=text, normalizedText=text.lower(), singingParts=[text], attachedNoteIds=ids, targetSample=target)
    doc = p['lyricsDocument']
    doc['syllables'] = words
    doc['sections'] = [{'id': 's1', 'name': 'Verse', 'order': 0, 'phraseIds': ['p1'], 'cueIds': []}]
    doc['rawSource'] = p['lyricsText'] = 'Em sẽ thôi Không'
    phrase = doc['phrases'][0]
    phrase.update(raw=doc['rawSource'], syllableIds=[w['id'] for w in words], segments=[{'type': 'SYLLABLE', 'syllableId': w['id']} for w in words])
    request(f'/api/sessions/{sid}/project', 'PUT', json=p)
    upload_fixture_audio(BASE, sid)
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 1600, 'height': 1000})
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto('http://localhost:5175/scores/' + sid)
        frame = page.frame_locator('iframe')
        frame.locator('.audio-roll-note').first.wait_for()
        def note(n): return frame.locator(f'.audio-roll-note[data-flow-note-id="{n}"]')
        def saved(): return request(f'/api/sessions/{sid}')['project']
        def word(project, wid): return next(w for w in project['lyricsDocument']['syllables'] if w['id'] == wid)
        def dialog(): return frame.locator('#noteLyricsDialog')
        def apply(): dialog().get_by_role('button', name='Áp dụng', exact=True).click()
        def closed(): dialog().wait_for(state='detached')
        def open_f2(n): note(n).focus();note(n).press('F2');dialog().wait_for()

        note('n1').click()  # Leave a previous word selected, then open an empty note.
        note('n2').dblclick()
        edit = frame.locator('#audioEditWord')
        assert edit.is_enabled() and 'Gắn lời' in edit.inner_text()
        edit.click()
        assert 'Chưa gắn lời' in dialog().inner_text()
        apply()
        assert 'Chọn một từ' in dialog().locator('[role=status]').inner_text()
        dialog().locator('[name=word]').select_option('w2')
        page.screenshot(path=str(OUT / 'pending-word.png'))
        apply();closed()
        assert word(saved(), 'w2')['attachedNoteIds'] == ['n2']

        # Inspector pins n2, while F2 on n3 must edit n3.
        open_f2('n3')
        dialog().locator('[name=action]').select_option('extend')
        dialog().locator('[name=word]').select_option('w2')
        apply();closed()
        assert word(saved(), 'w2')['attachedNoteIds'] == ['n2', 'n3']
        assert '↳ sẽ' in note('n3').inner_text()

        open_f2('n4')
        dialog().locator('[name=action]').select_option('create')
        dialog().locator('[name=text]').fill('hai từ')
        apply();assert 'một từ' in dialog().locator('[role=status]').inner_text()
        dialog().locator('[name=text]').fill('thật')
        def reject(route):
            if route.request.method == 'POST': route.fulfill(status=503, content_type='application/json', body='{"detail":"QA temporary save failure"}')
            else: route.continue_()
        page.route('**/commands', reject)
        apply()
        dialog().get_by_role('button', name='Lưu lại', exact=True).wait_for()
        assert 'QA temporary' in dialog().locator('[role=status]').inner_text()
        page.unroute('**/commands', reject)
        dialog().get_by_role('button', name='Lưu lại', exact=True).click();closed()
        result = saved()
        new_id = next(w['id'] for w in result['lyricsDocument']['syllables'] if w['text'] == 'thật')
        assert result['lyricsText'] == 'Em sẽ thôi thật Không'

        open_f2('n4')
        dialog().locator('[name=word]').select_option(new_id)
        dialog().locator('[name=text]').fill('rất')
        apply();closed()
        assert word(saved(), new_id)['singingParts'] == ['rất']

        open_f2('n4')
        dialog().locator('[name=action]').select_option('detach')
        dialog().locator('[name=word]').select_option(new_id)
        apply();closed()
        assert word(saved(), new_id)['attachedNoteIds'] == []
        # Undo is outside the dialog, so it must restore the complete lyric frame.
        note('n4').focus();note('n4').press('Control+z')
        deadline=time.monotonic()+10
        while word(saved(), new_id)['attachedNoteIds'] != ['n4'] and time.monotonic()<deadline:
            page.wait_for_timeout(200)
        assert word(saved(), new_id)['attachedNoteIds'] == ['n4']

        page.reload();frame.locator('.audio-roll-note').first.wait_for()
        assert '↳ sẽ' in note('n3').inner_text()
        assert 'rất' in note('n4').inner_text()
        note('n4').click(button='right')
        frame.get_by_role('menuitem', name='Sửa / gắn lời…', exact=True).click()
        assert dialog().is_visible()
        for width,height in [(1920,1080),(1600,1000),(1600,1100),(1100,1000),(1366,768)]:
            page.set_viewport_size({'width':width,'height':height})
            box=dialog().bounding_box();assert box['x']>=0 and box['y']>=0 and box['x']+box['width']<=width and box['y']+box['height']<=height
        page.screenshot(path=str(OUT / 'dialog-1366.png'))
        dialog().get_by_role('button', name='Hủy', exact=True).click()
        result = saved()
        keys = ['id','startSample','endSample','midi','source']
        assert [{k:n[k] for k in keys} for n in result['notes']] == [{k:n[k] for k in keys} for n in p['notes']]
        assert result['source'] == p['source']
        assert not errors, errors
        page.screenshot(path=str(OUT / 'reloaded.png'))
        report = {'sessionId': sid, 'pageErrors': errors, 'checks': ['empty inspector', 'stale selection', 'F2 target', 'pending attachment', 'two-note continuation', 'single-word validation', 'create in lyric order', '503 retry without duplicate', 'edit singing text', 'detach and undo', 'reload', 'context menu', 'MIDI/source unchanged']}
        (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(report, ensure_ascii=True))
        browser.close()


if __name__ == '__main__': main()
