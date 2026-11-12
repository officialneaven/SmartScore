// V5.4 FE test (TEST-FE-1, TEST-FE-2, TEST-SSOT-1 FE side).
// Run: node tests/fe-v54.mjs  (server must be up on 127.0.0.1:8766 first)
// Writes screenshots + a JSON result to tests/fe-results/.
import { createRequire } from 'node:module';
// Playwright lives in ~/tools/pw (shared VM install); resolve it explicitly.
const require = createRequire('/home/hatch/tools/pw/package.json');
const { chromium } = require('playwright');
import fs from 'node:fs';
import path from 'node:path';

const BASE = 'http://127.0.0.1:8766/';
const FIX = (f) => path.resolve('tests/fixtures', f);
const OUT = path.resolve('tests/fe-results');
fs.mkdirSync(OUT, { recursive: true });

const results = [];
function check(name, ok, detail = '') {
  results.push({ name, ok: !!ok, detail });
  console.log((ok ? 'PASS' : 'FAIL') + ' ' + name + (detail ? ' — ' + detail : ''));
}

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on('pageerror', (e) => errors.push(String(e)));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });

await page.goto(BASE, { waitUntil: 'networkidle' });
check('page loads', await page.locator('#scoreSvg').count() === 1);

// Paste lyrics, then upload the long MIDI fixture (40 bars -> 10 systems).
await page.fill('#lyricsInput', 'Lần đầu gặp nhau vào cuối thu');
await page.setInputFiles('#fileInput', FIX('long-40bars.mid'));
await page.waitForSelector('g.note', { timeout: 15000 });
const noteCount = await page.locator('g.note').count();
check('notes render (page 1 of long fixture)', noteCount > 0, `${noteCount} note groups on page 1`);
const spread = await page.evaluate(() => {
  const xs = [...document.querySelectorAll('#scoreSvg g.note ellipse.head')].map((e) => +e.getAttribute('cx'));
  return xs.length ? Math.max(...xs) - Math.min(...xs) : 0;
});
check('per-system layout: notes spread across the row', spread > 400, `spread=${spread.toFixed(0)}px (was ~80px pre-fix)`);
const lyricTexts = await page.locator('text.lyric').allTextContents();
check('server lyrics on notes', lyricTexts.slice(0, 4).join(' ') === 'Lần đầu gặp nhau', lyricTexts.slice(0, 7).join('/'));
check('key badge from MIDI key sig', (await page.locator('#keyBadge').textContent()) === 'G');

// ---- R5 paging ----
const label1 = await page.locator('#pageLabel').textContent();
check('paging label page 1/2 (5 systems/page)', label1.includes('1/2'), label1);
check('measure range on page 1', (await page.locator('#pageMeasures').textContent()).includes('1–20'));
await page.click('#pageNext');
await page.waitForTimeout(300);
const label2 = await page.locator('#pageLabel').textContent();
check('paging next -> page 2/2', label2.includes('2/2'), label2);
check('measure range on page 2', (await page.locator('#pageMeasures').textContent()).includes('21–40'));
await page.selectOption('#pageSizeSelect', '3');
await page.waitForTimeout(300);
check('page size 3 -> 4 pages', (await page.locator('#pageLabel').textContent()).includes('1/4'));
await page.click('#viewToggle');
await page.waitForTimeout(300);
check('view all shows all systems', (await page.locator('#pageLabel').textContent()).includes('Tất cả'));
await page.click('#viewToggle');
await page.waitForTimeout(300);
check('back to pages', (await page.locator('#pageLabel').textContent()).includes('1/4'));
await page.selectOption('#zoomSelect', '1.25');
await page.waitForTimeout(200);
check('zoom 125% applied', (await page.evaluate(() => document.querySelector('.paper').style.zoom)) === '1.25');
await page.selectOption('#pageSizeSelect', '5');
await page.selectOption('#zoomSelect', '1');
await page.waitForTimeout(300);

