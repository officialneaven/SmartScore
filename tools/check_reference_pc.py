"""Read-only Denoise screenshot/geometry check at the user's four PC ratios."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from tools.check_composite_audio_flow import request

SID='02b7bf72-eae1-4e69-9ec2-5f68c2c668c3'
OUT=Path('local_data/qa/reference-2026-11-28');OUT.mkdir(parents=True,exist_ok=True)
RATIOS=[('16-9',1920,1080),('16-10',1920,1200),('16-11',1600,1100),('11-10',1100,1000),('reference',1874,954),('small-pc',1366,768)]


def main():
    detail=request('http://localhost:8767',f'/api/sessions/{SID}')
    errors=[];blocked=[];results=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1920,'height':1080})
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('console',lambda message:errors.append(message.text) if message.type=='error' else None)
        def protect(route):
            if SID in route.request.url and route.request.method!='GET':
                blocked.append(route.request.url);return route.abort()
            if route.request.url.endswith('/api/sessions/'+SID):return route.fulfill(json=detail)
            route.continue_()
        page.route('**/api/**',protect)
        page.goto(f'http://localhost:5173/notation/scores/{SID}')
        page.frame_locator('iframe').locator('.audio-roll-note').first.wait_for(state='attached')
        frame=page.frames[1]
        frame.wait_for_function('() => !!window.__ss.state.audioBuffer',timeout=60000)
        for name,width,height in RATIOS:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(450)
            frame.evaluate('''() => {let scroll=document.querySelector('#audioRollScroll');scroll.scrollLeft=361;const label=document.querySelector('[data-midi="72"]');if(label)scroll.scrollTop=parseFloat(label.style.top);scroll.dispatchEvent(new Event('scroll'));document.querySelector('#audio').currentTime=6.05}''')
            page.wait_for_timeout(150)
            metrics=frame.evaluate('''() => {
              let bounds={};for(const id of ['audioBarRuler','audioRollScroll','audioChordFlow','audioWaveContent']){const r=document.getElementById(id).getBoundingClientRect();bounds[id]={x:r.x,y:r.y,width:r.width,height:r.height,bottom:r.bottom}}
              const small=[...document.querySelectorAll('body *')].filter(el=>el.getClientRects().length&&[...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())&&parseFloat(getComputedStyle(el).fontSize)<12).map(el=>({id:el.id,size:getComputedStyle(el).fontSize}));
              const clipped=[...document.querySelectorAll('.workspace-view-tabs button')].filter(el=>el.getClientRects().length).filter(el=>{let r=el.getBoundingClientRect();return r.left<0||r.right>innerWidth}).map(el=>el.id);
              return {bounds,small,clipped,innerWidth,innerHeight,overflow:document.documentElement.scrollWidth>innerWidth,notes:window.__ss.project.notes.length,revision:window.__ss.project.revision}
            }''')
            sidebar=page.locator('aside').bounding_box()['width']
            assert sidebar==(64 if name=='11-10' else 256),(name,sidebar)
            assert not metrics['small'] and not metrics['clipped'] and not metrics['overflow'],metrics
            assert metrics['bounds']['audioWaveContent']['bottom']<=metrics['innerHeight'],metrics
            assert metrics['notes']==len(detail['project']['notes'])
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            metrics.update(name=name,width=width,height=height,sidebarWidth=sidebar)
            results.append(metrics);page.screenshot(path=str(OUT/f'pc-{name}.png'))
        assert not errors and not blocked,(errors,blocked)
        browser.close()
    report={'sourceRevision':detail['project']['revision'],'sourceHash':detail['project']['source'].get('sha256'),
            'results':results,'errors':errors,'blockedWrites':blocked,'mobile':'Deferred by user'}
    (OUT/'pc-ratios.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps({'checks':len(results),'errors':errors,'blockedWrites':blocked}))

if __name__=='__main__':main()
