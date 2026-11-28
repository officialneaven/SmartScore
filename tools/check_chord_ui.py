"""Exercise the actual chord UI/API on an isolated server and disposable session."""
import json
import re
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from tools.check_composite_audio_flow import request, fixture_project, upload_fixture_audio

BASE='http://localhost:8768'
OUT=Path('local_data/qa/reference-2026-11-28');OUT.mkdir(parents=True,exist_ok=True)


def main():
    sid=request(BASE,'/api/sessions','POST',{'name':'Disposable chord UI'})['id']
    results=[];errors=[]
    try:
        fixture=fixture_project({});fixture['id']=sid;fixture['source']['sha256']=upload_fixture_audio(BASE,sid)
        request(BASE,f'/api/sessions/{sid}/project','PUT',fixture)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            page=browser.new_page(viewport={'width':1366,'height':900})
            page.on('pageerror',lambda error:errors.append(str(error)))
            def instrument(route):
                response=route.fetch();html=response.text()
                route.fulfill(response=response,body=html.replace('const state={','window.__qa={get state(){return state},get audio(){return audio},setAudioFlowZoom,focusAudioRollNote};const state={',1))
            page.route(re.compile(re.escape(BASE)+r'/(?:\?.*)?$'),instrument)
            page.goto(BASE+'/?embed=1#/sessions/'+sid)
            page.locator('.audio-roll-note').first.wait_for()
            page.wait_for_function('() => audio.readyState>=2')
            page.evaluate('audio.currentTime=.5;window.__qa.focusAudioRollNote("n1")')
            page.locator('#audioAddChord').click()
            dialog=page.locator('.chord-fill-dialog')
            assert dialog.locator('[name=start]').input_value()=='0.500'
            dialog.locator('[name=count]').fill('2')
            dialog.locator('[name=chord-0]').fill('C');dialog.locator('[name=chord-1]').fill('Am7')
            dialog.get_by_role('button',name='Điền hợp âm').click()
            dialog.wait_for(state='detached')
            page.wait_for_function('() => !window.__qa.state._barTagSaving')
            filled=request(BASE,f'/api/sessions/{sid}')['project']
            chords=filled['project']['chords'];assert len(chords)==2
            assert chords[0]['startSample']==4000 and chords[1]['symbol']=='Am7'
            assert chords[0]['endSample']==chords[1]['startSample']
            first=chords[0]['id'];second=chords[1]['id']
            page.screenshot(path=str(OUT/'chords-filled.png'))
            results.append('Fill C/Am7 from cursor at 0.5 s, not bar start')
            def chip(cid):return page.locator(f'[data-flow-chord-id="{cid}"]')
            def action(label,cid=first):
                chip(cid).click(button='right')
                assert page.locator('.chord-context-menu [role=menuitem]').count()==6
                page.get_by_role('menuitem',name=label,exact=True).click()
            def settle():page.wait_for_function('() => !window.__qa.state._barTagSaving');page.wait_for_timeout(100)
            action('Edit chords');page.locator('#editPopup input[data-key=symbol]').fill('Fmaj7');page.locator('#editPopup [data-act=ok]').click();settle()
            assert chip(first).inner_text()=='Fmaj7'
            for label in ('Add chord on left','Add chord on right'):
                action(label);page.locator('#editPopup input[data-key=symbol]').fill('Dm7');page.locator('#editPopup [data-act=ok]').click();settle()
            for label in ('Add blank on left','Add blank on right'):
                action(label);settle()
            assert page.locator('#audioChordEvents .blank-slot').count()==2
            action('Delete',second);settle()
            assert chip(second).count()==0
            page.keyboard.press('Control+z');page.wait_for_timeout(900)
            assert chip(second).count()==1
            results.append('All six context actions, blank slots and undo pass')
            page.evaluate('window.__qa.setAudioFlowZoom(72)')
            left=page.locator('#audioChordEvents button').first
            cid=left.get_attribute('data-flow-chord-id');before=request(BASE,f'/api/sessions/{sid}')['project']
            box=left.bounding_box();x=box['x']+20;y=box['y']+14
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+18,y,steps=5);page.mouse.up();settle()
            moved=request(BASE,f'/api/sessions/{sid}')['project']
            assert next(c for c in moved['project']['chords'] if c['id']==cid)['startSample']>next(c for c in before['project']['chords'] if c['id']==cid)['startSample']
            page.reload();page.locator('.bar-slot').first.wait_for()
            reloaded=request(BASE,f'/api/sessions/{sid}')['project']
            assert reloaded['project']['chords']==moved['project']['chords']
            for key in ('notes','source'):assert reloaded[key]==filled[key]
            results.append('Drag/reload retains IDs; notes and audio unchanged')
            page.evaluate('window.__qa.focusAudioRollNote("n1")')
            font_checks=[]
            for width,height in ((1920,1080),(1920,1200),(1600,1100),(1100,1000)):
                page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(250)
                small=page.evaluate('''() => [...document.querySelectorAll('body *')].filter(el=>el.getClientRects().length&&[...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())&&parseFloat(getComputedStyle(el).fontSize)<12).map(el=>({tag:el.tagName,id:el.id,size:getComputedStyle(el).fontSize,text:el.textContent.slice(0,40)})).slice(0,30)''')
                assert not small,small
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                font_checks.append({'width':width,'smallText':small})
                page.screenshot(path=str(OUT/f'chords-{width}x{height}.png'))
            page.locator('#mainTabTranscription').click();page.wait_for_timeout(300)
            assert 'Fmaj7' in page.locator('#scoreSvg').text_content()
            page.pdf(path=str(OUT/'score-chords.pdf'),prefer_css_page_size=True,print_background=True)
            assert not errors,errors
            browser.close()
        report={'results':results,'fonts':font_checks,'errors':errors,'realSessionWrites':0}
        (OUT/'chord-ui.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(json.dumps(report))
    finally:request(BASE,f'/api/sessions/{sid}','DELETE')

if __name__=='__main__':main()
