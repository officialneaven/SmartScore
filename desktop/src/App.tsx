import {useCallback,useEffect,useRef,useState,FormEvent} from 'react';
import {Routes,Route,Navigate,Link,useNavigate,useParams,useSearchParams,useLocation} from 'react-router-dom';
import {FolderOpen,Music2,Search,Plus,RefreshCw,ArrowRight,ArrowLeft,ChevronLeft,ChevronRight,Files,Upload,CheckCircle,Clock,FileAudio,Loader2} from 'lucide-react';
import PageTitle from './components/PageTitle';
import {SessionActions,SessionLibraryActions} from './components/SessionActions';
import {api,json,upload,Session,sessionStatus,statusNames} from './api';

function useSessions(){
 const [sessions,setSessions]=useState<Session[]>([]),[error,setError]=useState(''),[loading,setLoading]=useState(true),[nonce,setNonce]=useState(0);
 const refresh=useCallback(()=>setNonce(n=>n+1),[]);
 useEffect(()=>{const controller=new AbortController();setLoading(true);setError('');api<{sessions:Session[]}>('/sessions',{signal:controller.signal}).then(data=>setSessions(data.sessions)).catch(e=>{if(!controller.signal.aborted)setError(e.message)}).finally(()=>{if(!controller.signal.aborted)setLoading(false)});return()=>controller.abort()},[nonce]);
 return {sessions,error,loading,refresh};
}
function formatTime(seconds=0){return `${Math.floor(seconds/60)}:${Math.floor(seconds%60).toString().padStart(2,'0')}`}

function CreateSession({onClose}:{onClose:()=>void}){
 const navigate=useNavigate(),ref=useRef<HTMLDialogElement>(null);
 const [name,setName]=useState(''),[file,setFile]=useState<File|null>(null),[mode,setMode]=useState('AUDIO'),[error,setError]=useState(''),[busy,setBusy]=useState(false),[created,setCreated]=useState<Session|null>(null);
 useEffect(()=>{ref.current?.showModal()},[]);
 const submit=async(event:FormEvent)=>{event.preventDefault();setBusy(true);setError('');try{
   const session=created||await api<Session>('/sessions',json('POST',{name:name.trim()}));setCreated(session);
   if(file)await upload(session.id,'audio',file);
   navigate(`/sessions/${session.id}?input_mode=${mode}`);onClose();
 }catch(e){setError((e as Error).message)}finally{setBusy(false)}};
 return <dialog ref={ref} className="dialog" onCancel={event=>{if(busy)event.preventDefault();else onClose()}}><form onSubmit={submit}>
  <h2 className="text-xl font-bold">Tạo phiên kí âm</h2><p className="mt-2 text-sm text-slate-400">Audio và bản nhạc được lưu cùng một phiên trên máy này.</p>
  <label>Tên phiên<input className="field" required maxLength={120} value={name} disabled={busy||!!created} onChange={e=>setName(e.target.value)} autoFocus/></label>
  <label>File nhạc<input className="field" type="file" accept="audio/*,.wav,.mp3,.flac,.m4a,.ogg" disabled={busy} onChange={e=>setFile(e.target.files?.[0]||null)}/></label>
  <label>Loại audio<select className="field" value={mode} onChange={e=>setMode(e.target.value)} disabled={busy}><option value="AUDIO">Bài hát có nhạc nền — cần tách vocal</option><option value="STEM">Vocal / acapella — kí âm trực tiếp</option></select></label>
  {error&&<p className="error" role="alert">{error}{created&&' Phiên đã tạo được giữ lại; thử tải file lại sẽ dùng cùng phiên.'}</p>}
  <div className="flex justify-end gap-3 mt-5"><button className="btn" type="button" disabled={busy} onClick={onClose}>Đóng</button><button className="btn primary" disabled={busy||!name.trim()}>{busy?<Loader2 size={16} className="animate-spin"/>:<Plus size={16}/>} {busy?'Đang lưu…':created?'Tiếp tục tải file':'Tạo phiên'}</button></div>
 </form></dialog>;
}

