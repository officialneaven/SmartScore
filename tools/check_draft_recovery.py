"""Real IndexedDB and editor recovery, using a disposable session on port 8768."""
import json
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from tools.check_composite_audio_flow import request, fixture_project, upload_fixture_audio

BASE='http://localhost:8768'
OUT=Path('local_data/qa/recovery-2026-11-29')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    sid=request(BASE,'/api/sessions','POST',{'name':'Disposable recovery test'})['id']
    errors=[]
    try:
        project=fixture_project({});project['id']=sid
        project['source']['sha256']=upload_fixture_audio(BASE,sid)
        project['project']['chords']=[{'id':'old-C','symbol':'C','startSample':0}]
        request(BASE,f'/api/sessions/{sid}/project','PUT',project)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            page=browser.new_page(viewport={'width':1600,'height':1100})
            page.on('pageerror',lambda e:errors.append(str(e)))
            def instrument(route):
                response=route.fetch()
                route.fulfill(response=response,body=response.text().replace('const state={','window.__qa={get state(){return state},get projectDrafts(){return projectDrafts},saveProject,pushCommand};const state={',1))
            page.route(re.compile(re.escape(BASE)+r'/(?:\?.*)?$'),instrument)
            url=BASE+'/?embed=1#/sessions/'+sid
            page.goto(url);page.wait_for_function('() => window.__qa?.state.project && !window.__qa.state.sessionLoading')
            # Actual browser transactions: stale ACK must preserve newer edits; other tabs are separate.
            storage=page.evaluate('''async()=>{
              const Drafts=window.ScoreDraftStore,a=new Drafts({database:'RecoveryQA',clientId:'A'}),b=new Drafts({database:'RecoveryQA',clientId:'B'});
              const p={source:{sha256:'hash',sampleRate:8000},notes:[]};
              const one=await a.capture('qa',p,1);p.notes.push({id:'newer'});await a.capture('qa',p,1);await b.capture('qa',p,1);
              await a.acknowledge(one,2);let rows=await a.list('qa');
              if(rows.length!==2||rows.find(r=>r.clientId==='A').project.notes.length!==1||rows.find(r=>r.clientId==='A').baseRevision!==2)throw Error('stale ACK lost draft');
              const own=rows.find(r=>r.clientId==='A');await a.discard(one);if((await a.list('qa')).length!==2)throw Error('old discard deleted new draft');
              await a.discard(own);rows=await a.list('qa');if(rows.length!==1||rows[0].clientId!=='B')throw Error('cross-tab deletion');
              return ['newer edit survives ACK','base revision advances','other tab isolated','stale discard safe'];
            }''')
            # Fix legacy chord, then a second save: reproduce the reported sequence through the API.
            current=request(BASE,f'/api/sessions/{sid}')['project']
            request(BASE,f'/api/sessions/{sid}/commands','POST',{'expectedRevision':current['revision'],'commandId':'qa-insert',
                'command':{'type':'insert_chord_slot','payload':{'chordId':'old-C','side':'right','symbol':'G'}}})
            page.reload();page.wait_for_function('() => window.__qa?.state.project && !window.__qa.state.sessionLoading')
            assert page.evaluate('window.__qa.saveProject()')
            # Force a server validation error. Save must retain the edit locally.
            def reject(route):route.fulfill(status=422,content_type='application/json',body=json.dumps({'detail':'QA blocked save'}))
            pattern=re.compile(re.escape(BASE)+rf'/api/sessions/{sid}/commands$')
            page.route(pattern,reject)
            page.evaluate("window.__qa.pushCommand('QA pitch',()=>window.__qa.state.project.notes[0].midi=59)")
            page.wait_for_function("() => document.querySelector('#saveStatus').dataset.state==='error'")
            assert 'nháp' in page.locator('#saveStatus').inner_text()
            rows=page.evaluate(f"window.__qa.projectDrafts.list('{sid}')")
            assert rows and rows[0]['project']['notes'][0]['midi']==59
            page.unroute(pattern,reject)
            page.reload();page.wait_for_function("() => document.querySelector('#draftRecovery').textContent.includes('Đã khôi phục')")
            assert page.evaluate('window.__qa.state.project.notes[0].midi')==59
            page.screenshot(path=str(OUT/'recovered-draft.png'))
            page.get_by_role('button',name='Lưu bản phục hồi',exact=True).click()
            page.wait_for_function("() => document.querySelector('#draftRecovery').hidden")
            assert request(BASE,f'/api/sessions/{sid}')['project']['notes'][0]['midi']==59
            assert page.evaluate(f"window.__qa.projectDrafts.list('{sid}')")==[]
            # A stale revision cannot overwrite the accepted score on reopen.
            page.evaluate(f"window.__qa.projectDrafts.capture('{sid}',window.__qa.state.project,0)")
            page.reload();page.wait_for_function("() => !document.querySelector('#draftRecovery').hidden")
            assert page.get_by_role('button',name='Khôi phục bản nháp',exact=True).is_disabled()
            assert 'không tự ghi đè' in page.locator('#draftRecovery').inner_text()
            assert not errors,errors
            browser.close()
        report={'storage':storage,'editor':['legacy chord insert then save','422 retains draft','reload recovers B3','save clears acknowledged draft','stale recovery blocked'], 'pageErrors':errors,'realSessionWrites':0}
        (OUT/'draft-recovery.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False))
    finally:request(BASE,f'/api/sessions/{sid}','DELETE')

if __name__=='__main__':main()
