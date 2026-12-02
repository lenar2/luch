import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import crypto from 'node:crypto';
import path from 'node:path';

const dir=process.argv[2];
if(!dir)throw Error('Provide the extracted Firefox candidate directory');
test('Safari candidate pairs with its supported API surface; unsupported actions are truthful', async()=>{
 const manifest=JSON.parse(fs.readFileSync(path.join(dir,'manifest.json')));
 assert.equal(manifest.manifest_version,3);
 assert.ok(!manifest.sidebar_action && !manifest.side_panel);
 assert.ok(!manifest.permissions.includes('downloads'));
 assert.deepEqual(manifest.background.scripts,['dom-ops.js','extended-dom-ops.js','background.js']);
 assert.ok(!manifest.permissions.includes('debugger'));
 assert.ok(!manifest.host_permissions.includes('<all_urls>'));
 const handlers={},storage={local:{},session:{}},calls=[],results=[];
 const tab={id:42,title:'Synthetic fixture',url:'https://example.test/fixture',active:true,windowId:1};
 let grants=[],jobs=[],pairBody=null;
 const area=(name)=>({
  get:async k=>Object.fromEntries((Array.isArray(k)?k:[k]).map(x=>[x,storage[name][x]])),
  set:async v=>{Object.assign(storage[name],v)},
  remove:async k=>{for(const x of (Array.isArray(k)?k:[k]))delete storage[name][x]}
 });
 const browser={
  runtime:{id:'luch-test',getManifest:()=>manifest,onMessage:{addListener:f=>handlers.message=f}},
  storage:{local:area('local'),session:area('session')},
  permissions:{contains:async ({permissions,origins})=>{assert.ok(!permissions?.includes('debugger'));return !!origins||permissions.every(x=>manifest.permissions.includes(x))},onRemoved:{addListener:f=>handlers.removed=f}},
  tabs:{query:async()=>[tab],get:async id=>{assert.equal(id,42);return tab},onUpdated:{addListener:()=>{}},onRemoved:{addListener:()=>{}}},
  action:{setBadgeText:async()=>{},setBadgeBackgroundColor:async()=>{}},
  alarms:{create:()=>{},onAlarm:{addListener:f=>handlers.alarm=f}},
  scripting:{executeScript:async ({target,func,args})=>{
   assert.equal(target.tabId,42);
   if(func.name==='luchDomExecutor'){
    const a=args[0];assert.equal(a.expectedOrigin,'https://example.test');calls.push(a.op);
    return [{result:{ok:true,url:tab.url,data:a.op==='read_text'?{text:'fixture read verified'}:{clicked:true}}}];
   }
   return [{result:true}];
  }}
 };
 const fetch=async (url,opts)=>{
  const p=new URL(url).pathname;
  if(p.endsWith('/pair')){pairBody=JSON.parse(opts.body);return {ok:true,json:async()=>({ok:true,token:'MOCK-FIREFOX-PAIRING'})}}
  if(p.endsWith('/health'))return {ok:true,json:async()=>({ok:true,paired:true})};
  if(p.endsWith('/extension/grants')){grants=JSON.parse(opts.body).grants;return {ok:true,json:async()=>({ok:true})}}
  if(p.endsWith('/extension/tab-overview'))return {ok:true,json:async()=>({ok:true})};
  if(p.endsWith('/extension/jobs')){const pending=jobs.splice(0);return {ok:true,json:async()=>({ok:true,jobs:pending})}}
  if(p.endsWith('/extension/result')){results.push(JSON.parse(opts.body));return {ok:true,json:async()=>({ok:true})}}
  throw Error('Unexpected mocked route '+p)
 };
 const ctx=vm.createContext({browser,fetch,AbortController,setTimeout,clearTimeout,Date,URL,crypto:crypto.webcrypto,console,setInterval(){}});
 ctx.self=ctx;
 for(const f of manifest.background.scripts)vm.runInContext(fs.readFileSync(path.join(dir,f),'utf8'),ctx,{filename:f});
 const send=(op,extra={})=>new Promise(resolve=>{assert.equal(handlers.message({op,...extra},{id:'luch-test'},resolve),true)});
 const paired=await send('pair',{code:'12345678'});
 assert.equal(paired.ok,true,JSON.stringify(paired));
 assert.equal(pairBody.browser,'safari');
 assert.equal(grants.length,1);
 assert.equal(grants[0].preciseCursor,false);
 const cap=await send('capabilities');
 assert.equal(cap.ok,true);
 assert.equal(cap.pointer.length,0);
 assert.equal(cap.total,89);
 assert.ok(!cap.read.includes('screenshot'));
 assert.ok(!cap.interact.includes('press_key'));
 const targetId='ext:42:'+grants[0].grantId;
 const run=async (id,op,args={})=>{
  jobs.push({id,targetId,op,args});
  handlers.alarm({name:'luch-poll'});
  for(let n=0;n<40&&!results.some(x=>x.jobId===id);n++)await new Promise(r=>setTimeout(r,25));
  const result=results.find(x=>x.jobId===id);
  assert.ok(result,'job receipt missing: '+id);return result.result;
 };
 assert.equal((await run('r','read_text')).text,'fixture read verified');
 assert.equal((await run('c','click',{selector:'#fixture'})).ok,true);
 for(const op of ['screenshot','pointer_click','press_key','key_chord','downloads_list','download_url','move_tab','discard_tab']){
  assert.equal((await run(op,op)).error,'BROWSER_CAPABILITY_UNSUPPORTED');
 }
 assert.deepEqual(calls,['read_text','click']);
 assert.equal((await send('disable-full')).ok,true);
 assert.equal((await run('revoked','read_text')).error,'USER_TAB_PERMISSION_REQUIRED');
 console.log('SAFARI_VM_PAIRED_READ_CLICK_REVOKED_PASS; capability count',cap.total);
});
