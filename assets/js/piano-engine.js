/* Local SF2 playback. Clock and layer routing belong to the host monitor. */
(function () {
  const base=new URL('../../../',document.currentScript.src);
  const api=path=>new URL('api/piano/'+path,base).href;
  const laneIndex={notes:0,chords:1,preview:2};
  async function responseJSON(response){const body=await response.json();if(!response.ok)throw new Error(body.detail||'Không tải được SoundFont.');return body}
  class PianoEngine {
    constructor(context){this.context=context;this.state='idle';this.message='Chưa tải tiếng piano';this.requested=null;this.reference=null;this.sequence=0;this.listeners=new Set();this.previewToken=0;this.buses={};this.generation=0}
    notify(){for(const fn of this.listeners)fn(this)}
    setReference(reference){
      const next=reference||null;if(JSON.stringify(next)===JSON.stringify(this.requested))return;
      this.dispose();this.requested=next;this.reference=null;this.state='idle';this.message='Chưa tải tiếng piano';this.notify();
    }
    dispose(){this.generation++;this.previewToken++;this.node?.port.postMessage({type:'dispose'});this.node?.disconnect();this.node?.port.close();this.node=null;for(const bus of Object.values(this.buses))bus.disconnect();this.buses={};this.pending=null;this.rejectLoad?.(new Error('Đã đổi SoundFont.'));this.rejectLoad=null}
    async catalogue(){return (await responseJSON(await fetch(api('banks')))).banks}
    async importFile(file){
      if(file.size>64*1024*1024)throw new Error('SoundFont phải có kích thước dưới 64 MB.');
      const form=new FormData();form.append('file',file);return responseJSON(await fetch(api('banks'),{method:'POST',body:form}));
    }
    async choose(reference){this.setReference(reference);if(this.state==='error'){this.dispose();this.state='idle'}return this.ensure()}
    ensure(){
      if(this.state==='ready'){this.ac=this.context();return (this.ac.state==='suspended'?this.ac.resume():Promise.resolve()).then(()=>this)}
      if(this.pending)return this.pending;
      if(this.state==='error')return Promise.reject(new Error(this.message));
      const generation=this.generation;
      this.state='loading';this.message='Đang tải tiếng piano…';this.notify();
      // Create/resume synchronously inside the user's click gesture.
      this.ac=this.context();
      const task=this.load(generation).then(()=>{if(generation!==this.generation)throw new Error('Đã đổi SoundFont.');this.state='ready';this.message=`${this.reference.name} · ${this.reference.preset.name}`;this.notify();this.onReady?.(this.reference);return this}).catch(error=>{if(generation===this.generation){this.state='error';this.message=error.message;this.node?.port.postMessage({type:'dispose'});this.node?.disconnect();this.notify()}throw error}).finally(()=>{if(generation===this.generation)this.pending=null});
      this.pending=task;return task;
    }
    async load(generation){
      const banks=await this.catalogue(),bank=this.requested?banks.find(b=>b.id===this.requested.id):banks[0];
      if(!bank)throw new Error('Thiếu SoundFont của phiên. Chọn file SF2 để nghe piano.');
      const response=await fetch(api('banks/'+bank.id));if(!response.ok)throw new Error('Không tải được SoundFont. Hãy chọn lại file SF2.');
      const buffer=await response.arrayBuffer(),hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buffer)),b=>b.toString(16).padStart(2,'0')).join('');
      if(hash!==bank.id)throw new Error('SoundFont không khớp mã kiểm tra đã lưu.');
      await this.ac.audioWorklet.addModule(new URL('static/assets/vendor/piano-worklet.js',base).href);
      if(generation!==this.generation)throw new Error('Đã đổi SoundFont.');
      const node=new AudioWorkletNode(this.ac,'score-piano',{numberOfInputs:0,numberOfOutputs:3,outputChannelCount:[2,2,2]});this.node=node;
      for(const [kind,lane] of Object.entries(laneIndex)){const bus=this.ac.createGain();bus.gain.value=kind==='preview'?.6:0;node.connect(bus,lane);bus.connect(this.ac.destination);this.buses[kind]=bus}
      const ready=await new Promise((resolve,reject)=>{
        const timeout=setTimeout(()=>reject(new Error('Tải SoundFont quá thời gian. Hãy thử lại.')),30000);
        const finish=(fn,value)=>{clearTimeout(timeout);this.rejectLoad=null;fn(value)};
        this.rejectLoad=error=>finish(reject,error);
        node.onprocessorerror=()=>{const error=new Error('Bộ phát piano bị lỗi. Hãy tải lại SoundFont.');if(this.state==='loading')finish(reject,error);else{this.state='error';this.message=error.message;node.disconnect();this.notify()}};
        node.port.onmessage=({data})=>{if(data.type==='ready')finish(resolve,data);else if(data.type==='error'){if(this.state==='loading')finish(reject,new Error(data.message));else{this.state='error';this.message=data.message;node.disconnect();this.notify()}}};
        node.port.postMessage({type:'load',buffer,preset:this.requested?.preset},[buffer]);
      });
      this.presets=ready.presets;this.reference={id:bank.id,name:this.requested?.name||bank.name,preset:ready.preset};this.requested=this.reference;
    }
    setLevel(kind,value){const gain=this.buses[kind]?.gain;if(gain){gain.cancelScheduledValues(this.ac.currentTime);gain.setTargetAtTime(value,this.ac.currentTime,.005)}}
    note(kind,midi,start,duration,velocity=92){
      if(this.state!=='ready')return null;
      const id=++this.sequence;this.node.port.postMessage({type:'note',lane:laneIndex[kind],id,midi:Math.round(midi),start,end:start+duration,velocity});return id;
    }
    cancel(id){if(id!=null)this.node?.port.postMessage({type:'cancel',id})}
    stop(kinds=['notes','chords','preview']){if(kinds.includes('preview'))this.previewToken++;this.node?.port.postMessage({type:'stop',lanes:kinds.map(k=>laneIndex[k])})}
    async audition(pitches,duration=.4,delay=0){
      this.stop(['preview']);const token=this.previewToken;await this.ensure();if(token!==this.previewToken)return;
      const start=this.ac.currentTime+Math.max(.008,delay);for(const midi of pitches)this.note('preview',midi,start,duration,92);
    }
  }
  window.ScorePiano={PianoEngine};
})();
