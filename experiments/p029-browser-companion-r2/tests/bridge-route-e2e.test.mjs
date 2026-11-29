import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {createServer as createPortProbe} from 'node:net';

async function availableLocalPort(){
 const probe=createPortProbe();
 return new Promise((resolve,reject)=>{
  probe.once('error',reject);
  probe.listen(0,'127.0.0.1',()=>{
   const port=probe.address().port;
   probe.close(err=>err?reject(err):resolve(port));
  });
 });
}
import {createBroker} from '../broker/server.mjs';
import {makeConsentedTabAdapter} from '../bridge-adapter/consented-tab-adapter.mjs';
import {routeCompanionRequest,EXTENSION_ACTIONS} from '../bridge-integration/browser-companion-routes.mjs';

test('real browser bridge route converts authorized tab AI click to a delivered extension job',async()=>{
 const bridgeToken=crypto.randomBytes(32).toString('hex');
 const port=await availableLocalPort();
 const broker=createBroker({bridgeToken,pairingCode:'52978641',port});
 const base='http://127.0.0.1:'+port;
 const origin='chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
 const adapter=makeConsentedTabAdapter({brokerUrl:base,bridgeTokenProvider:()=>bridgeToken,timeoutMs:14500});
 const ext=async(path,method='GET',body,token)=>{
  const r=await fetch(base+path,{method,headers:{origin,...(token?{authorization:'Bearer '+token}:{}),...(body?{'content-type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});
  return{status:r.status,result:await r.json()};
 };
 try{
  await broker.listen();
  const pairing=await ext('/pair','POST',{code:'52978641'});
  assert.equal(pairing.status,200);const token=pairing.result.token;
  const grantId='abcdef012345abcdef012345',targetId='ext:19:'+grantId;
  const initial={tabId:19,grantId,url:'https://example.org/test',title:'Synthetic',scope:'read'};
  assert.equal((await ext('/extension/grants','POST',{grants:[initial]},token)).status,200);
  const denied=await routeCompanionRequest('/v1/click',{browser:'chrome',targetId,selector:'#safe'},adapter);
  assert.equal(denied.status,409);assert.equal(denied.body.error,'INTERACTION_APPROVAL_REQUIRED');
  const wrong=await routeCompanionRequest('/v1/click',{browser:'chrome',targetId:'ext:20:'+grantId,selector:'#safe'},adapter);
  assert.equal(wrong.status,409);assert.equal(wrong.body.error,'USER_TAB_PERMISSION_REQUIRED');
  const evalDenied=await routeCompanionRequest('/v1/evaluate',{browser:'chrome',targetId,expression:'1+1'},adapter);
  assert.equal(evalDenied.status,409);
  await ext('/extension/grants','POST',{grants:[{...initial,scope:'interact'}]},token);
  const pending=routeCompanionRequest('/v1/click',{browser:'chrome',targetId,selector:'#safe'},adapter);
  let jobs=(await ext('/extension/jobs','GET',undefined,token)).result.jobs;
  for(let i=0;!jobs.length&&i<20;i++){await new Promise(r=>setTimeout(r,15));jobs=(await ext('/extension/jobs','GET',undefined,token)).result.jobs}
  assert.equal(jobs.length,1);assert.equal(jobs[0].op,'click');assert.equal(jobs[0].args.selector,'#safe');
  assert.deepEqual((await ext('/extension/jobs','GET',undefined,token)).result.jobs,[],'click delivered no more than once');
  await ext('/extension/result','POST',{jobId:jobs[0].id,result:{ok:true,data:{clicked:true,element:{tag:'button'}}}},token);
  const done=await pending;
  assert.equal(done.status,200);assert.equal(done.body.result.clicked,true);
  // Screenshot output may exceed the former 560 KB broker ceiling. Reject
  // an oversized result without losing its job, then accept a smaller one.
  const shotPending=routeCompanionRequest('/v1/screenshot',{browser:'chrome',targetId},adapter);
  let shotJobs=(await ext('/extension/jobs','GET',undefined,token)).result.jobs;
  for(let i=0;!shotJobs.length&&i<20;i++){await new Promise(r=>setTimeout(r,15));shotJobs=(await ext('/extension/jobs','GET',undefined,token)).result.jobs}
  assert.equal(shotJobs.length,1);assert.equal(shotJobs[0].op,'screenshot');
  const oversized=await ext('/extension/result','POST',{jobId:shotJobs[0].id,result:{ok:true,data:{dataUrl:'data:image/jpeg;base64,'+'A'.repeat(900_001)}}},token);
  assert.equal(oversized.status,413);assert.equal(oversized.result.error,'RESULT_TOO_LARGE');
  const accepted=await ext('/extension/result','POST',{jobId:shotJobs[0].id,result:{ok:true,data:{dataUrl:'data:image/jpeg;base64,'+'A'.repeat(600_000)}}},token);
  assert.equal(accepted.status,200);
  const shotDone=await shotPending;
  assert.equal(shotDone.status,200);assert.equal(shotDone.body.format,'jpeg');assert.equal(shotDone.body.data.length,600_000);
  await ext('/extension/grants','POST',{grants:[]},token);
  const revoked=await routeCompanionRequest('/v1/click',{browser:'chrome',targetId,selector:'#safe'},adapter);
  assert.equal(revoked.status,409);
 }finally{await broker.close()}
});

test('generic consented-tab API exposes the 101 operations implemented in the candidate, not arbitrary evaluation',async()=>{
 const targetId='ext:19:abcdef012345abcdef012345';
 const seen=[];
 const adapter={runAuthorizedAction:async request=>{
  seen.push(request);
  return {data:{operation:request.op}};
 }};
 assert.equal(EXTENSION_ACTIONS.read.length,47);
 assert.equal(EXTENSION_ACTIONS.interact.length,54);
 for(const op of [...EXTENSION_ACTIONS.read,...EXTENSION_ACTIONS.interact]){
  const r=await routeCompanionRequest('/v1/companion/action',{browser:'chrome',targetId,op,args:{}},adapter);
  assert.equal(r.status,200,op);
  assert.equal(r.body.result.operation,op);
 }
 assert.equal(seen.length,101);
 for(const op of ['evaluate','eval','execute_javascript','read_cookies','run_shell','native_mouse_without_permission']){
  const r=await routeCompanionRequest('/v1/companion/action',{browser:'chrome',targetId,op,args:{}},adapter);
  assert.equal(r.status,409,op);
 }
 const invalid=await routeCompanionRequest('/v1/companion/action',{browser:'chrome',targetId,op:'pointer_click',args:[]},adapter);
 assert.equal(invalid.status,400);
 const wrong=await routeCompanionRequest('/v1/companion/action',{browser:'opera',targetId,op:'read_text',args:{}},adapter);
 assert.equal(wrong.status,409);
});
