"""Inspect live editor GET-only across four PC ratios, including shared time geometry."""
import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT=Path('local_data/qa/flow-2026-11-29')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    results=[];errors=[];writes=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
        def readonly(route):
            if route.request.method not in ('GET','HEAD','OPTIONS'):writes.append(route.request.url);route.abort()
            else:route.continue_()
        page.route('**/api/**',readonly)
        def instrument(route):
            response=route.fetch();route.fulfill(response=response,body=response.text().replace('const state={','window.__qa={get state(){return state},setAudioFlowZoom,syncAudioFlowScroll,focusAudioRollNote,updateAudioFlowSelection};const state={',1))
        page.route(re.compile(r'http://localhost:5174/score-engine/\?.*'),instrument)
        page.goto('http://localhost:5174/scores/02b7bf72-eae1-4e69-9ec2-5f68c2c668c3')
        frame=page.frame_locator('iframe');frame.locator('.audio-roll-note').first.wait_for()
        inner=page.frames[1];inner.wait_for_function('()=>window.__qa?.state.audioBuffer')
        inner.evaluate('''()=>{const q=window.__qa;q.setAudioFlowZoom(144);const n=q.state.project.notes.find(n=>Math.abs(n.startSample/q.state.project.source.sampleRate-39.938)<.02);q.state.selectedId=n.id;q.focusAudioRollNote(n.id);q.updateAudioFlowSelection()}''')
        frame.locator('#audioSuggestOnset').click()
        for label,width,height in [('16-9',1920,1080),('16-10',1920,1200),('16-11',1600,1100),('11-10',1100,1000)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(400)
            metrics=inner.evaluate('''()=>{const bounds=el=>el.getBoundingClientRect(),wave=document.querySelector('#audioFlowWave'),host=wave.parentElement,buttons=[...document.querySelectorAll('.workspace-view-tabs button')].filter(el=>el.getClientRects().length);return {overflow:document.documentElement.scrollWidth>innerWidth,cutButtons:buttons.filter(el=>bounds(el).right>innerWidth||bounds(el).left<0).map(el=>el.id),gutter:bounds(wave).left-bounds(host).left,chordRows:[...new Set([...document.querySelectorAll('#audioChordEvents button')].map(el=>el.style.top))],small:[...document.querySelectorAll('#audioFlowPage *, .workspace-view-tabs *')].filter(el=>el.getClientRects().length&&[...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())&&parseFloat(getComputedStyle(el).fontSize)<12).map(el=>el.id||el.className),waveBottom:bounds(host).bottom,height:innerHeight}}''')
            assert not metrics['overflow'] and not metrics['cutButtons'] and not metrics['small'],metrics
            assert metrics['gutter']==86 and len(metrics['chordRows'])==1,metrics
            assert metrics['waveBottom']<=metrics['height'],metrics
            results.append({'ratio':label,**metrics})
            page.screenshot(path=str(OUT/f'editor-{label}.png'))
        observed=inner.evaluate('''()=>({revision:window.__qa.state.project.revision,selected:window.__qa.state.selectedId,fix:window.__qa.state._timingFix,overlapPairs:window.ScoreTimingUI.overlaps(window.__qa.state.project.notes).length})''')
        browser.close()
    report={'viewports':results,'observed':observed,'pageErrors':errors,'blockedRealWrites':writes}
    (OUT/'timing-pc.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    assert not errors and not writes,report
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
