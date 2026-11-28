import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
import {randomUUID} from 'node:crypto';

const context={window:{},crypto:{randomUUID}};
vm.runInNewContext(readFileSync(new URL('../../assets/js/project-commands.js',import.meta.url),'utf8'),context);
const Commands=context.window.ScoreCommands;

test('concurrent local saves use the last acknowledged server revision',async()=>{
  const seen=[];
  const queue=new Commands(async(_url,{body})=>{seen.push(body);await new Promise(r=>setTimeout(r,5));return {revision:body.expectedRevision+1};});
  queue.open('session',7);
  await Promise.all([queue.save('session',{value:1}),queue.save('session',{value:2})]);
  assert.deepEqual(seen.map(x=>x.expectedRevision),[7,8]);
  assert.deepEqual(seen.map(x=>x.command.payload.value),[1,2]);
});
test('lost response retries exactly the committed command before newer edits',async()=>{
  const seen=[];
  const queue=new Commands(async(_url,{body})=>{seen.push(body);if(seen.length===1)throw new Error('lost response');return {revision:body.expectedRevision+1};});
  queue.open('session',2);
  await assert.rejects(queue.save('session',{value:1}));
  await queue.save('session',{value:2});
  assert.equal(seen[0],seen[1]);
  assert.equal(seen[2].expectedRevision,3);
  assert.notEqual(seen[2].commandId,seen[0].commandId);
});
test('conflict blocks subsequent snapshots until an explicit reload',async()=>{
  let calls=0;
  const queue=new Commands(async()=>{calls++;throw Object.assign(new Error('conflict'),{status:409});});
  queue.open('session',2);
  await assert.rejects(queue.save('session',{}));
  await assert.rejects(queue.save('session',{}));
  assert.equal(calls,1);
});

test('bar tags and legacy snapshots share the acknowledged revision queue',async()=>{
  const seen=[];
  const queue=new Commands(async(_url,{body})=>{seen.push(body);return {revision:body.expectedRevision+1};});
  queue.open('session',7);
  await Promise.all([queue.save('session',{notes:[]}),queue.submit('session',{type:'set_bar_tag',payload:{barIndex:2,label:'Chorus'}})]);
  assert.deepEqual(seen.map(x=>x.expectedRevision),[7,8]);
  assert.equal(seen[1].command.type,'set_bar_tag');
  assert.equal(seen[1].command.payload.label,'Chorus');
});
