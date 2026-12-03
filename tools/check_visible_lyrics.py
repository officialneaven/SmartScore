"""Read-only real session display checks; writes only to a new isolated QA session."""
import json
import sys
import time
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from automatic_score import lyric_document,build_draft
from tools.check_composite_audio_flow import upload_fixture_audio

OUT=ROOT/'docs/plan/architect/evidence/visible-lyrics-2026-12-02'
QA='http://127.0.0.1:8768/api'
LIVE='http://127.0.0.1:8769/api'


def req(base,path,method='GET',**kw):
    response=requests.request(method,base+path,timeout=30,**kw)
    response.raise_for_status()
    return response.json()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((ROOT/'local_data/batch-rerun-2026-12-02/manifest.json').read_text(encoding='utf-8'))
    results=[];errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1600,'height':1000})
        page.on('pageerror',lambda e:errors.append(str(e)))
        for entry in manifest['entries']:
            if entry['status']!='completed':continue
            sid=entry['sessionId'];p=req(LIVE,'/sessions/'+sid)['project']
            words=[w for w in p['lyricsDocument']['syllables'] if w.get('kind')!='PLACEHOLDER']
            page.goto('http://localhost:5174/scores/'+sid)
            frame=page.frame_locator('iframe');panel=frame.locator('#audioLyricsText');panel.wait_for()
            chips=panel.locator('.audio-lyrics-word')
            assert chips.all_text_contents()==[w['text'] for w in words]
            assert chips.evaluate_all('(els)=>els.map(e=>e.dataset.flowWordId)')==[w['id'] for w in words]
            assert frame.locator('.audio-roll-note').count()==len(p['notes'])
            timing=sum('uncertain_timing' in w.get('review',{}).get('reasons',[]) or 'missing_timing' in w.get('review',{}).get('reasons',[]) for w in words)
            assert panel.locator('[data-kind=timing]').count()==timing
            panel.locator('[data-kind=timing]').first.click();dialog=frame.locator('#draftWordDialog');dialog.wait_for()
            assert 'Chưa' in dialog.locator('[data-reasons]').inner_text()
            dialog.get_by_role('button',name='Đóng rà từ').click()
            chips.last.click();dialog.wait_for();assert words[-1]['text'] in dialog.locator('h3').inner_text()
            dialog.get_by_role('button',name='Đóng rà từ').click()
            panel.locator('#audioLyricsPhrases').evaluate('(e)=>{e.scrollTop=0}')
            deadline=time.monotonic()+60
            while frame.locator('#audio').evaluate('(a)=>a.readyState')<2 and time.monotonic()<deadline:
                page.wait_for_timeout(300)
            assert frame.locator('#audio').evaluate('(a)=>a.readyState')>=2
            page.wait_for_timeout(1000)
            page.screenshot(path=str(OUT/(sid+'.png')))
            after=req(LIVE,'/sessions/'+sid)['project'];assert after==p
            results.append({'name':entry['name'],'wordsVisible':len(words),'notes':len(p['notes']),'waitingTiming':timing,'unchanged':True})
        # Same complete transcript remains accessible at all requested PC ratios.
        for width,height in [(1600,900),(1600,1000),(1600,1100),(1100,1000)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(500)
            assert panel.is_visible()
            box=panel.bounding_box();assert box['y']+box['height']<=height+1,box
            assert frame.locator('#audioRollScroll').bounding_box()['height']>=200
            assert frame.locator('body').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1')
            page.screenshot(path=str(OUT/f'pc-{width}x{height}.png'))
        # Controlled mixture: measured note, blocked timing, measured-but-unresolved pitch, no timing.
        sid=req(QA,'/sessions','POST',json={'name':'QA Visible lyrics'})['id']
        digest=upload_fixture_audio(QA.removesuffix('/api'),sid)
        text='[Verse]\nEm sẽ\nhát thôi'
        lyric=req(QA,f'/sessions/{sid}/inputs/lyrics','PUT',data=text.encode(),headers={'Content-Type':'text/plain;charset=utf-8'})
        doc=lyric_document(text,sid);words=doc['syllables'];source={'sampleRate':8000,'duration':4,'sha256':digest}
        windows=[{'wordId':words[i]['id'],'startSample':a,'endSample':b,'status':status,'confidence':.95,'reasons':reasons}
                 for i,a,b,status,reasons in [(0,800,4000,'review',[]),(1,5000,8000,'unresolved',['weak_ctc_support']),(2,10000,14000,'review',[])]]
        pitches=[{'wordId':words[0]['id'],'midi':60,'status':'review','support':.9}]
        p=build_draft(sid,'QA Visible lyrics',source,doc,windows,pitches,'qa-visible')
        req(QA,f'/sessions/{sid}/commands','POST',json={'expectedRevision':0,'commandId':'publish','command':{'type':'apply_auto_transcription','payload':{'project':p,'expectedInputs':{'audio':digest,'lyrics':lyric['sha256']}}}})
        page.goto('http://localhost:5175/scores/'+sid);frame=page.frame_locator('iframe');panel=frame.locator('#audioLyricsText');panel.wait_for()
        assert panel.locator('.audio-lyrics-word').all_text_contents()==['Em','sẽ','hát','thôi']
        assert panel.locator('[data-kind=timing]').count()==2
        assert panel.locator('[data-kind=pitch]').count()==1
        assert frame.locator('#audioWordEvents button').count()==3 # unknown time was not pinned to zero
        panel.locator('.audio-lyrics-word').last.click();dialog=frame.locator('#draftWordDialog');dialog.wait_for()
        for name in ['start','end','pitch']:assert dialog.locator('[name='+name+']').input_value()==''
        dialog.get_by_role('button',name='Đóng rà từ').click()
        panel.locator('[data-kind=pitch]').click();dialog.wait_for()
        assert 'Đã có cửa sổ' in dialog.locator('[data-reasons]').inner_text()
        dialog.locator('[name=pitch]').select_option('62')
        dialog.get_by_role('button',name='Xác nhận và lưu',exact=True).click();dialog.wait_for(state='detached')
        page.reload();panel.wait_for()
        assert panel.locator('.audio-lyrics-word').all_text_contents()==['Em','sẽ','hát','thôi']
        assert frame.locator('.audio-roll-note').count()==2
        saved=req(QA,'/sessions/'+sid)['project'];assert len(saved['notes'])==2
        # Zero actual notes must still render every word with no fabricated locations.
        zero=req(QA,'/sessions','POST',json={'name':'QA Visible lyrics zero notes'})['id']
        zh=upload_fixture_audio(QA.removesuffix('/api'),zero)
        zl=req(QA,f'/sessions/{zero}/inputs/lyrics','PUT',data='Em sẽ'.encode(),headers={'Content-Type':'text/plain;charset=utf-8'})
        zp=build_draft(zero,'QA zero',{'sampleRate':8000,'duration':4,'sha256':zh},lyric_document('Em sẽ',zero),[],[],'qa-zero')
        req(QA,f'/sessions/{zero}/commands','POST',json={'expectedRevision':0,'commandId':'publish','command':{'type':'apply_auto_transcription','payload':{'project':zp,'expectedInputs':{'audio':zh,'lyrics':zl['sha256']}}}})
        page.goto('http://localhost:5175/scores/'+zero);panel.wait_for()
        assert panel.locator('.audio-lyrics-word').all_text_contents()==['Em','sẽ']
        assert frame.locator('.audio-roll-note').count()==0
        assert frame.locator('#audioWordEvents button').count()==0
        assert not errors,errors
        browser.close()
    report={'realSessions':results,'pcRatios':['16:9','16:10','16:11','11:10'],'fixture':sid,'zeroFixture':zero,'manualCorrectionReload':True,'unknownNotPlacedAtZero':True,'pageErrors':errors,'realSessionWrites':0}
    (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
