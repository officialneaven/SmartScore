/* Browser recovery drafts. Server revisions remain authoritative. */
window.ScoreDraftStore = class {
  constructor({database='ScoreLocalRecoveryV1',clientId=crypto.randomUUID()}={}) {
    this.database=database;this.clientId=clientId;this.tail=Promise.resolve();
  }
  queue(task) {
    const result=this.tail.then(task);this.tail=result.catch(()=>{});return result;
  }
  async open() {
    return new Promise((resolve,reject)=>{
      const request=indexedDB.open(this.database,1);
      request.onupgradeneeded=()=>request.result.createObjectStore('drafts',{keyPath:'key'});
      request.onsuccess=()=>resolve(request.result);
      request.onerror=()=>reject(request.error);
      request.onblocked=()=>reject(new Error('Recovery storage is blocked by another tab'));
    });
  }
  async transaction(mode,action) {
    const db=await this.open();
    try{return await new Promise((resolve,reject)=>{
      const tx=db.transaction('drafts',mode);let result;
      tx.oncomplete=()=>resolve(result);tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||new Error('Recovery write aborted'));
      action(tx.objectStore('drafts'),value=>{result=value});
    });}finally{db.close()}
  }
  static async digest(text) {
    const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
    return [...new Uint8Array(bytes)].map(n=>n.toString(16).padStart(2,'0')).join('');
  }
  capture(sessionId,project,baseRevision) {
    // Clone before the async boundary; later edits must not change this version.
    const payload=JSON.stringify(project),token={key:JSON.stringify([sessionId,this.clientId]),id:crypto.randomUUID(),baseRevision};
    return this.queue(async()=>{
      const record={...token,sessionId,clientId:this.clientId,schemaVersion:1,
        savedAt:new Date().toISOString(),sourceHash:project.source?.sha256,
        sampleRate:project.source?.sampleRate,payload,hash:await window.ScoreDraftStore.digest(payload)};
      await this.transaction('readwrite',store=>store.put(record));return token;
    });
  }
  acknowledge(token,revision) {
    if(!token)return Promise.resolve();
    return this.queue(()=>this.transaction('readwrite',store=>{
      const request=store.get(token.key);
      request.onsuccess=()=>{
        const current=request.result;if(!current)return;
        if(current.id===token.id)store.delete(token.key);
        // A newer edit in this tab includes the accepted edit. Keep its content.
        else if(current.baseRevision===token.baseRevision){current.baseRevision=revision;store.put(current)}
      };
    }));
  }
  discard(record) {
    return this.queue(()=>this.transaction('readwrite',store=>{
      const request=store.get(record.key);
      request.onsuccess=()=>{if(request.result?.id===record.id)store.delete(record.key)};
    }));
  }
  list(sessionId) {
    return this.queue(async()=>{
      const all=await this.transaction('readonly',(store,done)=>{
        const request=store.getAll();request.onsuccess=()=>done(request.result);
      });
      const records=all.filter(record=>record.sessionId===sessionId);
      for(const record of records){
        try{
          if(record.schemaVersion!==1||await window.ScoreDraftStore.digest(record.payload)!==record.hash)throw new Error('Invalid recovery checksum/schema');
          record.project=JSON.parse(record.payload);
          if(!Array.isArray(record.project.notes)||record.project.source?.sha256!==record.sourceHash||record.project.source?.sampleRate!==record.sampleRate)throw new Error('Invalid recovery source');
        }catch(error){record.error=error.message;delete record.project}
      }
      return records.sort((a,b)=>b.savedAt.localeCompare(a.savedAt));
    });
  }
  static compatible(record,project,revision) {
    return !record.error&&!!record.sourceHash&&record.sourceHash===project?.source?.sha256&&
      record.sampleRate===project?.source?.sampleRate&&record.baseRevision===revision;
  }
};
