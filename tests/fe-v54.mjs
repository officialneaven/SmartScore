// V5.4 FE test (TEST-FE-1, TEST-FE-2, TEST-SSOT-1 FE side).
// Run: node tests/fe-v54.mjs  (server must be up on 127.0.0.1:8766 first)
// Writes screenshots + a JSON result to tests/fe-results/.
import { createRequire } from 'node:module';
// Playwright lives in ~/tools/pw (shared VM install); resolve it explicitly.
const require = createRequire('/home/hatch/tools/pw/package.json');
const { chromium } = require('playwright');
import fs from 'node:fs';
import { execSync } from 'node:child_process';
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
const firstLyricBox = await page.locator('text.lyric').first().boundingBox();
// F-18: real pointer dblclick (dispatchEvent hid the drop-target problem).
await page.mouse.dblclick(firstLyricBox.x + firstLyricBox.width / 2, firstLyricBox.y + firstLyricBox.height / 2);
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
await page.waitForTimeout(200);
check('Esc closes transpose popup (F-14)', (await page.evaluate(() => getComputedStyle(document.querySelector('#editPopup')).display)) === 'none');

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

// ---- F-05: drag lyric onto an occupied note -> SWAP, nothing lost ----
const lyricsBeforeDrag = await page.locator('text.lyric').allTextContents();
const dragBoxes = await page.evaluate(() => [...document.querySelectorAll('text.lyric')].slice(0, 2).map((e) => { const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }));
await page.mouse.move(dragBoxes[0].x, dragBoxes[0].y);
await page.mouse.down();
await page.mouse.move(dragBoxes[1].x, dragBoxes[1].y, { steps: 12 });
await page.mouse.up();
await page.waitForTimeout(300);
const lyricsAfterDrag = await page.locator('text.lyric').allTextContents();
check('drag lyric onto occupied note swaps, no syllable lost (F-05)',
  [...lyricsAfterDrag].sort().join('|') === [...lyricsBeforeDrag].sort().join('|'),
  lyricsBeforeDrag.slice(0, 3).join('/') + ' -> ' + lyricsAfterDrag.slice(0, 3).join('/'));
const sylSync = await page.evaluate(() => {
  const pr = window.__ss.project;
  const ids = pr.syllables.map((x) => x.note_id).filter(Boolean);
  const unique = new Set(ids).size === ids.length;
  const match = pr.notes.filter((n) => n.lyric).every((n) => { const x = pr.syllables.find((s) => s.note_id === n.id); return !x || x.text === n.lyric; });
  return unique && match;
});
check('syllables[] stays in sync with note.lyric after drag (F-05)', sylSync);

// ---- F-08: subtitle / credits addable from empty state ----
await page.dblclick('#songSubtitle');
await page.waitForSelector('#editPopup', { state: 'visible', timeout: 5000 });
await page.fill('#editPopup input', 'Phụ đề test');
await page.keyboard.press('Enter');
await page.waitForTimeout(300);
check('subtitle addable from empty placeholder (F-08)', (await page.locator('#songSubtitle').textContent()) === 'Phụ đề test');
await page.dblclick('#songCredits');
await page.waitForSelector('#editPopup', { state: 'visible', timeout: 5000 });
await page.locator('#editPopup input').nth(0).fill('ANHTUtran');
await page.locator('#editPopup input').nth(1).fill('ANHTUtran');
await page.keyboard.press('Enter');
await page.waitForTimeout(300);
check('credits addable from empty placeholder (F-08)', (await page.locator('#songCredits').textContent()).includes('ANHTUtran'));

// ---- R6: MusicXML export via server ----
const downloadPromise = page.waitForEvent('download', { timeout: 10000 });
await page.click('#exportXmlBtn');
const download = await downloadPromise;
const dlPath = path.join(OUT, 'export.musicxml');
await download.saveAs(dlPath);
const xml = fs.readFileSync(dlPath, 'utf-8');
check('MusicXML download parses', xml.includes('<score-partwise') && xml.includes('<lyric>'));
check('MusicXML has syllabic', xml.includes('<syllabic>single</syllabic>'));
check('MusicXML fifths = -4 (G# -> Ab, F-04)', xml.includes('<fifths>-4</fifths>'));

// ---- R6: MIDI export via server ----
const dl2 = page.waitForEvent('download', { timeout: 10000 });
await page.click('#exportMidiBtn');
const download2 = await dl2;
const midiPath = path.join(OUT, 'export.mid');
await download2.saveAs(midiPath);
const midiBuf = fs.readFileSync(midiPath);
check('MIDI download is SMF', midiBuf.subarray(0, 4).toString() === 'MThd', `${midiBuf.length} bytes`);

// ---- F-01: Inspector pitch edit -> server export must still be 200 ----
const firstNoteId = await page.evaluate(() => window.__ss.project.notes[0].id);
const midiOrig = await page.evaluate((id) => window.__ss.project.notes.find((n) => n.id === id).midi, firstNoteId);
await page.locator('g.note ellipse.head').first().click();
await page.waitForSelector('#ipPitch', { timeout: 5000 });
await page.evaluate(() => { const el = document.querySelector('#ipPitch'); el.value = '72'; el.dispatchEvent(new Event('change', { bubbles: true })); el.blur(); });
await page.waitForTimeout(300);
check('Inspector pitch edit applied', (await page.evaluate((id) => window.__ss.project.notes.find((n) => n.id === id).midi, firstNoteId)) === 72);
const expAfterEdit = await page.evaluate(async () => {
  const body = window.__ss.projectToAnalysisResponse();
  const post = (u) => fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then((r) => r.status);
  return [await post('/api/export/midi'), await post('/api/export/musicxml')];
});
check('export MIDI+MusicXML 200 after note edit (F-01)', expAfterEdit[0] === 200 && expAfterEdit[1] === 200, expAfterEdit.join('/'));

