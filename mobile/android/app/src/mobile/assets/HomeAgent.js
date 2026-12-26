// Only evaluated by the worker on the Home state document. Never return credentials.
(async function lookup(op){
if(location.href!=='https://luchone.com/home/api/state')return null;
const root='/home/telegram/oauth/agent/',home='/home/api/';
let sent=false,stage='home';
const ctrl=new AbortController(),timeout=setTimeout(()=>ctrl.abort(),op.kind==='ask'?95000:17000);
try{
  const http=async(path,data,extra={})=>{
    const opts={cache:'no-store',credentials:'same-origin',redirect:'error',signal:ctrl.signal,headers:{Accept:'application/json',...extra}};
    if(data){opts.method='POST';opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(data)}
    const r=await fetch(path,opts),v=await r.json();
    if(!r.ok||v?.ok===false)throw Error(v?.error==='beta_budget'&&v.admitted!==false?'unavailable':v?.error||'unavailable');
    return v;
  };
  const requireMatch=ok=>{if(!ok)throw Error('mismatch')};
  requireMatch(['ask','read'].includes(op.kind) && /^[a-f0-9]{32}$/.test(op.id) &&
    typeof op.text==='string' && op.text.trim() && !op.text.includes('\0') &&
    new TextEncoder().encode(op.text).length<=4096 && ['ru','en'].includes(op.lang));
  const s=await http(home+'state');
  requireMatch(op.owner&&s.authenticated===true&&s.username===op.user&&s.csrf);
  const check=async()=>{
    const now=await http(home+'state');
    requireMatch(location.href==='https://luchone.com/home/api/state'&&now.authenticated===true&&now.username===op.user&&s.csrf===now.csrf);
  };
  const agent=(name,data={})=>http(root+name,{channel:'web',...data});
  const scope=await http(home+'core/tasks/history',{}, {'X-LUCH-CSRF':s.csrf});
  requireMatch(scope.scope===op.owner);
  stage='link';
  const grant=await agent('auth/home');
  if(grant.ok!==true||grant.signed_in!==true)throw Error('link');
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
  const h=await agent('history',{expected_subject:subject,result_id:op.id});
  if(h.ok!==true||!Array.isArray(h.tasks)||h.tasks.length>1)throw Error('ambiguous');
  const x=h.tasks[0];
  const rows=[];
  if(x){
    requireMatch(x.subject==null||x.subject===subject);
    if(x.channel!=='browser'||x.id!==op.id||typeof x.question!=='string'||x.question.trim()!==op.text.trim())
      throw Error('wrong_answer');
    const value=typeof x.answer==='string'?x.answer.trim():'';
    const empty=!value||value==='Модель не вернула завершённого текстового ответа.'||
      value==='No completed text result was returned by the model.';
    const terminal=x.state==='INCOMPLETE'||x.state==='COMPLETED';
    const state=!terminal?'PENDING':empty?'UNAVAILABLE':x.state==='INCOMPLETE'?'PARTIAL':'ANSWER';
    rows.push({id:'agent:'+x.id,title:x.question,result:terminal&&!empty?value:'',state,source:'agent'});
  }
  const last=await http(home+'core/tasks/history',{}, {'X-LUCH-CSRF':s.csrf});
  requireMatch(last.scope===op.owner);
  await bind();await check();
  return {state:'verified',rows};
}catch(e){
  const code=e.message;
  const changed=['account_mismatch','mismatch','account_changed'].includes(code);
  const state=changed?'changed':sent?'unknown':code==='beta_budget'?'budget':stage;
  return {state,notSent:op.kind==='ask'&&!sent};
}finally{clearTimeout(timeout)}
})
