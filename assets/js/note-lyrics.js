/* Explicit lyric corrections. Never infer words or alter MIDI timing/pitch. */
window.ScoreNoteLyrics = (() => {
  const spoken = doc => (doc?.syllables || []).filter(w => w.kind !== 'PLACEHOLDER');
  const links = word => [...new Set(word.attachedNoteIds || [])];
  function options(project, noteId) {
    const notes = [...(project.notes || [])].sort((a,b) => a.startSample-b.startSample);
    const note = notes.find(n => n.id === noteId);
    if (!note) throw new Error('Nốt đã thay đổi hoặc bị xóa. Hãy chọn lại nốt.');
    const words = spoken(project.lyricsDocument), byId = new Map(notes.map(n => [n.id,n]));
    const at = word => byId.get(links(word)[0])?.startSample ?? (Number.isFinite(word.targetSample) ? word.targetSample : null);
    const index = notes.indexOf(note), adjacent = new Set([notes[index-1]?.id, notes[index+1]?.id].filter(Boolean));
    return {note, linked:words.filter(w => links(w).includes(noteId)),
      pending:words.filter(w => !links(w).length).sort((a,b) => Math.abs((at(a) ?? Infinity)-note.startSample)-Math.abs((at(b) ?? Infinity)-note.startSample)),
      continuation:words.filter(w => links(w).length === 1 && adjacent.has(links(w)[0])), at};
  }
  function edit(project, change) {
    // Work on a copy so a failed validation cannot leave half an edit behind.
    const doc = structuredClone(project.lyricsDocument);
    if (!doc) throw new Error('Chưa có tài liệu lời. Hãy nhập lời trước.');
    const view = options({...project, lyricsDocument:doc}, change.noteId);
    let word = spoken(doc).find(w => w.id === change.wordId), phrase = null, addedPhrase = false;
    const action = change.action;
    if (['attach','extend','create'].includes(action) && view.linked.length >= 2)
      throw new Error('Nốt này đã có hai từ. Gỡ một liên kết trước khi gắn thêm.');
    if (action === 'attach') {
      if (!word || links(word).length) throw new Error('Từ này không còn ở danh sách chờ. Hãy mở lại để cập nhật.');
      word.attachedNoteIds = [change.noteId];
    } else if (action === 'extend') {
      if (!word || !view.continuation.some(w => w.id === word.id))
        throw new Error('Chỉ nối từ của nốt liền kề; hiện hỗ trợ tối đa hai nốt cho một từ.');
      word.attachedNoteIds = [...links(word),change.noteId].sort((a,b) => project.notes.find(n=>n.id===a).startSample-project.notes.find(n=>n.id===b).startSample);
    } else if (action === 'edit' || action === 'create') {
      const token = change.token;
      if (!token?.text?.trim() || /\s/u.test(token.text.trim())) throw new Error('Nhập một từ/âm tiết mỗi lần.');
      if (action === 'edit') {
        if (!word || !view.linked.some(w => w.id === word.id)) throw new Error('Từ không còn gắn với nốt này. Hãy chọn lại.');
        Object.assign(word,{text:token.text,rawText:token.rawText,normalizedText:token.normalizedText,singingParts:token.singingParts,kind:token.kind});
        phrase = doc.phrases.find(p => p.id === word.phraseId);
        if (!phrase) throw new Error('Không tìm thấy câu chứa từ này. Hãy tải lại bản nhạc trước khi sửa.');
      } else {
        if (!token.id || doc.syllables.some(w => w.id === token.id)) throw new Error('ID từ bị trùng. Hãy thử lại.');
        const neighbors = spoken(doc).filter(w => view.at(w) != null).sort((a,b) => Math.abs(view.at(a)-view.note.startSample)-Math.abs(view.at(b)-view.note.startSample));
        const anchor = neighbors[0];
        phrase = doc.phrases.find(p => p.id === anchor?.phraseId) || doc.phrases[0];
        if (!phrase) {
          const section = doc.sections[0] || {id:token.id+'-section',name:'Lời bổ sung',order:0,phraseIds:[],cueIds:[]};
          if (!doc.sections.length) doc.sections.push(section);
          phrase = {id:token.id+'-phrase',sectionId:section.id,order:doc.phrases.length,raw:'',segments:[],syllableIds:[],chordMarkers:[]};
          doc.phrases.push(phrase);section.phraseIds.push(phrase.id);addedPhrase = true;
        }
        word = {...token,phraseId:phrase.id,sectionId:phrase.sectionId,attachedNoteIds:[change.noteId]};
        const after = anchor && view.at(anchor) <= view.note.startSample;
        const anchorIndex = phrase.syllableIds.indexOf(anchor?.id);
        const insert = anchorIndex < 0 ? phrase.syllableIds.length : anchorIndex+(after?1:0);
        phrase.syllableIds.splice(insert,0,word.id);
        const segmentIndex = phrase.segments.findIndex(s => s.syllableId === anchor?.id);
        phrase.segments.splice(segmentIndex < 0 ? phrase.segments.length : segmentIndex+(after?1:0),0,{type:'SYLLABLE',syllableId:word.id});
        const wordIndex = doc.syllables.findIndex(w => w.id === anchor?.id);
        doc.syllables.splice(wordIndex < 0 ? doc.syllables.length : wordIndex+(after?1:0),0,word);
        phrase.syllableIds.forEach((id,order) => {const w=doc.syllables.find(w=>w.id===id);if(w)w.order=order;});
      }
    } else if (action === 'detach') {
      if (!word || !view.linked.some(w => w.id === word.id)) throw new Error('Từ không còn gắn với nốt này.');
      word.attachedNoteIds = links(word).filter(id => id !== change.noteId);
    } else throw new Error('Thao tác lời không hợp lệ.');
    word.source = 'USER_EDIT';word.unassigned = !word.attachedNoteIds.length;
    return {doc,wordId:word.id,phraseId:phrase?.id,addedPhrase};
  }
  return {options,edit};
})();
