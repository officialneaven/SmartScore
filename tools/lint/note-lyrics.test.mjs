import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const scope={window:{},structuredClone};
vm.runInNewContext(fs.readFileSync(new URL('../../assets/js/note-lyrics.js',import.meta.url),'utf8'),scope);
const {edit,options}=scope.window.ScoreNoteLyrics;
const {validateStrict}=scope.window.ScoreNoteLyrics;
const plain=x=>JSON.parse(JSON.stringify(x));
const token={id:'new',text:'thật',rawText:'thật',normalizedText:'thật',singingParts:['thật'],kind:'LEXICAL'};
test('words draft preserves silent pending words and rejects orphan MIDI or unmarked gaps',()=>{
 const p=fixture();p.project={editorMode:'words_draft'};p.notes=p.notes.filter(n=>['n0','n2'].includes(n.id));
 p.lyricsDocument.syllables[1].review={status:'pending',reasons:['missing_pitch']};validateStrict(p);
 const before=structuredClone(p);p.notes.push({id:'orphan',startSample:4000,endSample:4500,midi:60});assert.throws(()=>validateStrict(p));
 p.notes=before.notes;p.lyricsDocument.syllables[1].review.reasons=[];assert.throws(()=>validateStrict(p));
});
function fixture(){return {source:{sampleRate:1000,sha256:'original'},notes:[0,1,2,3].map(i=>({id:'n'+i,startSample:i*1000,endSample:i*1000+900,midi:60,source:'STEM_ANALYSIS'})),lyricsDocument:{rawSource:'Em sẽ thôi',sections:[{id:'s',phraseIds:['p']}],phrases:[{id:'p',sectionId:'s',syllableIds:['a','b','c'],segments:['a','b','c'].map(id=>({type:'SYLLABLE',syllableId:id}))}],syllables:['Em','sẽ','thôi'].map((text,i)=>({id:['a','b','c'][i],phraseId:'p',sectionId:'s',text,rawText:text,attachedNoteIds:i===1?[]:['n'+i],targetSample:i*1000}))}}}

test('strict lyric edits keep 1:1; separate attach/extend/create/detach reject without mutation',()=>{
 const p=fixture();p.project={editorMode:'strict'};p.notes.pop();p.lyricsDocument.syllables[1].attachedNoteIds=['n1'];
 validateStrict(p);const before=structuredClone(p);
 for(const action of ['attach','extend','create','detach'])assert.throws(()=>edit(p,{action,noteId:'n1',wordId:'b',token}),/1 từ–1 nốt/);
 assert.deepEqual(p,before);
 p.lyricsDocument=edit(p,{action:'edit',noteId:'n1',wordId:'b',token}).doc;
 validateStrict(p);assert.equal(p.lyricsDocument.syllables[1].id,'b');
});
test('strict validation rejects count, overlap and source order even with valid individual links',()=>{
 const p=fixture();p.project={editorMode:'strict'};
 assert.throws(()=>validateStrict(p));p.notes.pop();p.lyricsDocument.syllables[1].attachedNoteIds=['n1'];validateStrict(p);
 p.notes[0].endSample=1001;assert.throws(()=>validateStrict(p));p.notes[0].endSample=900;
 p.lyricsDocument.phrases[0].syllableIds=['b','a','c'];assert.throws(()=>validateStrict(p));
});
test('pending attachment preserves word identity, wording, order, source audio and MIDI',()=>{
 const p=fixture(),before=structuredClone(p),result=edit(p,{action:'attach',noteId:'n1',wordId:'b'});
 assert.deepEqual(p,before);assert.deepEqual(plain(result.doc.syllables[1].attachedNoteIds),['n1']);
 assert.equal(result.doc.rawSource,'Em sẽ thôi');assert.deepEqual(result.doc.phrases,before.lyricsDocument.phrases);
 assert.equal(result.doc.syllables[1].id,'b');assert.equal(result.doc.syllables[1].unassigned,false);
 assert.throws(()=>edit({...p,lyricsDocument:result.doc},{action:'attach',noteId:'n3',wordId:'b'}),/không còn/);
});
test('melisma extends one neighboring word without stealing its first note; third note rejected',()=>{
 const p=fixture(),result=edit(p,{action:'extend',noteId:'n1',wordId:'a'});
 assert.deepEqual(plain(result.doc.syllables[0].attachedNoteIds),['n0','n1']);
 assert.throws(()=>edit({...p,lyricsDocument:result.doc},{action:'extend',noteId:'n2',wordId:'a'}),/hai nốt/);
 assert.throws(()=>edit(p,{action:'extend',noteId:'n3',wordId:'a'}),/liền kề/);
});
test('new word is inserted in phrase and lyric order next to its time, with original IDs intact',()=>{
 const p=fixture(),result=edit(p,{action:'create',noteId:'n1',token});
 assert.deepEqual(result.doc.phrases[0].syllableIds,['a','b','new','c']);
 assert.deepEqual(result.doc.syllables.map(w=>w.id),['a','b','new','c']);
 assert.equal(result.doc.syllables[2].phraseId,'p');assert.deepEqual(plain(result.doc.syllables[2].attachedNoteIds),['n1']);
 assert.deepEqual(result.doc.phrases[0].segments.map(s=>s.syllableId),['a','b','new','c']);
 assert.throws(()=>edit(p,{action:'create',noteId:'n1',token:{...token,text:'hai từ'}}),/một từ/);
});
test('edit changes singing text too; detach keeps wording and other melisma note',()=>{
 let p=fixture();p.lyricsDocument=edit(p,{action:'extend',noteId:'n1',wordId:'a'}).doc;
 p.lyricsDocument=edit(p,{action:'edit',noteId:'n1',wordId:'a',token}).doc;
 assert.deepEqual(p.lyricsDocument.syllables[0].singingParts,['thật']);assert.equal(p.lyricsDocument.syllables[0].id,'a');
 const r=edit(p,{action:'detach',noteId:'n1',wordId:'a'});assert.deepEqual(plain(r.doc.syllables[0].attachedNoteIds),['n0']);assert.equal(r.doc.syllables[0].text,'thật');
 const detached=edit({...p,lyricsDocument:r.doc},{action:'detach',noteId:'n0',wordId:'a'});assert.equal(detached.doc.syllables[0].unassigned,true);
});
test('missing IDs and overfull note reject before touching input; options exclude stale selection',()=>{
 const p=fixture(),before=structuredClone(p);
 assert.throws(()=>edit(p,{action:'attach',noteId:'gone',wordId:'b'}),/bị xóa/);
 assert.throws(()=>edit(p,{action:'edit',noteId:'n1',wordId:'a',token}),/không còn/);
 assert.deepEqual(p,before);assert.deepEqual(plain(options(p,'n1').linked),[]);
 p.lyricsDocument.syllables[1].attachedNoteIds=['n0'];
 assert.throws(()=>edit(p,{action:'create',noteId:'n0',token}),/hai từ/);
});
