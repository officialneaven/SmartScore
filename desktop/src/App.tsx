import {useCallback,useEffect,useState} from 'react';
import {Routes,Route,Navigate,Link,useNavigate,useParams,useSearchParams,useLocation} from 'react-router-dom';
import {FolderOpen,Music2,Search,Plus,RefreshCw,ArrowRight,ArrowLeft,ChevronLeft,ChevronRight,Files,CheckCircle,Clock} from 'lucide-react';
import {CreateSession,Prepare} from './components/AutomaticSession';
import PageTitle from './components/PageTitle';
import {SessionActions,SessionLibraryActions} from './components/SessionActions';
import {api,Session,sessionStatus,statusNames} from './api';

function useSessions(){
 const [sessions,setSessions]=useState<Session[]>([]),[error,setError]=useState(''),[loading,setLoading]=useState(true),[nonce,setNonce]=useState(0);
 const refresh=useCallback(()=>setNonce(n=>n+1),[]);
 useEffect(()=>{const controller=new AbortController();setLoading(true);setError('');api<{sessions:Session[]}>('/sessions',{signal:controller.signal}).then(data=>setSessions(data.sessions)).catch(e=>{if(!controller.signal.aborted)setError(e.message)}).finally(()=>{if(!controller.signal.aborted)setLoading(false)});return()=>controller.abort()},[nonce]);
 return {sessions,error,loading,refresh};
}
function formatTime(seconds=0){return `${Math.floor(seconds/60)}:${Math.floor(seconds%60).toString().padStart(2,'0')}`}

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
      const status=sessionStatus(s),ready=!!s.automaticDraft||(s.noteCount||0)>0,path=ready?`/scores/${s.id}`:`/sessions/${s.id}`;
      return <tr key={s.id}><td><Link to={path} className="flex items-center gap-3 font-semibold text-sm text-slate-100"><span className="bg-cyan-500/10 text-cyan-400 rounded-md p-2"><FolderOpen size={16}/></span><span className="truncate" title={s.name}>{s.name}</span></Link><p className="mt-1 pl-11 truncate text-slate-500" title={s.inputs.audio?.name}>{s.inputs.audio?.name||'Chưa thêm file'}</p></td><td><span className={`badge ${status}`}>{status==='final'?<CheckCircle size={14}/>:<Clock size={14}/>} {statusNames[status]}</span></td><td className="font-mono">{s.noteCount||'—'}</td><td className="font-mono">{s.duration?formatTime(s.duration):'—'}</td><td className="text-slate-400 whitespace-nowrap">{new Date(s.updatedAt).toLocaleString('vi-VN',{dateStyle:'short',timeStyle:'short'})}</td><td><div className="flex gap-2"><button className="btn text-xs" onClick={()=>navigate(path)}>{ready?'Mở bản kí âm':'Tiếp tục'}<ArrowRight size={14}/></button><SessionActions session={s} onChange={refresh}/></div></td></tr>;
    })}</tbody></table>{!loading&&!visible.length&&<div className="empty">{sessions.length?'Không có phiên phù hợp bộ lọc.':'Chưa có phiên kí âm. Tạo phiên và thêm file nhạc để bắt đầu.'}</div>}{loading&&!sessions.length&&<div className="empty">Đang tải phiên…</div>}</div>
  </section></div>{create&&<CreateSession onClose={()=>{setCreate(false);refresh()}}/>}
 </div>;
}

function Editor(){const {id=''}=useParams(),[params]=useSearchParams();const query=new URLSearchParams({embed:'1',api_prefix:'/score-engine'});for(const key of ['autostart','input_mode','bpm'])if(params.has(key))query.set(key,params.get(key)!);return <div className="h-full min-h-0 flex flex-col"><div className="flex-none px-4 py-2 border-b border-dark-800"><Link to="/sessions" className="inline-flex gap-2 items-center text-xs text-slate-400 hover:text-cyan-300"><ArrowLeft size={14}/>Quản lý kí âm</Link></div><iframe className="editor-frame flex-1" title="Piano Roll" src={`/score-engine/?${query}#/sessions/${encodeURIComponent(id)}`} allow="autoplay"/></div>}

export default function App(){
 const [compact,setCompact]=useState(false),location=useLocation();
 useEffect(()=>{const mq=matchMedia('(min-width:900px) and (max-aspect-ratio:6/5)');const update=()=>setCompact(mq.matches);update();mq.addEventListener('change',update);return()=>mq.removeEventListener('change',update)},[]);
 return <div className={`app-shell ${compact?'compact':''}`}><aside><Link to="/sessions" className="h-16 border-b border-dark-800 flex items-center px-3 gap-3"><img src="/logo-192.png" alt="" className="w-10 h-10"/>{!compact&&<div><b className="text-white">KÍ ÂM</b><p className="text-xs text-slate-500 uppercase">Bàn kí âm âm nhạc</p></div>}</Link><nav className="pt-6"><Link className="category active" to="/sessions" title="Quản lý kí âm"><Music2 size={24} className="shrink-0"/>{!compact&&'QUẢN LÝ KÍ ÂM'}</Link></nav><div className="mt-auto border-t border-dark-800 p-4 text-xs text-slate-500">{!compact&&'Kí Âm · PC'}</div></aside><div><header className="shell-header"><div className="flex items-center gap-3"><button className="btn !p-1.5" aria-label={compact?'Mở sidebar':'Thu sidebar'} onClick={()=>setCompact(v=>!v)}>{compact?<ChevronRight size={16}/>:<ChevronLeft size={16}/>}</button><span className="text-sm text-slate-400">Kí Âm <span className="mx-2">›</span><b className="text-slate-200">{location.pathname.startsWith('/scores/')?'Chỉnh sửa bản nhạc':'Quản lý phiên'}</b></span></div><span className="text-xs text-cyan-300">Ứng dụng trên máy</span></header><main className="shell-main"><Routes><Route path="/sessions" element={<Catalog/>}/><Route path="/sessions/:id" element={<Prepare/>}/><Route path="/scores/:id" element={<Editor/>}/><Route path="*" element={<Navigate to="/sessions" replace/>}/></Routes></main></div></div>;
}
