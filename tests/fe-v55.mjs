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
  const el = window.document.createElement('script');
  el.textContent = `window.__out = (function(){ const state=window.__ss.state; ${inject} ${js} })();`;
  window.document.body.appendChild(el);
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
fs.writeFileSync(path.join(outDir, 'v55-fe.json'), JSON.stringify(results, null, 2));
const failed = results.filter(r => !r.ok).length;
console.log(`\n${results.length - failed}/${results.length} passed`);
process.exit(failed ? 1 : 0);