function Catalog(){
 const {sessions,error,loading,refresh}=useSessions(),navigate=useNavigate();
 const [search,setSearch]=useState(''),[filter,setFilter]=useState('all'),[sort,setSort]=useState('newest'),[create,setCreate]=useState(false);
 const visible=sessions.filter(s=>(filter==='all'||sessionStatus(s)===filter)&&`${s.name} ${s.inputs.audio?.name||''}`.toLocaleLowerCase().includes(search.toLocaleLowerCase())).sort((a,b)=>sort==='name'?a.name.localeCompare(b.name,'vi'):b.updatedAt.localeCompare(a.updatedAt));
 return <div className="page"><PageTitle title="QUẢN LÝ KÍ ÂM" subtitle={`${sessions.length} phiên trong hệ thống`} icon={<FolderOpen size={20}/>} actions={<button className="btn primary" onClick={()=>setCreate(true)}><Plus size={16}/>Tạo phiên kí âm</button>}/>
  <SessionLibraryActions onChange={refresh}/><div className="catalog-layout"><section className="panel flex flex-col"><div className="panel-title flex items-center gap-2"><FolderOpen size={16} className="text-cyan-400"/>Danh mục</div>
    {['all','source','ready','edit','final'].map(kind=><button key={kind} className={`category ${filter===kind?'active':''}`} onClick={()=>setFilter(kind)}><FolderOpen size={16}/>{kind==='all'?'Tất cả phiên':statusNames[kind]}<span className="count">{kind==='all'?sessions.length:sessions.filter(s=>sessionStatus(s)===kind).length}</span></button>)}
    <div className="workflow mt-auto border-t border-dark-800"><p className="mb-2 font-semibold text-slate-300">Quy trình kí âm</p><p>1. Thêm audio</p><p>2. Chuẩn bị vocal khi cần</p><p>3. Kí âm tự động</p><p>4. Nghe và chỉnh sửa</p><p>5. Lưu bản cuối</p></div>
  </section><section className="panel catalog"><div className="panel-title flex items-center gap-2"><Files size={16} className="text-cyan-400"/>Danh mục phiên <span className="text-cyan-400 text-xs ml-2">({visible.length})</span></div>
    <div className="filters"><label className="field search"><Search size={17} className="text-slate-500"/><input aria-label="Tìm kiếm phiên" placeholder="Tìm kiếm phiên hoặc file nhạc…" value={search} onChange={e=>setSearch(e.target.value)}/></label>
      <select className="field" aria-label="Trạng thái" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">Tất cả trạng thái</option>{Object.entries(statusNames).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select>
      <select className="field" aria-label="Sắp xếp" value={sort} onChange={e=>setSort(e.target.value)}><option value="newest">Mới nhất</option><option value="name">Tên phiên A–Z</option></select><button className="btn" aria-label="Làm mới danh sách" onClick={refresh}><RefreshCw size={16} className={loading?'animate-spin':''}/></button>
    </div>{error&&<div className="error m-3" role="alert">Không tải được danh sách: {error}</div>}
    <div className="table-scroll"><table><thead><tr><th>Tên phiên</th><th>Trạng thái</th><th>Nốt</th><th>Thời lượng</th><th>Cập nhật</th><th>Thao tác</th></tr></thead><tbody>{visible.map(s=>{
      const status=sessionStatus(s),ready=(s.noteCount||0)>0,path=ready?`/scores/${s.id}`:`/sessions/${s.id}`;
      return <tr key={s.id}><td><Link to={path} className="flex items-center gap-3 font-semibold text-sm text-slate-100"><span className="bg-cyan-500/10 text-cyan-400 rounded-md p-2"><FolderOpen size={16}/></span><span className="truncate" title={s.name}>{s.name}</span></Link><p className="mt-1 pl-11 truncate text-slate-500" title={s.inputs.audio?.name}>{s.inputs.audio?.name||'Chưa thêm file'}</p></td><td><span className={`badge ${status}`}>{status==='final'?<CheckCircle size={14}/>:<Clock size={14}/>} {statusNames[status]}</span></td><td className="font-mono">{s.noteCount||'—'}</td><td className="font-mono">{s.duration?formatTime(s.duration):'—'}</td><td className="text-slate-400 whitespace-nowrap">{new Date(s.updatedAt).toLocaleString('vi-VN',{dateStyle:'short',timeStyle:'short'})}</td><td><div className="flex gap-2"><button className="btn text-xs" onClick={()=>navigate(path)}>{ready?'Mở bản kí âm':'Tiếp tục'}<ArrowRight size={14}/></button><SessionActions session={s} onChange={refresh}/></div></td></tr>;
    })}</tbody></table>{!loading&&!visible.length&&<div className="empty">{sessions.length?'Không có phiên phù hợp bộ lọc.':'Chưa có phiên kí âm. Tạo phiên và thêm file nhạc để bắt đầu.'}</div>}{loading&&!sessions.length&&<div className="empty">Đang tải phiên…</div>}</div>
  </section></div>{create&&<CreateSession onClose={()=>{setCreate(false);refresh()}}/>}
 </div>;
}

