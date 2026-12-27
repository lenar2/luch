// Runs in a private WebView on the existing JSON resource, never on a login page.
// No native cookie store, bridge object, access token, local task queue or retry.
(async function continuity(op,lookup) {
  'use strict';
  const base = 'https://luchone.com/home/api/';
  const current = () => location.href === base + 'state';
  const uuid = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  if (!current()) return {status:'changed'};
  const timer = new AbortController();
  const timeout = setTimeout(() => timer.abort(), 20000);
  let dispatch = false, session;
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
  const conflict = () => { throw Object.assign(Error(),{code:409}) };
  // Distinguish an unavailable operation from a missing account binding.
  // Project only the user's actionable state. Never export the catalogue.
  const gateState = snapshot => {
    if (snapshot.available === true) return 'ready';
    const gate = snapshot.task_gate;
    if (gate?.connected === false) return 'unlinked';
    if (gate?.connected === true && ['task_submit','task_status'].some(k => gate.blocked?.[k] === 'disabled'))
      return 'disabled';
    return 'unavailable';
  };
  const version = x => String(x.revision ?? x.version ?? '');
  const active = x => !x.deleted && !x.tombstone && x.state !== 'DELETED' && x.state !== 'CLEARED';
  // Only the operations supported by Home native_file_result.py.
  const formats=new Map([
    ['office_presentation_create','pptx'],['office_presentation_edit','pptx'],
    ['office_document_create','docx'],['office_document_edit','docx'],
    ['meeting_minutes_docx','docx'],['business_opportunity_proposal_draft','docx'],
    ['office_workbook_create','xlsx'],['office_workbook_edit','xlsx'],
    ['pdf_document_export','pdf'],['business_document_bundle_export','zip']
  ]);
  const officeFormat=j=>j?.deviceId==='core:office' && j.listingSource==='companion' &&
      typeof j.revision==='string' && j.revision ? formats.get(j.tool):undefined;
  // Local selection only. Both native clients round-trip this opaque value.
  // The unmodified server revision stays inside it. Nothing is sent to Home.
  const fileVersion=j=>officeFormat(j) ? JSON.stringify([j.tool,version(j)]) : version(j);
  const isFile=j=>j?.tool==='files_read' || !!officeFormat(j);
  const fileReady = j => active(j) && isFile(j) && j.state === 'DONE' &&
    !j.error && !j.outcomeUnknown && uuid.test(j.id);
  // Home summary-v1 also covers two non-file services. Their status must
  // not hide a complete companion list. Unknown partials stay incomplete.
  function fileSource(list,state) {
    if (!Array.isArray(list?.jobs) || list.ok===false) return false;
    if (list.sources===undefined) return state.artifact_scope===undefined && !list.partial &&
        !list.jobs.some(j=>j?.listingSource!==undefined);
    if (typeof state.artifact_scope!=='string' || !state.artifact_scope) return false;
    const c=list.sources?.companion;
    if (c?.available!==true || c.partial!==false) return false;
    if (list.partial===false) return true;
    return list.partial===true && ['transport_router','direct_agent_relay'].some(key=>{
      const other=list.sources[key];
      return other?.available===false || other?.partial===true;
    });
  }
  function fileRow(list,job) {
    return list?.sources===undefined || (list.sources?.companion?.available===true &&
        job?.listingSource==='companion' && typeof job.revision==='string' && job.revision.length>0);
  }
  // A file selection is for one result version. A revoked or replaced job must
  // never turn into a share of the replacement, even with an unchanged job ID.
  function selected(list,state) {
    if (!fileSource(list,state)) return null;
    const matches = list.jobs.filter(x => x?.id === op.id);
    if (matches.length !== 1 || !fileRow(list,matches[0]) || !fileReady(matches[0])) return null;
    if (list.sources!==undefined && !op.version) return null;
    const job=matches[0];
    if (op.version !== undefined && op.version !== fileVersion(job)) conflict();
    return JSON.stringify([version(job),job.tool,job.deviceId,job.listingSource,job.name,job.created,job.updated,job.size,job.digest]);
  }
  function clean(x) {
    if (!uuid.test(x?.id) || typeof x.intent !== 'string' || typeof x.state !== 'string') throw Error();
    const result = typeof x.result === 'string' ? x.result : '';
    return {id:x.id, title:x.intent, state:x.state, result,
      source: ['telegram','extension','agent_web','home'].includes(x.surface) ? x.surface : 'unknown',
      version: version(x), updated:String(x.updated ?? x.created ?? '')};
  }
  try {
    const s = session = await api('state');
    if (s?.authenticated === false) return {status:'guest'};
    if (s?.authenticated !== true || !s.username || !s.csrf) return {status:'offline'};
    if (op.knownUser && s.username !== op.knownUser) return {status:'changed'};
    const history = async body => {
      try {
        const h = await api('core/tasks/history',body,s);
        if (!h || h.ok === false || typeof h.scope !== 'string' || !h.scope ||
            ((!body.view || body.view === 'workspace-history') && !Array.isArray(h.tasks))) throw Error();
        return h;
      } catch (e) {
        throw Object.assign(Error(), {history:true,code:e?.code});
      }
    };
    let first = await history({});
    if (!current() || !first.scope || typeof first.scope !== 'string' || !Array.isArray(first.tasks))
      return {status:'changed'};
    const scope = first.scope;
    if (op.scope && op.scope !== scope) return {status:'changed'};
    const same = async () => {
      const now = await api('state');
      return current() && now.authenticated === true && now.username === s.username && now.csrf === s.csrf &&
        (op.kind!=='artifact' || now.artifact_scope===s.artifact_scope);
    };
    if (op.recheck === true && op.scope === scope && ['refresh','resolve'].includes(op.kind) &&
        first.available !== true && first.task_gate?.connected === true) {
      if (!await same()) return {status:'changed'};
      const gate=await history({view:'task-availability',scope});
      if (gate.scope!==scope) return {status:'changed'};
      first=await history({});
      if (first.scope!==scope || !Array.isArray(first.tasks)) return {status:'changed'};
    }
    if (op.kind === 'artifact') {
      if (!uuid.test(op.id) || op.scope !== scope || !await same()) return {status:'changed'};
      const list = await api('core/native-jobs');
      const before = selected(list,s);
      if (!before) return {status:'missing'};
      const format=officeFormat(list.jobs.find(j=>j?.id===op.id));
      const scoped = list.sources!==undefined || s.artifact_scope!==undefined;
      const file = await fetch(base+'core/artifacts/'+op.id,{credentials:'same-origin',cache:'no-store',
        redirect:'error',signal:timer.signal});
      const header = file.headers.get('Content-Disposition') || '';
      const ok = /^attachment; filename="([A-Za-z0-9._ -]{1,180})"(?:; filename\*=UTF-8''((?:[A-Za-z0-9._-]|%[0-9A-F]{2}){1,180}))?$/.exec(header);
      if (!file.ok || file.headers.get('Content-Type')!=='application/octet-stream' || !ok) return {status:'missing'};
      const fileScope=file.headers.get('X-LUCH-Artifact-Scope');
      if ((scoped || fileScope!=null) && fileScope!==s.artifact_scope) return {status:'changed'};
      const name = ok[2] ? decodeURIComponent(ok[2]) : ok[1];
      if (!/^[\p{L}\p{M}\p{N}._ -]+$/u.test(name) || /^[ .]|[ .]$/.test(name)) return {status:'missing'};
      if (format && !name.endsWith('.'+format)) return {status:'missing'};
      if (Number(file.headers.get('Content-Length')) > 2097152) return {status:'missing'};
      const buf = new Uint8Array(await file.arrayBuffer());
      if (buf.length > 2097152 || (format && !buf.length)) return {status:'missing'};
      let bytes = '';
      for(let i=0;i<buf.length;i+=8192) bytes+=String.fromCharCode(...buf.subarray(i,i+8192));
      if (selected(await api('core/native-jobs'),s) !== before) conflict();
      const after = await history({});
      if (after.scope!==scope || !await same()) return {status:'changed'};
      return {status:'artifact',id:op.id,scope,name,data:btoa(bytes)};
    }
    const seen = new Map();
    const removed = new Set();
    function put(key,row) {
      if (!row) {
        if (seen.has(key)) conflict();
        removed.add(key);
        return;
      }
      const known=seen.get(key);
      if (removed.has(key) || (known && JSON.stringify(known)!==JSON.stringify(row))) conflict();
      seen.set(key,row);
    }
    function include(rows) {
      for (const raw of rows) {
        if (!uuid.test(raw.id)) conflict();
        put(raw.id,active(raw) ? clean(raw) : null);
      }
    }
    let cursor = '', focus = '';
    if (op.kind === 'send' || op.kind === 'resolve') {
      if (!uuid.test(op.id) || op.scope !== scope) return {status:'changed'};
      if (op.kind === 'send') {
        if (first.available !== true) return {status:op.reusing ? 'unknown' : 'unsent',blocked:true};
        if (typeof op.text !== 'string' || !op.text.trim() || op.text.includes('\0') ||
            new TextEncoder().encode(op.text).length > 4096) return {status:'invalid'};
        if (!await same()) return {status:'changed'};
        dispatch = true;
        let ack;
        try {
          ack = await api('core/tasks/submit',{id:op.id,scope,text:op.text},s);
        } catch (e) {
          // Only the submit endpoint can reject a new request as invalid.
          // A failed readback after 202 must preserve the reserved ID.
          if (e.code === 400 && !op.reusing) return {status:'invalid'};
          throw e;
        }
        if (!ack.ok || ack.id !== op.id || ack.scope !== scope) return {status:'unknown'};
      }
      let exact;
      try { exact=await history({view:'workspace-task',id:op.id}) }
      catch(e) {
        if (op.kind !== 'resolve' || e.code !== 404) throw e;
        exact = {scope,task:null};
      }
      if (exact.scope !== scope) return {status:'changed'};
      if (op.kind === 'resolve' && exact.task === null && !first.tasks.some(t=>t.id===op.id)) {
        // A preflight interrupted by process death may never have reached submit.
        // Require an explicit decision and reuse the exact original ID and text.
        const check = await history({});
        if (check.scope !== scope || !await same()) return {status:'changed'};
        if (!Array.isArray(check.tasks) || check.tasks.some(t=>t.id===op.id)) return {status:'unknown'};
        return {status:'retry',scope,user:s.username,canSend:check.available===true,gate:gateState(check)};
      }
      if (exact.task?.id !== op.id || !active(exact.task) || (op.text != null && exact.task.intent !== op.text)) return {status:'unknown'};
      focus = op.id;
      include([exact.task]);
    } else if (op.kind !== 'refresh' && op.kind !== 'older') return {status:'changed'};
    const older = op.kind === 'older';
    if (older && (!first.workspace_history || op.scope !== scope || op.user !== s.username ||
                  typeof op.cursor !== 'string' || !op.cursor)) return {status:'changed'};
    include(first.tasks.filter(x=>x.id !== focus));
    if (first.workspace_history === true && !focus) {
      const query = {view:'workspace-history',source:'all',q:''};
      if (older) {
        try { query.cursor = JSON.parse(op.cursor) } catch (e) { return {status:'changed'} }
        if (!query.cursor) return {status:'changed'};
      }
      const page = await history(query);
      if (page.scope !== scope || !Array.isArray(page.tasks)) return {status:'changed'};
      if (older && query.cursor.v && page.snapshot !== query.cursor.v) conflict();
      include(page.tasks);
      cursor = page.next_cursor ? JSON.stringify(page.next_cursor) : '';
      if (older && cursor === op.cursor) return {status:'conflict'};
    }
    // Optional projections have independent grants. Never manufacture a successful
    // empty list for a channel that did not respond. Open the original conversation,
    // file or task by its typed ID. All edits still run on the original executor.
    let channels = {};
    if (op.channels && !focus && !older) {
      // A passive Agent read runs alongside the other optional projections.
      // Scope and session are checked around all three, before returning any row.
      const list = op.kind==='refresh' && typeof lookup==='function';
      const agent = list ? lookup({kind:'list',owner:scope,user:s.username},{scope,user:s.username}) : null;
      const [chats,files,answers] = await Promise.all([...['core/chats','core/native-jobs'].map(async path => {
        try {
          const value = await api(path);
          return Array.isArray(value.jobs) ? value : null;
        } catch { return null }
      }),agent]);
      channels = {chats:!!chats,files:fileSource(files,s)};
      if(list){
        channels.agent=answers?.state==='verified' && Array.isArray(answers.rows);
        if(channels.agent){
          for(const id of answers.removed)put(id,null);
          for(const row of answers.rows)put(row.id,row);
        }
      }
      const routes = new Set(), messageIds = new Map();
      // Retain every original message for search. Only the newest per
      // conversation is shown until the user types a search term.
      for (const j of (chats?.jobs || []).slice().sort((a,b)=>b.created-a.created)) {
        if (!/^[a-f0-9]{32}$/.test(j.id) || typeof j.thread!=='string' || typeof j.message!=='string'
            || typeof j.device!=='string') continue;
        const fingerprint=JSON.stringify([j.device,j.provider,j.thread,j.created,version(j),j.state,j.message,j.reply,active(j)]);
        if(messageIds.has(j.id)) {
          if(messageIds.get(j.id)!==fingerprint) conflict();
          continue;
        }
        messageIds.set(j.id,fingerprint);
        if (!active(j)) continue;
        const key = JSON.stringify([j.device,j.provider,j.thread]);
        const earlier=routes.has(key);
        routes.add(key);
        put('chat:'+j.id, {id:'chat:'+j.id, title:j.message, state:j.state==='done' ? 'ANSWER' : 'WAIT',
          result:j.state==='done' && typeof j.reply==='string' ? j.reply : '',source:'chat',earlier,
          version:version(j),updated:String(j.updated ?? j.created ?? '')});
      }
      for (const j of channels.files ? files.jobs : []) {
        if (!fileRow(files,j) || !uuid.test(j?.id) || !isFile(j)) continue;
        if (!fileReady(j)) { put('file:'+j.id,null); continue }
        put('file:'+j.id, {id:'file:'+j.id,title:typeof j.name==='string' && j.name ? j.name : (officeFormat(j)||'').toUpperCase(),state:'FILE',
          result:'',source:'file',version:fileVersion(j),updated:String(j.updated ?? j.created ?? '')});
      }
      const check = await history({});
      if (check.scope !== scope) return {status:'changed'};
      if (first.feed_revision && check.feed_revision !== first.feed_revision) conflict();
    }
    if (older) {
      const check = await history({});
      if (check.scope !== scope || check.workspace_history !== true) return {status:'changed'};
      if (!Array.isArray(check.tasks)) return {status:'offline'};
      if (first.feed_revision && check.feed_revision !== first.feed_revision) conflict();
      include(check.tasks);
    }
    // Return to the exact goal, even if it no longer fits on page one. This
    // is a read, not a resubmission. Never infer ownership from a visible ID.
    let resume = '';
    if (op.kind === 'refresh' && op.focus) {
      if (op.scope !== scope || !uuid.test(op.focus)) return {status:'changed'};
      const selectedId = op.focus;
      if (!seen.has(selectedId) && !removed.has(selectedId)) {
        const exact = await history({view:'workspace-task', id:selectedId});
        if (exact.scope !== scope) return {status:'changed'};
        if (exact.task === null) put(selectedId,null);
        else {
          if (exact.task?.id !== selectedId) conflict();
          include([exact.task]);
        }
      }
      if (seen.has(selectedId)) resume = selectedId;
    }
    if (!await same()) return {status:'changed'};
    return {status:'ready', removed:[...removed], scope, channels, user:s.username, focus, resume, gate:gateState(first), items:[...seen.values()].sort((a,b)=>Number(!!a.earlier)-Number(!!b.earlier)),
            canSend:first.available === true, telegram:first.telegram_history_available === true, more:!!cursor, cursor};
  } catch(e) {
    // A task/history denial is not proof of logout. Ask Home once, without
    // retrying history or submit. Never reuse history or rights after a failure.
    if (e.history && e.code !== 409) {
      let now;
      try { now = await api('state') } catch (error) {
        if (error.code === 401) return {status:'guest'};
      }
      if (now?.authenticated === false) return {status:'guest'};
      if (now?.authenticated === true && (!current() || now.username !== session.username || now.csrf !== session.csrf))
        return {status:'changed'};
      if (op.kind === 'send' && !dispatch) return {status:op.reusing ? 'unknown' : 'unsent'};
      if (dispatch || op.kind === 'resolve') return {status:'unknown'};
      return {status:now?.authenticated === true ? 'history' : 'offline'};
    }
    if (op.kind === 'send' && !dispatch && ![401,403].includes(e.code)) {
      // Only a first attempt can prove that this ID has never left the device.
      return {status:op.reusing ? 'unknown' : 'unsent'};
    }
    if (dispatch && e.code === 503) return {status:'unknown'};
    if (e.code === 409) return {status:'conflict'};
    if (e.code === 401) return {status:'guest'};
    if (e.code === 403) return {status:'link'};
    return {status:dispatch || op.kind === 'resolve' ? 'unknown' : 'offline'};
  } finally { clearTimeout(timeout); }
})
