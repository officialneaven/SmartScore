"""Inspector persistence and ACK behavior on disposable sessions."""
import json
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from tools.check_composite_audio_flow import request,fixture_project,upload_fixture_audio
BASE='http://localhost:8768'
OUT=Path('local_data/qa/flow-2026-11-29')

def main():
    sid=request(BASE,'/api/sessions','POST',{'name':'Disposable Inspector'})['id']
    errors=[];checks=[]
    try:
        p=fixture_project({});p['id']=sid;p['source']['sha256']=upload_fixture_audio(BASE,sid)
        for n in p['notes']:n['midi']=59
        request(BASE,f'/api/sessions/{sid}/project','PUT',p)
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel='msedge',headless=True)
            page=b.new_page(viewport={'width':1600,'height':1100});page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(BASE+'/?embed=1#/sessions/'+sid)
            note=page.locator('#audioRollNotes [data-flow-note-id="n1"]');note.wait_for();note.dblclick()
            panel=page.locator('#noteContext');panel.wait_for(state='visible')
            assert panel.locator('[data-midi="59"]').get_attribute('aria-pressed')=='true'
            assert 'current' in panel.locator('[data-midi="59"]').get_attribute('class')
            panel.locator('[data-midi="58"]').click();assert panel.is_visible()
            page.mouse.click(5,5);assert panel.is_visible()
            assert panel.locator('[data-midi="58"]').get_attribute('aria-pressed')=='true'
            checks.append('B3 current key highlighted; candidate B-flat3 and outside clicks keep panel open')
            pattern=re.compile(re.escape(BASE)+rf'/api/sessions/{sid}/commands$')
            def fail(route):route.fulfill(status=422,json={'detail':'QA: pitch save rejected'})
            page.route(pattern,fail)
            panel.locator('#confirmPitch').click();panel.locator('#ctxError').filter(has_text='QA: pitch save rejected').wait_for()
            assert panel.is_visible() and panel.locator('[data-midi="58"]').get_attribute('aria-pressed')=='true'
            page.unroute(pattern,fail);panel.locator('#confirmPitch').click();panel.wait_for(state='hidden')
            assert request(BASE,f'/api/sessions/{sid}')['project']['notes'][0]['midi']==58
            checks.append('422 preserves candidate; successful ACK persists pitch then closes')
            note.dblclick();panel.wait_for(state='visible')
            assert panel.locator('#ctxScoreSize').count()==0
            panel.locator('#octUp').click();panel.locator('[data-midi="60"]').click()
            assert panel.is_visible() and panel.locator('[data-midi="60"]').get_attribute('aria-pressed')=='true'
            panel.locator('#ctxDiscard').click();panel.locator('#octDown').click()
            assert panel.locator('[data-midi="58"]').get_attribute('aria-pressed')=='true'
            checks.append('C4 preview across octave changes; discard restores current pitch')
            panel.locator('#ctxLoop').click();assert panel.locator('#ctxLoop').get_attribute('aria-pressed')=='true'
            panel.locator('#ctxLoop').click();assert panel.locator('#ctxLoop').get_attribute('aria-pressed')=='false'
            panel.locator('#ctxDelete').click();assert panel.is_visible()
            assert 'Nốt đã xóa' in panel.locator('#candidateText').inner_text()
            panel.locator('#ctxUndo').click();assert panel.locator('[data-midi="58"]').get_attribute('aria-pressed')=='true'
            panel.locator('#ctxSplit').click();assert panel.is_visible()
            assert page.locator('#audioRollNotes .audio-roll-note').count()==5
            checks.append('loop toggles; delete/undo/split keep Inspector open; layout control moved out')
            page.wait_for_timeout(900)
            for label,width,height in [('16-9',1920,1080),('16-10',1920,1200),('16-11',1600,1100),('11-10',1100,1000)]:
                panel.locator('#ctxClose').click();page.set_viewport_size({'width':width,'height':height})
                note.dblclick();panel.wait_for(state='visible');box=panel.bounding_box()
                assert box['x']>=0 and box['y']>=0 and box['x']+box['width']<=width and box['y']+box['height']<=height,box
            page.screenshot(path=str(OUT/'inspector-11-10.png'))
            page.keyboard.press('Escape');panel.wait_for(state='hidden')
            checks.append('four PC viewport bounds; Close and Escape explicitly dismiss')
            b.close()
    finally:request(BASE,f'/api/sessions/{sid}','DELETE')
    report={'checks':checks,'pageErrors':errors,'realSessionWrites':0};OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'inspector.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    assert not errors,errors
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
