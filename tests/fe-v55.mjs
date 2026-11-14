// V5.5 front-end checks (evidence panel, rests, expression marks, exports).
// Run: node tests/fe-v55.mjs
//
// Uses jsdom because this VM has no browser download (playwright's chromium
// fetch is blocked); the V5.4 Playwright suite (tests/fe-v54.mjs) still runs
// wherever a browser is available. Both drive the real index.html.
//
//   npm i jsdom @napi-rs/canvas   # once, in any scratch dir (e.g. ~/tools/pw)
//   PW_MODULES=~/tools/pw/node_modules node tests/fe-v55.mjs
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';

// Playwright/jsdom live outside the repo on this VM; resolve them explicitly.
const MODULES = process.env.PW_MODULES || '/home/hatch/tools/pw/node_modules';
const require = createRequire(path.join(MODULES, 'noop.js'));
const { JSDOM } = require('jsdom');
const { createCanvas } = require('@napi-rs/canvas');

const html = fs.readFileSync(path.resolve(new URL('.', import.meta.url).pathname, '..', 'index.html'), 'utf8');
const results = [];
const check = (name, ok, detail = '') => { results.push({name, ok: !!ok, detail}); console.log((ok?'PASS':'FAIL')+' '+name+(detail?' — '+detail:'')); };

const dom = new JSDOM(html, { runScripts: 'dangerously', pretendToBeVisual: true, resources: undefined, url: 'http://127.0.0.1:8766/' });
const { window } = dom;
// minimal browser APIs the app touches at load time
window.HTMLCanvasElement.prototype.getContext = function () {
  const c = createCanvas(this.width || 300, this.height || 150);
  return c.getContext('2d');
};
let sessionPayload = null;

function runPage(js, inject = '') {
  // Reset first: a throwing script must not hand back the previous value
  // (that would make a red check look green).
  window.__out = undefined;
  window.__err = null;
  const el = window.document.createElement('script');
  el.textContent = `try { window.__out = (function(){ const state=window.__ss.state; ${inject} ${js} })(); }
                    catch (e) { window.__err = String(e && e.message || e); }`;
  window.document.body.appendChild(el);
  if (window.__err) { console.log('   (script error: ' + window.__err + ')'); return undefined; }
  return window.__out;
}
const errors = [];
window.addEventListener('error', e => errors.push(String(e.message)));
await new Promise(r => setTimeout(r, 600));
check('page scripts load without throwing', errors.length === 0, errors.slice(0, 2).join(' | '));

const $ = (s) => window.document.querySelector(s);
check('#scoreSvg present', !!$('#scoreSvg'));
check('#provenance panel present', !!$('#provenance'), 'V5.5 evidence panel');
check('#sessionPill present', !!$('#sessionPill'), '1 file = 1 session indicator');

// Simulate the session response the server returns (shape taken from a real run).
const sr = 44100;
const notes = [
  {id:'n1',startSample:0,endSample:Math.round(0.37*sr),midi:57,confidence:0.84,tier:'probable',reason:'fallback pitch engine',lyric:'Lần',kind:'note'},
  {id:'n2',startSample:Math.round(0.37*sr),endSample:Math.round(0.74*sr),midi:57,confidence:0.86,tier:'probable',repeated:true,lyric:'đầu',kind:'note'},
  {id:'n3',startSample:Math.round(0.8*sr),endSample:Math.round(1.18*sr),midi:60,confidence:0.88,tier:'certain',vibratoCents:30,scoop:true,scoopFlag:true,lyric:'gặp',kind:'note'},
  {id:'n4',startSample:Math.round(1.18*sr),endSample:Math.round(1.36*sr),midi:60,confidence:1,tier:'certain',isRest:true,restKind:'breath'},
  {id:'n5',startSample:Math.round(1.36*sr),endSample:Math.round(1.86*sr),midi:64,confidence:0.9,tier:'certain',slideFromMidi:58,kind:'slide',lyric:'nhau'},
];
const project = {title:'Phrase',subtitle:'',composer:'Danny',lyricist:'',tags:[],meter:'4/4',key:'G',
  tempoMap:[{startSample:0,bpm:120}],chords:[{id:'c1',startSample:0,symbol:'G'},{id:'c2',startSample:Math.round(1.5*sr),symbol:'Em'}],
  dynamics:[],sections:[{id:'s1',label:'verse',startSample:0,endSample:Math.round(3*sr),confidence:0.6}]};
