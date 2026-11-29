import {useEffect,useRef,useState} from 'react';
import {Download,Upload,MoreHorizontal,Trash2,Copy,RotateCcw,Loader2} from 'lucide-react';
import {api,json,Session,assertNoPendingDraft} from '../api';

export function SessionActions({session,onChange}:{session:Session;onChange:()=>void}){
 const [history,setHistory]=useState<{revision:number;createdAt:string;noteCount:number}[]|null>(null);
 const [open,setOpen]=useState(false),[busy,setBusy]=useState(''),[error,setError]=useState(''),[name,setName]=useState(session.name),[confirmDelete,setConfirmDelete]=useState(false);
 const ref=useRef<HTMLDialogElement>(null);
 useEffect(()=>{if(open){setName(session.name);setError('');setConfirmDelete(false);setHistory(null);ref.current?.showModal()}},[open,session.name]);
 const close=()=>{if(!busy)setOpen(false)};
 const run=async(action:string)=>{setBusy(action);setError('');try{
   const path=`/sessions/${encodeURIComponent(session.id)}`;
   if(action==='export'||action==='duplicate'||action.startsWith('restore:'))await assertNoPendingDraft(session.id);
   if(action==='history'){const value=await api<{versions:{revision:number;createdAt:string;noteCount:number}[]}>(`${path}/versions`);setHistory(value.versions);return}
   if(action.startsWith('restore:')){const current=await api<Session>(path);await api(`${path}/versions/${action.split(':')[1]}/restore`,json('POST',{expectedRevision:current.project?.revision||0,commandId:crypto.randomUUID()}))}
   if(action==='rename')await api(path,json('PUT',{name:name.trim()}));
   if(action==='duplicate')await api(`${path}/duplicate`,{method:'POST'});
   if(action==='delete')await api(path,{method:'DELETE'});
   if(action==='export'){
    const result=await api<{downloadUrl:string}>(`${path}/export`,{method:'POST'});
    const link=document.createElement('a');link.href=result.downloadUrl;link.download='';document.body.append(link);link.click();link.remove();
   }
   onChange();setOpen(false);
  }catch(e){setError((e as Error).message)}finally{setBusy('')}};
 return <><button className="btn session-more" aria-label={`Thao tác phiên ${session.name}`} onClick={()=>setOpen(true)}><MoreHorizontal size={18}/></button>{open&&<dialog ref={ref} className="dialog session-actions" onCancel={e=>{e.preventDefault();close()}}>
  <h2 className="text-lg font-semibold">Quản lý phiên</h2><p className="mt-1 text-slate-400 break-words">{session.name}</p>
  <form onSubmit={e=>{e.preventDefault();void run('rename')}}><label>Tên phiên<input className="field" value={name} maxLength={120} disabled={!!busy} onChange={e=>setName(e.target.value)}/></label><button className="btn" disabled={!!busy||!name.trim()||name.trim()===session.name}>Lưu tên</button></form>
  <div className="session-action-grid"><button className="btn" disabled={!!busy} onClick={()=>void run('duplicate')}><Copy size={16}/>Nhân bản phiên</button><button className="btn" disabled={!!busy} onClick={()=>void run('export')}><Download size={16}/>Xuất toàn bộ JSON</button><button className="btn danger" disabled={!!busy} onClick={()=>setConfirmDelete(true)}><Trash2 size={16}/>Chuyển vào thùng rác</button></div>
  <button className="btn mt-3" disabled={!!busy} onClick={()=>void run('history')}>Lịch sử tự lưu</button>
  {history!==null&&<div className="trash-list"><p className="text-xs text-slate-400">Khôi phục tạo một bản nháp mới và giữ lại các phiên bản trước. Editor đang mở cần tải lại.</p>{!history.length&&<p className="mt-2">Chưa có phiên bản tự lưu.</p>}{history.map(item=><div className="trash-row" key={item.revision}><span>v{item.revision} · {item.noteCount} nốt<small>{new Date(item.createdAt).toLocaleString('vi-VN')}</small></span><button className="btn" disabled={!!busy} onClick={()=>void run(`restore:${item.revision}`)}>Khôi phục</button></div>)}</div>}
  <p className="text-xs text-slate-400 mt-3">JSON chứa audio, MIDI, lời, bản kí âm và lịch sử đã lưu trên máy chủ. Hãy đợi editor báo đã lưu trước khi xuất.</p>
  {confirmDelete&&<div className="delete-confirm"><p>Xóa phiên “{session.name}” khỏi danh sách? Bạn có thể khôi phục từ thùng rác.</p><div className="flex gap-2 mt-3"><button className="btn danger" disabled={!!busy} onClick={()=>void run('delete')}>Xác nhận xóa</button><button className="btn" disabled={!!busy} onClick={()=>setConfirmDelete(false)}>Hủy</button></div></div>}
  {error&&<p className="error mt-3" role="alert">{error}</p>}{busy&&<p className="flex gap-2 mt-3 text-cyan-300" role="status"><Loader2 size={16} className="animate-spin"/>Đang {busy.startsWith('restore:')?'khôi phục phiên bản':({rename:'lưu tên',duplicate:'nhân bản',delete:'xóa',export:'đóng gói JSON',history:'đọc lịch sử'} as Record<string,string>)[busy]}…</p>}
  <div className="flex justify-end mt-5"><button className="btn" disabled={!!busy} onClick={close}>Đóng</button></div>
 </dialog>}</>;
}

