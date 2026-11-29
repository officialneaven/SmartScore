"""Isolated timing/flow/final browser regression; real sessions remain read-only."""
import io
import json
import math
import re
import struct
import sys
import urllib.request
import wave
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from tools.check_composite_audio_flow import request,fixture_project

BASE='http://localhost:8768'
OUT=Path('local_data/qa/flow-2026-11-29')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    sid=request(BASE,'/api/sessions','POST',{'name':'Disposable timing flow'})['id']
    errors=[];checks=[]
    try:
        stream=io.BytesIO()
        with wave.open(stream,'wb') as wav:
            wav.setparams((1,2,8000,0,'NONE','not compressed'))
            wav.writeframes(b''.join(struct.pack('<h',int(12000*math.sin(i*.2)) if 8000<=i<11200 else 0) for i in range(32000)))
        body=b'--qa\r\nContent-Disposition: form-data; name="file"; filename="attack.wav"\r\nContent-Type: audio/wav\r\n\r\n'+stream.getvalue()+b'\r\n--qa--\r\n'
        with urllib.request.urlopen(urllib.request.Request(BASE+f'/api/sessions/{sid}/inputs/audio',data=body,headers={'Content-Type':'multipart/form-data; boundary=qa'},method='POST')) as response:json.load(response)
        p=fixture_project({});p['id']=sid
        request(BASE,f'/api/sessions/{sid}/project','PUT',p)
        request(BASE,f'/api/sessions/{sid}/commands','POST',{'expectedRevision':1,'commandId':'fill','command':{'type':'fill_chord_pattern','payload':{'requestedSample':4000,'symbols':['C#m7','F#']}}})
        request(BASE,f'/api/sessions/{sid}/commands','POST',{'expectedRevision':2,'commandId':'intro','command':{'type':'set_bar_tag','payload':{'barIndex':1,'label':'Intro'}}})
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            page=browser.new_page(viewport={'width':1600,'height':1100});page.on('pageerror',lambda e:errors.append(str(e)))
            def instrument(route):
                response=route.fetch();route.fulfill(response=response,body=response.text().replace('const state={','window.__qa={get state(){return state},setAudioFlowZoom,focusAudioRollNote,pushCommand,saveProject,renderAudioFlow,updateAudioFlowSelection,updateAudioFlowPlayhead};const state={',1))
            page.route(re.compile(re.escape(BASE)+r'/(?:\?.*)?$'),instrument)
            page.goto(BASE+'/?embed=1#/sessions/'+sid)
            page.wait_for_function('()=>window.__qa?.state.audioBuffer && !window.__qa.state.sessionLoading')
            page.evaluate('window.__qa.setAudioFlowZoom(200)')
            bar=page.locator('.audio-bar-cell[data-bar-index="1"]')
            number=bar.locator('.audio-bar-number').bounding_box();tag=bar.locator('.audio-bar-tag').bounding_box();bounds=bar.bounding_box()
            assert abs(number['y']+number['height']/2-tag['y']-tag['height']/2)<1
            assert tag['y']>=bounds['y'] and tag['y']+tag['height']<=bounds['y']+bounds['height']
            checks.append('Bar 2 / Intro share one centered line without clipped tag')
            def settled():page.wait_for_function('()=>!window.__qa.state._barTagSaving && !window.__qa.state._autoSaveRunning')
            def drag_note(note_id,delta):
                page.evaluate('(id)=>window.__qa.focusAudioRollNote(id)',note_id)
                box=page.locator(f'#audioRollNotes [data-flow-note-id="{note_id}"]').bounding_box()
                x,y=box['x']+10,box['y']+12
                page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+delta,y,steps=8)
                if page.locator('#audioFlowing').get_attribute('aria-pressed')=='true':
                    assert page.locator('#audioRollNotes [data-flow-note-id="n4"]').evaluate('(el)=>el.style.transform')
                page.mouse.up();settled()
            assert page.locator('#audioFlowing').get_attribute('aria-pressed')=='true'
            drag_note('n1',20)
            notes=request(BASE,f'/api/sessions/{sid}')['project']['notes']
            assert [n['startSample'] for n in notes]==[8800,12000,16800,20800],notes
            page.locator('#audioFlowing').click();drag_note('n2',10)
            notes=request(BASE,f'/api/sessions/{sid}')['project']['notes']
            assert [n['startSample'] for n in notes]==[8800,12400,16800,20800],notes
            checks.append('note Flowing on/off: live preview, persisted follower movement')
            # Resize previews and commits the same 1/16 grid boundary.
            page.locator('#audioFlowing').click()
            page.evaluate("window.__qa.focusAudioRollNote('n2')")
            handle=page.locator('#audioRollNotes [data-flow-note-id="n2"] .audio-roll-resize').bounding_box()
            x,y=handle['x']+handle['width']/2,handle['y']+8
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+15,y,steps=8)
            preview=page.locator('#audioRollNotes [data-flow-note-id="n2"]').evaluate('(el)=>parseFloat(el.style.width)')
            page.mouse.up();settled()
            resized=request(BASE,f'/api/sessions/{sid}')['project']['notes'][1]
            assert resized['endSample']==16000 and abs(preview-(16000-12400)/8000*200)<1,(preview,resized)
            checks.append('resize preview and persisted end both snap to 1/16')
            page.locator('#audioFlowing').click()
            # All chord slots remain on one row, and blank moves the selected tail.
            second=page.locator('#audioChordEvents button').nth(1)
            second.click(button='right');page.get_by_role('menuitem',name='Add blank on left',exact=True).click();settled()
            chords=request(BASE,f'/api/sessions/{sid}')['project']['project']['chords']
            assert len(chords)==3 and chords[1]['isBlank'] and chords[2]['startSample']==36000,chords
            assert page.locator('#audioChordEvents button').evaluate_all('(els)=>new Set(els.map(el=>el.style.top)).size')==1
            checks.append('insert blank pushes tail one bar; all chords visible on one row')
            page.locator('#audioFlowing').click()
            box=page.locator('#audioChordEvents button').first.bounding_box()
            x,y=box['x']+15,box['y']+12
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+25,y,steps=6)
            assert page.locator('#audioChordEvents button').nth(2).evaluate('(el)=>el.style.transform')
            page.mouse.up();settled()
            moved=request(BASE,f'/api/sessions/{sid}')['project']['project']['chords']
            assert all(a['startSample']+1000==b['startSample'] for a,b in zip(chords,moved))
            page.locator('#audioFlowing').click()
            box=page.locator('#audioChordEvents button').first.bounding_box()
            x,y=box['x']+15,box['y']+12
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x-25,y,steps=6);page.mouse.up();settled()
            single=request(BASE,f'/api/sessions/{sid}')['project']['project']['chords']
            assert single[0]['startSample']==chords[0]['startSample'] and single[1]['startSample']==moved[1]['startSample']
            checks.append('chord Flowing on previews and moves all followers; off moves only selected')
            # Canvas coordinates stay audio-based after timeline expands from4s to6s.
            geometry=page.evaluate('''()=>{const c=document.querySelector('#audioFlowWave'),host=c.parentElement,ctx=c.getContext('2d'),scale=c.width/parseFloat(c.style.width),x=Math.round(1.15*200*scale),y=Math.round(c.height*.4),rgb=Array.from(ctx.getImageData(x,y,1,1).data);return {gutter:c.getBoundingClientRect().left-host.getBoundingClientRect().left,rgb}}''')
            assert abs(geometry['gutter']-86)<1 and geometry['rgb'][1]>80,geometry
            checks.append('waveform gutter86 and pulse at1.15s remain aligned after chord tail')
            page.evaluate("window.__qa.state.selectedId='n1';window.__qa.updateAudioFlowSelection()")
            page.locator('#audioSuggestOnset').click()
            assert 'Mốc vàng' in page.locator('#audioTimingHint').inner_text()
            assert abs(page.evaluate('window.__qa.state._timingFix.time')-1)<.03
            page.locator('#audioApplyTiming').click();settled()
            assert abs(request(BASE,f'/api/sessions/{sid}')['project']['notes'][0]['startSample']-8000)<240
            checks.append('energy onset suggestion is previewed then explicitly applied')
            page.evaluate("window.__qa.pushCommand('QA legacy overlap',()=>window.__qa.state.project.notes[0].endSample=13000)")
            page.wait_for_timeout(700);settled()
            page.evaluate('window.__qa.updateAudioFlowPlayhead(1.6)')
            assert page.locator('#audioRollNotes .playing').count()==2
            checks.append('overlapping legacy notes highlight both active intervals')
            page.on('dialog',lambda d:d.accept())
            page.locator('#audioFinalize').click();page.locator('#finalSaveIssue').wait_for(state='visible')
            assert 'chồng thời gian' in page.locator('#finalSaveIssue').inner_text()
            page.screenshot(path=str(OUT/'final-overlap.png'))
            page.get_by_role('button',name='Rút đuôi chồng lấn…',exact=True).click();settled()
            page.locator('#audioFinalize').click()
            page.locator('#saveStatus').filter(has_text='Đã lưu bản cuối').wait_for()
            checks.append('final failure persists with explanation; explicit trim then final succeeds')
            page.screenshot(path=str(OUT/'timing-flow.png'));page.reload()
            page.locator('.audio-roll-note').first.wait_for()
            assert request(BASE,f'/api/sessions/{sid}')['project']['finalization']['contentHash']
            browser.close()
    finally:request(BASE,f'/api/sessions/{sid}','DELETE')
    report={'checks':checks,'pageErrors':errors,'realSessionWrites':0}
    (OUT/'timing-flow.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    assert not errors,errors
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
