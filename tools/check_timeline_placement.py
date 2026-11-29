"""Real pointer-drag placement checks on isolated QA sessions."""
import json
import re
import sys
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.check_reonset import request, BASE

OUT=Path('local_data/qa/placement')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    source_id=json.loads(Path('local_data/qa/reonset/report.json').read_text(encoding='utf-8'))['sessionId']
    detail=request('/api/sessions/'+source_id);p=detail['project']
    sid=request('/api/sessions','POST',json={'name':'QA linked placement'})['id']
    audio=requests.get(BASE+f'/api/sessions/{source_id}/inputs/audio/file',timeout=30);audio.raise_for_status()
    request(f'/api/sessions/{sid}/inputs/audio','POST',files={'file':('vocal.wav',audio.content,'audio/wav')})
    p.update(id=sid,sessionId=sid,revision=1)
    for k in ('refinedOutput','lastReOnset','finalization'):p.pop(k,None)
    p['analysis']={'manualBpm':120,'meter':'4/4'}
    p['project'].update(tempoMap=[{'startSample':0,'bpm':120}],
        chords=[{'id':'c','startSample':16000,'endSample':24000,'startBeat':2,'durationBeats':1,'symbol':'Am','isBlank':False,'arrangementVersion':1}],
        barTags=[{'id':'t','barIndex':0,'label':'Intro'}],structure_sections=[{'startSample':16000,'section':'Verse'}])
    p['lyricsDocument']['sections']=[{'id':'s1','name':'Verse','order':0,'barCount':1,'phraseIds':['p1'],'startSample':0,'endSample':32000,'startBar':0,'endBar':1}]
    request(f'/api/sessions/{sid}/project','PUT',json=p)
    errors=[];checks=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1920,'height':1080});page.on('pageerror',lambda e:errors.append(str(e)))
        def instrument(route):
            response=route.fetch();route.fulfill(response=response,body=response.text().replace('const state={','window.__qa={get state(){return state},setAudioFlowZoom,focusAudioRollNote,undo,saveProject,audioTimeAtScoreSample,scoreSampleAtAudioTime};const state={',1))
        page.route(re.compile(r'http://localhost:5175/score-engine/\?.*'),instrument)
        page.goto(f'http://localhost:5175/scores/{sid}');frame=page.frame_locator('iframe')
        frame.locator('#audioRollNotes .audio-roll-note').first.wait_for();actual=page.frames[1]
        actual.wait_for_function('()=>window.__qa.state.audioBuffer&&!window.__qa.state.sessionLoading')
        actual.evaluate('window.__qa.setAudioFlowZoom(150)')
        positions="""()=>({note:parseFloat(document.querySelector('#audioRollNotes [data-flow-note-id="n1"]').style.left),chord:parseFloat(document.querySelector('[data-flow-chord-id="c"]').style.left),bar:parseFloat(document.querySelector('[data-bar-index="1"]').style.left),audioTime:window.__qa.audioTimeAtScoreSample(window.__qa.state.project.notes[0].startSample)})"""
        before=actual.evaluate(positions)
        wave=frame.locator('#audioFlowWave');wave.click(button='right',position={'x':180,'y':40})
        frame.get_by_role('menuitem',name='Dịch cả bài · snap bar',exact=True).click()
        box=wave.bounding_box();page.mouse.move(box['x']+180,box['y']+40);page.mouse.down();page.mouse.move(box['x']+480,box['y']+40,steps=15);page.mouse.up()
        actual.wait_for_function('()=>window.__qa.state.project.timelineShiftSamples===32000&&!window.__qa.state._barTagSaving')
        after=actual.evaluate(positions)
        assert abs(after['note']-before['note']-300)<1,(before,after)
        assert abs(after['chord']-before['chord']-300)<1
        assert after['bar']==before['bar']
        assert after['audioTime']==before['audioTime']
        saved=request(f'/api/sessions/{sid}')['project']
        assert saved['source']['sha256']==p['source']['sha256']
        assert saved['project']['structure_sections'][0]['startSample']==48000
        assert saved['project']['barTags'][0]['barIndex']==1
        assert saved['lyricsDocument']['sections'][0]['placementStartSample']==32000
        assert actual.evaluate('window.__qa.state.project.lyricsDocument.sections[0].startSample')==32000
        checks.append('pointer drag shifts waveform/notes/chords/parts together; bar grid and audio seek unchanged')
        frame.locator('#wavePlacementMode').click()
        # Shift-click at audio 1.1s in its new timeline position aligns marker to n1.
        wave.click(position={'x':465,'y':40},modifiers=['Shift'])
        marker=actual.evaluate("parseFloat(document.querySelector('#audioRollContent .timing-fix-line').style.left)")
        assert abs(marker-after['note'])<1,(marker,after)
        for label,width,height in [('16-9',1920,1080),('16-10',1920,1200),('16-11',1760,1210),('11-10',1320,1200)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(100)
            page.screenshot(path=str(OUT/f'placement-{label}.png'))
        checks.append('audio-time yellow marker remains aligned after placement; screenshots 4 PC ratios')
        # Cancel a new drag before commit.
        wave.click(button='right',position={'x':350,'y':40});frame.get_by_role('menuitem',name='Dịch cả bài · snap phách',exact=True).click()
        box=wave.bounding_box();page.mouse.move(box['x']+350,box['y']+40);page.mouse.down();page.mouse.move(box['x']+430,box['y']+40,steps=8);page.keyboard.press('Escape');page.mouse.up()
        assert request(f'/api/sessions/{sid}')['project']['timelineShiftSamples']==32000
        checks.append('Escape cancels linked drag without saving')
        # Enter a bar explicitly through the actual inline editor.
        wave.click(button='right',position={'x':350,'y':40});frame.get_by_role('menuitem',name='Đặt audio bắt đầu tại bar…',exact=True).click()
        frame.locator('#editPopup input[data-key="bar"]').fill('3');frame.locator('#editPopup input[data-key="bar"]').press('Enter')
        actual.wait_for_function('()=>window.__qa.state.project.timelineShiftSamples===64000&&!window.__qa.state._barTagSaving')
        checks.append('explicit start bar input commits bar 3')
        page.reload();frame=page.frame_locator('iframe');frame.locator('#audioRollNotes .audio-roll-note').first.wait_for();actual=page.frames[1]
        assert actual.evaluate('window.__qa.state.project.timelineShiftSamples')==64000
        wave=frame.locator('#audioFlowWave');wave.click(button='right',position={'x':200,'y':40});frame.get_by_role('menuitem',name='Đưa cả bài về vị trí gốc',exact=True).click()
        actual.wait_for_function('()=>window.__qa.state.project.timelineShiftSamples===0&&!window.__qa.state._barTagSaving')
        assert request(f'/api/sessions/{sid}')['project']['notes']==p['notes']
        actual.evaluate('window.__qa.undo()');actual.evaluate('window.__qa.saveProject()')
        assert request(f'/api/sessions/{sid}')['project']['timelineShiftSamples']==64000
        checks.append('reload/reset/Undo preserve placement and canonical note identity')
        assert not errors,errors;browser.close()
    report={'checks':checks,'pageErrors':errors,'sessionId':sid,'realSessionWrites':0}
    (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
