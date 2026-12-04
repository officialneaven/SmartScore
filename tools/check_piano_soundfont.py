"""Real Edge AudioWorklet/PCM checks; fixture playback and read-only session UI."""
import base64
import io
import json
import re
import wave
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/plan/architect/evidence/piano-soundfont-2026-12-04'
API='http://127.0.0.1:8769'
SID='1427f09f-c443-4e74-8d92-344ee8b7eecd'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    report={'checks':[],'pcm':{},'errors':[],'realSessionWrites':0}
    before=requests.get(API+'/api/sessions/'+SID,timeout=30).json()['project']
    raw=io.BytesIO()
    with wave.open(raw,'wb') as w:
        w.setparams((1,2,8000,0,'NONE','not compressed'));w.writeframes(b'\0\0'*8000*12)
    silent='data:audio/wav;base64,'+base64.b64encode(raw.getvalue()).decode()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True,args=['--autoplay-policy=no-user-gesture-required'])
        page=browser.new_page(viewport={'width':1600,'height':1000})
        page.on('pageerror',lambda e:report['errors'].append(str(e)))
        page.route('**/piano-qa',lambda r:r.fulfill(content_type='text/html',body='''<link rel="stylesheet" href="/static/assets/css/reference-layout.css"><audio id="audio"></audio><div id="tools"></div><script src="/static/assets/js/piano-engine.js"></script><script src="/static/assets/js/midi-monitor.js"></script>'''))
        page.goto(API+'/piano-qa')
        report['bank']=page.evaluate('''async source=>{
          window.ac=new AudioContext();window.audio=document.querySelector('audio');audio.src=source;
          window.project={id:'piano-fixture',revision:1,source:{sampleRate:1000},notes:[{id:'n',midi:69,startSample:1000,endSample:9000}],project:{chords:[{id:'c',symbol:'Cmaj7',startSample:1000,endSample:9000}]}};
          window.monitor=new ScoreMidiMonitor.Monitor({audio,project:()=>project,toAudio:s=>s/1000,chords:p=>p.project.chords,context:()=>ac,onError:error=>{window.lastError=error.message}});
          ScoreMidiMonitor.mount(monitor,document.querySelector('#tools'),{onChange:s=>window.savedSettings=s});
          window.engine=monitor.piano;await engine.ensure();window.analysers={};
          for(const kind of ['notes','chords','preview']){const an=ac.createAnalyser();an.fftSize=8192;engine.buses[kind].connect(an);analysers[kind]=an}
          window.measure=kind=>{const an=analysers[kind],samples=new Float32Array(an.fftSize),bins=new Float32Array(an.frequencyBinCount);an.getFloatTimeDomainData(samples);an.getFloatFrequencyData(bins);let peak=0,sum=0,best=-Infinity,hz=0;for(const v of samples){peak=Math.max(peak,Math.abs(v));sum+=v*v}for(let i=1;i<bins.length;i++)if(i*ac.sampleRate/an.fftSize>300&&i*ac.sampleRate/an.fftSize<600&&bins[i]>best){best=bins[i];hz=i*ac.sampleRate/an.fftSize}return {peak,rms:Math.sqrt(sum/samples.length),hz}};
          return engine.reference;
        }''',silent)
        latency=page.evaluate('''async()=>{
          const code=`class AttackProbe extends AudioWorkletProcessor {process(inputs){const a=inputs[0]?.[0];if(!this.sent&&a)for(let i=0;i<a.length;i++)if(Math.abs(a[i])>1e-5){this.sent=true;this.port.postMessage(currentTime+i/sampleRate);break}return true}}registerProcessor('attack-probe',AttackProbe)`;
          const url=URL.createObjectURL(new Blob([code],{type:'text/javascript'}));await ac.audioWorklet.addModule(url);URL.revokeObjectURL(url);
          const probe=new AudioWorkletNode(ac,'attack-probe'),mute=ac.createGain();mute.gain.value=0;engine.buses.notes.connect(probe);probe.connect(mute).connect(ac.destination);engine.setLevel('notes',1);
          const start=ac.currentTime+.2;const onset=await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(new Error('No SF2 attack')),3000);probe.port.onmessage=e=>{clearTimeout(timeout);resolve(e.data)};engine.note('notes',69,start,.3)});
          engine.stop();engine.buses.notes.disconnect(probe);probe.disconnect();mute.disconnect();return {scheduled:start,onset,delayMs:(onset-start)*1000};
        }''')
        assert 0<=latency['delayMs']<25,latency
        report['pcm']['attack']=latency
        report['checks'].append('Scheduled SF2 attack measured in the worklet, under 25 ms after note-on')
        page.evaluate("()=>{engine.setLevel('notes',1);engine.note('notes',69,ac.currentTime+.05,3)}")
        page.wait_for_timeout(350);full=page.evaluate("measure('notes')")
        assert full['peak']>.001 and abs(full['hz']-440)<12,full
        page.evaluate("()=>{engine.setLevel('notes',.2)}");page.wait_for_timeout(250)
        quiet=page.evaluate("measure('notes')");assert 0<quiet['rms']<full['rms']*.5,(full,quiet)
        report['pcm'].update(full=full,level20=quiet)
        report['checks'].append('Real SF2 A4 PCM around 440 Hz; gain 100→20 reduces sustained signal')
        # Stop must delete future events too, including the previous note-off.
        page.evaluate("()=>{engine.note('notes',69,ac.currentTime+.25,1);engine.stop(['notes'])}")
        page.wait_for_timeout(500);stopped=page.evaluate("measure('notes')");assert stopped['peak']==0,stopped
        page.evaluate("()=>{engine.setLevel('notes',1);engine.note('notes',69,ac.currentTime+.02,.2);engine.note('notes',69,ac.currentTime+.10,1)}")
        page.wait_for_timeout(500);repeated=page.evaluate("measure('notes')");assert repeated['peak']>.001,repeated
        report['checks'].append('Stop removes future note-ons; old note-off does not cut a repeated pitch')
        # Independent layers, source clock, pause/seek/rate/mute cleanup.
        page.evaluate("async()=>{engine.stop();monitor.setLayer('notes',true);monitor.setLayer('chords',true);audio.currentTime=2;await audio.play()}")
        page.wait_for_timeout(400)
        mixed=page.evaluate("()=>({notes:measure('notes'),chords:measure('chords'),voices:monitor.voices.size})")
        assert mixed['notes']['peak']>.001 and mixed['chords']['peak']>.001 and mixed['voices']==5,mixed
        page.evaluate("()=>{monitor.setLayer('chords',false)}");page.wait_for_timeout(230)
        assert page.evaluate("measure('chords').peak")==0
        assert page.evaluate("measure('notes').peak")>0
        page.evaluate("()=>{audio.pause()}");page.wait_for_timeout(230)
        assert page.evaluate("measure('notes').peak")==0
        page.evaluate("async()=>{audio.currentTime=4;audio.playbackRate=.5;await audio.play()}");page.wait_for_timeout(350)
        resumed=page.evaluate("()=>({pcm:measure('notes'),duration:[...monitor.voices][0].end-[...monitor.voices][0].start})")
        assert abs(resumed['pcm']['hz']-440)<12 and resumed['duration']>9,resumed
        page.evaluate("()=>{audio.currentTime=.1}");page.wait_for_timeout(230)
        assert page.evaluate("measure('notes').peak")==0
        page.evaluate("()=>{audio.pause()}")
        report['pcm'].update(mixed=mixed,resumed=resumed)
        report['checks'].append('Parallel note/chord PCM, layer mute, pause, backward seek and half speed preserve pitch and silence tails')
        # The same engine's preview lane is independent of the MIDI monitor layers.
        page.evaluate("async()=>{await ac.suspend();await engine.audition([60,64,67],.7)}");page.wait_for_timeout(220)
        assert page.evaluate("measure('preview').peak")>.001
        page.evaluate("()=>{engine.stop()}");page.wait_for_timeout(230)
        assert page.evaluate("measure('preview').peak")==0
        report['checks'].append('Chord/Inspector preview resumes a suspended context, produces SF2 PCM and all-stop clears its release')
        ref=report['bank']
        error=page.evaluate("async()=>{try{await engine.choose({id:'f'.repeat(64),name:'Missing piano'})}catch(e){return {message:e.message,state:engine.state}}}")
        assert error['state']=='error' and 'SF2' in error['message'],error
        page.evaluate('async ref=>{await engine.choose(ref)}',ref)
        assert page.evaluate('engine.reference')==ref
        report['checks'].append('Missing bank fails visibly without oscillator fallback; relink by hash/preset restores readiness')
        # Test a digest-valid but structurally invalid bank in the browser parser.
        bad=b'RIFF\x04\0\0\0sfbk';import hashlib
        digest=hashlib.sha256(bad).hexdigest()
        page.route('**/api/piano/banks',lambda r:r.fulfill(json={'banks':[{'id':digest,'name':'Broken bank','size':len(bad)}]}))
        page.route('**/api/piano/banks/'+digest,lambda r:r.fulfill(body=bad,content_type='application/octet-stream'))
        broken=page.evaluate('async id=>{try{await engine.choose({id,name:"Broken bank"})}catch(e){return engine.state}}',digest)
        assert broken=='error',broken
        report['checks'].append('Corrupt SF2 produces an explicit processor-load error')
        page.close()

        # Production UI, protected by a mutation guard. Only the preference-save callback
        # after loading the bank is replaced; real notes and source remain read-only.
        page=browser.new_page(viewport={'width':1600,'height':1000});page.on('pageerror',lambda e:report['errors'].append(str(e)))
        page.on('console',lambda m:report['errors'].append(m.text) if m.type=='error' else None)
        def guard(route):
            if route.request.method not in ('GET','HEAD','OPTIONS'):
                report['realSessionWrites']+=1;route.abort();return
            route.continue_()
        page.route('**/api/sessions/**',guard)
        def instrument(route):
            response=route.fetch();route.fulfill(response=response,body=response.text().replace('const state={','Object.defineProperty(window,"__qaMonitor",{get:()=>playbackMonitor});window.__qaAudition={together:auditionTogether,tone:playTone,chord:auditionChord};const state={',1))
        page.route(re.compile(r'http://localhost:5174/score-engine/\?.*'),instrument)
        page.goto('http://localhost:5174/scores/'+SID)
        frame=page.frame_locator('iframe');frame.locator('#midiMonitorButton').wait_for()
        actual=next(f for f in page.frames if '/score-engine/' in f.url)
        actual.wait_for_function('()=>window.__ss?.project && !window.__ss.state.sessionLoading')
        actual.evaluate('()=>{__qaMonitor.piano.onReady=()=>__qaMonitor.applyLevels()}')
        frame.locator('#midiMonitorButton').click();frame.locator('#monitor-retry').click()
        actual.wait_for_function('()=>__qaMonitor.piano.state==="ready"')
        for width,height in [(1600,900),(1600,1000),(1600,1100),(1100,1000)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(180)
            if not frame.locator('#midiMonitorPanel').is_visible():frame.locator('#midiMonitorButton').click()
            box=frame.locator('#midiMonitorPanel').bounding_box()
            assert box and box['x']>=0 and box['y']>=0 and box['x']+box['width']<=width and box['y']+box['height']<=height,box
            assert frame.locator('#monitor-preset').input_value()=='0'
            page.screenshot(path=str(OUT/f'piano-{width}x{height}.png'))
        actual.wait_for_function('()=>__ss.state.audioBuffer&&!__ss.state.sessionLoading')
        audition=actual.evaluate('''async()=>{
          const p=__ss.project,sr=p.source.sampleRate,n=p.notes.find(n=>(n.endSample-n.startSample)/sr>=.15&&(n.endSample-n.startSample)/sr<=.35);
          if(!n)throw new Error('No short note for audition fixture');__ss.state.selectedId=n.id;__ss.state.previewMidi=n.midi;
          const audio=document.querySelector('audio');audio.playbackRate=.5;const prior=__qaMonitor.piano.sequence;
          await __qaAudition.together();return {prior,sequence:__qaMonitor.piano.sequence,start:audio.currentTime,end:(n.endSample+(p.scoreAudioOffsetSamples||0))/sr+.25};
        }''')
        assert audition['sequence']>audition['prior'],audition
        page.wait_for_timeout(600)
        assert actual.evaluate('!document.querySelector("audio").paused'),audition
        actual.wait_for_function('()=>document.querySelector("audio").paused',timeout=5000)
        end=actual.evaluate('document.querySelector("audio").currentTime')
        assert abs(end-audition['end'])<.12,(audition,end)
        report['checks'].append('Inspector Together uses SF2 and source-clock end at half speed, without premature timeout')
        assert report['realSessionWrites']==0
        browser.close()
    after=requests.get(API+'/api/sessions/'+SID,timeout=30).json()['project'];assert after==before
    report['checks'].append('Four PC ratios; real session and musical data unchanged; no attempted session writes')
    assert not report['errors'],report['errors']
    (OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True,indent=2))


if __name__=='__main__':main()