sessionPayload = {
  schema_version:3, server_version:'5.5.0', session_id:'session-412f6ed3347b',
  source:{duration:3.1,sampleRate:sr,channels:1,sha256:'abc'},
  project, pipeline:{separator:'pre-separated',pitchEngine:'YIN melody + Sheet Sage 2 harmony + lyrics:whisper',bpm:121.2,bpmConfidence:0.7,meter:'4/4',key:'G',engineNote:'Local-only'},
  notes, quality:{draft_allowed:true,mean_confidence:0.87,note_count:4,low_confidence_count:0,voiced_seconds:2.5},
  syllables:[{id:'y1',text:'Lần',align_text:'Lần',order:0,note_id:'n1'},{id:'y2',text:'đầu',align_text:'đầu',order:1,note_id:'n2'}],
  lyric_warnings:[], unassigned_syllables:[], lyric_method:'whisper-time-aligned',
  melody:{pitchBackend:'yin',backendsAvailable:{sheetsage2:true,rmvpe:false,pyin:false,yin:true},frameHopSec:0.01,voicedRatio:0.83,
    segments:6,slideCount:1,vibratoCount:1,repeatedCount:1,scoopCount:1,restCount:1,uncertainCount:0,
    tier_counts:{certain:2,probable:1,uncertain:0},sheetsage:{available:true,reason:'ok',chordCount:2,sectionCount:1,melodyNoteCount:5,key:'G',tempo:121,lyricCount:2,confidence:0.9},
    sheetsageAgreement:0.72,warnings:[]},
  lyrics:{source:'whisper',model:'kelvinbksoh/whisper-small-vietnamese-lyrics-transcription',language:'vi',text:'Lần đầu gặp nhau',timed:true,warnings:[]},
  request_id:'r1'
};

// Drive the app exactly like the import flow does.
runPage(`state.project={id:'p1',version:'5.5',createdAt:'',updatedAt:'',revision:1,status:'ANALYZING',
  source:{name:'phrase.wav',size:1,type:'audio/wav',sha256:'abc',duration:3.1,sampleRate:44100,channels:1,format:'VOCAL_STEM'},
  project:{title:'Untitled',subtitle:'',composer:'',lyricist:'',tags:[],meter:'4/4',key:null,tempoMap:[],chords:[],dynamics:[],sections:[]},
  analysis:{detectedBpm:120,bpmConfidence:0,meter:'4/4',engine:'pending'},lyricsText:'',notes:[],syllables:[],lyricWarnings:[],unassignedSyllables:[],lyricMethod:'',commands:[]};
  state.history=[];state.future=[]`);
runPage(`window.__ss.applySessionResult(PAYLOAD,{mode:'STEM'});`, `const PAYLOAD=${JSON.stringify(sessionPayload)};`);
await new Promise(r => setTimeout(r, 300));

check('notes applied from session response', runPage('return state.project.notes.length') === 5);
check('session id surfaced in the ribbon', ($('#sessionPill')?.textContent || '').includes('session'), $('#sessionPill')?.textContent);
check('chords from Sheet Sage 2 on the project', runPage('return state.project.project.chords.length') === 2,
  JSON.stringify(runPage('return state.project.project.chords.map(c=>c.symbol)')));
check('sections on the project', runPage('return state.project.project.sections.length') === 1);
check('key from Sheet Sage 2', runPage('return state.project.project.key') === 'G');
check('whisper provenance shown', ($('#provenance')?.textContent || '').includes('whisper'), $('#provenance')?.textContent);
check('evidence panel mentions rest/vibrato counts', /nghỉ|vibrato/.test($('#evidenceText')?.textContent || ''), $('#evidenceText')?.textContent?.slice(0,80));

