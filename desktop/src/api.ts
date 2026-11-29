export type Session = {
 id:string;name:string;folderName?:string;noteCount?:number;duration?:number;updatedAt:string;
 validationStatus?:string;timingMismatchCount?:number;sharedNoteWordCount?:number;lyricsMissing?:boolean;
 finalized?:boolean;inputs:Record<string,{name:string;size:number}>;
 project?:{revision:number;notes?:unknown[];analysis?:{manualBpm?:number};source?:{duration?:number}};
};
export async function api<T>(path:string,options:RequestInit={}):Promise<T>{
 const response=await fetch(`/api${path}`,options);
 if(!response.ok){let message=`HTTP ${response.status}`;try{const data=await response.json();message=typeof data.detail==='string'?data.detail:data.detail?.message||data.message||message}catch{/* plain text error */}throw new Error(message)}
 return response.json();
}
export const json=(method:string,value:unknown):RequestInit=>({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
export async function upload(id:string,kind:string,file:File){const data=new FormData();data.append('file',file);return api(`/sessions/${encodeURIComponent(id)}/inputs/${kind}`,{method:'POST',body:data})}
export function sessionStatus(s:Session){if(s.finalized)return 'final';if((s.noteCount??s.project?.notes?.length??0)>0)return 'edit';if(s.inputs.audio)return 'ready';return 'source'}
export const statusNames:Record<string,string>={final:'Đã lưu bản cuối',edit:'Đang chỉnh sửa',ready:'Chờ kí âm',source:'Chưa có audio'};
