"""Read-only browser regression using an intercepted session snapshot."""
import argparse
import json
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fail-first', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.snapshot.read_text(encoding='utf-8'))
    project = data if 'notes' in data else data['project']
    html = (ROOT / 'index.html').read_text(encoding='utf-8')
    marker = 'function mapLyrics(commit=true,options={}){'
    assert html.count(marker) == 1, 'Alignment instrumentation target changed'
    # Count actual calls without changing alignment behavior or exposing app state.
    html = html.replace('function mapLyrics(commit=true,options={}){',
                        'function mapLyrics(commit=true,options={}){console.count("audit-alignment");')
    errors, alignments, writes, console_errors = [], [], [], []
    failed_request = False
    with sync_playwright() as engine:
        browser = engine.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('console', lambda message: alignments.append(message.text)
                if message.text.startswith('audit-alignment:') else None)
        def capture_console(message):
            if message.type == 'error':
                expected_failure = args.fail_first and (
                    'Audit temporary failure' in message.text or 'status of 503' in message.text)
                if not expected_failure:
                    console_errors.append(message.text)
        page.on('console', capture_console)

        def intercept(route):
            nonlocal failed_request
            path = urlparse(route.request.url).path
            if path.startswith('/static/assets/'):
                asset = ROOT / path.lstrip('/').replace('static/', '', 1)
                if asset.is_file():
                    return route.fulfill(path=str(asset))
                return route.fulfill(status=404)
            if route.request.method != 'GET':
                writes.append(path)
                return route.fulfill(json={'id': 'audit-session', 'project': project})
            if path == '/api/sessions/audit-session':
                if args.fail_first and not failed_request:
                    failed_request = True
                    return route.fulfill(status=503, json={'detail': 'Audit temporary failure'})
                return route.fulfill(json={'id': 'audit-session', 'name': 'Audit',
                                           'project': project, 'inputs': {}})
            if path.startswith('/api/'):
                return route.fulfill(json={'sessions': [{'id': 'audit-session', 'name': 'Audit'}]})
            return route.fulfill(body=html, content_type='text/html')

        page.route('**/*', intercept)
        started = time.monotonic()
        page.goto('http://audit.local/#/sessions/audit-session')
        if args.fail_first:
            page.wait_for_function("document.body.dataset.sessionScreen === 'home'")
            assert page.locator('#sessionLoadingScore').get_attribute('aria-busy') == 'false'
            page.locator('.session-card button').first.click()
        page.locator('#audioNoteEvents button').first.wait_for(state='attached')
        page.wait_for_function("document.querySelectorAll('#audioNoteEvents button').length === "
                               + str(len(project['notes'])))
        elapsed = time.monotonic() - started
        label_drift = page.evaluate('''() => {
            const host = document.querySelector('#audioRollContent').getBoundingClientRect();
            return Math.max(...[...document.querySelectorAll('.audio-pitch-label')].map(label =>
                Math.abs(label.getBoundingClientRect().top - host.top - parseFloat(label.style.top))));
        }''')
        assert label_drift < 1, f'Pitch labels drifted by {label_drift}px'
        page.screenshot(path=str(args.output / 'notation.png'))
        page.locator('#mainTabTranscription').click()
        page.locator('#scoreSvg').wait_for(state='visible')
        page.screenshot(path=str(args.output / 'transcription.png'))
        page.locator('#mainTabNotation').click()
        page.locator('#audioFlowPage').wait_for(state='visible')
        result = {'fixture': str(args.snapshot), 'noteCount': len(project['notes']),
                  'loadSeconds': round(elapsed, 3), 'alignmentCalls': len(alignments),
                  'pageErrors': errors, 'interceptedWrites': writes,
                  'consoleErrors': console_errors, 'mode': 'mock-session-without-audio',
                  'pitchLabelDriftPx': label_drift,
                  'recoveredFrom503': failed_request,
                  'twoTabsVisible': True}
        (args.output / 'browser.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        browser.close()
        assert not errors, errors
        assert not console_errors, console_errors
        assert len(alignments) <= 1, 'Opening/rendering repeatedly realigns the lyrics'
        print(json.dumps(result))


if __name__ == '__main__':
    main()
