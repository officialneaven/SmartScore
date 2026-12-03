import test from 'node:test';
import assert from 'node:assert/strict';
import '../../assets/js/lyric-review.js';
const {describe,sample}=globalThis.ScoreLyricReview;

test('fragmented acoustic anchors take priority over generic approximate pitch',()=>{
 const result=describe({review:{reasons:['approximate_timing','fragmented_ctc_anchor'],candidateMidi:60}});
 assert.equal(result.kind,'timing');assert.match(result.label,/tách xa/);
 assert.match(describe({review:{reasons:['localized_ctc_anchor']}}).detail,/nghe xác nhận/);
});

test('timing rejection is not reported as failed F0 measurement',()=>{
 const word={review:{status:'pending',reasons:['weak_ctc_support','uncertain_timing','missing_pitch']}};
 assert.equal(describe(word).kind,'timing');
 assert.match(describe(word).detail,/Chưa đo/);
 assert.equal(describe({review:{status:'pending',reasons:['missing_pitch']}}).kind,'pitch');
 assert.match(describe({review:{reasons:['missing_pitch']}}).detail,/Đã có cửa sổ/);
});
test('actual pitch evidence remains distinguishable when timing is uncertain',()=>{
 assert.match(describe({review:{reasons:['uncertain_timing'],candidateMidi:60}}).detail,/Có cao độ đề xuất/);
});
test('absent timestamps are not placed at zero and word evidence wins over notes',()=>{
 assert.equal(sample({}),null);
 assert.equal(sample({targetSample:null}),null);
 assert.equal(sample({review:{candidateStartSample:0}}),0);
 assert.equal(sample({targetSample:700,review:{candidateStartSample:900},attachedNoteIds:['n']}),700);
 assert.equal(sample({targetSample:-1,review:{candidateStartSample:300}}),300);
});
test('manual confirmation is not presented as an unresolved automatic guess',()=>{
 assert.equal(describe({review:{status:'confirmed',reasons:[]},needs_review:false}).label,'Đã xác nhận');
});

test('599 canonical words produce exactly 599 note slots without invented pitches',()=>{
 const words=Array.from({length:599},(_,i)=>({id:'w'+i,text:'từ',attachedNoteIds:i<590?['n'+i]:[],review:{status:i<590?'needs_review':'pending'}}));
 const notes=Array.from({length:590},(_,i)=>({id:'n'+i,midi:60,startSample:i*100,endSample:i*100+80}));
 const slots=globalThis.ScoreLyricReview.slots(words,notes);
 assert.equal(slots.length,599);assert.equal(new Set(slots.map(s=>s.wordId)).size,599);
 assert.equal(slots.filter(s=>s.midi===null).length,9);
 assert.equal(slots[0].durationSamples,80);assert.equal(slots[598].startSample,null);
});
