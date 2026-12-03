"""Read-back and browser checks for the five applied word-owned sessions."""
import json
import time
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
RUN=ROOT/'local_data/word-performance-2026-12-02'
OUT=ROOT/'docs/plan/architect/evidence/word-performance-2026-12-03'


def get(sid):
    response=requests.get('http://127.0.0.1:8769/api/sessions/'+sid,timeout=60)
    response.raise_for_status();return response.json()['project']


def main():
    entries=json.loads((RUN/'applied.json').read_text(encoding='utf-8'))
    assert len(entries)==5
    results=[];errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1600,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)))
        for entry in entries:
            sid=entry['sessionId'];p=get(sid);words=[w for w in p['lyricsDocument']['syllables'] if w.get('kind')!='PLACEHOLDER'];notes=p['notes']
            before=json.loads((RUN/'backups-before-apply'/(sid+'-project.json')).read_text(encoding='utf-8'))
            assert p['revision']==entry['revision'];assert len(notes)==entry['proposedNotes']
            assert len(words)==len(notes)+entry['pending']
            for key in ('source','lyricsText','timelineShiftSamples','scoreAudioOffsetSamples'):assert before.get(key)==p.get(key),key
            for key in ('chords','barTags','tempoMap'):assert before['project'].get(key)==p['project'].get(key),key
            assert [(w['id'],w['text']) for w in p['lyricsDocument']['syllables']]==[(w['id'],w['text']) for w in before['lyricsDocument']['syllables']]
            ordered=sorted(notes,key=lambda n:n['startSample']);assert all(a['endSample']<=b['startSample'] for a,b in zip(ordered,ordered[1:]))
            fragments=p['refinedOutput']['notation']['noteFragments']
            for note in notes:
                parts=[f for f in fragments if f['sourceNoteId']==note['id']]
                assert min(f['startSample'] for f in parts)==note['startSample']
                assert max(f['endSample'] for f in parts)==note['endSample']
            page.goto('http://localhost:5174/scores/'+sid);frame=page.frame_locator('iframe');frame.locator('#audioLyricsText').wait_for()
            assert frame.locator('.audio-lyrics-word').all_text_contents()==[w['text'] for w in words]
            slots=frame.locator('body').evaluate('()=>window.__ss.state._wordNoteSlots')
            assert len(slots)==len(words);assert sum(s['midi'] is None for s in slots)==entry['pending']
            assert frame.locator('.audio-roll-note').count()==len(notes)
            deadline=time.monotonic()+60
            while frame.locator('#audio').evaluate('(a)=>a.readyState')<2 and time.monotonic()<deadline:page.wait_for_timeout(300)
            assert frame.locator('#audio').evaluate('(a)=>a.readyState')>=2
            frame.locator('#audioFlowWave').click(position={'x':200,'y':40});page.keyboard.press('Space');page.wait_for_timeout(350)
            assert frame.locator('#audio').evaluate('(a)=>!a.paused');page.keyboard.press('Space')
            frame.locator('#audioVocalExtras').click();dialog=frame.locator('#draftWordDialog');dialog.wait_for()
            assert dialog.locator('[name=extraText]').input_value()==''
            dialog.get_by_role('button',name='Đóng rà từ').click()
            page.screenshot(path=str(OUT/(sid+'-applied.png')))
            assert get(sid)==p
            results.append({'name':entry['name'],'sessionId':sid,'revision':p['revision'],'wordsAndSlots':len(words),
                            'notesWithPitch':len(notes),'pending':entry['pending'],'printTimingMatches':True,'unchangedByQA':True})
        for width,height in [(1600,900),(1600,1000),(1600,1100),(1100,1000)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(250)
            box=frame.locator('#audioLyricsText').bounding_box();assert box['y']+box['height']<=height+1,box
            assert frame.locator('#audioRollScroll').bounding_box()['height']>=200
            page.screenshot(path=str(OUT/f'applied-{width}x{height}.png'))
        browser.close();assert not errors,errors
    skip='c9b2cb49-2ed4-459c-a6a1-2a58cb68ed90'
    original=json.loads((ROOT/'local_data/batch-rerun-2026-12-02/backups'/(skip+'-project.json')).read_text(encoding='utf-8'))
    p=get(skip)
    for key in ('revision','notes','lyricsDocument','lyricsText','source','project'):assert p.get(key)==original.get(key),key
    report={'sessions':results,'skippedUnchanged':skip,'pageErrors':errors,'verificationSessionWrites':0}
    (OUT/'applied-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
