/* Proposal review only. Audio analysis and accepted edits belong to the backend. */
window.ScoreReOnsetPanel=class {
 constructor(options){
  this.options=options;this.generation=0;this.host=document.createElement('aside');this.host.className='reonset-panel';this.host.hidden=true;
  this.host.setAttribute('aria-label','ReOnset · kiểm tra mốc');this.host.setAttribute('role','region');document.body.append(this.host);
 }
 close(){this.generation++;this.host.hidden=true;this.options.clear();this.returnFocus?.focus()}
 button(label,run){const button=document.createElement('button');button.type='button';button.textContent=label;button.onclick=run;return button}
 async open(scope){
  const generation=++this.generation;this.returnFocus=document.activeElement;this.host.hidden=false;this.host.replaceChildren();
  const title=document.createElement('strong');title.textContent='ReOnset · lời trước, nốt theo sau';
  const close=this.button('Đóng',()=>this.close()),header=document.createElement('header');header.append(title,close);this.host.append(header);
  const status=document.createElement('p');status.setAttribute('role','status');status.textContent='Đang đọc vocal waveform và mốc Whisper…';this.host.append(status);close.focus();
  const sid=this.options.session();
  try{
   if(!await this.options.prepare())throw new Error('Chưa đồng bộ bản nhạc. Hãy xử lý lỗi lưu trước.');
   if(generation!==this.generation||sid!==this.options.session())return;
   const revision=this.options.project().revision;
   const proposal=await this.options.request(`/api/sessions/${sid}/reonset/propose`,{method:'POST',body:{...scope,expectedRevision:revision}});
   if(generation!==this.generation||sid!==this.options.session())return;
   const snapshot=JSON.stringify(this.options.project()),selected=new Set(),available=proposal.items.filter(row=>row.status==='review');
   status.textContent=`${proposal.items.length} mục lời / nốt · ${available.length} đề xuất · ${proposal.items.filter(row=>row.status==='unresolved').length} cần kiểm tra. Chọn từng mốc sau khi nghe. Tìm mốc trong khung lời trước, rồi căn nốt theo mốc đã nghe. Giữ cao độ, đuôi nốt và sửa tay. ${(proposal.warnings||[]).join(' ')}`;
   const list=document.createElement('div');list.className='reonset-list';this.host.append(list);
   const apply=this.button('Áp dụng 0 mốc đã nghe',async()=>{
    if(sid!==this.options.session()||JSON.stringify(this.options.project())!==snapshot){status.textContent='Bản nhạc đã thay đổi. Đóng và chạy ReOnset lại trước khi áp dụng.';return}
    apply.disabled=true;close.disabled=true;list.querySelectorAll('input').forEach(input=>input.disabled=true);
    try{const saved=await this.options.apply({proposalId:proposal.id,noteIds:[...selected],reviewed:true});
     if(saved){status.textContent=`Đã lưu ${selected.size} mốc · v${saved.revision}. Có thể Undo; chưa lưu bản cuối.`;list.querySelectorAll('input').forEach(input=>input.disabled=true);this.options.clear();apply.textContent='Đã áp dụng';}
     else{status.textContent='Chưa áp dụng. Xem thông báo lỗi lưu; dữ liệu hiện tại được giữ.';apply.disabled=!selected.size;list.querySelectorAll('input[data-reviewable]').forEach(input=>input.disabled=false)}
    }finally{close.disabled=false}
   });apply.disabled=true;
   for(const row of proposal.items){
    const item=document.createElement('div');item.className='reonset-row';
    const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';check.disabled=row.status!=='review';if(row.status==='review')check.dataset.reviewable='true';
    const text=document.createElement('span'),word=row.wordText||this.options.label(row.noteId);
    const oldTime=row.oldStartSample==null?'chưa có nốt':`${((row.oldStartSample+proposal.offsetSamples)/proposal.sampleRate).toFixed(3)} s`;
    const vocal=row.candidateSample==null?'chưa xác định':`${((row.candidateSample+proposal.offsetSamples)/proposal.sampleRate).toFixed(3)} s`;
    text.textContent=`${word} · mốc hát ${vocal} · nốt cũ ${oldTime}${row.whisperStart!=null?` · Whisper ${row.whisperStart.toFixed(3)} s`:''}`;
    check.setAttribute('aria-label','Chọn mốc '+word);check.onchange=()=>{check.checked?selected.add(row.noteId):selected.delete(row.noteId);apply.disabled=!selected.size;apply.textContent=`Áp dụng ${selected.size} mốc đã nghe`};label.append(check,text);
    const reason=document.createElement('small');reason.textContent=row.reason;
    const preview=this.button('Gióng mốc',()=>this.options.preview(row,proposal,false)),listen=this.button('Nghe',()=>this.options.preview(row,proposal,true));
    preview.disabled=row.candidateSample==null;listen.disabled=row.candidateSample==null&&row.oldStartSample==null&&row.whisperStart==null;
    item.append(label,reason,preview,listen);list.append(item);
   }
   this.host.append(apply);
  }catch(error){if(generation===this.generation)status.textContent=error.message}
 }
};
