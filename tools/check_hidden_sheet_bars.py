"""Preview/print parity and reversible blank-bar hiding without session writes."""
import json
from pathlib import Path
from urllib.parse import urljoin
import requests
import pymupdf
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/plan/architect/evidence/hide-wordless-bars-2026-12-03'
IDS=['1427f09f-c443-4e74-8d92-344ee8b7eecd','d310d2fe-6497-440e-a0fb-978172f09187']

def get(sid):
    r=requests.get('http://127.0.0.1:8769/api/sessions/'+sid,timeout=60);r.raise_for_status();return r.json()['project']

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    results=[];errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        for sid in IDS:
            before=get(sid);page=browser.new_page(viewport={'width':1600,'height':1000})
            page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://localhost:5174/scores/'+sid)
            page.frame_locator('iframe').locator('#audioLyricsText').wait_for()
            if sid==IDS[0]:
                frame=page.frame_locator('iframe');frame.locator('#mainTabTranscription').click()
                for width,height in [(1600,900),(1600,1000),(1600,1100),(1100,1000)]:
                    page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(150)
                    box=frame.locator('#scoreHideEmpty').bounding_box()
                    assert box and box['x']>=0 and box['x']+box['width']<=width
                    page.screenshot(path=str(OUT/f'hide-toggle-{width}x{height}.png'))
                page.set_viewport_size({'width':1600,'height':1000})
            src=page.locator('iframe').get_attribute('src');page.goto(urljoin(page.url,src))
            page.locator('#audioLyricsText').wait_for();page.locator('#mainTabTranscription').click();page.locator('#scoreSvg').wait_for()
            page.locator('body').evaluate('async()=>{await document.fonts.ready;await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame)}')
            assert page.locator('#scoreHideEmpty').get_attribute('aria-pressed')=='true'
            assert page.locator('.workspace-score-modes button').all_text_contents()==['View','Edit','Ẩn ô lời trống']
            hidden=page.locator('body').evaluate('()=>({ranges:window.__ss.state._scoreSystemRanges,notes:[...document.querySelectorAll("#scoreSvg .note[data-id]")].map(n=>n.dataset.id),bars:[...document.querySelectorAll("#scoreSvg .score-measure-number")].map(n=>n.textContent),pages:window.__ss.state._totalPages})')
            assert set(hidden['notes'])=={n['id'] for n in before['notes']}
            if sid==IDS[0]:
                first_sample=min(n['startSample'] for n in before['notes'])
                first_bar=next(i+1 for i,bar in enumerate(before['refinedOutput']['timeline']['bars']) if bar['startSample']<=first_sample<bar['endSample'])
                assert hidden['bars'][0]==str(first_bar)
                visible_chords=page.locator('#scoreSvg .chord-text').evaluate_all('(nodes)=>nodes.map(n=>Number(n.dataset.startSample))')
                assert len(visible_chords)<len(before['project']['chords'])
                assert all(sample>=before['refinedOutput']['timeline']['bars'][first_bar-1]['startSample'] for sample in visible_chords)
            # Compare exact SVG page layers; print clones the preview, removing IDs only.
            parity_js='''()=>{
              const clean=node=>{const copy=node.cloneNode(true),originalText=[...node.querySelectorAll('text')],copyText=[...copy.querySelectorAll('text')];for(let i=0;i<originalText.length;i++){const style=getComputedStyle(originalText[i]);for(const key of ['font-family','font-size','font-weight','font-style','letter-spacing'])copyText[i].style.setProperty(key,style.getPropertyValue(key),'important')}copy.querySelectorAll('.playhead,.playhead-bg').forEach(n=>n.remove());copy.querySelectorAll('[id]').forEach(n=>n.removeAttribute('id'));copy.removeAttribute('id');return copy.outerHTML};
              const original=[...document.querySelectorAll('#scoreSvg .score-page-content')].map(clean);
              window.dispatchEvent(new Event('beforeprint'));
              const preview=[...document.querySelectorAll('#scoreSvg .score-page-content')].map(clean);
              const printed=[...document.querySelectorAll('#printPages .score-page-content')].map(clean);
              const equal=JSON.stringify(original)===JSON.stringify(preview)&&JSON.stringify(preview)===JSON.stringify(printed);
              window.dispatchEvent(new Event('afterprint'));return {equal,pages:preview.length};
            }'''
            parity=page.locator('body').evaluate(parity_js)
            assert parity['equal'],parity
            text_style='(prefix)=>{const s=getComputedStyle(document.querySelector(prefix+" text.lyric"));return [s.fontSize,s.fontFamily,s.fontWeight,s.fill]}'
            preview_style=page.evaluate(text_style,'#scoreSvg')
            page.evaluate('()=>window.dispatchEvent(new Event("beforeprint"))');page.emulate_media(media='print')
            assert page.evaluate(text_style,'#printPages svg')==preview_style
            page.emulate_media(media=None);page.evaluate('()=>window.dispatchEvent(new Event("afterprint"))')
            page.screenshot(path=str(OUT/(sid+'-hidden-preview.png')))
            page.pdf(path=str(OUT/(sid+'-hidden.pdf')),format='A4',print_background=True)
            pdf=pymupdf.open(OUT/(sid+'-hidden.pdf'));assert len(pdf)==parity['pages']
            for i,pg in enumerate(pdf):pg.get_pixmap().save(OUT/f'{sid}-page-{i+1}.png')
            page.emulate_media(media='screen');page.evaluate('()=>window.dispatchEvent(new Event("afterprint"))')
            page.locator('#scoreHideEmpty').click()
            shown=page.locator('body').evaluate('()=>({ranges:window.__ss.state._scoreSystemRanges,bars:[...document.querySelectorAll("#scoreSvg .score-measure-number")].map(n=>n.textContent)})')
            assert shown['bars'][0]=='1'
            hidden_count=sum(r['end']-r['start'] for r in hidden['ranges']);shown_count=sum(r['end']-r['start'] for r in shown['ranges'])
            assert hidden_count<=shown_count
            if sid==IDS[0]:assert hidden_count<shown_count
            assert page.locator('body').evaluate(parity_js)['equal']
            page.locator('#scoreHideEmpty').click();page.reload();page.locator('#audioLyricsText').wait_for()
            page.locator('#mainTabTranscription').click();assert page.locator('#scoreHideEmpty').get_attribute('aria-pressed')=='true'
            if sid==IDS[0]:
                page.locator('#audio').evaluate('(a)=>{a.currentTime=6}');page.wait_for_timeout(100)
                assert page.locator('#scorePlayhead').evaluate('(n)=>getComputedStyle(n).display')=='none'
            assert get(sid)==before
            results.append({'sessionId':sid,'revision':before['revision'],'noteCountPreserved':len(set(hidden['notes'])),'engravedFragments':len(hidden['notes']),
                            'visibleBars':sum(r['end']-r['start'] for r in hidden['ranges']),
                            'allBars':sum(r['end']-r['start'] for r in shown['ranges']),
                            'previewEqualsPrintSvg':True,'pages':parity['pages'],'reversibleAndReloaded':True,'sessionWrites':0})
            page.close()
        browser.close()
    assert not errors,errors
    (OUT/'hidden-bars-verification.json').write_text(json.dumps({'sessions':results,'pageErrors':errors},ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(results,ensure_ascii=False))

if __name__=='__main__':main()
