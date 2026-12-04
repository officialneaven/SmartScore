/* Audio-source clock is authoritative; score placement is supplied by the host. */
(function () {
  const roots={C:0,D:2,E:4,F:5,G:7,A:9,B:11};
  function chordPitches(symbol) {
    const match=String(symbol||'').trim().replace(/♯/g,'#').replace(/♭/g,'b').match(/^([A-G])([#b]?)([^/]*)(?:\/([A-G])([#b]?))?$/i);
    if(!match)return [];
    const pc=(letter,accidental)=>(roots[letter.toUpperCase()]+(accidental==='#'?1:accidental==='b'?-1:0)+12)%12;
    let q=match[3].replace(/Δ/g,'maj').replace(/°/g,'dim').replace(/ø/g,'m7b5');
    if(q==='M')q='maj';else q=q.replace(/^M(?=7|9|11|13)/,'maj');
    q=q.toLowerCase().replace(/^min/,'m').replace(/^-/,'m').replace(/^\+/,'aug');
    let intervals;
    if(q==='5')intervals=[0,7];
    else {
      const quality=q.match(/^(maj|m|dim|aug)?(6|7|9|11|13)?(sus2|sus4|sus)?(add9|add11|add13)?(b5|#5)?$/);
      if(!quality)return [];
      const [,kind='',extension='',sus='',add='',alter='']=quality;
      intervals=[0,sus==='sus2'?2:sus?5:kind==='m'||kind==='dim'?3:4,kind==='dim'?6:kind==='aug'?8:7];
      if(alter)intervals[2]=alter==='b5'?6:8;
      const ext=Number(extension);
      if(ext===6)intervals.push(9);
      if(ext>=7)intervals.push(kind==='maj'?11:kind==='dim'&&ext===7?9:10);
      if(ext>=9)intervals.push(14);if(ext>=11)intervals.push(17);if(ext>=13)intervals.push(21);
      if(add)intervals.push({add9:14,add11:17,add13:21}[add]);
    }
    const root=pc(match[1],match[2]),pitches=intervals.map(n=>48+root+n);
    if(match[4])pitches.unshift(36+pc(match[4],match[5]));
    return [...new Set(pitches)].sort((a,b)=>a-b);
  }
  function eventsFor(project,toAudio,chords) {
    const events=[],unsupported=new Set();
    const add=(kind,id,start,end,pitches)=>{
      const a=toAudio(start,project),b=toAudio(end,project);
      if(Number.isFinite(a)&&Number.isFinite(b)&&b>a&&pitches.length)events.push({kind,id,start:a,end:b,pitches});
    };
    for(const note of project?.notes||[])if(Number.isFinite(note.midi)&&note.midi>=0&&note.midi<=127)add('notes',note.id,note.startSample,note.endSample,[note.midi]);
    for(const chord of chords||[]){
      if(chord.isBlank||!String(chord.symbol||'').trim())continue;
      const pitches=chordPitches(chord.symbol);
      if(!pitches.length)unsupported.add(chord.symbol);else add('chords',chord.id,chord.startSample,chord.endSample,pitches);
    }
    return {events:events.sort((a,b)=>a.start-b.start),unsupported:[...unsupported]};
  }
  class Monitor {
    constructor({audio,project,toAudio,chords,context,onError=()=>{},onStatus=()=>{}}) {
      Object.assign(this,{audio,project,toAudio,chords,context,onError,onStatus});
      this.layers={source:true,notes:false,chords:false};this.voices=new Set();this.scheduled=new Set();this.timer=null;this.blocked=false;
      this.levels={source:100,notes:60,chords:40};this.settingsKey='';
      this.piano=new window.ScorePiano.PianoEngine(context);this.runToken=0;
      for(const name of ['pause','ended','emptied','waiting','seeking','error'])audio.addEventListener(name,()=>{this.blocked=true;this.stop()});
      for(const name of ['playing','seeked','ratechange'])audio.addEventListener(name,()=>{if(name==='playing'||name==='seeked')this.blocked=false;this.restart()});
      audio.addEventListener('play',()=>{this.blocked=false;this.restart()});
    }
    setLevel(name,value){if(!(name in this.levels)||![20,40,60,80,100].includes(Number(value)))return;this.levels[name]=Number(value);this.applyLevels()}
    applyLevels(){
      this.audio.volume=this.levels.source/100;this.audio.muted=!this.layers.source;
      for(const kind of ['notes','chords'])this.piano.setLevel(kind,this.layers[kind]?this.levels[kind]/100:0);
    }
    settings(){return {version:2,layers:{...this.layers},levels:{...this.levels},speed:this.audio.playbackRate||1,piano:this.piano.reference||this.piano.requested}}
    loadSettings(){
      const p=this.project(),s=p?.auditionSettings||{},key=JSON.stringify([p?.id,s]);if(key===this.settingsKey)return;this.settingsKey=key;
      this.piano.setReference(s.piano);
      for(const k of ['source','notes','chords']){this.layers[k]=typeof s.layers?.[k]==='boolean'?s.layers[k]:k==='source';this.levels[k]=[20,40,60,80,100].includes(s.levels?.[k])?s.levels[k]:({source:100,notes:60,chords:40}[k])}
      const speed=[.5,.75,1,1.25,1.5].includes(s.speed)?s.speed:1;if(this.audio.playbackRate!==speed)this.audio.playbackRate=speed;this.applyLevels();this.onSettings?.();
    }
    setLayer(name,value){
      if(!(name in this.layers))return;this.layers[name]=!!value;this.applyLevels();
      if(!value&&name!=='source'){this.piano.stop([name]);for(const voice of [...this.voices])if(voice.kind===name)this.cancelVoice(voice);for(const key of [...this.scheduled])if(key.startsWith(name+':'))this.scheduled.delete(key)}
      if(value&&name!=='source')this.piano.ensure().then(()=>{this.applyLevels();if(!this.audio.paused&&!this.timer)this.restart()}).catch(this.onError);
      if(!this.audio.paused){if(!this.timer)this.restart();else this.tick()}
    }
    cancelVoice(voice){this.piano.cancel(voice.id);this.voices.delete(voice)}
    stop(){
      clearInterval(this.timer);this.timer=null;
      this.runToken++;this.piano.stop();
      for(const voice of [...this.voices])this.cancelVoice(voice);
      this.voices.clear();this.scheduled.clear();this.lastClock=null;
    }
    async restart(){
      this.stop();if(this.audio.paused||this.audio.ended||this.audio.seeking||this.blocked||!(this.layers.notes||this.layers.chords))return;
      const token=this.runToken;
      try{
        this.ac=this.context();await this.piano.ensure();if(token!==this.runToken)return;this.applyLevels();this.refreshEvents();
        this.tick();this.timer=setInterval(()=>this.tick(),25);
      }catch(error){if(token===this.runToken){this.stop();this.onError(error)}}
    }
    refreshEvents(){
      this.snapshot=this.project();this.revision=this.snapshot?.revision;const built=eventsFor(this.snapshot,this.toAudio,this.chords(this.snapshot));
      if(JSON.stringify(this.events||[])!==JSON.stringify(built.events)){this.piano.stop(['notes','chords']);this.voices.clear();this.scheduled.clear()}
      this.events=built.events;
      const keys=new Set(this.events.map(e=>this.eventKey(e)));for(const voice of [...this.voices])if(!keys.has(voice.key))this.cancelVoice(voice);for(const key of [...this.scheduled])if(!keys.has(key))this.scheduled.delete(key);this.onStatus(built.unsupported);
    }
    eventKey(e){return `${e.kind}:${e.id}:${e.start}:${e.end}:${e.pitches.join(',')}`}
    syncProject(){this.loadSettings();if(this.timer)this.refreshEvents()}
    tick(){
      if(this.audio.paused||this.audio.ended||this.audio.seeking||this.blocked){this.stop();return}
      if(this.project()!==this.snapshot||this.project()?.revision!==this.revision)this.refreshEvents();
      if(this.ac.state!=='running')return;
      const now=this.audio.currentTime,clock=this.ac.currentTime,rate=Math.max(.1,this.audio.playbackRate||1);
      for(const voice of this.voices)if(voice.end+.5<clock)this.voices.delete(voice);
      if(this.lastClock&&Math.abs(now-(this.lastClock.media+(clock-this.lastClock.context)*rate))>.08){this.restart();return}
      this.lastClock={media:now,context:clock};
      for(const event of this.events){
        if(event.start>now+.12*rate)break;
        if(!this.layers[event.kind]||event.end<=now)continue;
        const key=this.eventKey(event);if(this.scheduled.has(key))continue;this.scheduled.add(key);
        const start=clock+Math.max(.003,(event.start-now)/rate),duration=Math.max(.005,(event.end-Math.max(now,event.start))/rate);
        for(const midi of event.pitches)this.voice(event.kind,midi,start,duration,event.pitches.length,key);
      }
    }
    voice(kind,midi,start,duration,count,key=null){
      const id=this.piano.note(kind,midi,start,duration,kind==='notes'?92:76);
      if(id!=null)this.voices.add({id,kind,midi,start,end:start+duration,key});
    }
  }
  function mount(monitor,host,{onSpeed=()=>{},onChange=()=>{}}={}) {
    const button=document.createElement('button');button.id='midiMonitorButton';button.type='button';button.setAttribute('aria-haspopup','dialog');button.setAttribute('aria-expanded','false');host.append(button);
    const panel=document.createElement('section');panel.id='midiMonitorPanel';panel.className='midi-monitor-panel';panel.hidden=true;panel.setAttribute('role','dialog');panel.setAttribute('aria-label','Nghe đối chiếu');
    panel.innerHTML='<header><strong>Nghe đối chiếu</strong><button type="button" aria-label="Đóng nghe đối chiếu">×</button></header><p>Bật các lớp muốn nghe cùng lời hát. Space để phát / dừng tại con trỏ.</p><div class="midi-monitor-layers"></div><label class="midi-monitor-speed">Tốc độ nghe<select id="midiMonitorSpeed" aria-label="Tốc độ nghe"><option value="0.5">0.5×</option><option value="0.75">0.75×</option><option value="1" selected>1×</option><option value="1.25">1.25×</option><option value="1.5">1.5×</option></select></label><p class="midi-monitor-status" role="status"></p><small>Hợp âm trống không phát. MIDI dùng âm tổng hợp để kiểm tra cao độ và thời điểm.</small>';
    document.body.append(panel);
    panel.querySelector('small:last-child').textContent='Hợp âm trống không phát. Piano dùng SoundFont trên máy; không kèm file âm thanh khi xuất session.';
    const sound=document.createElement('div');sound.className='midi-monitor-sound';
    sound.innerHTML='<label>Tiếng đàn<select id="monitor-bank" aria-label="SoundFont"><option value="">Chọn SoundFont trên máy</option></select></label><label>Preset<select id="monitor-preset" aria-label="Preset piano" disabled><option>Chưa tải</option></select></label><div><button type="button" id="monitor-import">Chọn file SF2…</button><button type="button" id="monitor-retry">Tải piano</button><input type="file" accept=".sf2" hidden></div><p id="monitor-piano-status" role="status"></p>';
    panel.querySelector('.midi-monitor-speed').before(sound);
    const engine=monitor.piano,bankSelect=sound.querySelector('#monitor-bank'),presetSelect=sound.querySelector('#monitor-preset'),pianoStatus=sound.querySelector('#monitor-piano-status');
    const showPiano=()=>{
      pianoStatus.textContent=engine.message;pianoStatus.dataset.state=engine.state;
      sound.querySelector('#monitor-retry').disabled=engine.state==='loading';
      sound.querySelector('#monitor-retry').textContent=engine.state==='ready'?'Nghe thử':engine.state==='error'?'Thử tải lại':'Tải piano';
      if(engine.state==='ready'){
        const ref=engine.reference;if(![...bankSelect.options].some(o=>o.value===ref.id))bankSelect.add(new Option(ref.name,ref.id));bankSelect.value=ref.id;
        presetSelect.replaceChildren(...engine.presets.map((p,i)=>new Option(p.name,String(i))));presetSelect.disabled=false;
        presetSelect.value=String(engine.presets.findIndex(p=>['program','bankMSB','bankLSB'].every(k=>p[k]===ref.preset[k])));
      }else{presetSelect.disabled=true;if(engine.state==='idle')presetSelect.replaceChildren(new Option('Chưa tải',''))}
    };
    engine.listeners.add(showPiano);engine.onReady=()=>{monitor.applyLevels();onChange(monitor.settings())};
    const choose=async ref=>{monitor.stop();try{await engine.choose(ref);if(!monitor.audio.paused)monitor.restart()}catch(error){monitor.onError(error)}showPiano()};
    const catalogue=async()=>{try{const banks=await engine.catalogue();bankSelect.replaceChildren(new Option('Chọn SoundFont trên máy',''),...banks.map(b=>new Option(b.name,b.id)));const ref=engine.reference||engine.requested;if(ref){if(!banks.some(b=>b.id===ref.id))bankSelect.add(new Option(ref.name+' (thiếu file)',ref.id));bankSelect.value=ref.id}}catch(error){pianoStatus.textContent=error.message}};
    bankSelect.onchange=()=>{if(bankSelect.value)void choose({id:bankSelect.value,name:bankSelect.selectedOptions[0].textContent})};
    presetSelect.onchange=()=>{const preset=engine.presets[Number(presetSelect.value)];if(preset)void choose({...engine.reference,preset})};
    sound.querySelector('#monitor-retry').onclick=()=>engine.state==='ready'?engine.audition([60,64,67],.8).catch(monitor.onError):choose(engine.requested);
    const fileInput=sound.querySelector('input');sound.querySelector('#monitor-import').onclick=()=>fileInput.click();
    fileInput.onchange=async()=>{const file=fileInput.files[0];if(!file)return;try{pianoStatus.textContent='Đang nhập SoundFont…';const bank=await engine.importFile(file);await catalogue();await choose({id:bank.id,name:bank.name})}catch(error){pianoStatus.textContent=error.message;monitor.onError(error)}finally{fileInput.value=''}};
    showPiano();
    const refresh=()=>{const count=Object.values(monitor.layers).filter(Boolean).length;button.textContent=`Nghe đối chiếu · ${count}`;button.classList.toggle('monitor-enabled',monitor.layers.notes||monitor.layers.chords);button.title=Object.entries(monitor.layers).filter(([,v])=>v).map(([k])=>({source:'Audio gốc',notes:'MIDI nốt',chords:'MIDI hợp âm'}[k])).join(' + ')||'Tất cả lớp đang tắt';};
    const status=panel.querySelector('.midi-monitor-status');
    const priorStatus=monitor.onStatus;monitor.onStatus=unsupported=>{priorStatus(unsupported);status.textContent=unsupported.length&&monitor.layers.chords?`Bỏ qua ký hiệu chưa hỗ trợ: ${unsupported.join(', ')}`:!Object.values(monitor.layers).some(Boolean)?'Tất cả lớp đang tắt.':'';};
    for(const [name,label,detail] of [['source','Audio gốc','File audio đang mở của phiên'],['notes','MIDI nốt','Giai điệu đang hiển thị trên Piano Roll'],['chords','MIDI hợp âm','Cao độ và độ dài các ô Chords']]){
      const row=document.createElement('label');row.className='midi-monitor-layer';const input=document.createElement('input');input.type='checkbox';input.id=`monitor-${name}`;input.checked=monitor.layers[name];
      const text=document.createElement('span'),title=document.createElement('b'),help=document.createElement('small');title.textContent=label;help.textContent=detail;text.append(title,help);row.append(input,text);panel.querySelector('.midi-monitor-layers').append(row);
      input.onchange=()=>{monitor.setLayer(name,input.checked);refresh();monitor.onStatus(eventsFor(monitor.project(),monitor.toAudio,monitor.chords(monitor.project())).unsupported)};
      const level=document.createElement('select');level.id=`monitor-level-${name}`;level.setAttribute('aria-label',`Âm lượng ${label}`);for(const n of [20,40,60,80,100]){const option=document.createElement('option');option.value=n;option.textContent=n+'%';level.append(option)}level.value=monitor.levels[name];row.append(level);level.onchange=()=>{monitor.setLevel(name,level.value);onChange(monitor.settings())};input.addEventListener('change',()=>onChange(monitor.settings()));
    }
    const close=(focus=false)=>{panel.hidden=true;button.setAttribute('aria-expanded','false');if(focus)button.focus()};
    panel.querySelector('header button').onclick=()=>close(true);
    button.onclick=()=>{if(!panel.hidden){close();return}panel.hidden=false;button.setAttribute('aria-expanded','true');const rect=button.getBoundingClientRect();panel.style.left=`${Math.max(8,Math.min(innerWidth-panel.offsetWidth-8,rect.right-panel.offsetWidth))}px`;panel.style.top=`${Math.min(rect.bottom+8,innerHeight-panel.offsetHeight-8)}px`;monitor.onStatus(eventsFor(monitor.project(),monitor.toAudio,monitor.chords(monitor.project())).unsupported);void catalogue();panel.querySelector('input').focus()};
    document.addEventListener('pointerdown',event=>{if(!panel.contains(event.target)&&!button.contains(event.target))close()});
    document.addEventListener('keydown',event=>{if(!panel.hidden&&event.key==='Escape'){event.preventDefault();event.stopImmediatePropagation();close(true)}},true);
    window.addEventListener('resize',()=>close());
    panel.querySelector('#midiMonitorSpeed').onchange=event=>{monitor.audio.playbackRate=Number(event.target.value);onSpeed(event.target.value);onChange(monitor.settings())};
    monitor.audio.addEventListener('ratechange',()=>{panel.querySelector('#midiMonitorSpeed').value=String(monitor.audio.playbackRate)});
    monitor.onSettings=()=>{for(const k of ['source','notes','chords']){panel.querySelector(`#monitor-${k}`).checked=monitor.layers[k];panel.querySelector(`#monitor-level-${k}`).value=monitor.levels[k]}refresh()};
    refresh();return {button,panel,refresh};
  }
  window.ScoreMidiMonitor={Monitor,chordPitches,eventsFor,mount};
})();
