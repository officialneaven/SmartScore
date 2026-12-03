"""Read-only post-rerun checks against each portable snapshot and the browser."""
import json
import time
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1];RUN=ROOT/'local_data/rerun-current-2026-12-03'
OUT=ROOT/'docs/plan/architect/evidence/rerun-current-2026-12-03'

def get(sid):
    r=requests.get('http://127.0.0.1:8769/api/sessions/'+sid,timeout=90);r.raise_for_status();return r.json()['project']

def main():
    OUT.mkdir(parents=True,exist_ok=True);m=json.loads((RUN/'manifest.json').read_text(encoding='utf8'));results=[];errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1600,'height':1000})
        page.on('pageerror',lambda e:errors.append(str(e)))
        for e in m['entries']:
            assert e['status']=='applied';sid=e['sessionId'];p=get(sid)
            before=json.loads((RUN/sid/'before-project.json').read_text(encoding='utf8'))
            assert p['revision']==e['revision']
            for key in ('source','lyricsText','project','analysis','timelineShiftSamples','scoreAudioOffsetSamples','engravingLayout'):assert p.get(key)==before.get(key),key
            words=[w for w in p['lyricsDocument']['syllables'] if w.get('kind')!='PLACEHOLDER']
            assert [(w['id'],w['text']) for w in p['lyricsDocument']['syllables']]==[(w['id'],w['text']) for w in before['lyricsDocument']['syllables']]
            assert len(words)==len(p['notes'])+e['pending']
            new_notes={n['id']:n for n in p['notes']}
            for note in before['notes']:
                if note.get('source') in ('USER_EDIT','MIDI_IMPORT'):assert new_notes[note['id']]==note
            notes=sorted(p['notes'],key=lambda n:n['startSample'])
            assert all(a['endSample']<=b['startSample'] for a,b in zip(notes,notes[1:]))
            for note in notes:
                fragments=[f for f in p['refinedOutput']['notation']['noteFragments'] if f['sourceNoteId']==note['id']]
                assert min(f['startSample'] for f in fragments)==note['startSample']
                assert max(f['endSample'] for f in fragments)==note['endSample']
            page.goto('http://localhost:5174/scores/'+sid);f=page.frame_locator('iframe');f.locator('#audioLyricsText').wait_for()
            assert f.locator('.audio-lyrics-word').all_text_contents()==[w['text'] for w in words]
            slots=f.locator('body').evaluate('()=>window.__ss.state._wordNoteSlots')
            assert len(slots)==len(words);assert sum(s['midi'] is None for s in slots)==e['pending']
            assert f.locator('.audio-roll-note').count()==len(notes)
            deadline=time.monotonic()+60
            while not f.locator('body').evaluate('()=>!!window.__ss.state._audioFlowPeaks') and time.monotonic()<deadline:
                page.wait_for_timeout(250)
            assert f.locator('body').evaluate('()=>!!window.__ss.state._audioFlowPeaks'),'Waveform did not decode'
            f.locator('#audio').evaluate('async a=>{a.currentTime=1;await a.play()}')
            page.wait_for_timeout(350)
            assert f.locator('#audio').evaluate('a=>!a.paused&&a.currentTime>1')
            f.locator('#audio').evaluate('a=>a.pause()')
            page.screenshot(path=str(OUT/(sid+'-piano.png')))
            f.locator('#mainTabTranscription').click();f.locator('#scoreSvg').wait_for()
            f.locator('body').evaluate('async()=>{await document.fonts.ready;await new Promise(requestAnimationFrame)}')
            page.screenshot(path=str(OUT/(sid+'-sheet.png')))
            assert get(sid)==p,'Browser verification changed project'
            results.append({**e,'wordsPreserved':True,'manualEditsPreserved':True,'printTimingMatches':True,'qaWrites':0})
        browser.close()
    skip=m['skipped']['sessionId'];old=json.loads((RUN/'skipped-project.json').read_text(encoding='utf8'));current=get(skip)
    for key in ('revision','notes','lyricsText','lyricsDocument','source','project'):assert current.get(key)==old.get(key)
    assert not errors,errors
    report={'sessions':results,'skippedUnchanged':skip,'pageErrors':errors}
    (OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    (OUT/'manifest.json').write_bytes((RUN/'manifest.json').read_bytes());print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
