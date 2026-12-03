"""Read-only browser/PDF verification of the applied CMTT chord candidates."""
import json
from pathlib import Path
from urllib.parse import urljoin
import requests
import pymupdf
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SID = '1427f09f-c443-4e74-8d92-344ee8b7eecd'
OUT = ROOT / 'docs/plan/architect/evidence/cmtt-chords-2026-12-03'
URL = 'http://127.0.0.1:8769/api/sessions/' + SID


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    before = requests.get(URL, timeout=30).json()['project']
    chords = before['project']['chords']
    assert chords and all(c['needs_review'] for c in chords)
    errors, writes = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width':1600, 'height':1000})
        page.on('pageerror', lambda e:errors.append(str(e)))
        def guard(route):
            if route.request.method not in {'GET','HEAD','OPTIONS'}:
                writes.append(route.request.url)
                route.abort()
            else:
                route.continue_()
        page.route('**/api/**', guard)
        page.goto('http://localhost:5174/scores/' + SID)
        frame = page.frame_locator('iframe')
        frame.locator('#audioLyricsText').wait_for()
        frame.locator('.chord-chip.needs-review').first.wait_for()
        page.frames[1].wait_for_function('()=>window.__ss && !window.__ss.state.sessionLoading && window.__ss.state.audioBuffer',timeout=60000)
        page.screenshot(path=str(OUT / 'piano-roll.png'))
        source = page.locator('iframe').get_attribute('src')
        page.goto(urljoin(page.url, source))
        page.locator('#audioLyricsText').wait_for()
        page.locator('#mainTabTranscription').click()
        page.evaluate('async()=>{await document.fonts.ready;await new Promise(requestAnimationFrame)}')
        symbols = page.locator('#scoreSvg .chord-text').all_text_contents()
        assert any(s.strip() for s in symbols)
        layout = page.evaluate('''()=>{
            const bpm=document.querySelector('#scoreMeta'),credits=document.querySelector('#songCredits'),
              b=bpm.getBoundingClientRect(),c=credits.getBoundingClientRect(),
              staff=document.querySelector('#scoreSvg .staffline').getBoundingClientRect();
            return {bpm:bpm.textContent,credits:credits.textContent,sameRow:Math.abs(b.bottom-c.bottom)<2,
                    gapToStaff:staff.top-c.bottom,previewChordCount:document.querySelectorAll('#scoreSvg .chord-text').length};
        }''')
        assert layout['bpm']=='♩=80' and layout['sameRow'],layout
        assert layout['credits']=='Nhạc và lời: ANHTUtran',layout
        page.screenshot(path=str(OUT / 'sheet-preview.png'))
        parity = page.evaluate('''()=>{
            const source=[...document.querySelectorAll('#scoreSvg .chord-text')].map(n=>[n.textContent,n.getAttribute('data-start-sample'),n.getAttribute('x'),n.getAttribute('y')]);
            window.dispatchEvent(new Event('beforeprint'));
            const printed=[...document.querySelectorAll('#printPages .chord-text')].map(n=>[n.textContent,n.getAttribute('data-start-sample'),n.getAttribute('x'),n.getAttribute('y')]);
            const out={equal:JSON.stringify(source)===JSON.stringify(printed),pages:document.querySelectorAll('#printPages .paper').length};
            window.dispatchEvent(new Event('afterprint'));return out;
        }''')
        assert parity['equal'],parity
        page.pdf(path=str(OUT / 'cmtt-chords.pdf'),format='A4',print_background=True)
        pdf=pymupdf.open(OUT / 'cmtt-chords.pdf')
        assert len(pdf)==parity['pages']
        content=''.join(p.get_text() for p in pdf)
        assert '=80' in content and 'Nhạc và lời: ANHTUtran' in content
        for i,p in enumerate(pdf):
            p.get_pixmap().save(OUT / f'page-{i+1}.png')
        assert not writes and not errors,(writes,errors)
        assert requests.get(URL,timeout=30).json()['project']==before
        browser.close()
    (OUT/'verification.json').write_text(json.dumps({'sessionId':SID,'revision':before['revision'],
        'chords':len(chords),'symbols':sorted({c['symbol'] for c in chords}),
        'layout':layout,'parity':parity,'browserWrites':writes,'pageErrors':errors},ensure_ascii=False,indent=2),encoding='utf-8')
    print('Verified',len(chords),'chords;',parity,layout,flush=True)


if __name__=='__main__':
    main()
