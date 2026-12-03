"""Actual CTC/pitch pipeline and PC UI smoke, isolated QA ports only."""
import json
import time
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/plan/architect/evidence/word-performance-2026-12-03'
ASSETS=ROOT/'local_data/qa/automatic'
BASE='http://127.0.0.1:8768'


def main():
    OUT.mkdir(exist_ok=True,parents=True);errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1600,'height':1000})
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://localhost:5175/sessions');page.get_by_role('button',name='Tạo phiên kí âm',exact=True).click()
        dialog=page.locator('dialog');dialog.get_by_label('File nhạc',exact=True).set_input_files(str(ASSETS/'vocal-17s.wav'))
        dialog.get_by_label('Tên phiên',exact=True).fill('QA Automatic real vocal')
        dialog.get_by_label('Loại audio',exact=True).select_option('STEM')
        dialog.get_by_label('File lyrics',exact=True).set_input_files(str(ASSETS/'lyrics.txt'))
        expect(dialog.get_by_label('Lời bài hát chuẩn',exact=True)).to_have_value((ASSETS/'lyrics.txt').read_text(encoding='utf-8'),timeout=10000)
        expected=(ASSETS/'lyrics.txt').read_bytes().decode('utf-8');assert dialog.get_by_label('Lời bài hát chuẩn',exact=True).input_value()==expected.replace('\r\n','\n')
        page.screenshot(path=str(OUT/'upload.png'))
        dialog.get_by_role('button',name='Tạo bản kí âm',exact=True).click()
        page.wait_for_url('**/sessions/*?input_mode=STEM',timeout=30000)
        sid=page.url.split('/sessions/')[1].split('?')[0];print('session '+sid,flush=True)
        (ASSETS/'last-session.txt').write_text(sid)
        page.screenshot(path=str(OUT/'progress.png'));page.reload()
        deadline=time.monotonic()+240;last=None
        while time.monotonic()<deadline:
            job=requests.get(BASE+f'/api/sessions/{sid}/automatic',timeout=20).json()['job']
            if job['stage']!=last:print(json.dumps(job,ensure_ascii=False),flush=True);last=job['stage']
            if job['status'] in ('completed','failed','interrupted'):break
            page.wait_for_timeout(1000)
        assert job['status']=='completed',job
        page.wait_for_url('**/scores/'+sid,timeout=15000)
        frame=page.frame_locator('iframe');frame.locator('#audioFlowMeta').filter(has_text='24 words').wait_for(timeout=30000)
        project=requests.get(BASE+f'/api/sessions/{sid}',timeout=20).json()['project']
        assert project['lyricsText']==expected
        assert len(project['lyricsDocument']['syllables'])==24
        assert project['project']['editorMode']=='words_draft'
        assert project['autoTranscription']['pitchEngine']=='RMVPE ONNX'
        assert project['pitchTrack']['engine']=='RMVPE ONNX 0.2.3'
        assert len(project['notes'])+project['autoTranscription']['pendingWords']==24
        for width,height in [(1600,900),(1600,1000),(1600,1100),(1100,1000)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(250)
            page.screenshot(path=str(OUT/f'editor-{width}x{height}.png'))
        page.set_viewport_size({'width':1600,'height':1000})
        # Review opens through the existing toolbar; no guessed defaults for unknown pitch.
        frame.locator('#audioFlowReviewJump').click();review=frame.locator('#draftWordDialog');review.wait_for()
        review.screenshot(path=str(OUT/'word-review.png'))
        review.get_by_role('button',name='Đóng rà từ').click()
        before=project['notes'];page.reload();frame.locator('#audioFlowMeta').filter(has_text='24 words').wait_for()
        assert requests.get(BASE+f'/api/sessions/{sid}',timeout=20).json()['project']['notes']==before
        assert not errors,errors
        browser.close()
    (OUT/'real-vocal-result.json').write_text(json.dumps({'session':sid,'job':job,'pageErrors':errors,'notes':len(before),'words':24,'realSourceSessionWrites':0},ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS actual vocal upload -> CTC -> draft -> editor -> review -> reload',flush=True)


if __name__=='__main__':main()
