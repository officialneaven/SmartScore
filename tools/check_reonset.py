"""End-to-end ReOnset on isolated QA services; never writes the real catalog."""
import hashlib
import io
import json
import math
import re
import struct
import sys
import wave
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.check_composite_audio_flow import fixture_project

BASE='http://localhost:8768'
OUT=Path('local_data/qa/reonset')


def request(path, method='GET', **kwargs):
    response=requests.request(method, BASE+path,timeout=120,**kwargs)
    response.raise_for_status();return response.json()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    sid=request('/api/sessions','POST',json={'name':'QA ReOnset vocal'})['id']
    raw=io.BytesIO()
    with wave.open(raw,'wb') as stream:
        stream.setparams((1,2,16000,0,'NONE','not compressed'))
        frames=[]
        for i in range(48000):
            t=i/16000;start=1 if 1<=t<1.5 else 2 if 2<=t<2.5 else None
            value=0 if start is None else int(6500*math.sin(2*math.pi*220*t)*min(1,(t-start)/.01))
            frames.append(struct.pack('<h',value))
        stream.writeframes(b''.join(frames))
    data=raw.getvalue()
    request(f'/api/sessions/{sid}/inputs/audio','POST',files={'file':('vocal.wav',data,'audio/wav')})
    project=fixture_project({});project['id']=sid
    project['source']={'name':'ReOnset vocal','duration':3,'sampleRate':16000,'sha256':hashlib.sha256(data).hexdigest(),'format':'VOCAL_STEM'}
    project['notes']=[{'id':'n1','midi':57,'startSample':17600,'endSample':24000}, {'id':'n2','midi':57,'startSample':33600,'endSample':40000}]
    words=project['lyricsDocument']['syllables'][:2]
    project['lyricsDocument']['syllables']=words
    project['lyricsDocument']['phrases'][0]['syllableIds']=[w['id'] for w in words]
    project['lyricsDocument']['phrases'][0]['segments']=[{'type':'SYLLABLE','syllableId':w['id']} for w in words]
    project['whisperTiming']={'words':[{'start':1,'end':1.5},{'start':2,'end':2.5}]}
    project['lyricTimingAnchors']={'items':[{'lyricIndex':0,'start':1,'end':1.5,'similarity':1},{'lyricIndex':1,'start':2,'end':2.5,'similarity':1}]}
    request(f'/api/sessions/{sid}/project','PUT',json=project)
    errors=[];checks=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1920,'height':1080})
        page.on('pageerror',lambda e:errors.append(str(e)))
        def instrument(route):
            response=route.fetch();route.fulfill(response=response,body=response.text().replace('const state={','window.__qa={get state(){return state},setAudioFlowZoom,focusAudioRollNote,undo,saveProject};const state={',1))
        page.route(re.compile(r'http://localhost:5175/score-engine/\?.*'),instrument)
        page.goto(f'http://localhost:5175/scores/{sid}')
        frame=page.frame_locator('iframe');frame.locator('#audioRollNotes .audio-roll-note').first.wait_for()
        actual=page.frames[1];actual.wait_for_function('()=>window.__qa.state.audioBuffer&&!window.__qa.state.sessionLoading')
        actual.evaluate("window.__qa.setAudioFlowZoom(300);window.__qa.focusAudioRollNote('n1')")
        frame.locator('#audioSessionMenu').click()
        frame.get_by_role('menuitem',name='ReOnset toàn bài · xem đề xuất',exact=True).click()
        panel=frame.locator('.reonset-panel')
        panel.get_by_text(re.compile('2 mục lời / nốt · 2 đề xuất')).wait_for()
        before=request(f'/api/sessions/{sid}')['project']
        assert before['notes']==project['notes']
        assert not panel.locator('input:checked').count()
        panel.get_by_role('button',name='Gióng mốc',exact=True).first.click()
        assert frame.locator('.timing-fix-line').count()==2
        assert frame.locator('.timing-old-line').count()==2
        page.screenshot(path=str(OUT/'reonset-preview-16-9.png'))
        page.set_viewport_size({'width':1320,'height':1200})
        page.screenshot(path=str(OUT/'reonset-preview-11-10.png'))
        checks.append('proposal is read-only; zero selected by default; old + yellow guides visible')
        panel.locator('input').first.check();panel.locator('input').nth(1).check()
        panel.get_by_role('button',name='Áp dụng 2 mốc đã nghe',exact=True).click()
        panel.get_by_text(re.compile('Đã lưu 2 mốc')).wait_for()
        after=request(f'/api/sessions/{sid}')['project']
        assert all(n['startSample']<old['startSample'] and n['endSample']==old['endSample'] and n['midi']==old['midi'] for n,old in zip(after['notes'],before['notes']))
        assert after['whisperTiming']==before['whisperTiming']
        assert all(w.get('vocalTiming',{}).get('status')=='USER_CONFIRMED' for w in after['lyricsDocument']['syllables'])
        checks.append('word-first batch persisted independent audio anchors; end/pitch/raw Whisper preserved')
        panel.get_by_role('button',name='Đóng',exact=True).click()
        actual.evaluate('window.__qa.undo()');actual.evaluate('window.__qa.saveProject()')
        assert request(f'/api/sessions/{sid}')['project']['notes']==before['notes']
        checks.append('Undo persisted original note timing')
        # The waveform range is a UI selection, not a project mutation.
        wave_box=frame.locator('#audioFlowWave').bounding_box()
        page.keyboard.down('Alt');page.mouse.move(wave_box['x']+420,wave_box['y']+40);page.mouse.down()
        page.mouse.move(wave_box['x']+650,wave_box['y']+40,steps=12);page.mouse.up();page.keyboard.up('Alt')
        assert frame.locator('.wave-range-highlight').count()==1
        frame.locator('#audioFlowWave').click(button='right',position={'x':500,'y':40})
        assert frame.get_by_role('menuitem',name='Nghe vùng đã chọn',exact=True).is_enabled()
        frame.get_by_role('menuitem',name='ReOnset trong vùng chọn',exact=True).click()
        panel.get_by_text(re.compile('1 mục lời / nốt · 1 đề xuất')).wait_for()
        checks.append('Alt-drag range scopes proposal to one onset')
        assert not errors,errors
        browser.close()
    report={'checks':checks,'pageErrors':errors,'sessionId':sid,'realSessionWrites':0}
    (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
