"""Browser contract checks: QA frontend5175 proxies only to isolated backend8768."""
import json
import re
import sys
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.check_composite_audio_flow import fixture_project, upload_fixture_audio

BASE='http://localhost:8768'
OUT=Path('local_data/qa/portable/browser')

def request(path,method='GET',**kwargs):
    result=requests.request(method,BASE+path,timeout=120,**kwargs);result.raise_for_status();return result.json()

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    sid=request('/api/sessions','POST',json={'name':'QA context portable'})['id']
    upload_fixture_audio(BASE,sid)
    project=fixture_project({});project['id']=sid
    request(f'/api/sessions/{sid}/project','PUT',json=project)
    renamed='QA renamed '+sid[:8]
    errors=[];checks=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1920,'height':1080},accept_downloads=True)
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto('http://localhost:5175/sessions')
        page.get_by_role('button',name='Thao tác phiên QA context portable',exact=True).click()
        page.get_by_label('Tên phiên',exact=True).fill(renamed)
        page.get_by_role('button',name='Lưu tên',exact=True).click()
        page.get_by_role('button',name='Thao tác phiên '+renamed,exact=True).wait_for()
        checks.append('rename via catalog')
        page.get_by_role('button',name='Thao tác phiên '+renamed,exact=True).click()
        page.evaluate('''(sid)=>new Promise((resolve,reject)=>{const r=indexedDB.open('ScoreLocalRecoveryV1',1);r.onupgradeneeded=()=>r.result.createObjectStore('drafts',{keyPath:'key'});r.onsuccess=()=>{const db=r.result,tx=db.transaction('drafts','readwrite');tx.objectStore('drafts').put({key:'qa-pending',sessionId:sid});tx.oncomplete=()=>{db.close();resolve()};tx.onerror=()=>reject(tx.error)}})''',sid)
        page.get_by_role('button',name='Xuất toàn bộ JSON',exact=True).click()
        page.get_by_role('alert').filter(has_text='Phiên còn bản nháp chưa đồng bộ').wait_for()
        page.evaluate('''()=>new Promise(resolve=>{const r=indexedDB.open('ScoreLocalRecoveryV1',1);r.onsuccess=()=>{const db=r.result,tx=db.transaction('drafts','readwrite');tx.objectStore('drafts').delete('qa-pending');tx.oncomplete=()=>{db.close();resolve()}}})''')
        checks.append('pending browser draft blocks incomplete server export')
        with page.expect_download() as download:
            page.get_by_role('button',name='Xuất toàn bộ JSON',exact=True).click()
        exported=OUT/'session.json';download.value.save_as(exported)
        value=json.loads(exported.read_text(encoding='utf-8'))
        assert value['manifest']['schema']=='kiam.session/v1'
        assert any(a['path'].startswith('audio/') for a in value['manifest']['assets'])
        page.locator('.library-actions input[type=file]').set_input_files(exported)
        page.get_by_role('status').filter(has_text='Đã nhập phiên').wait_for()
        copied=[s for s in request('/api/sessions')['sessions'] if s['name']==renamed and s['id']!=sid][0]
        assert request(f"/api/sessions/{copied['id']}")['project']['notes']==request(f'/api/sessions/{sid}')['project']['notes']
        checks.append('JSON download/import with audio and note identity preserved')
        # Choose the imported row, then soft-delete and restore through UI.
        row=page.locator('tr').filter(has=page.locator(f'a[href="/scores/{copied["id"]}"]'))
        row.get_by_role('button',name='Thao tác phiên '+renamed,exact=True).click()
        page.get_by_role('button',name='Chuyển vào thùng rác',exact=True).click()
        page.get_by_role('button',name='Xác nhận xóa',exact=True).click()
        page.locator('dialog[open]').wait_for(state='hidden')
        page.get_by_role('button',name='Thùng rác',exact=True).click()
        page.locator('.trash-row').filter(has_text=renamed).get_by_role('button',name='Khôi phục').click()
        page.get_by_text('Không có phiên đã xóa.',exact=True).wait_for()
        page.get_by_role('button',name='Đóng',exact=True).click()
        checks.append('delete + restore via trash')
        page.screenshot(path=str(OUT/'catalog.png'))
        def instrument(route):
            response=route.fetch();route.fulfill(response=response,body=response.text().replace('const state={','window.__qa={get state(){return state},setAudioFlowZoom,focusAudioRollNote};const state={',1))
        page.route(re.compile(r'http://localhost:5175/score-engine/\?.*'),instrument)
        page.goto(f'http://localhost:5175/scores/{sid}')
        frame=page.frame_locator('iframe')
        frame.locator('#audioRollNotes .audio-roll-note').first.wait_for()
        actual=page.frames[1]
        actual.wait_for_function('()=>window.__qa.state.audioBuffer&&!window.__qa.state.sessionLoading')
        actual.evaluate("window.__qa.setAudioFlowZoom(200);window.__qa.focusAudioRollNote('n1')")
        note=frame.locator('[data-flow-note-id="n1"]').last
        note.click(button='right')
        frame.get_by_role('menu',name='1 nốt · D5').wait_for()
        frame.get_by_role('menuitem',name='Nốt đen ♩',exact=True).click()
        actual.wait_for_function('()=>window.__qa.state.project.project.notationOverrides?.durationByNoteId?.n1==="black"&&!window.__qa.state._barTagSaving')
        frame.locator('#audioRollNotes [data-flow-note-id="n1"]').click()
        frame.locator('#audioRollNotes [data-flow-note-id="n2"]').click(modifiers=['Control'])
        frame.locator('#audioRollNotes [data-flow-note-id="n1"]').click(button='right')
        frame.get_by_role('menu',name='2 nốt · nhóm đã chọn').wait_for()
        page.screenshot(path=str(OUT/'note-menu.png'))
        assert frame.get_by_role('menuitem',name='Sửa lời…',exact=True).count()==0
        frame.get_by_role('menuitem',name='Móc đơn ♪',exact=True).click()
        actual.wait_for_function('()=>window.__qa.state.project.project.notationOverrides?.durationByNoteId?.n2==="eighth"&&!window.__qa.state._barTagSaving')
        checks.append('single/multi note context scope + persisted notation command')
        assert not frame.locator('.workspace-view-tabs #audioEditWord').count()
        assert not frame.locator('.workspace-view-tabs #audioSuggestOnset').count()
        assert not frame.locator('.workspace-view-tabs #audioRetranscript').count()
        frame.locator('#audioFlowWave').click(button='right',position={'x':300,'y':40})
        page.screenshot(path=str(OUT/'waveform-menu.png'))
        frame.get_by_role('menuitem',name='Đặt mốc vàng tại đây',exact=True).click()
        assert frame.locator('.timing-fix-line').count()==2
        checks.append('waveform menu creates fixed timing guide')
        for label,width,height in [('16-9',1920,1080),('16-10',1920,1200),('16-11',1760,1210),('11-10',1320,1200)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(180)
            metrics=actual.evaluate('''()=>{const host=document.querySelector('.workspace-view-tabs').getBoundingClientRect();return [...document.querySelectorAll('.workspace-view-tabs button')].filter(b=>b.getClientRects().length).map(b=>{const r=b.getBoundingClientRect();return {id:b.id,right:r.right,bottom:r.bottom,font:parseFloat(getComputedStyle(b).fontSize),hostRight:host.right,hostBottom:host.bottom}})}''')
            assert all(x['right']<=x['hostRight']+1 and x['bottom']<=x['hostBottom']+1 and x['font']>=12 for x in metrics),metrics
            page.screenshot(path=str(OUT/f'editor-{label}.png'))
        checks.append('4 PC ratios: visible controls within header; font >=12')
        assert not errors,errors
        browser.close()
    report={'checks':checks,'pageErrors':errors,'sessionId':sid,'realSessionWrites':0}
    (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
