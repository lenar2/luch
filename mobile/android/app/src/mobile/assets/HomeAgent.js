// Only evaluated by the worker on the Home state document. Never return credentials.
(async function lookup(op,workspace){
if(location.href!=='https://luchone.com/home/api/state')return null;
const root='/home/telegram/oauth/agent/',home='/home/api/';
// The passive history projection uses the enclosing workspace's Home checks.
// Never relink, send, or check a single receipt while browsing the list.
const listing=op.kind==='list';
// Manual playback is read-only. The Android worker holds the exact displayed
// answer hash. Only the original result ID leaves the client on this lookup.
const playback=op.kind==='speak';
let sent=false,stage='home';
const ctrl=new AbortController();
let timeout=setTimeout(()=>ctrl.abort(),op.kind==='ask'?95000:listing?7500:17000);
try{
  const http=async(path,data,extra={},signal=ctrl.signal)=>{
    const opts={cache:'no-store',credentials:'same-origin',redirect:'error',signal,headers:{Accept:'application/json',...extra}};
    if(data){
      opts.method='POST';opts.headers['Content-Type']='application/json';
      // Validated base64 contains no JSON escape characters. Join once for
      // fetch, without building any large WebView script or returning file data.
      if(path===root+'chat'&&op.attachment){
        const {name,parts}=op.attachment;
        opts.body=[JSON.stringify(data).slice(0,-1),',"attachment":{"name":',JSON.stringify(name),
                   ',"base64":"',...parts,'"}}'].join('');
        parts.length=0;
      }else opts.body=JSON.stringify(data);
    }
    const r=await fetch(path,opts);
    let v;
    try{v=await r.json()}
    catch{throw Object.assign(Error('unavailable'),{status:r.status})}
    if(!r.ok||v?.ok===false){
      // A balance can change between status and chat. Only the original chat
      // response can explicitly prove this turn was denied before admission.
      const declined=path===root+'chat' && v?.error==='beta_budget' && v.admitted===false &&
        (v.id==null||v.id===op.id) && (v.subject==null||v.subject===data.expected_subject);
      throw Object.assign(Error(v?.error==='beta_budget'&&v.admitted!==false?'unavailable':v?.error||'unavailable'),
                          {status:r.status,declined});
    }
    return v;
  };
  const requireMatch=ok=>{if(!ok)throw Error('mismatch')};
  const file=op.filename!=null;
  let expected=op.text;
  if(file||op.attachment!=null){
    const name=op.filename;
    if(!['ask','read'].includes(op.kind)||typeof op.text!=='string'||
       typeof name!=='string'||[...name].length>160||name!==name.trim()||
       /[\\/\x00-\x1f\x7f-\x9f\u2028\u2029]/.test(name)||name.lastIndexOf('.')<=0||
       !/\.(jpe?g|png|gif|webp|pdf|docx?|xlsx?|pptx?|txt|md|csv|tsv|rtf|odt)$/i.test(name))
      throw Error('file');
    expected=(op.text.trim()?op.text.trim()+'\n':'')+'['+name+']';
    if(op.expected!==expected)throw Error('file');
    if(op.kind==='read'){
      if(op.attachment!=null)throw Error('file');
    }else{
      const payload=op.attachment,parts=payload?.parts;
      if(payload?.name!==name||!Array.isArray(parts)||!parts.length||parts.length>427)throw Error('file');
      let size=0;
      for(let i=0;i<parts.length;i++){
        const s=parts[i],last=i===parts.length-1;
        if(typeof s!=='string'||!s.length||s.length%4||s.length>65536||
           (!last&&(s.length!==65536||s.endsWith('=')))||!/^[A-Za-z0-9+/]+={0,2}$/.test(s))throw Error('file');
        size+=s.length/4*3-(s.endsWith('==')?2:s.endsWith('=')?1:0);
      }
      if(size!==payload.size||size>20971520)throw Error('file');
    }
  }
  if(listing){
    requireMatch(workspace?.scope && workspace.scope===op.owner && workspace.user && workspace.user===op.user);
  }else if(playback){
    requireMatch(typeof op.id==='string' && /^[A-Za-z0-9_-]{16,80}$/.test(op.id) &&
      typeof op.text==='string' && op.text.trim() && typeof op.version==='string');
  }else requireMatch(['ask','read'].includes(op.kind) && /^[a-f0-9]{32}$/.test(op.id) &&
    typeof op.text==='string' && (op.text.trim()||file) && !op.text.includes('\0') &&
    new TextEncoder().encode(op.text).length<=4096 && ['ru','en'].includes(op.lang));
  const s=listing?null:await http(home+'state');
  if(!listing)requireMatch(op.owner&&s.authenticated===true&&s.username===op.user&&s.csrf);
  const check=async()=>{
    const now=await http(home+'state');
    requireMatch(location.href==='https://luchone.com/home/api/state'&&now.authenticated===true&&now.username===op.user&&s.csrf===now.csrf);
  };
  const agent=(name,data={})=>http(root+name,{channel:'web',...data});
  if(!listing){
    const scope=await http(home+'core/tasks/history',{}, {'X-LUCH-CSRF':s.csrf});
    requireMatch(scope.scope===op.owner);
  }
  stage='session';
  const getStatus=()=>agent('status',{include_subject:true});
  let access=await getStatus();
  // Receipt recovery is a passive read, even after an interrupted upload.
  // Only a confirmed ask with a missing Agent session can restore it via Home.
  if(op.kind==='ask' && access.ok===true && access.signed_in===false){
    stage='link';
    await check();
    const grant=await agent('auth/home');
    if(grant.ok!==true||grant.signed_in!==true)throw Error('link');
    stage='session';
    access=await getStatus();
  }
  const subject=access.subject;
  if(access.ok!==true||access.signed_in!==true||typeof subject!=='string'||!subject)throw Error('session');
  const bind=async()=>{
    stage='binding';
    const b=await http(home+'entitlements');
    requireMatch(b.ok===true&&typeof b.account_id==='string'&&b.account_id===subject);
  };
  await bind();
  if(op.kind==='ask'){
    await check();
    if(access.remaining===0&&!access.unlimited)return {state:'budget',notSent:true};
    stage='send';sent=true;
    const receipt=await agent('chat',{expected_subject:subject,id:op.id,text:op.text,lang:op.lang});
    if(receipt.ok!==true||(receipt.id!=null&&receipt.id!==op.id))throw Error('receipt');
  }
  stage='history';
  const history=async()=>{
    const h=await agent('history',listing?{expected_subject:subject}:{expected_subject:subject,result_id:op.id});
    if(h.ok!==true||!Array.isArray(h.tasks)||(!listing&&h.tasks.length>1))throw Error('ambiguous');
    return h;
  };
  let h=await history();
  const first=h.tasks[0];
  const pending=!h.tasks.length || (first?.state==='PROCESSING' && first.channel==='browser' &&
    first.id===op.id && !first.deleted && !first.tombstone &&
    (first.subject==null || first.subject===subject) && typeof first.question==='string' &&
    first.question.trim()===expected?.trim());
  if((op.kind==='ask'||op.kind==='read') && pending && !ctrl.signal.aborted){
    // Wait only for this ID. A notification is never a receipt or spoken content.
    // Keep time for an exact history read if the optional wait endpoint times out.
    clearTimeout(timeout);
    timeout=setTimeout(()=>ctrl.abort(),42000);
    const wait=new AbortController();
    const deadline=setTimeout(()=>wait.abort(),24000);
    try{
      await http(root+'result-ready',{channel:'web',expected_subject:subject,ids:[op.id]}, {},wait.signal);
    }catch(e){
      if(['account_changed','account_mismatch','mismatch'].includes(e.message))throw e;
      // An explicit denial (even with an empty/HTML body) must not fall
      // through to a second history request or automatic recovery.
      if(e.status===401||e.status===403)return {state:'session',notSent:false};
    }finally{clearTimeout(deadline)}
    await check();
    h=await history();
  }
  const rows=[],deleted=[],seen=new Map();
  for(const x of h.tasks){
    requireMatch(x.subject==null||x.subject===subject);
    const removed=x.deleted||x.tombstone||['DELETED','CLEARED'].includes(x.state);
    if(listing){
      if(x.channel!=='browser')continue; // Telegram is already projected by CORE.
      if(typeof x.id!=='string'||!/^[A-Za-z0-9_-]{16,80}$/.test(x.id))throw Error('bad_id');
      const fingerprint=JSON.stringify([!!removed,x.question,x.state,x.answer,x.created,x.updated,x.revision_id,x.version,x.revision]);
      if(seen.has(x.id)){
        if(seen.get(x.id)!==fingerprint)throw Error('ambiguous');
        continue;
      }
      seen.set(x.id,fingerprint);
    }else if(x.channel!=='browser'||x.id!==op.id)throw Error('wrong_answer');
    if(removed){
      deleted.push('agent:'+x.id);
      continue;
    }
    if(typeof x.question!=='string'||!x.question.trim()||(!listing&&x.question.trim()!==expected.trim()))
      throw Error('wrong_question');
    const value=typeof x.answer==='string'?x.answer.trim():'';
    const empty=!value||value==='Модель не вернула завершённого текстового ответа.'||
      value==='No completed text result was returned by the model.';
    const terminal=x.state==='INCOMPLETE'||x.state==='COMPLETED';
    const state=!terminal?'PENDING':empty?'UNAVAILABLE':x.state==='INCOMPLETE'?'PARTIAL':'ANSWER';
    const row={id:'agent:'+x.id,title:x.question,result:terminal&&!empty?value:'',state,source:'agent'};
    if(listing&&!terminal&&x.state!=='PROCESSING')row.state='UNKNOWN';
    row.version=String(x.revision_id??x.revision??x.version??'');
    row.updated=String(x.updated??x.created??'');
    if(playback && (row.state!=='ANSWER'||op.version!==row.version))throw Error('stale_answer');
    rows.push(row);
  }
  if(!listing){
    const last=await http(home+'core/tasks/history',{}, {'X-LUCH-CSRF':s.csrf});
    requireMatch(last.scope===op.owner);
  }
  await bind();
  if(!listing)await check();
  return {state:'verified',rows,removed:deleted};
}catch(e){
  if(sent && stage==='send' && e.declined===true)return {state:'budget',notSent:true};
  const code=e.message;
  const changed=['account_mismatch','mismatch','account_changed'].includes(code);
  const state=changed?'changed':sent?'unknown':code==='beta_budget'?'budget':code==='file'?'file':stage;
  return {state,notSent:op.kind==='ask'&&!sent};
}finally{clearTimeout(timeout)}
})
