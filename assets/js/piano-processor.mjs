/* Bundled by tools/build-piano.mjs. Only public SpessaSynth APIs are used. */
import { SoundBankLoader, SpessaSynthProcessor } from 'spessasynth_core';

class PianoProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.synths = []; this.queue = []; this.active = [new Map(), new Map(), new Map()];
    this.port.onmessage = async ({data}) => {
      try { await this.message(data); }
      catch (error) { this.port.postMessage({type:'error', message:error.message}); }
    };
  }
  async message(data) {
    if(data.type==='dispose'){for(const synth of this.synths)synth.destroy();this.synths=[];this.queue=[];this.disposed=true;return}
    if (data.type === 'load') {
      const bank = SoundBankLoader.fromArrayBuffer(data.buffer);
      const presets = bank.presets.filter(p => !p.isDrum).map(({name,program,bankMSB,bankLSB}) => ({name,program,bankMSB,bankLSB}));
      if (!presets.length) throw new Error('SoundFont không có preset nhạc cụ.');
      const preset = data.preset ? presets.find(p => ['program','bankMSB','bankLSB'].every(k => p[k] === data.preset[k])) : presets.find(p => p.program === 0) || presets[0];
      if (!preset) throw new Error('Preset đã lưu không có trong SoundFont. Hãy chọn lại tiếng đàn.');
      this.synths = [0,1,2].map(() => {
        const synth = new SpessaSynthProcessor(sampleRate, {effectsEnabled:false,eventsEnabled:false,initialTime:currentTime});
        synth.soundBankManager.addSoundBank(bank, 'piano');
        synth.controllerChange(0,0,preset.bankMSB); synth.controllerChange(0,32,preset.bankLSB);
        synth.programChange(0,preset.program);
        synth.setSystemParameter('gain', .5);
        return synth;
      });
      await Promise.all(this.synths.map(synth=>synth.ready));
      if(!this.disposed)this.port.postMessage({type:'ready',presets,preset});
    } else if (data.type === 'stop') {
      for (const lane of data.lanes) {
        this.queue = this.queue.filter(e => e.lane !== lane);
        this.synths[lane]?.stopAll(true); this.active[lane].clear();
      }
    } else if (data.type === 'cancel') {
      this.queue = this.queue.filter(e => e.id !== data.id);
      for (let lane=0; lane<3; lane++) for (const [pitch,id] of this.active[lane]) if (id===data.id) {
        this.synths[lane].noteOff(0,pitch); this.active[lane].delete(pitch);
      }
    } else if (data.type === 'note' && this.synths.length) {
      this.queue.push({...data,time:data.start,on:true}, {...data,time:data.end,on:false});
      this.queue.sort((a,b) => a.time-b.time || Number(a.on)-Number(b.on));
    }
  }
  dispatch(event) {
    const synth=this.synths[event.lane], active=this.active[event.lane];
    if (event.on) {
      if(active.has(event.midi)) synth.noteOff(0,event.midi);
      active.set(event.midi,event.id); synth.noteOn(0,event.midi,event.velocity);
    } else if (active.get(event.midi)===event.id) {
      synth.noteOff(0,event.midi); active.delete(event.midi);
    }
  }
  process(inputs, outputs) {
    if(this.disposed)return false;
    if (!this.synths.length) return true;
    const length=outputs[0][0].length, end=currentTime+length/sampleRate;
    let offset=0;
    const render=until => {
      if(until>offset) for(let lane=0;lane<3;lane++) this.synths[lane].process(outputs[lane][0],outputs[lane][1],offset,until-offset);
      offset=until;
    };
    while(this.queue.length && this.queue[0].time<end) {
      const event=this.queue.shift();
      render(Math.max(offset,Math.min(length,Math.round((event.time-currentTime)*sampleRate))));
      this.dispatch(event);
    }
    render(length);
    return true;
  }
}
registerProcessor('score-piano', PianoProcessor);
