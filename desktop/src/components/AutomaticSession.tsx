import {FormEvent,useEffect,useRef,useState} from 'react';
import {Link,useNavigate,useParams,useSearchParams} from 'react-router-dom';
import {ArrowLeft,Loader2,Music2,Upload} from 'lucide-react';
import PageTitle from './PageTitle';
import {api,json,upload,Session,AutomaticJob} from '../api';

function LyricsInput({value,onChange,disabled,onReading}:{value:string;onChange:(text:string)=>void;disabled:boolean;onReading:(busy:boolean)=>void}){
 const [reading,setReading]=useState(false),[error,setError]=useState('');
 const read=async(file?:File)=>{if(!file)return;setReading(true);onReading(true);setError('');try{
  const data=new FormData();data.append('file',file);
  const result=await api<{text:string}>('/lyrics/read',{method:'POST',body:data});onChange(result.text);
 }catch(e){setError((e as Error).message)}finally{setReading(false);onReading(false)}};
 return <section className="mt-4"><label>Lời bài hát chuẩn<textarea className="field w-full mt-2" aria-label="Lời bài hát chuẩn" rows={7} required maxLength={50000} value={value} disabled={disabled||reading} placeholder={'[Verse 1]\nDán lời bài hát ở đây…'} onChange={e=>onChange(e.target.value)}/></label>
  <label className="btn cursor-pointer"><Upload size={16}/>{reading?'Đang đọc lời…':'Đọc TXT / MD / PDF'}<input aria-label="File lyrics" className="hidden" type="file" accept=".txt,.md,.pdf" disabled={disabled||reading} onChange={e=>{void read(e.target.files?.[0]);e.target.value=''}}/></label>
  <p className="text-xs text-slate-400 mt-2">Kiểm tra lời sau khi đọc file. Giữ các nhãn [Verse], [Chorus] trên dòng riêng. Hệ thống giữ nguyên từ; phần chưa chắc được đánh dấu để rà.</p>
  {error&&<p className="error" role="alert">{error}</p>}
 </section>;
}
function AudioMode({value,disabled,onChange}:{value:string;disabled:boolean;onChange:(value:string)=>void}){
 return <label>Loại audio<select aria-label="Loại audio" className="field w-full mt-2" value={value} disabled={disabled} onChange={e=>onChange(e.target.value)}><option value="AUDIO">Bài hát có nhạc nền — tự tách vocal</option><option value="STEM">Vocal / acapella đã tách</option></select></label>;
}
const saveLyrics=(id:string,lyrics:string)=>api(`/sessions/${id}/inputs/lyrics`,{method:'PUT',headers:{'Content-Type':'text/plain;charset=utf-8'},body:lyrics});

