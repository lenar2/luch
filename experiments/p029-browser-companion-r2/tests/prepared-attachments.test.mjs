import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import crypto from 'node:crypto';

const dom=fs.readFileSync(new URL('../extension/dom-ops.js',import.meta.url),'utf8');
const worker=fs.readFileSync(new URL('../extension/background.js',import.meta.url),'utf8');
const edge=fs.readFileSync(new URL('../supabase/functions/p029-browser-companion/index.ts',import.meta.url),'utf8');
const origin='https://example.test';
const makeFile=(data='synthetic attachment',name='test.txt',mimeType='text/plain')=>{
 const bytes=Buffer.from(data);
 return {name,mimeType,dataBase64:bytes.toString('base64'),sha256:crypto.createHash('sha256').update(bytes).digest('hex')};
};
function verifier(overrides={}){
 const ctx=vm.createContext({crypto:crypto.webcrypto,atob,btoa,...overrides});
 ctx.self=ctx;vm.runInContext(dom,ctx);
 return ctx;
}
test('prepared attachment verifies exact binary bytes, supports multiple files and empty files',async()=>{
 const c=verifier(),a=makeFile(Buffer.from([0,1,255,254]),'binary.bin','application/octet-stream'),b=makeFile('','empty.txt');
 const actual=await c.luchVerifyPreparedFiles([a,b]);
 assert.equal(actual[0].size,4);assert.equal(actual[0].sha256,a.sha256);
 assert.equal(actual[1].size,0);assert.equal(actual[1].sha256,b.sha256);
});
test('prepared attachment rejects invalid names, base64 and digest',async()=>{
 const c=verifier(),f=makeFile();
 for(const name of ['../bad','a/b','a\\b','..','bad\nname'])
  await assert.rejects(c.luchVerifyPreparedFiles([{...f,name}]),/ATTACHMENT_INVALID_FILENAME/);
 await assert.rejects(c.luchVerifyPreparedFiles([{...f,dataBase64:'!not-valid!'}]),/ATTACHMENT_INVALID_BASE64/);
 await assert.rejects(c.luchVerifyPreparedFiles([{...f,sha256:'0'.repeat(64)}]),/ATTACHMENT_DIGEST_MISMATCH/);
 await assert.rejects(c.luchVerifyPreparedFiles([{...makeFile(Buffer.from([0])),dataBase64:'AB=='}]),/ATTACHMENT_INVALID_BASE64/);
});
test('prepared attachment supports ordinary large images and the 25 MiB transport boundary',async()=>{
 const c=verifier();
 assert.equal(c.LUCH_ATTACHMENT_MAX_BYTES,25*1024*1024);
 const image=makeFile(Buffer.alloc(6*1024*1024,165),'large-image.png','image/png');
 const imageResult=await c.luchVerifyPreparedFiles([image]);
 assert.equal(imageResult[0].size,6*1024*1024);
 assert.equal(imageResult[0].sha256,image.sha256);
 const boundary=makeFile(Buffer.alloc(c.LUCH_ATTACHMENT_MAX_BYTES,17),'boundary.bin','application/octet-stream');
 const boundaryResult=await c.luchVerifyPreparedFiles([boundary]);
 assert.equal(boundaryResult[0].size,c.LUCH_ATTACHMENT_MAX_BYTES);
 assert.equal(boundaryResult[0].sha256,boundary.sha256);
});
test('oversized file and batch fail before decoding and use a size error',async()=>{
 let decodeCalls=0;
 const c=verifier({atob:s=>{decodeCalls++;return atob(s)}});
 const half=makeFile(Buffer.alloc(13*1024*1024,1));
 await assert.rejects(c.luchVerifyPreparedFiles([half,half]),/ATTACHMENT_TRANSPORT_SIZE_EXCEEDED/);
 const large=makeFile(Buffer.alloc(c.LUCH_ATTACHMENT_MAX_BYTES+1,1));
 await assert.rejects(c.luchVerifyPreparedFiles([large]),/ATTACHMENT_TRANSPORT_SIZE_EXCEEDED/);
 assert.equal(decodeCalls,0);
});
function createWorker(){
 const tab={id:10,url:origin+'/form',title:'Synthetic',windowId:1,status:'complete',active:true,index:0};
 const handlers={},storage={local:{auth:{token:'SYNTHETIC_DEVICE'},fullMode:true},session:{grants:{10:{tabId:10,grantId:'syntheticgrant',origin,url:tab.url,title:tab.title,scope:'interact',preciseCursor:true}}}},calls=[];
 const persistence=scope=>({
  async get(k){return {[k]:storage[scope][k]}},
  async set(v){Object.assign(storage[scope],v)},
  async remove(k){for(const x of Array.isArray(k)?k:[k])delete storage[scope][x]}
 });
 const popup='chrome-extension://synthetic/popup.html';
 const chrome={
  runtime:{id:'synthetic',getURL:()=>popup,getManifest:()=>({version:'0.8.10'}),onMessage:{addListener:cb=>handlers.msg=cb}},
  storage:{local:persistence('local'),session:persistence('session')},
  permissions:{contains:async()=>true,onRemoved:{addListener(){}}},
  tabs:{query:async()=>[tab],get:async()=>tab,onUpdated:{addListener(){}},onCreated:{addListener(){}},onRemoved:{addListener(){}}},
  action:{setBadgeText:async()=>{},setBadgeBackgroundColor:async()=>{}},
  alarms:{create(){},onAlarm:{addListener(){}}},
  scripting:{executeScript:async spec=>{calls.push(spec);return [{result:{ok:true,url:tab.url,data:{attached:true,serverUploadVerified:false}}}]}},
  debugger:{attach:async()=>{},detach:async()=>{}}
 };
 const fetch=async()=>({ok:true,json:async()=>({ok:true,paired:true,jobs:[]})});
 const context=vm.createContext({chrome,fetch,AbortController,URL,Date,crypto:crypto.webcrypto,atob,btoa,setTimeout,clearTimeout,setInterval:()=>0,console});
 context.self=context;context.importScripts=()=>{};
 vm.runInContext(dom,context);vm.runInContext(worker,context);
 const run=(args={})=>{context.job={targetId:'ext:10:syntheticgrant',op:'attach_files',args:{selector:'#upload',origin,files:[makeFile()],...args}};return vm.runInContext('performJob(job)',context)};
 return {storage,context,chrome,tab,calls,run};
}
test('worker permits attachments under the existing interaction grant without an extra setting',async()=>{
 const e=createWorker();
 // An obsolete default from 0.8.10 must not keep an authorized tab blocked.
 e.storage.local.preparedAttachmentsEnabled=false;
 assert.equal((await e.run()).ok,true);
 assert.equal((await e.run({files:[makeFile('second')]})).ok,true);
 assert.equal(e.calls.length,2);
 for(const c of e.calls){
  assert.equal(c.target.tabId,10);assert.equal(c.func.name,'luchAttachPreparedFiles');
  assert.equal(c.args[0].expectedOrigin,origin);
 }
 e.storage.session.grants[10].scope='read';
 assert.equal((await e.run()).error,'INTERACTION_APPROVAL_REQUIRED');
 assert.equal(e.calls.length,2);
});
test('worker denies cross-origin, read-only, stale-grant and invalid payload attachment',async()=>{
 const e=createWorker();
 assert.equal((await e.run({origin:'https://different.example'})).error,'ATTACHMENT_DESTINATION_MISMATCH');
 assert.equal((await e.run({files:[{...makeFile(),sha256:'0'.repeat(64)}]})).error,'ATTACHMENT_DIGEST_MISMATCH');
 e.storage.session.grants[10].scope='read';
 assert.equal((await e.run()).error,'INTERACTION_APPROVAL_REQUIRED');
 e.storage.session.grants[10].scope='interact';
 e.tab.url='https://different.example/form';
 assert.equal((await e.run()).error,'TAB_ORIGIN_CHANGED');
 e.tab.url=origin+'/form';delete e.storage.session.grants[10];
 assert.equal((await e.run()).error,'USER_TAB_PERMISSION_REQUIRED');
 assert.equal(e.calls.length,0);
});
test('cloud advertises the dedicated write tool and clears single-delivery payload data',()=>{
 assert.match(edge,/case "attach_files":/);
 assert.match(edge,/add\("selector",true\);add\("origin",true\);add\("files",true\)/);
 assert.match(edge,/args\.origin!==g\.origin/);
 assert.match(edge,/job\.op==="attach_files"\?\{args:\{\}\}/);
 assert.match(edge,/claimed\.op==="attach_files"\?job\.args:claimed\.args/);
 assert.match(edge,/op==="attach_files"\?\{args:\{\}\}/);
});
