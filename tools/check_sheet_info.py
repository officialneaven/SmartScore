"""Metadata/save/PDF checks using a disposable copy; real sessions are read-only."""
import copy
import json
from pathlib import Path
from urllib.parse import urljoin
import requests
import pymupdf
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/plan/architect/evidence/sheet-compact-heading-2026-12-03'
BASE='http://127.0.0.1:8769'

def req(path,method='GET',**kwargs):
    r=requests.request(method,BASE+'/api'+path,timeout=120,**kwargs);r.raise_for_status();return r.json()

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    source=req('/sessions/1427f09f-c443-4e74-8d92-344ee8b7eecd')
    sid=req('/sessions','POST',json={'name':'QA Sheet information PDF'})['id']
    errors=[];checks=[]
    try:
        audio=Path(source['folderPath'])/source['inputs']['audio']['path']
        with audio.open('rb') as stream:req(f'/sessions/{sid}/inputs/audio','POST',files={'file':(audio.name,stream,'audio/wav')})
        p=copy.deepcopy(source['project']);p.update(id=sid,sessionId=sid,revision=0)
        p.pop('refinedOutput',None)
        req(f'/sessions/{sid}/commands','POST',json={'expectedRevision':0,'commandId':'fixture','command':{'type':'replace_project','payload':p}})
        before=req(f'/sessions/{sid}')['project']
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            page=browser.new_page(viewport={'width':1600,'height':1000})
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto('http://localhost:5174/scores/'+sid)
            f=page.frame_locator('iframe');f.locator('#audioLyricsText').wait_for()
            f.locator('#mainTabTranscription').click()
            for width,height in [(1600,900),(1600,1000),(1600,1100),(1100,1000)]:
                page.set_viewport_size({'width':width,'height':height})
                for selector in ['#sheetInfoBtn','#sheetPdfBtn']:
                    box=f.locator(selector).bounding_box();assert box and box['x']>=0 and box['x']+box['width']<=width
                f.locator('#sheetInfoBtn').click();dialog=f.locator('#sheetInfoDialog')
                box=dialog.bounding_box();assert box['y']>=0 and box['y']+box['height']<=height
                page.screenshot(path=str(OUT/f'dialog-{width}x{height}.png'))
                dialog.get_by_role('button',name='Hủy',exact=True).click()
            assert req(f'/sessions/{sid}')['project']==before
            checks.append('four PC ratios; cancel makes no write')
            page.set_viewport_size({'width':1600,'height':1000})
            f.locator('#sheetInfoBtn').click();dialog=f.locator('#sheetInfoDialog')
            dialog.locator('[name=bpm]').fill('0');dialog.get_by_role('button',name='Lưu thông tin').click()
            assert not dialog.locator('[name=bpm]').evaluate('n=>n.checkValidity()')
            assert req(f'/sessions/{sid}')['project']==before
            for key,value in {'title':'Bản nhạc thử – Tiếng Việt','subtitle':'Piano và giọng hát','composer':'ANHTUtran','lyricist':'ANHTUtran','bpm':'100'}.items():dialog.locator(f'[name={key}]').fill(value)
            dialog.locator('[name=meter]').select_option('3/4');dialog.locator('[name=key]').select_option('Am')
            # Server failure keeps values, native modal stays open, same command can retry.
            page.route('**/api/sessions/*/commands',lambda route:route.fulfill(status=503,content_type='application/json',body='{"detail":"QA retry"}'),times=1)
            dialog.get_by_role('button',name='Lưu thông tin').click()
            dialog.get_by_role('status').filter(has_text='QA retry').wait_for()
            assert dialog.locator('[name=title]').input_value()=='Bản nhạc thử – Tiếng Việt'
            dialog.get_by_role('button',name='Lưu thông tin').click();dialog.wait_for(state='detached')
            after=req(f'/sessions/{sid}')['project']
            for key in ['notes','lyricsDocument','lyricsText','source','timelineShiftSamples','scoreAudioOffsetSamples']:assert after.get(key)==before.get(key),key
            assert after['analysis']['manualBpm']==100 and after['analysis']['meter']=='3/4'
            assert after['project']['key']=='Am'
            assert f.locator('#scoreMeta').text_content()=='♩=100'
            assert f.locator('#songTitle').inner_text()=='Bản nhạc thử – Tiếng Việt'
            assert f.locator('#songCredits').inner_text()=='Nhạc và lời: ANHTUtran'
            checks.append('invalid BPM blocked; network failure retains form; retry saves without note/word changes')
            page.reload();f.locator('#audioLyricsText').wait_for();f.locator('#mainTabTranscription').click()
            assert f.locator('#songCredits').inner_text()=='Nhạc và lời: ANHTUtran'
            f.locator('#sheetInfoBtn').click();dialog=f.locator('#sheetInfoDialog')
            assert dialog.locator('[name=bpm]').input_value()=='100'
            dialog.locator('[name=lyricist]').fill('Người viết lời');dialog.get_by_role('button',name='Lưu thông tin').click();dialog.wait_for(state='detached')
            assert f.locator('#songCredits').inner_text()=='Nhạc: ANHTUtran\nLời: Người viết lời'
            checks.append('reload persists metadata; shared/separate author credits render')
            for selector,field in [('#songTitle','title'),('#songSubtitle','subtitle'),('#songCredits','composer'),('#scoreMeta','bpm')]:
                print('Double-click '+selector,flush=True)
                f.locator(selector).first.dblclick();dialog=f.locator('#sheetInfoDialog');dialog.wait_for()
                assert dialog.locator(f'[name={field}]').evaluate('n=>n===document.activeElement'),field
                dialog.get_by_role('button',name='Hủy',exact=True).click()
            f.locator('#songTitle').focus();page.keyboard.press('Enter');dialog.wait_for()
            dialog.get_by_role('button',name='Hủy',exact=True).click()
            checks.append('double-click title/subtitle/credits/BPM focuses its field; keyboard Enter opens editor')
            # Standalone sheet uses exactly the same iframe document and print handler.
            src=page.locator('iframe').get_attribute('src');page.goto(urljoin(page.url,src))
            page.locator('#audioLyricsText').wait_for();page.locator('#mainTabTranscription').click()
            page.evaluate('async()=>{await document.fonts.ready;await new Promise(requestAnimationFrame)}')
            heading=page.evaluate('''()=>{
                const h=document.querySelector('.paper-head'),r=h.getBoundingClientRect(),sheet=document.querySelector('.a4-page-surface[data-page="0"]').getBoundingClientRect(),s=getComputedStyle(h);
                return {inside:r.left>=sheet.left-1&&r.right<=sheet.right+1&&r.top>=sheet.top-1&&r.bottom<sheet.bottom,border:s.borderBottomWidth,shadow:s.boxShadow};
            }''')
            assert heading=={'inside':True,'border':'0px','shadow':'none'},heading
            margins=page.evaluate('''()=>{
                const paper=document.querySelector('.a4-page-surface[data-page="0"]').getBoundingClientRect(),staff=document.querySelector('#scoreSvg .staffline').getBoundingClientRect(),credits=document.querySelector('#songCredits').getBoundingClientRect();
                return {left:staff.left-paper.left,right:paper.right-staff.right,creditRight:credits.right,staffRight:staff.right};
            }''')
            assert abs(margins['left']-margins['right'])<1,margins
            assert abs(margins['creditRight']-margins['staffRight'])<1,margins
            saved=req(f'/sessions/{sid}')['project']
            page.evaluate('()=>{window.print=()=>{window.__printed=(window.__printed||0)+1}}')
            page.locator('#sheetPdfBtn').click();page.wait_for_function('window.__printed===1')
            page.screenshot(path=str(OUT/'sheet-preview.png'))
            parity=page.evaluate('''()=>{
              const svg=document.querySelector('#scoreSvg');
              const original=[...svg.querySelectorAll('.score-page-content')].map(n=>n.innerHTML);
              window.dispatchEvent(new Event('beforeprint'));
              const copies=[...document.querySelectorAll('#printPages .score-page-content')];
              const clean=node=>{const copy=node.cloneNode(true),texts=[...node.querySelectorAll('text')],clones=[...copy.querySelectorAll('text')];for(let i=0;i<texts.length;i++){const style=getComputedStyle(texts[i]);for(const key of ['font-family','font-size','font-weight','font-style','letter-spacing'])clones[i].style.setProperty(key,style.getPropertyValue(key),'important')}copy.querySelectorAll('.playhead,.playhead-bg').forEach(n=>n.remove());copy.querySelectorAll('[id]').forEach(n=>n.removeAttribute('id'));copy.removeAttribute('id');return copy.outerHTML};
              const result={pages:copies.length,equal:JSON.stringify([...svg.querySelectorAll('.score-page-content')].map(clean))===JSON.stringify(copies.map(clean)),credits:document.querySelector('#printPages .song-credits').textContent,previewUnchanged:JSON.stringify(original)===JSON.stringify([...svg.querySelectorAll('.score-page-content')].map(n=>n.innerHTML))};
              window.dispatchEvent(new Event('afterprint'));return result;
            }''')
            assert parity['equal'],parity
            assert parity['previewUnchanged'];assert parity['credits']=='Nhạc: ANHTUtran\nLời: Người viết lời'
            pdf=OUT/'sheet-info.pdf';page.pdf(path=str(pdf),format='A4',print_background=True)
            document=pymupdf.open(pdf);assert len(document)==parity['pages']
            text=''.join(pg.get_text() for pg in document)
            for phrase in ['Bản nhạc thử','Piano và giọng hát','ANHTUtran','Người viết lời','=100']:assert phrase in text,phrase
            for i,pg in enumerate(document):pg.get_pixmap(matrix=pymupdf.Matrix(1,1)).save(OUT/f'pdf-page-{i+1}.png')
            assert req(f'/sessions/{sid}')['project']==saved
            checks.append('PDF button invokes print; actual PDF has preview page count and Vietnamese title/subtitle/credits; no export write')
            assert not errors,errors
            browser.close()
        (OUT/'verification.json').write_text(json.dumps({'checks':checks,'heading':heading,'margins':margins,'pageErrors':errors,'pdfPages':len(document),'parity':parity,'realSessionWrites':0},ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps(checks,ensure_ascii=False))
    finally:req('/sessions/'+sid,'DELETE')

if __name__=='__main__':main()
