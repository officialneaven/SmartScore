import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const context={window:{}};
vm.runInNewContext(fs.readFileSync(new URL('../../assets/js/audio-timing-ui.js',import.meta.url),'utf8'),context);
const timing=context.window.ScoreTimingUI;
test('waveform uses seconds per pixel even with a chord tail and wide viewport',()=>{
  for(const width of [800,1600,48000])assert.equal(timing.waveSample(100,width,width,100,8000),8000);
  assert.equal(timing.waveSample(200,1000,2000,100,8000),8000);
});
test('whole-song placement maps waveform pixels back to unchanged audio samples',()=>{
  assert.equal(timing.waveSample(300,1000,1000,100,8000,2),8000);
  assert.equal(timing.waveSample(100,1000,1000,100,8000,2),-8000);
  assert.equal(timing.waveSample(600,1000,2000,100,8000,2),8000);
});
test('onset evidence detects an attack and leaves silence unresolved',()=>{
  const data=new Float32Array(16000);
  const buffer={sampleRate:8000,length:data.length,numberOfChannels:1,getChannelData:()=>data};
  assert.equal(timing.onset(buffer,1),null);
  for(let i=8000;i<11200;i++)data[i]=.4*Math.sin(i*.2);
  const candidate=timing.onset(buffer,.85);
  assert.ok(Math.abs(candidate.time-1)<.025);
});
test('onset range keeps a quiet syllable separate from its louder neighbour',()=>{
 const data=new Float32Array(16000),buffer={sampleRate:8000,length:data.length,numberOfChannels:1,getChannelData:()=>data};
 for(let i=8000;i<9200;i++)data[i]=.1*Math.sin(i*.2);
 for(let i=9600;i<11200;i++)data[i]=.8*Math.sin(i*.2);
 const first=timing.onset(buffer,1.02,{minTime:.8,maxTime:1.11});
 const second=timing.onset(buffer,1.2,{minTime:1.11,maxTime:1.4});
 assert.ok(Math.abs(first.time-1)<.025);assert.ok(Math.abs(second.time-1.2)<.025);
});
