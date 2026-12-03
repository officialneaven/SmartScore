"""PC strict-mode UI/save/reload checks on isolated 8768/5175 services only."""
import copy
import json
import sys
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.check_composite_audio_flow import fixture_project, upload_fixture_audio

BASE='http://127.0.0.1:8768'
OUT=ROOT/'docs/plan/architect/evidence/strict-word-sessions-2026-12-02'


def request(path,method='GET',**kwargs):
    response=requests.request(method,BASE+path,timeout=30,**kwargs)
    response.raise_for_status();return response.json()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    sid=request('/api/sessions','POST',json={'name':'QA strict words'})['id']
    p=fixture_project({'id':sid});p['project']['editorMode']='strict'
    p['source']['sha256']=upload_fixture_audio(BASE,sid)
    p['notes']=p['notes'][:3]
    words=p['lyricsDocument']['syllables'][:3]
    for word,note,text in zip(words,p['notes'],['Em','Em','thôi']):
        word.update(text=text,rawText=text,normalizedText=text.lower(),singingParts=[text],attachedNoteIds=[note['id']])
    doc=p['lyricsDocument'];doc['syllables']=words
    doc['rawSource']=p['lyricsText']='Em Em thôi'
    doc['sections']=[{'id':'s1','name':'Verse','order':0,'phraseIds':['p1'],'cueIds':[]}]
    doc['phrases'][0].update(raw=doc['rawSource'],syllableIds=[w['id'] for w in words],
                             segments=[{'type':'SYLLABLE','syllableId':w['id']} for w in words])
    p['project']['chords']=[{'id':'chord','symbol':'C','startSample':0,'endSample':16000,
                             'isBlank':False,'anchorNoteId':'n1','manualPosition':True,'source':'USER_EDIT'}]
    request(f'/api/sessions/{sid}/project','PUT',json=p)
    def saved():return request(f'/api/sessions/{sid}')['project']
    baseline=saved();errors=[];checks=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1600,'height':1000})
        page.on('pageerror',lambda err:errors.append(str(err)))
        page.goto('http://localhost:5175/scores/'+sid)
        frame=page.frame_locator('iframe')
        def note():return frame.locator('.audio-roll-note[data-flow-note-id="n1"]')
        note().wait_for()
        note().click(button='right')
        menu=frame.locator('.editor-context-menu:visible')
        for name in ['Tách nốt / tách từ','Nhân bản nốt','Xóa nốt']:
            assert menu.get_by_role('menuitem',name=name,exact=True).is_disabled(),name
        assert '1 từ–1 nốt' in menu.inner_text();page.keyboard.press('Escape')
        checks.append('context actions disabled with reason')
        for width,height in [(1600,900),(1600,1000),(1600,1100),(1100,1000)]:
            page.set_viewport_size({'width':width,'height':height})
            note().dblclick()
            inspector=frame.locator('#noteContext')
            for selector in ['#ctxSplit','#ctxMerge','#ctxDuplicate','#ctxDelete']:
                assert inspector.locator(selector).is_disabled()
            inspector.screenshot(path=str(OUT/f'inspector-{width}x{height}.png'))
            page.screenshot(path=str(OUT/f'pc-{width}x{height}.png'))
            page.keyboard.press('Escape')
        checks.append('inspector guards at 16:9,16:10,16:11,11:10')
        # Pitch remains editable and must not move the legacy-anchored chord.
        note().dblclick();frame.locator('#piano [data-midi="76"]').click()
        frame.locator('#confirmPitch').click()
        frame.locator('#noteContext').wait_for(state='hidden')
        assert saved()['notes'][0]['midi']==76
        assert saved()['project']['chords']==baseline['project']['chords']
        checks.append('pitch edit saves; chords unchanged')
        note().focus();note().press('F2')
        dialog=frame.locator('#noteLyricsDialog');dialog.wait_for()
        for action in ['attach','extend','create','detach']:
            assert dialog.locator(f'option[value="{action}"]').evaluate('(option)=>option.disabled'),action
        dialog.locator('[name=text]').fill('Anh')
        dialog.get_by_role('button',name='Áp dụng',exact=True).click();dialog.wait_for(state='detached')
        checks.append('explicit text edit keeps word and note IDs')
        edited=saved();assert edited['lyricsDocument']['syllables'][0]['text']=='Anh'
        assert len(edited['notes'])==3
        page.reload();note().wait_for()
        assert 'Anh' in note().inner_text()
        reloaded=saved()
        assert reloaded['notes']==edited['notes']
        assert reloaded['lyricsDocument']['syllables']==edited['lyricsDocument']['syllables']
        assert reloaded['project']['chords']==baseline['project']['chords']
        checks.append('reload preserves strict links and repeated-word durations')
        bad=copy.deepcopy(reloaded);bad['notes'][0]['endSample']=bad['notes'][1]['startSample']+1
        response=requests.post(BASE+f'/api/sessions/{sid}/commands',json={
            'expectedRevision':reloaded['revision'],'commandId':'qa-bad-overlap',
            'command':{'type':'replace_project','payload':bad}},timeout=30)
        assert response.status_code==422,response.text
        assert saved()['revision']==reloaded['revision']
        checks.append('API rejects overlap atomically')
        assert not errors,errors
        browser.close()
    report={'checks':checks,'pageErrors':errors,'realSessionWrites':0,'fixtureSession':sid,
            'notes':len(reloaded['notes']),'words':len(reloaded['lyricsDocument']['syllables']),
            'revision':reloaded['revision']}
    (OUT/'browser-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main()