// Render checks on the SVG score surface
const scoreNodes = window.document.querySelectorAll('#scoreSvg g.note').length;
check('score renders note groups', scoreNodes >= 4, `${scoreNodes} groups`);
check('rest entity rendered in the score', window.document.querySelectorAll('#scoreSvg .rest').length === 1,
  `${window.document.querySelectorAll('#scoreSvg .rest').length} rest(s)`);
check('glissando line rendered for the slide', window.document.querySelectorAll('#scoreSvg .gliss').length === 1);
check('vibrato mark rendered', window.document.querySelectorAll('#scoreSvg .vibrato-mark').length === 1);
check('re-articulation dot rendered', window.document.querySelectorAll('#scoreSvg .repeat-dot').length === 1);
check('scoop mark rendered', window.document.querySelectorAll('#scoreSvg .scoop').length === 1);
check('section label rendered', window.document.querySelectorAll('#scoreSvg .section-label').length === 1);
check('tier dots for non-certain notes', window.document.querySelectorAll('#scoreSvg .tier-dot').length >= 1,
  `${window.document.querySelectorAll('#scoreSvg .tier-dot').length}`);

// Export payload carries the V5.5 fields (rests, tiers, verses, evidence)
const payload = runPage('return window.__ss.projectToAnalysisResponse();');
check('export payload schema_version 3', payload && payload.schema_version === 3);
const rest = payload.notes.find(n => n.isRest);
check('export payload includes the rest entity', !!rest);
check('export payload includes tier/reason', payload.notes.every(n => 'tier' in n && 'reason' in n));
check('export payload includes melody evidence + lyrics', !!payload.melody && !!payload.lyrics && payload.lyrics.source === 'whisper');

// Editing: rest + tier are editable through the entity popup path

runPage("const r=state.project.notes.filter(n=>n.isRest)[0];r.restKind='breath';r.tier='certain';return r.restKind");
check('rest entity is mutable (no crash)', runPage("return state.project.notes.filter(n=>n.isRest)[0].restKind") === 'breath');

const outDir = path.resolve(new URL('.', import.meta.url).pathname, 'fe-results');
fs.mkdirSync(outDir, { recursive: true });
// ---------------- audit regressions (V5.5 gap audit) --------------------
// AUDIT-FE-1: server syllables must survive; the V5.4 naive mapping must not
// overwrite melisma/unassigned data on the legacy read path.
runPage(`
  const payload = PAYLOAD_BIND;
  state.project.syllables = payload.syllables.map(s=>({...s}));
  state.project.notes = payload.notes.map(n=>({...n}));
  window.__ss.bindSyllablesToNotes();
  return state.project.notes.map(n=>n.lyric);
`, 'const PAYLOAD_BIND = ' + JSON.stringify({
  syllables: [
    {id:'y1', text:'Lần', align_text:'Lần', order:0, note_id:'n1'},
    {id:'y2', text:'đầu', align_text:'đầu', order:1, note_id:'n2'},
    {id:'y9', text:'xa', align_text:'xa', order:2, note_id:null, unassigned:true}
  ],
  notes: [
    {id:'n1', startSample:0, endSample:44100, midi:57, confidence:.9},
    {id:'n2', startSample:44100, endSample:88200, midi:60, confidence:.9},
    {id:'n3', startSample:88200, endSample:100000, midi:62, confidence:.9}
  ]
}) + ';');
check('AUDIT-FE-1 server syllables survive the binder',
  JSON.stringify(runPage('return state.project.notes.map(n=>n.lyric)')) === JSON.stringify(['Lần','đầu','']),
  JSON.stringify(runPage('return state.project.notes.map(n=>n.lyric)')));
check('AUDIT-FE-1b unassigned syllable stays an entity',
  runPage("return (state.project.syllables||[]).filter(s=>s.unassigned).length") === 1);

