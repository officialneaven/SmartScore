import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const scope={window:{},setInterval:()=>1,clearInterval:()=>{}};
vm.runInNewContext(fs.readFileSync(new URL('../../assets/js/midi-monitor.js',import.meta.url),'utf8'),scope);
const {Monitor,chordPitches,eventsFor}=scope.window.ScoreMidiMonitor;
const array=x=>JSON.parse(JSON.stringify(x));
function setup(){
  const listeners={},audio={currentTime:1.5,paused:false,ended:false,seeking:false,playbackRate:1,muted:false,addEventListener:(n,f)=>(listeners[n]??=[]).push(f)};
  const ac={state:'running',currentTime:10,destination:{},createGain(){return{gain:{value:1,setValueAtTime(v){this.value=v},linearRampToValueAtTime(v){this.value=v},cancelScheduledValues(){},setTargetAtTime(v){this.value=v}},connect(){},disconnect(){}}},createOscillator(){return{frequency:{},connect(g){return g},disconnect(){},start(t){this.startAt=t},stop(t){this.stopAt=t??ac.currentTime}}}};
  let project={revision:1,source:{sampleRate:1000},notes:[{id:'n',midi:69,startSample:1000,endSample:2000}],project:{chords:[{id:'c',symbol:'C#m7',startSample:1000,endSample:3000}]}};
  const monitor=new Monitor({audio,project:()=>project,toAudio:(s,p)=>(s-(p.timelineShiftSamples||0))/1000,chords:p=>p.project.chords,context:()=>ac});
  return {audio,ac,monitor,get project(){return project},set project(p){project=p},emit:n=>(listeners[n]||[]).forEach(f=>f())};
}
test('chord MIDI parses minor/major extensions, suspensions and slash bass; never guesses unsupported symbols',()=>{
  assert.deepEqual(array(chordPitches('C#m7')),[49,52,56,59]);
  assert.deepEqual(array(chordPitches('F#')),[54,58,61]);
  assert.deepEqual(array(chordPitches('D#m7')),[51,54,58,61]);
  assert.deepEqual(array(chordPitches('G#m7')),[56,59,63,66]);
  assert.deepEqual(array(chordPitches('Cmaj9/E')),[40,48,52,55,59,62]);
  assert.deepEqual(array(chordPitches('Dm9')),[50,53,57,60,64]);
  assert.deepEqual(array(chordPitches('Bø')),[59,62,65,69]);
  assert.deepEqual(array(chordPitches('G7sus4')),[55,60,62,65]);
  for(const bad of ['hello','Cbroken','C7(#9)','N.C.'])assert.deepEqual(array(chordPitches(bad)),[]);
});
test('audio mapping preserves notes/chords after placement and skips blanks with explicit unsupported report',()=>{
  const f=setup();f.project.timelineShiftSamples=2000;
  f.project.notes[0].startSample+=2000;f.project.notes[0].endSample+=2000;
  const c=f.project.project.chords[0];c.startSample+=2000;c.endSample+=2000;
  f.project.project.chords.push({...c,id:'blank',isBlank:true},{...c,id:'bad',symbol:'C?'});
  const built=eventsFor(f.project,f.monitor.toAudio,f.project.project.chords);
  assert.equal(built.events.length,2);assert.equal(built.events[0].start,1);assert.deepEqual(array(built.unsupported),['C?']);
});
test('seek into sustained notes/chords plays remaining duration, no duplicates, no change to canonical data',()=>{
  const f=setup(),before=JSON.stringify(f.project);f.monitor.setLayer('notes',true);f.monitor.setLayer('chords',true);
  assert.equal(f.monitor.voices.size,5);
  const note=[...f.monitor.voices].find(v=>v.kind==='notes');assert.ok(Math.abs(note.end-note.start-.5)<1e-8);
  f.monitor.tick();assert.equal(f.monitor.voices.size,5);assert.equal(JSON.stringify(f.project),before);
  f.audio.paused=true;f.emit('pause');assert.equal(f.monitor.voices.size,0);assert.equal(f.monitor.timer,null);
});
test('seek, buffering, loop, speed and source changes cancel every old voice and resume on media clock',()=>{
  const f=setup();f.monitor.setLayer('notes',true);f.monitor.setLayer('chords',true);
  const old=[...f.monitor.voices];f.audio.seeking=true;f.emit('seeking');assert.equal(f.monitor.voices.size,0);assert.ok(old.every(v=>v.osc.stopAt===10));
  f.audio.currentTime=1.25;f.audio.seeking=false;f.emit('seeked');assert.equal(f.monitor.voices.size,5);
  f.audio.playbackRate=.5;f.emit('ratechange');const note=[...f.monitor.voices].find(v=>v.kind==='notes');assert.ok(Math.abs(note.end-note.start-1.5)<1e-8);
  f.emit('waiting');assert.equal(f.monitor.voices.size,0);f.emit('playing');assert.equal(f.monitor.voices.size,5);
  f.emit('emptied');assert.equal(f.monitor.voices.size,0);
});
test('lookahead respects audio onset, per-layer mute, pitch unchanged at half speed, and live revisions',()=>{
  const f=setup();f.audio.currentTime=.8;f.monitor.setLayer('notes',true);assert.equal(f.monitor.voices.size,0);
  f.audio.currentTime=.9;f.ac.currentTime=10.1;f.monitor.tick();const voice=[...f.monitor.voices][0];assert.ok(Math.abs(voice.start-10.2)<1e-8);assert.equal(voice.osc.frequency.value,440);
  f.monitor.setLayer('source',false);assert.equal(f.audio.muted,true);
  f.project={...f.project,revision:2,notes:[{...f.project.notes[0],midi:81}]};f.monitor.tick();assert.equal([...f.monitor.voices][0].osc.frequency.value,880);
  f.monitor.setLayer('notes',false);assert.equal(f.monitor.voices.size,0);
});

