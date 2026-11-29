"""Browser/audio graph validation on a disposable session on QA port8768 only."""
import array
import hashlib
import io
import json
import math
import re
import sys
import wave
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.check_reonset import request

OUT=Path('local_data/qa/midi-monitor-mix')
PROTECTED='02b7bf72-eae1-4e69-9ec2-5f68c2c668c3'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    original=requests.get(f'http://127.0.0.1:8769/api/sessions/{PROTECTED}',timeout=30).json()['project']
    source=json.loads(Path('local_data/qa/reonset/report.json').read_text(encoding='utf-8'))['sessionId']
    p=request('/api/sessions/'+source)['project']
    sid=request('/api/sessions','POST',json={'name':'QA parallel MIDI monitor'})['id']
    raw=io.BytesIO()
    with wave.open(raw,'wb') as stream:
        stream.setparams((1,2,16000,0,'NONE','not compressed'))
        stream.writeframes(array.array('h',(int(3000*math.sin(2*math.pi*220*i/16000)) for i in range(320000))).tobytes())
    data=raw.getvalue();request(f'/api/sessions/{sid}/inputs/audio','POST',files={'file':('monitor.wav',data,'audio/wav')})
    p.update(id=sid,sessionId=sid,revision=1,timelineShiftSamples=32000,scoreAudioOffsetSamples=0)
    for key in ('refinedOutput','lastReOnset','finalization'):p.pop(key,None)
    p['source'].update(duration=20,sampleRate=16000,sha256=hashlib.sha256(data).hexdigest())
    p['notes']=[{'id':'n1','midi':69,'startSample':48000,'endSample':128000},{'id':'n2','midi':71,'startSample':160000,'endSample':224000}]
    p['project']['chords']=[{'id':cid,'symbol':symbol,'isBlank':blank,'startSample':int((start+2)*16000),'endSample':int((end+2)*16000),'startBeat':(start+2)*2,'durationBeats':(end-start)*2,'arrangementVersion':1} for cid,symbol,blank,start,end in [('c1','C#m7',False,1,7),('b','',True,7,8),('c2','D#m7',False,8,13)]]
    p['analysis']={'manualBpm':120,'meter':'4/4'};p['project']['tempoMap']=[{'startSample':0,'bpm':120}]
    request(f'/api/sessions/{sid}/project','PUT',json=p)
    baseline=request(f'/api/sessions/{sid}')['project']
    errors=[];checks=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1920,'height':1080});page.on('pageerror',lambda e:errors.append(str(e)))
        def instrument(route):
            response=route.fetch();route.fulfill(response=response,body=response.text().replace('const state={','window.__qa={get state(){return state},get monitor(){return playbackMonitor},get audio(){return audio},renderAll};const state={',1))
        page.route(re.compile(r'http://localhost:5175/score-engine/\?.*'),instrument)
        page.goto(f'http://localhost:5175/scores/{sid}');frame=page.frame_locator('iframe')
        frame.locator('#midiMonitorButton').wait_for();actual=page.frames[1]
        actual.wait_for_function('()=>window.__qa.state.audioBuffer&&!window.__qa.state.sessionLoading')
        # Rendering reconciles the imported fixture's lyric links before audition.
        loaded_music=actual.evaluate('JSON.parse(JSON.stringify(__qa.state.project.lyricsDocument))')
        frame.locator('#midiMonitorButton').click();frame.locator('#monitor-notes').check();frame.locator('#monitor-chords').check()
        for label,width,height in [('16-9',1920,1080),('16-10',1920,1200),('16-11',1760,1210),('11-10',1320,1200),('laptop',1366,768)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(150)
            if not frame.locator('#midiMonitorPanel').is_visible():frame.locator('#midiMonitorButton').click()
            box=frame.locator('#midiMonitorPanel').bounding_box();assert box['x']>=0 and box['x']+box['width']<=width and box['y']+box['height']<=height
            assert actual.evaluate("parseFloat(getComputedStyle(document.querySelector('#midiMonitorPanel small')).fontSize)")>=12
            layout=actual.evaluate("""()=>{const nodes=['audioFlowMeta','saveStatus','editorSelectionSummary'].map(id=>document.getElementById(id));return{ys:nodes.map(n=>n.getBoundingClientRect().y),overflow:document.documentElement.scrollWidth>innerWidth}}""")
            assert max(layout['ys'])-min(layout['ys'])<5,layout
            assert not layout['overflow'],layout
            page.screenshot(path=str(OUT/f'monitor-{label}.png'))
        checks.append('three independent layers in one accessible panel; fits four PC ratios')
        frame.locator('#midiMonitorSpeed').select_option('0.5')
        frame.get_by_role('button',name='Đóng nghe đối chiếu',exact=True).click()
        actual.evaluate('window.__qa.audio.currentTime=2')
        frame.locator('#audioFlowWave').focus();page.keyboard.press('Space')
        actual.wait_for_function('()=>window.__qa.monitor.voices.size===5')
        snapshot=actual.evaluate("()=>({time:__qa.audio.currentTime,muted:__qa.audio.muted,rate:__qa.audio.playbackRate,voices:[...__qa.monitor.voices].map(v=>({kind:v.kind,midi:v.midi,duration:v.end-v.start})),events:__qa.monitor.events})")
        assert not snapshot['muted'] and snapshot['rate']==.5
        assert sorted(v['midi'] for v in snapshot['voices'])==[49,52,56,59,69]
        assert snapshot['events'][0]['start']==1 and snapshot['events'][0]['end']==6
        assert 7.6<next(v['duration'] for v in snapshot['voices'] if v['kind']=='notes')<=8.1
        actual.evaluate('window.__voicesBeforeMix=[...__qa.monitor.voices]')
        frame.locator('#midiMonitorButton').click()
        for layer,level in [('source','80'),('notes','40'),('chords','20')]:
            frame.locator('#monitor-level-'+layer).select_option(level)
        actual.wait_for_function("()=>document.querySelector('#saveStatus').dataset.state==='saved'")
        assert actual.evaluate('window.__voicesBeforeMix.every(v=>__qa.monitor.voices.has(v))')
        assert actual.evaluate('__qa.audio.volume')==.8
        frame.get_by_role('button',name='Đóng nghe đối chiếu',exact=True).click()
        checks.append('three volume controls persist without reattacking the sustained voices on autosave ACK')
        checks.append('Space plays original audio plus melody and four chord tones at half speed; shifted bar2 maps to source seconds')
        frame.locator('#midiMonitorButton').click();frame.locator('#monitor-source').uncheck()
        actual.wait_for_function('()=>__qa.audio.muted&&__qa.monitor.voices.size===5')
        frame.locator('#monitor-chords').uncheck();actual.wait_for_function('()=>__qa.monitor.voices.size===1')
        frame.locator('#monitor-chords').check();frame.locator('#monitor-source').check()
        frame.get_by_role('button',name='Đóng nghe đối chiếu',exact=True).click()
        actual.evaluate('__qa.audio.currentTime=9');actual.wait_for_function('()=>[...__qa.monitor.voices].some(v=>v.midi===71)')
        assert actual.evaluate('[...__qa.monitor.voices].some(v=>v.midi===69)') is False
        actual.evaluate('__qa.audio.currentTime=7.4');actual.wait_for_function('()=>!__qa.audio.seeking&&__qa.monitor.voices.size===0')
        checks.append('live layer toggles and seek replace old voices; blank chord and melody gap stay silent')
        actual.evaluate("__qa.state.selectedId='n1';__qa.state.loopNote=true;__qa.audio.currentTime=6.04")
        actual.wait_for_function('()=>__qa.audio.currentTime<2&&__qa.monitor.voices.size===5')
        actual.evaluate('__qa.state.loopNote=false')
        checks.append('existing note loop returns all MIDI voices to the same source audio position')
        actual.evaluate('__qa.audio.currentTime=2');actual.wait_for_function('()=>__qa.monitor.voices.size===5')
        actual.evaluate("__qa.state.project.notes[0].midi=72;__qa.renderAll()")
        actual.wait_for_function('()=>[...__qa.monitor.voices].some(v=>v.midi===72)')
        frame.locator('#audioFlowWave').focus();page.keyboard.press('Space')
        actual.wait_for_function('()=>__qa.audio.paused&&__qa.monitor.voices.size===0')
        checks.append('live canonical edit refreshes synth; Space stops all voices without stuck notes')
        actual.evaluate("__qa.state.project.notes[0].midi=69;__qa.renderAll()")
        actual.evaluate('__qa.audio.currentTime=19.9;__qa.audio.playbackRate=1.5')
        page.keyboard.press('Space');actual.wait_for_function('()=>__qa.audio.ended&&__qa.monitor.voices.size===0')
        checks.append('source end clears all voices')
        # Render the actual voice generator, proving nonzero PCM / release rather than only checking UI state.
        signal=actual.evaluate("""async()=>{const ctx=new OfflineAudioContext(1,48000,48000),m=new window.ScoreMidiMonitor.Monitor({audio:document.createElement('audio'),project:()=>null,toAudio:s=>s,chords:()=>[],context:()=>ctx});m.ac=ctx;m.voice('notes',69,.1,.3,1);m.voice('chords',49,.1,.3,4);const buffer=await ctx.startRendering(),data=buffer.getChannelData(0);let power=0,tail=0;for(let i=6000;i<18000;i++)power+=data[i]*data[i];for(let i=21000;i<data.length;i++)tail=Math.max(tail,Math.abs(data[i]));return{rms:Math.sqrt(power/12000),tail}}""")
        assert signal['rms']>.01 and signal['tail']<.00001,signal
        checks.append('Web Audio renders nonzero melody/chord PCM and exact silent tail after note-off')
        frame.locator('#midiMonitorButton').click();page.keyboard.press('Escape');assert not frame.locator('#midiMonitorPanel').is_visible()
        page.reload();frame.locator('#midiMonitorButton').wait_for();actual=page.frames[1]
        actual.wait_for_function('()=>window.__qa.state.audioBuffer&&!window.__qa.state.sessionLoading')
        restored=actual.evaluate('__qa.monitor.settings()')
        assert restored['levels']=={'source':80,'notes':40,'chords':20},restored
        checks.append('session reload restores all three gain levels')
        assert not errors,errors
        browser.close()
    saved=request(f'/api/sessions/{sid}')['project']
    for key in ('notes','source','project'):
        assert saved[key]==baseline[key],key
    assert saved['lyricsDocument']==loaded_music
    assert saved['auditionSettings']['levels']=={'source':80,'notes':40,'chords':20}
    assert requests.get(f'http://127.0.0.1:8769/api/sessions/{PROTECTED}',timeout=30).json()['project']==original
    checks.append('audition settings save without altering score/source/lyrics; protected real session unchanged')
    report={'checks':checks,'pageErrors':errors,'sessionId':sid,'signal':signal,'realSessionWrites':0}
    (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
