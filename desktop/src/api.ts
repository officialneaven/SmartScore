export type Session = {
 id:string;name:string;folderName?:string;noteCount?:number;duration?:number;updatedAt:string;
 validationStatus?:string;timingMismatchCount?:number;sharedNoteWordCount?:number;lyricsMissing?:boolean;
 finalized?:boolean;automaticDraft?:boolean;inputs:Record<string,{name:string;size:number}>;
 project?:{revision:number;notes?:unknown[];autoTranscription?:{runId:string};analysis?:{manualBpm?:number};source?:{duration?:number}};
};
export type AutomaticJob={id:string;status:'queued'|'running'|'completed'|'failed'|'interrupted';progress:number;message:string;mode:string;pendingWords?:number};
export async function api<T>(path:string,options:RequestInit={}):Promise<T>{
 const response=await fetch(`/api${path}`,options);
 if(!response.ok){let message=`HTTP ${response.status}`;try{const data=await response.json();message=typeof data.detail==='string'?data.detail:data.detail?.message||data.message||message}catch{/* plain text error */}throw new Error(message)}
 return response.json();
}
export const json=(method:string,value:unknown):RequestInit=>({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
export async function upload(id:string,kind:string,file:File){const data=new FormData();data.append('file',file);return api(`/sessions/${encodeURIComponent(id)}/inputs/${kind}`,{method:'POST',body:data})}
export function sessionStatus(s:Session){if(s.finalized)return 'final';if(s.automaticDraft||s.project?.autoTranscription||(s.noteCount??s.project?.notes?.length??0)>0)return 'edit';if(s.inputs.audio)return 'ready';return 'source'}
export const statusNames:Record<string,string>={final:'Đã lưu bản cuối',edit:'Đang chỉnh sửa',ready:'Chờ kí âm',source:'Chưa có audio'};

// A portable server snapshot must not silently omit an unacknowledged local edit.
export async function assertNoPendingDraft(sessionId:string):Promise<void>{
 const db=await new Promise<IDBDatabase>((resolve,reject)=>{const request=indexedDB.open('ScoreLocalRecoveryV1',1);request.onupgradeneeded=()=>request.result.createObjectStore('drafts',{keyPath:'key'});request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);request.onblocked=()=>reject(new Error('Không đọc được bản nháp: đóng hộp khôi phục ở tab khác rồi thử lại.'))});
 try{const pending=await new Promise<boolean>((resolve,reject)=>{const tx=db.transaction('drafts','readonly'),request=tx.objectStore('drafts').openCursor();let found=false;request.onsuccess=()=>{const cursor=request.result;if(cursor){if(cursor.value.sessionId===sessionId)found=true;cursor.continue()}};tx.oncomplete=()=>resolve(found);tx.onerror=()=>reject(tx.error)});if(pending)throw new Error('Phiên còn bản nháp chưa đồng bộ. Mở Piano Roll để lưu hoặc xử lý khôi phục trước khi xuất, nhân bản hay khôi phục phiên bản.')}finally{db.close()}
}
