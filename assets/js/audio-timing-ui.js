/* Read-only waveform evidence and visual geometry; edits go through commands. */
window.ScoreTimingUI = {
  waveSample(pixel, cssWidth, pixelWidth, zoom, sampleRate, shiftSeconds=0) {
    return Math.floor((pixel * cssWidth / pixelWidth / zoom - shiftSeconds) * sampleRate);
  },
  onset(buffer, seconds, range={}) {
    if (!buffer) return null;
    const rate=buffer.sampleRate, hop=Math.max(1,Math.round(rate*.005));
    const minTime=Math.max(0,seconds-.45,range.minTime||0),maxTime=Math.min(buffer.duration||buffer.length/rate,seconds+.45,range.maxTime??Infinity);
    const begin=Math.max(0,Math.ceil(minTime*rate/hop)*hop),end=Math.min(buffer.length,Math.floor(maxTime*rate));
    const channels=Array.from({length:buffer.numberOfChannels},(_,i)=>buffer.getChannelData(i)),energy=[];
    for(let s=begin;s+hop<=end;s+=hop){let sum=0;for(const data of channels)for(let i=s;i<s+hop;i++)sum+=data[i]*data[i];energy.push(Math.sqrt(sum/(hop*channels.length)))}
    const peak=Math.max(0,...energy);if(peak<.003)return null;
    let best=null;
    for(let i=4;i<energy.length-3;i++){
      const before=(energy[i-4]+energy[i-3]+energy[i-2])/3,after=(energy[i]+energy[i+1]+energy[i+2])/3;
      if(after<peak*.18||after<before*1.8||after-before<peak*.12)continue;
      let valley=i-4;for(let k=Math.max(0,i-8);k<i;k++)if(energy[k]<energy[valley])valley=k;
      let foot=valley;const threshold=energy[valley]+(after-energy[valley])*.12;
      while(foot<i&&energy[foot]<threshold)foot++;
      const time=(begin+foot*hop)/rate,score=(after-before)/(1+Math.abs(time-seconds)*4);
      if(!best||score>best.score)best={time,score};
    }
    return best;
  },
  overlaps(notes) {
    const sorted=[...notes].sort((a,b)=>a.startSample-b.startSample),pairs=[];
    for(let i=0;i<sorted.length;i++)for(let j=i+1;j<sorted.length&&sorted[j].startSample<sorted[i].endSample;j++)pairs.push([sorted[i],sorted[j]]);
    return pairs;
  }
};
