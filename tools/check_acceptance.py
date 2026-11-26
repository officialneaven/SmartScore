"""Exercise shipped UI against disposable FastAPI/SQLite and real vocal MP3."""
import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/acceptance'
OUT.mkdir(exist_ok=True)
session = json.loads((ROOT / 'tmp/acceptance-session.json').read_text())['id']
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport={'width':1600, 'height':1000})
    errors, commands = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
    page.on('response', lambda response: commands.append({'status':response.status,'body':response.request.post_data_json})
            if response.url.endswith('/commands') else None)
    page.goto(f'http://127.0.0.1:8876/#/sessions/{session}')
    for _ in range(300):
        if page.evaluate('Boolean(window.__ss?.state.audioBuffer && !window.__ss.state.sessionLoading)'): break
        time.sleep(.2)
    else: raise AssertionError(errors or 'Session did not load')
    page.wait_for_timeout(1200)
    print('loaded', errors, flush=True)
    assert not errors, errors
    def collisions():
        return page.evaluate('''() => ['audioNoteEvents','audioWordEvents'].map(id => {
          const boxes=[...document.getElementById(id).children].map(el=>el.getBoundingClientRect());
          let count=0; for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++){
            const a=boxes[i],b=boxes[j]; if(a.left<b.right-.1&&b.left<a.right-.1&&a.top<b.bottom-.1&&b.top<a.bottom-.1)count++;
          } return count;
        })''')
    assert collisions() == [0,0], collisions()
    note = page.locator('#audioNoteEvents button').first
    note_id = note.get_attribute('data-flow-note-id')
    before = page.evaluate('(id)=>window.__ss.project.notes.find(n=>n.id===id)', note_id)
    box = note.bounding_box()
    page.mouse.move(box['x']+box['width']/2,box['y']+13)
    page.mouse.down()
    page.mouse.move(box['x']+box['width']/2+12,box['y']+13,steps=8)
    page.mouse.up()
    page.wait_for_timeout(1700)
    changed = page.evaluate('(id)=>window.__ss.project.notes.find(n=>n.id===id)', note_id)
    assert changed['startSample'] != before['startSample'], (before,changed)
    assert commands and all(c['status']==200 for c in commands), commands
    page.locator('#mainTabTranscription').click()
    assert page.locator('#scoreSvg .note').count() > 0
    page.locator('#mainTabNotation').click()
    page.reload()
    for _ in range(300):
        if page.evaluate('Boolean(window.__ss?.state.audioBuffer && !window.__ss.state.sessionLoading)'): break
        time.sleep(.2)
    else: raise AssertionError(errors or 'Session did not load')
    reloaded = page.evaluate('(id)=>window.__ss.project.notes.find(n=>n.id===id)', note_id)
    assert reloaded['startSample']==changed['startSample'], (changed,reloaded)
    page.locator('#playBtn').click()
    page.wait_for_timeout(1400)
    played = float(page.locator('#seek').input_value())
    page.locator('#playBtn').click()
    assert played > .5, played
    page.locator('#seek').evaluate("el=>{el.value='19.5';el.dispatchEvent(new Event('input',{bubbles:true}));}")
    page.wait_for_timeout(200)
    playheads = page.locator('[data-audio-playhead]').evaluate_all('els=>els.map(el=>parseFloat(el.style.left))')
    assert max(playheads)-min(playheads)<1, playheads
    assert abs(playheads[0]-(86+19.5*48))<2, playheads
    page.screenshot(path=str(OUT/'notation.png'))
    page.locator('#audioZoomFit').click()
    assert collisions()==[0,0], collisions()
    page.locator('#mainTabTranscription').click()
    page.evaluate('document.fonts.ready')
    page.screenshot(path=str(OUT/'transcription.png'))
    page.pdf(path=str(OUT/'score.pdf'),prefer_css_page_size=True,print_background=True)
    result={'commandCount':len(commands),'commandStatuses':[c['status'] for c in commands],
            'noteId':note_id,'startBefore':before['startSample'],'startAfterReload':reloaded['startSample'],
            'playedSeconds':played,'seekPlayheads':playheads,'chipCollisions':[0,0],'errors':errors}
    (OUT/'result.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result), flush=True)
    assert not errors, errors
    browser.close()