function Prepare(){
 const {id=''}=useParams(),navigate=useNavigate(),[params,setParams]=useSearchParams();
 const [session,setSession]=useState<Session|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[lyrics,setLyrics]=useState(''),[lyricsDirty,setLyricsDirty]=useState(false),[bpm,setBpm]=useState('');
 const mode=params.get('input_mode')==='STEM'?'STEM':'AUDIO';
 useEffect(()=>{const controller=new AbortController();setSession(null);setError('');api<Session>(`/sessions/${encodeURIComponent(id)}`,{signal:controller.signal}).then(setSession).catch(e=>{if(!controller.signal.aborted)setError(e.message)});return()=>controller.abort()},[id]);
 const add=async(file?:File)=>{if(!file)return;setBusy(true);setError('');try{await upload(id,'audio',file);setSession(await api<Session>(`/sessions/${id}`))}catch(e){setError((e as Error).message)}finally{setBusy(false)}};
 const start=async()=>{setBusy(true);setError('');try{
  if(lyricsDirty)await api(`/sessions/${id}/inputs/lyrics`,{method:'PUT',headers:{'Content-Type':'text/plain;charset=utf-8'},body:lyrics});
  const query=new URLSearchParams({autostart:'1',input_mode:mode});if(bpm)query.set('bpm',bpm);
  navigate(`/scores/${id}?${query}`);
 }catch(e){setError((e as Error).message)}finally{setBusy(false)}};
 return <div className="page"><PageTitle title={session?.name||'Mở phiên kí âm'} icon={<Music2 size={20}/>} actions={<Link className="btn" to="/sessions"><ArrowLeft size={16}/>Danh sách phiên</Link>}/>
  <div className="steps"><span className="active">1 · Audio</span><ArrowRight size={14}/><span>2 · Kí âm tự động</span><ArrowRight size={14}/><span>3 · Chỉnh sửa</span><ArrowRight size={14}/><span>4 · Lưu bản cuối</span></div>
  {error&&<p className="error" role="alert">{error}</p>}
  <div className="workspace-body"><div className="source-grid"><section className="panel p-5"><h2 className="text-lg font-semibold">Nguồn nhạc</h2><p className="text-sm text-slate-400 mt-2">Chọn đúng loại audio để hệ thống chuẩn bị giọng hát trước khi tìm nốt.</p>
   <label className="block mt-5 text-sm">Loại audio<select aria-label="Loại audio" className="field w-full mt-2" value={mode} disabled={busy} onChange={e=>setParams({input_mode:e.target.value})}><option value="AUDIO">Bài hát có nhạc nền</option><option value="STEM">Vocal / acapella đã tách</option></select></label>
   <p className="mt-3 text-xs text-cyan-200">{mode==='AUDIO'?'Tách vocal → nhận dạng giai điệu → mở Piano Roll.':'Dùng vocal trực tiếp → nhận dạng giai điệu → mở Piano Roll.'}</p>
   {session?.inputs.audio?<><p className="mt-5 flex gap-2 items-center"><FileAudio size={18} className="text-cyan-400"/>{session.inputs.audio.name}</p><audio className="w-full mt-3" controls preload="metadata" src={`/api/sessions/${id}/inputs/audio/file`}/></>:<div className="empty">Thêm file nhạc để bắt đầu.</div>}
   {!session?.project?.notes?.length&&<label className="btn mt-4 cursor-pointer"><Upload size={16}/>{session?.inputs.audio?'Chọn lại audio':'Thêm audio'}<input className="hidden" type="file" accept="audio/*,.wav,.mp3,.flac,.m4a,.ogg" disabled={busy||!session} onChange={e=>{void add(e.target.files?.[0]);e.target.value=''}}/></label>}
   <details className="mt-6 border-t border-dark-700 pt-4"><summary className="cursor-pointer text-sm text-slate-300">Lời bài hát và BPM (tùy chọn)</summary><p className="mt-3 text-xs text-slate-400">Có thể thêm hoặc sửa lời trong Piano Roll. Để trống BPM nếu chưa biết.</p><textarea aria-label="Lời bài hát" className="field mt-3 w-full" rows={7} placeholder={session?.inputs.lyrics?'Đã có lời lưu trong phiên. Chỉ nhập nếu muốn thay lời.':'Dán lời bài hát…'} value={lyrics} onChange={e=>{setLyrics(e.target.value);setLyricsDirty(true)}}/><label className="block mt-3">BPM<input aria-label="BPM" type="number" min={40} max={300} step="0.1" className="field ml-3 w-32" value={bpm} onChange={e=>setBpm(e.target.value)}/></label></details>
   <div className="mt-6"><button className="btn primary" onClick={()=>void start()} disabled={busy||!session?.inputs.audio||(!!bpm&&(!Number.isFinite(Number(bpm))||Number(bpm)<40||Number(bpm)>300))}>{busy?<Loader2 size={16} className="animate-spin"/>:<Music2 size={16}/>} {session?.project?.notes?.length?'Tiếp tục chỉnh sửa':'Kí âm tự động'}</button></div>
  </section><aside className="space-y-4"><section className="panel p-5"><h2 className="font-semibold">Trong phiên này</h2><ul className="session-inputs">{Object.entries(session?.inputs||{}).map(([kind,input])=><li key={kind}><span className="text-cyan-300">{({audio:'Audio',lyrics:'Lời bài hát',midi:'MIDI',source_audio:'Audio gốc',accompaniment:'Nhạc đệm'} as Record<string,string>)[kind]||kind}</span><p className="text-slate-400 mt-1">{input.name}</p></li>)}</ul></section><section className="panel p-5 text-sm text-slate-400 leading-6"><h2 className="font-semibold text-slate-200 mb-2">Sau khi kí âm</h2><p>Nghe lại, chỉnh nốt, căn lời và hợp âm trong cùng một Piano Roll. Thay đổi được tự lưu; khi đã rà soát xong, chọn <strong className="text-slate-200">Lưu bản cuối</strong>.</p></section></aside></div></div>
 </div>;
}