type Trashed={id:string;name:string;trashId:string;deletedAt:string};
export function SessionLibraryActions({onChange}:{onChange:()=>void}){
 const [busy,setBusy]=useState(''),[error,setError]=useState(''),[message,setMessage]=useState(''),[trash,setTrash]=useState<Trashed[]|null>(null);
 const picker=useRef<HTMLInputElement>(null),dialog=useRef<HTMLDialogElement>(null);
 useEffect(()=>{if(trash!==null)dialog.current?.showModal()},[trash]);
 const loadTrash=async()=>{setBusy('trash');setError('');try{const value=await api<{sessions:Trashed[]}>('/sessions/trash');setTrash(value.sessions)}catch(e){setError((e as Error).message)}finally{setBusy('')}};
 const importFile=async(file?:File)=>{if(!file)return;setBusy('import');setError('');setMessage('');try{
   const data=new FormData();data.append('file',file);
   const result=await api<Session>('/sessions/import',{method:'POST',body:data});
   setMessage(`Đã nhập phiên “${result.name}”. Phiên mới không ghi đè dữ liệu hiện có.`);onChange();
  }catch(e){setError((e as Error).message)}finally{setBusy('')}};
 const restore=async(item:Trashed)=>{setBusy(item.trashId);setError('');try{await api(`/sessions/trash/${item.trashId}/restore`,{method:'POST'});setTrash(current=>current?.filter(x=>x.trashId!==item.trashId)||[]);onChange()}catch(e){setError((e as Error).message)}finally{setBusy('')}};
 return <div className="library-actions"><div className="flex gap-2 items-center"><button className="btn" disabled={!!busy} onClick={()=>picker.current?.click()}><Upload size={16}/>{busy==='import'?'Đang nhập JSON…':'Nhập session JSON'}</button><input ref={picker} type="file" accept=".json,application/json" hidden onChange={e=>{void importFile(e.target.files?.[0]);e.target.value=''}}/><button className="btn" disabled={!!busy} onClick={()=>void loadTrash()}><Trash2 size={16}/>Thùng rác</button></div>
  {error&&trash===null&&<p className="error mt-2" role="alert">{error}</p>}{message&&<p className="text-cyan-300 mt-2 text-xs" role="status">{message}</p>}
  {trash!==null&&<dialog ref={dialog} className="dialog" onCancel={e=>{e.preventDefault();if(!busy)setTrash(null)}}><h2 className="text-lg font-semibold">Thùng rác</h2>{error&&<p className="error mt-3" role="alert">{error}</p>}<div className="trash-list">{!trash.length?<p className="empty">Không có phiên đã xóa.</p>:trash.map(item=><div key={item.trashId} className="trash-row"><span>{item.name}<small>{new Date(item.deletedAt).toLocaleString('vi-VN')}</small></span><button className="btn" disabled={!!busy} onClick={()=>void restore(item)}><RotateCcw size={16}/>Khôi phục</button></div>)}</div><div className="flex justify-end mt-4"><button className="btn" disabled={!!busy} onClick={()=>setTrash(null)}>Đóng</button></div></dialog>}
 </div>;
}