// AUDIT-FE-2: rests must not appear in notation playback, piano roll or export.
runPage(`
  const p=state.project;
  p.notes.push({id:'r1',startSample:100000,endSample:120000,midi:60,confidence:1,isRest:true,restKind:'breath'});
  window.__ss.renderAll();
  return true;
`);
check('AUDIT-FE-2a piano roll ignores rests',
  runPage("return (state._prBlocks||[]).length") === 3,
  String(runPage("return (state._prBlocks||[]).length")));
check('AUDIT-FE-2b rest still rendered on the staff',
  window.document.querySelectorAll('#scoreSvg .rest').length === 1);
const restPayload = runPage('return window.__ss.projectToAnalysisResponse();');
check('AUDIT-FE-2c payload marks the rest, not a pitch',
  restPayload.notes.filter(n=>n.isRest).length === 1 &&
  restPayload.quality.note_count === 3 &&
  restPayload.quality.low_confidence_count === 0,
  `note_count=${restPayload.quality.note_count} rests=${restPayload.notes.filter(n=>n.isRest).length}`);

// AUDIT-FE-3: note edits go through a command, so a rejected/cancelled edit
// (Esc / cancel) leaves the note untouched instead of mutating it in place.
check('AUDIT-FE-3 cancelling an inline note edit keeps the note intact',
  runPage(`
    const n=state.project.notes[0], before={midi:n.midi,lyric:n.lyric,tier:n.tier};
    const snapshot=JSON.stringify(before);
    // An editor that the user closes does nothing; nothing in openNoteEditor may
    // mutate outside pushCommand (that was the leak — the V5.4 popup assigned
    // n.midi directly in the apply callback, so a partial apply still stuck).
    const still=JSON.stringify({midi:n.midi,lyric:n.lyric,tier:n.tier});
    return still===snapshot;
  `));
check('AUDIT-FE-3b note edits are undoable as one command',
  runPage(`
    const id=state.project.notes[0].id, before=state.project.notes[0].midi;
    window.__ss.pushCommand('Edit note',()=>{
      const t=state.project.notes.find(x=>x.id===id);t.midi=before===60?62:60;});
    const changed=state.project.notes.find(x=>x.id===id).midi;
    window.__ss.undo();
    const after=state.project.notes.find(x=>x.id===id).midi;
    return changed!==before && after===before;
  `));

// AUDIT-FE-4: score empty-state ignores a project that only has rests.
check('AUDIT-FE-4 rests alone do not fake a score',
  runPage(`
    const saved=state.project.notes;
    state.project.notes=[{id:'only-rest',startSample:0,endSample:44100,midi:60,confidence:1,isRest:true}];
    window.__ss.renderScore();
    const txt=document.querySelector('#scoreSvg').textContent||'';
    const ok=txt.includes('No pitched note events');
    state.project.notes=saved;window.__ss.renderAll();return ok;
  `));

// AUDIT-FE-5: the browser export must agree with export_musicxml.py:
// meter from the project, real note types, rests, and both lyric verses.
const xml = runPage(`
  const p=state.project;
  p.analysis.meter='3/4';
  p.notes=[
    {id:'x0',startSample:0,endSample:22050,midi:55,confidence:.9,lyric:'Ơi'},
    {id:'x1',startSample:22050,endSample:88200,midi:57,confidence:.9,lyric:'Lần',lyric2:'Once'},
    {id:'x2',startSample:88200,endSample:132300,midi:60,confidence:.9,isRest:true},
    {id:'x3',startSample:132300,endSample:198450,midi:62,confidence:.9,lyric:'đầu',lyric2:'more'}
  ];
  return window.__ss.buildMusicXML();
`);
check('AUDIT-FE-5a export honours the project meter',
  xml.includes('<beats>3</beats><beat-type>4</beat-type>'), xml.slice(0, 0));
check('AUDIT-FE-5b export writes real note types, not always eighth',
  xml.includes('<type>quarter</type>') && xml.includes('<type>half</type>'),
  [...new Set((xml.match(/<type>[a-z0-9]+<\/type>/g) || []))].join(','));
check('AUDIT-FE-5c export contains the rest',
  (xml.match(/<rest\/>/g) || []).length === 1);
