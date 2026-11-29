/* Chord UI: musical placement and persistence are supplied by the backend. */
window.ScoreChordEditor = class {
  constructor({project, cursor, submit, error, edit, toast}) {
    Object.assign(this,{project,cursor,submit,error,edit,toast});
  }
  fill() {
    const project=this.project();if(!project)return;
    const dialog=document.createElement('dialog');dialog.className='chord-fill-dialog';
    dialog.setAttribute('aria-labelledby','chordFillTitle');
    dialog.innerHTML=`<form><h2 id="chordFillTitle">Vòng hợp âm</h2><p>Mỗi hợp âm dài 1 bar. Vòng lặp bắt đầu tại vị trí bạn chọn và đi đến hết audio.</p><label>Số hợp âm trong vòng<input name="count" type="number" min="1" max="32" value="4" required></label><div class="chord-pattern-fields"></div><label>Bắt đầu tại giây audio<input name="start" type="number" min="0" step="0.001" required></label><label class="chord-replace"><input name="replace" type="checkbox">Thay toàn bộ hợp âm hiện có (có thể Undo)</label><p class="chord-dialog-error" role="alert"></p><div class="chord-dialog-actions"><button type="button" data-cancel>Hủy</button><button type="submit">Điền hợp âm</button></div></form>`;
    const form=dialog.querySelector('form'),fields=dialog.querySelector('.chord-pattern-fields'),count=form.elements.count;
    const render=()=>{const previous=[...fields.querySelectorAll('input')].map(input=>input.value);fields.replaceChildren();
      const total=Math.max(1,Math.min(32,Number(count.value)||1));
      for(let i=0;i<total;i++){const label=document.createElement('label'),input=document.createElement('input');label.textContent=`Hợp âm ${i+1}`;input.name=`chord-${i}`;input.required=true;input.maxLength=32;input.placeholder=['C','Am','F','G'][i%4];input.value=previous[i]||'';label.append(input);fields.append(label)}
    };
    count.addEventListener('input',render);render();form.elements.start.value=this.cursor().toFixed(3);
    dialog.querySelector('.chord-replace').hidden=!(project.project?.chords||[]).length;
    dialog.querySelector('[data-cancel]').onclick=()=>dialog.close();
    dialog.addEventListener('close',()=>dialog.remove());
    form.onsubmit=async event=>{event.preventDefault();if(!form.reportValidity())return;
      const symbols=[...fields.querySelectorAll('input')].map(input=>input.value.trim());
      if((project.project?.chords||[]).length&&!form.elements.replace.checked){dialog.querySelector('[role="alert"]').textContent='Chọn thay thế để ghi vòng hợp âm mới.';return}
      const requestedSample=Math.max(0,Math.round(Number(form.elements.start.value)*(project.source.sampleRate||44100))-(project.scoreAudioOffsetSamples||0)+(project.timelineShiftSamples||0));
      const button=form.querySelector('[type="submit"]');button.disabled=true;
      const result=await this.submit('fill_chord_pattern',{symbols,requestedSample,replaceExisting:form.elements.replace.checked});
      button.disabled=false;if(result)dialog.close();else dialog.querySelector('[role="alert"]').textContent=this.error?.()||'Chưa lưu được. Bản nhập vẫn được giữ; hãy thử lại.';
    };
    document.body.append(dialog);dialog.showModal();count.focus();
  }
  symbol(chord,x,y,side=null) {
    this.edit(x,y,{title:side?`Thêm hợp âm bên ${side==='left'?'trái':'phải'}`:'Sửa hợp âm',
      fields:[{label:'Ký hiệu hợp âm',key:'symbol',value:side?'':chord.symbol||''}],
      hint:'Ví dụ C, Am7, Fmaj7, G/B. Mỗi ô mới dài một bar.',
      waitForSave:true,
      onApply:async values=>{const result=await this.submit(side?'insert_chord_slot':'update_chord_slot',
        {chordId:chord.id,symbol:values.symbol,...(side?{side,isBlank:false}:{})});
        if(!result)throw new Error(this.error?.()||'Chưa lưu được hợp âm. Bản nhập vẫn được giữ.');}});
  }
  menu(event,chord) {
    event.preventDefault();event.stopPropagation();this.closeMenu?.();const trigger=event.currentTarget;
    const menu=document.createElement('div');menu.className='chord-context-menu';menu.setAttribute('role','menu');menu.setAttribute('aria-label','Chord actions');
    const actions=[['Add chord on left',()=>this.symbol(chord,event.clientX,event.clientY,'left')],
      ['Add chord on right',()=>this.symbol(chord,event.clientX,event.clientY,'right')],
      ['Add blank on left',()=>this.submit('insert_chord_slot',{chordId:chord.id,side:'left',isBlank:true})],
      ['Add blank on right',()=>this.submit('insert_chord_slot',{chordId:chord.id,side:'right',isBlank:true})],
      ['Edit chords',()=>this.symbol(chord,event.clientX,event.clientY)],
      ['Delete',()=>this.submit('delete_chord_slot',{chordId:chord.id})]];
    for(const [label,action] of actions){const button=document.createElement('button');button.type='button';button.textContent=label;button.setAttribute('role','menuitem');button.onclick=()=>{this.closeMenu();void action()};menu.append(button)}
    document.body.append(menu);menu.style.left=`${Math.max(8,Math.min(event.clientX,innerWidth-menu.offsetWidth-8))}px`;menu.style.top=`${Math.max(8,Math.min(event.clientY,innerHeight-menu.offsetHeight-8))}px`;
    const outside=e=>{if(!menu.contains(e.target))this.closeMenu()},key=e=>{
      if(e.key==='Escape'){e.preventDefault();e.stopPropagation();this.closeMenu();trigger?.focus()}
      if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();const buttons=[...menu.children],index=buttons.indexOf(document.activeElement);buttons[(index+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length].focus()}
    };
    this.closeMenu=()=>{menu.remove();document.removeEventListener('pointerdown',outside,true);document.removeEventListener('keydown',key,true);this.closeMenu=null};
    document.addEventListener('pointerdown',outside,true);document.addEventListener('keydown',key,true);menu.firstElementChild.focus();
  }
};