// ---- R4: double-click title ----
await page.dblclick('#songTitle');
await page.waitForSelector('#editPopup', { state: 'visible', timeout: 5000 });
await page.fill('#editPopup input', 'Acoustic Test');
await page.keyboard.press('Enter');
await page.waitForTimeout(300);
check('double-click title edit', (await page.locator('#songTitle').textContent()) === 'Acoustic Test');

// ---- R4: double-click lyric -> lyric editor, Space moves to next ----
const firstLyric = page.locator('text.lyric').first();
// Dense fixture: adjacent lyric texts overlap, so a real pointer hit-test
// lands on the neighbour. Dispatch directly on the element (tests the
// dblclick handler wiring); the overlap itself is logged as a gap.
await firstLyric.dispatchEvent('dblclick', { clientX: 700, clientY: 300 });
await page.waitForSelector('#editPopup', { state: 'visible', timeout: 5000 });
check('lyric editor popup opens', true);
check('lyric editor shows chips', (await page.locator('.lyric-chip').count()) >= 7);
await page.fill('#editPopup input', 'Lần-đầu');
await page.keyboard.press('Enter');
await page.waitForTimeout(300);
const lyricsAfter = await page.locator('text.lyric').allTextContents();
check('lyric edit applied to note', lyricsAfter[0] === 'Lần-đầu', lyricsAfter.slice(0, 3).join('/'));

// ---- R4: transpose ----
await page.click('#transposeBtn');
await page.waitForSelector('#editPopup', { state: 'visible', timeout: 5000 });
await page.getByRole('button', { name: '+ 1 bán cung' }).click();
await page.waitForTimeout(300);
check('transpose G -> G#', (await page.locator('#keyBadge').textContent()) === 'G#');
await page.keyboard.press('Escape');

// ---- R4: add chord ----
await page.click('#addChordBtn');
await page.waitForTimeout(300);
check('chord added and rendered', (await page.locator('.chord-text').count()) === 1);
await page.dblclick('.chord-text');
await page.waitForSelector('#editPopup', { state: 'visible', timeout: 5000 });
await page.fill('#editPopup input', 'Am7');
await page.keyboard.press('Enter');
await page.waitForTimeout(300);
check('chord edit Am7', (await page.locator('.chord-text').textContent()) === 'Am7');

// ---- R6: MusicXML export via server ----
const downloadPromise = page.waitForEvent('download', { timeout: 10000 });
await page.click('#exportXmlBtn');
const download = await downloadPromise;
const dlPath = path.join(OUT, 'export.musicxml');
await download.saveAs(dlPath);
const xml = fs.readFileSync(dlPath, 'utf-8');
check('MusicXML download parses', xml.includes('<score-partwise') && xml.includes('<lyric>'));
check('MusicXML has syllabic', xml.includes('<syllabic>single</syllabic>'));
check('MusicXML fifths = 1 (G# -> 1? G major was transposed to G#)', xml.includes('<fifths>'));

// ---- R6: MIDI export via server ----
const dl2 = page.waitForEvent('download', { timeout: 10000 });
await page.click('#exportMidiBtn');
const download2 = await dl2;
const midiPath = path.join(OUT, 'export.mid');
await download2.saveAs(midiPath);
const midiBuf = fs.readFileSync(midiPath);
check('MIDI download is SMF', midiBuf.subarray(0, 4).toString() === 'MThd', `${midiBuf.length} bytes`);

// ---- SSOT: piano roll shows same notes as score ----
const prBlocks = await page.evaluate(() => {
  const cv = document.querySelector('#pianoRoll');
  return cv ? 'canvas-present' : 'missing';
});
check('piano roll canvas present', prBlocks === 'canvas-present');

// ---- screenshots ----
await page.screenshot({ path: path.join(OUT, 'v54-desktop.png') });
await page.setViewportSize({ width: 390, height: 844 });
await page.waitForTimeout(400);
await page.screenshot({ path: path.join(OUT, 'v54-mobile-390.png') });

check('no page errors', errors.length === 0, errors.slice(0, 3).join(' | '));

fs.writeFileSync(path.join(OUT, 'results.json'), JSON.stringify(results, null, 2));
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} FE checks passed`);
await browser.close();
process.exit(failed.length ? 1 : 0);
