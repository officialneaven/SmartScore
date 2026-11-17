(() => {
'use strict';
const apiPrefix=new URLSearchParams(location.search).get('api_prefix')||'';
if(apiPrefix){const nativeFetch=window.fetch.bind(window);window.fetch=(input,init)=>{if(typeof input==='string'&&input.startsWith('/api/'))input=`${apiPrefix}${input}`;return nativeFetch(input,init)}}
if(new URLSearchParams(location.search).get('embed')==='1')document.body.dataset.embed='true';
const $=s=>document.querySelector(s), NS='http://www.w3.org/2000/svg';
const state={project:null,activeSession:null,sessionSummaries:[],sessionLyricsSaveTimer:null,sessionLyricsSaveChain:Promise.resolve(),sessionLoadToken:0,sessionLoading:false,sessionLoadStages:{},rawLyricsDraft:null,audioBuffer:null,audioBlob:null,referenceMidiBlob:null,audioUrl:null,selectedId:null,selectedLyricId:null,previewMidi:null,previewOctave:4,history:[],future:[],loopNote:false,synthNodes:[],scheduler:null,lastScheduled:0,analysisAbort:false,processing:{status:'idle',progress:0,label:''},operationId:0,operationController:null,importMode:'AUDIO',importEngine:'AUTO',pendingManualBpm:null,pendingManualMeter:null,pendingManualKey:null,dragNote:null,page:0,pageSize:8,viewMode:'all',mainView:'notation',audioFlowZoom:48,audioRollScrollTop:0,editorMode:'view',autoShiftLyrics:localStorage.getItem('scorelocal.lyrics-shift-mode')!=='single',scoreScale:.9,zoom:1,crossModalData:null,crossModalKey:'',crossModalFilter:'all',crossModalFindingLimit:24,_crossModalTransform:null,_crossModalFrame:0,_totalPages:1,_page:0,_dragBefore:null,_prBlocks:[]};
document.body.dataset.mainView=state.mainView;
function commitExpectedArrangementBars(){
  const input=$('#expectedBarCountInput');if(!input||!state.project)return;
  const raw=String(input.value||'').trim(),value=raw?Number(raw):null,project=state.project.project||(state.project.project={});
  if(raw&&(!Number.isInteger(value)||value<1||value>999)){toast('Expected bars must be a whole number from 1 to 999');input.value=project.expectedBarCount||'';return}
  if(value==null&&!project.expectedBarCount)return;
  if(value===Number(project.expectedBarCount)&&project.expectedBarCountSource==='USER_REFERENCE')return;
  pushCommand('Set expected arrangement bars',()=>{
    if(value==null){delete state.project.project.expectedBarCount;delete state.project.project.expectedBarCountSource}
    else{state.project.project.expectedBarCount=value;state.project.project.expectedBarCountSource='USER_REFERENCE'}
  });
}
const SCORE_FONT_STORAGE_KEY='scorelocal.score-fonts.v1';
const SCORE_FONT_DEFAULTS=Object.freeze({music:'Bravura',text:'Splentinex',lyrics:'Splentinex'});
let activeScoreFontSettings={...SCORE_FONT_DEFAULTS};
function readScoreFontSettings(){try{const value=JSON.parse(localStorage.getItem(SCORE_FONT_STORAGE_KEY)||'{}');return{music:'Bravura',text:['Splentinex','Georgia','System Sans'].includes(value.text)?value.text:SCORE_FONT_DEFAULTS.text,lyrics:['Splentinex','Georgia','System Sans'].includes(value.lyrics)?value.lyrics:SCORE_FONT_DEFAULTS.lyrics}}catch{return{...SCORE_FONT_DEFAULTS}}}
function scoreFontStack(name){if(name==='System Sans')return'system-ui,"Segoe UI",Arial,sans-serif';if(name==='Georgia')return'Georgia,"Times New Roman",serif';return'"Splentinex","Times New Roman",Georgia,serif'}
function scoreMusicGlyphCodepoint(bravuraCodepoint){return bravuraCodepoint}
function scoreMusicGlyph(bravuraCodepoint){return String.fromCodePoint(scoreMusicGlyphCodepoint(bravuraCodepoint))}
function applyScoreFontSettings(preferences=readScoreFontSettings()){activeScoreFontSettings={...preferences};const root=document.documentElement;root.style.setProperty('--score-music-font',`"${preferences.music}"`);root.style.setProperty('--score-text-font',scoreFontStack(preferences.text));root.style.setProperty('--score-lyrics-font',scoreFontStack(preferences.lyrics));const music=$('#musicFontSelect'),text=$('#textFontSelect'),lyrics=$('#lyricsFontSelect');if(music)music.value=preferences.music;if(text)text.value=preferences.text;if(lyrics)lyrics.value=preferences.lyrics}
function initScoreFontControls(){const preferences=readScoreFontSettings(),controls={music:$('#musicFontSelect'),text:$('#textFontSelect'),lyrics:$('#lyricsFontSelect')};for(const[kind,control]of Object.entries(controls)){if(!control)continue;control.value=preferences[kind];control.addEventListener('change',()=>{const next=readScoreFontSettings();next[kind]=control.value;try{localStorage.setItem(SCORE_FONT_STORAGE_KEY,JSON.stringify(next))}catch{}applyScoreFontSettings(next);lyricWidthCache.clear();if(state.project)renderScore()})}applyScoreFontSettings(preferences)}
$('#bpmInput').value='';$('#bpmInput').placeholder='Enter BPM or load MIDI';
const audio=$('#audio');
const midiNames=['C','C#','D','D#','E','F','F#','G','G#','A','A#','B'];
const whiteSemis=[0,2,4,5,7,9,11], blackDefs=[{s:1,left:9.3},{s:3,left:23.6},{s:6,left:51.9},{s:8,left:66.2},{s:10,left:80.5}];
function uuid(){return crypto.randomUUID?crypto.randomUUID():'id_'+Date.now()+'_'+Math.random().toString(36).slice(2)}
function toast(t){const el=$('#toast');el.textContent=t;el.classList.add('show');setTimeout(()=>el.classList.remove('show'),1500)}
function fmtTime(s){if(!isFinite(s))return'00:00.000';const m=Math.floor(s/60),r=s-m*60;return String(m).padStart(2,'0')+':'+r.toFixed(3).padStart(6,'0')}
function noteName(m){return midiNames[(m%12+12)%12]+(Math.floor(m/12)-1)}
function scoreNum(varName,fallback){const v=getComputedStyle(document.documentElement).getPropertyValue(varName);const n=parseFloat(v);return Number.isFinite(n)?n:fallback}
function scoreLayout(){const configured=scoreNum('--score-measures-per-system',4);return {w:scoreNum('--score-view-w',900),left:scoreNum('--score-staff-left',42),right:scoreNum('--score-staff-right',24),systemH:state._effectiveSystemH||scoreNum('--score-system-h',90),configuredMeasuresPerSystem:configured,mPerSystem:state._effectiveMeasuresPerSystem||configured}}
function scoreSystemRanges(measureCount=buildMeasures(state.project).length){const ranges=state._scoreSystemRanges;if(Array.isArray(ranges)&&ranges.length&&ranges.at(-1).end===measureCount)return ranges;const per=Math.max(1,scoreLayout().mPerSystem),fallback=[];for(let start=0;start<measureCount;start+=per)fallback.push({start,end:Math.min(measureCount,start+per)});return fallback}
function scoreSystemForMeasure(measureIndex,ranges=scoreSystemRanges()){if(!ranges.length||measureIndex<0)return 0;let low=0,high=ranges.length-1;while(low<high){const mid=(low+high)>>1;if(measureIndex<ranges[mid].end)high=mid;else low=mid+1}return low}
function scoreSystemRange(systemIndex,ranges=scoreSystemRanges()){return ranges[systemIndex]||{start:0,end:0}}
function scoreSystemRangesSignature(ranges=scoreSystemRanges()){return ranges.map(range=>`${range.start}-${range.end}`).join(',')}
function systemTopOffset(systemAbs,originAbs=0){const offsets=state._systemTopOffsets;if(offsets&&Number.isFinite(offsets[systemAbs])&&Number.isFinite(offsets[originAbs]))return offsets[systemAbs]-offsets[originAbs];return(systemAbs-originAbs)*(state._effectiveSystemH||scoreNum('--score-system-h',90))}
function systemAtViewY(y,originAbs,endAbs){const localY=y-ScoreLayoutEngine.SYSTEM_TOP;for(let system=originAbs;system<endAbs;system++){if(localY>=systemTopOffset(system,originAbs)&&localY<systemTopOffset(system+1,originAbs))return system}return-1}
const SCORE_CHORD_SCALE=.9;
function scoreChordWidth(text){return Math.max(22,Math.min(102,([...String(text||'')].length*7.2+10)*SCORE_CHORD_SCALE))}
function refinedDisplaySampleForChord(chord,project=state.project){const anchor=(project?.notes||[]).find(note=>note.id===chord?.anchorNoteId);return anchor?refinedDisplaySampleForNote(anchor,project):Number(chord?.startSample)||0}
function scoreMarkersByMeasure(project,measures){
  const byMeasure=measures.map(()=>[]),add=(sample,width,lane,extra={})=>{const mi=measureIndexAtSample(sample,measures);if(mi>=0)byMeasure[mi].push({sample,width,lane,...extra})};
  for(const note of project?.notes||[])add(refinedDisplaySampleForNote(note,project),14,'note',{note});
  const lyrics=lyricMarkerEntries(project);for(const item of lyrics.placed)add(item.sample,lyricLabelWidth(item.text),'word',{lyric:true});for(const item of lyrics.unplaced)add(item.sample,lyricLabelWidth(item.text),'word',{lyric:true,unplaced:true});
  const chordGroups=new Map();for(const chord of chordFlow(project)){const sample=Math.round(refinedDisplaySampleForChord(chord,project));if(!chordGroups.has(sample))chordGroups.set(sample,[]);chordGroups.get(sample).push(chord)}
  for(const [sample,chords]of chordGroups){const width=chords.reduce((sum,chord)=>sum+scoreChordWidth(chord.symbol),Math.max(0,chords.length-1)*4);add(sample,width,'chord',{chords,chordEndSamples:chords.map(chord=>chordEventEndSample(chord,project))})}
  for(const tempo of project?.project?.tempoMap||[])add(tempo.startSample,32,'tempo',{tempo});
  for(const mark of project?.project?.dynamics||[])add(mark.startSample,24,'dynamics',{mark});
  return byMeasure;
}
function ensureEngravingLayout(project=state.project){if(!project)return null;const current=project.engravingLayout;if(!current||typeof current!=='object'||current.version!==1)project.engravingLayout={version:1,barOverrides:{}};if(!project.engravingLayout.barOverrides||typeof project.engravingLayout.barOverrides!=='object')project.engravingLayout.barOverrides={};return project.engravingLayout}
function measureLayoutKey(measure,index){return Number.isInteger(index)?`bar:${index+1}`:`sample:${Math.max(0,Math.round(Number(measure?.startSample)||0))}`}
function measureLayoutOverride(project,measure,index){return project?.engravingLayout?.version===1?project.engravingLayout.barOverrides?.[measureLayoutKey(measure,index)]||{}:{}}
function scoreTemplateGap(spread){const defaults={X:2,S:4,M:6,L:8},tier=['X','S','M','L'].includes(spread)?spread:'X';return scoreNum(`--score-gap-${tier.toLowerCase()}`,defaults[tier])}
function scoreTemplateFactor(length){const defaults={X:.56,S:.72,M:.88,L:1},tier=['X','S','M','L'].includes(length)?length:'X';return scoreNum(`--score-size-${tier.toLowerCase()}-factor`,defaults[tier])}
function autoSpreadTemplate(groups,targetWidth){for(const tier of ['L','M','S','X'])if(ScoreLayoutEngine.minimumWidth(groups,8,scoreTemplateGap(tier))<=targetWidth+.5)return tier;return'X'}
function scoreMeasureTemplate(project,measure,markers,standardWidth,index){
  const groups=ScoreLayoutEngine.groupMarkers(markers||[]),base=Math.max(72,ScoreLayoutEngine.minimumWidth(groups,8,2)),override=measureLayoutOverride(project,measure,index),ratio=base/Math.max(1,standardWidth);
  const autoLength=ratio<=.36?'X':ratio<=.52?'S':ratio<=.72?'M':'L',length=['X','S','M','L'].includes(override.length)?override.length:autoLength,lengthFactor=scoreTemplateFactor(length),targetWidth=standardWidth*lengthFactor,autoSpread=autoSpreadTemplate(groups,targetWidth),spread=['X','S','M','L'].includes(override.spread)?override.spread:autoSpread,gap=scoreTemplateGap(spread),contentWidth=Math.max(72,ScoreLayoutEngine.minimumWidth(groups,8,gap)),minimumWidth=contentWidth,manualLength=['X','S','M','L'].includes(override.length),manualSpread=['X','S','M','L'].includes(override.spread);
  return{key:measureLayoutKey(measure,index),length,spread,gap,baseWidth:base,contentWidth,targetWidth,minimumWidth,weight:Math.max(1,targetWidth),manualLength,manualSpread}
}
function scoreMeasureMinimums(project,measures,markersByMeasure,layout){
  const per=Math.max(1,layout.configuredMeasuresPerSystem||4),prefix=staffPrefixWidth(project,1),standard=(layout.w-layout.left-layout.right-prefix)/per;return measures.map((measure,index)=>scoreMeasureTemplate(project,measure,markersByMeasure[index],standard,index));
}
function scoreMeasureVoiceWeights(project,measures){
  const sr=project?.source?.sampleRate||44100,threshold=sr*.12,notes=project?.notes||[];
  return measures.map(measure=>{
    const intervals=notes.map(note=>{const start=refinedDisplaySampleForNote(note,project),duration=Math.max(1,(Number(note.endSample)||0)-(Number(note.startSample)||0));return{start:Math.max(measure.startSample,start),end:Math.min(measure.endSample,start+duration)}}).filter(item=>item.end>item.start).sort((a,b)=>a.start-b.start),merged=[];
    for(const interval of intervals){const last=merged.at(-1);if(last&&interval.start-last.end<=threshold)last.end=Math.max(last.end,interval.end);else merged.push({...interval})}
    const voiced=merged.reduce((sum,item)=>sum+item.end-item.start,0),span=Math.max(1,measure.endSample-measure.startSample),silent=Math.max(0,span-voiced);
    return{voiced,silent,weight:voiced+Math.min(silent,sr*.16)};
  });
}
function buildScoreSystemRanges(project,measures,layout){
  if(!measures.length)return[];const configured=Math.max(2,Math.min(8,layout.configuredMeasuresPerSystem||4)),markersByMeasure=scoreMarkersByMeasure(project,measures),templates=scoreMeasureMinimums(project,measures,markersByMeasure,layout),widthPrefix=[0];for(const item of templates)widthPrefix.push(widthPrefix.at(-1)+item.minimumWidth);
  // Choose all line breaks together. Greedy packing makes one line sparse and
  // the next crowded, especially at page ends. This objective prefers 3–4
  // measures per system, keeps every line within its real width, and only
  // permits a single-measure system when that bar alone is genuinely overfull.
  const best=Array(measures.length+1).fill(null);best[0]={cost:0,previous:-1,range:null};
  for(let start=0;start<measures.length;start++){
    const prefix=staffPrefixWidth(project,start===0?0:1),available=Math.max(120,layout.w-layout.left-layout.right-prefix),prior=best[start];if(!prior)continue;
    for(let count=1;count<=configured&&start+count<=measures.length;count++){
      const end=start+count,contentWidth=widthPrefix[end]-widthPrefix[start],overfull=contentWidth>available+.5;
      if(count>1&&overfull)break;
      const fill=contentWidth/available,underfill=count===1&&!overfull?28:count===2?5:count===3?1:0,raggedness=Math.pow(Math.max(0,1-fill),2)*.7,overfullPenalty=overfull?2:0,cost=prior.cost+underfill+raggedness+overfullPenalty+.02;
      if(!best[end]||cost<best[end].cost)best[end]={cost,previous:start,range:{start,end,availableWidth:available,contentWidth,overfull}};
    }
  }
  const ranges=[];for(let end=measures.length;end>0;){const step=best[end];if(!step?.range){const start=Math.max(0,end-1);ranges.unshift({start,end,availableWidth:layout.w-layout.left-layout.right,contentWidth:templates[start]?.minimumWidth||0,overfull:true});end=start;continue}ranges.unshift(step.range);end=step.previous}
  return ranges;
}
function layoutUnplacedLyrics(project,measures,w,left,right,mPerSystem){
  const bySystem=new Map(),positions=new Map(),rowCounts=new Map();
  for(const syl of [...(project?.lyricsDocument?.syllables||[])].filter(item=>!item.attachedNoteIds?.length&&item.targetSample!=null&&Number.isFinite(Number(item.targetSample)))){
    const sample=Math.max(0,Math.min(Math.round(scoreTimelineDuration(project)*(project.source.sampleRate||44100)),refinedDisplaySampleForWord(syl,project))),mi=measureIndexAtSample(sample,measures),system=scoreSystemForMeasure(mi),x=sampleToX(project.source.sampleRate||44100,sample,measures,w,left,right,mPerSystem),width=lyricLabelWidth(syl.text);
    if(!bySystem.has(system))bySystem.set(system,[]);bySystem.get(system).push({id:syl.id,system,x,width,sample});
  }
  for(const [system,items] of bySystem){const packed=ScoreLayoutEngine.packRows(items);for(const item of packed.placements)positions.set(item.id,{system,lane:item.row,x:item.x});rowCounts.set(system,packed.rowCount)}
  return{positions,rowCounts,maxRows:Math.max(0,...rowCounts.values())};
}
function scoreA4PageMetrics(viewWidth){
  const paper=document.querySelector('.paper'),svg=document.querySelector('#scoreSvg'),paperRect=paper?.getBoundingClientRect(),svgWidth=svg?.getBoundingClientRect().width||viewWidth,scale=svgWidth>0?svgWidth/viewWidth:1,style=paper?getComputedStyle(paper):null,paperWidth=paperRect?.width||scoreNum('--score-page-max',794),pageHeight=paperWidth*297/210,padTop=parseFloat(style?.paddingTop)||0,padBottom=parseFloat(style?.paddingBottom)||0,headHeight=paper?.querySelector('.paper-head')?.getBoundingClientRect().height||64,contentHeight=Math.max(0,pageHeight-padTop-padBottom),gap=18/Math.max(.01,scale);
  return{firstBodyHeight:Math.max(viewWidth*.8,(contentHeight-headHeight)/Math.max(.01,scale)),bodyHeight:Math.max(viewWidth*.8,contentHeight/Math.max(.01,scale)),gap};
}
function buildVerticalLaneLayout(project,measures,mPerSystem,unplacedRows=new Map()){
  const ranges=scoreSystemRanges(measures.length),count=ranges.length,keyInfo=keySignatureInfo(project),e4=staffStepForMidi(64,keyInfo),systems=Array.from({length:count},()=>({topRel:Infinity,bottomRel:-Infinity,staffOffset:50,lyricOffset:132,dynamicsOffset:168}));
  for(const note of project.notes||[]){const mi=measureIndexAtSample(note.startSample,measures);if(mi<0)continue;const si=scoreSystemForMeasure(mi,ranges),layout=systems[si];if(!layout)continue;const step=staffStepForMidi(note.midi,keyInfo),headY=48-(step-e4)*6,stemDown=step>=staffStepForMidi(71,keyInfo),glyph=durationGlyph(note,project),flagExtra=glyph.flags?14+Math.max(0,glyph.flags-1)*5:0,hasStem=glyph.type!=='whole',top=!hasStem||stemDown?headY-7:Math.min(headY-7,headY-34-flagExtra),bottom=hasStem&&stemDown?Math.max(headY+7,headY+37):headY+7;layout.topRel=Math.min(layout.topRel,top);layout.bottomRel=Math.max(layout.bottomRel,bottom)}
  const minSystemHeight=scoreNum('--score-system-h',90),hasDynamics=(project.project?.dynamics||[]).length>0;
  for(let si=0;si<systems.length;si++){const item=systems[si];if(!Number.isFinite(item.topRel)){item.topRel=0;item.bottomRel=48}item.staffOffset=Math.max(50,42-item.topRel);item.lyricOffset=item.staffOffset+Math.max(68,item.bottomRel+14);const rows=Math.max(0,unplacedRows.get(si)||0),lastWordY=item.lyricOffset+18+Math.max(0,rows-1)*ScoreLayoutEngine.ROW_GAP;item.lastWordY=lastWordY;item.dynamicsOffset=Math.max(lastWordY+18,item.lyricOffset+30)}
  // Give each system only the vertical room its notes and lyric lane need. A
  // single high or low note must not add blank space between every other system.
   for(let si=0;si<systems.length;si++){const item=systems[si],nextStaffOffset=systems[si+1]?.staffOffset??50,contentBottom=hasDynamics?item.dynamicsOffset:item.lastWordY;item.height=Math.max(minSystemHeight,contentBottom+16-nextStaffOffset)}
   const pageSize=Math.max(1,state.pageSize||8),metrics=scoreA4PageMetrics(scoreLayout().w),offsets=[0],pageStarts=[0],pageHeights=[];
   for(let si=0;si<systems.length;si++){
     let nextTop=offsets[si]+systems[si].height;
     if((si+1)%pageSize===0&&si<systems.length-1){
       const pageIndex=Math.floor(si/pageSize),pageStart=pageStarts[pageIndex]||0,bodyHeight=pageIndex===0?metrics.firstBodyHeight:metrics.bodyHeight,contentBottom=offsets[si]-pageStart+Math.max(systems[si].height,(systems[si].lastWordY||132)+24,(systems[si].staffOffset||50)+54),pageHeight=Math.max(bodyHeight,contentBottom+12);
       pageHeights[pageIndex]=pageHeight;nextTop=pageStart+pageHeight+metrics.gap;pageStarts[pageIndex+1]=nextTop;
     }
     offsets.push(nextTop);
   }
   const totalPages=Math.max(1,Math.ceil(systems.length/pageSize)),lastPage=totalPages-1,lastStart=pageStarts[lastPage]||0,lastSystem=Math.max(0,systems.length-1),lastContent=systems.length?offsets[lastSystem]-lastStart+Math.max(systems[lastSystem].height,(systems[lastSystem].lastWordY||132)+24,(systems[lastSystem].staffOffset||50)+54):0;
   pageHeights[lastPage]=Math.max(lastPage===0?metrics.firstBodyHeight:metrics.bodyHeight,lastContent+12);
   const pageGeometry={pageSize,pageStarts,pageHeights,gap:metrics.gap,metrics,totalHeight:lastStart+pageHeights[lastPage]};
  return{systems,systemHeight:Math.max(minSystemHeight,...systems.map(item=>item.height)),offsets,pageGeometry};
}
function freq(m){return 440*Math.pow(2,(m-69)/12)}
function deepCopy(x){return structuredClone?structuredClone(x):JSON.parse(JSON.stringify(x))}
 function refinedOutputIsCurrent(project){const output=project?.refinedOutput;return output?.schema==='scorelocal.refined-output/v1'&&Number(output.sourceProjectRevision||0)===Number(project?.revision||0)}
 function bindRefinedOutputFlows(project){if(!refinedOutputIsCurrent(project))return project;const flows=project.refinedOutput.flows||{};if(Array.isArray(flows.notes?.events))project.notes=flows.notes.events;if(Array.isArray(flows.lyrics?.events)&&project.lyricsDocument)project.lyricsDocument.syllables=flows.lyrics.events;if(Array.isArray(flows.chords?.events)&&project.project)project.project.chords=flows.chords.events;return project}
 function scoreNotes(project){return refinedOutputIsCurrent(project)&&Array.isArray(project.refinedOutput.flows?.notes?.events)?project.refinedOutput.flows.notes.events:(project?.notes||[])}
 function scoreLyrics(project){return refinedOutputIsCurrent(project)&&Array.isArray(project.refinedOutput.flows?.lyrics?.events)?project.refinedOutput.flows.lyrics.events:(project?.lyricsDocument?.syllables||[])}
 function scoreChords(project){return refinedOutputIsCurrent(project)&&Array.isArray(project.refinedOutput.flows?.chords?.events)?project.refinedOutput.flows.chords.events:(project?.project?.chords||[])}
 function noteView(note){return note?.id?state._noteViews?.get(note.id)||null:null}
function noteById(id,project=state.project){
  if(!project||!id)return null;
   const notes=scoreNotes(project);let cache=state._noteByIdCache;
  if(cache?.project!==project||cache.notes!==notes||cache.length!==notes.length){const byId=new Map();for(const note of notes)if(!byId.has(note.id))byId.set(note.id,note);cache={project,notes,length:notes.length,byId};state._noteByIdCache=cache}
  return cache.byId.get(id)||null;
}
function getNote(id=state.selectedId){return noteById(id)}
function currentRevision(){return state.project?.revision||0}
function mutateProjectCandidate(base,mutator){const canonical=state.project,candidate=deepCopy(base);state.project=candidate;try{mutator();return state.project}catch(error){throw error}finally{state.project=canonical}}
function validateRefinedCandidate(project,{allowLyricsOnly=false,midiGuide=false}={}){
  const errors=[],notes=Array.isArray(project?.notes)?project.notes:[],doc=project?.lyricsDocument,rawLyrics=String(project?.lyricsText??doc?.rawSource??''),spoken=(doc?.syllables||[]).filter(s=>s.kind!=='PLACEHOLDER'),hasLyrics=!!rawLyrics.trim();
  if(!project)errors.push('No project candidate');
  if(hasLyrics&&(!doc||doc.rawSource!==rawLyrics))errors.push('Parsed lyrics do not match the supplied wording');
  if(!notes.length&&!allowLyricsOnly)errors.push('No genuine note events were produced');
  const manualBpm=Number(project?.analysis?.manualBpm),midiTempo=(project?.project?.tempoMap||[]).some(item=>Number(item?.bpm)>=40&&Number(item?.bpm)<=240),midiDirect=project?.analysis?.pitchEngine==='MIDI-direct'&&Number(project?.analysis?.detectedBpm)>=40&&Number(project?.analysis?.detectedBpm)<=240;
  if(!allowLyricsOnly&&!midiGuide&&!(manualBpm>=40&&manualBpm<=240))errors.push('Enter BPM from 40 to 240 before promoting an audio-derived score');
  if(!allowLyricsOnly&&midiGuide&&!(manualBpm>=40&&manualBpm<=240)&&!midiTempo&&!midiDirect)errors.push('The MIDI guide has no usable tempo; enter BPM before promoting it');
  if(notes.length&&!(Number(project?.source?.duration)>0))errors.push('Score candidate has no audio duration');
  const sr=Number(project?.source?.sampleRate)||44100,audioEnd=Number(project?.source?.duration)>0?Number(project.source.duration)*sr:Infinity,seen=new Set();
  for(const note of notes){
    if(!note?.id||seen.has(note.id)){errors.push('Note IDs are missing or duplicated');break}seen.add(note.id);
    if(!Number.isFinite(Number(note.startSample))||!Number.isFinite(Number(note.endSample))||Number(note.endSample)<=Number(note.startSample)||Number(note.startSample)<0||Number(note.endSample)>audioEnd+sr*.25||!Number.isInteger(Number(note.midi))||Number(note.midi)<0||Number(note.midi)>127){errors.push(`Invalid note event: ${note.id||'unknown'}`);break}
  }
  const ownerCount=new Map(notes.map(n=>[n.id,0]));
  if(notes.length&&hasLyrics){
    for(const word of spoken){const ids=[...new Set((word.attachedNoteIds||[]).filter(id=>ownerCount.has(id)))];if(!ids.length)errors.push(`Lyrics word is not attached to a note: ${word.text}`);if(ids.length>2)errors.push(`Lyrics word is attached to more than two notes: ${word.text}`);for(const id of ids)ownerCount.set(id,(ownerCount.get(id)||0)+1)}
    for(const note of notes){if(/(?:INST|ACCOMP)/i.test(String(note.source||'')))continue;if(!(ownerCount.get(note.id)>0))errors.push(`Vocal note has no lyrics word: ${note.id}`);else if(ownerCount.get(note.id)>2)errors.push(`Note has more than two lyrics words: ${note.id}`)}
  }
  if(!hasLyrics&&spoken.length)errors.push('Parsed lyric tokens have no raw lyrics source');
  return{ok:errors.length===0,errors,words:spoken.length,notes:notes.length,matchedWords:spoken.filter(s=>(s.attachedNoteIds||[]).some(id=>ownerCount.has(id))).length};
}
async function promoteRefinedCandidate(candidate,{label,baseRevision,baseLyrics,midiGuide=false,allowLyricsOnly=false}={}){
  const validation=validateRefinedCandidate(candidate,{midiGuide,allowLyricsOnly});
  if(!validation.ok)return{ok:false,validation};
  if((state.project?.revision||0)!==baseRevision||String($('#lyricsInput').value||'')!==String(baseLyrics||''))return{ok:false,stale:true,validation};
  const previous=state.project,previousHistory=state.history.slice(),previousFuture=state.future.slice();
  state.future=[];candidate.revision=Math.max(Number(candidate.revision)||0,baseRevision+1);candidate.updatedAt=new Date().toISOString();candidate.canonicalRefinement={state:validation.notes?'SCORE_REFINED':'LYRICS_REFINED',label,refinedAt:candidate.updatedAt,parentRevision:baseRevision,validation:{words:validation.words,notes:validation.notes,matchedWords:validation.matchedWords}};
  state.project=candidate;state.selectedId=null;state.selectedLyricId=null;renderAll();
  if(!await saveProject()){state.project=previous;state.history=previousHistory;state.future=previousFuture;renderAll();return{ok:false,saveFailed:true,validation}}
  state.rawLyricsDraft=String(candidate.lyricsText??candidate.lyricsDocument?.rawSource??'');
  $('#saveStatus').dataset.state='complete';$('#saveStatus').textContent=`Saved ${candidate.canonicalRefinement.state.replace('_',' ').toLowerCase()} snapshot ✓`;
  if(previous){state.history.push(deepCopy(previous));if(state.history.length>100)state.history.shift()}
  return{ok:true,validation};
}
function markDirty(){if(!state.project)return;state.project.updatedAt=new Date().toISOString();$('#saveStatus').dataset.state='saving';$('#saveStatus').textContent='Saving…';clearTimeout(markDirty.t);markDirty.t=setTimeout(()=>{state._autoSaveQueued=true;void flushProjectAutosave()},500)}
async function flushProjectAutosave(){
  if(state._autoSaveRunning)return;state._autoSaveRunning=true;
  try{while(state._autoSaveQueued){state._autoSaveQueued=false;const project=state.project;if(!project)continue;const sessionId=state.activeSession?.id||null,revision=project.revision||0,saved=await saveProject(project,sessionId);if(!saved)break;if(state.project===project&&(state.activeSession?.id||null)===sessionId&&(state.project.revision||0)===revision&&!state._autoSaveQueued){$('#saveStatus').dataset.state='saved';$('#saveStatus').textContent='Saved ✓'}}}
  finally{state._autoSaveRunning=false;if(state._autoSaveQueued)void flushProjectAutosave()}
}
function pushCommand(label,mutator){if(!state.project)return;const before=deepCopy(state.project);mutator();state.project.revision=(state.project.revision||0)+1;state.project.lastCommand=label;state.history.push(before);if(state.history.length>100)state.history.shift();state.future=[];if(/\b(?:add|edit|delete) chord flow event\b/i.test(label)){renderChords();renderScore();renderPageFoot();renderAudioFlow()}else renderAll();markDirty()}
function undo(){if(!state.history.length||!state.project)return;state.future.push(deepCopy(state.project));state.project=state.history.pop();state.selectedId=null;renderAll();markDirty()}
function redo(){if(!state.future.length||!state.project)return;state.history.push(deepCopy(state.project));state.project=state.future.pop();state.selectedId=null;renderAll();markDirty()}

async function openDB(){return new Promise((res,rej)=>{const r=indexedDB.open('ScoreLocalV3',1);r.onupgradeneeded=()=>{const db=r.result;if(!db.objectStoreNames.contains('projects'))db.createObjectStore('projects',{keyPath:'id'});if(!db.objectStoreNames.contains('audio'))db.createObjectStore('audio',{keyPath:'projectId'})};r.onsuccess=()=>res(r.result);r.onerror=()=>rej(r.error)})}
async function saveProject(project=state.project,sessionId=state.activeSession?.id){if(!project)return false;if(sessionId){try{project.sessionId=sessionId;const saveRevision=Number(project.revision)||0,saved=await sessionRequest(`/api/sessions/${encodeURIComponent(sessionId)}/project`,{method:'PUT',body:project});if(saved?.project?.refinedOutput&&state.project===project&&(Number(project.revision)||0)===saveRevision){project.refinedOutput=saved.project.refinedOutput;bindRefinedOutputFlows(project)}return true}catch(e){console.error(e);$('#saveStatus').dataset.state='error';$('#saveStatus').textContent=`Save failed · ${e.message||'local database unavailable'}`;return false}}let localSaved=false;try{const db=await openDB();const tx=db.transaction(['projects','audio'],'readwrite');tx.objectStore('projects').put(project);if(state.audioBlob||state.referenceMidiBlob)tx.objectStore('audio').put({projectId:project.id,blob:state.audioBlob||null,midiBlob:state.referenceMidiBlob||null});await new Promise((r,j)=>{tx.oncomplete=r;tx.onerror=()=>j(tx.error)});localStorage.setItem('scorelocal:last',project.id);localSaved=true}catch(e){console.warn(e)}if(!localSaved){$('#saveStatus').dataset.state='error';$('#saveStatus').textContent='Save failed · storage unavailable';return false}return true}
async function loadLast(){const id=localStorage.getItem('scorelocal:last');if(!id)return toast('No saved project');try{const db=await openDB();const tx=db.transaction(['projects','audio'],'readonly');const pReq=tx.objectStore('projects').get(id),aReq=tx.objectStore('audio').get(id);const [p,a]=await Promise.all([new Promise((r,j)=>{pReq.onsuccess=()=>r(pReq.result);pReq.onerror=()=>j(pReq.error)}),new Promise((r,j)=>{aReq.onsuccess=()=>r(aReq.result);aReq.onerror=()=>j(aReq.error)})]);if(!p)return toast('Saved project missing');state.project=p;state.rawLyricsDraft=state.project.lyricsText??state.project.lyricsDocument?.rawSource??'';if(!state.project.lyricsDocument)state.project.lyricsDocument=parseLyrics(state.project.lyricsText||'');state.audioBlob=a?.blob||null;state.referenceMidiBlob=a?.midiBlob||null;if(state.audioBlob){await setAudioBlob(state.audioBlob,false)}renderAll();toast('Project reopened')}catch(e){console.error(e);toast('Could not reopen project')}}

function sha256Fallback(bytes){
 const K=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
 const rotr=(x,n)=>(x>>>n)|(x<<(32-n));const bitLen=bytes.length*8;const total=((bytes.length+9+63)>>6)<<6;const msg=new Uint8Array(total);msg.set(bytes);msg[bytes.length]=0x80;const dv=new DataView(msg.buffer);const hi=Math.floor(bitLen/0x100000000),lo=bitLen>>>0;dv.setUint32(total-8,hi,false);dv.setUint32(total-4,lo,false);
 let H=[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19],w=new Uint32Array(64);
 for(let off=0;off<total;off+=64){for(let i=0;i<16;i++)w[i]=dv.getUint32(off+i*4,false);for(let i=16;i<64;i++){const s0=rotr(w[i-15],7)^rotr(w[i-15],18)^(w[i-15]>>>3),s1=rotr(w[i-2],17)^rotr(w[i-2],19)^(w[i-2]>>>10);w[i]=(w[i-16]+s0+w[i-7]+s1)>>>0}let [a,b,c,d,e,f,g,h]=H;for(let i=0;i<64;i++){const S1=rotr(e,6)^rotr(e,11)^rotr(e,25),ch=(e&f)^((~e)&g),t1=(h+S1+ch+K[i]+w[i])>>>0,S0=rotr(a,2)^rotr(a,13)^rotr(a,22),maj=(a&b)^(a&c)^(b&c),t2=(S0+maj)>>>0;h=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0}H=[(H[0]+a)>>>0,(H[1]+b)>>>0,(H[2]+c)>>>0,(H[3]+d)>>>0,(H[4]+e)>>>0,(H[5]+f)>>>0,(H[6]+g)>>>0,(H[7]+h)>>>0]}
 return H.map(x=>x.toString(16).padStart(8,'0')).join('')}
async function sha256(file){const buf=await file.arrayBuffer();if(globalThis.crypto?.subtle){const h=await globalThis.crypto.subtle.digest('SHA-256',buf);return [...new Uint8Array(h)].map(b=>b.toString(16).padStart(2,'0')).join('')}return sha256Fallback(new Uint8Array(buf))}
async function setAudioBlob(blob,decode=true,shouldApply=()=>true){if(!shouldApply())return false;const nextUrl=URL.createObjectURL(blob),previousUrl=state.audioUrl;state.audioBlob=blob;state.audioUrl=nextUrl;audio.src=nextUrl;await new Promise(resolve=>{if(audio.readyState>=1)return resolve();const done=()=>resolve();audio.addEventListener('loadedmetadata',done,{once:true});audio.addEventListener('error',done,{once:true});setTimeout(done,5000)});if(!shouldApply()){URL.revokeObjectURL(nextUrl);return false}let decoded=null;const decodeAudio=async()=>{const ac=new (window.AudioContext||window.webkitAudioContext)();try{const arr=await blob.arrayBuffer();return await ac.decodeAudioData(arr.slice(0))}finally{await ac.close()}};if(decode)decoded=await decodeAudio();else{try{decoded=await decodeAudio()}catch(e){console.warn(e)}}if(!shouldApply()){URL.revokeObjectURL(nextUrl);return false}state.audioBuffer=decoded;if(previousUrl&&previousUrl!==nextUrl)URL.revokeObjectURL(previousUrl);drawWave();if(typeof renderAudioFlow==="function")renderAudioFlow();return true}
async function sessionRequest(path,options={}){
  const init={...options,headers:{...(options.headers||{})}};
  if(init.body&&typeof init.body==='object'&&!(init.body instanceof FormData)&&!(init.body instanceof Blob)){
    init.headers['Content-Type']='application/json';init.body=JSON.stringify(init.body);
  }
  const response=await fetch(path,init);
  if(!response.ok){let message=`Session request failed (${response.status})`;try{const j=await response.json();message=typeof j.detail==='string'?j.detail:(j.detail?.message||message)}catch{}throw new Error(message)}
  return response.status===204?null:response.json();
}
async function saveSessionAssetFor(sessionId,kind,file){const fd=new FormData();fd.append('file',file,file.name||`${kind}.input`);return sessionRequest(`/api/sessions/${encodeURIComponent(sessionId)}/inputs/${kind}`,{method:'POST',body:fd})}
async function saveSessionAsset(kind,file){if(!state.activeSession||!file)return null;return saveSessionAssetFor(state.activeSession.id,kind,file)}
async function deleteSessionAsset(kind){if(!state.activeSession)return;return sessionRequest(`/api/sessions/${encodeURIComponent(state.activeSession.id)}/inputs/${kind}`,{method:'DELETE'})}
async function saveSessionLyricsText(sessionId,text){
  await sessionRequest(`/api/sessions/${encodeURIComponent(sessionId)}/inputs/lyrics`,{method:'PUT',headers:{'Content-Type':'text/plain; charset=utf-8'},body:text});
  const detail=await sessionRequest(`/api/sessions/${encodeURIComponent(sessionId)}`);
  if(state.activeSession?.id===sessionId){state.activeSession={...state.activeSession,...detail};updateSessionHeader();$('#saveStatus').textContent='Lyrics saved in session ✓'}
}
function enqueueSessionLyricsSave(sessionId,text){
  const write=()=>saveSessionLyricsText(sessionId,text);
  state.sessionLyricsSaveChain=state.sessionLyricsSaveChain.then(write,write).catch(e=>{if(state.activeSession?.id===sessionId){$('#saveStatus').textContent=`Lyrics save failed · ${e.message||'local database unavailable'}`;console.error(e)}});
  return state.sessionLyricsSaveChain;
}
function queueSessionLyricsSave(text){
  const sessionId=state.activeSession?.id;if(!sessionId)return;
  clearTimeout(state.sessionLyricsSaveTimer);
  state.sessionLyricsSaveTimer=setTimeout(()=>{state.sessionLyricsSaveTimer=null;enqueueSessionLyricsSave(sessionId,text)},450);
}
async function flushSessionLyricsSave(){
  clearTimeout(state.sessionLyricsSaveTimer);state.sessionLyricsSaveTimer=null;
  const sessionId=state.activeSession?.id;if(!sessionId)return state.sessionLyricsSaveChain;
  return enqueueSessionLyricsSave(sessionId,$('#lyricsInput').value);
}
function setSessionScreen(screen){$('#sessionHome').hidden=screen!=='home';$('#editorApp').hidden=screen!=='detail';document.body.dataset.sessionScreen=screen}
function setSessionLoadStage(stage,status){state.sessionLoadStages[stage]=status;const node=document.querySelector(`[data-load-stage="${stage}"]`);if(node)node.dataset.stageState=status}
function setSessionLoadPhase(text){const phase=$('#sessionLoadingPhase');if(phase)phase.textContent=String(text||'Restoring this session…')}
function beginSessionLoading(sessionId){const token=++state.sessionLoadToken;state.sessionLoading=true;state.sessionLoadStages={};for(const stage of ['session','score','audio','lyrics','midi'])setSessionLoadStage(stage,stage==='session'?'loading':'pending');setSessionScreen('detail');const shell=$('#scoreShell'),skeleton=$('#sessionLoadingScore');if(shell){shell.dataset.sessionLoading='true';shell.scrollTop=0}if(skeleton){skeleton.hidden=false;skeleton.setAttribute('aria-busy','true')}setSessionLoadPhase('Opening this session and restoring its score…');const name=$('#topDocName');if(name)name.textContent=String(sessionId||'Session');const inputList=$('#sessionInputList');if(inputList)inputList.innerHTML='<div class="session-input-missing">Reading saved session inputs…</div>';setProgress(2,'Opening session…');return token}
function revealSessionScore(token){if(token!==state.sessionLoadToken)return;const shell=$('#scoreShell'),skeleton=$('#sessionLoadingScore');if(shell)delete shell.dataset.sessionLoading;if(skeleton){skeleton.hidden=true;skeleton.setAttribute('aria-busy','false')}}
function finishSessionLoading(token,message='Session ready'){if(token!==state.sessionLoadToken)return;state.sessionLoading=false;revealSessionScore(token);setProgress(100,message);setProgress(0,'');const status=$('#saveStatus');if(status){status.dataset.state='idle';status.textContent=message}}
function clearSessionAudio(){audio.pause();audio.removeAttribute('src');audio.load();if(state.audioUrl)URL.revokeObjectURL(state.audioUrl);state.audioUrl=null;state.audioBlob=null;state.audioBuffer=null;drawWave()}
function updateSessionHeader(){const s=state.activeSession;if(!s)return;const name=$('#topDocName');if(name)name.textContent=s.name||s.id;renderSessionInputs()}
function renderSessionInputs(){
  const host=$('#sessionInputList');if(!host)return;host.replaceChildren();const inputs=state.activeSession?.inputs||{};const labels={audio:'Vocal stem',midi:'MIDI guide',lyrics:'Raw lyrics',source_audio:'Source audio',accompaniment:'Accompaniment',harmonic_instruments:'Other instruments (harmony)'};
  for(const kind of ['audio','midi','source_audio','accompaniment','harmonic_instruments']){const item=inputs[kind];if(!item)continue;const row=document.createElement('div');row.className='session-input-row';const icon=document.createElement('span');icon.textContent=kind==='midi'?'♬':kind==='accompaniment'||kind==='harmonic_instruments'?'♫':'♫';icon.style.color='#168b9d';const details=document.createElement('div');details.style.minWidth='0';const name=document.createElement('div');name.className='session-input-name';name.textContent=item.name;name.title=item.name;const size=Number(item.size)||0,sizeLabel=size>=1048576?`${(size/1048576).toFixed(1)} MB`:size>=1024?`${(size/1024).toFixed(1)} KB`:size?`${size} B`:'saved locally';const type=document.createElement('div');type.className='session-input-kind';type.textContent=`${labels[kind]} · ${sizeLabel}`;details.append(name,type);const link=document.createElement('a');link.className='btn tiny';link.href=`/api/sessions/${encodeURIComponent(state.activeSession.id)}/inputs/${kind}/file`;link.textContent='Open';link.title=`Open local ${labels[kind]}`;row.append(icon,details,link);host.appendChild(row)}
  if(!host.children.length){const empty=document.createElement('div');empty.className='session-input-missing';empty.textContent='No input files yet. Add audio, MIDI or lyrics to this session.';host.appendChild(empty)}
}
function sessionDate(value){const date=new Date(value);return Number.isNaN(date.getTime())?'':date.toLocaleString(undefined,{year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})}
function renderSessionList(sessions=state.sessionSummaries){
  const host=$('#sessionList');if(!host)return;const q=($('#sessionSearch')?.value||'').trim().toLocaleLowerCase();const filtered=(sessions||[]).filter(s=>!q||`${s.name} ${s.id} ${s.projectTitle||''}`.toLocaleLowerCase().includes(q));$('#sessionCount').textContent=`${filtered.length} session${filtered.length===1?'':'s'}`;host.replaceChildren();
  if(!filtered.length){const empty=document.createElement('div');empty.className='session-empty';const title=document.createElement('strong');title.textContent=q?'No matching sessions':'No sessions yet';const copy=document.createElement('span');copy.textContent=q?'Try another name or ID.':'Create a session to start a score. Audio, MIDI, lyrics and the editable score stay together in its local folder.';const button=document.createElement('button');button.className='btn primary';button.style.marginTop='16px';button.textContent='＋ New session';button.onclick=createSession;empty.append(title,copy,document.createElement('br'),button);host.appendChild(empty);return}
  for(const s of filtered){const card=document.createElement('article');card.className='session-card';const left=document.createElement('div');left.style.minWidth='0';const title=document.createElement('div');title.className='session-card-title';const icon=document.createElement('span');icon.className='session-homemark';icon.style.width='29px';icon.style.height='29px';icon.textContent='♫';const name=document.createElement('strong');name.textContent=s.name||s.id;const sid=document.createElement('span');sid.className='session-card-id';sid.textContent=`#${s.id}`;title.append(icon,name,sid);const meta=document.createElement('div');meta.className='session-card-meta';meta.textContent=[s.projectTitle||'Untitled score',`${s.noteCount||0} notes`,s.duration?fmtTime(s.duration):'No audio',`Updated ${sessionDate(s.updatedAt)}`].join(' · ');const chips=document.createElement('div');chips.className='session-card-inputs';for(const kind of ['audio','midi','lyrics'])if(s.inputs?.[kind]){const chip=document.createElement('span');chip.className='session-file-chip';chip.textContent=kind==='audio'?'Audio':kind==='midi'?'MIDI':'Lyrics';chips.appendChild(chip)}left.append(title,meta,chips);const actions=document.createElement('div');actions.style.display='flex';actions.style.gap='7px';const open=document.createElement('button');open.className='btn primary';open.textContent='Open session';open.onclick=()=>openSessionDetail(s.id);const remove=document.createElement('button');remove.className='btn danger';remove.title='Delete session and its local folder';remove.textContent='Delete';remove.onclick=async()=>{if(!confirm(`Delete “${s.name}” and its session folder?`))return;try{await sessionRequest(`/api/sessions/${encodeURIComponent(s.id)}`,{method:'DELETE'});await refreshSessionList();toast('Session deleted')}catch(e){toast(e.message||'Could not delete session')}};actions.append(open,remove);card.append(left,actions);host.appendChild(card)}
}
async function refreshSessionList(){try{const response=await sessionRequest('/api/sessions');state.sessionSummaries=response.sessions||[];if(state.activeSession&&!state.sessionSummaries.some(s=>s.id===state.activeSession.id)){state.activeSession=null;state.project=null;state.rawLyricsDraft=null;state.audioBlob=null;state.referenceMidiBlob=null;clearTimeout(state.sessionLyricsSaveTimer);state.sessionLyricsSaveTimer=null;$('#lyricsInput').value=''}renderSessionList()}catch(e){const host=$('#sessionList');host.replaceChildren();const empty=document.createElement('div');empty.className='session-empty';empty.textContent=`Could not load local sessions: ${e.message||e}`;host.appendChild(empty);console.error(e)}}
async function createSession(){try{const created=await sessionRequest('/api/sessions',{method:'POST',body:{}});await openSessionDetail(created.id)}catch(e){toast(e.message||'Could not create session')}}
async function renameActiveSession(name){if(!state.activeSession)return;try{const updated=await sessionRequest(`/api/sessions/${encodeURIComponent(state.activeSession.id)}`,{method:'PUT',body:{name}});state.activeSession={...state.activeSession,...updated,inputs:updated.inputs||state.activeSession.inputs};updateSessionHeader();await refreshSessionList();toast('Session name updated')}catch(e){toast(e.message||'Could not rename session')}}
function editSessionName(event){if(!state.activeSession)return;openInlineEditor(event?.clientX??window.innerWidth/2,event?.clientY??78,{title:'Session name',fields:[{label:'Session name · used as the local folder name',key:'name',value:state.activeSession.name||state.activeSession.id}],hint:'Folder names cannot contain \\/:*?"<>|. The session ID stays unchanged.',onApply:value=>{void renameActiveSession(value.name)}})}
function makeInputReadyProject(detail,loadedLyrics=''){
  const input=detail.inputs?.audio||{},name=input.name||'source-audio.wav',title=name.replace(/\.[^.]+$/,'')||detail.name||'Untitled score',buffer=state.audioBuffer,now=new Date().toISOString(),sampleRate=buffer?.sampleRate||48000,duration=buffer?.duration||audio.duration||0;
  return{id:detail.id,sessionId:detail.id,version:'5.4-multi-engine',createdAt:now,updatedAt:now,revision:1,status:'INPUT_READY',source:{name,size:Number(input.size)||0,type:input.mimeType||inferMime(name),sha256:input.sha256||null,duration,sampleRate,channels:buffer?.numberOfChannels||1,bitrateKbps:null,format:/vocal|acapella/i.test(name)?'VOCAL_STEM':'AUDIO_MIX'},project:{title,subtitle:'',composer:'',lyricist:'',tags:[],meter:'4/4',key:null,tempoMap:[],chords:[],dynamics:[]},analysis:{detectedBpm:0,bpmConfidence:0,manualBpm:null,meter:'4/4',key:null,engine:'awaiting-user-input',engineNote:'Audio is loaded. Enter BPM, key and lyrics before creating the score.'},lyricsText:loadedLyrics,lyricsDocument:null,notes:[],syllables:[],lyricWarnings:[],unassignedSyllables:[],lyricMethod:'',commands:[]};
}
async function openSessionDetail(sessionId,{push=true}={}){
  const previousSessionId=state.activeSession?.id,previousSessionSave=previousSessionId&&previousSessionId!==sessionId?Promise.all([flushSessionLyricsSave(),state.project?saveProject():Promise.resolve(true)]):Promise.resolve([]);
  cancelProcessingOperation();
  const token=beginSessionLoading(sessionId);
  if(push)history.pushState({sessionId},'',`#/sessions/${encodeURIComponent(sessionId)}`);
  try{
    stopSynth();clearSessionAudio();state.project=null;state.referenceMidiBlob=null;state.rawLyricsDraft=null;state.activeSession={id:sessionId,name:sessionId,inputs:{}};state.pendingManualBpm=null;state.pendingManualMeter='4/4';state.pendingManualKey=null;state.history=[];state.future=[];state.selectedId=null;state.selectedLyricId=null;state.page=0;state.pageSize=8;state.viewMode='all';$('#lyricsInput').value='';$('#scoreSvg').innerHTML='';$('#scoreSvg').style.display='none';$('#empty').style.display='';updateSessionHeader();setProjectTab('analysis');
    const playerName=$('#playerTrackName'),playerMeta=$('#playerTrackMeta'),durationText=$('#durationText');if(playerName)playerName.textContent='Opening session';if(playerMeta)playerMeta.textContent='Restoring score and audio';if(durationText)durationText.textContent='--:--';
    if(previousSessionId&&previousSessionId!==sessionId){setSessionLoadPhase('Saving changes in the previous session…');setProgress(7,'Saving the previous session…');await previousSessionSave;if(token!==state.sessionLoadToken)return false}
    setSessionLoadPhase('Reading saved score and input references…');setProgress(14,'Reading session metadata…');const detail=await sessionRequest(`/api/sessions/${encodeURIComponent(sessionId)}`);if(token!==state.sessionLoadToken)return false;
     const hadSavedProject=!!detail.project;let loadedLyrics=null,repairedProject=false;state.project=detail.project||null;if(state.project)bindRefinedOutputFlows(state.project);state.activeSession={...detail};state.pendingManualBpm=Number(detail.project?.analysis?.manualBpm)||null;state.pendingManualMeter=detail.project?.analysis?.meter||'4/4';state.pendingManualKey=detail.project?.analysis?.key||null;state.history=[];state.future=[];updateSessionHeader();setSessionLoadStage('session','done');
    if(state.project){state.project.sessionId=detail.id;state.rawLyricsDraft=state.project.lyricsText??state.project.lyricsDocument?.rawSource??''}
    if(detail.inputs?.audio&&/vocal|acapella/i.test(detail.inputs.audio.name||'')){state.importMode='STEM';$('#importModeSelect').value='STEM'}
    if(!state.project&&detail.inputs?.audio){state.project=makeInputReadyProject(detail,'');repairedProject=true}
    if(state.project){
      const project=state.project,projectLyrics=typeof project.lyricsText==='string'?project.lyricsText:typeof project.lyricsDocument?.rawSource==='string'?project.lyricsDocument.rawSource:null,canonicalLyrics=projectLyrics!==null?projectLyrics:'';
      $('#lyricsInput').value=canonicalLyrics;project.lyricsText=canonicalLyrics;
        const documentNeedsParse=!!canonicalLyrics&&(!project.lyricsDocument||project.lyricsDocument.parserVersion!=='1.6'||project.lyricsDocument.rawSource!==canonicalLyrics);
       if(documentNeedsParse){mapLyrics(false,{preserveNotes:true});repairedProject=true}
      else if(project.lyricsDocument&&(project.lyricsDocument.alignmentVersion!==10||project.notes.some(n=>n.source==='LYRIC_COVERAGE_DRAFT'))){mapLyrics(false);repairedProject=true}
      if(project.lyricsDocument&&splitMergedLyricsTokens(project,project.lyricsDocument)){syncCanonicalLyricsFromDoc(project);syncSectionTimeline(project,project.lyricsDocument);repairedProject=true}
      if(project.lyricsDocument&&project.lyricsDocument.timelineVersion!==3){syncSectionTimeline(project,project.lyricsDocument);repairedProject=true}
        if(!documentNeedsParse&&project.lyricsDocument&&normalizeRepeatedWordDurations(project,project.lyricsDocument)){syncCanonicalLyricsFromDoc(project);repairedProject=true}
       if(repairedProject){project.revision=(Number(project.revision)||0)+1;project.lastCommand='Migrate refined lyrics flow from supplied source';project.updatedAt=new Date().toISOString()}
       $('#lyricsInput').value=state.rawLyricsDraft??canonicalLyrics;
    }
    for(const kind of ['audio','lyrics','midi'])setSessionLoadStage(kind,detail.inputs?.[kind]?'pending':'skipped');
    setSessionLoadPhase('Preparing the first score view…');setProgress(38,'Preparing the score preview…');renderAll();updateSessionHeader();if(!state.project){$('#scoreSvg').innerHTML='';$('#scoreSvg').style.display='none';$('#empty').style.display=''}setSessionLoadStage('score','done');revealSessionScore(token);
    const repairSave=repairedProject?saveProject():Promise.resolve(true),available=['audio','lyrics','midi'].filter(kind=>detail.inputs?.[kind]),totalAssets=available.length;let completedAssets=0;const errors=[];
    const loadInput=async kind=>{
      const item=detail.inputs?.[kind];if(!item)return;
      setSessionLoadStage(kind,'loading');const label=kind==='audio'?'audio':'lyrics or MIDI';setProgress(48+Math.round(42*(completedAssets/Math.max(1,totalAssets))),`Loading ${label}…`);
      try{
        const response=await fetch(`/api/sessions/${encodeURIComponent(detail.id)}/inputs/${kind}/file`);if(!response.ok)throw new Error(`Saved ${kind} input is unavailable (HTTP ${response.status})`);
        if(kind==='audio'){const blob=await response.blob();if(token!==state.sessionLoadToken)return;const applied=await setAudioBlob(blob,false,()=>token===state.sessionLoadToken);if(!applied||token!==state.sessionLoadToken)return;if(state.project?.source){state.project.source.duration=state.audioBuffer?.duration||audio.duration||state.project.source.duration||0;state.project.source.channels=state.audioBuffer?.numberOfChannels||state.project.source.channels||1}}
        else if(kind==='midi'){const blob=await response.blob();if(token!==state.sessionLoadToken)return;state.referenceMidiBlob=blob}
        else{loadedLyrics=await response.text();if(token!==state.sessionLoadToken)return;state.rawLyricsDraft=loadedLyrics;$('#lyricsInput').value=loadedLyrics;if(!hadSavedProject&&state.project)state.project.lyricsText=loadedLyrics}
        if(token===state.sessionLoadToken)setSessionLoadStage(kind,'done');
      }catch(error){if(token!==state.sessionLoadToken)return;console.warn(`Could not restore saved ${kind} input`,error);errors.push(error);setSessionLoadStage(kind,'error')}
      finally{if(token===state.sessionLoadToken){completedAssets++;if(completedAssets<totalAssets)setProgress(48+Math.round(42*(completedAssets/Math.max(1,totalAssets))),`Restoring session files (${completedAssets}/${totalAssets})…`)}}
    };
    await Promise.all([repairSave,...available.map(loadInput)]);if(token!==state.sessionLoadToken)return false;
    if(!hadSavedProject&&state.project&&loadedLyrics!==null)state.project.lyricsText=loadedLyrics;
    if(state.project?.source&&state.audioBuffer){state.project.source.duration=state.audioBuffer.duration;state.project.source.channels=state.audioBuffer.numberOfChannels}
    if(repairedProject||(!hadSavedProject&&loadedLyrics!==null))await saveProject();if(token!==state.sessionLoadToken)return false;
    renderSessionInputs();renderMeta();renderPageFoot();renderCrossModalButtonState();finishSessionLoading(token,errors.length?`Session ready · ${errors.length} input${errors.length===1?'':'s'} unavailable`:`Session ready · ${detail.folderName||detail.name||detail.id}`);if(errors.length)toast(`${errors.length} saved input${errors.length===1?'':'s'} could not be restored; the score is still available.`);return true
  }catch(error){if(token!==state.sessionLoadToken)return false;console.error(error);state.sessionLoading=false;const shell=$('#scoreShell'),skeleton=$('#sessionLoadingScore');if(shell)delete shell.dataset.sessionLoading;if(skeleton){skeleton.hidden=true;skeleton.setAttribute('aria-busy','false')}setProgress(0,'');toast(error.message||'Could not open session');setSessionScreen('home');await refreshSessionList();return false}
}
async function showSessionHome({push=false}={}){cancelProcessingOperation();await flushSessionLyricsSave();if(state.activeSession&&state.project)await saveProject();if(push)history.pushState({},'','#/sessions');setSessionScreen('home');await refreshSessionList()}
async function readLegacyRecent(){const id=localStorage.getItem('scorelocal:last');if(!id)return null;try{const db=await openDB();const tx=db.transaction(['projects','audio'],'readonly');const get=(store,key)=>new Promise((resolve,reject)=>{const req=tx.objectStore(store).get(key);req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error)});return await Promise.all([get('projects',id),get('audio',id)])}catch{return null}}
async function migrateLegacyRecent(existingSessions=[]){const legacy=await readLegacyRecent();const project=legacy?.[0],files=legacy?.[1];if(!project?.id)return false;try{const existing=(existingSessions||[]).some(item=>item.id===project.id);if(!existing)await sessionRequest('/api/sessions',{method:'POST',body:{id:project.id,name:project.sessionName||project.id}});const current=await sessionRequest(`/api/sessions/${encodeURIComponent(project.id)}`);let changed=false;if(files?.blob&&!current.inputs?.audio){const file=new File([files.blob],project.source?.name||'source-audio.wav',{type:project.source?.type||files.blob.type||'application/octet-stream'});await saveSessionAssetFor(current.id,'audio',file);changed=true}if(files?.midiBlob&&!current.inputs?.midi){const file=new File([files.midiBlob],project.referenceMidi?.name||'reference.mid',{type:'audio/midi'});await saveSessionAssetFor(current.id,'midi',file);changed=true}if(!current.project){project.sessionId=current.id;await sessionRequest(`/api/sessions/${encodeURIComponent(current.id)}/project`,{method:'PUT',body:project});changed=true}return changed}catch(e){console.warn('Legacy session migration skipped',e);return false}}
async function initSessionWorkspace(){const match=location.hash.match(/^#\/sessions\/([^/?#]+)/);if(match){const opened=await openSessionDetail(decodeURIComponent(match[1]),{push:false});const params=new URLSearchParams(location.search);const bpmValue=Number(params.get('bpm'));const meterValue=params.get('meter');const keyValue=params.get('key');if(Number.isFinite(bpmValue)&&bpmValue>=40&&bpmValue<=300){state.pendingManualBpm=bpmValue;$('#bpmInput').value=String(bpmValue)}if(['2/4','3/4','4/4','5/4','6/8','7/8'].includes(meterValue)){$('#meterInput').value=meterValue;state.pendingManualMeter=meterValue}if(keyValue&&$('#keyInput').querySelector(`option[value="${CSS.escape(keyValue)}"]`)){$('#keyInput').value=keyValue;state.pendingManualKey=keyValue}if(params.get('autostart')==='1'&&opened&&state.project&&!state.project.notes?.length){if(params.get('use_midi')==='1'&&state.referenceMidiBlob){const midiName=state.activeSession?.inputs?.midi?.name||'reference.mid';await importMidiGuide(new File([state.referenceMidiBlob],midiName,{type:'audio/midi'}))}else if(state.audioBlob){const audioName=state.activeSession?.inputs?.audio?.name||'vocals.wav';await importAudio(new File([state.audioBlob],audioName,{type:state.activeSession?.inputs?.audio?.mimeType||'audio/wav'}))}}return}let response;try{response=await sessionRequest('/api/sessions')}catch(e){console.error(e);setSessionScreen('home');await refreshSessionList();return}const migrated=await migrateLegacyRecent(response.sessions||[]);if(migrated)response=await sessionRequest('/api/sessions');state.sessionSummaries=response.sessions||[];setSessionScreen('home');renderSessionList()}
async function importAudio(file){
  const operation=beginProcessingOperation(),canonicalAtStart=state.project?deepCopy(state.project):null,baseRevision=canonicalAtStart?.revision||0,suppliedLyrics=String($('#lyricsInput').value??canonicalAtStart?.lyricsText??'');state.analysisAbort=true;audio.pause();stopSynth();await new Promise(r=>setTimeout(r,0));state.analysisAbort=false;

  // Detect input format from extension
  const ext = (file.name.split('.').pop() || '').toLowerCase();
  const isMidi = ext === 'mid' || ext === 'midi';
  // Read the controls at import time. Browsers may restore a select's visible
  // value after reload while the in-memory state still has its initial value.
  const mode = isMidi ? 'MIDI' : ($('#importModeSelect')?.value || state.importMode || 'AUDIO'); // AUDIO | STEM
  const engine = 'AUTO'; // Fixed demo path: RMVPE notes; Whisper is a separate timing overlay for supplied lyrics.
  state.importMode = mode;
  state.importEngine = 'AUTO';

  if (!isMidi) {
    setProgress(2,'Reading source locally…');
    await setAudioBlob(file,true);
  } else {
    setProgress(2,'Reading MIDI file…');
  }
  if(state.activeSession){try{await saveSessionAsset(isMidi?'midi':'audio',file);state.activeSession=await sessionRequest(`/api/sessions/${encodeURIComponent(state.activeSession.id)}`);updateSessionHeader()}catch(e){console.error(e);$('#saveStatus').textContent=`Input save failed · ${e.message||e}`;toast('Session input could not be saved locally')}}

  const hash=await sha256(file);
  const b=state.audioBuffer;
  const duration=b?.duration||audio.duration||(isMidi?0:0);
  const bitrate=duration?Math.round(file.size*8/duration/1000):0;
  const engineLabel = engine==='AUTO'?(mode==='STEM'?'VOCAL_STEM':'AUDIO_MIX'):engine;
  const engineNote = engine==='AUTO'?'Waiting for local accuracy engine.':
                    engine==='SHEETSAGE2'?'Waiting for SheetSage2 (MERT-v2-FullSong).':
                    engine==='WHISPER'?'Waiting for Whisper-small (Vietnamese lyrics).':
                    'Waiting for SheetSage2 + Whisper combined.';
  const projectCandidate={
    ...(canonicalAtStart||{}),id:state.activeSession?.id||canonicalAtStart?.id||uuid(),sessionId:state.activeSession?.id||canonicalAtStart?.sessionId||null,version:'5.4-multi-engine',createdAt:canonicalAtStart?.createdAt||new Date().toISOString(),updatedAt:new Date().toISOString(),
    revision:baseRevision+1,status:'ANALYZING',
    source:{
      name:file.name,size:file.size,type:file.type||inferMime(file.name),sha256:hash,
      duration,sampleRate:b?.sampleRate||null,channels:b?.numberOfChannels||null,bitrateKbps:bitrate,
      format:isMidi?'MIDI':(mode==='STEM'?'VOCAL_STEM':engineLabel),
    },
    project:{...(canonicalAtStart?.project||{}),title:canonicalAtStart?.project?.title||'Untitled',subtitle:canonicalAtStart?.project?.subtitle||'',composer:canonicalAtStart?.project?.composer||'',lyricist:canonicalAtStart?.project?.lyricist||'',tags:canonicalAtStart?.project?.tags||[],meter:state.pendingManualMeter||canonicalAtStart?.analysis?.meter||'4/4',key:state.pendingManualKey||canonicalAtStart?.analysis?.key||null,tempoMap:[],chords:canonicalAtStart?.lyricsText===suppliedLyrics?(canonicalAtStart?.project?.chords||[]).filter(isUserChordEvent):[],dynamics:canonicalAtStart?.project?.dynamics||[]},
    analysis:{...(canonicalAtStart?.analysis||{}),detectedBpm:0,bpmConfidence:0,manualBpm:state.pendingManualBpm||canonicalAtStart?.analysis?.manualBpm||null,meter:state.pendingManualMeter||canonicalAtStart?.analysis?.meter||'4/4',key:state.pendingManualKey||canonicalAtStart?.analysis?.key||null,engine:'local-accuracy-pending',engineNote:engineNote},
    lyricsText:suppliedLyrics,lyricsDocument:canonicalAtStart?.lyricsDocument?.rawSource===suppliedLyrics?canonicalAtStart.lyricsDocument:parseLyrics(suppliedLyrics),notes:[],syllables:[],lyricWarnings:[],unassignedSyllables:[],lyricMethod:'',commands:[],
  };

  const progressMsg = isMidi ? 'Parsing MIDI on localhost…' :
                      (mode==='STEM'&&engine==='SHEETSAGE2'?'Running SheetSage2 on vocal stem…':
                       mode==='STEM'?'Analyzing pre-separated vocal stem…':
                       engine==='SHEETSAGE2'?'Running SheetSage2 (MERT-v2-FullSong)…':
                       engine==='WHISPER'?'Running Whisper-small (Vietnamese lyrics)…':
                       'Running SheetSage2 + Whisper combined…');
  setProgress(7, progressMsg);

  try{
    const fd=new FormData();
    let endpoint = '/api/analyze';
    let expectShape = 'ANALYSIS'; // ANALYSIS | SHEETSAGE2 | WHISPER | COMBINED
    if (isMidi) {
      fd.append('midi', file, file.name);
      fd.append('lyrics',suppliedLyrics);
      fd.append('meter',$('#meterInput').value||'4/4');
      endpoint = '/api/analyze/midi';
    } else if (mode === 'STEM' && engine === 'SHEETSAGE2') {
      fd.append('audio', file, file.name);
      fd.append('preset', 'default');
      fd.append('melody_only', 'true');
      endpoint = '/api/analyze/sheetsage2';
      expectShape = 'SHEETSAGE2';
    } else if (mode === 'STEM') {
      fd.append('audio', file, file.name);
      fd.append('lyrics',suppliedLyrics);
      fd.append('meter',$('#meterInput').value||'4/4');
      endpoint = '/api/analyze/stem';
    } else if (engine === 'SHEETSAGE2') {
      fd.append('audio', file, file.name);
      fd.append('preset', 'default');
      fd.append('melody_only', 'false');
      endpoint = '/api/analyze/sheetsage2';
      expectShape = 'SHEETSAGE2';
    } else if (engine === 'WHISPER') {
      fd.append('audio', file, file.name);
      fd.append('chunk_length_s', '30');
      endpoint = '/api/analyze/whisper';
      expectShape = 'WHISPER';
    } else if (engine === 'COMBINED') {
      fd.append('audio', file, file.name);
      fd.append('preset', 'default');
      fd.append('melody_only', 'false');
      fd.append('chunk_length_s', '30');
      endpoint = '/api/analyze/combined';
      expectShape = 'COMBINED';
    } else {
      fd.append('audio', file, file.name);
      fd.append('lyrics',suppliedLyrics);
      fd.append('meter',$('#meterInput').value||'4/4');
    }

    const resp=await fetch(endpoint,{method:'POST',body:fd,signal:operation.controller.signal});
    if(!resp.ok){
      let msg='Local accuracy engine unavailable';
      try{
        const j=await resp.json();
        if (j.detail && typeof j.detail === 'object') {
          msg = `${j.detail.error || 'ERROR'}: ${j.detail.message || ''}${j.detail.detail ? ' · ' + j.detail.detail : ''}`;
        } else if (j.detail) {
          msg = j.detail;
        }
      }catch{}
      throw new Error(msg);
    }
    const result=await resp.json();if(!isCurrentOperation(operation))return;

    // ---- Route response shape by engine ----
    let refinedCandidate=deepCopy(projectCandidate);const canonicalProject=state.project;state.project=refinedCandidate;
    try{if(expectShape==='SHEETSAGE2')applySheetSage2Result(result);else if(expectShape==='WHISPER')applyWhisperResult(result);else if(expectShape==='COMBINED')applyCombinedResult(result);else applyAnalysisResult(result,isMidi,mode);if(isMidi)state.project.referenceMidi={name:file.name,size:file.size,sha256:hash};refinedCandidate=state.project}finally{state.project=canonicalProject}
    const promotion=await promoteRefinedCandidate(refinedCandidate,{label:`${isMidi?'MIDI':mode==='STEM'?'Vocal stem':'Audio'} analysis`,baseRevision,baseLyrics:suppliedLyrics,midiGuide:isMidi});
    if(!promotion.ok){renderAll();const reason=promotion.stale?'The source lyrics or canonical score changed while this run was processing.':promotion.saveFailed?'The refined snapshot could not be saved locally.':promotion.validation.errors.slice(0,4).join(' · ');setProgress(0,`Candidate failed validation · previous canonical score retained · ${reason}`);toast('Intermediate result kept out of the canonical score');return}
    if(isMidi)state.referenceMidiBlob=file;

    const inputLabel = isMidi ? 'MIDI' : (mode==='STEM' ? (engine==='SHEETSAGE2'?'SheetSage2 stem':'stem') : engine);
    const engineWarnings = expectShape==='SHEETSAGE2' ? (result.warnings||[]) : [];
    const needsReview = engineWarnings.length>0 || (expectShape==='SHEETSAGE2'&&!state.project.notes.length);
    const noteSummary = `${inputLabel} → ${state.project.notes.length} notes · ${Math.round((state.project.analysis.bpmConfidence||0)*100)}% confidence`;
    setProgress(100, needsReview ? `${noteSummary} · review required${engineWarnings.length?`: ${engineWarnings[0]}`:''}` : noteSummary);
    toast(needsReview ? `${inputLabel} partial result · review required` : `${inputLabel} draft ready`);
  }catch(err){
    if(!isCurrentOperation(operation)||err?.name==='AbortError')return;
    console.error(err);
    renderAll();
    setProgress(0,'Engine: '+String(err?.message||err||'unknown error')+(canonicalAtStart?' · previous canonical score retained':''));
    toast('Engine error: '+String(err?.message||err||'unknown'));
  }finally{if(isCurrentOperation(operation))state.operationController=null}
}

async function importMidiGuide(file){
  if(!state.project||!state.audioBlob)return toast('Load the vocal audio first, then attach its MIDI guide');
  const operation=beginProcessingOperation(),btn=$('#midiGuideBtn'),canonicalAtStart=deepCopy(state.project),baseRevision=canonicalAtStart.revision||0,suppliedLyrics=String($('#lyricsInput').value??canonicalAtStart.lyricsText??'');btn.disabled=true;setProgress(5,'Reading supplied MIDI guide…');
  try{
    if(state.activeSession){await saveSessionAsset('midi',file);state.activeSession=await sessionRequest(`/api/sessions/${encodeURIComponent(state.activeSession.id)}`);updateSessionHeader()}
    const fd=new FormData();
    fd.append('audio',state.audioBlob,state.project.source.name||'vocal.mp3');
    fd.append('midi',file,file.name);
    fd.append('lyrics',suppliedLyrics);
    fd.append('meter',$('#meterInput').value||'4/4');
    fd.append('key',$('#keyInput').value||'');
    const alignMidiToVocal=($('#importModeSelect')?.value||state.importMode)==='STEM';
    fd.append('align_midi',String(alignMidiToVocal));
    const response=await fetch('/api/analyze/reference-midi',{method:'POST',body:fd,signal:operation.controller.signal});
    if(!response.ok){let message=`MIDI guide failed (${response.status})`;try{const j=await response.json();message=j.detail?.message||j.detail?.detail||j.detail||message}catch{}throw new Error(message)}
    const result=await response.json();if(!isCurrentOperation(operation))return;
    const midiShift=Number(result.pipeline?.midiTimingShiftSeconds)||0;
    const midiTimingConfidence=Number(result.pipeline?.midiTimingConfidence)||0;
    const refinedCandidate=mutateProjectCandidate(canonicalAtStart,()=>{state.project.referenceMidi={name:file.name,size:file.size,sha256:'',alignmentShiftSeconds:midiShift,alignmentConfidence:midiTimingConfidence};applyAnalysisResult(result,false,'REFERENCE_MIDI');state.project.referenceMidi.sha256='';state.project.analysis.engine='User MIDI guide + audio playback';state.project.analysis.engineNote=result.pipeline?.engineNote||'MIDI supplies notes and tempo; audio supplies the playback timeline.'});
    refinedCandidate.referenceMidi.sha256=await sha256(file);
    const promotion=await promoteRefinedCandidate(refinedCandidate,{label:'MIDI guide alignment',baseRevision,baseLyrics:suppliedLyrics,midiGuide:true});
    if(!promotion.ok){renderAll();const reason=promotion.stale?'The lyrics or canonical score changed while MIDI was processing.':promotion.saveFailed?'The refined snapshot could not be saved locally.':promotion.validation.errors.slice(0,4).join(' · ');setProgress(0,`MIDI candidate failed validation · previous canonical score retained · ${reason}`);toast('MIDI candidate kept out of the canonical score');return}
    state.referenceMidiBlob=file;
    setProgress(100,`MIDI guide → ${state.project.notes.length} notes · ${Math.ceil(state.project.source.duration*bpm()/240)} bars at ${bpm().toFixed(1)} BPM`);
    toast('MIDI guide loaded; audio timeline preserved');
  }catch(error){if(!isCurrentOperation(operation)||error?.name==='AbortError')return;console.error(error);setProgress(0,`MIDI guide failed: ${error.message||error}`);toast(`MIDI guide failed: ${error.message||error}`)}
  finally{btn.disabled=false;if(isCurrentOperation(operation))state.operationController=null}
}

function applyAnalysisResult(result, isMidi, mode){
  const src = result.source || {};
  const pipe = result.pipeline || result.analysis || {};
  const engine = (pipe.pitchEngine && pipe.separator)
    ? `${pipe.pitchEngine} + ${pipe.separator}`
    : (pipe.engine || 'local');

  state.project.analysis = {
    ...state.project.analysis,
    detectedBpm: pipe.bpm ?? pipe.detectedBpm ?? 120,
    bpmConfidence: pipe.bpmConfidence ?? 0,
    meter: state.pendingManualMeter || pipe.meter || '4/4',
    key: state.pendingManualKey || pipe.key || null,
    pitchEngine: pipe.pitchEngine,
    separator: pipe.separator,
    engine,
    engineNote: pipe.engineNote || ''
  };
  state.project.source = {
    ...state.project.source,
    ...src,
    duration: isMidi
      ? (src.duration || (result.notes?.length ? Math.max(...result.notes.map(n => n.endSample)) / (src.sampleRate || 44100) : 0) || state.project.source.duration || 0)
      : (state.audioBuffer?.duration || audio.duration || src.duration || state.project.source.duration || (result.notes?.length ? Math.max(...result.notes.map(n => n.endSample)) / (src.sampleRate || 44100) : 0))
  };
  if (result.project) {
    state.project.project = {
      ...state.project.project,
      title: result.project.title || state.project.project.title,
      subtitle: result.project.subtitle || state.project.project.subtitle || '',
      composer: result.project.composer || state.project.project.composer,
      lyricist: result.project.lyricist || state.project.project.lyricist || '',
      tags: result.project.tags || state.project.project.tags,
      meter: state.pendingManualMeter || result.project.meter || state.project.project.meter,
      key: state.pendingManualKey || result.project.key || state.project.project.key,
      tempoMap: result.project.tempoMap || state.project.project.tempoMap,
      chords: (state.project.project.chords||[]).filter(isUserChordEvent),
      dynamics: result.project.dynamics || state.project.project.dynamics || []
    };
  }
  $('#projTitle').value = state.project.project.title;
  $('#projComposer').value = state.project.project.composer;
  $('#projTags').value = state.project.project.tags?.join(', ') || '';
  $('#expectedBarCountInput').value = state.project.project.expectedBarCount || '';
  state.project.notes = (result.notes || []).map(n => ({
    ...n,
    id: n.id || uuid(),
    source: n.source || (isMidi ? 'MIDI_IMPORT' : (mode==='STEM' ? 'STEM_ANALYSIS' : 'AI_DRAFT')),
    lyricSyllableId: null
  }));
  state.project.syllables = (result.syllables || []).map(s => ({...s, id: s.id || uuid()}));
  state.project.lyricWarnings = result.lyric_warnings || [];
  state.project.unassignedSyllables = result.unassigned_syllables || [];
  state.project.lyricMethod = result.lyric_method || '';
  state.project.status = result.quality?.draft_allowed === false ? 'REVIEW_REQUIRED' : 'AI_DRAFT';
  $('#bpmInput').value = (state.project.analysis.manualBpm || state.project.analysis.detectedBpm || 120).toFixed(1);
  $('#meterInput').value = state.project.analysis.meter||'4/4';
  mapLyrics(false);
  if (state.project.syllables.length) {
    for (const s of state.project.syllables) {
      const n = state.project.notes.find(x => x.id === s.note_id);
      if (n) { n.lyric = s.text || ''; n.lyricSyllableId = s.id || null; }
    }
    for (const n of state.project.notes) {
      if (!state.project.syllables.some(s => s.note_id === n.id)) {
        n.lyric = ''; n.lyricSyllableId = null;
      }
    }
  }
}

function applySheetSage2Result(r){
  // Map SheetSage2 entities into ScoreLocal SSOT
  state.project.source.duration = state.audioBuffer?.duration || audio.duration || r.duration_seconds || state.project.source.duration || 0;
  state.project.source.sampleRate = r.sample_rate || 24000;
  state.project.source.channels = 1;
  state.project.source.codec = 'sheetsage2';
  state.project.source.bitrateKbps = null;
  state.project.source.bitDepth = null;

  state.project.project.title = r.source_name.replace(/\.[^.]+$/,'') || 'Untitled';
  state.project.project.meter = r.meter || '4/4';
  state.project.project.key = r.key || 'C';

  state.project.project.tempoMap = [{startSample: 0, bpm: r.bpm || 120, updatedAt: Date.now()}];
  // SheetSage chord estimates are candidates only. Keep the canonical chord
  // flow sourced from supplied lyrics or explicit user edits.
  state.project.project.chords = (state.project.project.chords||[]).filter(isUserChordEvent);
  state.project.project.dynamics = [];

  state.project.analysis.detectedBpm = r.bpm || 120;
  state.project.analysis.bpmConfidence = r.bpm_confidence || 0;
  state.project.analysis.meter = r.meter || '4/4';
  state.project.analysis.key = r.key || 'C';
  state.project.analysis.engine = 'SheetSage2 (MERT-v2-FullSong)';
  const warnings = Array.isArray(r.warnings) ? r.warnings.filter(Boolean) : [];
  state.project.analysis.engineNote = [r.engine_note || 'SheetSage2 ran 100% locally.', ...warnings].join(' · ');

  // Convert SheetSage2Note → NoteEvent
  state.project.notes = (r.melody_notes||[]).map((n,idx) => ({
    id: uuid(),
    startSample: n.startSample,
    endSample: n.endSample,
    midi: n.midi,
    pitchCents: 0,
    confidence: n.confidence,
    lyric: '',
    source: n.source === 'vocal' ? 'SHEETSAGE2_VOCAL' : 'SHEETSAGE2_INST',
    velocity: 80,
    channel: n.track || 0,
    createdRevision: 1,
    order: idx,
    lyricSyllableId: null,
  }));
  state.project.notes.sort((a,b)=>a.startSample-b.startSample);
  if ($('#lyricsInput').value.trim()) mapLyrics(false);
  const lyricDoc=state.project.lyricsDocument;
  state.project.syllables=(lyricDoc?.syllables||[]).filter(s=>s.kind!=='PLACEHOLDER').map(s=>({
    ...s,note_id:s.attachedNoteIds?.[0]||null,syllabic:'single',elision:false,
    extend:!!s.sustainHint,unassigned:!(s.attachedNoteIds?.length)
  }));
  state.project.lyricWarnings=[];
  state.project.unassignedSyllables=state.project.syllables.filter(s=>s.unassigned).map(s=>s.text);
  state.project.lyricMethod = 'sheetsage2-melody-only';
  state.project.status = warnings.length || !state.project.notes.length ? 'REVIEW_REQUIRED' : 'AI_DRAFT';

  $('#bpmInput').value = (state.project.analysis.detectedBpm || 120).toFixed(1);
  $('#meterInput').value = state.project.analysis.meter||'4/4';
  $('#projTitle').value = state.project.project.title;
  $('#projComposer').value = '';
  $('#projTags').value = '';
}

function applyWhisperResult(r){
  state.project.source.duration = state.audioBuffer?.duration || audio.duration || r.duration_seconds || state.project.source.duration || 0;
  state.project.source.sampleRate = r.sample_rate || 16000;
  state.project.source.channels = 1;
  state.project.source.codec = 'whisper';
  state.project.source.bitrateKbps = null;
  state.project.source.bitDepth = null;

  state.project.project.title = r.source_name.replace(/\.[^.]+$/,'') || 'Untitled';
  state.project.project.meter = '4/4';
  state.project.project.key = null;

  state.project.project.tempoMap = [{startSample: 0, bpm: 120, updatedAt: Date.now()}];
  state.project.project.chords = (state.project.project.chords||[]).filter(isUserChordEvent);
  state.project.project.dynamics = [];

  state.project.analysis.detectedBpm = 120;
  state.project.analysis.bpmConfidence = 0;
  state.project.analysis.meter = '4/4';
  state.project.analysis.key = null;
  state.project.analysis.engine = 'Whisper-small (Vietnamese lyrics)';
  state.project.analysis.engineNote = r.engine_note || 'Whisper ran 100% locally.';
  state.project.status = 'AI_DRAFT';

  state.project.notes = [];
  const raw=String($('#lyricsInput').value||'');
  state.project.lyricsText=raw;
  state.project.lyricsDocument=parseLyrics(raw);
  const timed=whisperTimedWords(r);
  state.project.whisperTiming={words:timed.map(w=>({start:w.start,end:w.end})),matchedWords:0,source:'Whisper timestamps only'};
  state.project.syllables=state.project.lyricsDocument.syllables.map(s=>({...s,note_id:null,unassigned:s.kind!=='PLACEHOLDER'}));
  state.project.lyricWarnings=raw.trim()?['Whisper supplied timing only; add a MIDI or note draft to align the supplied lyrics.']:[];
  state.project.unassignedSyllables=state.project.lyricsDocument.syllables.filter(s=>s.kind!=='PLACEHOLDER').map(s=>s.text);
  state.project.lyricMethod='user-lyrics + whisper timing only';

  $('#bpmInput').value = '120';
  $('#meterInput').value = '4/4';
  $('#projTitle').value = state.project.project.title;
  $('#projComposer').value = '';
  $('#projTags').value = '';

  // Only user-provided lyrics are displayed; the Whisper transcript is never
  // promoted into the score as wording.
  renderLyricsNav();
}

function whisperTimedWords(r){
  // Use only real word-level timestamps. Segment text is intentionally ignored:
  // distributing a segment evenly invents per-word timing and can shift lyrics.
  return (r.segments||[]).flatMap(seg=>(seg.words||[]).map(w=>({
    text:String(w.word||'').trim(),start:+w.start,end:+w.end
  })).filter(w=>w.text&&Number.isFinite(w.start)&&Number.isFinite(w.end)&&w.end>=w.start));
}
function lyricCompareKey(text){return String(text||'').toLocaleLowerCase('vi').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').replace(/[^a-z0-9]/g,'')}
function lyricSimilarity(a,b){
  a=lyricCompareKey(a);b=lyricCompareKey(b);if(!a||!b)return 0;if(a===b)return 1;
  const prev=Array.from({length:b.length+1},(_,i)=>i);
  for(let i=1;i<=a.length;i++){let diagonal=prev[0];prev[0]=i;for(let j=1;j<=b.length;j++){const old=prev[j];prev[j]=Math.min(prev[j]+1,prev[j-1]+1,diagonal+(a[i-1]===b[j-1]?0:1));diagonal=old}}
  return 1-Math.max(...prev)/Math.max(a.length,b.length);
}
function matchLyricsToWhisperSlots(lyrics,words){
  const n=lyrics.length,m=words.length;if(!n||!m)return[];
  const dp=Array.from({length:n+1},()=>new Float32Array(m+1));
  const back=Array.from({length:n+1},()=>new Uint8Array(m+1));
  for(let i=1;i<=n;i++){dp[i][0]=i*.92;back[i][0]=1}
  for(let j=1;j<=m;j++){dp[0][j]=j*.74;back[0][j]=2}
  const sim=Array.from({length:n},(_,i)=>words.map(w=>lyricSimilarity(lyrics[i].text,w.text)));
  for(let i=1;i<=n;i++)for(let j=1;j<=m;j++){
    const options=[dp[i-1][j-1]+(1-sim[i-1][j-1])*.95,dp[i-1][j]+.92,dp[i][j-1]+.74];
    let k=0;if(options[1]<options[k])k=1;if(options[2]<options[k])k=2;
    dp[i][j]=options[k];back[i][j]=k;
  }
  const pairs=[];let i=n,j=m;
  while(i||j){const op=back[i][j];if(i&&j&&op===0){const score=sim[i-1][j-1];if(score>=.52)pairs.push({lyricIndex:i-1,wordIndex:j-1,similarity:score});i--;j--}else if(i&&(j===0||op===1))i--;else if(j)j--;else break}
  return pairs.reverse();
}
function addUniqueAnalysisEngineStage(project,stage){
  project.analysis=project.analysis||{};
  const current=String(project.analysis.engine||'').split(/\s*\+\s*/).map(value=>value.trim()).filter(Boolean),key=String(stage||'').trim().toLocaleLowerCase('en');
  const parts=current.filter(value=>value.toLocaleLowerCase('en')!==key);
  if(!parts.length)parts.push(project.analysis.pitchEngine==='MIDI-direct'?'User MIDI guide':'Vocal stem');
  if(key)parts.push(String(stage).trim());
  project.analysis.engine=[...new Set(parts)].join(' + ');
}
function applyWhisperLyricsToScore(r){
  const raw=String($('#lyricsInput').value??state.project.lyricsText??'');
  const doc=parseLyrics(raw),spoken=doc.syllables.filter(s=>s.kind!=='PLACEHOLDER'),audioTimed=whisperTimedWords(r),sampleRate=state.project.source.sampleRate||44100,audioOffset=scoreAudioOffsetSamples(state.project)/sampleRate;
  // Whisper reports absolute source-audio time; note samples use score time.
  // Convert only matched anchors into score time so leading silence never pushes
  // lyrics hundreds of seconds past their MIDI notes. Keep raw timestamps too.
  const timed=audioTimed.filter(word=>word.end>audioOffset).map(word=>({...word,audioStart:word.start,audioEnd:word.end,start:Math.max(0,word.start-audioOffset),end:Math.max(0,word.end-audioOffset)}));
  const pairs=matchLyricsToWhisperSlots(spoken,timed),anchors=new Map(pairs.map(p=>[p.lyricIndex,timed[p.wordIndex]]));
  state.project.lyricsText=raw;state.project.lyricsDocument=doc;
  state.project.lyricMethod='user-lyrics + whisper word timestamps';
  state.project.whisperTiming={words:audioTimed.map(w=>({start:w.start,end:w.end})),matchedWords:pairs.length,source:'Whisper timestamps only',scoreOffsetSeconds:audioOffset};
  state.project.lyricTimingAnchors={signature:lyricsSignature(doc),timeline:'score-relative',scoreOffsetSeconds:audioOffset,items:pairs.map(match=>{const word=timed[match.wordIndex];return{lyricIndex:match.lyricIndex,start:word.start,end:word.end,audioStart:word.audioStart,audioEnd:word.audioEnd,similarity:match.similarity}})};
  alignLyricsToNotes(state.project,doc,anchors);
  if(!timed.length)state.project.lyricWarnings.push('Whisper returned no word-level timestamps. Supplied lyrics are preserved and aligned by note order for review.');
  else if(pairs.length<spoken.length)state.project.lyricWarnings.push(`${spoken.length-pairs.length} supplied word(s) had no confident Whisper timing match; the lyrics remain in the score and are flagged for review.`);
  addUniqueAnalysisEngineStage(state.project,'Whisper timing');
  state.project.analysis.engineNote='Displayed lyric wording comes only from the supplied raw lyrics; Whisper contributes timestamp evidence only.';
}

async function transcribeLyricsWithWhisper(){
  if(!state.project||!state.audioBlob)return toast('Open or analyze an audio file first');
  const operation=beginProcessingOperation(),btn=$('#whisperLyricsBtn'),canonicalAtStart=deepCopy(state.project),baseRevision=canonicalAtStart.revision||0,baseLyrics=String($('#lyricsInput').value??canonicalAtStart.lyricsText??'');btn.disabled=true;setProgress(8,'Whisper transcribing Vietnamese lyrics locally…');
  try{
    const fd=new FormData();fd.append('audio',state.audioBlob,state.project.source.name||'vocal.wav');fd.append('chunk_length_s','30');
    const resp=await fetch('/api/analyze/whisper',{method:'POST',body:fd,signal:operation.controller.signal});
    if(!resp.ok){let msg=`Whisper failed (${resp.status})`;try{const j=await resp.json();msg=j.detail?.message||j.detail||msg}catch{}throw new Error(msg)}
    const result=await resp.json();if(!isCurrentOperation(operation))return;
    const refinedCandidate=mutateProjectCandidate(canonicalAtStart,()=>applyWhisperLyricsToScore(result)),promotion=await promoteRefinedCandidate(refinedCandidate,{label:'Supplied lyrics + Whisper timing',baseRevision,baseLyrics,allowLyricsOnly:true});
    if(!promotion.ok){renderAll();const reason=promotion.stale?'The lyrics or canonical score changed while Whisper was processing.':promotion.saveFailed?'The refined snapshot could not be saved locally.':promotion.validation.errors.slice(0,4).join(' · ');setProgress(0,`Whisper candidate failed validation · previous canonical score retained · ${reason}`);toast('Whisper candidate kept out of the canonical score');return}
    setProgress(100,`Whisper → ${state.project.lyricsDocument.syllables.length} lyric tokens · ${state.project.notes.length} notes preserved`);
    toast(`Whisper lyrics ready · ${state.project.unassignedSyllables.length} tokens need review`);
  }catch(e){if(!isCurrentOperation(operation)||e?.name==='AbortError')return;console.error(e);setProgress(0,`Whisper failed: ${e.message||e}`);toast(`Whisper failed: ${e.message||e}`)}
  finally{btn.disabled=false;if(isCurrentOperation(operation))state.operationController=null}
}

function applyCombinedResult(r){
  // Start from SheetSage2 music data
  applySheetSage2Result(r);
  state.project.analysis.engine='SheetSage2 + Whisper timing';
  applyWhisperLyricsToScore({text:r.whisper_text,segments:r.whisper_segments||[]});
}
function inferMime(name){const e=name.split('.').pop().toLowerCase();return ({mp3:'audio/mpeg',wav:'audio/wav',flac:'audio/flac',m4a:'audio/mp4',aac:'audio/aac',aiff:'audio/aiff',mid:'audio/midi',midi:'audio/midi'}[e]||'audio/*')}
function beginProcessingOperation(){state.operationController?.abort();const id=++state.operationId,controller=new AbortController();state.operationController=controller;return{id,controller}}
function isCurrentOperation(operation){return!!operation&&state.operationId===operation.id}
function cancelProcessingOperation(){state.operationController?.abort();state.operationController=null;state.operationId++;state.analysisAbort=true;setProgress(0,'')}
function setProgress(p,t){
  const value=Math.max(0,Math.min(100,Number(p)||0)),message=String(t||''),processing=!!message&&value<100&&!/(failed|error|aborted|unavailable|^Engine:)/i.test(message),failed=!!message&&/(failed|error|aborted|unavailable|^Engine:)/i.test(message),status=processing?'processing':failed?'error':value>=100?'complete':'idle';
  state.processing={status,progress:value,label:message};document.body.dataset.processing=String(processing);
  const app=document.querySelector('.app');if(app){app.dataset.processing=String(processing);app.classList.toggle('comet-border',processing)}
  const statusNode=$('#saveStatus');if(statusNode){statusNode.dataset.state=status;if(processing)statusNode.textContent='Processing · '+message;else if(failed)statusNode.textContent='Processing failed · '+message;else if(value>=100)statusNode.textContent='Processing complete · '+message;else statusNode.textContent='Saved locally ✓'}
}

async function detectBPM(buffer){if(!buffer)return{bpm:120,confidence:0};const sr=buffer.sampleRate, ch=buffer.getChannelData(0), hop=Math.max(128,Math.floor(sr/200)), env=[];for(let i=0;i<ch.length;i+=hop){let e=0;const end=Math.min(ch.length,i+hop);for(let j=i;j<end;j++){const v=ch[j];e+=v*v}env.push(Math.sqrt(e/(end-i)))}const onset=new Float32Array(env.length);let mean=0;for(let i=1;i<env.length;i++){onset[i]=Math.max(0,env[i]-env[i-1]);mean+=onset[i]}mean/=Math.max(1,onset.length);for(let i=0;i<onset.length;i++)onset[i]=Math.max(0,onset[i]-mean*.4);let best=0,bpm=120,second=0;const rate=sr/hop;for(let cand=60;cand<=180;cand+=.5){const lag=Math.round(rate*60/cand);let s=0;for(let i=lag;i<onset.length;i++)s+=onset[i]*onset[i-lag];if(s>best){second=best;best=s;bpm=cand}else if(s>second)second=s}let conf=best?Math.max(0,Math.min(1,(best-second)/(best+1e-9)*5)):0;while(bpm<80)bpm*=2;while(bpm>170)bpm/=2;return{bpm:Math.round(bpm*10)/10,confidence:conf}}
function yinPitch(frame,sr){let rms=0;for(let i=0;i<frame.length;i++)rms+=frame[i]*frame[i];rms=Math.sqrt(rms/frame.length);if(rms<.012)return null;const minTau=Math.floor(sr/1000),maxTau=Math.min(Math.floor(sr/70),Math.floor(frame.length/2));let bestTau=-1,best=1;for(let tau=minTau;tau<=maxTau;tau++){let diff=0,norm=0;for(let i=0;i<frame.length-tau;i++){const d=frame[i]-frame[i+tau];diff+=d*d;norm+=frame[i]*frame[i]+frame[i+tau]*frame[i+tau]}const score=norm?diff/norm:1;if(score<best){best=score;bestTau=tau}}if(bestTau<0||best>.34)return null;const hz=sr/bestTau;if(hz<70||hz>1000)return null;const midi=69+12*Math.log2(hz/440);return{hz,midi,confidence:Math.max(0,Math.min(1,1-best/.34)),rms}}
async function detectPitchNotes(buffer,progressCb){if(!buffer)return[];const sr=buffer.sampleRate,len=buffer.length;const mono=new Float32Array(len);for(let c=0;c<buffer.numberOfChannels;c++){const d=buffer.getChannelData(c);for(let i=0;i<len;i++)mono[i]+=d[i]/buffer.numberOfChannels}const frameSize=2048,hop=1024;let raw=[];const total=Math.max(1,Math.floor((len-frameSize)/hop));for(let k=0,i=0;i+frameSize<len;i+=hop,k++){if(state.analysisAbort)throw new Error('analysis aborted');const p=yinPitch(mono.subarray(i,i+frameSize),sr);if(p)raw.push({sample:i+frameSize/2,midi:p.midi,confidence:p.confidence});if(k%80===0){progressCb?.(k/total*100,'Pitch draft '+Math.round(k/total*100)+'%');await new Promise(r=>setTimeout(r,0))}}if(!raw.length)return[];const grouped=[];let cur=null;for(const r of raw){const m=Math.round(r.midi);if(!cur||Math.abs(m-cur.midi)>1||r.sample-cur.lastSample>hop*3){if(cur)grouped.push(cur);cur={midi:m,startSample:r.sample,lastSample:r.sample,conf:[r.confidence],pitches:[r.midi]}}else{cur.lastSample=r.sample;cur.conf.push(r.confidence);cur.pitches.push(r.midi);cur.midi=Math.round(cur.pitches.sort((a,b)=>a-b)[Math.floor(cur.pitches.length/2)])}}if(cur)grouped.push(cur);const minDur=.09*sr;return grouped.filter(g=>g.lastSample-g.startSample>=minDur).map((g,idx)=>({id:uuid(),startSample:Math.max(0,Math.floor(g.startSample-hop/2)),endSample:Math.min(len,Math.floor(g.lastSample+hop)),midi:g.midi,confidence:g.conf.reduce((a,b)=>a+b,0)/g.conf.length,lyric:'',source:'AI_DRAFT',createdRevision:1,order:idx}))}
function classifyVocalToken(text){const n=text.toLocaleLowerCase('vi').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,'');if(/^(h+m+|hm+|la+|lalala+|o+h+|a+h+|u+h+)$/.test(n))return'VOCALISE';return'LEXICAL'}
function singingPartsForWord(text){return lyricCompareKey(text)==='dior'?['Di','or']:[String(text||'')]}
function parseLyricLine(raw,sectionId,phraseIndex){const phrase={id:uuid(),sectionId,order:phraseIndex,raw,segments:[],syllableIds:[]};const syllables=[];const parts=raw.match(/\/\/|\/|\.____|_{2,}|[^\s/]+/g)||[];let order=0;for(const part of parts){if(part==='//'){phrase.segments.push({type:'BREAK',strength:'STRONG'});continue}if(part==='/'){phrase.segments.push({type:'BREAK',strength:'MICRO'});continue}if(part==='.____'||/^_+$/.test(part)){const syl={id:uuid(),phraseId:phrase.id,sectionId,order:order++,rawText:part,text:part,normalizedText:'',kind:'PLACEHOLDER',sustainHint:true,attachedNoteIds:[],source:'USER'};syllables.push(syl);phrase.syllableIds.push(syl.id);phrase.segments.push({type:'SYLLABLE',syllableId:syl.id});continue}const sustain=/(-{2,}|—{2,})/.test(part);let text=part.replace(/(-{2,}|—{2,})+/g,'').replace(/^[,.;:!?]+|[,.;:!?]+$/g,'').trim();if(!text)continue;const kind=classifyVocalToken(text);const normalized=text.toLocaleLowerCase('vi').replace(/[.,;:!?]+$/g,'');const syl={id:uuid(),phraseId:phrase.id,sectionId,order:order++,rawText:part,text,normalizedText:normalized,kind,sustainHint:sustain,attachedNoteIds:[],source:'USER'};syllables.push(syl);phrase.syllableIds.push(syl.id);phrase.segments.push({type:'SYLLABLE',syllableId:syl.id});if(sustain)phrase.segments.push({type:'SUSTAIN_HINT',syllableId:syl.id})}return{phrase,syllables}}
function parseLyrics(raw){const doc={parserVersion:'1.0',rawSource:raw||'',title:'',sections:[],phrases:[],syllables:[],cues:[]};let section={id:uuid(),name:'Unsectioned',directive:'',order:0,phraseIds:[],cueIds:[]};doc.sections.push(section);let phraseIndex=0;for(const rawLine of (raw||'').split(/\r?\n/)){const line=rawLine.trim();if(!line)continue;if(/^#\s+/.test(line)&&!/^##/.test(line)){doc.title=line.replace(/^#\s+/,'').trim();continue}const sec=line.match(/^##\s*\[(.+)\]\s*$/);if(sec){const body=sec[1].trim(),parts=body.split(/\s+[—-]\s+/);section={id:uuid(),name:(parts.shift()||'Section').trim(),directive:parts.join(' - ').trim(),order:doc.sections.length,phraseIds:[],cueIds:[]};doc.sections.push(section);continue}const cue=line.match(/^\[(.+)\]$/);if(cue){const c={id:uuid(),sectionId:section.id,order:doc.cues.length,raw:line,text:cue[1],type:/echo|backing/i.test(cue[1])?'BACKING_VOCAL_CUE':'ARRANGEMENT_CUE'};doc.cues.push(c);section.cueIds.push(c.id);continue}if(/^#{2,}\s*/.test(line))continue;const parsed=parseLyricLine(rawLine,section.id,phraseIndex++);if(parsed.phrase.syllableIds.length){doc.phrases.push(parsed.phrase);doc.syllables.push(...parsed.syllables);section.phraseIds.push(parsed.phrase.id)}}if(doc.sections[0].phraseIds.length===0&&doc.sections[0].cueIds.length===0&&doc.sections.length>1)doc.sections.shift();return doc}
/* Parser v1.1: bracketed song sections are structure; bracket contents never
   become sung words. Vocal-run dots split syllables, trailing ellipses sustain,
   and vertical bars mark alternate/repeated vocal phrases. */
function parseLyricLine(raw,sectionId,phraseIndex){
  const phrase={id:uuid(),sectionId,order:phraseIndex,raw,segments:[],syllableIds:[],chordMarkers:[]},syllables=[];
  const parts=raw.match(/\{[^{}]+\}|\/\/|\/|\||_{2,}|[^\s/|{}]+/g)||[];let order=0;
  for(const part of parts){
    const chord=part.match(/^\{([^{}]+)\}$/);
    if(chord){const symbol=chord[1].trim();if(symbol)phrase.chordMarkers.push({symbol,syllableIndex:phrase.syllableIds.length});continue}
    if(part==='//'){phrase.segments.push({type:'BREAK',strength:'STRONG'});continue}
    if(part==='/'){phrase.segments.push({type:'BREAK',strength:'MICRO'});continue}
    if(part==='|'){phrase.segments.push({type:'BREAK',strength:'ALTERNATE'});continue}
    if(/^_+$/.test(part)){const syl={id:uuid(),phraseId:phrase.id,sectionId,order:order++,rawText:part,text:part,normalizedText:'',kind:'PLACEHOLDER',sustainHint:true,attachedNoteIds:[],source:'USER'};syllables.push(syl);phrase.syllableIds.push(syl.id);phrase.segments.push({type:'SYLLABLE',syllableId:syl.id});continue}
    const sustain=/(?:\.{2,}|…+|_{2,}|-{2,}|—{2,})$/.test(part),pieces=part.split(/(?:\.{2,}|…+)/).filter(Boolean);
    for(const piece of pieces){
      const text=piece.replace(/(?:_{2,}|-{2,}|—{2,})+/g,'').replace(/^[\s"'“”‘’.,;:!?…]+|[\s"'“”‘’.,;:!?…]+$/gu,'').trim();if(!text)continue;
      const kind=classifyVocalToken(text),normalized=text.toLocaleLowerCase('vi').replace(/[.,;:!?…]+$/gu,''),singingParts=singingPartsForWord(text);
      const syl={id:uuid(),phraseId:phrase.id,sectionId,order:order++,rawText:piece,text,normalizedText:normalized,singingParts,kind,sustainHint:sustain&&piece===pieces.at(-1),attachedNoteIds:[],source:'USER'};
      syllables.push(syl);phrase.syllableIds.push(syl.id);phrase.segments.push({type:'SYLLABLE',syllableId:syl.id});if(syl.sustainHint)phrase.segments.push({type:'SUSTAIN_HINT',syllableId:syl.id});
    }
  }
  phrase.chordMarkers.forEach(marker=>{marker.anchorSyllableId=phrase.syllableIds[marker.syllableIndex]||null});
  return{phrase,syllables};
}
function parseLyrics(raw){
  const doc={parserVersion:'1.6',rawSource:raw||'',title:'',sections:[],phrases:[],syllables:[],cues:[]};
  let section={id:uuid(),name:'Unsectioned',directive:'',barCount:8,barCountSource:'default',pickupBeats:0,order:0,phraseIds:[],cueIds:[]};doc.sections.push(section);
  let phraseIndex=0;const structural=/^(?:intro|verse|pre[\s-]?chorus|(?:post|final)[\s-]?chorus|chorus|bridge|instrumental(?:\s+bridge)?|outro|interlude|hook|refrain|coda|tag|breakdown)(?:\s+[\p{L}\d]+)*$/iu;
  for(const rawLine of (raw||'').split(/\r?\n/)){
    const line=rawLine.trim();if(!line)continue;
    if(/^#\s+/.test(line)&&!/^##/.test(line)){doc.title=line.replace(/^#\s+/,'').trim();continue}
    const bracket=line.match(/^(?:##\s*)?\[(.+)\]$/);
    if(bracket){
      const body=bracket[1].trim(),barMatch=body.match(/\b([148])\s*(?:bars?|measures?|ô\s*nhịp)\b/i),clean=barMatch?body.replace(barMatch[0],'').replace(/\s{2,}/g,' ').trim():body;
      const split=clean.match(/^(.*?)\s+[–—-]\s+(.*)$/),name=(split?.[1]||clean).trim(),directive=(split?.[2]||'').trim();
      if(structural.test(name)){
        const oneBarSection=/^intro\b/i.test(name),fourBarSection=/^chorus\s+teaser\b/i.test(name),instrumentalBridge=/^instrumental(?:\s+bridge)?\b/i.test(name);
        const defaultBars=oneBarSection?1:fourBarSection?4:instrumentalBridge?8:8;
        section={id:uuid(),name:name||'Section',directive,barCount:barMatch?+barMatch[1]:defaultBars,barCountSource:barMatch?'input':'default',pickupBeats:0,startSample:null,endSample:null,startBar:null,endBar:null,order:doc.sections.length,phraseIds:[],cueIds:[],rawHeader:line};doc.sections.push(section);
      }else{
        const c={id:uuid(),sectionId:section.id,order:doc.cues.length,raw:line,text:body,type:/echo|backing/i.test(body)?'BACKING_VOCAL_CUE':'ARRANGEMENT_CUE'};doc.cues.push(c);section.cueIds.push(c.id);
      }
      continue;
    }
    if(/^#{2,}\s*/.test(line))continue;
    const parsed=parseLyricLine(rawLine.replace(/\\+\s*$/u,''),section.id,phraseIndex++);
    if(parsed.phrase.syllableIds.length){doc.phrases.push(parsed.phrase);doc.syllables.push(...parsed.syllables);section.phraseIds.push(parsed.phrase.id)}
  }
  if(doc.sections[0].phraseIds.length===0&&doc.sections[0].cueIds.length===0&&doc.sections.length>1)doc.sections.shift();
  doc.sections.forEach((s,i)=>s.order=i);return doc;
}
function splitMergedLyricsTokens(project,doc=project?.lyricsDocument){
  if(!project||!doc?.phrases?.length||!Array.isArray(doc.syllables))return false;
  let changed=false;
  for(const phrase of doc.phrases){
    const originalIds=[...(phrase.syllableIds||[])];
    for(const originalId of originalIds){
      const original=doc.syllables.find(item=>item.id===originalId);if(!original||original.kind==='PLACEHOLDER')continue;
      const tokens=String(original.text||'').trim().split(/\s+/u).filter(Boolean);if(tokens.length<2)continue;
      const parsed=parseLyricLine(original.rawText||original.text,phrase.sectionId,phrase.order),parts=parsed.syllables.filter(item=>item.kind!=='PLACEHOLDER');
      if(parts.length!==tokens.length)continue;
      const notes=[...(original.attachedNoteIds||[])].map(id=>project.notes.find(note=>note.id===id)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample),frames=parts.map(()=>[]);
      if(notes.length){for(let i=0;i<notes.length;i++){const owner=Math.min(parts.length-1,Math.floor(i*parts.length/notes.length));frames[owner].push(notes[i].id)}if(notes.length<parts.length){for(let i=notes.length;i<parts.length;i++)frames[i].push(notes.at(-1).id)}}
      const split=parts.map((part,index)=>({...part,id:index===0?original.id:part.id,phraseId:original.phraseId,sectionId:original.sectionId,order:(original.order||0)+index,text:tokens[index],rawText:tokens[index],normalizedText:tokens[index].toLocaleLowerCase('vi').replace(/[.,;:!?…]+$/gu,''),attachedNoteIds:[...new Set(frames[index])],targetSample:frames[index].length?project.notes.find(note=>note.id===frames[index][0])?.startSample:Math.max(0,(Number(original.targetSample)||0)+index),source:original.source||'USER',needs_review:original.needs_review,manualBreakBefore:index===0&&!!original.manualBreakBefore,sustainHint:index===parts.length-1&&!!original.sustainHint}));
      const index=doc.syllables.indexOf(original);if(index<0)continue;doc.syllables.splice(index,1,...split);
      const phraseIndex=phrase.syllableIds.indexOf(original.id);if(phraseIndex>=0)phrase.syllableIds.splice(phraseIndex,1,...split.map(item=>item.id));
      const segmentIndex=phrase.segments.findIndex(segment=>segment.type==='SYLLABLE'&&segment.syllableId===original.id);if(segmentIndex>=0){let end=segmentIndex+1;while(phrase.segments[end]?.type==='SUSTAIN_HINT'&&phrase.segments[end]?.syllableId===original.id)end++;phrase.segments.splice(segmentIndex,end-segmentIndex,...parsed.phrase.segments.map(segment=>({...segment,syllableId:original.id===segment.syllableId?original.id:split.find((_,i)=>parts[i]?.id===segment.syllableId)?.id||segment.syllableId})));}
      changed=true;
    }
    phrase.syllableIds?.forEach((id,index)=>{const item=doc.syllables.find(syl=>syl.id===id);if(item)item.order=index});
  }
  if(changed){doc.syllables.sort((a,b)=>{const pa=doc.phrases.findIndex(phrase=>phrase.id===a.phraseId),pb=doc.phrases.findIndex(phrase=>phrase.id===b.phraseId);return pa-pb||a.order-b.order});doc.rawSource=String(project.lyricsText??doc.rawSource??'');}
  return changed;
}
function ensureLyricsDocument(){if(!state.project)return null;const doc=state.project.lyricsDocument;if(!doc||doc.parserVersion!=='1.6'){const raw=state.project.lyricsText||doc?.rawSource||$('#lyricsInput').value||'';state.project.lyricsText=raw;$('#lyricsInput').value=raw;mapLyrics(false,{preserveNotes:true})}else if(doc.alignmentVersion!==10||state.project.notes.some(n=>n.source==='LYRIC_COVERAGE_DRAFT')){mapLyrics(false)}const current=state.project.lyricsDocument;if(current&&!state._migratingLyricsTokens&&(state._lyricsMigrationProject!==state.project||state._lyricsMigrationDoc!==current)){state._migratingLyricsTokens=true;try{if(splitMergedLyricsTokens(state.project,current)){syncCanonicalLyricsFromDoc(state.project);syncSectionTimeline(state.project,state.project.lyricsDocument);state.project.lyricsTokenMigrationVersion=1;markDirty()}state._lyricsMigrationProject=state.project;state._lyricsMigrationDoc=state.project.lyricsDocument}catch(error){state._lyricsMigrationProject=null;state._lyricsMigrationDoc=null;throw error}finally{state._migratingLyricsTokens=false}}const finalDoc=state.project.lyricsDocument;if(!finalDoc.plannedBars||finalDoc.timelineVersion!==3)syncSectionTimeline(state.project,finalDoc);return finalDoc}
function getSyllable(id){if(!id)return null;const doc=ensureLyricsDocument();if(!doc)return null;const syllables=doc.syllables||[];let cache=state._syllableByIdCache;if(cache?.project!==state.project||cache.doc!==doc||cache.syllables!==syllables||cache.length!==syllables.length){const byId=new Map();for(const syllable of syllables)if(!byId.has(syllable.id))byId.set(syllable.id,syllable);cache={project:state.project,doc,syllables,length:syllables.length,byId};state._syllableByIdCache=cache}return cache.byId.get(id)||null}
function lyricFlowWords(doc=state.project?.lyricsDocument){if(!doc)return[];const words=doc.syllables||[],byId=new Map(words.map(word=>[word.id,word])),ordered=[],seen=new Set(),add=word=>{if(word&&word.kind!=='PLACEHOLDER'&&!seen.has(word.id)){seen.add(word.id);ordered.push(word)}};for(const section of [...(doc.sections||[])].sort((a,b)=>(a.order||0)-(b.order||0)))for(const phraseId of section.phraseIds||[]){const phrase=doc.phrases?.find(item=>item.id===phraseId);for(const id of phrase?.syllableIds||[])add(byId.get(id))}for(const word of words)add(word);return ordered}
function lyricSyllablesForNote(n){const ids=n?.lyricSyllableIds?.length?n.lyricSyllableIds:n?.lyricSyllableId?[n.lyricSyllableId]:[];return ids.map(getSyllable).filter(Boolean)}
function repeatDurationMembers(syllable,project=state.project){if(!syllable?.repeatDurationGroupId||syllable.repeatDurationGroupId!==syllable.id)return[syllable].filter(Boolean);return(project?.lyricsDocument?.syllables||[]).filter(item=>item.repeatDurationGroupId===syllable.repeatDurationGroupId).sort((a,b)=>(a.order||0)-(b.order||0))}
function lyricDisplayText(syllable,project=state.project){return repeatDurationMembers(syllable,project).map(item=>String(item?.text||'').trim()).filter(Boolean).join(' ')}
function lyricForNote(n){const syllables=lyricSyllablesForNote(n).filter(s=>!s.repeatDurationGroupId||s.repeatDurationGroupId===s.id);if(!syllables.length)return n?.lyric??'';return syllables.map(s=>{const frame=lyricFrameNotes(s),index=frame.findIndex(note=>note.id===n?.id),parts=s.singingParts?.length?s.singingParts:[s.text];if(parts.length>1&&frame.length>1){const part=parts[Math.min(Math.max(0,index),parts.length-1)];return index<parts.length-1?part+'-':part}return index>0?'':lyricDisplayText(s)}).filter(Boolean).join(' ')}
function setLyricShiftMode(auto){state.autoShiftLyrics=!!auto;try{localStorage.setItem('scorelocal.lyrics-shift-mode',auto?'auto':'single')}catch{}const a=$('#lyricsAutoShiftMode'),s=$('#lyricsSingleMode');if(a)a.setAttribute('aria-pressed',String(!!auto));if(s)s.setAttribute('aria-pressed',String(!auto));if(a)a.title=auto?'Dragging a lyric shifts its phrase and downstream notes together':'Auto-shift is off';if(s)s.title=auto?'Move one word only':'Dragging a lyric moves only that word'}
function lyricFrameNotes(syl){return(syl?.attachedNoteIds||[]).map(id=>getNote(id)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample)}
function isPrimaryLyricNote(n){const syllables=lyricSyllablesForNote(n).filter(s=>!s.repeatDurationGroupId||s.repeatDurationGroupId===s.id);if(!syllables.length)return !!n?.lyric;return syllables.some(s=>{const frame=lyricFrameNotes(s);return !frame.length||(s.singingParts?.length>1&&frame.length>1?frame.some(note=>note.id===n.id):frame[0].id===n.id)})}
function lyricFrameAnchorSample(n){const syl=n?.lyricSyllableId?getSyllable(n.lyricSyllableId):null,frame=lyricFrameNotes(syl);return frame.length?frame[0].startSample:n?.startSample||0}
function setLyricForNote(n,text,targetSyllableId=null){
  const doc=ensureLyricsDocument(),linked=lyricSyllablesForNote(n);let syl=targetSyllableId?getSyllable(targetSyllableId):linked.find(item=>item.id===state.selectedLyricId)||(linked.length===1?linked[0]:null);
  if(linked.length>1&&!syl){toast('This note has multiple lyric words. Select one word chip before editing it.');return false}
  if(!text){if(syl){const frame=syl.attachedNoteIds||[];if(frame.length<=1){toast('A lyric word must stay linked to a note. Delete the word chip to remove it.');return false}syl.attachedNoteIds=frame.filter(id=>id!==n.id);syncCanonicalLyricsFromDoc();return true}n.lyric='';n.lyricSyllableId=null;syncCanonicalLyricsFromDoc();return true}
  if(!syl){let section=doc.sections[0];if(!section){section={id:uuid(),name:'Manual',directive:'',order:0,phraseIds:[],cueIds:[]};doc.sections.push(section)}let phrase=doc.phrases.find(p=>p.sectionId===section.id&&p.manual);if(!phrase){phrase={id:uuid(),sectionId:section.id,order:doc.phrases.length,raw:'',segments:[],syllableIds:[],manual:true};doc.phrases.push(phrase);section.phraseIds.push(phrase.id)}const parsed=parseLyricLine(String(text).trim(),section.id,phrase.order),tokens=parsed.syllables.filter(item=>item.kind!=='PLACEHOLDER');if(tokens.length!==1){toast('Enter one word at a time; multi-word text is split by the lyrics flow.');return false}syl={...tokens[0],phraseId:phrase.id,sectionId:section.id,order:phrase.syllableIds.length,attachedNoteIds:[n.id],source:'USER_EDIT'};doc.syllables.push(syl);phrase.syllableIds.push(syl.id);phrase.segments.push(...parsed.phrase.segments.map(segment=>({...segment,syllableId:syl.id})));phrase.raw=phraseRawFromSegments(phrase,doc);updateLyricsSourcePhrase(doc,phrase)}
  else{const extension=String(syl.rawText||'').match(/(?:\.{2,}|…+|_{2,}|-{2,}|—{2,}|[,;:!?]+)$/u)?.[0]||'';syl.text=String(text).trim();syl.rawText=syl.text+extension;syl.normalizedText=syl.text.toLocaleLowerCase('vi');syl.source='USER_EDIT';const phrase=doc.phrases.find(item=>item.id===syl.phraseId);if(phrase){phrase.raw=phraseRawFromSegments(phrase,doc);updateLyricsSourcePhrase(doc,phrase)}}
  syncCanonicalLyricsFromDoc();return true;
 }
function syncSectionTimeline(project,doc){
  const measures=buildMeasures(project),audioEnd=Math.round(scoreTimelineDuration(project)*(project.source.sampleRate||44100));let barCursor=0,previousEnd=0;
  for(const sec of doc.sections){
    sec.barCount=[1,4,8].includes(+sec.barCount)?+sec.barCount:8;
    sec.startBar=Number.isFinite(sec.manualStartBar)?Math.max(0,Math.min(measures.length,Math.round(sec.manualStartBar))):barCursor;
    sec.endBar=sec.startBar+sec.barCount;barCursor=Math.max(barCursor,sec.endBar);
    const startMeasure=measures[Math.min(sec.startBar,Math.max(0,measures.length-1))],endMeasure=measures[Math.min(sec.endBar,Math.max(0,measures.length-1))];
    const nominalStart=Number.isFinite(sec.manualStartSample)?Math.max(0,Math.min(audioEnd,sec.manualStartSample)):(startMeasure?.startSample??audioEnd);
    const nominalEnd=sec.endBar>=measures.length?audioEnd:(endMeasure?.startSample??nominalStart);
    sec.nominalStartSample=Number.isFinite(sec.manualStartSample)?sec.manualStartSample:nominalStart;sec.nominalEndSample=Math.max(sec.nominalStartSample,nominalEnd);
    const lyricNotes=doc.syllables.filter(s=>s.sectionId===sec.id).flatMap(s=>s.attachedNoteIds||[]).map(id=>project.notes.find(n=>n.id===id)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample);
    sec.lyricStartSample=lyricNotes.length?lyricNotes[0].startSample:null;sec.lyricEndSample=lyricNotes.length?lyricNotes.at(-1).endSample:null;
    sec.pickupSamples=sec.lyricStartSample==null?0:Math.max(0,sec.nominalStartSample-sec.lyricStartSample);
    // Section markers stay on the metrical bar line. A pickup can place lyric
    // words before that boundary without shifting every following section.
    sec.startSample=nominalStart;
    sec.endSample=sec.nominalEndSample;sec.pickup=true;sec.overlapsPrevious=sec.lyricStartSample!=null&&previousEnd>sec.lyricStartSample;
    if(lyricNotes.length)previousEnd=Math.max(previousEnd,lyricNotes.at(-1).endSample);
    sec.plannedStartBarLabel=sec.startBar+1;sec.startBarLabel=sec.plannedStartBarLabel;sec.lyricStartBarLabel=sec.lyricStartSample==null?null:Math.max(1,measureIndexAtSample(sec.lyricStartSample,measures)+1);sec.endBarLabel=Math.min(sec.endBar,measures.length);sec.audioBarCount=Math.max(0,sec.endBarLabel-Math.min(sec.startBar,measures.length));
  }
  doc.plannedBars=barCursor;doc.audioBars=measures.length;doc.timelineVersion=3;
}
function normalizeRepeatedWordDurations(project,doc){
  if(!project?.notes?.length||!doc?.phrases?.length)return false;
  const notes=[...project.notes].sort((a,b)=>a.startSample-b.startSample),noteById=new Map(notes.map(note=>[note.id,note])),noteIndex=new Map(notes.map((note,index)=>[note.id,index])),sr=Number(project.source?.sampleRate)||44100;let changed=false;
  const expectedFrame=(run,index)=>index<run.length-1?[run[index].baseNote.id,run[index+1].baseNote.id]:[run[index].baseNote.id];
  const sameIds=(a,b)=>a.length===b.length&&a.every((id,index)=>id===b[index]);
  const breakBetween=(phrase,a,b)=>{const ai=(phrase?.segments||[]).findIndex(segment=>segment.syllableId===a.id),bi=(phrase?.segments||[]).findIndex(segment=>segment.syllableId===b.id);return ai>=0&&bi>ai&&(phrase.segments||[]).slice(ai+1,bi).some(segment=>segment.type==='BREAK')};
  const wordsById=new Map((doc.syllables||[]).map(word=>[word.id,word]));
  const existingGroups=new Map();for(const word of doc.syllables||[])if(word.repeatDurationGroupId){if(!existingGroups.has(word.repeatDurationGroupId))existingGroups.set(word.repeatDurationGroupId,[]);existingGroups.get(word.repeatDurationGroupId).push(word)}
  for(const [groupId,members] of existingGroups){
    const ordered=[...members].sort((a,b)=>a.order-b.order),first=wordsById.get(groupId),phrase=doc.phrases.find(item=>item.syllableIds?.includes(groupId)),base=ordered.map(word=>word.repeatDurationOriginalNoteIds||word.attachedNoteIds||[]),run=ordered.map((word,index)=>({word,baseNote:base[index].length===1?noteById.get(base[index][0]):null})),normalized=word=>String(word?.text||'').normalize('NFC').trim().toLocaleLowerCase('vi');
    const tokenChain=!!phrase&&ordered.length>=2&&ordered.every((word,index)=>word.phraseId===first?.phraseId&&normalized(word)===normalized(first)&&word.kind!=='PLACEHOLDER'&&(index===0||!breakBetween(phrase,ordered[index-1],word)));
    const expected=run.map((item,index)=>item.baseNote?expectedFrame(run,index):[]),framesMatch=run.every((item,index)=>item.baseNote&&sameIds(item.word.attachedNoteIds||[],expected[index])),notesContiguous=run.every((item,index)=>item.baseNote&&(!index?(noteIndex.get(item.baseNote.id)>=0):noteIndex.get(item.baseNote.id)===noteIndex.get(run[index-1].baseNote?.id)+1&&item.baseNote.midi===run[index-1].baseNote?.midi&&Math.abs(item.baseNote.startSample-run[index-1].baseNote.endSample)<=sr*.06));
    if(!tokenChain||!framesMatch||!notesContiguous){
      ordered.forEach((word,index)=>{const actual=word.attachedNoteIds||[],wasExpected=sameIds(actual,expected[index]);if(wasExpected||!actual.length)word.attachedNoteIds=[...(word.repeatDurationOriginalNoteIds||[])];delete word.repeatDurationGroupId;delete word.repeatDurationOriginalNoteIds;delete word.repeatDurationLastNoteId;changed=true});
    }
  }
  const validRuns=[];
  for(const phrase of doc.phrases||[]){
    const sequence=(phrase.syllableIds||[]).map(id=>wordsById.get(id)||null);
    for(let i=0;i<sequence.length;){
      const first=sequence[i];if(!first||first.kind==='PLACEHOLDER'){i++;continue}
      const key=String(first.text||'').normalize('NFC').trim().toLocaleLowerCase('vi');if(!key){i++;continue}
      let end=i+1;while(end<sequence.length){const next=sequence[end],prior=sequence[end-1];if(!next||next.kind==='PLACEHOLDER'||breakBetween(phrase,prior,next)||String(next.text||'').normalize('NFC').trim().toLocaleLowerCase('vi')!==key)break;end++}
      if(end-i>=2){
        const run=sequence.slice(i,end).map(word=>({word,baseIds:word.repeatDurationOriginalNoteIds||word.attachedNoteIds||[]}));
        if(run.every(item=>item.baseIds.length===1)){
          run.forEach(item=>item.baseNote=noteById.get(item.baseIds[0]));
           const contiguous=run.every((item,index)=>item.baseNote&&(!index||(noteIndex.get(item.baseNote.id)===noteIndex.get(run[index-1].baseNote?.id)+1&&item.baseNote.midi===run[index-1].baseNote?.midi&&Math.abs(item.baseNote.startSample-run[index-1].baseNote.endSample)<=sr*.06)));
          if(contiguous)validRuns.push(run);
        }
      }
      i=Math.max(i+1,end);
    }
  }
  const validWordIds=new Set(validRuns.flat().map(item=>item.word.id));
  for(const word of doc.syllables||[])if(word.repeatDurationGroupId&&!validWordIds.has(word.id)){
    if(!word.attachedNoteIds?.length)word.attachedNoteIds=[...(word.repeatDurationOriginalNoteIds||[])];delete word.repeatDurationGroupId;delete word.repeatDurationOriginalNoteIds;delete word.repeatDurationLastNoteId;changed=true;
  }
  for(const run of validRuns){
    const groupId=run[0].word.id;
    run.forEach((item,index)=>{
      const word=item.word,frame=expectedFrame(run,index);
      if(word.repeatDurationGroupId!==groupId||!word.repeatDurationOriginalNoteIds){word.repeatDurationGroupId=groupId;word.repeatDurationOriginalNoteIds=[...item.baseIds];changed=true}
      if(!sameIds(word.attachedNoteIds||[],frame)){word.attachedNoteIds=frame;changed=true}
      if(index===0){if(word.repeatDurationLastNoteId!==run.at(-1).baseNote.id){word.repeatDurationLastNoteId=run.at(-1).baseNote.id;changed=true}}
      else if(word.repeatDurationLastNoteId){delete word.repeatDurationLastNoteId;changed=true}
    });
  }
  return changed;
}
function syncCanonicalLyricsFromDoc(project=state.project,{normalizeDurations=true}={}){
  if(!project?.lyricsDocument)return;
  const doc=project.lyricsDocument;if(normalizeDurations)normalizeRepeatedWordDurations(project,doc);const words=lyricFlowWords(doc),previous=new Map((project.syllables||[]).map(s=>[s.id,s])),sections=new Map(doc.sections.map(s=>[s.id,s.name])),validIds=new Set(doc.syllables.map(s=>s.id)),manualLyrics=new Map(project.notes.filter(n=>n.lyric&&!validIds.has(n.lyricSyllableId)&&!(n.lyricSyllableIds||[]).some(id=>validIds.has(id))).map(n=>[n.id,n.lyric]));
  for(const note of project.notes)note.lyricSyllableIds=[];
  for(const syl of words)for(const id of syl.attachedNoteIds||[]){const note=project.notes.find(n=>n.id===id);if(note&&!note.lyricSyllableIds.includes(syl.id))note.lyricSyllableIds.push(syl.id)}
  for(const note of project.notes){const linked=note.lyricSyllableIds.map(id=>words.find(s=>s.id===id)).filter(Boolean);if(linked.length){note.lyricSyllableId=linked[0].id;note.lyric=linked.map(s=>s.text).join(' ')}else{note.lyricSyllableId=null;note.lyric=manualLyrics.get(note.id)||''}}
  project.syllables=words.map(s=>{const old=previous.get(s.id)||{},noteIds=[...(s.attachedNoteIds||[])].sort((a,b)=>(project.notes.find(n=>n.id===a)?.startSample||0)-(project.notes.find(n=>n.id===b)?.startSample||0));const frame=noteIds.map(id=>project.notes.find(n=>n.id===id)).filter(Boolean);return{...old,id:s.id,text:s.text,align_text:s.text,order:s.order,section:sections.get(s.sectionId)||'',syllabic:old.syllabic||'single',elision:!!old.elision,extend:!!s.sustainHint,vocalise:s.kind==='VOCALISE',needs_review:!!old.needs_review,note_id:noteIds[0]||null,note_ids:noteIds,frame_kind:noteIds.length===2?'MELISMA':'SINGLE_NOTE',frame_start_sample:frame.length?frame[0].startSample:null,frame_end_sample:frame.length?frame.at(-1).endSample:null,unassigned:!noteIds.length,source:s.source||'USER'}});
  syncInlineLyricChords(project,doc);
}
function syncInlineLyricChords(project,doc=project?.lyricsDocument){
  if(!project?.project||!doc)return;
  const chords=Array.isArray(project.project.chords)?project.project.chords:[],inline=chords.filter(chord=>chord.source==='LYRICS_INLINE'),phraseOrderById=new Map((doc.phrases||[]).map(phrase=>[phrase.id,phrase.order])),byMarker=new Map(inline.map(chord=>[chord.sourceRefKey||`${phraseOrderById.get(chord.lyricPhraseId)??chord.lyricPhraseOrder??-1}:${chord.lyricMarkerIndex}`,chord])),next=[],usedInline=new Set();let flowOrder=0;
  for(const phrase of doc.phrases||[]){
    const markers=phrase.chordMarkers||[],wordIds=phrase.syllableIds||[];
    markers.forEach((marker,index)=>{
      const wordId=marker.anchorSyllableId||wordIds[Number(marker.syllableIndex)||0];if(!wordId)return;
      const word=doc.syllables.find(item=>item.id===wordId);
      const note=(word?.attachedNoteIds||[]).map(id=>project.notes.find(item=>item.id===id)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample)[0];
      const markerIndex=Number.isInteger(marker.markerIndex)?marker.markerIndex:index,refKey=`${phrase.order}:${markerIndex}`,existing=byMarker.get(refKey)||inline.find(chord=>!usedInline.has(chord.id)&&chord.lyricPhraseOrder===phrase.order&&chord.lyricSyllableId===wordId&&chord.symbol===marker.symbol),storedAnchor=existing?.anchorNoteId?project.notes.find(item=>item.id===existing.anchorNoteId):null,reattachedAnchor=existing?.manualPosition&&existing.anchorNoteId&&!storedAnchor?nearestChordNote(project,Number(existing.startSample)||0):null,anchoredNote=existing?.manualPosition?storedAnchor||reattachedAnchor:note;if(existing)usedInline.add(existing.id);
      const sample=anchoredNote?.startSample??(existing?.manualPosition?Number(existing.startSample):(note?.startSample??Number(word?.targetSample)));if(!Number.isFinite(sample))return;
      next.push({...existing,id:existing?.id||uuid(),source:'LYRICS_INLINE',authority:existing?.authority||'USER_REFERENCE',confidence:1,authoritative:true,sourceRefKey:refKey,flowOrder:existing?.flowOrder??flowOrder,lyricPhraseId:phrase.id,lyricPhraseOrder:phrase.order,lyricSectionId:phrase.sectionId,lyricMarkerIndex:markerIndex,lyricSyllableId:wordId,anchorNoteId:anchoredNote?.id||(existing?.manualPosition?null:note?.id)||null,startSample:Math.max(0,Math.round(sample)),symbol:String(marker.symbol||'').trim()});flowOrder++;
    });
  }
  const retained=chords.filter(chord=>chord.source!=='LYRICS_INLINE'&&isUserChordEvent(chord));
  project.project.chords=normalizeChordFlow([...retained,...next]);
}
function isUserChordEvent(chord){return !!chord&&(chord.source==='LYRICS_INLINE'||chord.source==='USER_REFERENCE'||chord.source==='USER_EDIT'||chord.source==='USER'||chord.authoritative===true||!chord.source)}
function normalizeChordFlow(chords){return [...(chords||[])].filter(isUserChordEvent).sort((a,b)=>(Number(a.startSample)||0)-(Number(b.startSample)||0)||(Number(a.flowOrder)||0)-(Number(b.flowOrder)||0)).map((chord,index)=>({...chord,flowOrder:index}))}
function inlineChordIntervals(project,doc=project?.lyricsDocument){
  if(!project||!doc)return[];const noteById=new Map((project.notes||[]).map(note=>[note.id,note])),bySection=new Map();
  for(const phrase of doc.phrases||[])for(const marker of phrase.chordMarkers||[]){
    const wordId=marker.anchorSyllableId||phrase.syllableIds?.[Number(marker.syllableIndex)||0],word=doc.syllables.find(item=>item.id===wordId),note=(word?.attachedNoteIds||[]).map(id=>noteById.get(id)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample)[0],sample=note?.startSample??Number(word?.targetSample);
    if(!Number.isFinite(sample))continue;if(!bySection.has(phrase.sectionId))bySection.set(phrase.sectionId,[]);bySection.get(phrase.sectionId).push({start:sample,phraseId:phrase.id});
  }
  const sections=new Map((doc.sections||[]).map(section=>[section.id,section])),out=[];
  for(const [sectionId,items] of bySection){items.sort((a,b)=>a.start-b.start);const section=sections.get(sectionId),sectionNotes=(doc.syllables||[]).filter(word=>word.sectionId===sectionId).flatMap(word=>(word.attachedNoteIds||[]).map(id=>noteById.get(id))).filter(Boolean),sectionEnd=Number(section?.endSample)||Math.max(0,...sectionNotes.map(note=>note.endSample));
    items.forEach((item,index)=>out.push({start:item.start,end:items[index+1]?.start||sectionEnd,sectionId}));
  }
  return out;
}
function lyricFlowIssueSet(project,doc,plannedFrames=null){
  const words=lyricFlowWords(doc),notes=[...(project?.notes||[])].sort((a,b)=>a.startSample-b.startSample),indexById=new Map(notes.map((note,index)=>[note.id,index])),owners=new Map(notes.map(note=>[note.id,0])),issues=new Set();let previousFirst=-1;
  for(let i=0;i<words.length;i++){
    const word=words[i],indices=(plannedFrames?.get(word.id)??(word.attachedNoteIds||[]).map(id=>indexById.get(id)).filter(Number.isInteger)).filter(Number.isInteger);
    if(!indices.length){issues.add(`word-unlinked:${word.id}`);continue}
    if(indices.length>2)issues.add(`frame-over-two:${word.id}`);
    if(indices.length===2&&indices[1]!==indices[0]+1)issues.add(`frame-not-adjacent:${word.id}`);
    if(indices[0]<previousFirst)issues.add(`word-order:${i-1}:${i}`);previousFirst=indices[0];
    for(const index of new Set(indices)){const note=notes[index];if(!note)continue;owners.set(note.id,(owners.get(note.id)||0)+1)}
  }
  for(const note of notes){const count=owners.get(note.id)||0;if(count>2)issues.add(`note-over-two:${note.id}`);if(count===0&&!/(?:INST|ACCOMP)/i.test(String(note.source||'')))issues.add(`note-unowned:${note.id}`)}
  return issues;
}
function lyricFlowPlanIsSafe(project,doc,plannedFrames){const before=lyricFlowIssueSet(project,doc),after=lyricFlowIssueSet(project,doc,plannedFrames);for(const issue of after)if(!before.has(issue))return false;return true}
function lyricsSignature(doc){return lyricFlowWords(doc).filter(s=>s.kind!=='PLACEHOLDER').map(s=>lyricCompareKey(s.text)).join('\u001f')}
function removeSyntheticLyricCoverageNotes(project,doc){
  const removed=new Set((project.notes||[]).filter(n=>n.source==='LYRIC_COVERAGE_DRAFT').map(n=>n.id));
  if(!removed.size)return false;
  project.notes=project.notes.filter(n=>!removed.has(n.id));
  for(const syl of doc?.syllables||[])syl.attachedNoteIds=(syl.attachedNoteIds||[]).filter(id=>!removed.has(id));
  project.lyricWarnings=(project.lyricWarnings||[]).filter(w=>!String(w).startsWith('Low-confidence draft notes:'));
  project.status=project.notes.length?'DRAFT':'INPUT_READY';
  return true;
}
function repairLyricCoverage(project,doc){
  const spoken=lyricFlowWords(doc),sr=project.source.sampleRate||44100,audioEnd=Math.max(0,Math.round(scoreTimelineDuration(project)*sr));
  project.lyricWarnings=(project.lyricWarnings||[]).filter(w=>!String(w).startsWith('Unmatched vocal note at ')&&!String(w).startsWith('Coverage repair linked ')&&!String(w).startsWith('Note-to-word overflow:'));
  project.unassignedSyllables=[];
  const notes=project.notes.sort((a,b)=>a.startSample-b.startSample),generated=0,frames=new Map(),owners=notes.map(()=>[]),indexById=new Map(notes.map((n,i)=>[n.id,i]));
  for(const s of spoken){const ids=[...new Set((s.attachedNoteIds||[]).filter(id=>noteById.has(id)))].sort((a,b)=>indexById.get(a)-indexById.get(b));frames.set(s.id,ids);s.attachedNoteIds=ids}
  const rebuildOwners=()=>{owners.forEach(x=>x.length=0);for(const s of spoken)for(const id of frames.get(s.id)||[]){const idx=indexById.get(id);if(idx!=null&&!owners[idx].includes(s.id))owners[idx].push(s.id)}};
  const frameIndices=s=>(frames.get(s.id)||[]).map(id=>indexById.get(id)).filter(Number.isInteger).sort((a,b)=>a-b);
  const flowBounds=wordIndex=>{let lower=0,upper=notes.length-1;for(let i=wordIndex-1;i>=0;i--){const indices=frameIndices(spoken[i]);if(indices.length){lower=indices.at(-1);break}}for(let i=wordIndex+1;i<spoken.length;i++){const indices=frameIndices(spoken[i]);if(indices.length){upper=indices[0];break}}return lower<=upper?{lower,upper}:null};
  const frameFitsFlow=(wordIndex,indices)=>{const sorted=[...new Set(indices)].sort((a,b)=>a-b),bounds=flowBounds(wordIndex);return !!bounds&&sorted.length>0&&sorted.length<=2&&(sorted.length<2||sorted[1]===sorted[0]+1)&&sorted[0]>=bounds.lower&&sorted.at(-1)<=bounds.upper};
  rebuildOwners();
  const targetFor=(s,i)=>Number.isFinite(Number(s.targetSample))?Number(s.targetSample):audioEnd*(spoken.length>1?i/(spoken.length-1):0),noteSteps=notes.slice(1).map((n,i)=>(n.startSample-notes[i].startSample)/sr).filter(step=>step>.025&&step<4).sort((a,b)=>a-b),medianStep=noteSteps.length?noteSteps[noteSteps.length>>1]:.4,assignmentRadius=sr*Math.max(.75,Math.min(1.2,medianStep*1.5));
  for(let i=0;i<spoken.length;i++){
    const s=spoken[i];if((frames.get(s.id)||[]).length)continue;
    const target=targetFor(s,i),bounds=flowBounds(i);if(!bounds){s.needs_review=true;continue}
    const candidates=notes.map((n,j)=>({n,j,distance:Math.abs(n.startSample-target),ownerCount:owners[j]?.length||0})).filter(item=>item.j>=bounds.lower&&item.j<=bounds.upper&&item.ownerCount<2&&item.distance<=assignmentRadius&&frameFitsFlow(i,[item.j])).sort((a,b)=>(a.distance+a.ownerCount*sr*.06)-(b.distance+b.ownerCount*sr*.06)||a.j-b.j),candidate=candidates[0];
    if(candidate){frames.set(s.id,[candidate.n.id]);s.attachedNoteIds=[candidate.n.id];s.needs_review=true;owners[candidate.j].push(s.id)}else{s.needs_review=true}
  }
  rebuildOwners();
  for(let j=0;j<notes.length;j++){
    if(owners[j]?.length)continue;
    const n=notes[j];
    n.needs_review=true;project.lyricWarnings.push(`Unmatched vocal note at ${(n.startSample/sr).toFixed(2)}s; no adjacent lyric frame fits the ordered flow, so the note remains flagged for review.`);
  }
  rebuildOwners();
  project.unassignedSyllables=spoken.filter(s=>!(s.attachedNoteIds||[]).some(id=>noteById.has(id))).map(s=>s.text);
  for(const s of spoken)if(!s.attachedNoteIds?.length)s.needs_review=true;
  return{generated,overflowFrames:0,unassigned:spoken.filter(s=>!s.attachedNoteIds?.length).length,unowned:notes.filter((_,i)=>!owners[i]?.length).length};
}
function alignLyricsToNotes(project,doc,anchors=new Map(),{allowNoteSplits=true}={}){
  const spoken=lyricFlowWords(doc),notes=[...project.notes].sort((a,b)=>a.startSample-b.startSample),sr=project.source.sampleRate||44100;
  project.lyricWarnings=[];project.unassignedSyllables=[];
  for(const n of notes){n.lyric='';n.lyricSyllableId=null;n.lyricSyllableIds=[]}
  for(const s of doc.syllables)s.attachedNoteIds=[];
  const anchorEntries=[...anchors.entries()].filter(([i,w])=>i>=0&&i<spoken.length&&Number.isFinite(w?.start)&&Number.isFinite(w?.end)).sort((a,b)=>a[0]-b[0]);
  const anchorMap=new Map(anchorEntries),anchorCenter=w=>w.start+(w.end-w.start)*.2,noteIndexes=new Map(notes.map((n,i)=>[n.id,i]));
  const anchorNoteIndexes=new Map();let lastAnchorNote=-1;
  for(const [lyricIndex,word] of anchorEntries){const noteIndex=word.noteId?noteIndexes.get(word.noteId):-1;if(Number.isInteger(noteIndex)&&noteIndex>lastAnchorNote){anchorNoteIndexes.set(lyricIndex,noteIndex);lastAnchorNote=noteIndex}}
  const noteTimes=notes.map(n=>n.startSample/sr),noteSteps=[];
  for(let i=1;i<noteTimes.length;i++){const dt=noteTimes[i]-noteTimes[i-1];if(dt>.025&&dt<4)noteSteps.push(dt)}
  const median=values=>{if(!values.length)return .35;const sorted=[...values].sort((a,b)=>a-b),mid=sorted.length>>1;return sorted.length%2?sorted[mid]:(sorted[mid-1]+sorted[mid])/2};
  const anchorSteps=[];for(let i=1;i<anchorEntries.length;i++){const [ia,a]=anchorEntries[i-1],[ib,b]=anchorEntries[i],dt=(anchorCenter(b)-anchorCenter(a))/(ib-ia);if(dt>.025&&dt<4)anchorSteps.push(dt)}
  const stepSeconds=median(anchorSteps.length?anchorSteps:noteSteps),targets=new Array(spoken.length);
  for(let i=0;i<spoken.length;i++){
    const direct=anchorMap.get(i);let target=direct?anchorCenter(direct):null;
    if(!Number.isFinite(target)&&anchorEntries.length){
      let before=null,after=null;for(const entry of anchorEntries){if(entry[0]<i)before=entry;if(entry[0]>i){after=entry;break}}
      if(before&&after){const t=(i-before[0])/(after[0]-before[0]);target=anchorCenter(before[1])+(anchorCenter(after[1])-anchorCenter(before[1]))*t}
      else if(after)target=anchorCenter(after[1])-(after[0]-i)*stepSeconds;
      else if(before)target=anchorCenter(before[1])+(i-before[0])*stepSeconds;
    }
    if(!Number.isFinite(target)&&noteTimes.length){const t=spoken.length>1?i/(spoken.length-1):0;target=noteTimes[0]+(noteTimes.at(-1)-noteTimes[0])*t}
    targets[i]=Number.isFinite(target)?Math.max(0,Math.min(scoreTimelineDuration(project)||Infinity,target)):null;
  }
  for(let i=0;i<spoken.length;i++){if(Number.isFinite(targets[i]))spoken[i].targetSample=Math.round(targets[i]*sr);else delete spoken[i].targetSample}
  // Keep the automatic flow conservative: one word ↔ one MIDI attack;
  // adjacent words may share one attack when the word count exceeds notes.
  // A multi-note melisma is a user edit, never an inferred shift of later words.
  const rows=spoken.length+1,cols=notes.length+1,INF=1e12,dp=Array.from({length:rows},()=>new Float64Array(cols).fill(INF)),back=Array.from({length:rows},()=>new Uint8Array(cols));
  const timingScale=Math.max(.08,stepSeconds),noteMatchCost=(lyricIndex,noteIndex)=>{
    const noteTime=noteTimes[noteIndex],distance=Number.isFinite(targets[lyricIndex])?Math.abs(targets[lyricIndex]-noteTime)/timingScale:8,anchor=anchorMap.get(lyricIndex),similarity=Number(anchor?.similarity||0),exact=anchorNoteIndexes.get(lyricIndex),positionCost=exact==null?0:Math.min(40,Math.abs(exact-noteIndex)*.45);
    if(anchor){const outside=noteTime<anchor.start?anchor.start-noteTime:noteTime>anchor.end?noteTime-anchor.end:0,tolerance=Math.max(.4,stepSeconds*.9)+(1-similarity)*.25;return outside/tolerance*2+Math.min(1.5,distance*.12)+positionCost*.08}
    return Math.min(8,distance)+positionCost*.08;
  };
  const relax=(wordCursor,noteCursor,nextWord,nextNote,cost,operation)=>{const candidate=dp[wordCursor][noteCursor]+cost;if(candidate<dp[nextWord][nextNote]){dp[nextWord][nextNote]=candidate;back[nextWord][nextNote]=operation}};
  dp[0][0]=0;
  for(let wordCursor=0;wordCursor<=spoken.length;wordCursor++)for(let noteCursor=0;noteCursor<=notes.length;noteCursor++){
    if(dp[wordCursor][noteCursor]>=INF)continue;
    if(wordCursor<spoken.length&&noteCursor<notes.length)relax(wordCursor,noteCursor,wordCursor+1,noteCursor+1,noteMatchCost(wordCursor,noteCursor),1);
    if(wordCursor+1<spoken.length&&noteCursor<notes.length){
      const gap=Number.isFinite(targets[wordCursor])&&Number.isFinite(targets[wordCursor+1])?Math.abs(targets[wordCursor+1]-targets[wordCursor])/timingScale:2,phrasePenalty=spoken[wordCursor].phraseId===spoken[wordCursor+1].phraseId?0:.45;
      relax(wordCursor,noteCursor,wordCursor+2,noteCursor+1,(noteMatchCost(wordCursor,noteCursor)+noteMatchCost(wordCursor+1,noteCursor))*.5+.85+Math.min(1.2,gap*.12)+phrasePenalty,2);
    }
  }
  let lyricToNotes=new Map();
  if(Number.isFinite(dp[spoken.length][notes.length])&&dp[spoken.length][notes.length]<INF){
    let lyricCursor=spoken.length,noteCursor=notes.length;
    while(lyricCursor||noteCursor){const operation=back[lyricCursor][noteCursor];if(operation===1){lyricToNotes.set(lyricCursor-1,[noteCursor-1]);lyricCursor--;noteCursor--}else if(operation===2){lyricToNotes.set(lyricCursor-2,[noteCursor-1]);lyricToNotes.set(lyricCursor-1,[noteCursor-1]);lyricCursor-=2;noteCursor--}else break}
  }else{
    // If the event/word ratio cannot fit supported frames, keep the best
    // timing alignment and leave unresolved items visible for review.
    const fallback=Array.from({length:rows},()=>new Float64Array(cols).fill(INF)),fallbackBack=Array.from({length:rows},()=>new Uint8Array(cols));fallback[0][0]=0;
    for(let j=1;j<cols;j++){fallback[0][j]=fallback[0][j-1]+1.25;fallbackBack[0][j]=3}
    for(let i=1;i<rows;i++){const anchor=anchorMap.get(i-1),similarity=Number(anchor?.similarity||0);fallback[i][0]=fallback[i-1][0]+(anchor?(similarity>=.8?5:2.5):1.5);fallbackBack[i][0]=2}
    for(let i=1;i<rows;i++)for(let j=1;j<cols;j++){
      const lyricIndex=i-1,noteIndex=j-1,anchor=anchorMap.get(lyricIndex),similarity=Number(anchor?.similarity||0),match=fallback[i-1][j-1]+noteMatchCost(lyricIndex,noteIndex),skipWord=fallback[i-1][j]+(anchor?(similarity>=.8?5:2.5):1.5),skipNote=fallback[i][j-1]+1.25,best=Math.min(match,skipWord,skipNote);
      fallback[i][j]=best;fallbackBack[i][j]=best===match?1:best===skipWord?2:3;
    }
    let i=spoken.length,j=notes.length;while(i||j){const operation=fallbackBack[i][j];if(operation===1){lyricToNotes.set(i-1,[j-1]);i--;j--}else if(operation===2)i--;else if(operation===3)j--;else break}
    const fallbackOwners=notes.map(()=>[]);
    for(const [wordIndex,indices] of lyricToNotes)for(const index of indices)fallbackOwners[index].push(wordIndex);
    for(let i=0;i<spoken.length;i++)if(!lyricToNotes.has(i)&&Number.isFinite(targets[i])){
      let lower=0,upper=notes.length-1;for(let k=i-1;k>=0;k--){const frame=lyricToNotes.get(k);if(frame?.length){lower=Math.max(...frame);break}}for(let k=i+1;k<spoken.length;k++){const frame=lyricToNotes.get(k);if(frame?.length){upper=Math.min(...frame);break}}
      const candidate=notes.map((note,index)=>({index,distance:Math.abs(noteTimes[index]-targets[i]),owners:fallbackOwners[index].length})).filter(x=>x.index>=lower&&x.index<=upper&&x.owners<2&&x.distance<=Math.max(.5,stepSeconds*1.55)).sort((a,b)=>a.distance+a.owners*.18-(b.distance+b.owners*.18))[0];
      if(candidate){lyricToNotes.set(i,[candidate.index]);fallbackOwners[candidate.index].push(i)}
    }
  }
  for(let i=0;i<spoken.length;i++){
    const syl=spoken[i],direct=anchorMap.get(i),indices=lyricToNotes.get(i)||[];let frame=indices.map(index=>notes[index]).filter(Boolean);
     // Keep MIDI events canonical: lyric syllabification can flag an item for
     // review, but must never split or rewrite a source MIDI note.
    if(frame.length){syl.attachedNoteIds=frame.map(note=>note.id);syl.source='USER';syl.needs_review=syl.needs_review||!direct||Number(direct.similarity||0)<.72||frame.length===1&&syl.singingParts?.length>1}
    else{project.unassignedSyllables.push(syl.text);syl.needs_review=true}
  }
  repairLyricCoverage(project,doc);project.notes.sort((a,b)=>a.startSample-b.startSample);
  if(project.unassignedSyllables.length)project.lyricWarnings.push(`${project.unassignedSyllables.length} supplied word(s) remain visible in the score placement lane; no source lyric was discarded.`);
  else if(anchorEntries.length&&anchorEntries.length<spoken.length)project.lyricWarnings.push(`${spoken.length-anchorEntries.length} supplied word(s) had no Whisper timing match; they were kept and aligned in written order between timed words.`);
  doc.alignmentVersion=11;
  syncCanonicalLyricsFromDoc(project,{normalizeDurations:allowNoteSplits});syncSectionTimeline(project,doc);
}
function exactLyricWordKey(text){return String(text||'').normalize('NFC').toLocaleLowerCase('vi').replace(/[^\p{L}\p{N}—-]+/gu,'')}
function matchExactLyricWords(current,previous){
  const n=current.length,m=previous.length,dp=Array.from({length:n+1},()=>new Uint16Array(m+1));
  for(let i=1;i<=n;i++)for(let j=1;j<=m;j++){const a=exactLyricWordKey(current[i-1].text),b=exactLyricWordKey(previous[j-1].text);dp[i][j]=a&&a===b?dp[i-1][j-1]+1:Math.max(dp[i-1][j],dp[i][j-1])}
  const pairs=[];let i=n,j=m;while(i&&j){const a=exactLyricWordKey(current[i-1].text),b=exactLyricWordKey(previous[j-1].text);if(a&&a===b&&dp[i][j]===dp[i-1][j-1]+1){pairs.push({lyricIndex:i-1,previousIndex:j-1});i--;j--}else if(dp[i-1][j]>dp[i][j-1])i--;else j--}return pairs.reverse()
}
function retainMatchedLyricIds(doc,previous){
  const next=doc.syllables.filter(word=>word.kind!=='PLACEHOLDER'),pairs=matchExactLyricWords(next,previous),remap=new Map();
  for(const pair of pairs){const fresh=next[pair.lyricIndex],old=previous[pair.previousIndex];if(!fresh||!old?.id)continue;const generatedId=fresh.id;remap.set(generatedId,old.id);fresh.id=old.id;for(const key of ['manualBreakBefore','repeatDurationGroupId','needs_review'])if(old[key]!==undefined)fresh[key]=old[key]}
  if(remap.size){for(const phrase of doc.phrases||[]){phrase.syllableIds=(phrase.syllableIds||[]).map(id=>remap.get(id)||id);for(const segment of phrase.segments||[])if(segment.syllableId)segment.syllableId=remap.get(segment.syllableId)||segment.syllableId;for(const marker of phrase.chordMarkers||[])if(marker.anchorSyllableId)marker.anchorSyllableId=remap.get(marker.anchorSyllableId)||marker.anchorSyllableId}}
  return pairs
}
function mapLyrics(commit=true,options={}){
  if(!state.project)return;const text=$('#lyricsInput').value;
  const apply=()=>{
    const p=state.project,previous=p.lyricsDocument?deepCopy(p.lyricsDocument):null,legacyWords=(p.syllables||[]).filter(s=>s&&s.text).map(s=>({...s,attachedNoteIds:[...(s.note_ids||[])],targetSample:Number.isFinite(Number(s.frame_start_sample))?Number(s.frame_start_sample):undefined})),oldSpoken=(legacyWords.length?legacyWords:lyricFlowWords(previous)).filter(s=>s.kind!=='PLACEHOLDER'),doc=parseLyrics(text),sameLyrics=p.lyricTimingAnchors?.signature===lyricsSignature(doc),matchedPairs=retainMatchedLyricIds(doc,oldSpoken);if(!options.preserveNotes)removeSyntheticLyricCoverageNotes(p,previous);let anchors=sameLyrics?new Map((p.lyricTimingAnchors?.items||[]).map(a=>[a.lyricIndex,{start:a.start,end:a.end,similarity:a.similarity}])):new Map(),anchorSource=sameLyrics?'whisper':'sequential';
    if(!anchors.size&&previous?.rawSource===text&&Number(previous?.alignmentVersion||0)>=5){const noteById=new Map(p.notes.map(n=>[n.id,n])),savedAnchors=new Map((p.lyricTimingAnchors?.items||[]).map(item=>[Number(item.lyricIndex),item])),sr=p.source.sampleRate||44100;for(const pair of matchedPairs){const old=oldSpoken[pair.previousIndex],anchor=savedAnchors.get(pair.previousIndex),note=(old.attachedNoteIds||old.note_ids||[]).map(id=>noteById.get(id)).find(Boolean);if(anchor&&Number.isFinite(Number(anchor.start))&&Number.isFinite(Number(anchor.end))){anchors.set(pair.lyricIndex,{start:Number(anchor.start),end:Number(anchor.end),similarity:1,noteId:note?.id});anchorSource='saved'}else if(note){anchors.set(pair.lyricIndex,{start:note.startSample/sr,end:note.endSample/sr,similarity:1,noteId:note.id});anchorSource='saved'}else if(Number.isFinite(Number(old.targetSample))){const start=Number(old.targetSample)/sr;anchors.set(pair.lyricIndex,{start,end:start+.12,similarity:1});anchorSource='saved'}}}
    p.refinedOutput=null;p.lyricsText=text;p.lyricsDocument=doc;alignLyricsToNotes(p,doc,anchors,{allowNoteSplits:!options.preserveNotes});
    if(anchors.size)p.lyricTimingAnchors={signature:lyricsSignature(doc),timeline:'score-relative',scoreOffsetSeconds:scoreAudioOffsetSamples(p)/(p.source.sampleRate||44100),items:[...anchors.entries()].map(([lyricIndex,value])=>({lyricIndex,start:value.start,end:value.end,similarity:value.similarity||1}))};
    p.lyricMethod=anchorSource==='whisper'?'user-supplied lyrics + preserved Whisper timing; transcript wording is never copied.':anchorSource==='saved'?'User-supplied lyrics remapped from saved word positions; transcript wording is never copied.':p.notes.length?'User-supplied lyrics mapped in written order to source note events; transcript wording is never copied.':'Lyrics preserved; waiting for melody note events before score alignment.';
  };
  if(commit)pushCommand('Parse + align lyrics',apply);else apply();
}
function renderSectionBarControls(){
  const p=state.project,doc=ensureLyricsDocument(),nav=$('#lyricsNav');if(!p||!doc||!nav)return;
  doc.sections.forEach((sec,i)=>{
    const head=nav.querySelector(`[data-lyrics-section-id="${CSS.escape(sec.id)}"]`);if(!head||head.querySelector('.section-bar-count'))return;
    const select=document.createElement('select');select.className='section-bar-count';select.title='Section length in bars';select.setAttribute('aria-label',`${sec.name} bars`);
    for(const count of [1,4,8]){const option=document.createElement('option');option.value=String(count);option.textContent=`${count} bar${count===1?'':'s'}`;select.appendChild(option)}
    select.value=String([1,4,8].includes(+sec.barCount)?sec.barCount:8);select.style.cssText='margin-left:8px;padding:2px 4px;font-size:10px;border:1px solid var(--line);border-radius:6px;background:var(--panel);color:var(--ink)';
    select.addEventListener('click',e=>e.stopPropagation());select.addEventListener('change',e=>{e.stopPropagation();pushCommand('Set section length',()=>{sec.barCount=+select.value;sec.barCountSource='input';syncSectionTimeline(p,doc)})});head.appendChild(select);
  });
  if(!$('#lyricsStats .section-plan-count')){const count=document.createElement('span');count.className='section-plan-count';count.style.marginLeft='6px';$('#lyricsStats').append(' · ',count)}
  const planned=doc.sections.reduce((n,s)=>n+(+s.barCount||8),0),audioBars=buildMeasures(p).length,sr=p.source.sampleRate||44100,pickups=doc.sections.filter(s=>(s.pickupSamples||0)>sr*.1).length,overlaps=doc.sections.filter(s=>s.overlapsPrevious).length;$('#lyricsStats .section-plan-count').textContent=`${planned} section bars · ${audioBars} audio bars · ${pickups} early lyric entries${overlaps?` · ${overlaps} section overlaps`:''}`;
}
function renderLyricsNav(){
  const nav=$('#lyricsNav'),stats=$('#lyricsStats');if(!nav||!stats)return;
  const doc=ensureLyricsDocument();nav.replaceChildren();
  if(!doc||(!doc.syllables.length&&!doc.cues.length)){stats.textContent='No lyrics parsed.';updateLyricsInputStatus();return}
   const spoken=doc.syllables.filter(s=>s.kind!=='PLACEHOLDER'),linked=spoken.filter(s=>s.attachedNoteIds?.length).length,unplaced=spoken.filter(s=>!s.attachedNoteIds?.length),phrasesById=new Map(doc.phrases.map(item=>[item.id,item])),cuesById=new Map(doc.cues.map(item=>[item.id,item])),navPlayingNote=!audio.paused?state.project.notes.find(note=>isActive(note)):null;
  stats.textContent=`${doc.sections.length} sections · ${doc.phrases.length} phrases · ${spoken.length} words · ${linked} on score · ${unplaced.length} to place`;
  if(state.editorMode==='edit'){
    const wrap=document.createElement('div');wrap.className='lyrics-section lyrics-flow-card';
    const head=document.createElement('div');head.className='lyrics-flow-head';head.textContent=`Lyrics flow · ${spoken.length} words`;wrap.appendChild(head);
    for(const sec of doc.sections){
      const group=document.createElement('div');group.className='lyrics-flow-section-group';
      const marker=document.createElement('div');marker.className='lyrics-flow-section';marker.dataset.lyricsSectionId=sec.id;marker.title=sec.directive||sec.name;
      const label=document.createElement('span');label.textContent=sec.name;marker.appendChild(label);group.appendChild(marker);
      for(const pid of sec.phraseIds||[]){
       const phrase=phrasesById.get(pid);if(!phrase)continue;
        const phraseLine=document.createElement('div');phraseLine.className='lyrics-flow-line';phraseLine.dataset.phraseId=phrase.id;phraseLine.setAttribute('role','group');phraseLine.setAttribute('aria-label',phrase.raw.trim());
        for(const id of phrase.syllableIds||[]){
          const syl=getSyllable(id);if(!syl||syl.kind==='PLACEHOLDER')continue;
          if(syl.manualBreakBefore){const br=document.createElement('span');br.className='lyrics-flow-break';br.textContent='BREAK';br.title='A manual one-note alignment break';phraseLine.appendChild(br)}
           const linkedNotes=(syl.attachedNoteIds||[]).map(id=>getNote(id)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample),first=linkedNotes[0],playing=navPlayingNote;
          const chip=document.createElement('span');chip.className='lyrics-flow-chip'+(syl.attachedNoteIds?.length?'':' unplaced')+(syl.id===state.selectedLyricId?' selected':'');chip.dataset.syllableId=syl.id;
          const word=document.createElement('button');word.type='button';word.className='lyric-edit-chip'+(syl.id===state.selectedLyricId?' selected':'')+(playing&&syl.attachedNoteIds?.includes(playing.id)?' playing':'');word.dataset.syllableId=syl.id;word.textContent=syl.text;word.title='Click to select and edit · drag to move the word';word.setAttribute('aria-label',`Edit lyric word ${syl.text}`);
          word.onclick=event=>{if(Date.now()<(state._ignoreLyricChipClickUntil||0))return;selectLyricWord(syl,word,event)};
          word.onmousedown=event=>{event.stopPropagation();if(first)startDragLyric(first,event,syl);else startDragUnassignedLyric(syl,event)};
          const clear=document.createElement('button');clear.type='button';clear.className='lyric-chip-clear';clear.textContent='×';clear.title='Clear lyric selection';clear.setAttribute('aria-label',`Clear selection for ${syl.text}`);
          clear.onmousedown=event=>{event.preventDefault();event.stopPropagation()};clear.onclick=event=>{event.preventDefault();event.stopPropagation();clearLyricSelection(syl.id)};
          chip.append(word,clear);phraseLine.appendChild(chip);
        }
        if(phraseLine.childElementCount)group.appendChild(phraseLine);
      }
       for(const cid of sec.cueIds||[]){const cue=cuesById.get(cid);if(cue){const cueLine=document.createElement('div');cueLine.className='lyrics-flow-cue';cueLine.textContent=`[${cue.text}]`;group.appendChild(cueLine)}}
      wrap.appendChild(group);
    }
    nav.appendChild(wrap);
    updateLyricsInputStatus();return;
  }
  for(const sec of doc.sections){
    const wrap=document.createElement('div');wrap.className='lyrics-section';const head=document.createElement('div');head.dataset.lyricsSectionId=sec.id;head.textContent=sec.name+(sec.directive?' · '+sec.directive:'');wrap.appendChild(head);
    for(const pid of sec.phraseIds){
       const phrase=phrasesById.get(pid);if(!phrase)continue;
      const syllables=phrase.syllableIds.map(getSyllable).filter(Boolean),attached=syllables.filter(s=>s.attachedNoteIds?.length).length;
      {
        const row=document.createElement('div');row.className='lyric-phrase '+(attached===syllables.length&&syllables.length?'aligned':attached?'partial':'unassigned');
        const mark=document.createElement('span');mark.className='mark';mark.textContent=attached===syllables.length&&syllables.length?'✓':attached?'◐':'○';
        const text=document.createElement('span');text.textContent=phrase.raw.trim();row.append(mark,text);
        row.onclick=()=>{const first=syllables.flatMap(s=>s.attachedNoteIds||[]).map(id=>getNote(id)).find(Boolean);if(first){state.selectedId=first.id;audio.currentTime=audioTimeAtScoreSample(first.startSample,state.project);renderAll()}};
        wrap.appendChild(row);
      }
    }
     for(const cid of sec.cueIds){const cue=cuesById.get(cid);if(cue){const el=document.createElement('div');el.className='lyric-cue';el.textContent='['+cue.text+']';wrap.appendChild(el)}}
    nav.appendChild(wrap);
  }
  if(unplaced.length){
    const wrap=document.createElement('div');wrap.className='lyrics-section';const head=document.createElement('div');head.textContent=`Words not on a note · ${unplaced.length}`;wrap.appendChild(head);
    const hint=document.createElement('div');hint.className='lyric-cue';hint.textContent='Các từ này vẫn hiện dưới khuông nhạc. Kéo một từ lên note để gắn; nội dung lyrics gốc được giữ nguyên.';wrap.appendChild(hint);
    const chips=document.createElement('div');chips.className='lyric-unplaced';
    for(const syl of unplaced){const chip=document.createElement('button');chip.type='button';chip.className='lyric-chip empty';chip.textContent=syl.text;chip.title='Gắn từ này vào một note chưa có lời';chip.onclick=()=>{
       const available=state.project.notes.filter(n=>lyricSyllablesForNote(n).length<2),empty=available.filter(n=>!lyricSyllablesForNote(n).length),targetSample=Number(syl.targetSample)||0,nearest=list=>[...list].sort((a,b)=>Math.abs(a.startSample-targetSample)-Math.abs(b.startSample-targetSample))[0],selected=state.selectedId?getNote():null,note=selected&&available.includes(selected)?selected:nearest(empty.length?empty:available);const targetWords=note?lyricSyllablesForNote(note):[];
       if(!note){toast('Không còn note phù hợp. Hãy thêm note trên khuông trước; từ này vẫn được giữ trong lyrics.');return}
       pushCommand('Place unaligned lyric',()=>{syl.attachedNoteIds=[note.id];syl.source='USER_EDIT';syl.needs_review=false;syncCanonicalLyricsFromDoc();syncSectionTimeline(state.project,doc)});
       if(targetWords.length)toast(`Đã ghép “${syl.text}” cùng note với “${targetWords[0].text}”`);
    };chips.appendChild(chip)}
    wrap.appendChild(chips);nav.appendChild(wrap);
  }
  updateLyricsInputStatus();
}
function updateLyricsInputStatus(){
  const status=$('#lyricsInputStatus');if(!status)return;const doc=state.project?.lyricsDocument,raw=$('#lyricsInput')?.value??doc?.rawSource??state.project?.lyricsText??'';
  if(state.project&&String(raw)!==String(state.project.lyricsText??doc?.rawSource??'')){status.textContent='Raw lyrics are saved as a session input. Parse + Align to refine them into the score; the current score stays on its last refined wording.';return}
  if(!raw.trim()){const scoreWords=doc?.syllables?.filter(s=>s.kind!=='PLACEHOLDER').length||0;status.textContent=scoreWords?`${scoreWords} words are in the score, but the source lyrics text is empty.`:'No lyrics yet. Paste the canonical lyrics here; Whisper only helps place their timing.';return}
  const project=state.project,words=doc?.syllables?.filter(s=>s.kind!=='PLACEHOLDER').length||0,unplaced=doc?.syllables?.filter(s=>s.kind!=='PLACEHOLDER'&&!s.attachedNoteIds?.length).length||0;
  const timing=project?.lyricTimingAnchors,whisperCount=timing?.signature===lyricsSignature(doc)?(timing.items||[]).length:0;
  const timingLabel=whisperCount?`Whisper timings matched ${whisperCount} words.`:project?.notes?.length?'Words follow the MIDI note timeline.':'No note timing is available yet.';
  const whisperDraft=project?.lyricsOrigin==='WHISPER_CANDIDATE';
  const wordLabel=whisperDraft?'Whisper candidate words':'supplied words';
  const wordingLabel=whisperDraft?'Wording is a Whisper draft; review it against the audio.':'Wording stays from the pasted lyrics.';
  status.textContent=words?`${words} ${wordLabel} · ${project?.notes?.length||0} note attacks · ${unplaced} shown in the placement lane. ${timingLabel} ${wordingLabel}`:'Lyrics changed · Parse + Align to put the supplied words on the score.';
}

function bpm(){return +(state.project?.analysis.manualBpm||state.project?.analysis.detectedBpm||120)}
function hasBpmInput(p=state.project){return !!p&&(Number(p.analysis?.manualBpm)>0||Number(p.analysis?.bpmConfidence)>0||p.analysis?.pitchEngine==='MIDI-direct'||(p.project?.tempoMap||[]).length>0)}
function bpmDisplay(p=state.project){return hasBpmInput(p)?`${bpm().toFixed(1)} BPM`:'BPM not entered'}
function renderTempoMap(){const p=state.project;if(!p)return;const list=$('#tempoMapList');const tm=p.project?.tempoMap||[];list.innerHTML='';if(!tm.length){list.innerHTML=`<div class="small">${hasBpmInput(p)?'No tempo changes. Using the entered BPM.':'No tempo changes. Enter BPM to set the score grid.'}</div>`;return}for(const [i,t] of tm.entries()){const row=document.createElement('div');row.style.display='flex';row.style.gap='6px';row.style.alignItems='center';row.style.padding='4px 8px';row.style.border='1px solid var(--line)';row.style.borderRadius='6px';row.style.marginBottom='4px';row.style.background='var(--panel)';const sIn=document.createElement('input');sIn.type='number';sIn.value=t.startSample;sIn.style.width='70px';sIn.style.fontSize='10px';const bIn=document.createElement('input');bIn.type='number';bIn.value=t.bpm;bIn.step='.1';bIn.style.width='60px';bIn.style.fontSize='10px';const del=document.createElement('button');del.textContent='✕';del.style.fontSize='10px';del.style.padding='1px 6px';del.onclick=()=>pushCommand('Delete tempo change',()=>{state.project.project.tempoMap.splice(i,1);renderTempoMap();renderScore()});sIn.onchange=()=>pushCommand('Edit tempo start',()=>{t.startSample=Math.max(0,+sIn.value||0);state.project.project.tempoMap.sort((a,b)=>a.startSample-b.startSample);renderTempoMap();renderScore()});bIn.onchange=()=>pushCommand('Edit tempo BPM',()=>{t.bpm=Math.max(20,Math.min(400,+bIn.value||120));renderTempoMap();renderScore()});row.append(sIn,bIn,del);list.appendChild(row)}}

function chordFlow(project=state.project){return[...scoreChords(project)].filter(isUserChordEvent).sort((a,b)=>(Number(a.startSample)||0)-(Number(b.startSample)||0)||(Number(a.flowOrder)||0)-(Number(b.flowOrder)||0))}
function chordEventEndSample(chord,project=state.project){const flow=chordFlow(project),index=flow.findIndex(item=>item.id===chord?.id),next=index>=0?flow[index+1]:null,audioEnd=Math.round((project?.source?.duration||0)*(project?.source?.sampleRate||44100));return Math.max(Number(chord?.startSample)||0,Math.min(audioEnd||Number.MAX_SAFE_INTEGER,next?.startSample??audioEnd))}
function orderedScoreNotes(project=state.project){return[...(project?.notes||[])].sort((a,b)=>(Number(a.startSample)||0)-(Number(b.startSample)||0)||(Number(a.order)||0)-(Number(b.order)||0))}
function nearestScoreNoteIndex(notes,sample){if(!notes.length)return-1;let bestIndex=0,bestDistance=Infinity;for(let index=0;index<notes.length;index++){const distance=Math.abs((Number(notes[index].startSample)||0)-(Number(sample)||0));if(distance<bestDistance){bestDistance=distance;bestIndex=index}}return bestIndex}
function nearestChordNote(project,sample,measureIndex=-1,allowGlobal=true){const notes=orderedScoreNotes(project),measures=buildMeasures(project),local=measureIndex>=0?notes.filter(note=>measureIndexAtSample(note.startSample,measures)===measureIndex):[],pool=measureIndex>=0&&!local.length&&!allowGlobal?[]:(local.length?local:notes);return pool.reduce((best,note)=>!best||Math.abs(note.startSample-sample)<Math.abs(best.startSample-sample)?note:best,null)}
function moveChordFlowToNote(chord,targetNote,project=state.project){
  if(!chord||!targetNote)return false;const flow=chordFlow(project),index=flow.findIndex(item=>item.id===chord.id),notes=orderedScoreNotes(project);if(index<0||!notes.length)return false;
  const noteIndices=new Map(notes.map((note,i)=>[note.id,i])),positions=flow.map(item=>noteIndices.get(item.anchorNoteId)??nearestScoreNoteIndex(notes,item.startSample)),base=positions[index],target=noteIndices.get(targetNote.id);if(base==null||base<0||target==null)return false;
  const previous=flow[index-1],last=positions.at(-1),minDelta=previous?positions[index-1]-base:-base,maxDelta=notes.length-1-last,delta=Math.max(minDelta,Math.min(maxDelta,target-base));
  for(let i=index;i<flow.length;i++){const note=notes[Math.max(0,Math.min(notes.length-1,positions[i]+delta))],item=flow[i];item.anchorNoteId=note.id;item.startSample=note.startSample;item.manualPosition=true;item.authoritative=true;item.authority='USER_EDIT';item.flowOrder=i}
  return true;
}
function moveChordFlowToSample(chord,targetSample,project=state.project){
  if(!chord)return false;const flow=chordFlow(project),index=flow.findIndex(item=>item.id===chord.id);if(index<0)return false;
  const sr=project?.source?.sampleRate||44100,audioEnd=Math.round((project?.source?.duration||0)*sr),current=Number(chord.startSample)||0,last=Number(flow.at(-1)?.startSample)||current,previous=flow[index-1],requested=Math.max(0,Math.round(Number(targetSample)||0)),minDelta=previous?Math.max(0,Number(previous.startSample)+1-current):-current,maxDelta=audioEnd?audioEnd-last:Number.MAX_SAFE_INTEGER-last,delta=Math.max(minDelta,Math.min(maxDelta,requested-current));
  if(!delta)return false;for(let i=index;i<flow.length;i++){const item=flow[i];item.startSample=Math.max(0,(Number(item.startSample)||0)+delta);item.anchorNoteId=null;item.manualPosition=true;item.authoritative=true;item.authority='USER_EDIT';item.flowOrder=i}
  return true;
}
function chordAnchorNote(chord,project=state.project){return project?.notes?.find(note=>note.id===chord?.anchorNoteId)||nearestChordNote(project,Number(chord?.startSample)||0)}
function chordBarBeat(sample,project=state.project,measures=buildMeasures(project)){const index=measureIndexAtSample(Number(sample)||0,measures),measure=measures[index];if(!measure)return{bar:1,beat:1,measureIndex:-1};return{bar:index+1,beat:1+beatsSinceMeasureStart(project,measure,Math.max(measure.startSample,Math.min(measure.endSample-1,Number(sample)||0))),measureIndex:index}}
function chordSampleAtBarBeat(bar,beat,project=state.project,measures=buildMeasures(project)){const index=Math.max(0,Math.min(measures.length-1,Math.round(Number(bar)-1))),measure=measures[index];if(!measure)return 0;const beats=beatsPerMeasure(project?.analysis?.meter||project?.project?.meter||'4/4'),sr=project.source.sampleRate||44100;let remaining=Math.max(0,Math.min(beats-1e-5,(Number(beat)||1)-1)),cursor=measure.startSample,guard=0;while(cursor<measure.endSample&&remaining>1e-8&&guard++<32){const bpmNow=bpmAtSample(project,cursor),tempo=(project.project?.tempoMap||[]).slice().sort((a,b)=>a.startSample-b.startSample),next=tempo.find(item=>item.startSample>cursor&&item.startSample<measure.endSample),segmentEnd=next?.startSample??measure.endSample,beatSamples=sr*60/bpmNow,available=Math.max(0,segmentEnd-cursor)/beatSamples;if(remaining<=available){cursor+=remaining*beatSamples;remaining=0;break}remaining-=available;cursor=segmentEnd}return Math.max(measure.startSample,Math.min(measure.endSample-1,Math.round(cursor)))}
function syncChordAnchorSamples(project=state.project){for(const chord of project?.project?.chords||[]){if(!chord.anchorNoteId)continue;const note=project.notes?.find(item=>item.id===chord.anchorNoteId);if(note&&(chord.source==='LYRICS_INLINE'||chord.manualPosition))chord.startSample=note.startSample}}
function chordAnchorLabel(chord,project=state.project){const note=chordAnchorNote(chord,project);if(!note)return'—';const words=lyricForNote(note),pitch=pitchSpelling(Number(note.midi)||60),name=`${pitch.letter}${pitch.accidental}${pitch.octave}`;return`${words||'note'} · ${name}`}
function chordDurationBeats(chord,next,project=state.project){const endSample=next?.startSample??Math.round(scoreTimelineDuration(project)*(project.source.sampleRate||44100));if(!(endSample>chord.startSample))return null;const sr=project.source.sampleRate||44100,map=(project.project?.tempoMap||[]).slice().sort((a,b)=>a.startSample-b.startSample);let cursor=Number(chord.startSample)||0,total=0;while(cursor<endSample){const bpmNow=bpmAtSample(project,cursor),tempo=map.find(item=>item.startSample>cursor&&item.startSample<endSample),end=tempo?.startSample??endSample;total+=(end-cursor)/sr/(60/bpmNow);cursor=end}return total}
function openChordEditor(chord,x,y){
  const p=state.project;if(!p||!chord)return;const measures=buildMeasures(p),notes=orderedScoreNotes(p),actualIndex=notes.findIndex(note=>note.id===chord.anchorNoteId),displayIndex=actualIndex>=0?actualIndex:nearestScoreNoteIndex(notes,chord.startSample),position=chordBarBeat(chord.startSample,p,measures),initialSample=Number(chord.startSample)||0;
  openInlineEditor(x,y,{title:'Chord flow event',fields:[{label:'Chord symbol',key:'symbol',value:chord.symbol},{label:'Bar',key:'bar',type:'number',min:'1',step:'1',value:String(position.bar)},{label:'Beat',key:'beat',type:'number',min:'1',step:'0.1',value:position.beat.toFixed(1)},{label:`Linked note # · ${chordAnchorLabel(chord,p)}`,key:'noteIndex',type:'number',min:'1',step:'1',value:String(Math.max(0,displayIndex)+1)}],hint:'The supplied chord is a trusted harmonic reference. Moving it shifts the following chord flow; bar/beat can place it between MIDI attacks.',onApply:v=>pushCommand('Edit chord flow event',()=>{
    const symbol=(v.symbol||'').trim();if(symbol)chord.symbol=symbol;const wantedNoteIndex=Number(v.noteIndex)-1,wantedSample=chordSampleAtBarBeat(v.bar,v.beat,p,measures),noteChanged=Number.isInteger(wantedNoteIndex)&&wantedNoteIndex>=0&&wantedNoteIndex<notes.length&&wantedNoteIndex!==displayIndex,positionChanged=Math.abs(wantedSample-initialSample)>Math.max(1,(p.source.sampleRate||44100)*.015);
    if(noteChanged)moveChordFlowToNote(chord,notes[wantedNoteIndex],p);else if(positionChanged){const barIndex=measureIndexAtSample(wantedSample,measures),target=nearestChordNote(p,wantedSample,barIndex,false);if(target)moveChordFlowToNote(chord,target,p);else moveChordFlowToSample(chord,wantedSample,p)}
    chord.source=chord.source==='LYRICS_INLINE'?'LYRICS_INLINE':'USER_EDIT';chord.authoritative=true;chord.authority='USER_EDIT';if(chord.source==='LYRICS_INLINE'){const phrase=p.lyricsDocument?.phrases?.find(item=>item.order===Number(chord.lyricPhraseOrder))||p.lyricsDocument?.phrases?.find(item=>item.id===chord.lyricPhraseId),marker=phrase?.chordMarkers?.[chord.lyricMarkerIndex];if(marker&&symbol)marker.symbol=symbol;if(phrase){phrase.raw=phraseRawFromSegments(phrase,p.lyricsDocument);updateLyricsSourcePhrase(p.lyricsDocument,phrase)}}p.project.chords=normalizeChordFlow(p.project.chords);if(chord.source==='LYRICS_INLINE')syncInlineLyricChords(p)
  }),onDelete:()=>pushCommand('Delete chord flow event',()=>{if(chord.source==='LYRICS_INLINE'){const phrase=p.lyricsDocument?.phrases?.find(item=>item.order===Number(chord.lyricPhraseOrder))||p.lyricsDocument?.phrases?.find(item=>item.id===chord.lyricPhraseId);if(phrase){phrase.chordMarkers?.splice(chord.lyricMarkerIndex,1);phrase.raw=phraseRawFromSegments(phrase,p.lyricsDocument);updateLyricsSourcePhrase(p.lyricsDocument,phrase)}}p.project.chords=p.project.chords.filter(item=>item.id!==chord.id);if(chord.source==='LYRICS_INLINE')syncInlineLyricChords(p)})});
}
function renderChords(){
  const p=state.project;if(!p)return;const list=$('#chordsList'),chords=chordFlow(p),measures=buildMeasures(p);list.innerHTML='';
  if(!chords.length){list.innerHTML='<div class="small">No supplied or edited chord events.</div>';return}
  const header=document.createElement('div');header.style.cssText='display:grid;grid-template-columns:22px minmax(45px,.65fr) minmax(80px,1fr) minmax(72px,1fr);gap:4px;padding:3px 6px;color:var(--muted);font-size:9px';header.innerHTML='<span>#</span><span>Chord</span><span>Bar · beat / span</span><span>Anchored note</span>';list.appendChild(header);
  for(const [index,c]of chords.entries()){
    const next=chords[index+1],pos=chordBarBeat(c.startSample,p,measures),endSample=chordEventEndSample(c,p),end=endSample>c.startSample?chordBarBeat(endSample,p,measures):null,duration=chordDurationBeats(c,next,p),row=document.createElement('div');
    row.style.cssText='display:grid;grid-template-columns:22px minmax(45px,.65fr) minmax(80px,1fr) minmax(72px,1fr);gap:4px;align-items:center;padding:5px 6px;border:1px solid var(--line);border-radius:6px;margin:0 0 4px;background:var(--panel);cursor:grab;touch-action:none;user-select:none';row.title='Drag onto a note to move this and following chords · click to seek · double-click to edit';
    const order=document.createElement('span');order.textContent=String(index+1);order.style.color='var(--muted)';
    const symbol=document.createElement('button');symbol.type='button';symbol.className='btn';symbol.textContent=c.symbol;symbol.style.cssText='min-width:0;justify-content:flex-start;font-weight:700;padding:3px 5px';
    const time=document.createElement('span');time.style.cssText='min-width:0;display:flex;flex-direction:column;line-height:1.25;color:var(--muted)';const point=document.createElement('span');point.textContent=`${pos.bar} · ${pos.beat.toFixed(1)}`;const span=document.createElement('small');span.textContent=duration==null?'to end':`${duration.toFixed(1)} beats → ${end?`${end.bar}.${end.beat.toFixed(1)}`:'end'}`;span.style.cssText='font-size:8px;opacity:.8';time.append(point,span);
    const anchor=document.createElement('span');anchor.textContent=chordAnchorLabel(c,p);anchor.style.cssText='overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text)';row.append(order,symbol,time,anchor);
    const edit=ev=>{ev.stopPropagation();if(Date.now()<(state._ignoreChordFlowClickUntil||0)){ev.preventDefault();return}openChordEditor(c,ev.clientX,ev.clientY)};symbol.ondblclick=edit;row.ondblclick=edit;row.onmousedown=ev=>startDragChordListItem(c,row,ev);row.onclick=()=>{if(Date.now()<(state._ignoreChordFlowClickUntil||0))return;const note=chordAnchorNote(c,p);audio.currentTime=audioTimeAtScoreSample(note?.startSample??c.startSample,p);if(note)state.selectedId=note.id;syncScoreToTime(audio.currentTime,{force:true,scroll:true});renderScore();updatePlayhead()};
    row.setAttribute('aria-label',`${index+1}. ${c.symbol}, bar ${pos.bar}, beat ${pos.beat.toFixed(1)}, ${duration==null?'to end':`${duration.toFixed(1)} beats until next change`}, ${chordAnchorLabel(c,p)}`);list.appendChild(row);
  }
}

function renderStructure(){const p=state.project;if(!p)return;const list=$('#structureList');const secs=p.project?.structure_sections||[];list.innerHTML='';if(!secs.length){list.innerHTML='<div class="small">No structure detected.</div>';return}for(const s of secs){const row=document.createElement('div');row.style.display='flex';row.style.gap='6px';row.style.alignItems='center';row.style.padding='4px 8px';row.style.border='1px solid var(--line)';row.style.borderRadius='6px';row.style.marginBottom='4px';row.style.background='var(--panel)';const name=document.createElement('span');name.textContent=s.section;s.style.fontWeight='700';name.style.minWidth='44px';const t=document.createElement('span');t.textContent=(s.startSample/(p.source.sampleRate||44100)).toFixed(2)+'s';t.style.color='var(--muted)';t.style.fontSize='9px';row.append(name,t);list.appendChild(row)}}
function syncInputFields(){const p=state.project;if(!p)return;const bpmValue=p.analysis.manualBpm??((p.analysis.pitchEngine==='MIDI-direct'||(p.analysis.bpmConfidence||0)>0)?p.analysis.detectedBpm:null);$('#bpmInput').value=bpmValue==null?'':(+bpmValue).toFixed(1);$('#meterInput').value=p.analysis.meter||p.project.meter||'4/4';$('#keyInput').value=p.project.key||p.analysis.key||''}
const AUDIO_FLOW_GUTTER=86;
function audioFlowDuration(p=state.project){return Math.max(.1,Number(p?.source?.duration)||Number(state.audioBuffer?.duration)||Number(audio.duration)||0)}
function audioFlowContentWidth(p=state.project){const maxZoom=Math.max(.5,(32700-AUDIO_FLOW_GUTTER)/audioFlowDuration(p));state.audioFlowZoom=Math.min(maxZoom,Math.max(.5,Number(state.audioFlowZoom)||48));return Math.min(32700,Math.max(900,AUDIO_FLOW_GUTTER+audioFlowDuration(p)*state.audioFlowZoom))}
function audioFlowXForSample(sample,p=state.project){return AUDIO_FLOW_GUTTER+audioTimeAtScoreSample(sample,p)*(state.audioFlowZoom||48)}
function updateAudioFlowSelection(){const p=state.project,selected=state.selectedId;document.querySelectorAll('.audio-flow-chip[data-flow-note-id],.audio-roll-note').forEach(el=>el.classList.toggle('selected',el.dataset.flowNoteId===selected));document.querySelectorAll('.audio-flow-chip[data-flow-word-id]').forEach(el=>el.classList.toggle('selected',el.dataset.flowWordId===state.selectedLyricId));const note=selected?noteById(selected,p):null,label=$('#audioSelectedNote');if(label)label.textContent=note?`${noteName(note.midi)} · ${audioTimeAtScoreSample(note.startSample,p).toFixed(2)}s`:'Select a note';const overrides=p?.project?.notationOverrides?.durationByNoteId||{},value=selected?(overrides[selected]||'auto'):'auto';document.querySelectorAll('[data-note-kind]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.noteKind===value)));const tieButton=document.querySelector('[data-note-kind="tie"]');if(tieButton)tieButton.setAttribute('aria-pressed',String((p?.project?.notationOverrides?.tiePairs||[]).some(pair=>pair.fromNoteId===selected)))}
function renderAudioFlow(){
 const p=state.project;if(!$('#audioFlowPage'))return;const width=audioFlowContentWidth(p),duration=audioFlowDuration(p),zoom=state.audioFlowZoom||48;
  document.querySelectorAll('#audioFlowPage .audio-flow-lane-content,#audioFlowPage .audio-roll-content').forEach(el=>{el.style.width=`${width}px`;el.style.setProperty('--beat-px',`${zoom}px`)});$('#audioZoomLabel').textContent=`${zoom.toFixed(1)} px/s`;
 if(!p){$('#audioFlowMeta').textContent='Open a session to edit its audio-anchored note and lyric flows';$('#audioFlowStatus').textContent='No project loaded';return}
  const notes=[...(p.notes||[])].sort((a,b)=>a.startSample-b.startSample),words=lyricFlowWords(p.lyricsDocument),measures=buildMeasures(p),barHost=$('#audioBarEvents'),noteHost=$('#audioNoteEvents'),wordHost=$('#audioWordEvents'),roll=$('#audioRollContent'),pitchHost=$('#audioPitchLabels'),rollHost=$('#audioRollNotes');state._audioFlowSortedNotes=notes;state._audioFlowNoteChips=new Map();state._audioFlowPlayheads=[...page.querySelectorAll('[data-audio-playhead]')];state._audioFlowActiveChip?.classList.remove('playing');state._audioFlowActiveChip=null;state._audioFlowActiveNoteId=null;
 $('#audioFlowMeta').textContent=`${notes.length} MIDI notes · ${words.length} supplied words · ${duration.toFixed(1)}s source audio`;for(const host of [barHost,noteHost,wordHost,rollHost,pitchHost])host?.replaceChildren();barHost.style.width=noteHost.style.width=wordHost.style.width=`${width}px`;
 measures.forEach((bar,index)=>{const time=audioTimeAtScoreSample(bar.startSample,p);if(time>duration+.1)return;const mark=document.createElement('div');mark.className='audio-bar-mark'+(index%4===0?' major':'');mark.style.left=`${AUDIO_FLOW_GUTTER+time*zoom}px`;const number=document.createElement('span');number.textContent=String(index+1);mark.appendChild(number);barHost.appendChild(mark)});
 const noteChip=(note,host)=>{const chip=document.createElement('button');chip.type='button';chip.className='audio-flow-chip';chip.dataset.flowNoteId=note.id;chip.style.left=`${audioFlowXForSample(note.startSample,p)}px`;chip.style.width=`${Math.max(32,Math.min(124,(note.endSample-note.startSample)/(p.source.sampleRate||44100)*zoom))}px`;chip.textContent=noteName(note.midi);chip.title=`${noteName(note.midi)} · ${audioTimeAtScoreSample(note.startSample,p).toFixed(3)}s`;chip.addEventListener('click',()=>{if(state._audioFlowIgnoreClick)return;state.selectedId=note.id;state.selectedLyricId=null;updateAudioFlowSelection();renderScore();updatePianoKeyboard()});chip.addEventListener('pointerdown',event=>startAudioFlowDrag(event,note,'note'));host.appendChild(chip)};
 notes.forEach(note=>noteChip(note,noteHost));state._audioFlowNoteChips=new Map([...noteHost.querySelectorAll('[data-flow-note-id]')].map(chip=>[chip.dataset.flowNoteId,chip]));
 const wordRows=words.map((word,index)=>{const linked=(word.attachedNoteIds||[]).map(id=>noteById(id,p)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample);return{word,index,linked,sample:linked[0]?.startSample??(Number(word.targetSample)||0)}});
 wordRows.forEach(({word,index,linked,sample})=>{const chip=document.createElement('button');chip.type='button';chip.className='audio-flow-chip word-chip'+(!linked.length?' unplaced':'');chip.dataset.flowWordId=word.id;chip.style.left=`${AUDIO_FLOW_GUTTER+audioTimeAtScoreSample(sample,p)*zoom}px`;chip.style.width=`${Math.max(36,Math.min(140,String(word.text||'').length*6.4+18))}px`;chip.textContent=word.text||'…';chip.title=`Word ${index+1}/${words.length} · ${linked.length?linked.map(n=>noteName(n.midi)).join(' → '):'unlinked'}`;chip.addEventListener('click',event=>{if(state._audioFlowIgnoreClick){state._audioFlowIgnoreClick=false;return}state.selectedLyricId=word.id;state.selectedId=null;updateAudioFlowSelection();updateLyricSelectionVisuals(word.id);renderScore();openLyricWordPopup(word,event.clientX,event.clientY)});chip.addEventListener('pointerdown',event=>startAudioFlowDrag(event,word,'word'));wordHost.appendChild(chip)});
 const minMidi=36,maxMidi=96,rowHeight=18;roll.style.height=`${(maxMidi-minMidi+1)*rowHeight}px`;rollHost.style.height=roll.style.height;
 for(let midi=maxMidi;midi>=minMidi;midi--){const label=document.createElement('div');label.className='audio-pitch-label'+(midi%12===0?' c-note':'');label.style.top=`${(maxMidi-midi)*rowHeight}px`;label.textContent=midi%12===0?noteName(midi):'';pitchHost.appendChild(label)}
 notes.forEach(note=>{const rect=document.createElement('div');rect.className='audio-roll-note';rect.dataset.flowNoteId=note.id;rect.style.left=`${audioFlowXForSample(note.startSample,p)}px`;rect.style.top=`${(maxMidi-note.midi)*rowHeight+2}px`;rect.style.width=`${Math.max(6,(note.endSample-note.startSample)/(p.source.sampleRate||44100)*zoom)}px`;rect.title=`${noteName(note.midi)} · ${audioTimeAtScoreSample(note.startSample,p).toFixed(3)}s`;rect.addEventListener('click',()=>{if(state._audioFlowIgnoreClick)return;state.selectedId=note.id;state.selectedLyricId=null;updateAudioFlowSelection();renderScore();updatePianoKeyboard()});rect.addEventListener('pointerdown',event=>startAudioFlowDrag(event,note,'roll'));const handle=document.createElement('span');handle.className='audio-roll-resize';handle.title='Resize duration';handle.addEventListener('pointerdown',event=>{event.stopPropagation();startAudioFlowDrag(event,note,'resize')});rect.appendChild(handle);rollHost.appendChild(rect)});
 const canvas=$('#audioFlowWave'),canvasWidth=Math.max(1,Math.round((width-AUDIO_FLOW_GUTTER)*devicePixelRatio)),canvasHeight=Math.round(142*devicePixelRatio);canvas.style.width=`${Math.max(1,width-AUDIO_FLOW_GUTTER)}px`;if(canvas.width!==canvasWidth)canvas.width=canvasWidth;if(canvas.height!==canvasHeight)canvas.height=canvasHeight;drawAudioFlowWave(canvas,duration,zoom);if(!state._audioRollInitialized){roll.scrollTop=Math.max(0,(maxMidi-60)*rowHeight-90);state._audioRollInitialized=true}updateAudioFlowSelection();updateAudioFlowPlayhead(audio.currentTime||0)
}
function drawAudioFlowWave(canvas,duration,zoom){const buffer=state.audioBuffer,ctx=canvas.getContext('2d');if(!ctx)return;const dpr=devicePixelRatio||1,w=canvas.width,h=canvas.height,key=`${buffer?.length||0}:${duration}:${zoom}:${w}:${h}`;if(state._audioFlowWaveKey===key)return;state._audioFlowWaveKey=key;ctx.clearRect(0,0,w,h);ctx.fillStyle='#080f1b';ctx.fillRect(0,0,w,h);ctx.strokeStyle='#263b53';ctx.lineWidth=dpr;ctx.beginPath();ctx.moveTo(0,h/2);ctx.lineTo(w,h/2);ctx.stroke();if(!buffer){ctx.fillStyle='#71869f';ctx.font=`${10*dpr}px sans-serif`;ctx.fillText('Load source audio to see its waveform',12*dpr,24*dpr);return}const data=buffer.getChannelData(0),step=Math.max(1,Math.floor(data.length/Math.max(1,w)));ctx.strokeStyle='#23b8cd';ctx.globalAlpha=.84;ctx.lineWidth=Math.max(1,dpr);ctx.beginPath();for(let x=0;x<w;x++){const start=x*step,end=Math.min(data.length,start+step);let peak=0;for(let i=start;i<end;i++)peak=Math.max(peak,Math.abs(data[i]));const y=peak*(h*.43);ctx.moveTo(x,h/2-y);ctx.lineTo(x,h/2+y)}ctx.stroke();ctx.globalAlpha=1}
function updateAudioFlowPlayhead(time){const x=AUDIO_FLOW_GUTTER+Math.max(0,Number(time)||0)*(state.audioFlowZoom||48);for(const marker of state._audioFlowPlayheads||[])marker.style.left=`${x}px`;const p=state.project,sample=p?scoreSampleAtAudioTime(time,p):0;let lo=0,hi=(state._audioFlowSortedNotes||[]).length-1,active=null;while(lo<=hi){const mid=(lo+hi)>>1,note=state._audioFlowSortedNotes[mid];if(sample<note.startSample)hi=mid-1;else if(sample>=note.endSample)lo=mid+1;else{active=note;break}}if(active?.id===state._audioFlowActiveNoteId)return;if(state._audioFlowActiveChip)state._audioFlowActiveChip.classList.remove('playing');state._audioFlowActiveNoteId=active?.id||null;state._audioFlowActiveChip=active?state._audioFlowNoteChips?.get(active.id)||null:null;state._audioFlowActiveChip?.classList.add('playing')}
function startAudioFlowDrag(event,item,kind){if(event.button!==0)return;event.preventDefault();event.stopPropagation();const element=kind==='resize'?event.currentTarget.parentElement:event.currentTarget,container=kind==='roll'||kind==='resize'?$('#audioRollScroll'):element.closest('.audio-flow-lane-scroll'),content=kind==='roll'||kind==='resize'?$('#audioRollContent'):element.closest('.audio-flow-lane-content');if(!state.project||!container||!content)return;if(item?.id&&state.project.notes?.some(note=>note.id===item.id)){state.selectedId=item.id;state.selectedLyricId=null;updateAudioFlowSelection()}state._audioFlowDrag={item,kind,element,container,content,x:event.clientX,y:event.clientY,left:parseFloat(element.style.left)||0,top:parseFloat(element.style.top)||0,width:parseFloat(element.style.width)||6,startSample:item.startSample,endSample:item.endSample,midi:item.midi,didMove:false};element.classList.add('dragging');window.addEventListener('pointermove',moveAudioFlowDrag);window.addEventListener('pointerup',endAudioFlowDrag,{once:true})}
function moveAudioFlowDrag(event){const d=state._audioFlowDrag;if(!d)return;const dx=event.clientX-d.x,dy=event.clientY-d.y;if(Math.hypot(dx,dy)>4)d.didMove=true;if(!d.didMove)return;if(d.kind==='resize')d.element.style.width=`${Math.max(6,d.width+dx)}px`;else{d.element.style.left=`${Math.max(AUDIO_FLOW_GUTTER,d.left+dx)}px`;if(d.kind==='roll')d.element.style.top=`${Math.max(0,Math.min((96-36)*18,d.top+dy))}px`}}
function endAudioFlowDrag(event){const d=state._audioFlowDrag;if(!d)return;state._audioFlowDrag=null;window.removeEventListener('pointermove',moveAudioFlowDrag);d.element.classList.remove('dragging');if(!d.didMove)return;state._audioFlowIgnoreClick=true;setTimeout(()=>state._audioFlowIgnoreClick=false,0);const p=state.project,sr=p?.source?.sampleRate||44100,item=d.item,dx=event.clientX-d.x,dy=event.clientY-d.y;
 if(d.kind==='word'){const target=document.elementFromPoint(event.clientX,event.clientY),other=target?.closest?.('[data-flow-word-id]'),noteTarget=target?.closest?.('[data-flow-note-id]');if(other&&other.dataset.flowWordId!==item.id){const word=getSyllable(other.dataset.flowWordId);if(word)swapLyricWordFrames(item,word)}else{let targetNote=noteTarget?noteById(noteTarget.dataset.flowNoteId,p):null;if(!targetNote){const rect=d.content.getBoundingClientRect(),time=Math.max(0,(event.clientX-rect.left-AUDIO_FLOW_GUTTER)/(state.audioFlowZoom||48)),sample=scoreSampleAtAudioTime(time,p);targetNote=[...(p.notes||[])].sort((a,b)=>Math.abs(a.startSample-sample)-Math.abs(b.startSample-sample))[0]}if(targetNote)shiftLyricPhraseToNote(item,targetNote)}renderAudioFlow();return}
 const max=Math.round(audioFlowDuration(p)*sr),duration=d.endSample-d.startSample,delta=Math.round(dx/(state.audioFlowZoom||48)*sr),start=d.kind==='resize'?d.startSample:Math.max(0,Math.min(max-duration,d.startSample+delta)),end=d.kind==='resize'?Math.max(start+Math.round(.04*sr),Math.min(max,d.endSample+delta)):start+duration,midi=d.kind==='roll'?Math.max(0,Math.min(127,d.midi-Math.round(dy/18))):d.midi;
 pushCommand(d.kind==='resize'?'Resize MIDI note':'Move MIDI note in audio view',()=>{item.startSample=start;item.endSample=end;item.midi=midi;item.source='USER_EDIT'});state.selectedId=item.id;updateAudioFlowSelection()}
function setWorkspaceView(view){state.mainView=view==='transcription'?'transcription':'notation';document.body.dataset.mainView=state.mainView;$('#mainTabNotation').setAttribute('aria-selected',String(state.mainView==='notation'));$('#mainTabTranscription').setAttribute('aria-selected',String(state.mainView==='transcription'));$('#mainViewMeta').textContent=state.mainView==='notation'?'Audio-anchored · shared project':'Engraved score · shared project';if(state.mainView==='notation')renderAudioFlow();else{renderScore();requestAnimationFrame(renderPageFoot)}}
function setAudioFlowZoom(next){const scroll=$('[data-flow-scroll="ruler"]'),center=scroll?Math.max(0,(scroll.scrollLeft+scroll.clientWidth/2-AUDIO_FLOW_GUTTER)/(state.audioFlowZoom||48)):0;state.audioFlowZoom=Math.max(.5,Math.min(96,Number(next)||48));renderAudioFlow();requestAnimationFrame(()=>syncAudioFlowScroll(scroll,Math.max(0,AUDIO_FLOW_GUTTER+center*state.audioFlowZoom-(scroll?.clientWidth||0)/2)))}
function syncAudioFlowScroll(source,left=source?.scrollLeft||0){if(!source)return;state._audioFlowSyncing=true;document.querySelectorAll('#audioFlowPage [data-flow-scroll]').forEach(el=>{if(el!==source)el.scrollLeft=left});state._audioFlowSyncing=false}
function bindAudioFlowUI(){if(state._audioFlowBound)return;state._audioFlowBound=true;$('#mainTabNotation').addEventListener('click',()=>setWorkspaceView('notation'));$('#mainTabTranscription').addEventListener('click',()=>setWorkspaceView('transcription'));document.querySelectorAll('#audioFlowPage [data-flow-scroll]').forEach(el=>el.addEventListener('scroll',()=>{if(!state._audioFlowSyncing)syncAudioFlowScroll(el)},{passive:true}));$('#audioZoomOut').onclick=()=>setAudioFlowZoom((state.audioFlowZoom||48)/1.25);$('#audioZoomIn').onclick=()=>setAudioFlowZoom((state.audioFlowZoom||48)*1.25);$('#audioZoomFit').onclick=()=>{const scroll=$('[data-flow-scroll="ruler"]'),fit=((scroll?.clientWidth||900)-AUDIO_FLOW_GUTTER)/audioFlowDuration();state.audioFlowZoom=Math.max(.5,Math.min(96,fit));document.querySelectorAll('#audioFlowPage [data-flow-scroll]').forEach(el=>el.scrollLeft=0);renderAudioFlow()};$('#audioRollScroll').addEventListener('scroll',event=>{state.audioRollScrollTop=event.currentTarget.scrollTop},{passive:true});$('#audioFlowWave').addEventListener('click',event=>{if(state._audioFlowIgnoreClick)return;const canvas=event.currentTarget,scroll=canvas.closest('.audio-flow-lane-scroll'),rect=scroll.getBoundingClientRect(),time=Math.max(0,(event.clientX-rect.left+scroll.scrollLeft-AUDIO_FLOW_GUTTER)/(state.audioFlowZoom||48));audio.currentTime=Math.min(audioFlowDuration(),time);updatePlayhead();updateAudioFlowPlayhead(audio.currentTime)});document.querySelectorAll('[data-note-kind]').forEach(button=>button.addEventListener('click',()=>applyAudioNoteKind(button.dataset.noteKind)));window.addEventListener('resize',()=>{if(state.mainView==='notation')renderAudioFlow()},{passive:true})}
function applyAudioNoteKind(kind){const note=getNote();if(!note)return toast('Select a MIDI note first');if(kind==='tie'){const notes=[...(state.project.notes||[])].sort((a,b)=>a.startSample-b.startSample),index=notes.findIndex(item=>item.id===note.id),next=notes[index+1],sr=state.project.source.sampleRate||44100;if(!next||next.midi!==note.midi||next.startSample-note.endSample>sr*.08||next.startSample<note.endSample-sr*.08)return toast('Tie requires the next note to have the same pitch and an attack gap under 80 ms.');pushCommand('Set explicit note tie',()=>{const overrides=state.project.project.notationOverrides||(state.project.project.notationOverrides={}),pairs=overrides.tiePairs||(overrides.tiePairs=[]),at=pairs.findIndex(pair=>pair.fromNoteId===note.id);if(at>=0)pairs.splice(at,1);else pairs.push({fromNoteId:note.id,toNoteId:next.id})});return}pushCommand('Set notation note duration',()=>{const overrides=state.project.project.notationOverrides||(state.project.project.notationOverrides={}),styles=overrides.durationByNoteId||(overrides.durationByNoteId={});if(kind==='auto')delete styles[note.id];else styles[note.id]=kind})}
bindAudioFlowUI();
function renderAll(){renderMeta();syncInputFields();syncChordAnchorSamples();renderTempoMap();renderChords();renderStructure();renderScore();renderLyricsNav();renderSectionBarControls();renderV54Meta();renderPageFoot();updatePianoKeyboard();renderCrossModalButtonState();renderAudioFlow();$('#undoBtn').disabled=!state.history.length;$('#redoBtn').disabled=!state.future.length}
function renderMeta(){const p=state.project;if(!p)return;const s=p.source,proj=p.project||{};$('#songTitle').textContent=p.lyricsDocument?.title||proj.title||s.name.replace(/\.[^.]+$/,'');$('#scoreMeta').textContent='';$('#bpmConfidence').textContent=p.analysis.pitchEngine==='MIDI-direct'?'from MIDI':`${Math.round((p.analysis.bpmConfidence||0)*100)}% confidence`;$('#bpmInput').value=(p.analysis.manualBpm||p.analysis.detectedBpm||120).toFixed(1);$('#meterInput').value=p.analysis.meter||'4/4';$('#keyInput').value=proj.key||p.analysis.key||'';$('#expectedBarCountInput').value=Number.isInteger(Number(proj.expectedBarCount))?String(proj.expectedBarCount):'';if(!p.lyricsDocument&&p.lyricsText)p.lyricsDocument=parseLyrics(p.lyricsText);$('#lyricsInput').value=state.rawLyricsDraft??p.lyricsDocument?.rawSource??p.lyricsText??$('#lyricsInput').value;$('#empty').style.display='none';$('#scoreSvg').style.display='block';$('#seek').max=s.duration||1;
 const displayTitle=p.lyricsDocument?.title||proj.title||s.name.replace(/\.[^.]+$/,'');
 const pt=$('#playerTrackName'),pm=$('#playerTrackMeta'),dt=$('#durationText');
 if(pt)pt.textContent=displayTitle;if(pm)pm.textContent='';if(dt)dt.textContent=fmtTime(s.duration||0);const td=$('#topDocName');if(td)td.textContent=state.activeSession?.name||state.activeSession?.id||'Session';const sid=$('#sessionIdLabel');if(sid)sid.textContent=state.activeSession?.id?`#${state.activeSession.id}`:'';const sp=$('#sessionFolderLabel');if(sp)sp.textContent=state.activeSession?`sessions/${state.activeSession.id}`:'Session folder'}
function scoreTimelineDuration(p=state.project){const canonical=refinedOutputIsCurrent(p)?Number(p?.refinedOutput?.timeline?.durationSeconds):NaN;return Math.max(0,Number.isFinite(canonical)?canonical:Number(p?.source?.scoreDurationSeconds??p?.source?.duration)||0)}
function scoreAudioOffsetSamples(p=state.project){return Math.max(0,Math.round(Number(p?.scoreAudioOffsetSamples)||0))}
function scoreSampleAtAudioTime(time,p=state.project){return Math.max(0,Math.round(Math.max(0,Number(time)||0)*(p?.source?.sampleRate||44100)-scoreAudioOffsetSamples(p)))}
function audioTimeAtScoreSample(sample,p=state.project){return Math.max(0,(Math.max(0,Number(sample)||0)+scoreAudioOffsetSamples(p))/(p?.source?.sampleRate||44100))}
function beatsPerMeasure(meter){const m=String(meter||'4/4').match(/^(\d+)\s*\/\s*(\d+)$/);if(!m)return 4;const numerator=Math.max(1,+m[1]),denominator=Math.max(1,+m[2]);return numerator*4/denominator}
 function buildMeasures(p){if(!p)return[];const sr=p.source.sampleRate||44100,duration=scoreTimelineDuration(p),meter=p.analysis?.meter||'4/4',tempoMap=p.project?.tempoMap||[],signature=[p.revision||0,sr,duration,meter,p.analysis?.manualBpm||0,p.analysis?.detectedBpm||0,tempoMap.map(t=>`${t.startSample}:${t.bpm}`).join(',')].join('|'),cached=state._measureCache;if(cached?.project===p&&cached.signature===signature)return cached.measures;if(!hasBpmInput(p)){state._measureCache={project:p,signature,measures:[]};return[]}const totalSamples=Math.round(sr*duration),beatsInBar=beatsPerMeasure(meter);if(!totalSamples){state._measureCache={project:p,signature,measures:[]};return[]}const raw=tempoMap.map(t=>({startSample:Math.max(0,Math.round(+t.startSample||0)),bpm:Math.max(20,Math.min(400,+t.bpm||120))})).sort((a,b)=>a.startSample-b.startSample);const tm=[];for(const t of raw){if(tm.length&&tm[tm.length-1].startSample===t.startSample)tm[tm.length-1]=t;else tm.push(t)}const manualBpm=+p.analysis.manualBpm||0;if(!tm.length||tm[0].startSample>0)tm.unshift({startSample:0,bpm:Math.max(20,Math.min(400,manualBpm||+p.analysis.detectedBpm||120))});else if(manualBpm>0)tm[0].bpm=Math.max(20,Math.min(400,manualBpm));const measures=[];let sample=0,tempoIndex=0,guard=0;while(sample<totalSamples&&guard++<100000){while(tempoIndex+1<tm.length&&tm[tempoIndex+1].startSample<=sample)tempoIndex++;const start=sample;let remaining=beatsInBar,barBpm=tm[tempoIndex].bpm;while(remaining>1e-8&&sample<totalSamples){while(tempoIndex+1<tm.length&&tm[tempoIndex+1].startSample<=sample+1e-6)tempoIndex++;const bpmNow=tm[tempoIndex].bpm,nextTempo=tempoIndex+1<tm.length?tm[tempoIndex+1].startSample:Infinity,beatSamples=sr*60/bpmNow,availableSamples=Math.min(totalSamples-sample,nextTempo-sample);if(availableSamples<=1e-6){if(tempoIndex+1<tm.length){tempoIndex++;continue}break}const consumedBeats=Math.min(remaining,availableSamples/beatSamples);sample=Math.min(totalSamples,sample+consumedBeats*beatSamples);remaining-=consumedBeats;if(consumedBeats<=1e-10)break}let end=Math.min(totalSamples,Math.max(start+1,Math.round(sample)));sample=end;measures.push({startSample:start,endSample:end,startTime:start/sr,endTime:end/sr,bpm:barBpm,partial:end===totalSamples&&remaining>1e-8})}state._measureCache={project:p,signature,measures};return measures}
const buildMeasuresFromBrowser=buildMeasures;
buildMeasures=function(p){const refined=p?.refinedOutput,canonicalBars=refined?.timeline?.bars;if(refined?.schema==='scorelocal.refined-output/v1'&&Number(refined.sourceProjectRevision||0)===Number(p?.revision||0)&&Array.isArray(canonicalBars))return canonicalBars;return buildMeasuresFromBrowser(p)};
function measureIndexAtSample(sample,measures){if(!measures.length)return-1;let lo=0,hi=measures.length-1;while(lo<=hi){const mid=(lo+hi)>>1,m=measures[mid];if(sample<m.startSample)hi=mid-1;else if(sample>=m.endSample)lo=mid+1;else return mid}return Math.max(0,Math.min(measures.length-1,lo===measures.length?lo-1:lo))}
function scoreTempoSegments(project=state.project){
  if(!project)return[];const sr=Number(project.source?.sampleRate)||44100,meter=project.analysis?.meter||'4/4',raw=(project.project?.tempoMap||[]).map((point,index)=>({sample:Math.max(0,Math.round(Number(point.startSample)||0)),bpm:Math.max(20,Math.min(400,Number(point.bpm)||120)),index})).sort((a,b)=>a.sample-b.sample||a.index-b.index),bySample=new Map();for(const point of raw)bySample.set(point.sample,point.bpm);
  const manual=Number(project.analysis?.manualBpm)||0,fallback=manual||Number(project.analysis?.detectedBpm)||120;if(!bySample.has(0))bySample.set(0,fallback);else if(manual>0)bySample.set(0,manual);
  const points=[...bySample.entries()].sort((a,b)=>a[0]-b[0]);if(!points.length)return[];const segments=[];let previousSample=0,previousBpm=points[0][1],beat=0;segments.push({startSample:0,startBeat:0,bpm:previousBpm});
  for(const [sample,bpm] of points){if(sample===0){previousBpm=bpm;segments[0].bpm=bpm;continue}beat+=(sample-previousSample)*previousBpm/(sr*60);segments.push({startSample:sample,startBeat:beat,bpm});previousSample=sample;previousBpm=bpm}
  return segments;
}
function scoreBeatAtSample(sample,project=state.project,segments=scoreTempoSegments(project)){
  if(!segments.length)return 0;const value=Math.max(0,Number(sample)||0);let lo=0,hi=segments.length-1;while(lo<hi){const mid=(lo+hi+1)>>1;if(segments[mid].startSample<=value)lo=mid;else hi=mid-1}const point=segments[lo],sr=Number(project?.source?.sampleRate)||44100;return point.startBeat+(value-point.startSample)*point.bpm/(sr*60);
}
function scoreSampleAtBeat(beat,project=state.project,segments=scoreTempoSegments(project)){
  if(!segments.length)return 0;const value=Math.max(0,Number(beat)||0);let lo=0,hi=segments.length-1;while(lo<hi){const mid=(lo+hi+1)>>1;if(segments[mid].startBeat<=value+1e-9)lo=mid;else hi=mid-1}const point=segments[lo],sr=Number(project?.source?.sampleRate)||44100;return Math.max(0,Math.round(point.startSample+(value-point.startBeat)*sr*60/point.bpm));
}
function stableBarGridToken(value){let hash=2166136261;for(let i=0;i<value.length;i++)hash=Math.imul(hash^value.charCodeAt(i),16777619);return(hash>>>0).toString(36)}
function buildBarGrid(project=state.project){
  if(!project)return{gridId:'',version:1,bars:[],observedBars:0,expectedBars:null};const measures=buildMeasures(project),cached=state._barGridCache;if(cached?.project===project&&cached.measures===measures)return cached.grid;
  const sr=Number(project.source?.sampleRate)||44100,offset=scoreAudioOffsetSamples(project),meter=project.analysis?.meter||project.project?.meter||'4/4',tempoMap=project.project?.tempoMap||[],segments=scoreTempoSegments(project),sourceId=String(project.id||state.activeSession?.id||project.source?.sha256||'score'),gridSignature=[sr,Math.round(scoreTimelineDuration(project)*sr),meter,Number(project.analysis?.manualBpm)||0,Number(project.analysis?.detectedBpm)||0,tempoMap.map(item=>`${Math.round(Number(item.startSample)||0)}:${Number(item.bpm)||0}`).join(',')].join('|'),gridId=`${sourceId}:grid:${stableBarGridToken(gridSignature)}`,notes=[...(project.notes||[])],noteById=new Map(notes.map(note=>[note.id,note])),syllables=[...(project.lyricsDocument?.syllables||[])].filter(word=>word.kind!=='PLACEHOLDER'),chords=[...(project.project?.chords||[])],bars=measures.map((measure,index)=>{
    const startBeat=scoreBeatAtSample(measure.startSample,project,segments),endBeat=scoreBeatAtSample(measure.endSample,project,segments),noteIds=notes.filter(note=>Number(note.startSample)<measure.endSample&&Number(note.endSample)>measure.startSample).map(note=>note.id),noteIdSet=new Set(noteIds),lyricWordIds=syllables.filter(word=>{const target=word.targetSample==null?NaN:Number(word.targetSample);if(Number.isFinite(target))return target>=measure.startSample&&target<measure.endSample;return(word.attachedNoteIds||[]).some(id=>noteIdSet.has(id))}).map(word=>word.id),chordIds=chords.filter(chord=>{const anchor=noteById.get(chord.anchorNoteId),sample=anchor?Number(anchor.startSample):Number(chord.startSample);return Number.isFinite(sample)&&sample>=measure.startSample&&sample<measure.endSample}).map(chord=>chord.id);
    return{...measure,id:`${gridId}:bar:${index+1}`,number:index+1,index,startBeat,endBeat,meter,boundarySource:tempoMap.length?'tempo-map + project meter':'project tempo + project meter',audioStartSample:measure.startSample+offset,audioEndSample:measure.endSample+offset,audioStartTime:(measure.startSample+offset)/sr,audioEndTime:(measure.endSample+offset)/sr,noteIds,lyricWordIds,chordIds};
  });
  const expectedValue=project.project?.expectedBarCount??project.project?.arrangementBarCount??project.lyricsDocument?.expectedBarCount,expectedBars=Number.isFinite(Number(expectedValue))&&Number(expectedValue)>0?Math.round(Number(expectedValue)):null,grid={gridId,version:1,boundarySource:tempoMap.length?'tempo-map + project meter':'project tempo + project meter',meter,observedBars:bars.length,expectedBars,scoreDurationSeconds:scoreTimelineDuration(project),audioOffsetSamples:offset,bars};state._barGridCache={project,measures,grid};return grid;
}
const buildBarGridFromBrowser=buildBarGrid;
buildBarGrid=function(project=state.project){const refined=project?.refinedOutput,canonicalGrid=refined?.timeline?.barGrid;if(refined?.schema==='scorelocal.refined-output/v1'&&Number(refined.sourceProjectRevision||0)===Number(project?.revision||0)&&canonicalGrid?.bars)return canonicalGrid;return buildBarGridFromBrowser(project)};
function scoreTimeMapMatches(cache,measures,w,left,right,mPerSystem){return !!cache&&cache.project===state.project&&cache.revision===(state.project?.revision||0)&&cache.measureCount===measures.length&&cache.w===w&&cache.left===left&&cache.right===right&&cache.mPerSystem===mPerSystem&&cache.systemRangesSignature===scoreSystemRangesSignature()&&cache.duration===scoreTimelineDuration(state.project)&&cache.key===(state.project?.project?.key||state.project?.analysis?.key||'C')&&cache.meter===(state.project?.analysis?.meter||'4/4')}
function sampleToX(sr,sample,measures,w,left,right,mPerSystem=4){
  if(!measures.length)return left;const mi=measureIndexAtSample(sample,measures),measure=measures[mi],per=Math.max(1,mPerSystem);
  let cache=state._scoreTimeWarp;if(!scoreTimeMapMatches(cache,measures,w,left,right,mPerSystem)){cache=buildScoreTimeWarp(state.project,measures,w,left,right,mPerSystem);state._scoreTimeWarp=cache}
  const map=cache.byMeasure.get(mi);if(map){const s=Math.max(measure.startSample,Math.min(measure.endSample,sample));let lo=0,hi=map.anchors.length-1;while(lo<hi-1){const mid=(lo+hi)>>1;if(map.anchors[mid].sample<=s)lo=mid;else hi=mid}const a=map.anchors[lo],b=map.anchors[Math.min(lo+1,map.anchors.length-1)],t=b.sample===a.sample?0:(s-a.sample)/(b.sample-a.sample);return a.x+(b.x-a.x)*Math.max(0,Math.min(1,t))}
  const ranges=scoreSystemRanges(measures.length),sys=scoreSystemForMeasure(mi,ranges),range=scoreSystemRange(sys,ranges),local=mi-range.start,slot=cache.systems?.get(sys)?.slots?.[local],span=Math.max(1,measure.endSample-measure.startSample),progress=Math.max(0,Math.min(1,(sample-measure.startSample)/span));return slot?slot.left+progress*slot.width:left
}
const lyricMeasureCanvas=document.createElement('canvas'),lyricMeasureContext=lyricMeasureCanvas.getContext('2d'),lyricWidthCache=new Map();let lyricMeasureSvg=null,lyricMeasureNode=null;
function lyricLabelWidth(text){
  const s=String(text||'').trim();if(!s)return 14;
  const fontFamily=scoreFontStack(readScoreFontSettings().lyrics),fontSize=scoreNum('--score-lyric-size',13),cacheKey=`${fontFamily}|${fontSize}|${s}`;
  if(lyricWidthCache.has(cacheKey))return lyricWidthCache.get(cacheKey);
  let measured=[...s].length*6.5;
  try{if(!lyricMeasureSvg){lyricMeasureSvg=document.createElementNS(NS,'svg');lyricMeasureSvg.setAttribute('aria-hidden','true');lyricMeasureSvg.style.cssText='position:fixed;left:-10000px;top:0;width:1000px;height:32px;overflow:visible;pointer-events:none;opacity:0';lyricMeasureNode=document.createElementNS(NS,'text');lyricMeasureNode.setAttribute('text-anchor','middle');lyricMeasureNode.setAttribute('class','lyric');lyricMeasureSvg.appendChild(lyricMeasureNode);document.body.appendChild(lyricMeasureSvg)}lyricMeasureNode.setAttribute('font-family',fontFamily);lyricMeasureNode.setAttribute('font-size',`${fontSize}px`);lyricMeasureNode.textContent=s;measured=lyricMeasureNode.getBBox().width||measured}
  catch{try{if(lyricMeasureContext){lyricMeasureContext.font=`${fontSize}px ${fontFamily}`;measured=lyricMeasureContext.measureText(s).width}}catch{}}
  const width=Math.max(20,Math.ceil(measured+12));lyricWidthCache.set(cacheKey,width);return width;
}
function lyricMarkerEntries(project){const noteById=new Map((project?.notes||[]).map(note=>[note.id,note])),labelsByNote=new Map(),unplaced=[];const add=(note,text)=>{const value=String(text||'').trim();if(!note||!value)return;if(!labelsByNote.has(note.id))labelsByNote.set(note.id,[]);labelsByNote.get(note.id).push(value)};for(const syl of project?.lyricsDocument?.syllables||[]){if(syl.repeatDurationGroupId&&syl.repeatDurationGroupId!==syl.id)continue;const frame=(syl.attachedNoteIds||[]).map(id=>noteById.get(id)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample),parts=Array.isArray(syl.singingParts)?syl.singingParts:[],text=lyricDisplayText(syl,project);if(frame.length){if(parts.length>1&&frame.length>1){frame.forEach((note,index)=>{const part=parts[Math.min(index,parts.length-1)];add(note,index<parts.length-1?part+'-':part)})}else add(frame[0],text)}else if(syl.targetSample!=null&&Number.isFinite(Number(syl.targetSample)))unplaced.push({sample:refinedDisplaySampleForWord(syl,project),text})}const placed=[];for(const note of project?.notes||[]){let text=(labelsByNote.get(note.id)||[]).join(' ');if(!text&&note.lyric&&!note.lyricSyllableId&&!(note.lyricSyllableIds||[]).length)text=String(note.lyric);if(text.trim())placed.push({sample:refinedDisplaySampleForNote(note,project),text})}return{placed,unplaced}}
function keySignatureInfo(project=state.project){
  const raw=String(project?.project?.key||project?.analysis?.key||'C').trim(),match=raw.match(/^([A-Ga-g][#b]?)(.*)$/),root=match?match[1][0].toUpperCase()+match[1].slice(1):'C',tail=match?.[2]||'',minor=/m|minor/i.test(tail),key=root+(minor?'m':'');
  const aliases={'G#':'Ab','D#':'Eb','A#':'Bb','E#':'F','B#':'C',Fb:'E','A#m':'Bbm','E#m':'Fm','B#m':'Cm','Fbm':'Em','Dbm':'C#m','Gbm':'F#m'},normalizedKey=aliases[key]||key;
  const fifths={C:0,G:1,D:2,A:3,E:4,B:5,'F#':6,'C#':7,F:-1,Bb:-2,Eb:-3,Ab:-4,Db:-5,Gb:-6,Cb:-7,Am:0,Em:1,Bm:2,'F#m':3,'C#m':4,'G#m':5,'D#m':6,Dm:-1,Gm:-2,Cm:-3,Fm:-4,Bbm:-5,Ebm:-6,Abm:-7};
  const count=Number.isFinite(fifths[normalizedKey])?fifths[normalizedKey]:0,sharpOrder=['F','C','G','D','A','E','B'],flatOrder=['B','E','A','D','G','C','F'],order=count>0?sharpOrder:flatOrder,accidental=count>0?'#':'b',byLetter={};
  for(let i=0;i<Math.abs(count);i++)byLetter[order[i]]=accidental;
  const naturalPcs={C:0,D:2,E:4,F:5,G:7,A:9,B:11},alteredPcs=new Set(Object.entries(byLetter).map(([letter,acc])=>(naturalPcs[letter]+(acc==='#'?1:11))%12));
  return{raw,key,count,accidental,byLetter,alteredPcs,flatMode:count<0};
}
function staffPrefixWidth(project=state.project,systemIndex=0){return ScoreLayoutEngine.headerLayout({left:0,keyCount:keySignatureInfo(project).count,firstSystem:systemIndex===0}).prefix}
function pitchSpelling(midi,keyInfo=keySignatureInfo()){
  const pc=(midi%12+12)%12,octave=Math.floor(midi/12)-1;
  const sharp=[['C',''],['C','#'],['D',''],['D','#'],['E',''],['F',''],['F','#'],['G',''],['G','#'],['A',''],['A','#'],['B','']];
  const flat=[['C',''],['D','b'],['D',''],['E','b'],['E',''],['F',''],['G','b'],['G',''],['A','b'],['A',''],['B','b'],['B','']];
  const [letter,accidental]=(keyInfo.flatMode?flat:sharp)[pc];return{letter,accidental,octave,pc};
}
function drawStaffHeader(svg,project,top,systemIndex,left,keyInfo){
  const baseY=top+24,header=ScoreLayoutEngine.headerLayout({left,keyCount:keyInfo.count,firstSystem:systemIndex===0}),clef=document.createElementNS(NS,'text');clef.dataset.scoreSystem=String(systemIndex);clef.setAttribute('x',header.clefX);clef.setAttribute('y',top+43);clef.setAttribute('class','music-symbol clef-symbol');clef.setAttribute('text-anchor','start');clef.setAttribute('aria-label','Treble clef');clef.textContent=scoreMusicGlyph(0xE050);svg.appendChild(clef);
  const sharpOrder=['F','C','G','D','A','E','B'],flatOrder=['B','E','A','D','G','C','F'],sharpOctave={F:5,C:5,G:5,D:5,A:4,E:5,B:4},flatOctave={B:4,E:5,A:4,D:5,G:4,C:5,F:4},order=keyInfo.count>0?sharpOrder:flatOrder,octaves=keyInfo.count>0?sharpOctave:flatOctave,glyph=scoreMusicGlyph(keyInfo.count>0?0xE262:0xE260);
  for(let i=0;i<Math.abs(keyInfo.count);i++){const mark=document.createElementNS(NS,'text'),y=staffYForPitch(order[i],octaves[order[i]],baseY);mark.dataset.scoreSystem=String(systemIndex);mark.setAttribute('x',header.keyStart+i*header.keyStep);mark.setAttribute('y',y);mark.setAttribute('dominant-baseline','central');mark.setAttribute('text-anchor','middle');mark.setAttribute('class','key-symbol');mark.setAttribute('aria-label',`${order[i]} ${keyInfo.count>0?'sharp':'flat'}`);mark.textContent=glyph;svg.appendChild(mark)}
  if(systemIndex===0){const meter=String(project?.analysis?.meter||'4/4').match(/^(\d+)\s*\/\s*(\d+)$/);if(meter){const x=header.meterX;for(const [i,value] of [meter[1],meter[2]].entries()){const d=document.createElementNS(NS,'text');d.dataset.scoreSystem=String(systemIndex);d.setAttribute('x',x);d.setAttribute('y',top+(i===0?21:41));d.setAttribute('text-anchor','middle');d.setAttribute('class','score-text time-signature');d.setAttribute('font-size','16');d.setAttribute('font-weight','700');d.setAttribute('fill','currentColor');d.setAttribute('aria-label',i===0?'Time signature numerator':'Time signature denominator');d.textContent=value;svg.appendChild(d)}}}
}
function staffYForPitch(letter,octave,baseY){const letterIdx={C:0,D:1,E:2,F:3,G:4,A:5,B:6}[letter],step=(octave+1)*7+letterIdx,e4=(4+1)*7+2;return baseY+24-(step-e4)*6}
function buildScoreTimeWarp(project,measures,w,left,right,mPerSystem){
  const ranges=scoreSystemRanges(measures.length),cache={project,revision:project?.revision||0,measureCount:measures.length,w,left,right,mPerSystem,systemRangesSignature:scoreSystemRangesSignature(ranges),duration:scoreTimelineDuration(project),key:project?.project?.key||project?.analysis?.key||'C',meter:project?.analysis?.meter||'4/4',byMeasure:new Map(),systems:new Map()};if(!project||!measures.length)return cache;
  const markersByMeasure=scoreMarkersByMeasure(project,measures),layout=scoreLayout(),templates=scoreMeasureMinimums(project,measures,markersByMeasure,layout);
  for(let system=0;system<ranges.length;system++){
    const range=ranges[system],first=range.start,count=range.end-first,prefix=staffPrefixWidth(project,system),slotLeft=left+prefix,lineRight=w-right,systemTemplates=templates.slice(first,range.end),minimumWidths=systemTemplates.map(item=>item.minimumWidth),weights=systemTemplates.map(item=>item.weight),slots=ScoreLayoutEngine.allocateMeasureSlots({left:slotLeft,right:lineRight,minimumWidths,weights});
    cache.systems.set(system,{start:range.start,end:range.end,slots,lineLeft:left,lineRight:slots.at(-1)?.right??slotLeft+32*count,hasVocalNotes:(project.notes||[]).length>0});
  }
  for(let mi=0;mi<measures.length;mi++){
    const measure=measures[mi],template=templates[mi],system=scoreSystemForMeasure(mi,ranges),range=ranges[system],local=mi-range.start,slot=cache.systems.get(system)?.slots?.[local];if(!slot)continue;
    const placed=ScoreLayoutEngine.measureAnchors({startSample:measure.startSample,endSample:measure.endSample,left:slot.left,right:slot.right,markers:markersByMeasure[mi],edge:8,gap:template.gap,silenceThresholdSamples:Math.round((project.source.sampleRate||44100)*.12),voiceIntervals:(project.notes||[]).map(note=>{const start=refinedDisplaySampleForNote(note,project);return{startSample:start,endSample:start+Math.max(1,(Number(note.endSample)||0)-(Number(note.startSample)||0))}})});
    cache.byMeasure.set(mi,{startSample:measure.startSample,endSample:measure.endSample,left:slot.left,right:slot.right,width:slot.width,anchors:placed.anchors,requiredWidth:placed.requiredWidth,overfull:placed.requiredWidth>slot.width,template});
  }
  return cache;
}
function scoreXToSample(x,referenceSample,measures,w,left,right,mPerSystem=4){
  if(!measures.length)return 0;const refMi=measureIndexAtSample(referenceSample,measures),ranges=scoreSystemRanges(measures.length),systemIndex=scoreSystemForMeasure(refMi,ranges),range=scoreSystemRange(systemIndex,ranges);let cache=state._scoreTimeWarp;if(!scoreTimeMapMatches(cache,measures,w,left,right,mPerSystem)){cache=buildScoreTimeWarp(state.project,measures,w,left,right,mPerSystem);state._scoreTimeWarp=cache}const system=cache.systems.get(systemIndex),slots=system?.slots||[],local=Math.max(0,Math.min(slots.length-1,ScoreLayoutEngine.measureIndexAtX(slots,x))),mi=range.start+local,measure=measures[mi],map=cache.byMeasure.get(mi),slot=slots[local];if(!measure||!slot)return measures[refMi].startSample; if(!map)return measure.startSample+(measure.endSample-measure.startSample)*Math.max(0,Math.min(1,(x-slot.left)/Math.max(1,slot.width)));
  const clamped=Math.max(map.anchors[0].x,Math.min(map.anchors.at(-1).x,x));let lo=0,hi=map.anchors.length-1;while(lo<hi-1){const mid=(lo+hi)>>1;if(map.anchors[mid].x<=clamped)lo=mid;else hi=mid}const a=map.anchors[lo],b=map.anchors[Math.min(lo+1,map.anchors.length-1)],t=b.x===a.x?0:(clamped-a.x)/(b.x-a.x);return Math.round(a.sample+(b.sample-a.sample)*Math.max(0,Math.min(1,t)))
}
function svgPointFromClient(svg,clientX,clientY){const point=svg.createSVGPoint();point.x=clientX;point.y=clientY;const layers=[...svg.querySelectorAll('.score-page-content')],layer=layers.find(item=>{const r=item.getBoundingClientRect();return clientY>=r.top&&clientY<=r.bottom})||layers.sort((a,b)=>{const ar=a.getBoundingClientRect(),br=b.getBoundingClientRect();return Math.abs(clientY-(ar.top+ar.bottom)/2)-Math.abs(clientY-(br.top+br.bottom)/2)})[0]||svg;return point.matrixTransform(layer.getScreenCTM().inverse())}
function scoreClientScale(axis='x'){const matrix=$('#scoreSvg .score-page-content')?.getScreenCTM();const scale=axis==='y'?matrix?.d:matrix?.a;return Math.max(.001,Math.abs(scale||0)||($('#scoreSvg')?.getBoundingClientRect().width||scoreLayout().w)/Math.max(1,scoreLayout().w)*(state.scoreScale||.9))}
function scoreMeasureAtClientPoint(clientX,clientY){
  const svg=$('#scoreSvg'),p=state.project;if(!svg||!p)return-1;const measures=buildMeasures(p),{w,left,right,mPerSystem}=scoreLayout(),ranges=scoreSystemRanges(measures.length),point=svgPointFromClient(svg,clientX,clientY),totalSystems=ranges.length,pageSize=state.pageSize||8,page=state.viewMode==='all'?0:Math.max(0,state._page??state.page??0),range=state.viewMode==='all'?{start:0,end:totalSystems}:{start:page*pageSize,end:Math.min(totalSystems,(page+1)*pageSize)},system=systemAtViewY(point.y,range.start,range.end);if(system<0)return-1;
  const slots=state._scoreTimeWarp?.systems.get(system)?.slots||[];if(!slots.length||point.x<slots[0].left||point.x>slots.at(-1).right)return-1;const local=ScoreLayoutEngine.measureIndexAtX(slots,point.x);if(local<0)return-1;const index=scoreSystemRange(system,ranges).start+local;return index<measures.length?index:-1;
}
function openScoreSizeMenu(index,clientX,clientY){
  if(state.editorMode!=='edit'||!state.project)return;const measures=buildMeasures(state.project);if(!Number.isInteger(index)||index<0||index>=measures.length)return;
  state._scoreSizeMeasureIndex=index;const menu=$('#scoreSizeMenu'),override=measureLayoutOverride(state.project,measures[index],index),template=state._scoreTimeWarp?.byMeasure.get(index)?.template;$('#scoreSizeTitle').textContent=`Bar ${index+1} · Size`;$('#ctxSizeSummary').textContent=`${override.length||'Auto'} ${template?.length||''} · ${override.spread||'Auto'} ${template?.spread||''}`.trim();$('#scoreSizeLengthState').textContent=`${override.length?'Manual':'Auto'} · ${template?.length||'—'}`;$('#scoreSizeSpreadState').textContent=`${override.spread?'Manual':'Auto'} · ${template?.spread||'—'}`;
  menu.querySelectorAll('[data-score-size-axis]').forEach(button=>{const active=(override[button.dataset.scoreSizeAxis]||'auto')===button.dataset.scoreSizeValue;button.setAttribute('aria-pressed',String(active))});menu.hidden=false;
  const width=menu.offsetWidth||280,height=menu.offsetHeight||180,x=Math.max(12,Math.min(innerWidth-width-12,clientX)),y=Math.max(60,Math.min(innerHeight-height-12,clientY));menu.style.left=`${x}px`;menu.style.top=`${y}px`;
}
function closeScoreSizeMenu(){const menu=$('#scoreSizeMenu');if(menu)menu.hidden=true;state._scoreSizeMeasureIndex=null}
function applyBarSize(axis,value){
  const index=state._scoreSizeMeasureIndex;if(!state.project||!Number.isInteger(index))return;const measure=buildMeasures(state.project)[index];if(!measure)return;closeScoreSizeMenu();
  pushCommand(`Set bar ${index+1} ${axis} size`,()=>{const layout=ensureEngravingLayout(state.project),key=measureLayoutKey(measure,index),override={...(layout.barOverrides[key]||{})};if(value==='auto')delete override[axis];else override[axis]=value;if(Object.keys(override).length)layout.barOverrides[key]=override;else delete layout.barOverrides[key]});
}
function openScoreSizeForSelectedNote(){const note=getNote();if(!note)return toast('Select a note or right-click a bar first');const index=measureIndexAtSample(note.startSample,buildMeasures(state.project)),rect=$('#ctxScoreSize').getBoundingClientRect();openScoreSizeMenu(index,rect.left,rect.bottom+6)}
function openScoreSizeForCurrentBar(){if(!state.project)return toast('Open a score first');const p=state.project,note=getNote(),sample=note?.startSample??Math.round(audio.currentTime*(p.source.sampleRate||44100)),index=measureIndexAtSample(sample,buildMeasures(p)),button=$('#scoreSizeBtn'),rect=button.getBoundingClientRect();if(index<0)return toast('Add BPM and notes before choosing bar size');openScoreSizeMenu(index,rect.left,rect.bottom+8)}
function sampleToTime(p,sample){return Math.max(0,sample)/(p.source.sampleRate||44100)}
function timeToSample(p,time){const sr=p.source.sampleRate||44100,duration=scoreTimelineDuration(p);return Math.max(0,Math.min(Math.round(duration*sr),Math.round(Math.max(0,time)*sr)))}
function staffStepForMidi(m,keyInfo=keySignatureInfo()){const s=pitchSpelling(m,keyInfo),letterIdx={C:0,D:1,E:2,F:3,G:4,A:5,B:6}[s.letter];return(s.octave+1)*7+letterIdx}
function staffY(m,baseY,keyInfo=keySignatureInfo()){const s=pitchSpelling(m,keyInfo);return staffYForPitch(s.letter,s.octave,baseY)}
function bpmAtSample(p,sample){const map=(p.project?.tempoMap||[]).slice().sort((a,b)=>a.startSample-b.startSample);let value=+p.analysis?.manualBpm||+p.analysis?.detectedBpm||120;for(const t of map){if(t.startSample>sample)break;value=+t.bpm||value}return value}
function durationGlyph(n,p){
  const sr=p.source.sampleRate||44100,explicit=Number(n?._segmentDurationBeats),projected=refinedOutputIsCurrent(p)?p.refinedOutput?.notation?.firstFragmentByNoteId?.[n?.id]:null;
  const beats=Number.isFinite(explicit)?explicit:projected?Number(projected.durationBeats):(n.endSample-n.startSample)/sr/(60/bpmAtSample(p,n.startSample));
  const values=[{r:4,type:'whole',flags:0,dots:0},{r:3,type:'half',flags:0,dots:1},{r:2,type:'half',flags:0,dots:0},{r:1.5,type:'quarter',flags:0,dots:1},{r:1,type:'quarter',flags:0,dots:0},{r:.75,type:'eighth',flags:1,dots:1},{r:.5,type:'eighth',flags:1,dots:0},{r:.375,type:'sixteenth',flags:2,dots:1},{r:.25,type:'sixteenth',flags:2,dots:0},{r:.1875,type:'thirtysecond',flags:3,dots:1},{r:.125,type:'thirtysecond',flags:3,dots:0}];
  let best=values[0],score=Infinity;for(const v of values){const d=Math.abs(Math.log(Math.max(.01,beats)/v.r));if(d<score){score=d;best=v}}const style=p.project?.notationOverrides?.durationByNoteId?.[n?.id];if(style==='black')best={r:1,type:'quarter',flags:0,dots:0};else if(style==='white')best={r:2,type:'half',flags:0,dots:0};return{...best,beats}
}
function scoreMeasureHasNotes(project,measure){return(project?.notes||[]).some(note=>note.startSample<measure.endSample&&note.endSample>measure.startSample)}
function renderSystemMeasureRests(svg,project,measures,slots,firstIndex,count,top,system,left){
  const empty=Array.from({length:count},(_,local)=>!scoreMeasureHasNotes(project,measures[firstIndex+local]));
  for(let local=0;local<count;){if(!empty[local]){local++;continue}let end=local+1;while(end<count&&empty[end])end++;const runLength=end-local;
    if(runLength===1){const slot=slots[local],rest=document.createElementNS(NS,'text');rest.dataset.scoreSystem=String(system);rest.setAttribute('x',(slot?.left??left)+((slot?.width??32)/2));rest.setAttribute('y',top+36);rest.setAttribute('text-anchor','middle');rest.setAttribute('dominant-baseline','central');rest.setAttribute('font-size',(slot?.width??32)<48?'26':'38');rest.setAttribute('class','music-symbol measure-rest');rest.setAttribute('aria-label','Whole-measure rest');rest.textContent=scoreMusicGlyph(0xE4E3);svg.appendChild(rest);
    }else{const first=slots[local],last=slots[end-1],x1=(first?.left??left)+8,x2=(last?.right??(left+runLength*32))-8,y=top+24,path=document.createElementNS(NS,'path');path.dataset.scoreSystem=String(system);path.setAttribute('d',`M ${x1} ${y-9} V ${y+9} M ${x1} ${y} H ${x2} M ${x2} ${y-9} V ${y+9}`);path.setAttribute('class','multi-measure-rest');path.setAttribute('aria-label',`${runLength}-measure rest`);path.setAttribute('title',`${runLength} full measures of vocal rest`);svg.appendChild(path);for(let hidden=local+1;hidden<end;hidden++){const number=String(firstIndex+hidden+1);svg.querySelectorAll('.score-measure-number').forEach(item=>{if(item.dataset.scoreSystem===String(system)&&item.textContent===number)item.remove()})}const label=document.createElementNS(NS,'text');label.dataset.scoreSystem=String(system);label.setAttribute('x',(x1+x2)/2);label.setAttribute('y',y-8);label.setAttribute('text-anchor','middle');label.setAttribute('class','multi-measure-rest-count');label.textContent=String(runLength);svg.appendChild(label)}
    local=end;
  }
}
function refinedDisplaySampleForNote(note,project=state.project){const value=project?.refinedOutput?.notation?.noteDisplaySampleById?.[note?.id];return Number.isFinite(Number(value))?Number(value):Number(note?.startSample)||0}
function refinedDisplaySampleForWord(word,project=state.project){const value=project?.refinedOutput?.notation?.lyricDisplaySampleById?.[word?.id];return Number.isFinite(Number(value))?Number(value):Number(word?.targetSample)||0}
function beatsSinceMeasureStart(p,measure,sample){const sr=p.source.sampleRate||44100,map=(p.project?.tempoMap||[]).slice().sort((a,b)=>a.startSample-b.startSample);let cursor=measure.startSample,total=0,bpmNow=bpmAtSample(p,cursor);while(cursor<sample){const next=map.find(t=>t.startSample>cursor&&t.startSample<sample),end=next?next.startSample:sample;total+=(end-cursor)/sr/(60/bpmNow);cursor=end;if(next)bpmNow=+next.bpm||bpmNow}return total}
function beamGroupIndex(p,measure,sample){const meter=String(p.analysis?.meter||'4/4').match(/^(\d+)\s*\/\s*(\d+)$/),isSixEight=!!meter&&+meter[1]===6&&+meter[2]===8,groupBeats=isSixEight?1.5:1;return Math.floor(beatsSinceMeasureStart(p,measure,sample)/groupBeats+1e-6)}
function groupScoreContentByPage(svg,{left,scale,systems}){
  const all=state.viewMode==='all',pageSize=Math.max(1,state.pageSize||8),geometry=state._pageGeometry||{},pageIndexes=all?Array.from({length:Math.max(1,Math.ceil(systems/pageSize))},(_,i)=>i):[state._page||0],layers=new Map();
  for(const page of pageIndexes){const start=all?Number(geometry.pageStarts?.[page])||0:0,layer=document.createElementNS(NS,'g');layer.setAttribute('class','score-page-content');layer.dataset.page=String(page);if(!layers.size)layer.id='scoreEngraving';layer.setAttribute('transform',`translate(${left*(1-scale)} ${start*(1-scale)}) scale(${scale})`);const footer=svg.querySelector('.a4-page-footer-rule,.a4-page-footer-title,.a4-page-footer-number');svg.insertBefore(layer,footer||null);layers.set(page,layer)}
  const fixed=new Set(['a4-page-surface','a4-page-separator','a4-page-footer-rule','a4-page-footer-title','a4-page-footer-number']);
  const pageForElement=element=>{if(!all)return pageIndexes[0];const system=Number(element.dataset.scoreSystem);return Number.isFinite(system)&&system>=0?Math.max(0,Math.min(pageIndexes.length-1,Math.floor(system/pageSize))):pageIndexes[0]};
  for(const child of [...svg.children]){
    if(child.classList?.contains('score-page-content')||[...fixed].some(name=>child.classList?.contains(name)))continue;
    if(child.localName==='defs'||child.localName==='title'||child.localName==='desc')continue;
    if(child.classList?.contains('lyrics-layer')){
      const lyricLayers=new Map();
      for(const lyric of [...child.children]){const page=pageForElement(lyric);let layer=lyricLayers.get(page);if(!layer){layer=document.createElementNS(NS,'g');layer.setAttribute('class','lyrics-layer');lyricLayers.set(page,layer);layers.get(page)?.appendChild(layer)}layer.appendChild(lyric)}
      child.remove();continue;
    }
    layers.get(pageForElement(child))?.appendChild(child);
  }
  return layers;
}
function renderRefinedNoteContinuations(svg,p,measures,w,left,right,mPerSystem,sysStart,sysEnd,keyInfo){
  const refined=p?.refinedOutput,fragments=refinedOutputIsCurrent(p)?refined?.notation?.noteFragments:null;
  if(!Array.isArray(fragments)||!fragments.length)return;
  const noteIndex=new Map(scoreNotes(p).map(note=>[note.id,note])),fragmentIndex=new Map(fragments.map(fragment=>[fragment.id,fragment])),drawn=new Map(),sr=p.source.sampleRate||44100;
  // Several sustained parts can cross the same barline. When their pitches
  // are adjacent staff steps, centered notehead glyphs collide vertically;
  // alternate the heads horizontally while keeping their score-time anchors
  // (and lyric/playback mapping) unchanged.
  const continuationClusters=new Map();
  for(const fragment of fragments){
    if(!fragment.tieFromPrevious)continue;
    const key=`${fragment.barIndex}:${fragment.startSample}`;
    if(!continuationClusters.has(key))continuationClusters.set(key,[]);
    const note=noteIndex.get(fragment.sourceNoteId);
    if(note)continuationClusters.get(key).push({fragment,note,step:staffStepForMidi(note.midi,keyInfo)});
  }
  const continuationOffsets=new Map();
  for(const cluster of continuationClusters.values()){
    const ordered=cluster.sort((a,b)=>a.step-b.step||a.note.id.localeCompare(b.note.id));let previous=null,offset=0;
    for(const item of ordered){
      offset=previous&&item.step-previous.step===1?(previous.offset===0?12:0):0;
      continuationOffsets.set(item.fragment.id,offset);item.offset=offset;previous=item;
    }
  }
  for(const fragment of fragments){
    if(!fragment.tieFromPrevious)continue;
    const note=noteIndex.get(fragment.sourceNoteId),barIndex=Number(fragment.barIndex),sysAbs=scoreSystemForMeasure(barIndex);
    if(!note||sysAbs<sysStart||sysAbs>=sysEnd)continue;
    const sys=sysAbs-sysStart,top=ScoreLayoutEngine.SYSTEM_TOP+systemTopOffset(sysAbs,sysStart),lane=state._systemLaneLayouts?.[sysAbs]||{staffOffset:50},baseY=top+lane.staffOffset+24,anchorX=sampleToX(sr,fragment.startSample,measures,w,left,right,mPerSystem),x=anchorX+(continuationOffsets.get(fragment.id)||0),y=staffY(note.midi,baseY,keyInfo),stemDown=staffStepForMidi(note.midi,keyInfo)>=staffStepForMidi(71,keyInfo),stemX=x+(stemDown?-6:6),stemEndY=y+(stemDown?34:-34),segment={id:note.id,startSample:fragment.startSample,endSample:fragment.endSample,midi:note.midi,_segmentDurationBeats:fragment.durationBeats},glyph=durationGlyph(segment,p),group=document.createElementNS(NS,'g');
    group.setAttribute('class','note note-continuation'+(note.id===state.selectedId?' selected':'')+(note.confidence<.65?' low':'')+(isActive(note)?' active':''));group.dataset.id=note.id;group.dataset.fragmentId=fragment.id;group.dataset.scoreSystem=String(sysAbs);group.style.cursor=state.editorMode==='edit'?'grab':'default';group.onmousedown=event=>{event.stopPropagation();startDragNote(note,event)};
    const minLine=baseY-24,maxLine=baseY+24;
    if(y<minLine-3)for(let ledgerY=minLine-12;ledgerY>=y-2;ledgerY-=12){const line=document.createElementNS(NS,'line');line.setAttribute('x1',x-12);line.setAttribute('x2',x+12);line.setAttribute('y1',ledgerY);line.setAttribute('y2',ledgerY);line.setAttribute('class','ledger');group.appendChild(line)}
    if(y>maxLine+3)for(let ledgerY=maxLine+12;ledgerY<=y+2;ledgerY+=12){const line=document.createElementNS(NS,'line');line.setAttribute('x1',x-12);line.setAttribute('x2',x+12);line.setAttribute('y1',ledgerY);line.setAttribute('y2',ledgerY);line.setAttribute('class','ledger');group.appendChild(line)}
    const head=document.createElementNS(NS,'text');head.setAttribute('x',x);head.setAttribute('y',y);head.setAttribute('text-anchor','middle');head.setAttribute('dominant-baseline','central');head.setAttribute('font-size','48');head.setAttribute('class','head music-notehead');head.textContent=scoreMusicGlyph(glyph.type==='whole'?0xE0A2:glyph.type==='half'?0xE0A3:0xE0A4);if(glyph.type==='whole'||glyph.type==='half')head.style.fill='#fff';group.appendChild(head);
    if(glyph.dots){const dot=document.createElementNS(NS,'text');dot.setAttribute('x',x+11);dot.setAttribute('y',y);dot.setAttribute('text-anchor','middle');dot.setAttribute('dominant-baseline','central');dot.setAttribute('font-size','24');dot.setAttribute('class','music-symbol augmentation-dot');dot.setAttribute('fill','currentColor');dot.textContent=scoreMusicGlyph(0xE1E7);group.appendChild(dot)}
    if(glyph.type!=='whole'){const stem=document.createElementNS(NS,'line');stem.setAttribute('x1',stemX);stem.setAttribute('x2',stemX);stem.setAttribute('y1',y);stem.setAttribute('y2',stemEndY);stem.setAttribute('class','note-stem');stem.setAttribute('stroke','#16191d');stem.setAttribute('stroke-width','1.3');group.appendChild(stem)}
    if(glyph.flags){const flagGlyphs={1:stemDown?0xE241:0xE240,2:stemDown?0xE243:0xE242,3:stemDown?0xE245:0xE244},flag=document.createElementNS(NS,'text');flag.setAttribute('x',stemX);flag.setAttribute('y',stemEndY);flag.setAttribute('text-anchor','start');flag.setAttribute('dominant-baseline','central');flag.setAttribute('font-size','48');flag.setAttribute('class','music-symbol note-flag');flag.textContent=scoreMusicGlyph(flagGlyphs[glyph.flags]||0xE240);group.appendChild(flag)}
    group.addEventListener('dblclick',event=>{event.stopPropagation();selectNote(note.id);openPiano(event.clientX,event.clientY,note)});group.addEventListener('contextmenu',event=>{event.preventDefault();event.stopPropagation();selectNote(note.id);openPiano(event.clientX,event.clientY,note)});svg.appendChild(group);
    const view={x,y,sys,sysAbs,baseY,stemDown,stemX,stemEndY,glyph,mIndex:barIndex,keyInfo};if(!noteView(note))state._noteViews?.set(note.id,view);drawn.set(fragment.id,{...view,x});
    const previous=fragmentIndex.get(`${note.id}:bar-${fragment.barNumber-1}:part-${fragment.fragmentIndex}`),from=previous&&drawn.get(previous.id)||(!fragment.fragmentIndex?null:noteView(note));
    if(from&&from.sysAbs===sysAbs){const x1=from.x+5,x2=x-5,span=x2-x1;if(span>=6){const side=stemDown?-1:1,y1=from.y+side*7,y2=y+side*7,lift=Math.min(9,Math.max(4,span*.12)),path=document.createElementNS(NS,'path');path.dataset.scoreSystem=String(sysAbs);path.dataset.noteIds=note.id;path.setAttribute('d',`M ${x1} ${y1} C ${x1+span*.33} ${y1+side*lift} ${x1+span*.67} ${y2+side*lift} ${x2} ${y2}`);path.setAttribute('class','melisma-tie'+(isActive(note)?' active':''));path.setAttribute('aria-label','Tied note continuation');svg.appendChild(path)}}
    else if(fragment.fragmentIndex>0){const x1=Math.max(left+3,x-16),x2=x-5,span=x2-x1;if(span>=6){const side=stemDown?-1:1,y1=y+side*7,y2=y+side*7,lift=Math.min(7,Math.max(3,span*.3)),path=document.createElementNS(NS,'path');path.dataset.scoreSystem=String(sysAbs);path.dataset.noteIds=note.id;path.setAttribute('d',`M ${x1} ${y1} C ${x1+span*.35} ${y1+side*lift} ${x1+span*.7} ${y2+side*lift} ${x2} ${y2}`);path.setAttribute('class','melisma-tie'+(isActive(note)?' active':''));path.setAttribute('aria-label','Tied note continues from previous system');svg.appendChild(path)}}
  }
}
function renderScore(){const svg=$('#scoreSvg');svg.innerHTML='';state._scoreTimeWarp=null;state._activeEngravingDirty=true;const p=state.project;if(!p)return;syncChordAnchorSamples(p);state._noteViews=new Map();const measures=buildMeasures(p);if(!measures.length||!p.notes.length){svg.style.display='block';svg.setAttribute('viewBox','0 0 900 500');const t=document.createElementNS(NS,'text');t.setAttribute('x','450');t.setAttribute('y','180');t.setAttribute('text-anchor','middle');t.setAttribute('fill','#64748b');t.textContent=!hasBpmInput(p)?'Enter BPM in Project → Analysis to build the score bars. Audio playback remains available.':'No melody note events yet. Load a MIDI guide or run vocal pitch extraction.';svg.appendChild(t);return}const baseLayout=scoreLayout();state._scoreSystemRanges=buildScoreSystemRanges(p,measures,baseLayout);state._effectiveMeasuresPerSystem=Math.max(1,...state._scoreSystemRanges.map(range=>range.end-range.start));const spacingLayout=scoreLayout();state._scoreTimeWarp=buildScoreTimeWarp(p,measures,spacingLayout.w,spacingLayout.left,spacingLayout.right,spacingLayout.mPerSystem);const unplacedLayout=layoutUnplacedLyrics(p,measures,spacingLayout.w,spacingLayout.left,spacingLayout.right,spacingLayout.mPerSystem);state._unplacedLyricLanes=unplacedLayout.positions;state._unplacedLyricRowsBySystem=unplacedLayout.rowCounts;const verticalLanes=buildVerticalLaneLayout(p,measures,spacingLayout.mPerSystem,unplacedLayout.rowCounts);state._systemLaneLayouts=verticalLanes.systems;state._effectiveSystemH=verticalLanes.systemHeight;state._systemTopOffsets=verticalLanes.offsets;state._pageGeometry=verticalLanes.pageGeometry;const {w,left,right,systemH,mPerSystem}=scoreLayout(),systems=state._scoreSystemRanges.length,pageSize=state.pageSize||8,totalPages=Math.max(1,Math.ceil(systems/pageSize)),page=state.viewMode==='all'?0:Math.min(state.page||0,totalPages-1),sysStart=state.viewMode==='all'?0:page*pageSize,sysEnd=state.viewMode==='all'?systems:Math.min(systems,sysStart+pageSize),height=state.viewMode==='all'?verticalLanes.pageGeometry.totalHeight:(verticalLanes.pageGeometry.pageHeights[page]||systemTopOffset(sysEnd,sysStart)+50),keyInfo=keySignatureInfo(p);state._totalPages=totalPages;state._page=page;svg.setAttribute('viewBox',`0 0 ${w} ${height}`);svg.dataset.height=height;for(let s=sysStart;s<sysEnd;s++){const systemTop=ScoreLayoutEngine.SYSTEM_TOP+systemTopOffset(s,sysStart),lane=state._systemLaneLayouts?.[s]||{staffOffset:50},top=systemTop+lane.staffOffset,geometry=state._scoreTimeWarp.systems.get(s),slots=geometry?.slots||[];for(let l=0;l<5;l++){const line=document.createElementNS(NS,'line');line.dataset.scoreSystem=String(s);line.setAttribute('x1',geometry?.lineLeft??left);line.setAttribute('x2',geometry?.lineRight??w-right);line.setAttribute('y1',top+l*12);line.setAttribute('y2',top+l*12);line.setAttribute('class','staffline');svg.appendChild(line)}drawStaffHeader(svg,p,top,s,left,keyInfo);for(let local=0;local<slots.length;local++){const rowRange=scoreSystemRange(s),firstIndex=rowRange.start,count=rowRange.end-firstIndex,idx=firstIndex+local,slot=slots[local],barX=slot.right,line=document.createElementNS(NS,'line');line.dataset.scoreSystem=String(s);line.setAttribute('x1',barX);line.setAttribute('x2',barX);line.setAttribute('y1',top);line.setAttribute('y2',top+48);line.setAttribute('class','barline');svg.appendChild(line);const tx=document.createElementNS(NS,'text');tx.dataset.scoreSystem=String(s);tx.setAttribute('x',slot.width<42?slot.left+slot.width/2:slot.left+4);tx.setAttribute('text-anchor',slot.width<42?'middle':'start');tx.setAttribute('y',ScoreLayoutEngine.laneY(top).measure);tx.setAttribute('fill','#8b929c');tx.setAttribute('font-size',String(scoreNum('--score-lyric-size',16.25)));tx.setAttribute('class','score-measure-number');tx.textContent=idx+1;svg.appendChild(tx)}}
for(let s=sysStart;s<sysEnd;s++){
  const rowRange=scoreSystemRange(s),firstIndex=rowRange.start,count=rowRange.end-firstIndex,slots=state._scoreTimeWarp.systems.get(s)?.slots||[],lane=state._systemLaneLayouts?.[s]||{staffOffset:50},top=ScoreLayoutEngine.SYSTEM_TOP+systemTopOffset(s,sysStart)+lane.staffOffset;
  renderSystemMeasureRests(svg,p,measures,slots,firstIndex,count,top,s,left);
}
const lyricXsBySys={};
 for(const nn of p.notes){if(!lyricForNote(nn)||!isPrimaryLyricNote(nn))continue;const sr2=p.source.sampleRate,sample=refinedDisplaySampleForNote(nn,p),xx=sampleToX(sr2,sample,measures,w,left,right,mPerSystem);const mi2=measures.findIndex(m=>sample>=m.startSample&&sample<m.endSample);const sy2=scoreSystemForMeasure(mi2);(lyricXsBySys[sy2]=lyricXsBySys[sy2]||[]).push(xx)}
 for(const syl of p.lyricsDocument?.syllables||[]){if(syl.attachedNoteIds?.length||syl.targetSample==null||!Number.isFinite(Number(syl.targetSample)))continue;const sample=Math.max(0,refinedDisplaySampleForWord(syl,p)),mi2=measureIndexAtSample(sample,measures),sy2=scoreSystemForMeasure(mi2),xx=sampleToX(p.source.sampleRate,sample,measures,w,left,right,mPerSystem);(lyricXsBySys[sy2]=lyricXsBySys[sy2]||[]).push(xx)}
const denseSys=new Set(Object.entries(lyricXsBySys).filter(([k,xs])=>{xs.sort((a,b)=>a-b);for(let i=1;i<xs.length;i++)if(xs[i]-xs[i-1]<30)return true;return false}).map(([k])=>+k));
const visibleNotes=[],lyricPlacements=[],renderedLyricFrames=new Set(),accidentalStateByMeasure=new Map(),lyricOrder=new Map(lyricFlowWords(p.lyricsDocument).map((word,index)=>[word.id,index]));
 for(const n of p.notes){
   const displaySample=refinedDisplaySampleForNote(n,p),mIndex=measureIndexAtSample(displaySample,measures),sysAbs=scoreSystemForMeasure(mIndex);
  if(sysAbs<sysStart||sysAbs>=sysEnd)continue;
   const sys=sysAbs-sysStart,systemTop=ScoreLayoutEngine.SYSTEM_TOP+systemTopOffset(sysAbs,sysStart),lane=state._systemLaneLayouts?.[sysAbs]||{staffOffset:50,lyricOffset:132},baseY=systemTop+lane.staffOffset+24,x=sampleToX(p.source.sampleRate,displaySample,measures,w,left,right,mPerSystem),spelling=pitchSpelling(n.midi,keyInfo),y=staffY(n.midi,baseY,keyInfo);
  const glyph=durationGlyph(n,p),stemDown=staffStepForMidi(n.midi,keyInfo)>=staffStepForMidi(71,keyInfo);
  const stemX=x+(stemDown?-6:6),stemEndY=y+(stemDown?34:-34);
  state._noteViews.set(n.id,{x,y,sys,sysAbs,baseY,stemDown,stemX,stemEndY,glyph,mIndex,keyInfo});
  const measureAccidentals=accidentalStateByMeasure.get(mIndex)||new Map(),accKey=spelling.letter+spelling.octave,priorAccidental=measureAccidentals.has(accKey)?measureAccidentals.get(accKey):(keyInfo.byLetter[spelling.letter]||''),shownAccidental=spelling.accidental!==priorAccidental?spelling.accidental||'natural':'';measureAccidentals.set(accKey,spelling.accidental);accidentalStateByMeasure.set(mIndex,measureAccidentals);
   visibleNotes.push({n,x,y,sys,sysAbs,systemTop,lane,baseY,glyph,stemDown,stemX,stemEndY,mIndex,shownAccidental,time:displaySample/(p.source.sampleRate||44100),beamGroup:beamGroupIndex(p,measures[mIndex],displaySample)});
}
const beamGroups=[];let beamGroup=[];
const finishBeam=()=>{if(beamGroup.length>1)beamGroups.push(beamGroup);beamGroup=[]};
for(const v of visibleNotes){
  if(!v.glyph.flags){finishBeam();continue}
  const prev=beamGroup[beamGroup.length-1],beat=60/bpmAtSample(p,v.n.startSample);
  if(prev&&(prev.mIndex!==v.mIndex||prev.sysAbs!==v.sysAbs||prev.stemDown!==v.stemDown||prev.beamGroup!==v.beamGroup||v.time-prev.time>beat*.86))finishBeam();
  beamGroup.push(v);
}
finishBeam();
const beamed=new Set(beamGroups.flat().map(v=>v.n.id));
for(const v of visibleNotes){
  const {n,x,y,sys,sysAbs,systemTop,lane,baseY,glyph,stemDown,stemX,stemEndY,shownAccidental}=v;
  const g=document.createElementNS(NS,'g');
  const lyricSelected=!!state.selectedLyricId&&(n.lyricSyllableId===state.selectedLyricId||(n.lyricSyllableIds||[]).includes(state.selectedLyricId));
  g.setAttribute('class','note'+(lyricSelected?' lyric-selected':'')+(n.id===state.selectedId?' selected':'')+(n.confidence<.65?' low':'')+(isActive(n)?' active':''));
  g.dataset.id=n.id;g.dataset.scoreSystem=String(sysAbs);g.style.cursor=state.editorMode==='edit'?'grab':'default';
   g.onmousedown=e=>{e.stopPropagation();startDragNote(n,e)};
  const minLine=baseY-24,maxLine=baseY+24;
  if(y<minLine-3)for(let ly=minLine-12;ly>=y-2;ly-=12){const ll=document.createElementNS(NS,'line');ll.setAttribute('x1',x-12);ll.setAttribute('x2',x+12);ll.setAttribute('y1',ly);ll.setAttribute('y2',ly);ll.setAttribute('class','ledger');g.appendChild(ll)}
  if(y>maxLine+3)for(let ly=maxLine+12;ly<=y+2;ly+=12){const ll=document.createElementNS(NS,'line');ll.setAttribute('x1',x-12);ll.setAttribute('x2',x+12);ll.setAttribute('y1',ly);ll.setAttribute('y2',ly);ll.setAttribute('class','ledger');g.appendChild(ll)}
   const standaloneFlag=glyph.flags&&!beamed.has(n.id),head=document.createElementNS(NS,'text');
   head.setAttribute('x',x);head.setAttribute('y',y);head.setAttribute('text-anchor','middle');head.setAttribute('dominant-baseline','central');head.setAttribute('font-size','48');head.setAttribute('class','head music-notehead');head.textContent=scoreMusicGlyph(glyph.type==='whole'?0xE0A2:glyph.type==='half'?0xE0A3:0xE0A4);
   if(glyph.type==='whole'||glyph.type==='half')head.style.fill='#fff';g.appendChild(head);
  if(glyph.dots){const dot=document.createElementNS(NS,'text');dot.setAttribute('x',x+11);dot.setAttribute('y',y);dot.setAttribute('text-anchor','middle');dot.setAttribute('dominant-baseline','central');dot.setAttribute('font-size','24');dot.setAttribute('class','music-symbol augmentation-dot');dot.setAttribute('fill','currentColor');dot.textContent=scoreMusicGlyph(0xE1E7);g.appendChild(dot)}
  if(state.editorMode==='edit'&&n.id===state.selectedId){const endX=sampleToX(p.source.sampleRate,n.endSample,measures,w,left,right,mPerSystem),guide=document.createElementNS(NS,'line');guide.setAttribute('x1',x+8);guide.setAttribute('x2',endX);guide.setAttribute('y1',y+9);guide.setAttribute('y2',y+9);guide.setAttribute('class','duration-guide');g.appendChild(guide);const handle=document.createElementNS(NS,'rect');handle.setAttribute('x',endX-4);handle.setAttribute('y',y+5);handle.setAttribute('width',8);handle.setAttribute('height',8);handle.setAttribute('rx',2);handle.setAttribute('class','duration-handle');handle.setAttribute('aria-label','Resize note duration');handle.addEventListener('mousedown',ev=>{ev.stopPropagation();startDragNote(n,ev,'resize')});g.appendChild(handle)}
   const stemNeeded=glyph.type!=='whole';
  if(stemNeeded){const stem=document.createElementNS(NS,'line');stem.setAttribute('x1',stemX);stem.setAttribute('x2',stemX);stem.setAttribute('y1',y);stem.setAttribute('y2',stemEndY);stem.setAttribute('class','note-stem');stem.setAttribute('stroke','#16191d');stem.setAttribute('stroke-width','1.3');g.appendChild(stem)}
   if(standaloneFlag){const flag=document.createElementNS(NS,'text'),flagGlyphs={1:stemDown?0xE241:0xE240,2:stemDown?0xE243:0xE242,3:stemDown?0xE245:0xE244};flag.setAttribute('x',stemX);flag.setAttribute('y',stemEndY);flag.setAttribute('text-anchor','start');flag.setAttribute('dominant-baseline','central');flag.setAttribute('font-size','48');flag.setAttribute('class','music-symbol note-flag');flag.setAttribute('aria-label',`${glyph.type} note flag`);flag.textContent=scoreMusicGlyph(flagGlyphs[glyph.flags]||0xE240);g.appendChild(flag)}
  if(shownAccidental){const acc=document.createElementNS(NS,'text');acc.setAttribute('x',x-13);acc.setAttribute('y',y);acc.setAttribute('text-anchor','middle');acc.setAttribute('dominant-baseline','central');acc.setAttribute('font-size','22');acc.setAttribute('class','music-symbol accidental-symbol');acc.textContent=scoreMusicGlyph(shownAccidental==='#'?0xE262:shownAccidental==='b'?0xE260:0xE261);g.appendChild(acc)}
  const linkedLyricSyllables=lyricSyllablesForNote(n).filter(s=>!s.repeatDurationGroupId||s.repeatDurationGroupId===s.id);
  if(isPrimaryLyricNote(n))for(const lyricSyllable of linkedLyricSyllables){
    const attachedNotes=(lyricSyllable.attachedNoteIds||[]).map(id=>noteById(id,p)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample),splitMelisma=lyricSyllable.singingParts?.length>1&&attachedNotes.length>1,repeatGroup=lyricSyllable.repeatDurationGroupId===lyricSyllable.id;
    if(attachedNotes.length&&attachedNotes[0].id!==n.id&&!splitMelisma)continue;
    const frameKey=splitMelisma?lyricSyllable.id+':'+n.id:lyricSyllable.id;if(renderedLyricFrames.has(frameKey))continue;renderedLyricFrames.add(frameKey);
    const sameSystemRepeat=repeatGroup&&attachedNotes.length>1&&noteView(attachedNotes[0])?.sysAbs===noteView(attachedNotes.at(-1))?.sysAbs,anchor=splitMelisma?refinedDisplaySampleForNote(n,p):sameSystemRepeat?Math.round((refinedDisplaySampleForNote(attachedNotes[0],p)+refinedDisplaySampleForNote(attachedNotes.at(-1),p))/2):attachedNotes.length?refinedDisplaySampleForNote(attachedNotes[0],p):lyricSyllable.targetSample!=null&&Number.isFinite(Number(lyricSyllable.targetSample))?refinedDisplaySampleForWord(lyricSyllable,p):refinedDisplaySampleForNote(n,p),anchorMi=measureIndexAtSample(anchor,measures),anchorSys=scoreSystemForMeasure(anchorMi),lx=anchorSys===sysAbs?sampleToX(p.source.sampleRate,anchor,measures,w,left,right,mPerSystem):x,lyricY=systemTop+(lane.lyricOffset??132),partIndex=splitMelisma?Math.max(0,attachedNotes.findIndex(note=>note.id===n.id)):0,part=splitMelisma?lyricSyllable.singingParts[Math.min(partIndex,lyricSyllable.singingParts.length-1)]:lyricDisplayText(lyricSyllable,p),text=splitMelisma&&partIndex<lyricSyllable.singingParts.length-1?part+'-':part,extensionNote=lyricSyllable.repeatDurationLastNoteId?noteById(lyricSyllable.repeatDurationLastNoteId,p):attachedNotes[1],continuation=!splitMelisma&&!repeatGroup&&attachedNotes.length===2&&noteView(extensionNote)?.sysAbs===sysAbs?noteView(extensionNote).x:null;
    lyricPlacements.push({note:n,syllableId:lyricSyllable.id,text,x:lx,y:lyricY,anchorId:splitMelisma?n.id:attachedNotes[0]?.id||`sample-${anchor}`,flowIndex:lyricOrder.get(lyricSyllable.id)??Number.MAX_SAFE_INTEGER,dense:denseSys.has(sysAbs),melismaEndX:continuation});
  }
  if(n.confidence<.65){const d=document.createElementNS(NS,'circle');d.setAttribute('cx',x+13);d.setAttribute('cy',y-14);d.setAttribute('r','3');d.setAttribute('class','review-dot');g.appendChild(d)}
   g.addEventListener('dblclick',ev=>{ev.stopPropagation();selectNote(n.id);openPiano(ev.clientX,ev.clientY,n)});g.addEventListener('contextmenu',ev=>{ev.preventDefault();ev.stopPropagation();selectNote(n.id);openPiano(ev.clientX,ev.clientY,n)});svg.appendChild(g);
}
const lyricLayer=document.createElementNS(NS,'g');lyricLayer.setAttribute('class','lyrics-layer');
const lyricGroups=new Map();for(const item of lyricPlacements){if(!lyricGroups.has(item.anchorId))lyricGroups.set(item.anchorId,[]);lyricGroups.get(item.anchorId).push(item)}
for(const items of lyricGroups.values()){
  items.sort((a,b)=>a.flowIndex-b.flowIndex);const widths=items.map(item=>lyricLabelWidth(item.text)),gap=items.length>1?4:0,total=widths.reduce((sum,value)=>sum+value,0)+gap*Math.max(0,items.length-1),center=items[0].x;let cursor=center-total/2;
  items.forEach((item,index)=>{const width=widths[index];item.x=items.length===1?center:cursor+width/2;cursor+=width+gap});
  if(items.length>1)for(const item of items)item.melismaEndX=null;
}
for(const item of lyricPlacements){const lt=document.createElementNS(NS,'text');lt.dataset.scoreSystem=String(noteView(item.note)?.sysAbs??0);lt.setAttribute('x',item.x);lt.setAttribute('y',item.y);lt.setAttribute('text-anchor','middle');lt.setAttribute('class','lyric'+(item.syllableId===state.selectedLyricId?' selected-lyric':''));if(item.syllableId)lt.dataset.syllableId=item.syllableId;lt.setAttribute('title',item.melismaEndX!=null?'Word linked to both notes in this melisma frame.':'Click to select and edit · drag to move the word or resize its note.');lt.textContent=item.text;lt.addEventListener('click',ev=>{if(state.editorMode==='edit'&&Date.now()>=(state._ignoreLyricChipClickUntil||0)){ev.stopPropagation();const syl=getSyllable(item.syllableId);if(syl)selectLyricWord(syl,lt,ev)}});lt.addEventListener('mousedown',ev=>{ev.stopPropagation();if(state.editorMode==='edit')startDragLyric(item.note,ev,item.syllableId?getSyllable(item.syllableId):null)});lyricLayer.appendChild(lt);if(item.melismaEndX!=null){const width=lt.getComputedTextLength?.()||String(item.text).length*7,start=item.x+width/2+3,end=item.melismaEndX-7;if(end-start>=4){const extender=document.createElementNS(NS,'line');extender.setAttribute('x1',start);extender.setAttribute('x2',end);extender.setAttribute('y1',item.y+3);extender.setAttribute('y2',item.y+3);extender.setAttribute('class','lyric-extender');extender.dataset.scoreSystem=String(noteView(item.note)?.sysAbs??0);extender.setAttribute('aria-label',`“${item.text}” continues through the second melisma frame`);lyricLayer.appendChild(extender)}}}svg.appendChild(lyricLayer);
for(const syl of [...(p.lyricsDocument?.syllables||[])].filter(s=>!s.attachedNoteIds?.length&&s.targetSample!=null&&Number.isFinite(Number(s.targetSample)))){
  const sample=Math.max(0,Math.min(Math.round(scoreTimelineDuration(p)*p.source.sampleRate),refinedDisplaySampleForWord(syl,p))),mi=measureIndexAtSample(sample,measures),sysAbs=scoreSystemForMeasure(mi);
  if(sysAbs<sysStart||sysAbs>=sysEnd)continue;
  const sys=sysAbs-sysStart,top=ScoreLayoutEngine.SYSTEM_TOP+systemTopOffset(sysAbs,sysStart),placement=state._unplacedLyricLanes?.get(syl.id),x=placement?.x??sampleToX(p.source.sampleRate,sample,measures,w,left,right,mPerSystem),lane=placement?.lane??0,text=document.createElementNS(NS,'text');text.dataset.scoreSystem=String(sysAbs);text.setAttribute('x',x);text.setAttribute('y',top+(state._systemLaneLayouts?.[sysAbs]?.lyricOffset??132)+18+lane*ScoreLayoutEngine.ROW_GAP);text.setAttribute('text-anchor','middle');text.setAttribute('font-size',String(scoreNum('--score-lyric-size',16.25)));text.setAttribute('class','lyric unplaced'+(syl.id===state.selectedLyricId?' selected-lyric':''));text.setAttribute('data-syllable-id',syl.id);text.setAttribute('title','Click to select and edit · drag this word onto a note');text.textContent=syl.text;
  text.addEventListener('click',ev=>{if(state.editorMode==='edit'&&Date.now()>=(state._ignoreLyricChipClickUntil||0)){ev.stopPropagation();selectLyricWord(syl,text,ev)}});
  text.addEventListener('mousedown',ev=>{ev.stopPropagation();startDragUnassignedLyric(syl,ev)});
  svg.appendChild(text);
}
for(const group of beamGroups){const first=group[0],last=group[group.length-1],selected=!!state.selectedLyricId&&group.some(v=>v.n.lyricSyllableId===state.selectedLyricId||(v.n.lyricSyllableIds||[]).includes(state.selectedLyricId)),beam=document.createElementNS(NS,'g');beam.dataset.scoreSystem=String(first.sysAbs);beam.setAttribute('class','beam-group'+(group.some(v=>isActive(v.n))?' active':'')+(selected?' lyric-selected':''));beam.dataset.noteIds=group.map(v=>v.n.id).join(' ');const line=document.createElementNS(NS,'line');line.setAttribute('x1',first.stemX);line.setAttribute('x2',last.stemX);line.setAttribute('y1',first.stemEndY);line.setAttribute('y2',last.stemEndY);line.setAttribute('stroke','currentColor');line.setAttribute('stroke-width','3.4');line.setAttribute('stroke-linecap','square');beam.appendChild(line);const extras=Math.min(...group.map(v=>v.glyph.flags));for(let level=1;level<extras;level++){const off=(first.stemDown?-1:1)*level*5,second=document.createElementNS(NS,'line');second.setAttribute('x1',first.stemX);second.setAttribute('x2',last.stemX);second.setAttribute('y1',first.stemEndY+off);second.setAttribute('y2',last.stemEndY+off);second.setAttribute('stroke','currentColor');second.setAttribute('stroke-width','3');beam.appendChild(second)}svg.appendChild(beam)}
for(const syl of p.lyricsDocument?.syllables||[]){const frame=(syl.attachedNoteIds||[]).map(id=>noteById(id,p)).filter(n=>noteView(n)).sort((a,b)=>a.startSample-b.startSample);if(frame.length!==2||noteView(frame[0]).sysAbs!==noteView(frame[1]).sysAbs)continue;const a=frame[0],b=frame[1],x1=noteView(a).x+5,x2=noteView(b).x-5,span=x2-x1;if(span<5)continue;const tied=false,side=noteView(a).stemDown&&noteView(b).stemDown?-1:noteView(a).stemDown===noteView(b).stemDown?1:-1,y1=noteView(a).y+side*7,y2=noteView(b).y+side*7,lift=Math.min(9,Math.max(4,span*.12)),c1y=y1+(y2-y1)*.33+side*lift,c2y=y1+(y2-y1)*.67+side*lift,path=document.createElementNS(NS,'path');path.dataset.scoreSystem=String(noteView(a).sysAbs);path.setAttribute('d',`M ${x1} ${y1} C ${x1+span*.33} ${c1y} ${x1+span*.67} ${c2y} ${x2} ${y2}`);path.setAttribute('class',(tied?'melisma-tie':'melisma-slur')+(isActive(a)||isActive(b)?' active':'')+(syl.id===state.selectedLyricId?' lyric-selected':''));path.dataset.noteIds=frame.map(note=>note.id).join(' ');path.setAttribute('aria-label',tied?'Tie':'Slur for melisma');path.setAttribute('title',tied?'Tied notes share one lyric word':'Slurred notes share one lyric word');svg.appendChild(path)}

renderScoreOverlays(svg,p,measures,w,left,right,systemH,sysStart,sysEnd,mPerSystem);renderA4PageFrames(svg,systems,w,sysStart,sysEnd);
renderRefinedNoteContinuations(svg,p,measures,w,left,right,mPerSystem,sysStart,sysEnd,keyInfo);renderExplicitTiePairs(svg,p);const engravingScale=Math.max(.5,Math.min(1.25,Number(state.scoreScale)||.9)),pageLayers=groupScoreContentByPage(svg,{width:w,left,scale:engravingScale,systems});
if(state.previewMidi!=null&&noteView(getNote())){const n=getNote(),v=noteView(n),gh=document.createElementNS(NS,'ellipse');gh.setAttribute('cx',v.x);gh.setAttribute('cy',staffY(state.previewMidi,v.baseY,v.keyInfo));gh.setAttribute('rx','8');gh.setAttribute('ry','6');gh.setAttribute('class','ghost-head');const group=pageLayers.get(state.viewMode==='all'?Math.floor((v.sysAbs||0)/pageSize):page);group?.appendChild(gh)}const ph=document.createElementNS(NS,'line');ph.id='scorePlayhead';ph.setAttribute('class','playhead');const bg=document.createElementNS(NS,'rect');bg.id='scorePlayBg';bg.setAttribute('class','playhead-bg');const visibleTarget=scoreTargetAtTime(audio.currentTime,measures);const playPage=state.viewMode==='all'?(visibleTarget?.page||0):page,playLayer=pageLayers.get(playPage)||pageLayers.values().next().value;if(playLayer){playLayer.appendChild(ph);playLayer.insertBefore(bg,playLayer.firstChild)}updatePlayhead()}
function renderExplicitTiePairs(svg,p){const notes=new Map((p.notes||[]).map(note=>[note.id,note])),pairs=p.project?.notationOverrides?.tiePairs||[];for(const pair of pairs){const from=notes.get(pair.fromNoteId),to=notes.get(pair.toNoteId),a=noteView(from),b=noteView(to);if(!from||!to||from.midi!==to.midi||!a||!b||a.sysAbs!==b.sysAbs)continue;const x1=a.x+6,x2=b.x-6,span=x2-x1;if(span<8)continue;const side=a.stemDown?-1:1,y1=a.y+side*7,y2=b.y+side*7,lift=Math.max(4,Math.min(10,span*.12)),path=document.createElementNS(NS,'path');path.dataset.scoreSystem=String(a.sysAbs);path.dataset.noteIds=`${from.id} ${to.id}`;path.setAttribute('d',`M ${x1} ${y1} C ${x1+span*.3} ${y1+side*lift} ${x1+span*.7} ${y2+side*lift} ${x2} ${y2}`);path.setAttribute('class','manual-tie'+(isActive(from)||isActive(to)?' active':''));path.setAttribute('aria-label','Explicit tie between equal pitches');svg.appendChild(path)}}
function startDragNote(n,e){e.stopPropagation();state.dragNote=n;state.dragStartX=e.clientX;state.dragStartSample=n.startSample;window.addEventListener('mousemove',onDragNote);window.addEventListener('mouseup',endDragNote);}
function onDragNote(e){if(!state.dragNote)return;const dx=e.clientX-state.dragStartX;const p=state.project;const sr=p.source.sampleRate;const svgW=900-42-24;const measures=buildMeasures(p);const startTime=sampleToTime(p,state.dragStartSample);const pxPerSec=svgW/Math.max(.001,scoreTimelineDuration(p)||1);const newTime=Math.max(0,startTime+dx/pxPerSec);const newStart=timeToSample(p,newTime);state.dragNote.startSample=newStart;state.dragNote.endSample=newStart+(state.dragNote.endSample-state.dragStartSample);state.dragNote.source='USER_EDIT';renderScore();}
function endDragNote(){if(state.dragNote){pushCommand('Move note',()=>{});}state.dragNote=null;window.removeEventListener('mousemove',onDragNote);window.removeEventListener('mouseup',endDragNote);renderScore();}
function isActive(n){if(!state.project)return false;const s=scoreSampleAtAudioTime(audio.currentTime);return s>=n.startSample&&s<n.endSample}
function attachDurationHandle(n,g){
  if(state.editorMode!=='edit'||!noteView(n)||!state.project)return;
  g.querySelector('.duration-guide')?.remove();g.querySelector('.duration-handle')?.remove();
  const p=state.project,{w,left,right,mPerSystem}=scoreLayout(),measures=buildMeasures(p),x=noteView(n).x,y=noteView(n).y;
  const endX=sampleToX(p.source.sampleRate,n.endSample,measures,w,left,right,mPerSystem);
  const guide=document.createElementNS(NS,'line');guide.setAttribute('x1',x+8);guide.setAttribute('x2',endX);guide.setAttribute('y1',y+9);guide.setAttribute('y2',y+9);guide.setAttribute('class','duration-guide');g.appendChild(guide);
  const handle=document.createElementNS(NS,'rect');handle.setAttribute('x',endX-4);handle.setAttribute('y',y+5);handle.setAttribute('width',8);handle.setAttribute('height',8);handle.setAttribute('rx',2);handle.setAttribute('class','duration-handle');handle.setAttribute('aria-label','Resize note duration');handle.addEventListener('mousedown',ev=>{ev.stopPropagation();startDragNote(n,ev,'resize')});g.appendChild(handle);
}
function selectNote(id){
  const svg=$('#scoreSvg');
  svg?.querySelectorAll('g.note.selected').forEach(g=>{g.classList.remove('selected');g.querySelector('.duration-guide')?.remove();g.querySelector('.duration-handle')?.remove()});
  state.selectedId=id;state.previewMidi=null;svg?.querySelector('.ghost-head')?.remove();
  const n=getNote(id),g=svg?.querySelector(`g.note[data-id="${id}"]`);
  if(g){g.classList.add('selected');attachDurationHandle(n,g)}
   updatePianoKeyboard();updateAudioFlowSelection();
}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}

function openPiano(x,y,n){state.previewOctave=Math.floor(n.midi/12)-1;state.previewMidi=null;$('#ctxCurrent').textContent=noteName(n.midi);$('#octLabel').textContent=state.previewOctave;$('#candidateText').textContent=`Current ${noteName(n.midi)} · select a key to preview`;$('#confirmPitch').disabled=true;buildPiano();const c=$('#noteContext');c.style.display='block';const W=350,H=286;c.style.left=Math.min(innerWidth-W-10,Math.max(10,x))+'px';c.style.top=Math.min(innerHeight-H-95,Math.max(58,y))+'px';updateInspectorPlayback(!audio.paused?state.project?.notes.find(note=>isActive(note))||null:null)}
function closePiano(){state.previewMidi=null;$('#noteContext').style.display='none';renderScore()}
function buildPiano(){const p=$('#piano');p.innerHTML='<div class="white-keys"></div>';const whites=p.firstChild,playing=!audio.paused?state.project?.notes.find(note=>isActive(note))?.midi??null:null;whiteSemis.forEach(semi=>{const m=(state.previewOctave+1)*12+semi,k=document.createElement('button');k.className='key white'+(state.previewMidi===m?' sel':'')+(playing===m?' playing':'');k.dataset.midi=String(m);k.textContent=midiNames[semi];k.onclick=()=>previewPitch(m);whites.appendChild(k)});blackDefs.forEach(d=>{const m=(state.previewOctave+1)*12+d.s,k=document.createElement('button');k.className='black-key'+(state.previewMidi===m?' sel':'')+(playing===m?' playing':'');k.dataset.midi=String(m);k.style.left=d.left+'%';k.textContent=midiNames[d.s];k.onclick=()=>previewPitch(m);p.appendChild(k)})}
function previewPitch(m){state.previewMidi=m;buildPiano();const n=getNote();$('#candidateText').textContent=`${noteName(n.midi)} → ${noteName(m)} · preview only`;$('#confirmPitch').disabled=false;playTone(m,.38);renderScore()}
function playTone(m,d=.35,delay=0){const ac=getAudioCtx(),o=ac.createOscillator(),g=ac.createGain();o.type='sine';o.frequency.value=freq(m);g.gain.setValueAtTime(.0001,ac.currentTime+delay);g.gain.exponentialRampToValueAtTime(.12,ac.currentTime+delay+.01);g.gain.exponentialRampToValueAtTime(.0001,ac.currentTime+delay+d);o.connect(g).connect(ac.destination);o.start(ac.currentTime+delay);o.stop(ac.currentTime+delay+d+.02)}
function renderPianoKeyboard(){
  const host=$('#pianoKeyboard');if(!host||host.dataset.ready)return;host.dataset.ready='1';
  const whites=document.createElement('div');whites.className='kb-whites';host.appendChild(whites);let whiteIndex=0;
  for(let midi=48;midi<=108;midi++){
    const pc=midi%12,isWhite=[0,2,4,5,7,9,11].includes(pc),name=noteName(midi);
    if(isWhite){const key=document.createElement('button');key.type='button';key.className='kb-white';key.dataset.midi=midi;key.title=name;key.setAttribute('aria-label','Play '+name);if(pc===0){const label=document.createElement('span');label.textContent=name;key.appendChild(label)}key.onclick=()=>playTone(midi,.48);whites.appendChild(key);whiteIndex++}
    else{const key=document.createElement('button');key.type='button';key.className='kb-black';key.dataset.midi=midi;key.title=name;key.setAttribute('aria-label','Play '+name);key.style.left=`${((whiteIndex-.32)/36)*100}%`;key.style.width=`${(.64/36)*100}%`;key.onclick=()=>playTone(midi,.48);host.appendChild(key)}
  }
  updatePianoKeyboard();
}
function updatePianoKeyboard(activeMidi=null){const selected=getNote()?.midi;document.querySelectorAll('#pianoKeyboard [data-midi]').forEach(key=>{const midi=+key.dataset.midi;key.classList.toggle('sel',midi===selected);key.classList.toggle('playing',midi===activeMidi)})}
renderPianoKeyboard();
let sharedAC=null;function getAudioCtx(){if(!sharedAC)sharedAC=new (window.AudioContext||window.webkitAudioContext)();if(sharedAC.state==='suspended')sharedAC.resume();return sharedAC}
function auditionOriginal(n=getNote()){if(!n)return;const sr=state.project.source.sampleRate,start=Math.max(0,audioTimeAtScoreSample(n.startSample)-.18),end=Math.min(state.project.source.duration,audioTimeAtScoreSample(n.endSample)+.25);audio.currentTime=start;audio.play();setTimeout(()=>{if(audio.currentTime<end+.1)audio.pause()},Math.max(100,(end-start)*1000))}
function auditionTogether(){const n=getNote();if(!n||state.previewMidi==null)return;auditionOriginal(n);setTimeout(()=>playTone(state.previewMidi,Math.max(.25,(n.endSample-n.startSample)/state.project.source.sampleRate)),80)}
function confirmPitch(){const n=getNote();if(!n||state.previewMidi==null)return;const m=state.previewMidi;pushCommand(`Change ${noteName(n.midi)} to ${noteName(m)}`,()=>{n.midi=m;n.source='USER_EDIT';n.confidence=1});closePiano();toast('Pitch confirmed')}
function splitNote(){const n=getNote();if(!n)return;pushCommand('Split note',()=>{const mid=Math.round((n.startSample+n.endSample)/2),copy={...deepCopy(n),id:uuid(),startSample:mid,source:'USER_EDIT'};n.endSample=mid;n.source='USER_EDIT';const i=state.project.notes.indexOf(n);state.project.notes.splice(i+1,0,copy);const syl=n.lyricSyllableId?getSyllable(n.lyricSyllableId):null;if(syl&&(syl.attachedNoteIds||[]).length<2)syl.attachedNoteIds.push(copy.id);else{copy.lyricSyllableId=null;copy.lyric=''}repairLyricCoverage(state.project,state.project.lyricsDocument);syncCanonicalLyricsFromDoc()});closePiano()}
function mergeNext(){const n=getNote();if(!n)return;const i=state.project.notes.indexOf(n),next=state.project.notes[i+1];if(!next)return toast('No next note');if(n.lyricSyllableId&&next.lyricSyllableId&&n.lyricSyllableId!==next.lyricSyllableId)return toast('Hai notes thuộc hai word khác nhau; hãy sửa lyric frame trước khi gộp');pushCommand('Merge notes',()=>{const nextSyl=next.lyricSyllableId?getSyllable(next.lyricSyllableId):null,syl=n.lyricSyllableId?getSyllable(n.lyricSyllableId):null;if(nextSyl)nextSyl.attachedNoteIds=(nextSyl.attachedNoteIds||[]).filter(id=>id!==next.id);if(nextSyl&&!syl){next.lyricSyllableId=null;n.lyricSyllableId=nextSyl.id;n.lyric=nextSyl.text;nextSyl.attachedNoteIds=[...(nextSyl.attachedNoteIds||[]).filter(id=>id!==next.id),n.id]}n.endSample=Math.max(n.endSample,next.endSample);n.confidence=Math.min(n.confidence,next.confidence);n.source='USER_EDIT';state.project.notes.splice(i+1,1);repairLyricCoverage(state.project,state.project.lyricsDocument);syncCanonicalLyricsFromDoc()});closePiano()}
function duplicateNote(){
  const n=getNote(),p=state.project;if(!n||!p)return;
  const syllables=lyricSyllablesForNote(n),frames=syllables.map(s=>({s,notes:lyricFrameNotes(s)}));
  if(!frames.length){toast('Cannot duplicate this note: attach a canonical lyric word first.');return}
  if(frames.some(x=>x.notes.length>=2)){toast('This lyric already spans two notes. Choose a one-note word to duplicate as a melisma.');return}
  const sorted=[...p.notes].sort((a,b)=>a.startSample-b.startSample),index=sorted.findIndex(note=>note.id===n.id),next=sorted.slice(index+1).find(note=>note.startSample>=n.endSample),audioEnd=Math.round(scoreTimelineDuration(p)*(p.source.sampleRate||44100)),originalDuration=n.endSample-n.startSample,availableEnd=Math.min(audioEnd,next?.startSample??audioEnd),endSample=Math.min(n.endSample+originalDuration,availableEnd);
  if(endSample-n.endSample<Math.round((p.source.sampleRate||44100)*.06)){toast('There is no clear gap after this note. Shorten or move the next note first.');return}
  const copy={...deepCopy(n),id:uuid(),startSample:n.endSample,endSample,lyric:n.lyric||'',lyricSyllableId:null,lyricSyllableIds:[],source:'USER_EDIT'};
  pushCommand('Duplicate note as melisma',()=>{
    p.notes.push(copy);p.notes.sort((a,b)=>a.startSample-b.startSample);
    for(const {s} of frames){s.attachedNoteIds=[...new Set([...(s.attachedNoteIds||[]),copy.id])].sort((a,b)=>p.notes.findIndex(note=>note.id===a)-p.notes.findIndex(note=>note.id===b));s.source='USER_EDIT';s.needs_review=false;s.frameEndSample=endSample}
    state.selectedId=copy.id;syncCanonicalLyricsFromDoc(p);syncSectionTimeline(p,p.lyricsDocument);
  });closePiano();toast(`Duplicated ${noteName(n.midi)} and linked it to ${syllables.map(s=>`“${s.text}”`).join(', ')} as a two-note lyric frame`)
}
function deleteSelected(){const n=getNote();if(!n)return;pushCommand('Delete note',()=>{if(state.project.lyricsDocument)for(const syl of state.project.lyricsDocument.syllables)syl.attachedNoteIds=(syl.attachedNoteIds||[]).filter(id=>id!==n.id);state.project.notes=state.project.notes.filter(x=>x.id!==n.id);state.selectedId=null;repairLyricCoverage(state.project,state.project.lyricsDocument);syncCanonicalLyricsFromDoc()});closePiano()}
function addNote(){if(!state.project)return toast('Open audio first');const sr=state.project.source.sampleRate,sel=getNote(),start=sel?sel.endSample:scoreSampleAtAudioTime(audio.currentTime),dur=Math.round((60/bpm()/2)*sr),m=sel?.midi||60,id=uuid();pushCommand('Insert note',()=>{state.project.notes.push({id,startSample:start,endSample:Math.min(scoreTimelineDuration(state.project)*sr,start+dur),midi:m,confidence:1,lyric:'',lyricSyllableId:null,lyricSyllableIds:[],source:'USER_EDIT'});state.project.notes.sort((a,b)=>a.startSample-b.startSample);state.selectedId=id;if(state.project.lyricsDocument){repairLyricCoverage(state.project,state.project.lyricsDocument);syncCanonicalLyricsFromDoc()}});const n=getNote(id);if(n)setTimeout(()=>openPiano(innerWidth/2,innerHeight/2,n),20)}
function scoreScalePitchClasses(){
  const key=String(state.project?.project?.key||state.project?.analysis?.key||'C').trim();
  const root=(key.match(/^([A-G](?:#|b)?)/i)||[])[1]||'C',minor=/(m|minor|thứ)$/i.test(key);
  const roots={C:0,'C#':1,Db:1,D:2,'D#':3,Eb:3,E:4,F:5,'F#':6,Gb:6,G:7,'G#':8,Ab:8,A:9,'A#':10,Bb:10,B:11};
  const tonic=roots[root]??0,steps=minor?[0,2,3,5,7,8,10]:[0,2,4,5,7,9,11];
  return new Set(steps.map(x=>(tonic+x)%12));
}
function nearestStaffPitch(y,baseY,keyInfo=keySignatureInfo()){
  const scale=scoreScalePitchClasses(),near=getNote()?.midi??60;
  return Array.from({length:88},(_,i)=>i+21).sort((a,b)=>{
    const da=Math.abs(staffY(a,baseY,keyInfo)-y),db=Math.abs(staffY(b,baseY,keyInfo)-y);
    return da-db||Number(!scale.has(a%12))-Number(!scale.has(b%12))||Math.abs(a-near)-Math.abs(b-near);
  })[0];
}
function addNoteAtScorePoint(event){
  if(!state.project)return;
  const svg=$('#scoreSvg');if(!svg?.getScreenCTM())return;
  const point=svgPointFromClient(svg,event.clientX,event.clientY);
  const p=state.project,{w,left,right,systemH,mPerSystem}=scoreLayout();
  if(point.x<left||point.x>w-right)return;
  const systemStart=state.viewMode==='all'?0:(state.page||0)*(state.pageSize||8),systemEnd=Math.min((state._systemTopOffsets?.length||1)-1,systemStart+(state.viewMode==='all'?(state._systemTopOffsets?.length||1):state.pageSize||8)),systemAbs=systemAtViewY(point.y,systemStart,systemEnd);if(systemAbs<0)return;const systemTop=ScoreLayoutEngine.SYSTEM_TOP+systemTopOffset(systemAbs,systemStart),staffOffset=state._systemLaneLayouts?.[systemAbs]?.staffOffset??50,localY=point.y-(systemTop+staffOffset);
  if(localY< -4||localY>55)return;
  const measures=buildMeasures(p),firstIndex=scoreSystemRange(systemAbs).start;if(firstIndex>=measures.length)return;
  const count=scoreSystemRange(systemAbs).end-firstIndex,slots=state._scoreTimeWarp?.systems?.get(systemAbs)?.slots||[],column=Math.max(0,Math.min(count-1,ScoreLayoutEngine.measureIndexAtX(slots,point.x))),mi=firstIndex+column,measure=measures[mi];
  const sr=p.source.sampleRate||44100,startSample=scoreXToSample(point.x,measure.startSample,measures,w,left,right,mPerSystem);
  if(startSample>=Math.round(scoreTimelineDuration(p)*sr))return;
  const baseY=systemTop+staffOffset+24,midi=nearestStaffPitch(point.y,baseY,keySignatureInfo(p)),id=uuid();
  const duration=Math.max(1,Math.round(sr*60/Math.max(20,bpmAtSample(p,startSample)))),endSample=Math.min(Math.round(scoreTimelineDuration(p)*sr),startSample+duration);
  if(endSample<=startSample)return;
  pushCommand('Insert note at score position',()=>{
    p.notes.push({id,startSample,endSample,midi,confidence:1,lyric:'',lyricSyllableId:null,lyricSyllableIds:[],source:'USER_EDIT'});
    p.notes.sort((a,b)=>a.startSample-b.startSample);state.selectedId=id;
    if(p.lyricsDocument){repairLyricCoverage(p,p.lyricsDocument);syncCanonicalLyricsFromDoc(p)}
  });
  toast(`Note ${noteName(midi)} added · drag to adjust pitch/time; use the edge handle for duration`);
}

 function scoreTargetAtTime(time,measures=buildMeasures(state.project),layout=scoreLayout()){const p=state.project;if(!p||!measures.length)return null;const sr=p.source.sampleRate||44100,sample=Math.max(0,Math.min(Math.round(scoreTimelineDuration(p)*sr),Math.round(Math.max(0,time)*sr))),mi=measureIndexAtSample(sample,measures),sys=scoreSystemForMeasure(mi),size=state.pageSize||8;return{sample,measureIndex:mi,system:sys,page:Math.floor(sys/size),localSystem:state.viewMode==='all'?sys:sys-Math.floor(sys/size)*size,measures}}
 function scoreVoiceSampleAtTime(time){
  const p=state.project,notes=p?.notes;if(!p||!notes?.length)return null;
  let ordered=state._voiceNoteIntervals;
  if(state._voiceIntervalProject!==p||state._voiceIntervalRevision!==p.revision){
    ordered=notes.map(note=>{const start=Math.max(0,Number(note.startSample)||0);return{start,end:Math.max(start,Number(note.endSample)||start)}}).sort((a,b)=>a.start-b.start);let maxEnd=0;ordered=ordered.map(interval=>{maxEnd=Math.max(maxEnd,interval.end);return{...interval,prefixEnd:maxEnd}});
    state._voiceIntervalProject=p;state._voiceIntervalRevision=p.revision;state._voiceNoteIntervals=ordered;
  }
  const sr=p.source.sampleRate||44100,sample=Math.min(Math.round(scoreTimelineDuration(p)*sr),scoreSampleAtAudioTime(time,p));
   let lo=0,hi=ordered.length;while(lo<hi){const mid=(lo+hi)>>1;if(ordered[mid].start<=sample)lo=mid+1;else hi=mid}const previous=lo?ordered[lo-1].prefixEnd:null;if(previous!=null&&sample<previous)return sample;if(lo>=ordered.length)return previous;const next=ordered[lo];if(previous==null)return ordered[0].start;return next.start-previous<=sr*.12?sample:previous;
}
 function syncScoreTarget(target,{force=false,scroll=false}={}){
   if(!target)return null;
  const follow=force||$('#followToggle')?.checked;if(!follow)return target;
  let pageChanged=false;if(state.viewMode!=='all'&&state.page!==target.page){state.page=target.page;renderScore();renderPageFoot();pageChanged=true}
  if(scroll&&(pageChanged||state._followSystem!==target.system)){
    const shell=$('#scoreShell'),svg=$('#scoreSvg');if(shell&&svg){const shellRect=shell.getBoundingClientRect(),svgRect=svg.getBoundingClientRect(),scale=svgRect.height/Math.max(1,+svg.dataset.height||1),staffTop=ScoreLayoutEngine.SYSTEM_TOP+systemTopOffset(target.system,state.viewMode==='all'?0:(state.page||0)*(state.pageSize||8))+(state._systemLaneLayouts?.[target.system]?.staffOffset||50),pageOrigin=state.viewMode==='all'?(state._pageGeometry?.pageStarts?.[target.page]||0):0,scaledStaffTop=pageOrigin+(staffTop-pageOrigin)*(state.scoreScale||.9),top=shell.scrollTop+svgRect.top-shellRect.top+scaledStaffTop*scale-shell.clientHeight*.32;shell.scrollTo({top:Math.max(0,top),behavior:pageChanged?'auto':'smooth'})}
    state._followSystem=target.system;
  }
  return target;
}
 function syncScoreToTime(time,options={}){const p=state.project,sr=p?.source?.sampleRate||44100,visualSample=scoreVoiceSampleAtTime(time),target=visualSample==null?null:scoreTargetAtTime(visualSample/sr);return syncScoreTarget(target,options)}
 function updatePlayhead(frame=null){
  const p=state.project,ph=$('#scorePlayhead'),bg=$('#scorePlayBg'),svg=$('#scoreSvg');
  if(!p){if(ph)ph.style.display='none';if(bg)bg.style.display='none';return}
   const t=frame?.time??audio.currentTime,sr=p.source.sampleRate||44100,visualSample=frame?frame.visualSample:scoreVoiceSampleAtTime(t),target=frame?frame.target:(visualSample==null?null:scoreTargetAtTime(visualSample/sr));
   if(target&&ph&&bg&&svg){
      const layout=frame?.layout||scoreLayout(),ranges=scoreSystemRanges(target.measures.length),sysStart=state.viewMode==='all'?0:state.page*(state.pageSize||8),sysEnd=state.viewMode==='all'?ranges.length:sysStart+(state.pageSize||8),visible=target.system>=sysStart&&target.system<sysEnd;
     if(visible){const{w,left,right}=layout,x=sampleToX(sr,visualSample,target.measures,w,left,right,layout.mPerSystem),systemTop=ScoreLayoutEngine.SYSTEM_TOP+systemTopOffset(target.system,sysStart),staffTop=systemTop+(state._systemLaneLayouts?.[target.system]?.staffOffset||50),targetPage=state.viewMode==='all'?target.page:state._page,targetLayer=svg.querySelector(`.score-page-content[data-page="${targetPage}"]`);if(targetLayer){if(bg.parentElement!==targetLayer)targetLayer.insertBefore(bg,targetLayer.firstChild);if(ph.parentElement!==targetLayer)targetLayer.appendChild(ph)}ph.style.display='';bg.style.display='';ph.setAttribute('x1',x);ph.setAttribute('x2',x);ph.setAttribute('y1',staffTop-1);ph.setAttribute('y2',staffTop+49);bg.setAttribute('x',x-7);bg.setAttribute('y',staffTop-2);bg.setAttribute('width','14');bg.setAttribute('height','52')}
    else{ph.style.display='none';bg.style.display='none'}
  }else{if(ph)ph.style.display='none';if(bg)bg.style.display='none'}
  const pct=Math.max(0,Math.min(100,t/Math.max(.001,p.source.duration)*100)),marker=$('#waveMarker');if(marker)marker.style.left=pct+'%';const wp=$('#waveProgress');if(wp)wp.style.width=pct+'%';const seek=$('#seek'),timeText=$('#timeText');if(seek&&document.activeElement!==seek)seek.value=t;if(timeText)timeText.textContent=fmtTime(t);updateAudioFlowPlayhead(t);
}
function updateLyricsChipPlayback(active){document.querySelectorAll('.lyric-edit-chip.playing').forEach(chip=>chip.classList.remove('playing'));if(!active)return;for(const syl of lyricSyllablesForNote(active))document.querySelector(`.lyric-edit-chip[data-syllable-id="${syl.id}"]`)?.classList.add('playing')}
function updateInspectorPlayback(active){const piano=$('#piano'),status=$('#ctxPlaying'),label=$('#ctxPlayingLabel'),jump=$('#ctxJumpPlaying'),midi=active?.midi??null;if(piano)for(const key of piano.querySelectorAll('[data-midi]'))key.classList.toggle('playing',midi!=null&&+key.dataset.midi===midi);if(!status||$('#noteContext')?.style.display!=='block')return;if(!active){status.hidden=true;return}const playingOctave=Math.floor(active.midi/12)-1,inRange=playingOctave===state.previewOctave;if(label)label.textContent=`Playing ${noteName(active.midi)}${inRange?'':` · outside octave ${state.previewOctave}`}`;if(jump)jump.hidden=inRange;status.hidden=false}
 function updateActiveEngraving(active,playing){const svg=$('#scoreSvg'),activeId=playing?active?.id:null,previousId=state._activeEngravingId;if(previousId&&previousId!==activeId){const previous=CSS.escape(previousId);svg.querySelector('.note[data-id="'+previous+'"]')?.classList.remove('active');svg.querySelectorAll('.beam-group[data-note-ids~="'+previous+'"],.melisma-tie[data-note-ids~="'+previous+'"],.melisma-slur[data-note-ids~="'+previous+'"]').forEach(el=>el.classList.remove('active'))}if(activeId&&activeId!==previousId){const current=CSS.escape(activeId);svg.querySelector('.note[data-id="'+current+'"]')?.classList.add('active');svg.querySelectorAll('.beam-group[data-note-ids~="'+current+'"],.melisma-tie[data-note-ids~="'+current+'"],.melisma-slur[data-note-ids~="'+current+'"]').forEach(el=>el.classList.add('active'))}state._activeEngravingId=activeId}
 function tick(){if(state.project){const time=audio.currentTime,sr=state.project.source.sampleRate||44100,visualSample=scoreVoiceSampleAtTime(time),layout=scoreLayout(),target=visualSample==null?null:scoreTargetAtTime(visualSample/sr,buildMeasures(state.project),layout),frame={time,visualSample,target,layout};if(!audio.paused&&$('#followToggle')?.checked)syncScoreTarget(target,{scroll:true});updatePlayhead(frame);const sample=scoreSampleAtAudioTime(time,state.project),active=state.project.notes.find(n=>sample>=n.startSample&&sample<n.endSample),playing=!audio.paused&&!audio.ended;if(active?.id!==tick.last||playing!==tick.lastPlaying||state._activeEngravingDirty){if(state._activeEngravingDirty)state._activeEngravingId=null;updateActiveEngraving(active,playing);state._activeEngravingDirty=false;tick.last=active?.id||null;tick.lastPlaying=playing;updatePianoKeyboard(active?.midi??null);updateInspectorPlayback(playing?active||null:null);updateLyricsChipPlayback(playing?active||null:null)}}requestAnimationFrame(tick)}
function setPlayUI(playing){const b=$('#playBtn');if(!b)return;b.classList.toggle('playing',playing);b.setAttribute('aria-label',playing?'Pause':'Play');b.title=playing?'Pause':'Play'}
function togglePlay(){if(!state.project)return toast('Open audio first');if(audio.paused){syncScoreToTime(audio.currentTime,{force:true,scroll:true});audio.playbackRate=+$('#speedSelect').value;audio.play();setPlayUI(true);if($('#synthToggle').checked)startSynthScheduler()}else{audio.pause();setPlayUI(false);stopSynth()}}
function startSynthScheduler(){stopSynth();state.lastScheduled=audio.currentTime;state.scheduler=setInterval(scheduleSynth,450);scheduleSynth()}
function scheduleSynth(){if(audio.paused||!state.project)return;const ac=getAudioCtx(),from=state.lastScheduled,to=Math.min(state.project.source.duration,audio.currentTime+3);for(const n of state.project.notes){const ns=audioTimeAtScoreSample(n.startSample),ne=audioTimeAtScoreSample(n.endSample);if(ns>=from&&ns<to){const delay=Math.max(.01,ns-audio.currentTime),dur=Math.max(.04,(ne-ns)/audio.playbackRate),o=ac.createOscillator(),g=ac.createGain();o.type='sine';o.frequency.value=freq(n.midi);g.gain.setValueAtTime(.0001,ac.currentTime+delay);g.gain.exponentialRampToValueAtTime(.045,ac.currentTime+delay+.008);g.gain.exponentialRampToValueAtTime(.0001,ac.currentTime+delay+dur);o.connect(g).connect(ac.destination);o.start(ac.currentTime+delay);o.stop(ac.currentTime+delay+dur+.02);state.synthNodes.push(o)}}state.lastScheduled=to}
function stopSynth(){if(state.scheduler)clearInterval(state.scheduler);state.scheduler=null;for(const o of state.synthNodes){try{o.stop()}catch{}}state.synthNodes=[]}
function drawWave(){
 const base=$('#waveCanvas'),played=$('#waveCanvasPlayed');if(!base)return;
 const shell=$('#waveShell');const cssW=Math.max(760,Math.round(shell?.clientWidth||1100)),cssH=58,dpr=Math.min(2,window.devicePixelRatio||1);
 [base,played].filter(Boolean).forEach(c=>{c.width=Math.round(cssW*dpr);c.height=Math.round(cssH*dpr);c.style.width=cssW+'px';c.style.height=cssH+'px'});
 if(!state.audioBuffer){[base,played].filter(Boolean).forEach(c=>c.getContext('2d').clearRect(0,0,c.width,c.height));return}
 const d=state.audioBuffer.getChannelData(0),bars=Math.max(180,Math.floor(cssW/3.2)),step=Math.max(1,Math.floor(d.length/bars));
 function paint(canvas,color){if(!canvas)return;const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,cssW,cssH);ctx.lineCap='round';ctx.strokeStyle=color;ctx.lineWidth=1.45;const mid=cssH/2;
   for(let x=0;x<bars;x++){let peak=0;const st=x*step,en=Math.min(d.length,st+step);for(let i=st;i<en;i+=Math.max(1,Math.floor(step/28))){const v=Math.abs(d[i]);if(v>peak)peak=v}const h=Math.max(2,Math.pow(peak,.62)*(cssH*.46));const px=(x/(bars-1))*cssW;ctx.beginPath();ctx.moveTo(px,mid-h);ctx.lineTo(px,mid+h);ctx.stroke()}}
 paint(base,'rgba(190,198,210,.42)');paint(played,'#ff6b35');
}

function crossModalCacheKey(){
  const p=state.project;if(!p||!state.audioBlob)return'';
  const sr=Number(p.source?.sampleRate)||44100;
  const noteKey=(p.notes||[]).map(n=>`${n.id}:${n.startSample}:${n.endSample}:${n.midi}`).join('|');
  const lyricKey=(p.lyricsDocument?.syllables||[]).map(s=>`${s.id}:${s.text}:${s.targetSample??''}:${(s.attachedNoteIds||[]).join(',')}`).join('|'),anchorKey=(p.lyricTimingAnchors?.items||[]).map(a=>`${a.lyricIndex}:${a.start}:${a.end}`).join('|');
  return`${p.id||state.activeSession?.id||''}:${p.revision||0}:${state.audioBlob.size}:${p.source?.sha256||''}:${sr}:${scoreAudioOffsetSamples(p)}:${noteKey}:${lyricKey}:${anchorKey}`;
}
function renderCrossModalButtonState(){
  const button=$('#openCrossModalBtn'),status=$('#crossModalStatus');if(!button||!status)return;
  const ready=!!state.audioBlob&&!!state.project?.notes?.length;button.disabled=!ready;
  if(!state.project){status.textContent='Open a session with audio and score notes.';return}
  if(!state.audioBlob){status.textContent='Load the audio input for this session.';return}
  if(!state.project.notes?.length){status.textContent='Add a MIDI guide or score notes first.';return}
  const words=(state.project.lyricsDocument?.syllables||[]).filter(s=>s.kind!=='PLACEHOLDER').length;
  status.textContent=state.crossModalData&&state.crossModalKey===crossModalCacheKey()
    ?`Latest check · ${state.crossModalData.summary?.pitchMatchedNotes||0}/${state.project.notes.length} notes supported · ${words} supplied words`
    :`${state.project.notes.length} canonical notes · ${words} supplied words · read-only comparison`;
}
function crossModalWordsPayload(){
  const p=state.project,sr=Number(p?.source?.sampleRate)||44100,noteById=new Map((p?.notes||[]).map(n=>[n.id,n]));
  const spoken=(p?.lyricsDocument?.syllables||[]).filter(s=>s.kind!=='PLACEHOLDER'),anchors=new Map((p?.lyricTimingAnchors?.items||[]).map(item=>[Number(item.lyricIndex),item]));
  return spoken.map((s,index)=>({
    id:s.id,text:String(s.text||''),noteIds:[...(s.attachedNoteIds||[])],
    start:s.targetSample!=null?Number(s.targetSample)/sr+scoreAudioOffsetSamples(p)/sr:null,
    whisperStart:Number.isFinite(Number(anchors.get(index)?.start))?Number(anchors.get(index).start)+scoreAudioOffsetSamples(p)/sr:null,
    whisperEnd:Number.isFinite(Number(anchors.get(index)?.end))?Number(anchors.get(index).end)+scoreAudioOffsetSamples(p)/sr:null,
    linked:!!(s.attachedNoteIds||[]).some(id=>noteById.has(id)),
  }));
}
function crossModalLyricBarAudit(project=state.project){
  const grid=buildBarGrid(project),bars=grid.bars||[],sr=Number(project?.source?.sampleRate)||44100,offset=scoreAudioOffsetSamples(project)/sr,noteById=new Map((project?.notes||[]).map(note=>[note.id,note])),anchors=new Map((project?.lyricTimingAnchors?.items||[]).map(item=>[Number(item.lyricIndex),item]));
  const words=(project?.lyricsDocument?.syllables||[]).filter(word=>word.kind!=='PLACEHOLDER');
  return words.map((word,index)=>{
    const linkedNotes=(word.attachedNoteIds||[]).map(id=>noteById.get(id)).filter(Boolean).sort((a,b)=>Number(a.startSample)-Number(b.startSample)),anchor=anchors.get(index),rawTarget=word.targetSample!=null&&Number.isFinite(Number(word.targetSample))?Number(word.targetSample):(Number.isFinite(Number(anchor?.start))?Number(anchor.start)*sr:null),targetSample=rawTarget==null?null:Math.round(rawTarget),inGrid=targetSample!=null&&bars.length&&targetSample>=bars[0].startSample&&targetSample<bars.at(-1).endSample,targetBarIndex=inGrid?measureIndexAtSample(targetSample,bars):-1,targetBar=targetBarIndex>=0?bars[targetBarIndex]:null;
    const linkedBarNumbers=[...new Set(linkedNotes.map(note=>measureIndexAtSample(Number(note.startSample),bars)+1).filter(number=>number>0))],sameTargetBar=!!targetBar&&linkedNotes.some(note=>Number(note.startSample)<targetBar.endSample&&Number(note.endSample)>targetBar.startSample);
    const status=!linkedNotes.length?'unlinked':!targetBar?'unknown-target':sameTargetBar?'same-bar':'cross-bar';
    const linkedNote=linkedNotes[0]||null,targetAudioTime=targetSample==null?null:targetSample/sr+offset,linkedAudioTime=linkedNote?Number(linkedNote.startSample)/sr+offset:null;
    return{id:word.id,text:String(word.text||''),status,targetSample,targetBarNumber:targetBar?targetBar.number:null,targetAudioTime,linkedNotes,linkedBarNumbers,linkedAudioTime,midi:linkedNote?Number(linkedNote.midi):null};
  });
}
async function openCrossModalView(force=false){
  if(!state.audioBlob||!state.project?.notes?.length)return toast('Load audio and score notes before opening the cross-modal view');
  const dialog=$('#crossModalDialog');if(!dialog.open)dialog.showModal();
  const isStem=($('#importModeSelect')?.value||state.importMode)==='STEM';$('#crossModalTitle').textContent=isStem?'Vocal stem · bar focus':'Audio evidence · bar focus';
  $('#crossModalSubtitle').textContent=`${isStem?'Vocal stem':'Audio input'} · inspect each bar with pitch spectrum, F0, MIDI, supplied words and chords on one time axis.`;
  const key=crossModalCacheKey();
  if(force||!state.crossModalData||state.crossModalKey!==key)await runCrossModalAnalysis(key);
  else{setCrossModalBar(crossModalBarAtAudioTime(Number(audio.currentTime)||0)+1,false);renderCrossModalBarRuler();drawCrossModalBase();startCrossModalPlaybackOverlay()}
}
async function runCrossModalAnalysis(cacheKey=crossModalCacheKey()){
  const p=state.project;if(!p||!state.audioBlob)return;
  const button=$('#crossModalRerunBtn'),status=$('#crossModalStatus');if(button)button.disabled=true;
  if(status)status.textContent='Reading vocal F0, spectrum and waveform…';
  const hasPreviousMap=!!state.crossModalData;
  if(!hasPreviousMap){
    setCrossModalBar(crossModalBarAtAudioTime(Number(audio.currentTime)||0)+1,false);
    renderCrossModalBarRuler();renderCrossModalLoadingMetrics();renderCrossModalFindings();drawCrossModalBase();startCrossModalPlaybackOverlay();
  }
  setProgress(8,'Cross-checking MIDI against vocal pitch, spectrum and lyrics…');
  try{
    const sr=Number(p.source?.sampleRate)||44100,fd=new FormData();
    fd.append('audio',state.audioBlob,p.source?.name||'vocal-source.wav');
    const audioOffset=scoreAudioOffsetSamples(p)/sr;
    fd.append('canonical_notes',JSON.stringify((p.notes||[]).map(n=>({id:n.id,start:Number(n.startSample)/sr+audioOffset,end:Number(n.endSample)/sr+audioOffset,midi:Number(n.midi)}))));
    fd.append('lyric_words',JSON.stringify(crossModalWordsPayload()));
    const response=await fetch('/api/analyze/cross-modal',{method:'POST',body:fd});
    if(!response.ok){let message=`Cross-modal check failed (HTTP ${response.status})`;try{const j=await response.json(),detail=j.detail;message=typeof detail==='string'?detail:(detail?.message||detail?.detail||message)}catch{}throw new Error(message)}
    const result=await response.json();
    const bytes=Uint8Array.from(atob(result.spectralBandsB64||''),ch=>ch.charCodeAt(0));
    state.crossModalData={...result,_spectral:bytes};state.crossModalKey=cacheKey;
    const currentStart=Number(audio.currentTime)||0;setCrossModalBar(crossModalBarAtAudioTime(currentStart)+1,false);
    renderCrossModalBarRuler();renderCrossModalMetrics();renderCrossModalFindings();drawCrossModalBase();startCrossModalPlaybackOverlay();renderCrossModalButtonState();
    setProgress(100,`Cross-check · ${result.summary?.pitchMatchedNotes||0}/${result.summary?.midiNoteCount||0} MIDI notes have F0 support · ${result.summary?.unlinkedLyrics||0} lyrics without note links`);
  }catch(error){
    console.error(error);if(status)status.textContent=`Check failed · ${error.message||error}`;setProgress(0,`Cross-modal check failed · ${error.message||error}`);
    $('#crossModalMetrics').innerHTML='<span>Could not build the evidence map</span>';
  }finally{if(button)button.disabled=false}
}
function renderCrossModalMetrics(){
  const data=state.crossModalData,summary=data?.summary,node=$('#crossModalMetrics');if(!node||!data)return;
  const lyricAudit=crossModalLyricBarAudit(),words=lyricAudit.length,sameBar=lyricAudit.filter(item=>item.status==='same-bar').length,crossBar=lyricAudit.filter(item=>item.status==='cross-bar').length,unlinked=lyricAudit.filter(item=>item.status==='unlinked').length,unknown=lyricAudit.filter(item=>item.status==='unknown-target').length;
  const matchPct=Math.round(100*(summary?.pitchMatchRate||0));
  const total=summary?.midiNoteCount||0,linkProblems=crossBar+unlinked+unknown;
  node.innerHTML=`<span class="metric metric-accent"><strong>${fmtTime(data.durationSeconds||0)}</strong><span>audio analyzed · ${Number(1/(data.frameStepSeconds||.1)).toFixed(0)} frames/sec</span></span><span class="metric ${matchPct>=75?'metric-good':'metric-warn'}"><strong>${summary?.pitchMatchedNotes||0}/${total} · ${matchPct}%</strong><span>MIDI notes aligned with vocal F0</span></span><span class="metric ${summary?.pitchMismatchNotes?'metric-warn':'metric-good'}"><strong>${summary?.pitchMismatchNotes||0}</strong><span>pitch disagreements</span></span><span class="metric ${summary?.timingMismatchNotes?'metric-warn':'metric-good'}"><strong>${summary?.timingMismatchNotes||0}</strong><span>timing disagreements</span></span><span class="metric ${summary?.lowEvidenceNotes?'metric-warn':'metric-good'}"><strong>${summary?.lowEvidenceNotes||0}</strong><span>notes with weak vocal F0</span></span><span class="metric ${linkProblems?'metric-warn':'metric-good'}"><strong>${sameBar}/${words}</strong><span>word links in target bar · ${crossBar} cross-bar · ${unlinked} unlinked${unknown?` · ${unknown} without target`:''}</span></span>`;
}
function renderCrossModalLoadingMetrics(){
  const grid=buildBarGrid(state.project),notes=state.project?.notes?.length||0,words=(state.project?.lyricsDocument?.syllables||[]).filter(word=>word.kind!=='PLACEHOLDER').length,node=$('#crossModalMetrics');if(!node)return;
  const expected=grid.expectedBars&&grid.expectedBars!==grid.observedBars?`${grid.observedBars} observed · ${grid.expectedBars} expected`:`${grid.observedBars} observed`;
  node.innerHTML=`<span class="metric metric-accent"><strong>${expected}</strong><span>score grid</span></span><span class="metric"><strong>${notes}</strong><span>MIDI notes mapped</span></span><span class="metric"><strong>${words}</strong><span>supplied words mapped</span></span><span class="metric metric-warn" role="status" aria-live="polite"><strong>Loading</strong><span>vocal spectrum · F0 · RMS</span></span>`;
}
function renderCrossModalFindings(){
  const data=state.crossModalData,host=$('#crossModalFindings'),count=$('#crossModalFindingCount');if(!host||!count)return;host.replaceChildren();
  const lyricFindings=crossModalLyricBarAudit().filter(item=>item.status==='cross-bar'||item.status==='unlinked'||item.status==='unknown-target').map(item=>({...item,evidence:'lyrics',findingType:'lyric-link',start:item.targetAudioTime??item.linkedAudioTime??0,words:[item.text],reason:item.status==='cross-bar'?`target bar ${item.targetBarNumber} → note bar ${item.linkedBarNumbers.join(', ')}`:item.status==='unlinked'?'no linked MIDI note':'word target unavailable'}));
  const all=[...(data?.midiNotes||[]).filter(n=>n.evidence!=='matched'||!n.words?.length),...lyricFindings].sort((a,b)=>Number(a.start)-Number(b.start));
  const categoryOf=item=>item.findingType==='lyric-link'?'lyrics':(item.words?.length?item.evidence:'lyrics');
  const counts={all:all.length,'pitch-mismatch':0,'timing-mismatch':0,'low-voicing':0,lyrics:0};
  for(const item of all){const category=categoryOf(item);if(Object.hasOwn(counts,category))counts[category]++}
  for(const [id,value] of Object.entries({all:'#crossFilterAllCount','pitch-mismatch':'#crossFilterPitchCount','timing-mismatch':'#crossFilterTimingCount','low-voicing':'#crossFilterVoiceCount',lyrics:'#crossFilterLyricsCount'})){const node=$(value);if(node)node.textContent=String(counts[id]||0)}
  $('#crossModalFilters')?.querySelectorAll('[data-cross-filter]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.crossFilter===(state.crossModalFilter||'all'))));
  if(!data){count.textContent='Waiting for analysis';const waiting=document.createElement('div');waiting.className='small';waiting.textContent='MIDI, words and chords are shown in the bar map while vocal evidence loads.';host.appendChild(waiting);return}
  const filter=state.crossModalFilter||'all',filtered=filter==='all'?all:all.filter(item=>categoryOf(item)===filter),limit=state.crossModalFindingLimit||24;
  count.textContent=filter==='all'?`${all.length} to review`:`${filtered.length} ${filter==='lyrics'?'lyric links':filter==='low-voicing'?'weak F0':filter==='timing-mismatch'?'timing':'pitch'}`;
  if(!filtered.length){const empty=document.createElement('div');empty.className='small';empty.textContent=filter==='all'?'No note disagreements or unlinked lyrics in this pass.':'No findings in this category.';host.appendChild(empty);$('#crossModalMoreBtn').hidden=true;return}
  for(const item of filtered.slice(0,limit)){
    const category=categoryOf(item);
    const row=document.createElement('button');row.type='button';row.className='cross-finding';const time=document.createElement('time');time.textContent=fmtTime(item.start||0);const label=document.createElement('b');label.textContent=`${(item.words||[]).join(' · ')||'No lyric link'}${item.midi!=null&&Number.isFinite(Number(item.midi))?` · ${noteName(item.midi)}`:''}`;const reason=document.createElement('em');reason.textContent=item.reason||(category==='lyrics'?'no lyric':category==='low-voicing'?'weak F0':category==='timing-mismatch'?'timing':'pitch');row.append(time,label,reason);row.onclick=()=>{audio.currentTime=Math.max(0,Number(item.start)||0);setCrossModalBar(item.targetBarNumber||crossModalBarAtAudioTime(audio.currentTime)+1,true);syncScoreToTime(audio.currentTime,{force:true,scroll:true});updatePlayhead()};host.appendChild(row)
  }
  const more=$('#crossModalMoreBtn');if(more){more.hidden=filtered.length<=limit;more.textContent=`Show ${Math.min(24,filtered.length-limit)} more`}
}
function crossModalLayout(){
  const canvas=$('#crossModalCanvas'),stage=canvas?.parentElement;if(!canvas||!stage)return null;
  const w=Math.max(320,stage.clientWidth),h=Math.max(280,stage.clientHeight),dpr=Math.min(2,window.devicePixelRatio||1);
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)}
  const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
  const plot={left:58,right:w-20,top:44,bottom:h-166,width:w-78,height:h-210};
  return{canvas,ctx,w,h,dpr,plot};
}
function crossModalBarRange(){
  const data=state.crossModalData,project=state.project,grid=buildBarGrid(project),last=Math.max(0,grid.bars.length-1),index=Math.max(0,Math.min(last,Number(state._crossModalBarIndex)||0)),bar=grid.bars[index];if(!bar)return{grid,index,bar:null,start:0,end:0,duration:0};
  const duration=Number(data?.durationSeconds)||Number(project?.source?.duration)||Number(audio.duration)||Number(bar.audioEndTime)||0,start=Math.max(0,Math.min(duration,bar.audioStartTime)),end=Math.max(start,Math.min(duration,bar.audioEndTime));return{grid,index,bar,start,end,duration};
}
function crossModalBarAtAudioTime(time){
  const p=state.project,grid=buildBarGrid(p);if(!p||!grid.bars.length)return 0;const sample=scoreSampleAtAudioTime(Math.max(0,Number(time)||0),p);return Math.max(0,measureIndexAtSample(sample,grid.bars));
}
function renderCrossModalBarRuler(){
  const host=$('#crossModalBarRuler'),summary=$('#crossModalRulerSummary');if(!host||!summary)return;const grid=buildBarGrid(state.project),data=state.crossModalData,step=Number(data?.frameStepSeconds)||.1,frameCount=Number(data?.frameCount)||0;host.replaceChildren();
  summary.textContent=grid.expectedBars&&grid.expectedBars!==grid.observedBars?`${grid.observedBars} observed · ${grid.expectedBars} expected`:`${grid.observedBars} bars`;
  for(const bar of grid.bars){let voiced=0,energy=0,frames=0;if(data){const first=Math.max(0,Math.floor(bar.audioStartTime/step)),last=Math.min(frameCount,Math.ceil(bar.audioEndTime/step));for(let frame=first;frame<last;frame++){frames++;energy=Math.max(energy,Number(data.energy?.[frame])||0);if((Number(data.pitchMidi?.[frame])||0)>0&&(Number(data.pitchConfidence?.[frame])||0)>=.18)voiced++}}
    const button=document.createElement('button');button.type='button';button.dataset.barIndex=String(bar.index);button.setAttribute('aria-label',`Bar ${bar.number}: ${bar.noteIds.length} MIDI notes, ${bar.lyricWordIds.length} words, ${bar.chordIds.length} chords${voiced?`, vocal F0 in ${voiced} frames`:''}`);button.title=`Bar ${bar.number} · ${bar.noteIds.length} notes · ${bar.lyricWordIds.length} words · ${bar.chordIds.length} chords${frames?` · vocal activity ${Math.round(100*voiced/frames)}%`:''}`;button.classList.toggle('has-notes',bar.noteIds.length>0);button.classList.toggle('has-voice',voiced>0||energy>.12);button.tabIndex=bar.index===state._crossModalBarIndex?0:-1;button.setAttribute('aria-pressed',String(bar.index===state._crossModalBarIndex));
    button.onclick=()=>{setCrossModalBar(bar.number,true);$('#crossModalFollowBar')?.setAttribute('aria-pressed','false')};button.onkeydown=event=>{let next=null;if(event.key==='ArrowRight')next=Math.min(grid.bars.length-1,bar.index+1);else if(event.key==='ArrowLeft')next=Math.max(0,bar.index-1);else if(event.key==='Home')next=0;else if(event.key==='End')next=grid.bars.length-1;if(next!=null){event.preventDefault();setCrossModalBar(next+1,true);host.querySelector(`[data-bar-index="${next}"]`)?.focus()}};host.appendChild(button)
  }
  updateCrossModalBarRulerSelection();
}
function updateCrossModalBarRulerSelection(){
  const host=$('#crossModalBarRuler');if(!host)return;host.querySelectorAll('button[data-bar-index]').forEach(button=>{const active=Number(button.dataset.barIndex)===state._crossModalBarIndex;button.setAttribute('aria-pressed',String(active));button.tabIndex=active?0:-1;if(active)button.scrollIntoView({block:'nearest',inline:'nearest'})});
}
function setCrossModalBar(value,redraw=true){
  const grid=buildBarGrid(state.project),input=$('#crossModalBarNumber');if(!grid.bars.length||!input)return;const raw=Number(value),index=Math.max(0,Math.min(grid.bars.length-1,(Number.isFinite(raw)?Math.round(raw):1)-1));state._crossModalBarIndex=index;input.max=String(grid.bars.length);input.value=String(index+1);
  const range=crossModalBarRange(),out=$('#crossModalBarLabel'),bar=range.bar;if(out&&bar){const tolerance=1e-3,startBeat=Math.floor(bar.startBeat+tolerance)+1,barBeatCount=beatsPerMeasure(bar.meter),visibleBeats=Math.min(barBeatCount,Math.max(1,Math.ceil((bar.endBeat-bar.startBeat)-tolerance))),endBeat=startBeat+visibleBeats-1,expected=grid.expectedBars&&grid.expectedBars!==grid.observedBars?` · ${grid.observedBars} observed/${grid.expectedBars} expected`:'';out.textContent=`Bar ${bar.number}${expected} · beats ${startBeat}–${Math.max(startBeat,endBeat)} · ${fmtTime(range.start)}–${fmtTime(range.end)}`}
  updateCrossModalBarRulerSelection();
  if(redraw)drawCrossModalBase();
}
function drawCrossModalBase(){
  const data=state.crossModalData||{};const box=crossModalLayout();if(!box)return;
  const {ctx,w,h,plot}=box,range=crossModalBarRange(),bar=range.bar,p=state.project;if(!bar||range.end<=range.start)return;
  const duration=Math.max(.001,range.end-range.start),pitchMin=36,pitchMax=96,bands=Number(data.spectralBandCount)||60,step=Number(data.frameStepSeconds)||.1,spectral=data._spectral||new Uint8Array(),frameCount=Number(data.frameCount)||0;
  const waveY=plot.bottom+32,attackY=waveY+15,lyricsY=plot.bottom+81,chordY=plot.bottom+125,plotBottom=plot.bottom+140;
  const xAtTime=time=>plot.left+(Number(time)-range.start)/duration*plot.width;
  const yAtPitch=midi=>plot.bottom-(Number(midi)-pitchMin)/(pitchMax-pitchMin)*(plot.bottom-plot.top);
  const scoreSampleToX=sample=>xAtTime(audioTimeAtScoreSample(sample,p));
  state._crossModalTransform={plot,start:range.start,end:range.end,w,h,dpr:box.dpr,barId:bar.id,barNumber:bar.number};
  ctx.fillStyle='#071321';ctx.fillRect(0,0,w,h);ctx.fillStyle='#091725';ctx.fillRect(plot.left,plot.top,plot.width,plot.bottom-plot.top);
  ctx.font='10px ui-sans-serif, "Segoe UI", sans-serif';ctx.textBaseline='middle';ctx.textAlign='left';ctx.fillStyle='#c9d8e4';
  const expected=range.grid.expectedBars&&range.grid.expectedBars!==range.grid.observedBars?' · '+range.grid.observedBars+' observed / '+range.grid.expectedBars+' expected':'';
  ctx.fillText('BAR '+bar.number+' / '+range.grid.observedBars+expected+'   ·   '+range.grid.meter+'   ·   '+bar.boundarySource,plot.left,15);
  for(let midi=pitchMin;midi<=pitchMax;midi+=12){
    const y=yAtPitch(midi);ctx.strokeStyle='rgba(101,130,153,.22)';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(plot.left,y);ctx.lineTo(plot.right,y);ctx.stroke();
    ctx.fillStyle='#8398aa';ctx.textAlign='right';ctx.fillText(noteName(Math.min(95,midi)),plot.left-8,y);ctx.textAlign='left';
  }
  const first=Math.max(0,Math.floor(range.start/step)),last=Math.min(frameCount,Math.ceil(range.end/step)),cellW=Math.max(1,plot.width*step/duration+1),cellH=Math.max(1.15,(plot.bottom-plot.top)/60+.35);
  for(let frame=first;frame<last;frame++){
    const time=frame*step;if(time<range.start-step||time>range.end)continue;const x=xAtTime(time),base=frame*bands;
    for(let band=0;band<Math.min(60,bands);band++){
      const value=(spectral[base+band]||0)/255;if(value<.075)continue;const midi=pitchMin+band,y=yAtPitch(midi+.5);
      ctx.fillStyle='hsla('+(188-26*value)+','+(42+35*value)+'%,'+(15+36*value)+'%,'+(.20+.62*value)+')';ctx.fillRect(x,y,cellW,cellH);
    }
  }
  const beatTolerance=1e-3,beatFirst=Math.ceil(bar.startBeat-beatTolerance),beatLast=Math.min(beatFirst+beatsPerMeasure(bar.meter)-1,Math.ceil(bar.endBeat-beatTolerance)-1),beats=[];
  for(let beat=beatFirst;beat<=beatLast;beat++){
    const sample=scoreSampleAtBeat(beat,p),x=scoreSampleToX(sample);if(x<plot.left-.5||x>plot.right+.5)continue;beats.push({beat,x});
    ctx.strokeStyle=beat===beatFirst?'rgba(93,156,180,.65)':'rgba(93,127,150,.32)';ctx.lineWidth=beat===beatFirst?1.4:1;ctx.beginPath();ctx.moveTo(x,plot.top);ctx.lineTo(x,plotBottom);ctx.stroke();
    ctx.fillStyle='#a9bdcc';ctx.textAlign='center';ctx.fillText(String(beat-beatFirst+1),x,plot.bottom+12);
  }
  const noteById=new Map((p?.notes||[]).map(note=>[note.id,note])),barNotes=bar.noteIds.map(id=>noteById.get(id)).filter(Boolean);
  ctx.fillStyle='#f59e0b';ctx.strokeStyle='#ffc66d';ctx.lineWidth=1;
  for(const note of barNotes){
    const left=Math.max(bar.startSample,Number(note.startSample)),right=Math.min(bar.endSample,Number(note.endSample));if(right<=left)continue;
    const x1=scoreSampleToX(left),x2=scoreSampleToX(right),y=yAtPitch(Number(note.midi));
    ctx.globalAlpha=.18;ctx.fillRect(x1,y-4,Math.max(2,x2-x1),8);ctx.globalAlpha=1;ctx.beginPath();ctx.moveTo(x1,y);ctx.lineTo(Math.max(x1+2,x2),y);ctx.stroke();
  }
  ctx.beginPath();let pathOpen=false;
  for(let frame=first;frame<last;frame++){
    const midi=Number(data.pitchMidi?.[frame])||0,confidence=Number(data.pitchConfidence?.[frame])||0,time=frame*step;
    if(midi<pitchMin||midi>pitchMax||confidence<.12){pathOpen=false;continue}
    const x=xAtTime(time),y=yAtPitch(midi);if(pathOpen)ctx.lineTo(x,y);else ctx.moveTo(x,y);pathOpen=true;
  }
  ctx.strokeStyle='#22d3ee';ctx.lineWidth=2.2;ctx.lineJoin='round';ctx.shadowColor='rgba(34,211,238,.38)';ctx.shadowBlur=4;ctx.stroke();ctx.shadowBlur=0;
  ctx.fillStyle='#91a7b8';ctx.font='10px ui-sans-serif, "Segoe UI", sans-serif';ctx.textAlign='left';ctx.fillText(state.crossModalData?'VOCAL SPECTRUM + MIDI PITCH + F0':'VOCAL SPECTRUM + MIDI PITCH + F0 · LOADING',plot.left,plot.top-10);
  ctx.strokeStyle='rgba(132,154,174,.23)';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(plot.left,waveY);ctx.lineTo(plot.right,waveY);ctx.stroke();
  ctx.beginPath();let drewEnergy=false;
  for(let frame=first;frame<last;frame++){const time=frame*step;if(time<range.start||time>range.end)continue;const x=xAtTime(time),energy=Math.max(0,Math.min(1,Number(data.energy?.[frame])||0)),y=waveY-energy*13;if(drewEnergy)ctx.lineTo(x,y);else{ctx.moveTo(x,y);drewEnergy=true}}
  ctx.strokeStyle=state.crossModalData?'#c2d2df':'rgba(194,210,223,.28)';ctx.lineWidth=1.6;ctx.stroke();ctx.beginPath();let drewFlux=false;
  for(let frame=first;frame<last;frame++){const time=frame*step;if(time<range.start||time>range.end)continue;const x=xAtTime(time),flux=Math.max(0,Math.min(1,Number(data.spectralFlux?.[frame])||0)),y=attackY+flux*9;if(drewFlux)ctx.lineTo(x,y);else{ctx.moveTo(x,y);drewFlux=true}}
  ctx.strokeStyle=state.crossModalData?'#f59e0b':'rgba(245,158,11,.28)';ctx.lineWidth=1.25;ctx.stroke();ctx.fillStyle='#91a7b8';ctx.font='10px ui-sans-serif, "Segoe UI", sans-serif';ctx.fillText(state.crossModalData?'VOCAL RMS':'VOCAL RMS · LOADING',plot.left,waveY+20);ctx.fillStyle='#eab05e';ctx.fillText(state.crossModalData?'SPECTRAL ATTACK':'SPECTRAL ATTACK · LOADING',plot.left+78,attackY+10);
  const spoken=(p?.lyricsDocument?.syllables||[]).filter(word=>word.kind!=='PLACEHOLDER'),wordIds=new Set(bar.lyricWordIds),anchors=new Map((p?.lyricTimingAnchors?.items||[]).map(item=>[Number(item.lyricIndex),item])),lyricAudit=new Map(crossModalLyricBarAudit(p).map(item=>[item.id,item])),rows=[plot.left-8,plot.left-8,plot.left-8,plot.left-8];let lyricIndex=0;
  ctx.font='11px "Splentinex", "Segoe UI", sans-serif';ctx.textAlign='center';
  spoken.forEach((word,index)=>{
    const audit=lyricAudit.get(word.id),linked=(word.attachedNoteIds||[]).map(id=>noteById.get(id)).filter(Boolean).sort((a,b)=>a.startSample-b.startSample),anchor=anchors.get(index),targetOwned=audit?.targetBarNumber===bar.number,linkedHere=linked.filter(note=>Number(note.startSample)<bar.endSample&&Number(note.endSample)>bar.startSample);
    if(!wordIds.has(word.id)||(audit?.targetBarNumber&&audit.targetBarNumber!==bar.number)||(!targetOwned&&!linkedHere.length)){lyricIndex++;return}
    const sample=targetOwned?audit.targetSample:(linkedHere[0]?Math.max(Number(bar.startSample),Math.min(Number(bar.endSample)-1,Number(linkedHere[0].startSample))):null),barSample=sample==null?Number(bar.startSample):Math.max(Number(bar.startSample),Math.min(Number(bar.endSample)-1,Number(sample))),time=audioTimeAtScoreSample(barSample,p);if(time<range.start||time>range.end){lyricIndex++;return}
    const text=String(word.text||''),x=xAtTime(time),width=Math.min(112,Math.max(28,ctx.measureText(text).width+14));let row=rows.findIndex(end=>x-width/2>end+3);if(row<0)row=rows.indexOf(Math.min(...rows));rows[row]=x+width/2;
    const linkColor=audit?.status==='same-bar'?'same':audit?.status==='cross-bar'?'drift':audit?.status==='unlinked'?'missing':'unknown';ctx.fillStyle=linkColor==='same'?'#102a3b':linkColor==='drift'?'#392b16':linkColor==='missing'?'#3b2027':'#202938';ctx.strokeStyle=linkColor==='same'?'#2b7184':linkColor==='drift'?'#c08432':linkColor==='missing'?'#a94f60':'#526173';ctx.lineWidth=1;ctx.beginPath();ctx.roundRect(x-width/2,lyricsY+row*18-9,width,18,7);ctx.fill();ctx.stroke();ctx.fillStyle=linkColor==='same'?'#dce8ef':linkColor==='drift'?'#ffd27e':linkColor==='missing'?'#ffc0ca':'#cbd5e1';ctx.fillText(text,x,lyricsY+row*18,108);if(linkColor==='drift'){ctx.textAlign='right';ctx.fillStyle='#fbbf24';ctx.font='700 9px ui-sans-serif, "Segoe UI", sans-serif';ctx.fillText('!',x+width/2-4,lyricsY+row*18-2);ctx.textAlign='center';ctx.font='11px "Splentinex", "Segoe UI", sans-serif'}
    const whisper=anchor&&Number.isFinite(Number(anchor.start))?Number(anchor.start)+scoreAudioOffsetSamples(p)/Number(p.source.sampleRate||44100):null;if(whisper!=null&&whisper>=range.start&&whisper<=range.end){const wx=xAtTime(whisper);ctx.fillStyle='#c084fc';ctx.beginPath();ctx.arc(wx,lyricsY-13,2.5,0,Math.PI*2);ctx.fill()}
    lyricIndex++;
  });
  ctx.textAlign='left';ctx.font='10px ui-sans-serif, "Segoe UI", sans-serif';ctx.fillStyle='#91a7b8';ctx.fillText('SUPPLIED WORD FLOW',plot.left,lyricsY-17);
  const barChordIds=new Set(bar.chordIds),chords=p?.project?.chords||[];ctx.textAlign='center';ctx.font='600 10px ui-sans-serif, "Segoe UI", sans-serif';
  for(const chord of chords){if(!barChordIds.has(chord.id))continue;const note=noteById.get(chord.anchorNoteId),rawSample=note?Number(note.startSample):Number(chord.startSample),sample=Math.max(Number(bar.startSample),Math.min(Number(bar.endSample)-1,rawSample)),time=audioTimeAtScoreSample(sample,p),x=xAtTime(time),text=String(chord.symbol||'?'),width=Math.max(38,ctx.measureText(text).width+14);ctx.fillStyle='#152a20';ctx.strokeStyle='#377a58';ctx.beginPath();ctx.roundRect(Math.max(plot.left,x-width/2),chordY-10,Math.min(width,plot.right-plot.left),20,7);ctx.fill();ctx.stroke();ctx.fillStyle='#a9edc3';ctx.fillText(text,x,chordY,Math.max(30,width-8))}
  ctx.textAlign='left';ctx.font='10px ui-sans-serif, "Segoe UI", sans-serif';ctx.fillStyle='#91a7b8';ctx.fillText('CHORD FLOW',plot.left,chordY-19);
  ctx.textAlign='center';ctx.fillStyle='#9aafbf';for(const beat of beats)ctx.fillText(fmtTime(audioTimeAtScoreSample(scoreSampleAtBeat(beat.beat,p),p)),beat.x,plotBottom+12);
  drawCrossModalOverlay();
}
function drawCrossModalOverlay(){
  const dialog=$('#crossModalDialog'),canvas=$('#crossModalOverlay'),tr=state._crossModalTransform;if(!dialog?.open||!canvas||!tr)return;
  const dpr=Math.min(2,window.devicePixelRatio||1);if(canvas.width!==Math.round(tr.w*dpr)||canvas.height!==Math.round(tr.h*dpr)){canvas.width=Math.round(tr.w*dpr);canvas.height=Math.round(tr.h*dpr)}
  const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,tr.w,tr.h);const now=Number(audio.currentTime)||0,voiceSample=scoreVoiceSampleAtTime(now),visualTime=voiceSample!=null?audioTimeAtScoreSample(voiceSample,state.project):(!audio.paused?(state._crossModalHeldTime??tr.start):now);if(voiceSample!=null)state._crossModalHeldTime=visualTime;if(visualTime<tr.start||visualTime>tr.end)return;
  const x=tr.plot.left+(visualTime-tr.start)/Math.max(.001,tr.end-tr.start)*tr.plot.width;ctx.fillStyle='rgba(34,211,238,.055)';ctx.fillRect(x-5,tr.plot.top,10,tr.h-tr.plot.top-18);ctx.strokeStyle='#22d3ee';ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(x,tr.plot.top);ctx.lineTo(x,tr.h-20);ctx.stroke();ctx.fillStyle='#67e8f9';ctx.font='10px ui-monospace,Consolas,monospace';ctx.textAlign='center';ctx.fillText(fmtTime(visualTime),x,tr.plot.top-12);
}
function startCrossModalPlaybackOverlay(){if(!state._crossModalFrame)state._crossModalFrame=requestAnimationFrame(crossModalPlaybackTick)}
function crossModalPlaybackTick(){state._crossModalFrame=0;if(!$('#crossModalDialog')?.open)return;const time=Number(audio.currentTime)||0;if(!audio.paused&&$('#crossModalFollowBar')?.getAttribute('aria-pressed')==='true'){const voiceSample=scoreVoiceSampleAtTime(time);if(voiceSample!=null){const grid=buildBarGrid(state.project),index=measureIndexAtSample(voiceSample,grid.bars);if(index>=0&&index!==state._crossModalBarIndex)setCrossModalBar(index+1,true)}}drawCrossModalOverlay();state._crossModalFrame=requestAnimationFrame(crossModalPlaybackTick)}
function closeCrossModalView(){const dialog=$('#crossModalDialog');if(dialog?.open)dialog.close();if(state._crossModalFrame){cancelAnimationFrame(state._crossModalFrame);state._crossModalFrame=0}}

function exportProject(){if(!state.project)return;download(new Blob([JSON.stringify(state.project,null,2)],{type:'application/json'}),(state.project.source.name.replace(/\.[^.]+$/,'')||'score')+'.scorelocal.json')}
function crc32(bytes){let c=0xffffffff;for(const b of bytes){c^=b;for(let k=0;k<8;k++)c=(c>>>1)^((c&1)?0xedb88320:0)}return(c^0xffffffff)>>>0}
function zipHeader(size,write){const b=new Uint8Array(size),v=new DataView(b.buffer);write(v);return b}
async function zipStored(entries){
  const local=[],central=[];let offset=0,total=0;
  for(const entry of entries){
    const nameBytes=new TextEncoder().encode(entry.name),data=entry.data instanceof Blob?new Uint8Array(await entry.data.arrayBuffer()):new TextEncoder().encode(String(entry.data));
    const crc=crc32(data),localHeader=zipHeader(30,v=>{v.setUint32(0,0x04034b50,true);v.setUint16(4,20,true);v.setUint16(6,0x0800,true);v.setUint16(8,0,true);v.setUint16(10,0,true);v.setUint16(12,33,true);v.setUint32(14,crc,true);v.setUint32(18,data.length,true);v.setUint32(22,data.length,true);v.setUint16(26,nameBytes.length,true);v.setUint16(28,0,true)});
    local.push(localHeader,nameBytes,data);
    const centralHeader=zipHeader(46,v=>{v.setUint32(0,0x02014b50,true);v.setUint16(4,20,true);v.setUint16(6,20,true);v.setUint16(8,0x0800,true);v.setUint16(10,0,true);v.setUint16(12,0,true);v.setUint16(14,33,true);v.setUint32(16,crc,true);v.setUint32(20,data.length,true);v.setUint32(24,data.length,true);v.setUint16(28,nameBytes.length,true);v.setUint16(30,0,true);v.setUint16(32,0,true);v.setUint16(34,0,true);v.setUint16(36,0,true);v.setUint32(38,0,true);v.setUint32(42,offset,true)});
    central.push(centralHeader,nameBytes);offset+=localHeader.length+nameBytes.length+data.length;total++;
  }
  const centralSize=central.reduce((n,x)=>n+x.length,0),eocd=zipHeader(22,v=>{v.setUint32(0,0x06054b50,true);v.setUint16(4,0,true);v.setUint16(6,0,true);v.setUint16(8,total,true);v.setUint16(10,total,true);v.setUint32(12,centralSize,true);v.setUint32(16,offset,true);v.setUint16(20,0,true)});
  return new Blob([...local,...central,eocd],{type:'application/zip'});
}
async function exportProjectZip(){
  if(!state.project)return toast('No session to export');await saveProject();
  const p=state.project,base=(p.source.name||p.project.title||'score').replace(/\.[^.]+$/,'').replace(/[\\/:*?"<>|]+/g,'_')||'score';
  const entries=[
    {name:'README.txt',data:'ScoreLocal portable session\r\n\r\nOpen project/scorelocal.json in a compatible ScoreLocal build. The score JSON contains the editable notes, lyrics, timing, key, meter and annotations. source/audio contains the playback source; reference/midi contains the optional MIDI guide.\r\n'},
    {name:'project/scorelocal.json',data:JSON.stringify(p,null,2)}
  ];
  if(p.lyricsText||$('#lyricsInput').value)entries.push({name:'project/lyrics.txt',data:p.lyricsText||$('#lyricsInput').value});
  if(state.audioBlob)entries.push({name:'source/audio/'+((p.source.name||'source-audio').replace(/[\\/:*?"<>|]+/g,'_')),data:state.audioBlob});
  if(state.referenceMidiBlob)entries.push({name:'reference/midi/'+((p.referenceMidi?.name||'reference.mid').replace(/[\\/:*?"<>|]+/g,'_')),data:state.referenceMidiBlob});
  const blob=await zipStored(entries);download(blob,base+'.scorelocal-session.zip');toast('Session ZIP exported');
}
function clientLyricXml(n){const t=lyricForNote(n);if(!t)return'';const s=(state.project.syllables||[]).find(x=>x.note_id===n.id);const syl=s?.syllabic||'single';const el=s?.elision?'<elision>‿</elision>':'';const ex=s?.extend?'<extend/>':'';return `<lyric><syllabic>${syl}</syllabic><text>${xmlEscape(t)}</text>${el}${ex}</lyric>`}
function exportMusicXML(){if(!state.project)return;const p=state.project,div=480,beatSec=60/bpm();const fifthsMap={C:0,G:1,D:2,A:3,E:4,B:5,'F#':6,'C#':7,F:-1,Bb:-2,Eb:-3,Ab:-4,Db:-5,Gb:-6,Cb:-7,'G#':-4,'D#':-3,'A#':-2,'E#':-1,'B#':0,Fb:4};const relMajor={Am:'C',Em:'G',Bm:'D','F#m':'A','C#m':'E','G#m':'B','D#m':'F#',Dm:'F',Gm:'Bb',Cm:'Eb',Fm:'Ab','Bbm':'Db','Ebm':'Gb','Abm':'Cb','A#m':'Bb','E#m':'F','B#m':'C','Fbm':'E','Dbm':'C#','Gbm':'F#'};const _k=String(p.project.key||'C').replace(' major','').replace(' trưởng','');const fifths=fifthsMap[_k]??fifthsMap[relMajor[_k]]??0;let measures=new Map();for(const n of p.notes){const sec=n.startSample/p.source.sampleRate,mi=Math.floor(sec/(beatSec*4))+1;if(!measures.has(mi))measures.set(mi,[]);measures.get(mi).push(n)}let xml=`<?xml version="1.0" encoding="UTF-8"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>Vocal</part-name></score-part></part-list><part id="P1">`;for(const [mi,notes] of [...measures.entries()].sort((a,b)=>a[0]-b[0])){xml+=`<measure number="${mi}">`;if(mi===1)xml+=`<attributes><divisions>${div}</divisions><key><fifths>${fifths}</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>${bpm().toFixed(1)}</per-minute></metronome></direction-type></direction>`;for(const n of notes){const pc=(n.midi%12+12)%12,oct=Math.floor(n.midi/12)-1,steps=['C','C','D','D','E','F','F','G','G','A','A','B'],alter=[0,1,0,1,0,0,1,0,1,0,1,0][pc],dur=Math.max(1,Math.round(((n.endSample-n.startSample)/p.source.sampleRate)/beatSec*div));xml+=`<note><pitch><step>${steps[pc]}</step>${alter?'<alter>1</alter>':''}<octave>${oct}</octave></pitch><duration>${dur}</duration><voice>1</voice><type>eighth</type>${clientLyricXml(n)}</note>`}xml+='</measure>'}xml+='</part></score-partwise>';download(new Blob([xml],{type:'application/vnd.recordare.musicxml+xml'}),(p.source.name.replace(/\.[^.]+$/,'')||'score')+'.musicxml')}
function xmlEscape(s){return String(s).replace(/[<>&'"]/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;',"'":'&apos;','"':'&quot;'}[c]))}
function download(blob,name){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}

$('#fileInput').addEventListener('change', e => {
  const f = e.target.files?.[0];
  if (f) importAudio(f).catch(err => {
    console.error(err);
    setProgress(0, 'Analysis failed: ' + err.message);
    toast('Could not analyze file');
  });
});
$('#importModeSelect').onchange = e => {
  state.importMode = e.target.value;
  toast('Mode: ' + e.target.value);
};
// Keep the input mode aligned with browser-restored controls. The analysis
// engine itself is fixed so the main melody path stays predictable.
state.importMode=$('#importModeSelect').value||'AUDIO';
$('#backToSessionsBtn').onclick = () => showSessionHome({push:true});
$('#createSessionBtn').onclick = createSession;
$('#refreshSessionsBtn').onclick = refreshSessionList;
$('#sessionSearch').addEventListener('input',()=>renderSessionList());
$('#renameSessionBtn').onclick = e => editSessionName(e);
$('#topDocName').ondblclick = e => editSessionName(e);
window.addEventListener('popstate',()=>{const match=location.hash.match(/^#\/sessions\/([^/?#]+)/);if(match)void openSessionDetail(decodeURIComponent(match[1]),{push:false});else void showSessionHome()});
$('#midiGuideBtn').onclick=()=>$('#midiGuideInput').click();
$('#midiGuideInput').addEventListener('change',e=>{const f=e.target.files?.[0];if(f)importMidiGuide(f);e.target.value=''});
$('#undoBtn').onclick = undo;
$('#redoBtn').onclick = redo;
$('#addBtn').onclick = addNote;
$('#deleteBtn').onclick = deleteSelected;
$('#exportJsonBtn').onclick = exportProject;
$('#exportZipBtn').onclick = exportProjectZip;
$('#exportXmlBtn').onclick = exportMusicXML;
$('#printBtn').onclick = async () => {try{await Promise.all([document.fonts.load('48px Bravura'),document.fonts.load('13px Splentinex')]);await document.fonts.ready;window.print()}catch(error){console.warn('Score font preload failed before print',error);window.print()}};
$('#whisperLyricsBtn').onclick = transcribeLyricsWithWhisper;
 $('#remapLyricsBtn').onclick = async()=>{
   if(!state.project)return toast('Open a session before parsing lyrics');
   const base=deepCopy(state.project),baseRevision=base.revision||0,baseLyrics=String($('#lyricsInput').value||''),candidate=mutateProjectCandidate(base,()=>mapLyrics(false)),promotion=await promoteRefinedCandidate(candidate,{label:'Parse + align supplied lyrics',baseRevision,baseLyrics,allowLyricsOnly:true});
   if(!promotion.ok){const reason=promotion.stale?'Lyrics or score changed during alignment.':promotion.saveFailed?'Local save failed.':promotion.validation.errors.slice(0,4).join(' · ');setProgress(0,`Lyrics candidate failed validation · previous canonical score retained · ${reason}`);toast('Lyrics candidate kept out of the canonical score');return}
   state.rawLyricsDraft=baseLyrics;renderAll();toast(`Lyrics refined · ${promotion.validation.matchedWords}/${promotion.validation.words} words linked`)
 };
$('#openLyricsBtn').onclick=()=>{setProjectTab('lyrics');$('#lyricsInput').focus()};
$('#openCrossModalBtn').onclick=()=>void openCrossModalView(false);
$('#crossModalRerunBtn').onclick=()=>void openCrossModalView(true);
$('#closeCrossModalBtn').onclick=closeCrossModalView;
$('#crossModalDialog').addEventListener('close',closeCrossModalView);
$('#crossModalBarNumber').addEventListener('change',()=>{setCrossModalBar($('#crossModalBarNumber').value,true);$('#crossModalFollowBar').setAttribute('aria-pressed','false')});
$('#crossModalBarNumber').addEventListener('keydown',event=>{if(event.key==='Enter'){setCrossModalBar($('#crossModalBarNumber').value,true);$('#crossModalFollowBar').setAttribute('aria-pressed','false')}});
$('#crossModalPrevBar').addEventListener('click',()=>{setCrossModalBar(Number($('#crossModalBarNumber').value)-1,true);$('#crossModalFollowBar').setAttribute('aria-pressed','false')});
$('#crossModalNextBar').addEventListener('click',()=>{setCrossModalBar(Number($('#crossModalBarNumber').value)+1,true);$('#crossModalFollowBar').setAttribute('aria-pressed','false')});
$('#crossModalFollowBar').addEventListener('click',event=>{const button=event.currentTarget,follow=button.getAttribute('aria-pressed')!=='true';button.setAttribute('aria-pressed',String(follow));if(follow)setCrossModalBar(crossModalBarAtAudioTime(Number(audio.currentTime)||0)+1,true)});
$('#crossModalFilters').addEventListener('click',event=>{const button=event.target.closest('[data-cross-filter]');if(!button)return;state.crossModalFilter=button.dataset.crossFilter||'all';state.crossModalFindingLimit=24;renderCrossModalFindings()});
$('#crossModalMoreBtn').addEventListener('click',()=>{state.crossModalFindingLimit=(state.crossModalFindingLimit||24)+24;renderCrossModalFindings()});
const crossCanvas=$('#crossModalOverlay');
crossCanvas.addEventListener('click',event=>{if(!state.crossModalData)return;const tr=state._crossModalTransform,rect=crossCanvas.getBoundingClientRect();if(!tr||!rect.width)return;const ratio=Math.max(0,Math.min(1,(event.clientX-rect.left)/rect.width));audio.currentTime=Math.max(0,Math.min(state.project?.source?.duration||0,tr.start+ratio*(tr.end-tr.start)));setCrossModalBar(crossModalBarAtAudioTime(audio.currentTime)+1,false);syncScoreToTime(audio.currentTime,{force:true,scroll:true});updatePlayhead()});
window.addEventListener('resize',()=>{if($('#crossModalDialog')?.open)drawCrossModalBase()});
$('#lyricsInput').addEventListener('input', (e) => {
  $('#lyricsStats').textContent = 'Raw lyrics changed · click Parse + Align to commit semantic lyrics.';
  updateLyricsInputStatus();
  queueSessionLyricsSave(e.target.value);
   state.rawLyricsDraft=e.target.value;
});
$('#bpmInput').onchange = e => {
  const v = Math.max(40, Math.min(240, +e.target.value || 120));
  state.pendingManualBpm=v;
  if (!state.project) return;
  pushCommand('Override BPM', () => state.project.analysis.manualBpm = v);
};
$('#meterInput').onchange = e => {
  state.pendingManualMeter=e.target.value;
  if (!state.project) return;
  pushCommand('Change meter', () => {state.project.analysis.meter=e.target.value;state.project.project.meter=e.target.value});
};
$('#keyInput').onchange = e => {
  state.pendingManualKey=e.target.value||null;
  if (!state.project) return;
  pushCommand('Set key', () => {
    state.project.project.key=e.target.value||null;
    state.project.analysis.key=e.target.value||null;
  });
};
$('#projTitle').onchange = e => {
  if (!state.project) return;
  pushCommand('Edit title', () => state.project.project.title = e.target.value || 'Untitled');
};
$('#projComposer').onchange = e => {
  if (!state.project) return;
  pushCommand('Edit composer', () => state.project.project.composer = e.target.value || '');
};
$('#projTags').onchange = e => {
  if (!state.project) return;
  pushCommand('Edit tags', () => state.project.project.tags = (e.target.value || '').split(',').map(s => s.trim()).filter(Boolean));
};
$('#expectedBarCountInput').addEventListener('change',commitExpectedArrangementBars);
$('#expectedBarCountInput').addEventListener('blur',commitExpectedArrangementBars);
$('#addTempoBtn').onclick = () => {
  if (!state.project) return;
  const s = +$('#tempoStartSample').value || 0;
  const b = +$('#tempoBpm').value || 120;
  pushCommand('Add tempo change', () => {
    state.project.project.tempoMap.push({ startSample: s, bpm: b, updatedAt: Date.now() });
    state.project.project.tempoMap.sort((a, b) => a.startSample - b.startSample);
    renderTempoMap();
    renderScore();
  });
};
$('#tempoBpm').onkeypress = e => {
  if (e.key === 'Enter') $('#addTempoBtn').click();
};
$('#playBtn').onclick = togglePlay;
$('#backBtn').onclick = () => {
  audio.currentTime = Math.max(0, audio.currentTime - 5);
};
$('#loopBtn').onclick = () => {
  state.loopNote = !state.loopNote;
  $('#loopBtn').classList.toggle('active', state.loopNote);
  toast(state.loopNote ? 'Loop selected note on' : 'Loop off');
};
$('#seek').oninput = e => {
  audio.currentTime = +e.target.value;
  syncScoreToTime(audio.currentTime,{force:true,scroll:true});
  updatePlayhead();
  stopSynth();
  if (!audio.paused && $('#synthToggle').checked) startSynthScheduler();
};
$('#speedSelect').onchange = e => audio.playbackRate = +e.target.value;
$('#synthToggle').onchange = e => {
  if (e.target.checked && !audio.paused) startSynthScheduler();
  else stopSynth();
};
audio.addEventListener('pause', () => { setPlayUI(false); stopSynth(); });
audio.addEventListener('play', () => setPlayUI(true));
audio.addEventListener('ended', () => { setPlayUI(false); stopSynth(); });
audio.addEventListener('seeked',()=>{syncScoreToTime(audio.currentTime,{force:true,scroll:true});updatePlayhead()});
audio.addEventListener('timeupdate', () => {
  if (state.loopNote) {
    const n = getNote();
    if (n) {
      const sr = state.project.source.sampleRate;
      const st = audioTimeAtScoreSample(n.startSample);
      const en = audioTimeAtScoreSample(n.endSample);
      if (audio.currentTime > en + .05) audio.currentTime = Math.max(0, st - .05);
    }
  }
});
const volume=$('#volumeSlider'),mute=$('#muteBtn');if(volume){volume.value=audio.volume;volume.oninput=e=>{audio.volume=+e.target.value;if(audio.volume>0)audio.dataset.lastVolume=audio.volume;mute?.classList.toggle('muted',audio.volume===0)}}if(mute){mute.onclick=()=>{if(audio.volume>0){audio.dataset.lastVolume=audio.volume;audio.volume=0;volume.value=0;mute.classList.add('muted')}else{audio.volume=+(audio.dataset.lastVolume||.85);volume.value=audio.volume;mute.classList.remove('muted')}}}
window.addEventListener('resize',()=>{clearTimeout(drawWave.rt);drawWave.rt=setTimeout(drawWave,100)});
$('#octDown').onclick=()=>{state.previewOctave=Math.max(0,state.previewOctave-1);$('#octLabel').textContent=state.previewOctave;buildPiano();updateInspectorPlayback(!audio.paused?state.project?.notes.find(note=>isActive(note))||null:null)};$('#octUp').onclick=()=>{state.previewOctave=Math.min(8,state.previewOctave+1);$('#octLabel').textContent=state.previewOctave;buildPiano();updateInspectorPlayback(!audio.paused?state.project?.notes.find(note=>isActive(note))||null:null)};$('#ctxJumpPlaying').onclick=()=>{const active=state.project?.notes.find(note=>isActive(note));if(!active)return toast('No note is playing');state.previewOctave=Math.floor(active.midi/12)-1;$('#octLabel').textContent=state.previewOctave;buildPiano();updateInspectorPlayback(active)};$('#confirmPitch').onclick=confirmPitch;$('#ctxOriginal').onclick=()=>auditionOriginal();$('#ctxCandidate').onclick=()=>state.previewMidi!=null?playTone(state.previewMidi,.5):toast('Select a candidate');$('#ctxTogether').onclick=auditionTogether;$('#ctxLoop').onclick=()=>{state.loopNote=true;const n=getNote();if(n){audio.currentTime=Math.max(0,audioTimeAtScoreSample(n.startSample,state.project)-.05);audio.play();}toast('Looping selected note')};$('#ctxSplit').onclick=splitNote;$('#ctxMerge').onclick=mergeNext;$('#ctxDuplicate').onclick=duplicateNote;$('#ctxDelete').onclick=deleteSelected;document.addEventListener('click',e=>{if(!$('#noteContext').contains(e.target)&&!e.target.closest('.transport,.piano-dock')&&$('#noteContext').style.display==='block')closePiano()});document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();e.shiftKey?redo():undo()}else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='y'){e.preventDefault();redo()}else if(e.key==='Delete'&&state.selectedId&&!['INPUT','TEXTAREA'].includes(document.activeElement.tagName)){deleteSelected()}else if(e.key==='Escape'){closePiano();closeEditPopup();}else if(e.code==='Space'&&!['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)&&$('#noteContext').style.display!=='block'){e.preventDefault();togglePlay()}else if(e.key==='Enter'&&$('#noteContext').style.display==='block'&&state.previewMidi!=null)confirmPitch()});
$('#ctxScoreSize').onclick=e=>{e.stopPropagation();const note=getNote(),index=note?measureIndexAtSample(note.startSample,buildMeasures(state.project)):state._scoreSizeMeasureIndex,rect=$('#ctxScoreSize').getBoundingClientRect();openScoreSizeMenu(index,rect.left,rect.bottom+6)};
$('#closeScoreSizeMenu').onclick=closeScoreSizeMenu;
$('#scoreSizeMenu').querySelectorAll('[data-score-size-axis]').forEach(button=>button.addEventListener('click',()=>applyBarSize(button.dataset.scoreSizeAxis,button.dataset.scoreSizeValue)));
$('#scoreSizeBtn').onclick=openScoreSizeForCurrentBar;
function closeAppMenus(){document.querySelectorAll('.app-menu-panel:not([hidden])').forEach(panel=>panel.hidden=true);document.querySelectorAll('.app-menu-trigger[aria-expanded="true"]').forEach(button=>button.setAttribute('aria-expanded','false'))}
document.querySelectorAll('.app-menu-trigger').forEach(button=>button.addEventListener('click',event=>{event.stopPropagation();const panel=button.nextElementSibling,opening=panel?.hidden;closeAppMenus();if(panel&&opening){panel.hidden=false;button.setAttribute('aria-expanded','true')}}));
document.addEventListener('click',event=>{if(!event.target.closest('.app-menu'))closeAppMenus();else if(event.target.closest('.app-menu-panel')&&(event.target.closest('button.app-menu-item')||event.target.closest('label.app-menu-item')))closeAppMenus()});
document.addEventListener('keydown',event=>{if(event.key==='Escape')closeAppMenus()});
$('#zoomSelect').addEventListener('change',closeAppMenus);
document.addEventListener('click',e=>{if(!$('#scoreSizeMenu').hidden&&!e.target.closest('#scoreSizeMenu')&&!e.target.closest('#ctxScoreSize'))closeScoreSizeMenu()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeScoreSizeMenu()});
$('#scoreSvg').addEventListener('contextmenu',e=>{
  if(state.editorMode!=='edit')return;
  if(e.target.closest?.('.note'))return;
  const index=scoreMeasureAtClientPoint(e.clientX,e.clientY);if(index<0)return;
  e.preventDefault();e.stopPropagation();openScoreSizeMenu(index,e.clientX,e.clientY);
});
$('#lyricsNav').addEventListener('contextmenu',e=>{
  if(state.editorMode!=='edit')return;const chip=e.target.closest?.('.lyrics-flow-chip');if(!chip)return;const syl=getSyllable(chip.dataset.syllableId),note=syl?.attachedNoteIds?.map(id=>state.project.notes.find(item=>item.id===id)).find(Boolean);if(!note)return;const index=measureIndexAtSample(note.startSample,buildMeasures(state.project));e.preventDefault();e.stopPropagation();openScoreSizeMenu(index,e.clientX,e.clientY);
});
$('#scoreSvg').addEventListener('click',e=>{
  const note=e.target.closest?.('g.note');
  if(note){selectNote(note.dataset.id);return}
  if(e.target.closest?.('.score-item'))return;
  if(e.target===$('#scoreSvg')||e.target.classList?.contains('staffline')||e.target.classList?.contains('barline')){
    if(state.selectedId){state.selectedId=null;renderScore();updatePianoKeyboard()}
  }
});
$('#scoreSvg').addEventListener('dblclick',e=>{
  if(state.editorMode!=='edit'||e.target.closest?.('g.note, .score-item'))return;
  if(e.target===$('#scoreSvg')||e.target.classList?.contains('staffline')||e.target.classList?.contains('barline'))addNoteAtScorePoint(e);
});
/* ================= V5.4 (R4/R5/R6) =================
   Double-click inline edit + drag-to-fix for everything on the preview,
   paged score view, piano roll from the same SSOT, server exports.
   All lyric/meta rendering uses textContent, never innerHTML. */
const KEY_NAMES=['C','C#','D','D#','E','F','F#','G','G#','A','A#','B'];
function shiftKeyName(key,semi){
  if(!key)return null;
  const m=String(key).match(/^([A-G][#b]?)(m|minor| Minor)?/);
  if(!m)return key;
  let root=m[1].replace('Bb','A#').replace('Db','C#').replace('Eb','D#').replace('Gb','F#').replace('Ab','G#');
  const idx=KEY_NAMES.indexOf(root);if(idx<0)return key;
  const next=KEY_NAMES[(idx+semi%12+12)%12];
  return next+(m[2]? 'm':'');
}
function shiftChordSymbol(sym,semi){
  if(!sym)return sym;
  const m=String(sym).match(/^([A-G][#b]?)(.*)$/);
  if(!m)return sym;
  const root=shiftKeyName(m[1],semi);
  return (root||m[1])+m[2];
}
function renderV54Meta(){
  const p=state.project;if(!p)return;
  const proj=p.project||{};
  const st=$('#songSubtitle');if(st)st.textContent=proj.subtitle||'';
  const cr=$('#songCredits');
  if(cr){
    const composer=String(proj.composer||'').trim(),lyricist=String(proj.lyricist||'').trim();
    cr.textContent=[composer&&'Nhạc: '+composer,lyricist&&'Lời: '+lyricist].filter(Boolean).join('\n');
    cr.dataset.missing=String(!composer||!lyricist);
  }
  const kb=$('#keyBadge');if(kb)kb.textContent=proj.key||p.analysis?.key||'—';
}
function renderPageFoot(){
  const p=state.project;if(!p)return;
  const measures=buildMeasures(p),ranges=scoreSystemRanges(measures.length),pageSize=Math.max(1,state.pageSize||8),systems=ranges.length,total=Math.max(1,Math.ceil(systems/pageSize));
  if(!measures.length){const label=$('#pageLabel'),range=$('#pageMeasures');if(label)label.textContent='Score';if(range)range.textContent='Nhập BPM để chia bars';return}
  let page=0;
  if(state.viewMode==='all'){
    const shell=$('#scoreShell'),svg=$('#scoreSvg');
    if(shell&&svg&&systems){const shellRect=shell.getBoundingClientRect(),focusY=shellRect.top+Math.max(24,shell.clientHeight*.46),sheets=[...svg.querySelectorAll('.a4-page-surface[data-page]')].map(sheet=>{const rect=sheet.getBoundingClientRect(),index=Number(sheet.dataset.page)||0,dist=focusY<rect.top?rect.top-focusY:focusY>rect.bottom?focusY-rect.bottom:0;return{index,dist,top:rect.top}});if(sheets.length)page=sheets.sort((a,b)=>a.dist-b.dist||a.top-b.top)[0].index}
  }else page=Math.max(0,state.page||0);
  page=Math.min(total-1,Math.max(0,page));state._page=page;state._totalPages=total;
  const firstSystem=page*pageSize,lastSystem=Math.min(ranges.length,firstSystem+pageSize),first=(ranges[firstSystem]?.start??0)+1,last=(ranges[lastSystem-1]?.end??0),label=$('#pageLabel'),range=$('#pageMeasures');
  if(label)label.textContent=`Trang ${page+1}/${total}`;
  if(range)range.textContent=`Ô nhịp ${first}–${last} / ${measures.length}`;
}
function renderA4PageFrames(svg,systems,width,sysStart=0,sysEnd=systems){
  const geometry=state._pageGeometry;if(!geometry)return;
  const pageSize=Math.max(1,geometry.pageSize||8),total=Math.max(1,Math.ceil(systems/pageSize)),all=state.viewMode==='all',pages=all?Array.from({length:total},(_,i)=>i):[Math.max(0,Math.min(total-1,state.page||0))],bleed=18;
  const title=String(state.project?.lyricsDocument?.title||state.project?.project?.title||'Untitled score').trim(),author=[state.project?.project?.composer,state.project?.project?.lyricist].map(value=>String(value||'').trim()).filter(Boolean).join(' · '),footerText=author?`${title} — ${author}`:title;
  for(const page of pages){
    const pageStart=all?(geometry.pageStarts[page]||0):0,pageHeight=all?(geometry.pageHeights[page]||geometry.metrics.bodyHeight):geometry.metrics.firstBodyHeight;
    const sheet=document.createElementNS(NS,'rect');sheet.dataset.page=String(page);sheet.setAttribute('x',String(-bleed));sheet.setAttribute('y',String(pageStart));sheet.setAttribute('width',String(width+bleed*2));sheet.setAttribute('height',String(pageHeight));sheet.setAttribute('class','a4-page-surface');svg.insertBefore(sheet,svg.firstChild);
    if(all&&page<total-1){const nextStart=geometry.pageStarts[page+1]||pageStart+pageHeight+geometry.gap,separator=document.createElementNS(NS,'rect');separator.dataset.page=String(page);separator.setAttribute('x',String(-bleed));separator.setAttribute('y',String(pageStart+pageHeight));separator.setAttribute('width',String(width+bleed*2));separator.setAttribute('height',String(Math.max(1,nextStart-pageStart-pageHeight)));separator.setAttribute('class','a4-page-separator');svg.insertBefore(separator,svg.firstChild)}
    const rule=document.createElementNS(NS,'line'),ruleY=pageStart+pageHeight-31;rule.setAttribute('x1','48');rule.setAttribute('x2',String(width-42));rule.setAttribute('y1',String(ruleY));rule.setAttribute('y2',String(ruleY));rule.setAttribute('class','a4-page-footer-rule');svg.appendChild(rule);
    const text=document.createElementNS(NS,'text');text.setAttribute('x','48');text.setAttribute('y',String(pageStart+pageHeight-14));text.setAttribute('class','a4-page-footer-title');text.textContent=footerText;svg.appendChild(text);
    const number=document.createElementNS(NS,'text');number.setAttribute('x',String(width-42));number.setAttribute('y',String(pageStart+pageHeight-14));number.setAttribute('text-anchor','end');number.setAttribute('class','a4-page-footer-number');number.textContent=`${page+1}/${total}`;svg.appendChild(number);
  }
}
function deleteLyricsSection(doc,section){
  const index=doc.sections.indexOf(section),target=doc.sections[index-1]||doc.sections[index+1];
  if(!target)return;
  for(const pid of section.phraseIds||[]){const phrase=doc.phrases.find(x=>x.id===pid);if(phrase){phrase.sectionId=target.id;if(!target.phraseIds.includes(pid))target.phraseIds.push(pid)}}
  for(const cid of section.cueIds||[]){const cue=doc.cues.find(x=>x.id===cid);if(cue){cue.sectionId=target.id;if(!target.cueIds.includes(cid))target.cueIds.push(cid)}}
  for(const syl of doc.syllables)if(syl.sectionId===section.id)syl.sectionId=target.id;
  doc.sections=doc.sections.filter(x=>x!==section);doc.sections.forEach((s,i)=>s.order=i);
  const sectionNames=new Map(doc.sections.map(s=>[s.id,s.name]));
  for(const syl of state.project.syllables||[])syl.section=sectionNames.get(doc.syllables.find(x=>x.id===syl.id)?.sectionId)||syl.section;
  syncSectionTimeline(state.project,doc);
}
function renderScoreOverlays(svg,p,measures,w,left,right,systemH,sysStart,sysEnd,mPerSystem){
  const sr=p.source.sampleRate||44100;
  const sysTop=s=>ScoreLayoutEngine.SYSTEM_TOP+systemTopOffset(s,sysStart);
  const doc=ensureLyricsDocument();if(doc&&doc.timelineVersion!==3)syncSectionTimeline(p,doc);
  for(const sec of (doc?.sections||[])){
    const sample=Number.isFinite(sec.startSample)?sec.startSample:0,mi=measureIndexAtSample(sample,measures);if(mi<0)continue;
    const sysAbs=scoreSystemForMeasure(mi);if(sysAbs<sysStart||sysAbs>=sysEnd)continue;
    const x=sampleToX(sr,sample,measures,w,left,right,mPerSystem),top=sysTop(sysAbs);
    const staffTop=top+(state._systemLaneLayouts?.[sysAbs]?.staffOffset||50),rule=document.createElementNS(NS,'line');rule.dataset.scoreSystem=String(sysAbs);rule.setAttribute('x1',x);rule.setAttribute('x2',x);rule.setAttribute('y1',staffTop-2);rule.setAttribute('y2',staffTop+50);rule.setAttribute('class','section-boundary');svg.appendChild(rule);
  }
  // Tempo labels (per-segment, from tempoMap) — double-click to edit BPM.
  for(const t of (p.project?.tempoMap||[])){
    const mi=measures.findIndex(m=>t.startSample>=m.startSample&&t.startSample<m.endSample);
    if(mi<0)continue;const sysAbs=scoreSystemForMeasure(mi);
    if(sysAbs<sysStart||sysAbs>=sysEnd)continue;
  const x=sampleToX(sr,t.startSample,measures,w,left,right,mPerSystem);
 const tx=document.createElementNS(NS,'text');tx.dataset.scoreSystem=String(sysAbs);tx.classList.add('score-item');
     tx.setAttribute('x',x);tx.setAttribute('y',sysTop(sysAbs)+12);tx.setAttribute('text-anchor','middle');tx.setAttribute('dominant-baseline','central');tx.setAttribute('font-size',String(scoreNum('--score-lyric-size',16.25)));tx.setAttribute('class','tempo-mark score-item');tx.textContent=`♩=${(+t.bpm).toFixed(0)}`;
    tx.addEventListener('dblclick',ev=>{ev.stopPropagation();
      openInlineEditor(ev.clientX,ev.clientY,{title:'Tốc độ (BPM) — đoạn này',
        fields:[{label:'BPM',key:'bpm',value:String(t.bpm)}],
        hint:'Enter áp dụng · Esc hủy. Đổi tempo ở đây đổi cả ô nhịp sau nó.',
        onApply:v=>pushCommand('Edit tempo',()=>{t.bpm=Math.max(20,Math.min(400,+v.bpm||120));renderTempoMap();renderScore()}),
        onDelete:()=>pushCommand('Delete tempo',()=>{state.project.project.tempoMap=state.project.project.tempoMap.filter(x=>x!==t)})});
    });
    tx.addEventListener('mousedown',ev=>{ev.stopPropagation();startDragTimedMark(t,ev,'tempo')});
    svg.appendChild(tx);
  }
  // Chords above the staff — draggable, double-click to edit.
  const chords=chordFlow(p);for(const c of chords){
    const displaySample=refinedDisplaySampleForChord(c,p),mi=measureIndexAtSample(displaySample,measures);
    if(mi<0)continue;const sysAbs=scoreSystemForMeasure(mi);
    if(sysAbs<sysStart||sysAbs>=sysEnd)continue;
    const x=sampleToX(sr,displaySample,measures,w,left,right,mPerSystem),slot=state._scoreTimeWarp.systems.get(sysAbs)?.slots?.[mi-scoreSystemRange(sysAbs).start],measureNumberX=slot?(slot.width<42?slot.left+slot.width/2:slot.left+4):x,colocated=chords.filter(item=>Math.abs(refinedDisplaySampleForChord(item,p)-displaySample)<=1),colocatedIndex=Math.max(0,colocated.findIndex(item=>item.id===c.id)),colocatedWidths=colocated.map(item=>scoreChordWidth(item.symbol)),clusterWidth=colocatedWidths.reduce((sum,width)=>sum+width,Math.max(0,colocatedWidths.length-1)*4),clusterOffset=-clusterWidth/2+colocatedWidths.slice(0,colocatedIndex).reduce((sum,width)=>sum+width,0)+scoreChordWidth(c.symbol)/2,clusterShift=x-clusterWidth/2<measureNumberX+8?measureNumberX+8-(x-clusterWidth/2):0,drawX=x+clusterOffset+clusterShift,systemStaffTop=sysTop(sysAbs)+(state._systemLaneLayouts?.[sysAbs]?.staffOffset||50);
    const tx=document.createElementNS(NS,'text');tx.dataset.scoreSystem=String(sysAbs);
     tx.setAttribute('x',drawX);tx.setAttribute('text-anchor','middle');tx.setAttribute('y',ScoreLayoutEngine.laneY(systemStaffTop).measure);tx.style.fontSize=`${scoreNum('--score-chord-size',12)*SCORE_CHORD_SCALE}px`;tx.setAttribute('data-anchor-note-id',c.anchorNoteId||'');tx.setAttribute('data-start-sample',String(c.startSample));tx.setAttribute('aria-label',`${c.symbol}, bar ${chordBarBeat(c.startSample,p,measures).bar}, beat ${chordBarBeat(c.startSample,p,measures).beat.toFixed(1)}${chordAnchorNote(c,p)?`, linked to ${chordAnchorLabel(c,p)}`:''}`);
    tx.setAttribute('class','chord-text score-item');tx.textContent=c.symbol;
     tx.addEventListener('dblclick',ev=>{ev.stopPropagation();if(Date.now()<(state._ignoreChordEditUntil||0)){ev.preventDefault();return}openChordEditor(c,ev.clientX,ev.clientY)});
    tx.addEventListener('mousedown',ev=>{ev.stopPropagation();startDragChord(c,ev)});
    svg.appendChild(tx);
  }
  // Dynamics below the lyrics line — double-click to edit.
  for(const d of (p.project?.dynamics||[])){
    const mi=measures.findIndex(m=>d.startSample>=m.startSample&&d.startSample<m.endSample);
    if(mi<0)continue;const sysAbs=scoreSystemForMeasure(mi);
    if(sysAbs<sysStart||sysAbs>=sysEnd)continue;
    const x=sampleToX(sr,d.startSample,measures,w,left,right,mPerSystem);
    const dynamicsY=sysTop(sysAbs)+(state._systemLaneLayouts?.[sysAbs]?.dynamicsOffset||168);
    const tx=document.createElementNS(NS,'text');tx.dataset.scoreSystem=String(sysAbs);
    tx.setAttribute('x',x);tx.setAttribute('y',dynamicsY);
    tx.setAttribute('class','dynamic-mark score-item');tx.textContent=d.marking;
    tx.addEventListener('dblclick',ev=>{ev.stopPropagation();
      openInlineEditor(ev.clientX,ev.clientY,{title:'Dynamics',
        fields:[{label:'Dấu (pp/p/mp/mf/f/ff)',key:'marking',value:d.marking}],
        hint:'Enter áp dụng · Esc hủy.',
        onApply:v=>pushCommand('Edit dynamics',()=>{d.marking=(v.marking||'mp').trim();renderScore()}),
        onDelete:()=>pushCommand('Delete dynamics',()=>{state.project.project.dynamics=state.project.project.dynamics.filter(x=>x!==d)})});
    });
    tx.addEventListener('mousedown',ev=>{ev.stopPropagation();startDragTimedMark(d,ev,'dynamics')});
    svg.appendChild(tx);
  }
}
function renderPianoRoll(){
  const cv=$('#pianoRoll');if(!cv)return;
  const p=state.project;const ctx=cv.getContext('2d');
  const W=cv.clientWidth||800,H=110;const dpr=Math.min(2,window.devicePixelRatio||1);
  cv.width=W*dpr;cv.height=H*dpr;ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,W,H);ctx.fillStyle='#0f1114';ctx.fillRect(0,0,W,H);
  state._prBlocks=[];
  if(!p||!p.notes.length){ctx.fillStyle='#7b828c';ctx.font='12px sans-serif';ctx.fillText('Chưa có note.',12,20);return}
  const sr=p.source.sampleRate||44100,dur=p.source.duration||1;
  const midis=p.notes.map(n=>n.midi),lo=Math.min(...midis)-2,hi=Math.max(...midis)+2;
  for(const n of p.notes){
    const x=(n.startSample/sr/dur)*W,w2=Math.max(2,((n.endSample-n.startSample)/sr/dur)*W);
    const y=H-((n.midi-lo)/(hi-lo))*H;
    ctx.fillStyle=n.id===state.selectedId?'#ff6b35':(n.confidence<.65?'#ff9f0a':'#4d8dff');
    ctx.fillRect(x,y-8,w2,10);
    state._prBlocks.push({x,w:w2,y:y-8,h:10,id:n.id});
  }
  if(!state._prBound){
    state._prBound=true;
    cv.addEventListener('click',e=>{
      const r=cv.getBoundingClientRect(),mx=e.clientX-r.left,my=e.clientY-r.top;
      const b=state._prBlocks.find(b=>mx>=b.x&&mx<=b.x+b.w&&my>=b.y&&my<=b.y+b.h);
      if(b){selectNote(b.id);const n=getNote(b.id);if(n)audio.currentTime=audioTimeAtScoreSample(n.startSample,state.project);}
    });
  }
}
/* ---- generic inline editor popup (title / subtitle / credits / chord / tempo / dynamics) ---- */
function ensureEditPopup(){
  let el=$('#editPopup');
  if(el)return el;
  el=document.createElement('div');el.id='editPopup';el.className='edit-popup';
  el.innerHTML='<div class="popup-head"><h4></h4><div class="popup-actions"><button class="btn danger" data-act="delete" style="display:none">Xóa từ</button><button class="btn primary" data-act="ok">Áp dụng (Enter)</button><button class="btn" data-act="cancel">Hủy (Esc)</button></div></div><div class="popup-extra-actions"></div><div class="fields"></div><div class="hint"></div>';
  document.body.appendChild(el);return el;
}
function openInlineEditor(x,y,opts){
  const el=ensureEditPopup();
  el.querySelector('h4').textContent=opts.title||'Sửa';
  const extra=el.querySelector('.popup-extra-actions');extra.replaceChildren();
  for(const action of opts.extraActions||[]){const button=document.createElement('button');button.type='button';button.className='btn'+(action.primary?' primary':'');button.textContent=action.label;button.title=action.title||action.label;button.onclick=()=>{el.style.display='none';action.run?.()};extra.appendChild(button)}
  extra.style.display=extra.childElementCount?'flex':'none';
  const fieldsEl=el.querySelector('.fields');fieldsEl.textContent='';
  const inputs={};
  for(const f of opts.fields){
    const lab=document.createElement('label');
    lab.style.cssText='display:block;font-size:11px;color:var(--muted);margin:6px 0 3px';
    lab.textContent=f.label;
    const inp=document.createElement('input');
    inp.type=f.type||'text';if(f.min!=null)inp.min=f.min;if(f.max!=null)inp.max=f.max;if(f.step!=null)inp.step=f.step;
    inp.value=f.value||'';inp.style.cssText='width:100%;border:1px solid var(--line);border-radius:8px;padding:7px 8px';
    inp.dataset.key=f.key;fieldsEl.append(lab,inp);inputs[f.key]=inp;
  }
  el.querySelector('.hint').textContent=opts.hint||'Enter áp dụng · Esc hủy.';
  el.style.display='block';
  el.style.left=Math.min(innerWidth-440,Math.max(10,x))+'px';
  el.style.top=Math.min(innerHeight-260,Math.max(58,y))+'px';
  const first=fieldsEl.querySelector('input');if(first){first.focus();first.select()}
  const close=()=>{el.style.display='none'};
  const apply=()=>{const v={};for(const k in inputs)v[k]=inputs[k].value;close();opts.onApply&&opts.onApply(v)};
  const del=el.querySelector('[data-act="delete"]');del.style.display=opts.onDelete?'':'none';del.onclick=()=>{close();opts.onDelete&&opts.onDelete()};
  el.querySelector('[data-act="ok"]').onclick=apply;
  el.querySelector('[data-act="cancel"]').onclick=close;
  el.onkeydown=e=>{
    if(e.key==='Enter'){e.preventDefault();apply()}
    else if(e.key==='Escape'){e.preventDefault();close()}
    e.stopPropagation();
  };
}
function updateLyricSelectionVisuals(id=state.selectedLyricId){
  const svg=$('#scoreSvg');if(!svg)return;
  svg.querySelectorAll('.lyric-selected,.selected-lyric').forEach(node=>node.classList.remove('lyric-selected','selected-lyric'));
  svg.querySelectorAll('g.note.selected').forEach(group=>{group.classList.remove('selected');group.querySelector('.duration-guide')?.remove();group.querySelector('.duration-handle')?.remove()});
  const syl=id?getSyllable(id):null;if(!syl)return;
  const linkedIds=new Set(syl.attachedNoteIds||[]);
  for(const group of svg.querySelectorAll('g.note')){const note=getNote(group.dataset.id);if(linkedIds.has(group.dataset.id)||note?.lyricSyllableId===id||note?.lyricSyllableIds?.includes(id))group.classList.add('lyric-selected')}
  for(const item of svg.querySelectorAll('.beam-group[data-note-ids],.melisma-tie[data-note-ids],.melisma-slur[data-note-ids]'))if((item.dataset.noteIds||'').split(/\s+/).some(noteId=>linkedIds.has(noteId)))item.classList.add('lyric-selected');
  for(const label of svg.querySelectorAll('.lyric[data-syllable-id]'))if(label.dataset.syllableId===id)label.classList.add('selected-lyric');
}
function selectLyricWord(syl,element,event){
  if(!syl||state.editorMode!=='edit')return;
  const box=element?.getBoundingClientRect?.(),x=event?.clientX??box?.left??innerWidth/2,y=event?.clientY??box?.bottom??innerHeight/2;
  state.selectedLyricId=syl.id;state.selectedId=null;updateAudioFlowSelection();
  document.querySelectorAll('.lyrics-flow-chip').forEach(chip=>chip.classList.toggle('selected',chip.dataset.syllableId===syl.id));
  document.querySelectorAll('.lyric-edit-chip').forEach(chip=>chip.classList.toggle('selected',chip.dataset.syllableId===syl.id));
  const first=lyricFrameNotes(syl)[0];
  if(first){audio.currentTime=audioTimeAtScoreSample(first.startSample,state.project);syncScoreToTime(audio.currentTime,{force:true,scroll:true})}
  updateLyricSelectionVisuals(syl.id);updatePlayhead();updatePianoKeyboard();openLyricWordPopup(syl,x,y);
}
function clearLyricSelection(){
  const selected=state.selectedLyricId?getSyllable(state.selectedLyricId):null;state.selectedLyricId=null;
  if(selected&&selected.attachedNoteIds?.includes(state.selectedId))state.selectedId=null;
  closeEditPopup();updateLyricSelectionVisuals(null);renderLyricsNav();updatePianoKeyboard();
}
function phraseRawFromSegments(phrase,doc){
  const parts=[];let syllableIndex=0;const markers=phrase.chordMarkers||[],addMarkers=syllableId=>{for(const marker of markers){const anchorExists=!!marker.anchorSyllableId&&doc.syllables.some(item=>item.id===marker.anchorSyllableId),matches=anchorExists?marker.anchorSyllableId===syllableId:(Number(marker.syllableIndex)||0)===syllableIndex;if(matches)parts.push(`{${marker.symbol}}`)}};for(const segment of phrase.segments||[]){
    if(segment.type==='SYLLABLE'){addMarkers(segment.syllableId);const syl=doc.syllables.find(item=>item.id===segment.syllableId);if(syl){parts.push(syl.rawText||syl.text);syllableIndex++}}
    else if(segment.type==='BREAK')parts.push(segment.strength==='STRONG'?'//':segment.strength==='ALTERNATE'?'|':'/');
  }addMarkers();
  return parts.join(' ').replace(/\s+([,.;:!?])/gu,'$1').trim();
}
function updateLyricsSourcePhrase(doc,phrase){
  if(!doc||!phrase||phrase.manual)return;
  const lines=String(doc.rawSource||'').split(/\r?\n/);let phraseOrder=0,target=-1;
  for(let i=0;i<lines.length;i++){
    const line=lines[i],trimmed=line.trim();if(!trimmed||/^#\s+/.test(trimmed)&&!/^##/.test(trimmed)||/^(?:##\s*)?\[.+\]$/.test(trimmed)||/^#{2,}\s*/.test(trimmed))continue;
    if(phraseOrder++===phrase.order){target=i;break}
  }
  if(target>=0)lines[target]=phrase.raw;
  doc.rawSource=lines.join('\n');state.project.lyricsText=doc.rawSource;state.rawLyricsDraft=null;$('#lyricsInput').value=doc.rawSource;
}
function openLyricWordPopup(syl,x,y){
  openInlineEditor(x,y,{title:'Lyrics word',fields:[{label:'Word / syllable',key:'text',value:syl.text}],extraActions:[
    {label:'Break +1 note',title:'Shift this word and all following words forward by one existing note',run:()=>breakLyricsBeforeWord(syl)},
    {label:'+ Add word',title:'Insert one word after this word and assign it to an existing note',run:()=>promptAddLyricWordAfter(syl,x,y)}
  ],hint:'Words keep their supplied order. Break moves this word and later words one note forward; note events stay unchanged.',onApply:value=>{
    const text=String(value.text||'').trim();if(!text){toast('A lyric word cannot be empty; use Delete to remove it.');return}
    pushCommand('Edit lyric word',()=>{
    const extension=String(syl.rawText||'').match(/(?:\.{2,}|…+|_{2,}|-{2,}|—{2,}|[,;:!?]+)$/u)?.[0]||'';
    syl.text=text;syl.rawText=text+extension;syl.normalizedText=text.toLocaleLowerCase('vi');syl.source='USER_EDIT';
    const doc=state.project.lyricsDocument,phrase=doc.phrases.find(item=>item.id===syl.phraseId);if(phrase){phrase.raw=phraseRawFromSegments(phrase,doc);updateLyricsSourcePhrase(doc,phrase)}
    syncCanonicalLyricsFromDoc();syncSectionTimeline(state.project,doc);
    });
  },onDelete:()=>deleteLyricWord(syl)});
}
function breakLyricsBeforeWord(syl){
  const project=state.project,notes=[...(project?.notes||[])].sort((a,b)=>a.startSample-b.startSample);if(!project||!syl||!notes.length)return;
  const indexById=new Map(notes.map((note,index)=>[note.id,index])),frame=lyricFrameNotes(syl),current=frame.length?indexById.get(frame[0].id):notes.reduce((best,note,index)=>Math.abs(note.startSample-(Number(syl.targetSample)||0))<Math.abs(notes[best].startSample-(Number(syl.targetSample)||0))?index:best,0),target=notes[(current??-1)+1];
  if(!target){toast('There is no following MIDI note to break into; add or import the missing note first.');return}
  if(!shiftLyricPhraseToNote(syl,target,{markBreak:true}))toast('Break would push a word beyond the available MIDI notes or create a third word on one note.');
}
function promptAddLyricWordAfter(syl,x,y){
  openInlineEditor(x,y,{title:'Add lyric word',fields:[{label:'One word / syllable',key:'text',value:''}],hint:'The new word is inserted after the selected word and linked to an existing note. MIDI notes are not changed.',onApply:value=>insertLyricWordAfter(syl,value.text)});
}
function insertLyricWordAfter(syl,rawText){
  const project=state.project,doc=project?.lyricsDocument,text=String(rawText||'').trim();if(!project||!doc||!syl||!text)return;
  const phrase=doc.phrases.find(item=>item.id===syl.phraseId),section=doc.sections.find(item=>item.id===syl.sectionId),spoken=doc.syllables.filter(item=>item.kind!=='PLACEHOLDER'),wordOrder=spoken.findIndex(item=>item.id===syl.id);
  if(!phrase||!section||wordOrder<0)return toast('Could not locate the selected lyric phrase.');
  const parsed=parseLyricLine(text,section.id,phrase.order);if(parsed.syllables.length!==1)return toast('Add one lyric word at a time; split a phrase into separate chips.');
  const notes=[...project.notes].sort((a,b)=>a.startSample-b.startSample);if(!notes.length)return toast('Load or create MIDI notes before adding a lyric word.');
  const indexById=new Map(notes.map((note,index)=>[note.id,index])),selectedFrame=lyricFrameNotes(syl),selectedIndices=selectedFrame.map(note=>indexById.get(note.id)).filter(Number.isInteger);
  if(!selectedIndices.length)return toast('Place this word on a note before adding another word after it.');
  const ownerCount=new Map();for(const word of spoken)for(const id of new Set(word.attachedNoteIds||[])){const index=indexById.get(id);if(index!=null)ownerCount.set(index,(ownerCount.get(index)||0)+1)}
  const shareIndex=selectedIndices.find(index=>(ownerCount.get(index)||0)<2),targetIndex=shareIndex??Math.max(...selectedIndices)+1;
  if(targetIndex<0||targetIndex>=notes.length)return toast('No later MIDI note is available for the new word.');
  const suffix=spoken.slice(wordOrder+1),targetOwners=spoken.filter(word=>(word.attachedNoteIds||[]).some(id=>indexById.get(id)===targetIndex)),mustShift=targetOwners.some(word=>suffix.some(item=>item.id===word.id));
  const shiftedIndices=new Map();if(mustShift){
    for(const word of suffix){const ids=[...new Set(word.attachedNoteIds||[])],indices=ids.map(id=>indexById.get(id)).filter(Number.isInteger).map(index=>index+1);if(indices.some(index=>index<0||index>=notes.length))return toast('There is no spare MIDI note at the end to insert a word without changing the melody.');shiftedIndices.set(word.id,indices)}
  }
  const finalOwners=new Map();for(const word of spoken){const isSuffix=suffix.some(item=>item.id===word.id),indices=mustShift&&isSuffix?(shiftedIndices.get(word.id)||[]):[...new Set(word.attachedNoteIds||[])].map(id=>indexById.get(id)).filter(Number.isInteger);for(const index of new Set(indices))finalOwners.set(index,(finalOwners.get(index)||0)+1)}
  if((finalOwners.get(targetIndex)||0)>=2)return toast('That note already has two words; there is no legal lyric slot here.');
  finalOwners.set(targetIndex,(finalOwners.get(targetIndex)||0)+1);if([...finalOwners.values()].some(count=>count>2))return toast('This insert would put three words on one note. Choose another alignment point.');
  const localOrder=phrase.syllableIds.indexOf(syl.id),segmentIndex=phrase.segments.findIndex(segment=>segment.type==='SYLLABLE'&&segment.syllableId===syl.id);if(localOrder<0||segmentIndex<0)return toast('Could not locate the selected word in its phrase.');
  const added=parsed.syllables[0];added.phraseId=phrase.id;added.sectionId=section.id;added.order=localOrder+1;added.attachedNoteIds=[notes[targetIndex].id];added.targetSample=notes[targetIndex].startSample;added.source='USER_EDIT';added.needs_review=false;
  const nextSegment=segmentIndex+1;let insertSegmentAt=nextSegment;if(phrase.segments[insertSegmentAt]?.type==='SUSTAIN_HINT'&&phrase.segments[insertSegmentAt].syllableId===syl.id)insertSegmentAt++;
  const newSegments=parsed.phrase.segments.map(segment=>({...segment,syllableId:added.id}));
  pushCommand('Add lyric word and align following words',()=>{
    if(mustShift)for(const word of suffix){const indices=shiftedIndices.get(word.id)||[];word.attachedNoteIds=indices.map(index=>notes[index].id);if(word.attachedNoteIds.length)word.targetSample=notes[indices[0]].startSample;else{const around=Math.max(0,notes.findIndex(note=>note.startSample>=Number(word.targetSample||0)));word.targetSample=notes[Math.min(notes.length-1,around+1)]?.startSample??word.targetSample}word.source='USER_EDIT'}
    phrase.syllableIds.splice(localOrder+1,0,added.id);phrase.segments.splice(insertSegmentAt,0,...newSegments);doc.syllables.splice(doc.syllables.indexOf(syl)+1,0,added);
    for(const id of phrase.syllableIds){const item=doc.syllables.find(candidate=>candidate.id===id);if(item)item.order=phrase.syllableIds.indexOf(id)}
    phrase.raw=phraseRawFromSegments(phrase,doc);updateLyricsSourcePhrase(doc,phrase);state.selectedLyricId=added.id;state.selectedId=null;
    repairLyricCoverage(project,doc);syncCanonicalLyricsFromDoc(project);syncSectionTimeline(project,doc);
  });toast(`Added “${added.text}” after “${syl.text}” on MIDI note ${noteName(notes[targetIndex].midi)}${mustShift?' · following words shifted +1 note':''}`);
}
function deleteLyricWord(syl){
  const project=state.project,doc=project?.lyricsDocument;if(!project||!doc||!syl)return;
  const spoken=doc.syllables.filter(item=>item.kind!=='PLACEHOLDER'),index=spoken.findIndex(item=>item.id===syl.id);if(index<0)return;
  const notes=[...project.notes].sort((a,b)=>a.startSample-b.startSample),noteIndex=new Map(notes.map((note,i)=>[note.id,i])),removedFrame=(syl.attachedNoteIds||[]).map(id=>noteIndex.get(id)).filter(Number.isInteger),shiftBy=removedFrame.length?new Set(removedFrame).size:0,shiftedCount=spoken.length-index-1;
  pushCommand('Delete lyric word and shift following words',()=>{
    if(shiftBy){for(const word of spoken.slice(index+1)){const ids=(word.attachedNoteIds||[]).map(id=>noteIndex.get(id)).filter(Number.isInteger).map(i=>notes[Math.max(0,i-shiftBy)]?.id).filter(Boolean);word.attachedNoteIds=[...new Set(ids)];if(word.attachedNoteIds.length){const first=notes.find(note=>note.id===word.attachedNoteIds[0]);if(first)word.targetSample=first.startSample;word.source='USER_EDIT'}}}
    const phrase=doc.phrases.find(item=>item.id===syl.phraseId),section=doc.sections.find(item=>item.id===syl.sectionId);
    if(phrase){phrase.syllableIds=(phrase.syllableIds||[]).filter(id=>id!==syl.id);phrase.segments=(phrase.segments||[]).filter(part=>part.syllableId!==syl.id);for(const id of phrase.syllableIds){const item=doc.syllables.find(candidate=>candidate.id===id);if(item)item.order=phrase.syllableIds.indexOf(id)}phrase.raw=phraseRawFromSegments(phrase,doc);if(!phrase.syllableIds.length){doc.phrases=doc.phrases.filter(item=>item.id!==phrase.id);if(section)section.phraseIds=(section.phraseIds||[]).filter(id=>id!==phrase.id)}updateLyricsSourcePhrase(doc,phrase)}
    doc.syllables=doc.syllables.filter(item=>item.id!==syl.id);repairLyricCoverage(project,doc);syncCanonicalLyricsFromDoc(project);syncSectionTimeline(project,doc);state.selectedLyricId=null;state.selectedId=null;
  });
  toast(`Deleted “${syl.text}” · shifted ${shiftedCount} following word${shiftedCount===1?'':'s'} forward; note events stayed in place`);
}
/* ---- lyric editor popup (ref Songscription: chips + shortcuts) ---- */
function openLyricEditor(n,x,y){
  const el=ensureEditPopup();
  const doc=ensureLyricsDocument();
  const flowWords=lyricFlowWords(doc),linked=lyricSyllablesForNote(n),cur=linked.find(s=>s.id===state.selectedLyricId)||linked[0]||null;
  el.querySelector('h4').textContent='Lời — '+(cur?.section||doc?.sections?.[0]?.name||'');
  const fieldsEl=el.querySelector('.fields');fieldsEl.textContent='';
  const inp=document.createElement('input');
  inp.value=cur?.text||'';inp.style.cssText='width:100%;border:1px solid var(--accent);border-radius:8px;padding:8px;font-size:14px';
  fieldsEl.appendChild(inp);
  const chips=document.createElement('div');chips.className='lyric-chips';
  for(const s of linked){
    const c=document.createElement('button');c.className='lyric-chip cur';
    c.type='button';c.textContent=s.text||'(trống)';
    c.title='Select this separate lyric word';c.onclick=()=>{if(cur&&inp.value!==cur.text)commitLyric(n,inp.value,cur.id);closeEditPopup();selectLyricWord(s,c,{clientX:x,clientY:y})};
    chips.appendChild(c);
  }
  if(!linked.length){const d=document.createElement('div');d.className='small';d.textContent='No lyric word is linked to this note yet. Enter one word to add a link.';chips.appendChild(d)}
  fieldsEl.appendChild(chips);
  el.querySelector('.hint').innerHTML='';
  const hint=el.querySelector('.hint');
  hint.textContent=linked.length>1?'Each chip is a distinct word ID linked to this note. Edit the selected word only; word order stays in the lyrics flow.':'One word ID stays linked to one or two note IDs. The lyrics flow keeps its supplied word order.';
  el.style.display='block';
  el.style.left=Math.min(innerWidth-440,Math.max(10,x))+'px';
  el.style.top=Math.min(innerHeight-320,Math.max(58,y))+'px';
  inp.focus();inp.select();
  const close=()=>{el.style.display='none'};
  const sorted=[...state.project.notes].sort((a,b)=>a.startSample-b.startSample);
  const idx=sorted.findIndex(nn=>nn.id===n.id);
  const nextNote=sorted[idx+1]||null;
  const commitAndMove=target=>{
    commitLyric(n,inp.value,cur?.id);
    if(target)openLyricEditor(target,x,y);else close();
  };
  inp.onkeydown=e=>{
    if(e.key==='Enter'){e.preventDefault();commitLyric(n,inp.value,cur?.id);close()}
    else if(e.key==='Escape'){e.preventDefault();close()}
    else if(e.key===' '&&!e.altKey&&!e.ctrlKey&&!e.metaKey){e.preventDefault();commitAndMove(nextNote)}
    else if(e.key==='-'&&!e.altKey){e.preventDefault();commitAndMove(nextNote)}
    else if(e.key==='_'&&!e.altKey){e.preventDefault();
      if(!cur)return toast('Enter a word before marking it sustained.');
      pushCommand('Extend lyric word',()=>{cur.sustainHint=true;cur.source='USER_EDIT';syncCanonicalLyricsFromDoc()});
      openLyricEditor(n,x,y);
    }
    else if((e.key==='-'||e.key==='_')&&e.altKey){e.preventDefault();
      const pos=inp.selectionStart||inp.value.length;
      inp.value=inp.value.slice(0,pos)+'-'+inp.value.slice(inp.selectionEnd||pos);
      inp.selectionStart=inp.selectionEnd=pos+1;
    }
    e.stopPropagation();
  };
  inp.onpaste=e=>{
    e.preventDefault();
    const text=(e.clipboardData||window.clipboardData).getData('text')||'';
    const words=text.split(/\s+/).filter(Boolean);
    if(!words.length)return;
    pushCommand('Paste lyric line',()=>{
      let ni=idx;
      for(const w of words){
        const nn=sorted[ni];if(!nn)break;
        setLyricForNote(nn,w);ni++;
      }
    });
    close();toast('Đã dán '+words.length+' âm tiết');
  };
  el.querySelector('[data-act="ok"]').onclick=()=>{commitLyric(n,inp.value,cur?.id);close()};
  el.querySelector('[data-act="cancel"]').onclick=close;
}
function commitLyric(n,text,targetSyllableId=null){
  const linked=lyricSyllablesForNote(n),syl=linked.find(item=>item.id===targetSyllableId)||linked.find(item=>item.id===state.selectedLyricId)||(linked.length===1?linked[0]:null);
  if(linked.length>1&&!syl)return toast('Select one lyric word ID before editing a note that carries multiple words.');
  pushCommand('Edit lyric word',()=>{setLyricForNote(n,text,syl?.id||null)});
}
/* ---- lyric frames: one word stays linked to one note or a two-note melisma ---- */
function startDragLyric(n,e,selectedSyllable=null){
  if(state.editorMode!=='edit'||e.button!==0)return;e.preventDefault();e.stopPropagation();
  const syl=selectedSyllable||(n.lyricSyllableId?getSyllable(n.lyricSyllableId):null),frame=lyricFrameNotes(syl);
  state._dragLyric={note:n,resizeNote:frame.at(-1)||n,syllableId:syl?.id||null,text:syl?.text||lyricForNote(n),element:e.currentTarget,sourceIsChip:!!e.currentTarget?.classList?.contains('lyric-edit-chip'),x0:e.clientX,y0:e.clientY,shift:e.shiftKey,moved:false};
  window.addEventListener('mousemove',onDragLyric);window.addEventListener('mouseup',endDragLyric);
}
function startDragUnassignedLyric(syl,e){
  if(state.editorMode!=='edit'||e.button!==0)return;e.preventDefault();e.stopPropagation();
  state._dragLyric={unassigned:true,note:null,resizeNote:null,syllableId:syl.id,text:syl.text,element:e.currentTarget,sourceIsChip:!!e.currentTarget?.classList?.contains('lyric-edit-chip'),x0:e.clientX,y0:e.clientY,shift:false,moved:false};
  window.addEventListener('mousemove',onDragLyric);window.addEventListener('mouseup',endDragLyric);
}
function onDragLyric(e){const d=state._dragLyric;if(!d?.element)return;const dx=e.clientX-d.x0,dy=e.clientY-d.y0;if(!d.moved&&Math.hypot(dx,dy)<4)return;d.moved=true;d.element.classList.add('lyric-drag-source');if(!d.ghost){d.ghost=document.createElement('div');d.ghost.className='lyric-drag-ghost';d.ghost.textContent=d.text||'Word';document.body.appendChild(d.ghost)}d.ghost.style.left=`${e.clientX}px`;d.ghost.style.top=`${e.clientY}px`}
function nearestNoteAt(x,y,maxDist,excludeId=null){
  const svg=$('#scoreSvg');if(!svg)return null;
  let best=null,bd=maxDist;
  for(const g of svg.querySelectorAll('g.note')){
    if(excludeId&&g.dataset.id===excludeId)continue;
    const r=g.getBoundingClientRect(),px=Math.max(r.left,Math.min(x,r.right)),py=Math.max(r.top,Math.min(y,r.bottom));
    const dd=Math.hypot(x-px,y-py);
    if(dd<bd){bd=dd;best=g}
  }
  return best?getNote(best.dataset.id):null;
}
function shiftLyricPhraseToNote(syl,target,{markBreak=false}={}){
  const p=state.project,doc=p?.lyricsDocument;if(!p||!doc||!syl||!target)return false;
  const words=lyricFlowWords(doc),selectedOrder=words.findIndex(word=>word.id===syl.id);if(selectedOrder<0)return false;
  const notes=[...p.notes].sort((a,b)=>a.startSample-b.startSample),indexById=new Map(notes.map((note,index)=>[note.id,index])),targetIndex=indexById.get(target.id);if(targetIndex==null)return false;
  const nearestIndex=sample=>{let best=0,distance=Infinity;for(let i=0;i<notes.length;i++){const next=Math.abs(notes[i].startSample-(Number(sample)||0));if(next<distance){distance=next;best=i}}return best};
  const original=words.map(word=>(word.attachedNoteIds||[]).map(id=>indexById.get(id)).filter(Number.isInteger)),selectedFrame=original[selectedOrder],currentIndex=selectedFrame[0]??nearestIndex(syl.targetSample),delta=targetIndex-currentIndex,planned=new Map();
  for(let i=0;i<selectedOrder;i++)planned.set(words[i].id,original[i]);
  let previousOldFirst=currentIndex,previousNewFirst=targetIndex;
  for(let i=selectedOrder;i<words.length;i++){
    const word=words[i],base=original[i],oldFirst=base[0]??nearestIndex(word.targetSample),offsets=base.length>1&&base[1]===base[0]+1?[0,1]:[0];
    let first=i===selectedOrder?targetIndex:oldFirst+delta;
    if(i>selectedOrder){if(oldFirst===previousOldFirst)first=previousNewFirst;else first=Math.max(first,previousNewFirst+1)}
    const indices=offsets.map(offset=>first+offset);if(indices.some(index=>index<0||index>=notes.length))return false;
    planned.set(word.id,indices);previousOldFirst=oldFirst;previousNewFirst=first;
  }
  if(!lyricFlowPlanIsSafe(p,doc,planned))return false;
  const deltaSamples=target.startSample-(selectedFrame.length?notes[selectedFrame[0]].startSample:Number(syl.targetSample)||target.startSample);
  pushCommand(markBreak?'Break lyrics +1 note':'Auto-shift lyric flow',()=>{
    for(let i=selectedOrder;i<words.length;i++){const word=words[i],indices=planned.get(word.id)||[];word.attachedNoteIds=indices.map(index=>notes[index].id);if(word.attachedNoteIds.length)word.targetSample=notes[indices[0]].startSample;else if(Number.isFinite(Number(word.targetSample)))word.targetSample=Math.max(0,Math.min(Math.round(scoreTimelineDuration(p)*(p.source.sampleRate||44100)),Number(word.targetSample)+deltaSamples));word.source='USER_EDIT';word.needs_review=false}
    if(markBreak)syl.manualBreakBefore=true;
    syncCanonicalLyricsFromDoc(p);syncSectionTimeline(p,doc);
  });toast(markBreak?`Break inserted before “${syl.text}” · this and ${words.length-selectedOrder-1} following word(s) shifted +1 note`:`Moved “${syl.text}” and kept the following lyric flow in order`);return true;
}
function wordIdInPhrase(id,phraseId){return getSyllable(id)?.phraseId===phraseId}
function moveLyricFrameToNote(syl,target){
  const p=state.project,doc=p?.lyricsDocument;if(!p||!doc||!syl||!target)return false;
  const frames=lyricSyllablesForNote(target);if(frames.some(x=>x.id===syl.id))return true;if(frames.length>=2){toast('Note này đã có hai words; chọn note khác.');return false}
  const notes=[...p.notes].sort((a,b)=>a.startSample-b.startSample),indexById=new Map(notes.map((n,i)=>[n.id,i])),old=lyricFrameNotes(syl),oldFirst=old[0],offset=old.length>1&&oldFirst&&indexById.get(old[1].id)===indexById.get(oldFirst.id)+1?1:0,targetIndex=indexById.get(target.id);if(targetIndex==null)return false;
  const movedIndices=offset?[targetIndex,targetIndex+1]:[targetIndex];if(movedIndices.some(index=>index<0||index>=notes.length))return false;const planned=new Map(lyricFlowWords(doc).map(word=>[word.id,(word.attachedNoteIds||[]).map(id=>indexById.get(id)).filter(Number.isInteger)]));planned.set(syl.id,movedIndices);if(!lyricFlowPlanIsSafe(p,doc,planned)){toast('Move blocked to protect the ordered word-to-note chain and keep every note linked. Turn on Auto-shift or choose another note.');return false}
  const moved=movedIndices.map(index=>notes[index].id);
  pushCommand('Move lyric word to note',()=>{syl.attachedNoteIds=moved;syl.targetSample=target.startSample;syl.source='USER_EDIT';syl.needs_review=false;syncCanonicalLyricsFromDoc(p);syncSectionTimeline(p,doc)});
  toast(`Đã chuyển “${syl.text}” sang note ${noteName(target.midi)}`);return true;
}
function swapLyricWordFrames(source,target){
  const p=state.project,doc=p?.lyricsDocument;if(!p||!doc||!source||!target||source.id===target.id)return false;
  const notes=[...p.notes].sort((a,b)=>a.startSample-b.startSample),indexById=new Map(notes.map((note,index)=>[note.id,index]));
  const sourceIds=(source.attachedNoteIds||[]).filter(id=>indexById.has(id)).sort((a,b)=>indexById.get(a)-indexById.get(b)),targetIds=(target.attachedNoteIds||[]).filter(id=>indexById.has(id)).sort((a,b)=>indexById.get(a)-indexById.get(b));
  if(!sourceIds.length||!targetIds.length){toast('Đổi vị trí cần cả hai words đã được gắn note.');return false}
  if(sourceIds.length>2||targetIds.length>2){toast('Mỗi word chỉ được gắn với tối đa hai notes.');return false}
  if(sourceIds.length===targetIds.length&&sourceIds.every((id,index)=>id===targetIds[index])){toast('Hai words đang cùng chia sẻ note; hãy kéo vào word khác để đổi vị trí.');return false}
  const planned=new Map(lyricFlowWords(doc).map(word=>[word.id,(word.attachedNoteIds||[]).map(id=>indexById.get(id)).filter(Number.isInteger)]));
  planned.set(source.id,targetIds.map(id=>indexById.get(id)));planned.set(target.id,sourceIds.map(id=>indexById.get(id)));
  const before=lyricFlowIssueSet(p,doc),after=lyricFlowIssueSet(p,doc,planned),blocked=[...after].filter(issue=>!before.has(issue)&&!issue.startsWith('word-order:'));
  if(blocked.length){toast('Đổi vị trí này sẽ làm note bị thiếu word, trùng quá hai words hoặc phá liên kết luyến.');return false}
  const sourceSample=notes[indexById.get(targetIds[0])]?.startSample,targetSample=notes[indexById.get(sourceIds[0])]?.startSample;
  pushCommand('Swap lyric word note positions',()=>{
    source.attachedNoteIds=[...targetIds];target.attachedNoteIds=[...sourceIds];
    if(Number.isFinite(sourceSample))source.targetSample=sourceSample;if(Number.isFinite(targetSample))target.targetSample=targetSample;
    source.source=target.source='USER_EDIT';source.needs_review=target.needs_review=false;
    syncCanonicalLyricsFromDoc(p);syncSectionTimeline(p,doc);
  });
  toast(`Đã đổi vị trí “${source.text}” ↔ “${target.text}”`);return true;
}
function endDragLyric(e){
  window.removeEventListener('mousemove',onDragLyric);
  window.removeEventListener('mouseup',endDragLyric);
  const d=state._dragLyric;state._dragLyric=null;if(!d)return;
  d.element?.classList.remove('lyric-drag-source');d.ghost?.remove();
  if(!d.moved)return; // click, not drag
  state._ignoreLyricChipClickUntil=Date.now()+220;
  if(d.unassigned){
    const syl=getSyllable(d.syllableId);if(!syl)return;
      const el=document.elementFromPoint(e.clientX,e.clientY),g=el&&el.closest?el.closest('g.note'):null,verticalMove=Math.abs(e.clientY-d.y0)>=14,target=g?getNote(g.dataset.id):verticalMove?nearestNoteAt(e.clientX,e.clientY,72):null;
       if(target){if(state.autoShiftLyrics){if(shiftLyricPhraseToNote(syl,target))return;toast('Auto-shift blocked to preserve word order and keep every note linked. Choose another note or turn Auto-shift off.');return}const targetWords=lyricSyllablesForNote(target);if(targetWords.length>=2){toast('Note này đã có đủ hai words; hãy chọn note khác hoặc kéo note mới vào khuông.');return}pushCommand('Place lyric word on note',()=>{
       syl.attachedNoteIds=[target.id];syl.targetSample=target.startSample;syl.source='USER_EDIT';syl.needs_review=false;
         syncCanonicalLyricsFromDoc();syncSectionTimeline(state.project,state.project.lyricsDocument);
     });toast(targetWords.length?`Đã ghép “${syl.text}” cùng note với “${targetWords[0].text}”`:`Đã gắn “${syl.text}” vào note ${noteName(target.midi)}`);return}
     const p=state.project,sr=p.source.sampleRate||44100,measures=buildMeasures(p),{w,left,right,mPerSystem}=scoreLayout(),localX=svgPointFromClient($('#scoreSvg'),e.clientX,e.clientY).x,sample=scoreXToSample(localX,Number(syl.targetSample)||0,measures,w,left,right,mPerSystem),targetNote=[...p.notes].sort((a,b)=>Math.abs(a.startSample-sample)-Math.abs(b.startSample-sample))[0];
     if(targetNote)moveLyricFrameToNote(syl,targetNote);else toast('Chưa có note trên khuông để gắn từ này.');return;
  }
  const el=document.elementFromPoint(e.clientX,e.clientY);
  const g=el&&el.closest?el.closest('g.note'):null,verticalMove=Math.abs(e.clientY-d.y0)>=14;
  const directTarget=g&&g.dataset.id!==d.note?.id?getNote(g.dataset.id):null;
  let target=directTarget||nearestNoteAt(e.clientX,e.clientY,112,d.note?.id);const melisma=d.shift||e.shiftKey;
  const sourceSyl=d.syllableId?getSyllable(d.syllableId):null,frame=lyricFrameNotes(sourceSyl);
  if(target&&sourceSyl){
    const targetWordElement=el?.closest?.('text.lyric[data-syllable-id]'),explicitTarget=targetWordElement?getSyllable(targetWordElement.dataset.syllableId):null;
    if(explicitTarget&&explicitTarget.id!==sourceSyl.id){swapLyricWordFrames(sourceSyl,explicitTarget);return}
    const otherWords=lyricSyllablesForNote(target).filter(word=>word.id!==sourceSyl.id);
    if(otherWords.length===1){swapLyricWordFrames(sourceSyl,otherWords[0]);return}
    if(otherWords.length>1){toast('Note này có nhiều words; thả vào đúng chữ muốn đổi vị trí.');return}
  }
  if(target&&melisma){
    if(!sourceSyl||frame.length>=2){toast('Một lyric frame chỉ giữ 1 hoặc 2 notes');return}
    if(frame.some(note=>note.id===target.id)){toast('Word này đã gắn với note đó trong cùng khung luyến.');return}
    const measures=buildMeasures(state.project),a=measureIndexAtSample(frame[0].startSample,measures),b=measureIndexAtSample(target.startSample,measures);
    if(lyricSyllablesForNote(target).length>=2){toast('Nốt đích đã có đủ hai words; chọn note khác cho luyến');return}
    if(a<0||b<0||scoreSystemForMeasure(a)!==scoreSystemForMeasure(b)){toast('Melisma cần nằm cùng hệ khuông');return}
    pushCommand('Link word to second melisma note',()=>{sourceSyl.attachedNoteIds=[...new Set([...sourceSyl.attachedNoteIds,target.id])].slice(0,2);repairLyricCoverage(state.project,state.project.lyricsDocument);syncCanonicalLyricsFromDoc()});toast('Đã gắn “'+d.text+'” vào khung luyến 2 nốt');return;
  }
  if(target){
    if(state.autoShiftLyrics&&sourceSyl){if(shiftLyricPhraseToNote(sourceSyl,target))return;toast('Auto-shift blocked to preserve word order and keep every note linked. Choose another note or turn Auto-shift off.');return}
    if(sourceSyl){moveLyricFrameToNote(sourceSyl,target);return}
    const targetSyl=target.lyricSyllableId?getSyllable(target.lyricSyllableId):null;
    pushCommand('Move manual lyric to note',()=>{d.note.lyric='';d.note.lyricSyllableId=null;if(targetSyl&&targetSyl.attachedNoteIds?.length<2)targetSyl.attachedNoteIds=[...targetSyl.attachedNoteIds,d.note.id];else target.lyric=d.text;syncCanonicalLyricsFromDoc()});return;
  }
   if(d.sourceIsChip)return;
  const dx=e.clientX-d.x0;if(Math.abs(dx)<4)return;
  const p=state.project,resizeNote=getNote(d.resizeNote.id)||d.note,sr=p.source.sampleRate||44100,measures=buildMeasures(p),{w,left,right,mPerSystem}=scoreLayout(),dxSvg=dx/scoreClientScale('x'),currentEnd=resizeNote.endSample,endX=sampleToX(sr,currentEnd,measures,w,left,right,mPerSystem),desiredEnd=scoreXToSample(endX+dxSvg,currentEnd,measures,w,left,right,mPerSystem);
  const frameIds=new Set(frame.map(n=>n.id)),frameStart=Math.max(...frame.map(x=>x.startSample),d.note.startSample),nextStarts=(p.notes||[]).filter(n=>n.startSample>frameStart&&!frameIds.has(n.id)&&n.lyricSyllableId!==d.syllableId&&(n.lyricSyllableId||n.lyric)).map(n=>n.startSample),nextFrameStart=nextStarts.length?Math.min(...nextStarts):Math.round(scoreTimelineDuration(p)*sr),gapSamples=Math.round(sr*.045),minEnd=resizeNote.startSample+Math.round(sr*.06),maxEnd=Math.max(minEnd,nextFrameStart-gapSamples),requestedEnd=Math.max(minEnd,Math.min(Math.round(scoreTimelineDuration(p)*sr),desiredEnd));let newEnd=Math.max(minEnd,Math.min(maxEnd,requestedEnd)),ripple=0;
  if(requestedEnd>maxEnd&&state.autoShiftLyrics&&nextFrameStart<Math.round(scoreTimelineDuration(p)*sr)){
    const tail=(p.notes||[]).filter(n=>n.startSample>=nextFrameStart),lastEnd=Math.max(0,...tail.map(n=>n.endSample)),room=Math.max(0,Math.round(scoreTimelineDuration(p)*sr)-lastEnd);ripple=Math.min(requestedEnd-maxEnd,room);newEnd=maxEnd+ripple;
  }
  if(newEnd===currentEnd&&ripple===0){toast(state.autoShiftLyrics?'Audio duration limits the note extension':'Reached the spacing limit before the next word');return}
  state.selectedId=resizeNote.id;
  pushCommand('Resize note and shift following notes',()=>{resizeNote.endSample=newEnd;resizeNote.source='USER_EDIT';if(sourceSyl)sourceSyl.frameEndSample=newEnd;if(ripple>0){for(const note of p.notes)if(note.startSample>=nextFrameStart){note.startSample+=ripple;note.endSample+=ripple;note.source='USER_EDIT'}for(const word of p.lyricsDocument?.syllables||[])if(Number(word.targetSample)>=nextFrameStart)word.targetSample+=ripple;const shiftSec=ripple/sr;for(const anchor of p.lyricTimingAnchors?.items||[])if(Number(anchor.start)>=nextFrameStart/sr){anchor.start+=shiftSec;anchor.end+=shiftSec}}if(p.lyricsDocument){syncCanonicalLyricsFromDoc(p);syncSectionTimeline(p,p.lyricsDocument)}});toast(ripple>0?`Extended “${d.text}”; shifted following notes by ${(ripple/sr).toFixed(2)}s`:`Changed note duration for “${d.text}”`);
}
function openUnassignedLyricEditor(syl,x,y){
  openInlineEditor(x,y,{title:'Lời chưa gắn note',fields:[{label:'Từ / âm tiết',key:'text',value:syl.text}],hint:'Từ này vẫn nằm trong lyrics đã nhập. Chỉnh chữ ở đây hoặc kéo từ lên một note.',onApply:v=>pushCommand('Edit unplaced lyric',()=>{const text=(v.text||'').trim();if(!text)return;syl.text=text;syl.rawText=text;syl.normalizedText=text.toLocaleLowerCase('vi');syl.source='USER_EDIT';syncCanonicalLyricsFromDoc();state.project.unassignedSyllables=state.project.lyricsDocument.syllables.filter(s=>s.kind!=='PLACEHOLDER'&&!s.attachedNoteIds?.length).map(s=>s.text)})});
}
/* ---- drag chord horizontally ---- */
function startDragChord(c,e){
  if(state.editorMode!=='edit'||e.button!==0)return;
  e.preventDefault();e.stopPropagation();
  const flow=chordFlow(state.project),index=flow.findIndex(item=>item.id===c.id);if(index<0)return;
  const notes=orderedScoreNotes(state.project),noteIndex=new Map(notes.map((note,i)=>[note.id,i]));
  state._dragChord={chord:c,before:null,flow,index,original:flow.map(item=>({id:item.id,startSample:item.startSample,anchorNoteId:item.anchorNoteId,manualPosition:item.manualPosition,authoritative:item.authoritative,authority:item.authority,flowOrder:item.flowOrder})),noteIndices:flow.map(item=>noteIndex.get(item.anchorNoteId)??nearestScoreNoteIndex(notes,item.startSample)),x0:e.clientX,y0:e.clientY,didDrag:false,moved:false};
  window.addEventListener('mousemove',onDragChord);
  window.addEventListener('mouseup',endDragChord);
}
function onDragChord(e){
  const d=state._dragChord;if(!d)return;
  if(!d.didDrag&&Math.hypot(e.clientX-d.x0,e.clientY-d.y0)<3)return;d.didDrag=true;
  const p=state.project,measures=buildMeasures(p),notes=orderedScoreNotes(p);if(!measures.length)return;
  const targetMeasure=scoreMeasureAtClientPoint(e.clientX,e.clientY);if(targetMeasure<0)return;
  const svg=$('#scoreSvg'),point=svgPointFromClient(svg,e.clientX,e.clientY),{w,left,right,mPerSystem}=scoreLayout(),targetSample=scoreXToSample(point.x,measures[targetMeasure].startSample,measures,w,left,right,mPerSystem),targetNote=nearestChordNote(p,targetSample,targetMeasure,false);
  if(!d.before)d.before=deepCopy(p);
  for(const original of d.original){const item=p.project.chords.find(chord=>chord.id===original.id);if(item)Object.assign(item,original)}
  if(targetNote)moveChordFlowToNote(d.chord,targetNote,p);else moveChordFlowToSample(d.chord,targetSample,p);
  d.moved=d.original.some(item=>{const now=p.project.chords.find(chord=>chord.id===item.id);return now&&(now.startSample!==item.startSample||now.anchorNoteId!==item.anchorNoteId)});
  scheduleDragScoreRender();
}
function endDragChord(){
  cancelDragScoreRender();
  window.removeEventListener('mousemove',onDragChord);
  window.removeEventListener('mouseup',endDragChord);
  const d=state._dragChord;state._dragChord=null;if(!d)return;
  if(d.didDrag)state._ignoreChordEditUntil=Date.now()+280;
  if(d.moved){
    state.history.push(d.before);if(state.history.length>100)state.history.shift();
    state.future=[];state.project.revision=(state.project.revision||0)+1;renderChords();renderScore();renderPageFoot();markDirty();
  } /* else: no change, no re-render (see endDragNote — re-render here kills dblclick). */
}
function startDragChordListItem(chord,row,e){
  if(state.editorMode!=='edit'||e.button!==0)return;e.preventDefault();e.stopPropagation();
  state._dragChordList={chordId:chord.id,row,x0:e.clientX,y0:e.clientY,moved:false};
  window.addEventListener('mousemove',onDragChordListItem);window.addEventListener('mouseup',endDragChordListItem);
}
function onDragChordListItem(e){
  const d=state._dragChordList;if(!d)return;
  if(!d.moved&&Math.hypot(e.clientX-d.x0,e.clientY-d.y0)<4)return;
  d.moved=true;d.row.classList.add('lyric-drag-source');
  if(!d.ghost){d.ghost=document.createElement('div');d.ghost.className='lyric-drag-ghost';d.ghost.textContent=chordFlow(state.project).find(item=>item.id===d.chordId)?.symbol||'Chord';document.body.appendChild(d.ghost)}
  d.ghost.style.left=`${e.clientX}px`;d.ghost.style.top=`${e.clientY}px`;
}
function endDragChordListItem(e){
  window.removeEventListener('mousemove',onDragChordListItem);window.removeEventListener('mouseup',endDragChordListItem);
  const d=state._dragChordList;state._dragChordList=null;if(!d)return;
  d.row.classList.remove('lyric-drag-source');d.ghost?.remove();if(!d.moved)return;
  state._ignoreChordFlowClickUntil=Date.now()+300;
  if(document.elementFromPoint(e.clientX,e.clientY)?.closest('#editPopup')){toast('Close the chord editor before dropping here.');return}
  const p=state.project,chord=chordFlow(p).find(item=>item.id===d.chordId),measureIndex=scoreMeasureAtClientPoint(e.clientX,e.clientY);
  if(!chord||measureIndex<0){toast('Drop the chord onto a note in the score.');return}
  const measures=buildMeasures(p),measure=measures[measureIndex],svg=$('#scoreSvg'),point=svgPointFromClient(svg,e.clientX,e.clientY),{w,left,right,mPerSystem}=scoreLayout(),sample=scoreXToSample(point.x,measure.startSample,measures,w,left,right,mPerSystem),target=nearestChordNote(p,sample,measureIndex,false);
  if(!target){toast('No note is available in that bar for this chord.');return}
  if(chord.anchorNoteId===target.id)return;
  pushCommand('Move chord flow from panel',()=>moveChordFlowToNote(chord,target,p));
}
function startDragTimedMark(mark,e,kind){
  if(state.editorMode!=='edit'||e.button!==0)return;e.preventDefault();e.stopPropagation();
  state._dragMark={mark,kind,before:null,x0:e.clientX,start:mark.startSample,moved:false};
  window.addEventListener('mousemove',onDragTimedMark);window.addEventListener('mouseup',endDragTimedMark);
}
function onDragTimedMark(e){
  const d=state._dragMark;if(!d)return;const p=state.project,sr=p.source.sampleRate||44100,measures=buildMeasures(p);
  const {w,left,right,mPerSystem}=scoreLayout(),dx=e.clientX-d.x0;if(Math.abs(dx)>3)d.moved=true;
  if(!d.moved)return;if(!d.before)d.before=deepCopy(p);
   const startX=sampleToX(sr,d.start,measures,w,left,right,mPerSystem),dxSvg=dx/Math.max(.01,scale);d.mark.startSample=Math.max(0,Math.min(Math.round(scoreTimelineDuration(p)*sr),scoreXToSample(startX+dxSvg,d.start,measures,w,left,right,mPerSystem)));
   if(d.kind==='section'){d.mark.manualStartSample=d.mark.startSample;d.mark.manualStartBar=measureIndexAtSample(d.mark.startSample,measures)}
  if(d.kind==='tempo')p.project.tempoMap.sort((a,b)=>a.startSample-b.startSample);
  scheduleDragScoreRender();
}
function endDragTimedMark(){
  cancelDragScoreRender();
  window.removeEventListener('mousemove',onDragTimedMark);window.removeEventListener('mouseup',endDragTimedMark);
  const d=state._dragMark;state._dragMark=null;if(!d||!d.moved)return;
  state.history.push(d.before);if(state.history.length>100)state.history.shift();state.future=[];state.project.revision=(state.project.revision||0)+1;renderAll();markDirty();
}
/* ---- note drag override (V5.4): horizontal = move in time, vertical = pitch; proper undo ---- */
function startDragNote(n,e,mode='move'){if(state.editorMode!=='edit'||e.button!==0)return;e.preventDefault();e.stopPropagation();const syl=n.lyricSyllableId?getSyllable(n.lyricSyllableId):null,group=mode==='move'?lyricFrameNotes(syl):[];state.dragNote=n;state.dragGroup=group.length>1?group:[n];state.dragGroupOriginals=state.dragGroup.map(x=>({id:x.id,start:x.startSample,end:x.endSample,midi:x.midi}));state.dragMode=mode;state._dragBefore=null;state.dragStartX=e.clientX;state.dragStartY=e.clientY;state.dragStartSample=n.startSample;state.dragStartEndSample=n.endSample;state.dragStartMidi=n.midi;state.dragMoved=false;window.addEventListener('mousemove',onDragNote);window.addEventListener('mouseup',endDragNote);}
function onDragNote(e){
  if(!state.dragNote)return;const n=state.dragNote,p=state.project,sr=p.source.sampleRate||44100;
  const dx=e.clientX-state.dragStartX,dy=e.clientY-state.dragStartY;
  if(Math.hypot(dx,dy)>=4)state.dragMoved=true;
  if(!state.dragMoved)return;
  if(!state._dragBefore)state._dragBefore=deepCopy(p);
  const {w:vw,left:vl,right:vr,mPerSystem}=scoreLayout(),measures=buildMeasures(p),dxSvg=dx/scoreClientScale('x'),dySvg=dy/scoreClientScale('y'),audioEnd=Math.round(scoreTimelineDuration(p)*sr);
  if(state.dragMode==='resize'){
    const endX=sampleToX(sr,state.dragStartEndSample,measures,vw,vl,vr,mPerSystem),requested=scoreXToSample(endX+dxSvg,state.dragStartEndSample,measures,vw,vl,vr,mPerSystem);n.endSample=Math.max(n.startSample+Math.round(sr*.06),Math.min(audioEnd,requested));
  }else{
    const startX=sampleToX(sr,state.dragStartSample,measures,vw,vl,vr,mPerSystem),requested=scoreXToSample(startX+dxSvg,state.dragStartSample,measures,vw,vl,vr,mPerSystem),originals=state.dragGroupOriginals||[{id:n.id,start:state.dragStartSample,end:state.dragStartEndSample,midi:state.dragStartMidi}],minStart=Math.min(...originals.map(item=>item.start)),maxEnd=Math.max(...originals.map(item=>item.end)),delta=Math.max(-minStart,Math.min(audioEnd-maxEnd,requested-state.dragStartSample));
    const view=noteView(n),staffTarget=view?view.y+dySvg:null,keyInfo=view?.keyInfo||keySignatureInfo(p);let pitchDelta=0;if(Math.abs(dy)>4&&view){let best=n.midi,bd=1e9;for(let m=21;m<=108;m++){const dist=Math.abs(staffY(m,view.baseY,keyInfo)-staffTarget);if(dist<bd){bd=dist;best=m}}pitchDelta=best-state.dragStartMidi}
    for(const original of originals){const grouped=getNote(original.id);if(!grouped)continue;grouped.startSample=Math.max(0,original.start+delta);grouped.endSample=Math.min(audioEnd,Math.max(grouped.startSample+Math.round(sr*.06),original.end+delta));grouped.midi=Math.max(21,Math.min(108,original.midi+pitchDelta));grouped.source='USER_EDIT'}
  }
  n.source='USER_EDIT';scheduleDragScoreRender();
}
function scheduleDragScoreRender(){if(scheduleDragScoreRender.frame||scheduleDragScoreRender.timer)return;const delay=Math.max(0,34-(performance.now()-(scheduleDragScoreRender.last||0)));scheduleDragScoreRender.timer=setTimeout(()=>{scheduleDragScoreRender.timer=0;scheduleDragScoreRender.frame=requestAnimationFrame(()=>{scheduleDragScoreRender.frame=0;scheduleDragScoreRender.last=performance.now();renderScore()})},delay)}
function cancelDragScoreRender(){if(scheduleDragScoreRender.timer){clearTimeout(scheduleDragScoreRender.timer);scheduleDragScoreRender.timer=0}if(scheduleDragScoreRender.frame){cancelAnimationFrame(scheduleDragScoreRender.frame);scheduleDragScoreRender.frame=0}}
function endDragNote(){
  cancelDragScoreRender();const n=state.dragNote;
  window.removeEventListener('mousemove',onDragNote);window.removeEventListener('mouseup',endDragNote);
  state.dragNote=null;state.dragGroup=null;state.dragGroupOriginals=null;if(!n)return;
  if(state.dragMoved&&state._dragBefore){
    const before=state._dragBefore,priorIssues=lyricFlowIssueSet(before,before.lyricsDocument),nextIssues=lyricFlowIssueSet(state.project,state.project.lyricsDocument),introduced=[...nextIssues].filter(issue=>!priorIssues.has(issue)),sr=state.project.source.sampleRate||44100,end=Math.round(scoreTimelineDuration(state.project)*sr),beforeById=new Map((before.notes||[]).map(note=>[note.id,note])),outOfBounds=(state.project.notes||[]).some(note=>{const old=beforeById.get(note.id),changed=old&&(old.startSample!==note.startSample||old.endSample!==note.endSample);return changed&&(note.startSample<0||note.endSample>end||note.endSample<=note.startSample)});
    if(introduced.length||outOfBounds){state.project=before;state._dragBefore=null;state.dragMoved=false;renderAll();toast(introduced.length?'Move canceled: it would break word order or leave a vocal note without a lyric.':'Move canceled: notes must stay inside the audio duration.');return}
    if(state.project.lyricsDocument){syncCanonicalLyricsFromDoc(state.project);syncSectionTimeline(state.project,state.project.lyricsDocument)}
    state._dragBefore=null;
    state.history.push(before);if(state.history.length>100)state.history.shift();
    state.future=[];state.project.revision=(state.project.revision||0)+1;renderAll();markDirty();
  }else{state._dragBefore=null;/* no change: do NOT re-render here — re-rendering
    would replace the note element between the two clicks of a dblclick,
    so the browser never fires dblclick on it. */}
}
/* ---- transpose (Dịch giọng) ---- */
function transposeBy(semi){
  if(!state.project)return;
  pushCommand('Transpose '+(semi>0?'+':'')+semi+' semitone',()=>{
    for(const n of state.project.notes)n.midi=Math.max(21,Math.min(108,n.midi+semi));
    for(const c of (state.project.project.chords||[]))c.symbol=shiftChordSymbol(c.symbol,semi);
    const k=state.project.project.key;
    if(k)state.project.project.key=shiftKeyName(k,semi);
  });
}
function openTransposePopup(x,y){
  const el=ensureEditPopup();
  el.tabIndex=-1;
  const p=state.project;if(!p)return;
  const key=p.project.key||p.analysis?.key||'—';
  el.querySelector('h4').textContent='Giọng và cao độ';
  const fieldsEl=el.querySelector('.fields');fieldsEl.textContent='';
  const cur=document.createElement('div');
  cur.style.cssText='font-size:22px;font-weight:700;text-align:center;margin:6px 0';
  cur.textContent='♯ '+key;
  const row=document.createElement('div');row.style.cssText='display:flex;gap:8px;justify-content:center;margin:8px 0';
  const minus=document.createElement('button');minus.className='btn';minus.textContent='− 1 bán cung';
  const plus=document.createElement('button');plus.className='btn';plus.textContent='+ 1 bán cung';
  minus.onclick=()=>{transposeBy(-1);openTransposePopup(x,y)};
  plus.onclick=()=>{transposeBy(1);openTransposePopup(x,y)};
  row.append(minus,plus);
  fieldsEl.append(cur,row);
  const hint=el.querySelector('.hint');
  hint.textContent='Dịch giọng toàn bộ bản nhạc theo bán cung (note + hợp âm + giọng). Mỗi lần bấm là một lệnh, Undo được (Ctrl+Z). Enter đóng · Esc đóng.';
  el.style.display='block';
  el.style.left=Math.min(innerWidth-440,Math.max(10,x))+'px';
  el.style.top=Math.min(innerHeight-260,Math.max(58,y))+'px';
  el.querySelector('[data-act="ok"]').onclick=()=>{el.style.display='none'};
  el.querySelector('[data-act="cancel"]').onclick=()=>{el.style.display='none'};
  el.onkeydown=e=>{if(e.key==='Enter'||e.key==='Escape'){e.preventDefault();el.style.display='none'}e.stopPropagation()};
  el.focus();
}
/* ---- exports via server (R6), with client fallback for MusicXML ---- */
function projectToAnalysisResponse(){
  const p=state.project;
  return {
    schema_version:3,server_version:'5.4.0',
    source:{duration:p.source.duration||0,sampleRate:p.source.sampleRate||44100,channels:p.source.channels||1,codec:p.source.type||null,sha256:p.source.sha256||null},
    project:{title:p.project.title||'Untitled',subtitle:p.project.subtitle||'',composer:p.project.composer||'',lyricist:p.project.lyricist||'',tags:p.project.tags||[],meter:p.analysis.meter||'4/4',key:p.project.key||null,tempoMap:(p.project.tempoMap||[]).map(t=>({startSample:t.startSample,bpm:t.bpm})),chords:p.project.chords||[],dynamics:p.project.dynamics||[]},
    pipeline:{separator:'none',pitchEngine:'USER_EDIT',bpm:bpm(),bpmConfidence:p.analysis.bpmConfidence||0,meter:p.analysis.meter||'4/4',key:p.project.key||null,engineNote:'Edited in browser.'},
    notes:p.notes.map(n=>({id:n.id,startSample:n.startSample,endSample:n.endSample,midi:n.midi,pitchCents:n.pitchCents||0,confidence:n.confidence??1,lyric:n.lyric||'',source:n.source||'USER_EDIT',velocity:n.velocity||80,channel:n.channel||0})),
    quality:{draft_allowed:true,mean_confidence:.9,note_count:p.notes.length,low_confidence_count:0,voiced_seconds:p.source.duration||0},
    syllables:(p.syllables||[]).map(s=>({id:s.id,text:s.text,align_text:s.align_text||s.text,order:s.order||0,section:s.section||'',syllabic:s.syllabic||'single',elision:!!s.elision,extend:!!s.extend,vocalise:!!s.vocalise,needs_review:!!s.needs_review,note_id:s.note_id||null,note_ids:Array.isArray(s.note_ids)?s.note_ids.filter(Boolean):(s.note_id?[s.note_id]:[]),unassigned:!!s.unassigned})),
    lyric_warnings:p.lyricWarnings||[],unassigned_syllables:p.unassignedSyllables||[],lyric_method:p.lyricMethod||''
  };
}
async function downloadFromServer(path,filename){
  const resp=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(projectToAnalysisResponse())});
  if(!resp.ok)throw new Error('Server export failed: '+resp.status);
  const blob=await resp.blob();download(blob,filename);
}
async function exportMidiServer(){
  if(!state.project)return;
  const name=(state.project.source.name.replace(/\.[^.]+$/,'')||'score')+'.mid';
  try{await downloadFromServer('/api/export/midi',name);toast('MIDI đã xuất (kèm lời)')}
  catch(e){console.error(e);toast('Xuất MIDI lỗi: '+(e&&e.message?e.message:e))}
}
async function exportXmlServer(){
  if(!state.project)return;
  const name=(state.project.source.name.replace(/\.[^.]+$/,'')||'score')+'.musicxml';
  try{await downloadFromServer('/api/export/musicxml',name);toast('MusicXML đã xuất')}
  catch(e){console.warn(e);exportMusicXML();toast('Server chưa chạy — đã xuất MusicXML phía trình duyệt')}
}
/* ---- V5.4 bindings ---- */
function setEditorMode(mode){
  const nextMode=mode==='view'?'view':'edit';if(nextMode===state.editorMode)return;
  state.editorMode=nextMode;
  document.body.dataset.scoreMode=state.editorMode;
  $('#scoreViewMode').setAttribute('aria-pressed',String(state.editorMode==='view'));
  $('#scoreEditMode').setAttribute('aria-pressed',String(state.editorMode==='edit'));
  const svg=$('#scoreSvg');
  if(state.editorMode==='edit'){
    if(state.project)setProjectTab('lyrics');
    window.getSelection?.()?.removeAllRanges();
    svg?.querySelectorAll('g.note').forEach(group=>{group.style.cursor='grab'});
    const selected=getNote();const group=selected&&svg?.querySelector(`g.note[data-id="${CSS.escape(selected.id)}"]`);if(selected&&group)attachDurationHandle(selected,group);
  }else{
    svg?.querySelectorAll('g.note').forEach(group=>{group.style.cursor='default';group.querySelector('.duration-guide')?.remove();group.querySelector('.duration-handle')?.remove()});
  }
  renderLyricsNav();
  renderSectionBarControls();
  const app=document.querySelector('.app');if(app)app.dataset.scoreMode=state.editorMode;
}
function setProjectTab(name,focus=false){
  const tabs=[...document.querySelectorAll('[data-project-tab]')];
  const panels=[...document.querySelectorAll('[data-project-panel]')];
  if(!tabs.some(tab=>tab.dataset.projectTab===name))name='analysis';
  tabs.forEach((tab,index)=>{
    const active=tab.dataset.projectTab===name;
    tab.setAttribute('aria-selected',String(active));
    tab.tabIndex=active?0:-1;
    if(active&&focus)tab.focus();
    tab.onclick=()=>setProjectTab(tab.dataset.projectTab);
    tab.onkeydown=e=>{
      const direction=(e.key==='ArrowRight'||e.key==='ArrowDown')?1:(e.key==='ArrowLeft'||e.key==='ArrowUp')?-1:0;
      if(direction){e.preventDefault();setProjectTab(tabs[(index+direction+tabs.length)%tabs.length].dataset.projectTab,true)}
      else if(e.key==='Home'){e.preventDefault();setProjectTab(tabs[0].dataset.projectTab,true)}
      else if(e.key==='End'){e.preventDefault();setProjectTab(tabs[tabs.length-1].dataset.projectTab,true)}
    };
  });
  panels.forEach(panel=>{panel.hidden=panel.dataset.projectPanel!==name});
}
function applyColumnWidths(left){
  const root=document.documentElement,width=document.querySelector('.app')?.clientWidth||window.innerWidth;
  const maxLeft=Math.max(260,Math.min(480,width-460));
  left=Math.max(190,Math.min(maxLeft,Math.round(left)));
  root.style.setProperty('--left-column',`${left}px`);
  document.querySelectorAll('.column-resizer[data-resize="left"]').forEach(handle=>handle.setAttribute('aria-valuenow',String(left)));
  return {left};
}
function initColumnResizers(){
  let saved={};
  try{saved=JSON.parse(localStorage.getItem('scorelocal:column-widths:v2')||'{}')}catch{}
  let widths=applyColumnWidths(Number(saved.left)||320);
  const save=()=>{try{localStorage.setItem('scorelocal:column-widths:v2',JSON.stringify(widths))}catch{}};
  document.querySelectorAll('.column-resizer').forEach(handle=>{
    const side=handle.dataset.resize;
    if(side!=='left')return;
    handle.addEventListener('pointerdown',e=>{
      if(e.button!==0)return;
      e.preventDefault();handle.setPointerCapture(e.pointerId);handle.classList.add('dragging');document.body.classList.add('column-resizing');
      const move=ev=>{
        const rect=document.querySelector('.workspace').getBoundingClientRect();
        widths=applyColumnWidths(ev.clientX-rect.left-4);
      };
      const finish=()=>{
        handle.classList.remove('dragging');document.body.classList.remove('column-resizing');
        handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',finish);handle.removeEventListener('pointercancel',finish);save();
      };
      handle.addEventListener('pointermove',move);handle.addEventListener('pointerup',finish);handle.addEventListener('pointercancel',finish);
    });
    handle.addEventListener('keydown',e=>{
      const delta=e.key==='ArrowRight'?16:e.key==='ArrowLeft'?-16:0;
      if(!delta)return;e.preventDefault();
      widths=applyColumnWidths(widths.left+delta);save();
    });
  });
  window.addEventListener('resize',()=>{widths=applyColumnWidths(widths.left)});
}
setProjectTab('analysis');
initColumnResizers();
document.body.dataset.scoreMode=state.editorMode;
$('#scoreViewMode').onclick=()=>setEditorMode('view');
$('#scoreEditMode').onclick=()=>setEditorMode('edit');
$('#lyricsAutoShiftMode').onclick=()=>setLyricShiftMode(true);
$('#lyricsSingleMode').onclick=()=>setLyricShiftMode(false);
setLyricShiftMode(state.autoShiftLyrics);
document.addEventListener('dblclick',e=>{if(state.editorMode==='view'&&e.target.closest('.paper')){e.preventDefault();e.stopImmediatePropagation()}},true);
document.addEventListener('contextmenu',e=>{if(state.editorMode==='view'&&e.target.closest('.paper')){e.preventDefault();e.stopImmediatePropagation()}},true);
$('#zoomSelect').onchange=e=>{state.scoreScale=+e.target.value||.9;renderScore();renderPageFoot();closeAppMenus()};
$('#scoreShell').addEventListener('scroll',()=>{if(state._pageStatusFrame)return;state._pageStatusFrame=requestAnimationFrame(()=>{state._pageStatusFrame=0;renderPageFoot()})},{passive:true});
$('#exportMidiBtn').onclick=exportMidiServer;
$('#exportXmlBtn').onclick=exportXmlServer;
$('#transposeBtn').onclick=e=>openTransposePopup(e.clientX-200,e.clientY+10);
$('#addChordBtn').onclick=()=>{if(!state.project)return toast('Open audio first');const p=state.project,sr=p.source.sampleRate||44100,start=Math.round(audio.currentTime*sr),note=nearestChordNote(p,start,measureIndexAtSample(start,buildMeasures(p)));if(!note)return toast('Add MIDI notes before creating a chord event');pushCommand('Add chord flow event',()=>{p.project.chords.push({id:uuid(),startSample:note.startSample,anchorNoteId:note.id,symbol:'C',source:'USER_EDIT',confidence:1,authoritative:true,manualPosition:true});p.project.chords=normalizeChordFlow(p.project.chords)});toast('Added chord on the nearest MIDI note; double-click to edit')};
$('#addDynamicBtn').onclick=()=>{if(!state.project)return toast('Open audio first');const sr=state.project.source.sampleRate,start=Math.round(audio.currentTime*sr);pushCommand('Add dynamics',()=>{state.project.project.dynamics.push({id:uuid(),startSample:start,marking:'mp'})});toast('Đã thêm mp — double-click để sửa')};
$('#songTitle').addEventListener('dblclick',e=>{
  if(!state.project)return;
  openInlineEditor(e.clientX,e.clientY,{title:'Tiêu đề',
    fields:[{label:'Tên bài hát',key:'title',value:state.project.project.title||''}],
    hint:'Enter áp dụng · Esc hủy.',
    onApply:v=>pushCommand('Edit title',()=>{state.project.project.title=v.title||'Untitled'})});
});
$('#songSubtitle').addEventListener('dblclick',e=>{
  if(!state.project)return;
  openInlineEditor(e.clientX,e.clientY,{title:'Tiêu đề phụ',
    fields:[{label:'Tiêu đề phụ',key:'subtitle',value:state.project.project.subtitle||''}],
    hint:'Enter áp dụng · Esc hủy.',
    onApply:v=>pushCommand('Edit subtitle',()=>{state.project.project.subtitle=v.subtitle||''})});
});
$('#songCredits').addEventListener('dblclick',e=>{
  if(!state.project)return;
  openInlineEditor(e.clientX,e.clientY,{title:'Người sáng tác',
    fields:[{label:'Nhạc sĩ sáng tác',key:'composer',value:state.project.project.composer||''},
            {label:'Người viết lời',key:'lyricist',value:state.project.project.lyricist||''}],
    hint:'Enter áp dụng · Esc hủy.',
    onApply:v=>pushCommand('Edit credits',()=>{state.project.project.composer=v.composer||'';state.project.project.lyricist=v.lyricist||''})});
});
function closeEditPopup(){const el=$('#editPopup');if(el)el.style.display='none'}
window.addEventListener('beforeprint',()=>{
  if(!state.project)return;
  // F-22: ghi lại popup đang mở TRƯỚC khi đóng — afterprint mở lại đúng popup đó
  const _popupEl=document.querySelector('#editPopup');
  const _popupWasOpen=_popupEl&&getComputedStyle(_popupEl).display!=='none';
  closeEditPopup();closePiano(); // F-02: popup đang mở không được in theo
  state._printRestore={viewMode:state.viewMode,page:state.page,popupOpen:_popupWasOpen};
  // F-02: create one paper per score page and honor the preview's 3/5/8
  // systems-per-page selection.
  const totalSystems=scoreSystemRanges(buildMeasures(state.project).length).length;
  const maxPrintSize=Math.max(1,Math.min(state.pageSize||8,8));
  const plannedPages=Math.max(1,Math.ceil(totalSystems/maxPrintSize));
  const printSize=Math.max(1,Math.ceil(totalSystems/plannedPages));
  const totalPages=Math.max(1,Math.ceil(totalSystems/printSize));
  let host=document.querySelector('#printPages');
  if(host)host.remove();
  host=document.createElement('div');host.id='printPages';
  const paper=document.querySelector('.paper');
  const savedPageSize=state.pageSize;
  state.viewMode='pages';state.pageSize=printSize;
  for(let pg=0;pg<totalPages;pg++){
    state.page=pg;renderScore();renderPageFoot();
    const clone=paper.cloneNode(true);
    clone.querySelector('.page-foot')?.remove();
    clone.querySelectorAll('[id]').forEach(n=>n.removeAttribute('id'));
    host.appendChild(clone);
  }
  state.pageSize=savedPageSize;
  document.body.appendChild(host);
  document.body.classList.add('printing');
});
window.addEventListener('afterprint',()=>{
  document.querySelector('#printPages')?.remove();
  document.body.classList.remove('printing');
  if(!state.project)return;
  state.viewMode=state._printRestore?.viewMode||'all';
  state.page=state._printRestore?.page||0;
  renderScore();renderPageFoot();
  // F-22: mở lại popup đang sửa dở trước khi in (beforeprint đã đóng nó để khỏi in theo)
  if(state._printRestore?.popupOpen){const el=document.querySelector('#editPopup');if(el)el.style.display='block';}
});
/* Test hook (F-18): expose state + SSOT export builder so Playwright can
   assert real content (piano-roll blocks, export-after-edit, syllable
   sync) instead of only 'canvas present' / 'string present'. */
window.__ss={get project(){return state.project},get state(){return state},projectToAnalysisResponse};
initScoreFontControls();requestAnimationFrame(tick);renderAll();void initSessionWorkspace();
})();