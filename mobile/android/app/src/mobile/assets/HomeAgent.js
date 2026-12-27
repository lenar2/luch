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
const ctrl=new AbortController(),timeout=setTimeout(()=>ctrl.abort(),op.kind==='ask'?95000:listing?7500:17000);
try{
  const http=async(path,data,extra={})=>{
    const opts={cache:'no-store',credentials:'same-origin',redirect:'error',signal:ctrl.signal,headers:{Accept:'application/json',...extra}};
    if(data){opts.method='POST';opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(data)}
    const r=await fetch(path,opts),v=await r.json();
    if(!r.ok||v?.ok===false)throw Error(v?.error==='beta_budget'&&v.admitted!==false?'unavailable':v?.error||'unavailable');
    return v;
  };
  const requireMatch=ok=>{if(!ok)throw Error('mismatch')};
  if(listing){
    requireMatch(workspace?.scope && workspace.scope===op.owner && workspace.user && workspace.user===op.user);
  }else if(playback){
    requireMatch(typeof op.id==='string' && /^[A-Za-z0-9_-]{16,80}$/.test(op.id) &&
      typeof op.text==='string' && op.text.trim() && typeof op.version==='string');
  }else requireMatch(['ask','read'].includes(op.kind) && /^[a-f0-9]{32}$/.test(op.id) &&
    typeof op.text==='string' && op.text.trim() && !op.text.includes('\0') &&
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
    if(!playback){
      stage='link';
      const grant=await agent('auth/home');
      if(grant.ok!==true||grant.signed_in!==true)throw Error('link');
    }
  }
  stage='session';
  const access=await agent('status',{include_subject:true}),subject=access.subject;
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
  const h=await agent('history',listing?{expected_subject:subject}:{expected_subject:subject,result_id:op.id});
  if(h.ok!==true||!Array.isArray(h.tasks)||(!listing&&h.tasks.length>1))throw Error('ambiguous');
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
    if(typeof x.question!=='string'||!x.question.trim()||(!listing&&x.question.trim()!==op.text.trim()))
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
  const code=e.message;
  const changed=['account_mismatch','mismatch','account_changed'].includes(code);
  const state=changed?'changed':sent?'unknown':code==='beta_budget'?'budget':stage;
  return {state,notSent:op.kind==='ask'&&!sent};
}finally{clearTimeout(timeout)}
})