test('volume changes ramp independent buses without reattacking sustained notes; mute retains the level',()=>{
  const f=setup();f.monitor.setLayer('notes',true);f.monitor.setLayer('chords',true);
  const voices=[...f.monitor.voices];
  f.monitor.setLevel('source',40);f.monitor.setLevel('notes',20);f.monitor.setLevel('chords',80);
  assert.equal(f.audio.volume,.4);assert.equal(f.monitor.buses.notes.gain.value,.2);assert.equal(f.monitor.buses.chords.gain.value,.8);
  assert.deepEqual([...f.monitor.voices],voices);
  f.monitor.setLayer('chords',false);assert.equal(f.monitor.levels.chords,80);assert.equal(f.monitor.buses.chords.gain.value,0);
  assert.ok(f.monitor.voices.has(voices.find(v=>v.kind==='notes')));
  f.monitor.setLayer('chords',true);assert.equal(f.monitor.buses.chords.gain.value,.8);
  f.monitor.setLevel('notes',NaN);f.monitor.setLevel('notes',25);assert.equal(f.monitor.levels.notes,20);
});

test('settings restore safely and revision-only saves do not restart unchanged voices',()=>{
  const f=setup();f.project.auditionSettings={version:1,layers:{source:true,notes:true,chords:true},levels:{source:80,notes:40,chords:20},speed:.75};
  f.monitor.loadSettings();f.monitor.restart();const voices=[...f.monitor.voices];
  f.project={...f.project,revision:2};f.monitor.syncProject();f.monitor.tick();
  assert.deepEqual([...f.monitor.voices],voices);assert.equal(f.audio.volume,.8);assert.equal(f.audio.playbackRate,.75);
  assert.deepEqual(array(f.monitor.settings()),f.project.auditionSettings);
  f.project={id:'legacy',notes:[],project:{chords:[]}};f.monitor.syncProject();
  assert.deepEqual(array(f.monitor.levels),{source:100,notes:60,chords:40});assert.equal(f.audio.playbackRate,1);
  assert.equal(f.monitor.voices.size,0);
});