// ---- F-20: Undo/Redo has an automated test now ----
await page.keyboard.press('Control+z');
await page.waitForTimeout(300);
check('Ctrl+Z undoes pitch edit (F-20)', (await page.evaluate((id) => window.__ss.project.notes.find((n) => n.id === id).midi, firstNoteId)) === midiOrig);
await page.keyboard.press('Control+y');
await page.waitForTimeout(300);
check('Ctrl+Y redoes pitch edit (F-20)', (await page.evaluate((id) => window.__ss.project.notes.find((n) => n.id === id).midi, firstNoteId)) === 72);
await page.keyboard.press('Control+z');
await page.waitForTimeout(300);

// ---- SSOT: piano roll shows same notes as score ----
const pr = await page.evaluate(() => {
  const st = window.__ss.state;
  const blocks = st._prBlocks || [];
  return { blocks: blocks.length, notes: window.__ss.project.notes.length,
    increasing: blocks.every((b, i, a) => i === 0 || b.x >= a[i - 1].x) };
});
check('piano roll blocks match SSOT notes, x increasing (F-18)', pr.blocks === pr.notes && pr.blocks > 0 && pr.increasing, `${pr.blocks} blocks / ${pr.notes} notes`);

// ---- F-19: lyrics must not overlap horizontally on the same staff row ----
const lyricOverlap = await page.evaluate(() => {
  const boxes = [...document.querySelectorAll('text.lyric')].map((e) => { const r = e.getBoundingClientRect(); return { x0: r.left, x1: r.right, y: Math.round(r.top) }; });
  const rows = {};
  for (const b of boxes) (rows[b.y] = rows[b.y] || []).push(b);
  let bad = 0;
  for (const k in rows) { const arr = rows[k].sort((a, b) => a.x0 - b.x0); for (let i = 1; i < arr.length; i++) if (arr[i].x0 < arr[i - 1].x1 - 1) bad++; }
  return bad;
});
check('lyrics do not overlap horizontally (F-19)', lyricOverlap === 0, `${lyricOverlap} overlapping pairs`);

// ---- F-02: real PDF — >1 A4 page, and an open popup must NOT print ----
const labelBeforePrint = await page.locator('#pageLabel').textContent();
await page.click('#transposeBtn');
await page.waitForSelector('#editPopup', { state: 'visible', timeout: 5000 });
const pdfBuf = await page.pdf({ format: 'A4' });
const pdfPath = path.join(OUT, 'v54-print.pdf');
fs.writeFileSync(pdfPath, pdfBuf);
check('popup reopens after print (F-22)', (await page.evaluate(() => getComputedStyle(document.querySelector('#editPopup')).display)) === 'block');
check('page label restored after print (F-22)', (await page.locator('#pageLabel').textContent()) === labelBeforePrint, `${await page.locator('#pageLabel').textContent()} vs before ${labelBeforePrint}`);
await page.keyboard.press('Escape');
let pdfPages = 0; let pdfText = '';
try { pdfPages = +(execSync(`pdfinfo ${pdfPath}`).toString().match(/Pages:\s*(\d+)/)?.[1] || 0); } catch { pdfPages = (pdfBuf.toString('latin1').match(/\/Type\s*\/Page[^s]/g) || []).length; }
try { pdfText = execSync(`pdftotext ${pdfPath} -`).toString(); } catch { pdfText = ''; }
check('PDF paginates to >1 A4 page (F-02)', pdfPages > 1, `${pdfPages} pages`);
check('open popup is not printed in PDF (F-02)', !pdfText.includes('Giọng và cao độ'), pdfText ? 'popup text absent from PDF text' : 'pdftotext unavailable, skipped text check');

// ---- screenshots ----
await page.screenshot({ path: path.join(OUT, 'v54-desktop.png') });
await page.setViewportSize({ width: 390, height: 844 });
await page.waitForTimeout(400);
const sw = await page.evaluate(() => ({ body: document.body.scrollWidth, doc: document.documentElement.scrollWidth, inner: window.innerWidth }));
check('mobile 390px: no horizontal overflow (F-10)', sw.body <= 390 && sw.doc <= 390, JSON.stringify(sw));
// ---- F-21: sidebar sections must not overlap at 390px (loaded state) ----
// scrollWidth alone cannot catch this (F-10 passed while sidebars overlapped),
// so measure .section bounding boxes pairwise, like the QC2 probe.
const side = await page.evaluate(() => {
  const asides = [...document.querySelectorAll('aside.sidebar')].map((a) => Math.round(a.getBoundingClientRect().height));
  const secs = [...document.querySelectorAll('aside.sidebar .section')].map((s) => { const r = s.getBoundingClientRect(); return { top: r.top + scrollY, bottom: r.bottom + scrollY }; });
  let bad = 0;
  for (let i = 0; i < secs.length; i++) for (let j = i + 1; j < secs.length; j++) if (secs[i].top < secs[j].bottom && secs[j].top < secs[i].bottom) bad++;
  return { asides, bad };
});
check('mobile 390px: sidebar sections do not overlap (F-21)', side.bad === 0, `${side.bad} overlapping pairs; aside heights=${JSON.stringify(side.asides)}`);
check('mobile 390px: sidebars keep full content height (F-21)', side.asides.every((h) => h > 100), JSON.stringify(side.asides));
await page.screenshot({ path: path.join(OUT, 'v54-mobile-390.png') });

check('no page errors', errors.length === 0, errors.slice(0, 3).join(' | '));

fs.writeFileSync(path.join(OUT, 'results.json'), JSON.stringify(results, null, 2));
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} FE checks passed`);
await browser.close();
process.exit(failed.length ? 1 : 0);
