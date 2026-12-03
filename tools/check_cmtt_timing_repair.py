"""Read-only browser, source-PDF lyric and printed timing audit."""
import json
import re
from pathlib import Path
from urllib.parse import urljoin
import pymupdf
import requests
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1];SID='1427f09f-c443-4e74-8d92-344ee8b7eecd'
OUT=ROOT/'docs/plan/architect/evidence/cmtt-timing-audit-2026-12-03'

def get():
    r=requests.get('http://127.0.0.1:8769/api/sessions/'+SID,timeout=60);r.raise_for_status();return r.json()['project']

def main():
    OUT.mkdir(parents=True,exist_ok=True);p=get();words=p['lyricsDocument']['syllables'];errors=[]
    pdf=pymupdf.open('E:/Suno & Copyright/FINAL/LYRICS_ CMTT.pdf')
    raw='\n'.join(page.get_text() for page in pdf)
    raw=raw.replace('\u200b','');tokens=[t for t in re.sub(r'\[[\s\S]*?\]',' ',raw).split() if any(c.isalnum() for c in t)]
    assert tokens==[w['text'] for w in words]
    notes=sorted(p['notes'],key=lambda n:n['startSample']);rate=p['source']['sampleRate']
    assert notes[0]['lyric']=='Lần' and 24<notes[0]['startSample']/rate<24.5
    assert notes[1]['startSample']-notes[0]['endSample']<.2*rate
    assert all(a['endSample']<=b['startSample'] for a,b in zip(notes,notes[1:]))
    for note in notes:
        parts=[f for f in p['refinedOutput']['notation']['noteFragments'] if f['sourceNoteId']==note['id']]
        assert min(f['startSample'] for f in parts)==note['startSample']
        assert max(f['endSample'] for f in parts)==note['endSample']
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1774,'height':954})
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://localhost:5174/scores/'+SID);f=page.frame_locator('iframe');f.locator('#audioLyricsText').wait_for()
        assert f.locator('.audio-lyrics-word').all_text_contents()==tokens
        assert f.locator('.audio-roll-note').count()==366
        first=f.locator('.audio-lyrics-word').first;first.click();f.locator('#draftWordDialog').wait_for()
        page.screenshot(path=str(OUT/'first-word-review.png'))
        f.get_by_role('button',name='Đóng rà từ').click()
        f.locator('#mainTabTranscription').click();f.locator('#scoreSvg').wait_for();page.wait_for_timeout(500)
        page.screenshot(path=str(OUT/'score-after.png'))
        src=page.locator('iframe').get_attribute('src');print_page=browser.new_page()
        print_page.goto(urljoin(page.url,src));print_page.locator('#audioLyricsText').wait_for()
        print_page.locator('#mainTabTranscription').click();print_page.locator('#scoreSvg').wait_for();print_page.wait_for_timeout(500)
        print_page.pdf(path=str(OUT/'cmtt-after.pdf'),format='A4',print_background=True)
        browser.close()
    assert not errors,errors;assert get()==p,'QA unexpectedly changed the session'
    doc=pymupdf.open(OUT/'cmtt-after.pdf')
    for i,page in enumerate(doc):page.get_pixmap(matrix=pymupdf.Matrix(1,1)).save(OUT/f'page-{i+1}.png')
    report={'revision':p['revision'],'pdfWords':len(tokens),'savedWords':len(words),'missingWords':[],
            'firstWordStartSeconds':notes[0]['startSample']/rate,'firstWordEndSeconds':notes[0]['endSample']/rate,
            'nextWordStartSeconds':notes[1]['startSample']/rate,'notes':len(notes),'printTimingMatches':True,
            'pages':len(doc),'pageErrors':errors,'qaWrites':0}
    (OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    (OUT/'timing-report.json').write_bytes((ROOT/'local_data/cmtt-timing-audit-2026-12-03/report.json').read_bytes())
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
