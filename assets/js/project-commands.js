/* Serialized, retryable editor commits. Never rebase a conflicting remote edit. */
window.ScoreCommands = class {
  constructor(request) { this.request = request; this.sessions = new Map(); }
  open(id, revision) { this.sessions.set(id, {revision, tail: Promise.resolve(), pending: null, blocked: null}); }
  save(id, snapshot) {
    return this.submit(id, {type:'replace_project', payload:snapshot});
  }
  submit(id, command) {
    const entry = this.sessions.get(id);
    if (!entry) return Promise.reject(new Error('Reload the session before saving'));
    const run = async () => {
      if (entry.blocked) throw entry.blocked;
      // A lost response must retry the exact command before submitting another edit.
      const send = async () => {
        try {
          const result = await this.request(`/api/sessions/${encodeURIComponent(id)}/commands`, {method:'POST', body:entry.pending});
          entry.revision = result.revision; entry.pending = null;
          return result;
        } catch (error) {
          if (error.status === 409) entry.blocked = error;
          if (error.status && error.status < 500 && error.status !== 409) entry.pending = null;
          throw error;
        }
      };
      if (entry.pending) await send();
      entry.pending = {expectedRevision:entry.revision, commandId:crypto.randomUUID(), command};
      return send();
    };
    const result = entry.tail.then(run);
    entry.tail = result.catch(() => {});
    return result;
  }
};
