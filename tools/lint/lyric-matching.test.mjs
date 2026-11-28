import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const html=readFileSync(new URL('../../index.html',import.meta.url),'utf8');
const source=html.slice(html.indexOf('function lyricCompareKey('),html.indexOf('function addUniqueAnalysisEngineStage('));
const context={};vm.runInNewContext(source,context);

test('lyric similarity uses final edit distance, is symmetric and handles Vietnamese',()=>{
  assert.equal(context.lyricSimilarity('đường','duong'),1);
  assert.equal(context.lyricSimilarity('hello','hallo'),.8);
  assert.equal(context.lyricSimilarity('hallo','hello'),.8);
  assert.equal(context.lyricSimilarity('abc','xyz'),0);
  assert.equal(context.lyricSimilarity('','a'),0);
});

test('Whisper matching retains ordered anchors around extra and unmatched words',()=>{
  const words=text=>text.split(' ').map(text=>({text}));
  const pairs=context.matchLyricsToWhisperSlots(words('qua phố nhớ em'),words('intro qua phố noise nhớ em outro'));
  assert.deepEqual(Array.from(pairs,p=>[p.lyricIndex,p.wordIndex]),[[0,1],[1,2],[2,4],[3,5]]);
});
