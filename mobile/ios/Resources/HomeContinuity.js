// Runs in a private WebView on the existing JSON resource, never on a login page.
// No native cookie store, bridge object, access token, local task queue or retry.
(async function continuity(op) {
  'use strict';
  const base = 'https://luchone.com/home/api/';
  const current = () => location.href === base + 'state';
  const uuid = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  if (!current()) return {status:'changed'};
  const timer = new AbortController();
  const timeout = setTimeout(() => timer.abort(), 20000);
  let dispatch = false;
  async function api(path, body, session) {
    const headers = {Accept:'application/json'};
    const opts = {credentials:'same-origin', cache:'no-store', redirect:'error', signal:timer.signal, headers};
    if (body) {
      opts.method = 'POST';
      headers['Content-Type'] = 'application/json';
      headers['X-LUCH-CSRF'] = session.csrf;
      opts.body = JSON.stringify(body);
    }
    const r = await fetch(base + path, opts);
    if (!r.ok) throw Object.assign(new Error(), {code:r.status});
    return await r.json();
  }
  function clean(x) {
    if (!uuid.test(x?.id) || typeof x.intent !== 'string' || typeof x.state !== 'string') throw Error();
    const result = typeof x.result === 'string' ? x.result : '';
    return {id:x.id, title:x.intent, state:x.state, result,
      source: ['telegram','extension','agent_web','home'].includes(x.surface) ? x.surface : 'unknown',
      version: String(x.revision ?? x.version ?? ''), updated:String(x.updated ?? x.created ?? '')};
  }
  try {
    const s = await api('state');
    if (!s.authenticated) return {status:'guest'};
    if (!s.username || !s.csrf) return {status:'changed'};
    const history = body => api('core/tasks/history',body,s);
    const first = await history({});
    if (!current() || !first.scope || typeof first.scope !== 'string' || !Array.isArray(first.tasks))
      return {status:'changed'};
    const scope = first.scope;
    if (op.scope && op.scope !== scope) return {status:'changed'};
    const same = async () => {
      const now = await api('state');
      return current() && now.authenticated === true && now.username === s.username && now.csrf === s.csrf;
    };
    const seen = new Map();
    function include(rows) {
      for (const raw of rows) {
        const row = clean(raw), known = seen.get(row.id);
        // Disagreement in overlapping sources requires a new read. No client-side LWW.
        if (known && JSON.stringify(known) !== JSON.stringify(row)) throw Object.assign(Error(),{code:409});
        seen.set(row.id,row);
      }
    }
    let more = false, focus = '';
    if (op.kind === 'send' || op.kind === 'resolve') {
      if (!uuid.test(op.id) || op.scope !== scope) return {status:'changed'};
      if (op.kind === 'send') {
        if (!first.available) return {status:'link'};
        if (typeof op.text !== 'string' || !op.text.trim() || op.text.includes('\0') ||
            new TextEncoder().encode(op.text).length > 4096) return {status:'invalid'};
        if (!await same()) return {status:'changed'};
        dispatch = true;
        const ack = await api('core/tasks/submit',{id:op.id,scope,text:op.text},s);
        if (!ack.ok || ack.id !== op.id || ack.scope !== scope) return {status:'unknown'};
      }
      const exact = await history({view:'workspace-task',id:op.id});
      if (exact.scope !== scope) return {status:'changed'};
      if (exact.task?.id !== op.id || (op.text != null && exact.task.intent !== op.text)) return {status:'unknown'};
      focus = op.id;
      include([exact.task]);
    } else if (op.kind !== 'refresh') return {status:'changed'};
    include(first.tasks.filter(x=>x.id !== focus));
    if (first.workspace_history === true && !focus) {
      const page = await history({view:'workspace-history',source:'all',q:''});
      if (page.scope !== scope || !Array.isArray(page.tasks)) return {status:'changed'};
      include(page.tasks);
      more = !!page.next_cursor;
    }
    // Optional projections have independent grants. Never manufacture a successful
    // empty list for a channel that did not respond. Open the original conversation,
    // file or task by its typed ID. All edits still run on the original executor.
    let channels = {};
    if (op.channels && !focus) {
      const [chats,files] = await Promise.all(['core/chats','core/native-jobs'].map(async path => {
        try {
          const value = await api(path);
          return Array.isArray(value.jobs) ? value : null;
        } catch { return null }
      }));
      channels = {chats:!!chats,files:!!files && !files.partial};
      const routes = new Set();
      for (const j of (chats?.jobs || []).slice().sort((a,b)=>b.created-a.created)) {
        if (!/^[a-f0-9]{32}$/.test(j.id) || typeof j.thread!=='string' || typeof j.message!=='string'
            || typeof j.device!=='string') continue;
        const key = JSON.stringify([j.device,j.provider,j.thread]);
        if (routes.has(key)) continue;
        routes.add(key);
        seen.set('chat:'+j.id, {id:'chat:'+j.id, title:j.message, state:j.state==='done' ? 'ANSWER' : 'WAIT',
          result:j.state==='done' && typeof j.reply==='string' ? j.reply : '',source:'chat',
          version:String(j.revision ?? ''),updated:String(j.created ?? '')});
      }
      for (const j of files?.jobs || []) {
        if (j.tool!=='files_read' || j.state!=='DONE' || j.error || j.outcomeUnknown || !uuid.test(j.id)) continue;
        seen.set('file:'+j.id, {id:'file:'+j.id,title:typeof j.name==='string'?j.name:'',state:'FILE',
          result:'',source:'file',version:String(j.revision ?? ''),updated:String(j.created ?? '')});
      }
      const check = await history({});
      if (check.scope !== scope) return {status:'changed'};
    }
    if (!await same()) return {status:'changed'};
    return {status:'ready', scope, channels, user:s.username, focus, items:[...seen.values()],
            canSend:first.available === true, telegram:first.telegram_history_available === true, more};
  } catch(e) {
    if (op.kind === 'send' && !dispatch && ![401,403].includes(e.code)) return {status:'unsent'};
    if (e.code === 409) return {status:'conflict'};
    if (e.code === 401) return {status:'guest'};
    if (e.code === 403) return {status:'link'};
    if (e.code === 400 && dispatch) return {status:'invalid'};
    return {status:dispatch || op.kind === 'resolve' ? 'unknown' : 'offline'};
  } finally { clearTimeout(timeout); }
})
