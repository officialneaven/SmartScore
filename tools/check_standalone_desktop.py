"""PC visual audit (real sessions read-only) and isolated create/transcribe/final flow."""
import io
import json
import math
import struct
import sys
import wave
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from tools.check_composite_audio_flow import request

OUT=Path('local_data/qa/recovery-2026-11-29')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    ratios=[('16-9',1920,1080),('16-10',1920,1200),('16-11',1600,1100),('11-10',1100,1000)]
    report={'viewports':[],'errors':[],'blockedRealWrites':[]}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page();page.on('pageerror',lambda e:report['errors'].append(str(e)))
        def readonly(route):
            if route.request.method not in ('GET','HEAD','OPTIONS'):
                report['blockedRealWrites'].append(route.request.url);route.abort()
            else:route.continue_()
        page.route('http://localhost:5174/api/**',readonly)
        page.route('http://localhost:5174/score-engine/api/**',readonly)
        page.goto('http://localhost:5174/sessions');page.locator('tbody tr').first.wait_for()
        for label,width,height in ratios:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(250)
            metrics=page.evaluate('''()=>({overflow:document.documentElement.scrollWidth>innerWidth,sidebar:document.querySelector('.app-shell>aside').getBoundingClientRect().width,small:[...document.querySelectorAll('body *')].filter(el=>el.getClientRects().length&&[...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())&&parseFloat(getComputedStyle(el).fontSize)<12).map(el=>el.className)})''')
            assert not metrics['overflow'] and not metrics['small'],metrics
            assert metrics['sidebar']==(64 if label=='11-10' else 256),metrics
            table_bounds=page.locator('.table-scroll').evaluate('(el)=>({width:el.clientWidth,content:el.scrollWidth})')
            assert table_bounds['content']<=table_bounds['width']+1,table_bounds
            page.screenshot(path=str(OUT/f'kiam-catalog-{label}.png'))
            report['viewports'].append({'ratio':label,**metrics})
        page.get_by_label('Tìm kiếm phiên').fill('Bông Hoa Mới Acapella')
        assert page.locator('tbody tr').count()==1
        page.get_by_label('Tìm kiếm phiên').fill('does-not-exist-qa')
        assert 'Không có phiên' in page.locator('.empty').inner_text()
        page.close()
        # A separate frontend points only at the isolated backend on 8768.
        page=browser.new_page(viewport={'width':1600,'height':1100});page.on('pageerror',lambda e:report['errors'].append(str(e)))
        session_id=None
        try:
            page.goto('http://localhost:5175/sessions');page.get_by_role('button',name='Tạo phiên kí âm',exact=True).click()
            dialog=page.locator('dialog');dialog.get_by_label('Tên phiên').fill('QA standalone vocal')
            audio=io.BytesIO()
            with wave.open(audio,'wb') as stream:
                stream.setparams((1,2,16000,0,'NONE','not compressed'))
                stream.writeframes(b''.join(struct.pack('<h',int(6000*(math.sin(2*math.pi*247*n/16000)+.2*math.sin(2*math.pi*494*n/16000))*(min(1,n/1600,(64000-n)/1600)))) for n in range(64000)))
            dialog.get_by_label('File nhạc').set_input_files({'name':'qa-vocal.wav','mimeType':'audio/wav','buffer':audio.getvalue()})
            dialog.get_by_label('Loại audio').select_option('STEM')
            dialog.get_by_role('button',name='Tạo phiên',exact=True).click()
            page.wait_for_url('**/sessions/*?input_mode=STEM')
            session_id=page.url.split('/sessions/')[1].split('?')[0]
            page.get_by_role('button',name='Kí âm tự động',exact=True).wait_for()
            page.screenshot(path=str(OUT/'kiam-prepare.png'))
            page.get_by_role('button',name='Kí âm tự động',exact=True).click()
            frame=page.frame_locator('iframe[title="Piano Roll"]')
            try:
                frame.locator('.audio-roll-note').first.wait_for(timeout=90000)
            except Exception:
                print(frame.locator('body').inner_text()[-4500:])
                print(report['errors'])
                page.screenshot(path=str(OUT/'kiam-analysis-failure.png'))
                raise
            page.wait_for_timeout(1000)
            current=request('http://localhost:8768',f'/api/sessions/{session_id}')['project']
            assert current['notes'],current
            report['realStemAnalysis']={'notes':len(current['notes']),'duration':current['source']['duration']}
            page.on('dialog',lambda dialog:dialog.accept())
            frame.get_by_role('button',name='Lưu bản cuối',exact=True).click()
            frame.locator('#saveStatus').filter(has_text='Đã lưu bản cuối').wait_for(timeout=15000)
            current=request('http://localhost:8768',f'/api/sessions/{session_id}')['project']
            assert current.get('finalization',{}).get('contentHash')
            page.screenshot(path=str(OUT/'kiam-final.png'))
            page.get_by_role('link',name='Quản lý kí âm',exact=True).click()
            page.locator('tbody').get_by_text('Đã lưu bản cuối',exact=True).wait_for()
            report['workflow']=['create','upload','STEM bypasses separator','actual RMVPE analysis','editor','reviewed final version','catalog final status']
        finally:
            if session_id:request('http://localhost:8768',f'/api/sessions/{session_id}','DELETE')
        browser.close()
    (OUT/'standalone-desktop.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    assert not report['errors'],report['errors']
    assert not report['blockedRealWrites'],report['blockedRealWrites']
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
