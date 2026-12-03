"""Isolated QA: word slots, explicit vocal additions, portable roundtrip and print."""
import json
import sys
from pathlib import Path
from urllib.parse import urljoin

import requests
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from automatic_score import lyric_document,build_draft
from tools.check_composite_audio_flow import upload_fixture_audio

BASE='http://127.0.0.1:8768'
OUT=ROOT/'docs/plan/architect/evidence/word-performance-2026-12-03'


def call(path,method='GET',**kw):
    r=requests.request(method,BASE+'/api'+path,timeout=60,**kw);r.raise_for_status();return r.json()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    sid=call('/sessions','POST',json={'name':'QA Word performance + vocal extra'})['id'];digest=upload_fixture_audio(BASE,sid)
    text='[Verse]\nEm hát thôi';lyric=call(f'/sessions/{sid}/inputs/lyrics','PUT',data=text.encode(),headers={'Content-Type':'text/plain;charset=utf-8'})
    doc=lyric_document(text,sid);words=doc['syllables'];source={'sampleRate':8000,'duration':4,'sha256':digest}
    windows=[{'wordId':words[i]['id'],'startSample':a,'endSample':b,'status':'approximate','confidence':.8,'reasons':['approximate_timing']} for i,a,b in [(0,4000,7200),(1,12000,15200),(2,24000,24400)]]
    pitches=[{'wordId':words[i]['id'],'midi':m,'status':'review','support':.8} for i,m in [(0,60),(1,62)]]
    p=build_draft(sid,'QA words',source,doc,windows,pitches,'qa',120)
    p['vocalExtras']=[{'id':'add','startSample':8000,'endSample':10400,'status':'needs_review','text':None},
                      {'id':'skip','startSample':20000,'endSample':23000,'status':'needs_review','text':None}]
    call(f'/sessions/{sid}/commands','POST',json={'expectedRevision':0,'commandId':'publish','command':{'type':'apply_auto_transcription','payload':{'project':p,'expectedInputs':{'audio':digest,'lyrics':lyric['sha256']}}}})
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1600,'height':1000})
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://localhost:5175/scores/'+sid);f=page.frame_locator('iframe');f.locator('#audioLyricsText').wait_for()
        assert '3 ô nốt' in f.locator('#audioFlowMeta').inner_text()
        assert f.locator('.audio-roll-note').count()==2
        assert f.locator('#audioPendingEvents button').count()==1
        assert f.locator('#audioPendingLane').is_visible()
        f.locator('#audioVocalExtras').click();d=f.locator('#draftWordDialog');d.wait_for()
        assert d.locator('[name=extraText]').input_value()==''
        assert d.locator('[name=pitch]').input_value()==''
        assert d.locator('[name=afterWordId]').input_value()==words[0]['id']
        d.get_by_role('button',name='Nghe đoạn',exact=True).click();d.get_by_role('status').filter(has_text='Đang nghe').wait_for()
        d.get_by_role('button',name='Dừng',exact=True).click()
        page.screenshot(path=str(OUT/'vocal-extra.png'))
        d.locator('[name=extraText]').fill('hmm…');d.locator('[name=pitch]').select_option('64')
        d.get_by_role('button',name='Xác nhận và lưu',exact=True).click();d.wait_for(state='detached')
        assert f.locator('.audio-lyrics-word').all_text_contents()==['Em','hmm…','hát','thôi']
        assert '4 ô nốt' in f.locator('#audioFlowMeta').inner_text()
        assert f.locator('.audio-roll-note').count()==3
        f.locator('#audioVocalExtras').click();d.wait_for();d.get_by_role('button',name='Bỏ qua đoạn này').click();d.wait_for(state='detached')
        page.reload();f.locator('#audioLyricsText').wait_for();assert f.locator('#audioVocalExtras').is_hidden()
        after=call('/sessions/'+sid)['project'];assert len(after['notes'])==3
        assert after['lyricsDocument']['originalRawSource']==text
        for width,height in [(1600,900),(1600,1000),(1600,1100),(1100,1000)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(300)
            box=f.locator('#audioLyricsText').bounding_box();assert box['y']+box['height']<=height+1
            page.screenshot(path=str(OUT/f'word-slots-{width}x{height}.png'))
        # Standalone editor uses the actual production beforeprint handler.
        src=page.locator('iframe').get_attribute('src');print_page=browser.new_page()
        print_page.goto(urljoin(page.url,src));print_page.locator('#audioLyricsText').wait_for()
        print_page.locator('#mainTabTranscription').click();print_page.locator('#scoreSvg').wait_for();print_page.wait_for_timeout(500)
        print_page.pdf(path=str(OUT/'word-slots.pdf'),format='A4',print_background=True)
        browser.close();assert not errors,errors
    export=requests.get(BASE+f'/api/sessions/{sid}/export',timeout=60);export.raise_for_status()
    imported=call('/sessions/import','POST',files={'file':('word-slots.json',export.content,'application/json')})
    imported_id=imported.get('id') or imported.get('session',{}).get('id')
    copied=call('/sessions/'+imported_id)['project']
    for key in ('notes','lyricsDocument','vocalExtras','lyricAmendments'):assert copied[key]==after[key],key
    report={'qaSession':sid,'importedSession':imported_id,'wordSlots':4,'measuredNotes':3,'pendingWords':1,
            'manualVocalAddition':True,'dismissAddsNoWord':True,'portableRoundtrip':True,'print':'word-slots.pdf','pageErrors':errors,'realSessionWrites':0}
    (OUT/'browser-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