function Editor(){const {id=''}=useParams(),[params]=useSearchParams();const query=new URLSearchParams({embed:'1',api_prefix:'/score-engine'});for(const key of ['autostart','input_mode','bpm'])if(params.has(key))query.set(key,params.get(key)!);return <div className="h-full min-h-0 flex flex-col"><div className="flex-none px-4 py-2 border-b border-dark-800"><Link to="/sessions" className="inline-flex gap-2 items-center text-xs text-slate-400 hover:text-cyan-300"><ArrowLeft size={14}/>Quản lý kí âm</Link></div><iframe className="editor-frame flex-1" title="Piano Roll" src={`/score-engine/?${query}#/sessions/${encodeURIComponent(id)}`} allow="autoplay"/></div>}

export default function App(){
 const [compact,setCompact]=useState(false),location=useLocation();
 useEffect(()=>{const mq=matchMedia('(min-width:900px) and (max-aspect-ratio:6/5)');const update=()=>setCompact(mq.matches);update();mq.addEventListener('change',update);return()=>mq.removeEventListener('change',update)},[]);
 return <div className={`app-shell ${compact?'compact':''}`}><aside><Link to="/sessions" className="h-16 border-b border-dark-800 flex items-center px-3 gap-3"><img src="/logo-192.png" alt="" className="w-10 h-10"/>{!compact&&<div><b className="text-white">KÍ ÂM</b><p className="text-xs text-slate-500 uppercase">Bàn kí âm âm nhạc</p></div>}</Link><nav className="pt-6"><Link className="category active" to="/sessions" title="Quản lý kí âm"><Music2 size={24} className="shrink-0"/>{!compact&&'QUẢN LÝ KÍ ÂM'}</Link></nav><div className="mt-auto border-t border-dark-800 p-4 text-xs text-slate-500">{!compact&&'Kí Âm · PC'}</div></aside><div><header className="shell-header"><div className="flex items-center gap-3"><button className="btn !p-1.5" aria-label={compact?'Mở sidebar':'Thu sidebar'} onClick={()=>setCompact(v=>!v)}>{compact?<ChevronRight size={16}/>:<ChevronLeft size={16}/>}</button><span className="text-sm text-slate-400">Kí Âm <span className="mx-2">›</span><b className="text-slate-200">{location.pathname.startsWith('/scores/')?'Chỉnh sửa bản nhạc':'Quản lý phiên'}</b></span></div><span className="text-xs text-cyan-300">Ứng dụng trên máy</span></header><main className="shell-main"><Routes><Route path="/sessions" element={<Catalog/>}/><Route path="/sessions/:id" element={<Prepare/>}/><Route path="/scores/:id" element={<Editor/>}/><Route path="*" element={<Navigate to="/sessions" replace/>}/></Routes></main></div></div>;
}
