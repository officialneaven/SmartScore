"""Read-only verification of the authorized batch; audio playback changes no score."""
import json
import sys
import time
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1];RUN=ROOT/'local_data/batch-rerun-2026-12-02'


def main():
    manifest=json.loads((RUN/'manifest.json').read_text(encoding='utf-8'));checks=[];errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1600,'height':1000})
        page.on('pageerror',lambda e:errors.append(str(e)))
        for entry in manifest['entries']:
            if entry['status']!='completed':continue
            sid=entry['sessionId'];response=requests.get('http://127.0.0.1:8769/api/sessions/'+sid,timeout=30);response.raise_for_status();p=response.json()['project']
            words=p['lyricsDocument']['syllables'];spoken=[w for w in words if w.get('kind')!='PLACEHOLDER'];notes=p['notes']
            assert len(notes)+sum(not w.get('attachedNoteIds') for w in spoken)==len(spoken)
            ordered=sorted(notes,key=lambda n:n['startSample']);assert all(a['endSample']<=b['startSample'] for a,b in zip(ordered,ordered[1:]))
            ids=[w['attachedNoteIds'][0] for w in spoken if w.get('attachedNoteIds')];assert len(ids)==len(set(ids))==len(notes)
            assert set(ids)=={n['id'] for n in notes}
            if not entry['new']:
                before=json.loads((RUN/'backups'/(sid+'-project.json')).read_text(encoding='utf-8'))
                for key in ('source','lyricsText','timelineShiftSamples','scoreAudioOffsetSamples'):assert p.get(key)==before.get(key),key
                for key in ('chords','barTags','tempoMap'):assert p['project'].get(key)==before['project'].get(key),key
                assert [(w['id'],w['text']) for w in words]==[(w['id'],w['text']) for w in before['lyricsDocument']['syllables']]
            page.goto('http://localhost:5174/scores/'+sid);f=page.frame_locator('iframe');f.locator('#audioFlowMeta').filter(has_text=str(len(notes))+' notes').wait_for(timeout=30000)
            deadline=time.monotonic()+60
            while f.locator('#audio').evaluate('(a)=>a.readyState')<2 and time.monotonic()<deadline:page.wait_for_timeout(300)
            assert f.locator('#audio').evaluate('(a)=>a.readyState')>=2
            page.wait_for_timeout(1500)
            f.locator('#audioFlowWave').click(position={'x':200,'y':40});page.keyboard.press('Space');page.wait_for_timeout(400)
            assert f.locator('#audio').evaluate('(a)=>!a.paused&&a.currentTime>0');page.keyboard.press('Space')
            f.locator('#audioFlowReviewJump').click();dialog=f.locator('#draftWordDialog');dialog.wait_for();dialog.get_by_role('button',name='Đóng rà từ').click()
            page.screenshot(path=str(RUN/(sid+'-editor.png')))
            after=requests.get('http://127.0.0.1:8769/api/sessions/'+sid,timeout=30).json()['project'];assert after['revision']==p['revision'];assert after['notes']==notes
            checks.append({'name':entry['name'],'sessionId':sid,'revision':p['revision'],'words':len(spoken),'tokens':len(words),'notes':len(notes),'pending':entry['pendingWords'],'review':entry['reviewWords'],'audioDecoded':True,'playback':True,'editorReviewDialog':True,'readonly':True})
            print(entry['name']+' verified: audio, notes, pending, preserved data',flush=True)
        assert not errors,errors;browser.close()
    skipped=manifest['skipped'][0];p=requests.get('http://127.0.0.1:8769/api/sessions/'+skipped['id'],timeout=30).json()['project']
    before=json.loads((RUN/'backups'/(skipped['id']+'-project.json')).read_text(encoding='utf-8'));assert p==before
    report={'checks':checks,'skippedUnchanged':skipped,'pageErrors':errors,'verificationWrites':0}
    (RUN/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Verification completed',flush=True)


if __name__=='__main__':main()
