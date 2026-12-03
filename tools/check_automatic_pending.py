"""Pending-word UI, manual save/reload and error recovery in isolated QA sessions."""
import io
import json
import sys
import time
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from automatic_score import lyric_document,build_draft
from tools.check_composite_audio_flow import upload_fixture_audio

BASE='http://127.0.0.1:8768'
OUT=ROOT/'docs/plan/architect/evidence/automatic-audio-lyrics-2026-12-02'


def req(path,method='GET',**kw):
    r=requests.request(method,BASE+'/api'+path,timeout=30,**kw);r.raise_for_status();return r.json()


def main():
    OUT.mkdir(exist_ok=True,parents=True);checks=[];errors=[]
    sid=req('/sessions','POST',json={'name':'QA All pending'})['id'];digest=upload_fixture_audio(BASE,sid)
    text='Em sẽ';lyric=req(f'/sessions/{sid}/inputs/lyrics','PUT',data=text.encode(),headers={'Content-Type':'text/plain;charset=utf-8'})
    doc=lyric_document(text,sid);source={'sampleRate':8000,'duration':4,'sha256':digest}
    p=build_draft(sid,'QA All pending',source,doc,[],[],'fixture')
    req(f'/sessions/{sid}/commands','POST',json={'expectedRevision':0,'commandId':'publish','command':{'type':'apply_auto_transcription','payload':{'project':p,'expectedInputs':{'audio':digest,'lyrics':lyric['sha256']}}}})
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1600,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://localhost:5175/sessions');row=page.get_by_role('row').filter(has_text='QA All pending');row.get_by_role('button',name='Mở bản kí âm').click()
        frame=page.frame_locator('iframe');frame.locator('#audioLyricsPhrases .audio-lyrics-word:not([data-kind=ready])').first.wait_for()
        assert frame.locator('.audio-roll-note').count()==0
        assert frame.locator('#audioLyricsPhrases .audio-lyrics-word:not([data-kind=ready])').count()==2
        frame.locator('#audioLyricsPhrases .audio-lyrics-word:not([data-kind=ready])').first.click();dialog=frame.locator('#draftWordDialog');dialog.wait_for()
        for name in ['start','end','pitch']:assert dialog.locator(f'[name={name}]').input_value()==''
        page.screenshot(path=str(OUT/'pending-empty.png'));checks.append('all words visible with zero notes; no guessed timing or pitch defaults')
        dialog.locator('[name=start]').fill('0.5');dialog.locator('[name=end]').fill('1');dialog.locator('[name=pitch]').select_option('60')
        dialog.get_by_role('button',name='Nghe đoạn',exact=True).click();dialog.get_by_role('status').filter(has_text='Đang nghe audio gốc.').wait_for()
        dialog.get_by_role('button',name='Dừng',exact=True).click();dialog.get_by_role('button',name='Xác nhận và lưu',exact=True).click();dialog.wait_for(state='detached')
        saved=req(f'/sessions/{sid}')['project'];assert len(saved['notes'])==1;assert saved['notes'][0]['source']=='USER_EDIT'
        assert saved['notes'][0]['startSample']==4000;assert saved['autoTranscription']['pendingWords']==1
        checks.append('explicit timing/pitch creates one USER_EDIT note; playback works')
        frame.locator('#audioLyricsPhrases .audio-lyrics-word:not([data-kind=ready])').click();dialog.wait_for();dialog.locator('[name=start]').fill('0.75');dialog.locator('[name=end]').fill('1.5');dialog.locator('[name=pitch]').select_option('62')
        dialog.get_by_role('button',name='Xác nhận và lưu',exact=True).click();dialog.get_by_role('status').filter(has_text='chồng').wait_for()
        assert req(f'/sessions/{sid}')['project']['notes']==saved['notes'];checks.append('overlap rejected and dialog remains open')
        dialog.get_by_role('button',name='Đóng rà từ').click();page.reload();frame.locator('.audio-roll-note').wait_for()
        assert frame.locator('#audioLyricsPhrases .audio-lyrics-word:not([data-kind=ready])').count()==1
        assert req(f'/sessions/{sid}')['project']['notes']==saved['notes'];checks.append('reload retains corrected note and remaining pending word')
        # Invalid audio produces an actionable failure; retry operates on the same session.
        fail=req('/sessions','POST',json={'name':'QA Invalid source retry'})['id']
        req(f'/sessions/{fail}/inputs/audio','POST',files={'file':('bad.wav',io.BytesIO(b'invalid audio'),'audio/wav')})
        req(f'/sessions/{fail}/inputs/lyrics','PUT',data='Em'.encode(),headers={'Content-Type':'text/plain;charset=utf-8'})
        job=req(f'/sessions/{fail}/automatic','POST',json={'mode':'STEM'})
        page.goto('http://localhost:5175/sessions/'+fail+'?input_mode=STEM')
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            result=req(f'/sessions/{fail}/automatic')['job']
            if result['status']=='failed':break
            page.wait_for_timeout(1000)
        assert result['status']=='failed',result
        retry=page.get_by_role('button',name='Thử lại',exact=True);retry.wait_for();page.screenshot(path=str(OUT/'failure-retry.png'));retry.click()
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            after=req(f'/sessions/{fail}/automatic')['job']
            if after['id']!=job['id']:break
            page.wait_for_timeout(300)
        assert after['id']!=job['id'];assert after['sessionId']==fail;assert req(f'/sessions/{fail}')['project'] is None
        checks.append('failure visible; retry same session, new job, no fabricated draft')
        assert not errors,errors;browser.close()
    # Text reader rejects bad/empty files while preserving supplied Unicode.
    for filename,data in [('blank.txt',b'  '),('scan.pdf',b'%PDF-broken'),('wrong.exe',b'text')]:
        response=requests.post(BASE+'/api/lyrics/read',files={'file':(filename,data)},timeout=30);assert response.status_code==422,response.text
    assert req('/lyrics/read','POST',files={'file':('lyrics.md',text.encode())})['text']==text
    checks.append('lyrics reader preserves text; empty, broken and unsupported files reject')
    (OUT/'pending-result.json').write_text(json.dumps({'checks':checks,'pageErrors':errors,'fixtureSession':sid,'realSourceSessionWrites':0},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(checks,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