export function CreateSession({onClose}:{onClose:()=>void}){
 const navigate=useNavigate(),ref=useRef<HTMLDialogElement>(null);
 const [name,setName]=useState(''),[file,setFile]=useState<File|null>(null),[mode,setMode]=useState('AUDIO'),[lyrics,setLyrics]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[created,setCreated]=useState<Session|null>(null);
 const [reading,setReading]=useState(false);
 useEffect(()=>{ref.current?.showModal()},[]);
 const submit=async(event:FormEvent)=>{event.preventDefault();if(!file||!lyrics.trim()||busy||reading)return;setBusy(true);setError('');try{
  const session=created||await api<Session>('/sessions',json('POST',{name:name.trim()}));setCreated(session);
  await upload(session.id,'audio',file);await saveLyrics(session.id,lyrics);
  await api(`/sessions/${session.id}/automatic`,json('POST',{mode}));
  navigate(`/sessions/${session.id}?input_mode=${mode}`);onClose();
 }catch(e){setError((e as Error).message)}finally{setBusy(false)}};
 return <dialog ref={ref} className="dialog" onCancel={e=>{if(busy)e.preventDefault();else onClose()}}><form onSubmit={submit}>
  <h2 className="text-xl font-bold">Tạo bản kí âm từ audio và lyrics</h2><p className="text-sm text-slate-400 mt-2">Tự xử lý và lưu bản nháp để nghe, rà và chỉnh sửa.</p>
  <label>Tên phiên<input className="field" required maxLength={120} value={name} disabled={busy||!!created} onChange={e=>setName(e.target.value)} autoFocus/></label>
  <label>File nhạc<input className="field" aria-label="File nhạc" type="file" required accept="audio/*,.wav,.mp3,.flac,.m4a,.ogg" disabled={busy} onChange={e=>{const f=e.target.files?.[0]||null;setFile(f);if(f&&!name)setName(f.name.replace(/\.[^.]+$/,'').replace(/[<>:"/\\|?*]/g,' ').slice(0,120))}}/></label>
  <AudioMode value={mode} onChange={setMode} disabled={busy}/><LyricsInput value={lyrics} onChange={setLyrics} disabled={busy} onReading={setReading}/>
  {error&&<p className="error" role="alert">{error}{created&&' Phiên đã được giữ lại; bấm thử lại để dùng cùng phiên.'}</p>}
  <div className="flex justify-end gap-3 mt-5"><button type="button" className="btn" disabled={busy} onClick={onClose}>Đóng</button><button className="btn primary" disabled={busy||reading||!name.trim()||!file||!lyrics.trim()}>{busy&&<Loader2 size={16} className="animate-spin"/>}{busy?'Đang tải nguồn…':created?'Thử lại':'Tạo bản kí âm'}</button></div>
 </form></dialog>;
}

export function Prepare(){
 const {id=''}=useParams(),navigate=useNavigate(),[params,setParams]=useSearchParams();
 const [session,setSession]=useState<Session|null>(null),[job,setJob]=useState<AutomaticJob|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[lyrics,setLyrics]=useState('');
 const [reading,setReading]=useState(false);
 const mode=params.get('input_mode')==='STEM'?'STEM':'AUDIO',running=job?.status==='queued'||job?.status==='running';
 const ready=!!session?.project?.autoTranscription||!!session?.project?.notes?.length;
 useEffect(()=>{const controller=new AbortController();setSession(null);setJob(null);setError('');
  void (async()=>{try{
   const [detail,result]=await Promise.all([api<Session>(`/sessions/${id}`,{signal:controller.signal}),api<{job:AutomaticJob|null}>(`/sessions/${id}/automatic`,{signal:controller.signal})]);
   if(controller.signal.aborted)return;setSession(detail);setJob(result.job);
   if(detail.inputs.lyrics){const response=await fetch(`/api/sessions/${id}/inputs/lyrics/file`,{signal:controller.signal});if(!response.ok)throw new Error('Không đọc được lời đã lưu.');setLyrics(await response.text())}
  }catch(e){if(!controller.signal.aborted)setError((e as Error).message)}})();return()=>controller.abort();
 },[id]);
 useEffect(()=>{if(job?.status==='completed'){navigate(`/scores/${id}`,{replace:true});return}if(!running)return;
  const controller=new AbortController();let timer:ReturnType<typeof setTimeout>;
  const poll=async()=>{try{const result=await api<{job:AutomaticJob|null}>(`/sessions/${id}/automatic`,{signal:controller.signal});if(!controller.signal.aborted){setJob(result.job);setError('')}}catch(e){if(!controller.signal.aborted)setError('Chưa kết nối được tiến trình. Đang thử lại… '+(e as Error).message)}finally{if(!controller.signal.aborted)timer=setTimeout(poll,1500)}};
  timer=setTimeout(poll,500);return()=>{controller.abort();clearTimeout(timer)};
 },[id,job?.status,running,navigate]);
 const add=async(file?:File)=>{if(!file)return;setBusy(true);setError('');try{await upload(id,'audio',file);setSession(await api<Session>(`/sessions/${id}`))}catch(e){setError((e as Error).message)}finally{setBusy(false)}};
 const start=async()=>{if(ready){navigate(`/scores/${id}`);return}setBusy(true);setError('');try{await saveLyrics(id,lyrics);setJob(await api<AutomaticJob>(`/sessions/${id}/automatic`,json('POST',{mode})))}catch(e){setError((e as Error).message)}finally{setBusy(false)}};
 return <div className="page"><PageTitle title={session?.name||'Mở phiên kí âm'} icon={<Music2 size={20}/>} actions={<Link className="btn" to="/sessions"><ArrowLeft size={16}/>Danh sách phiên</Link>}/>
  <div className="steps"><span className="active">Audio + lyrics</span><span>→ Tách vocal</span><span>→ Căn lời và đo cao độ</span><span>→ Nghe và sửa bản nháp</span></div>
  {error&&<p className="error" role="alert">{error}</p>}
  <div className="workspace-body"><div className="source-grid"><section className="panel p-5"><h2 className="text-lg font-semibold">Nguồn kí âm</h2>
   <AudioMode value={mode} onChange={v=>setParams({input_mode:v})} disabled={busy||running||ready}/>
   {session?.inputs.audio&&<><p className="mt-4">{session.inputs.audio.name}</p><audio className="w-full mt-3" controls preload="metadata" src={`/api/sessions/${id}/inputs/audio/file`}/></>}
   {!ready&&<label className="btn mt-3 cursor-pointer"><Upload size={16}/>{session?.inputs.audio?'Đổi audio':'Thêm audio'}<input aria-label="File nhạc" type="file" className="hidden" accept="audio/*,.wav,.mp3,.flac,.m4a,.ogg" disabled={busy||running||!session} onChange={e=>{void add(e.target.files?.[0]);e.target.value=''}}/></label>}
   <LyricsInput value={lyrics} onChange={setLyrics} disabled={busy||running||ready} onReading={setReading}/>
   <button className="btn primary mt-5" onClick={()=>void start()} disabled={busy||reading||running||!session?.inputs.audio||(!ready&&!lyrics.trim())}>{(busy||running)&&<Loader2 size={16} className="animate-spin"/>}{ready?'Mở bản kí âm':running?'Đang kí âm…':job?'Thử lại':'Kí âm tự động'}</button>
  </section><aside className="space-y-4"><section className="panel p-5" aria-live="polite"><h2 className="font-semibold">Tiến trình xử lý</h2>
   {job?<><p className="mt-3" role={job.status==='failed'||job.status==='interrupted'?'alert':'status'}>{job.message}</p><progress aria-label="Tiến trình kí âm" className="w-full mt-4 accent-cyan-400" value={job.progress} max={100}/><p className="text-xs mt-2 text-slate-400">{job.progress}% · {job.mode==='STEM'?'Vocal có sẵn':'Tự tách vocal'}</p></>:<p className="mt-3 text-slate-400">Thêm audio và lời chuẩn rồi bấm Kí âm tự động.</p>}
   {running&&<p className="text-sm text-slate-400 mt-4">Có thể trở về danh sách hoặc đóng trang. Máy chủ vẫn xử lý; mở lại phiên để xem tiến trình.</p>}
  </section><section className="panel p-5 text-sm text-slate-400 leading-6"><h2 className="font-semibold text-slate-200 mb-2">Bản nháp để nghe và sửa</h2><p>Mỗi từ được giữ lại. Từ thiếu mốc hoặc cao độ nằm trong danh sách chờ, không phát MIDI. Phần cần nghe kiểm tra được đánh dấu vàng. Hợp âm nhập riêng trong Piano Roll.</p><p className="mt-3">Sau khi rà hết, chọn Lưu bản cuối. PDF dạng ảnh cần chuyển thành văn bản trước khi nhập.</p></section></aside></div></div>
 </div>;
}