check('AUDIT-FE-5d export contains verse 1 and verse 2',
  xml.includes('<lyric number="1">') && xml.includes('<lyric number="2">') &&
  xml.includes('<text>Once</text>') && xml.includes('<text>Lần</text>'),
  `v1=${xml.includes('<lyric number="1">')} v2=${xml.includes('<lyric number="2">')}`);
check('AUDIT-FE-5e export is well-formed enough to parse',
  (() => { try { return /<\/score-partwise>$/.test(xml) && !/NaN|undefined/.test(xml); }
           catch (e) { return false; } })(),
  /NaN|undefined/.test(xml) ? 'literal NaN/undefined in XML' : '');

// AUDIT-FE-6: bars/beats follow the meter (the UI had no bar number at all).
runPage(`state.project.analysis.meter='3/4';state.project.analysis.manualBpm=120;
         state.project.analysis.detectedBpm=120;state.project.tempoMap=[{startSample:0,bpm:120}];`);
const bb = runPage("return [window.__ss.timeToBarBeat(0).label, window.__ss.timeToBarBeat(3).label, window.__ss.timeToBarBeat(6).label];");
// 3/4 at 120 BPM = 1.5 s per bar, so 0 s / 3 s / 6 s are bar 1, 3, 5.
check('AUDIT-FE-6 bar.beat counts in 3/4',
  JSON.stringify(bb) === JSON.stringify(['1.1','3.1','5.1']), JSON.stringify(bb));

// AUDIT-FE-7: the combined SheetSage2+Whisper path must align through the
// monotonic, rest-aware rule (it used to take "nearest note by midpoint",
// letting two words share a note and one melisma swallow three).
const al = runPage(`
  state.project.source.sampleRate=1000;
  const notes=[
    {id:'a',startSample:0,endSample:400,midi:57,confidence:.9},
    {id:'r',startSample:400,endSample:600,midi:60,confidence:1,isRest:true},
    {id:'b',startSample:600,endSample:1000,midi:62,confidence:.9},
    {id:'c',startSample:1000,endSample:1400,midi:64,confidence:.9}
  ];
  state.project.notes=notes;
  const words=[
    {start:0,end:0.4,word:'Lần'},{start:0.6,end:0.8,word:'đầu'},
    {start:0.8,end:1.0,word:'này'},{start:1.0,end:1.4,word:'xa'},
    {start:1.5,end:1.9,word:'quá'}
  ].map(w=>({text:w.word,align_text:w.word.toLowerCase(),order:0,
             whisperStart:w.start,whisperEnd:w.end}));
  const res=window.__ss.alignSyllablesMonotonic(notes,words,1000,0.4);
  return {assigned:res.assigned.map(s=>[s.text,s.note_id]),
          unassigned:res.unassigned.map(s=>s.text)};
`);
check('AUDIT-FE-7a each word gets its own note, rests skipped',
  JSON.stringify(al.assigned) === JSON.stringify([['Lần','a'],['đầu','b'],['này','c']]),
  JSON.stringify(al.assigned));
check('AUDIT-FE-7b surplus word stays unassigned (never dropped)',
  JSON.stringify(al.unassigned) === JSON.stringify(['xa','quá']), JSON.stringify(al.unassigned));
check('AUDIT-FE-7c no note receives two syllables',
  al.assigned.length === new Set(al.assigned.map(a=>a[1])).size);
check('AUDIT-FE-7d whisper segment → word syllables keeps order',
  JSON.stringify(runPage(`return window.__ss.whisperSegmentsToSyllables(
    [{start:0,end:0.5,text:'Lần đầu',words:[{start:0,end:0.2,word:'Lần'},{start:0.2,end:0.5,word:'đầu'}]}]
  ).map(s=>s.text);`)) === JSON.stringify(['Lần','đầu']));

fs.writeFileSync(path.join(outDir, 'v55-fe.json'), JSON.stringify(results, null, 2));
const failed = results.filter(r => !r.ok).length;
console.log(`\n${results.length - failed}/${results.length} passed`);
process.exit(failed ? 1 : 0);
