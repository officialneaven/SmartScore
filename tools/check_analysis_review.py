import sys,json,re,copy
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from tools.check_reonset import request
from tools.test_analysis_review import AnalysisReviewTest
from chord_candidates import build_candidates
from playwright.sync_api import sync_playwright
p=AnalysisReviewTest().fixture();p['id']=sid=request('/api/sessions','POST',json={'name':'QA pitch fragments and chord candidates'})['id'];p['revision']=1
p['source'].update(duration=10,name='QA vocal.wav');p['project'].update(title='QA fragments',meter='4/4');p['analysis']['meter']='4/4';p['lyricsText']='Không';p['lyricsDocument'].update(rawSource='Không',phrases=[],sections=[],cues=[])
report={'sampleRate':44100,'sourceHash':'fixture','engine':'test','segments':[{'startSample':44100,'endSample':132300,'rawSymbol':'D:min7'},{'startSample':132300,'endSample':220500,'rawSymbol':'G:min7'}]}
p['project']['chords']=build_candidates(p,report)[0]
request(f'/api/sessions/{sid}/project','PUT',json=p)
request(f'/api/sessions/{sid}/commands','POST',json={'expectedRevision':1,'commandId':'qa-quarantine','command':{'type':'review_pitch_events','payload':{'action':'quarantine'}}})
errors=[]
with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1600,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print('console',m.text,flush=True) if m.type=='error' else None);page.set_default_timeout(10000)
 page.goto('http://localhost:5175/scores/'+sid);frame=page.frame_locator('iframe');frame.locator('#audioSessionMenu').wait_for()
 frame.locator('.chord-chip.needs-review').first.wait_for(timeout=10000);assert frame.locator('.chord-chip.needs-review').count()==2
 frame.locator('#audioSessionMenu').click();frame.get_by_role('menuitem',name='Mảnh cao độ cần rà · 1',exact=True).click()
 assert frame.locator('#pitchEvidencePanel').is_visible()
 page.screenshot(path=str(root/'local_data/qa/pitch-fragments.png'))
 frame.get_by_role('button',name='Giữ làm nốt',exact=True).click()
 frame.get_by_text('Không có mảnh cao độ đang chờ rà.',exact=True).wait_for()
 assert not errors,errors
 after=request('/api/sessions/'+sid)['project'];assert len(after['notes'])==3;assert after['pitchEvidence']==[]
 assert len(after['project']['chords'])==2 and all(c['needs_review'] for c in after['project']['chords'])
 browser.close()
print(json.dumps({'sessionId':sid,'pageErrors':errors,'candidateChords':2,'restoreAndReload':True}))
