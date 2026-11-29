// Isolated browser proof, synthetic files and loopback receiver only.
// Never use an existing profile or a user's production tab.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import http from 'node:http';
import {spawn} from 'node:child_process';

const bin=process.env.LUCH_TEST_CHROME||(process.platform==='linux'?'/usr/bin/chromium':'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const profile=await fs.mkdtemp(path.join(os.tmpdir(),'luch-attachment-fixture-'));
const digest=b=>crypto.createHash('sha256').update(b).digest('hex');
const fixture='<form id="fixture" enctype="multipart/form-data"><input id="upload" type="file" name="files" multiple style="display:none"><input id="single" type="file"><input id="text" type="text"><div data-luch-no-ai><input id="protected" type="file"></div></form><script>window.events=[];for(const type of ["input","change"])document.querySelector("#upload").addEventListener(type,e=>window.events.push(e.type));document.querySelector("#upload").addEventListener("change",e=>{window.uploadPromise=fetch("/receive",{method:"POST",body:new FormData(document.querySelector("#fixture"))}).then(r=>r.json());e.target.value=""});</script>';
const server=http.createServer(async(req,res)=>{
 try{
  if(req.url==='/receive'&&req.method==='POST'){
   const chunks=[];for await(const chunk of req)chunks.push(chunk);
   const request=new Request('http://127.0.0.1/receive',{method:'POST',headers:{'content-type':req.headers['content-type']},body:Buffer.concat(chunks)});
   const form=await request.formData();
   const files=[];
   for(const f of form.getAll('files')){const bytes=Buffer.from(await f.arrayBuffer());files.push({name:f.name,mimeType:f.type,size:bytes.length,sha256:digest(bytes)})}
   res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify(files));return;
  }
  res.writeHead(200,{'content-type':'text/html; charset=utf-8'});res.end(fixture);
 }catch(e){res.writeHead(500);res.end(String(e.message))}
});
let chrome,ws;
const delay=ms=>new Promise(r=>setTimeout(r,ms));
try{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const origin='http://127.0.0.1:'+server.address().port;
 const isolatedRootFlags=process.platform==='linux'&&process.getuid?.()===0?['--no-sandbox']:[];
 chrome=spawn(bin,['--headless=new',...isolatedRootFlags,'--no-first-run','--no-default-browser-check','--disable-gpu','--disable-background-networking','--disable-sync','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--user-data-dir='+profile,origin],{stdio:'ignore'});
 const deadline=Date.now()+20000;
 let port;
 while(!port&&Date.now()<deadline){try{port=(await fs.readFile(path.join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]}catch{await delay(150)}}
 assert.ok(port,'isolated Chromium did not start');
 let target;
 while(!target&&Date.now()<deadline){try{const t=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();target=t.find(x=>x.type==='page'&&x.url.startsWith(origin))}catch{}if(!target)await delay(150)}
 assert.ok(target,'synthetic page not available');
 ws=new WebSocket(target.webSocketDebuggerUrl);
 await new Promise((r,j)=>{const t=setTimeout(()=>j(Error('CDP connection timeout')),5000);ws.addEventListener('open',()=>{clearTimeout(t);r()},{once:true});ws.addEventListener('error',()=>{clearTimeout(t);j(Error('CDP connection failed'))},{once:true})});
 let next=0;const pending=new Map();
 ws.addEventListener('message',event=>{const v=JSON.parse(event.data);const p=pending.get(v.id);if(p){pending.delete(v.id);clearTimeout(p.timer);if(v.error)p.reject(Error(v.error.message));else p.resolve(v.result)}});
 function cdp(method,params={}){
  return new Promise((resolve,reject)=>{const id=++next;const timer=setTimeout(()=>{pending.delete(id);reject(Error(method+' timeout'))},10000);pending.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params}))})
 }
 async function evaluate(expression){const r=await cdp('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
 while(Date.now()<deadline){if(await evaluate('document.readyState==="complete" && !!document.querySelector("#upload")'))break;await delay(150)}
 assert.equal(await evaluate('!!document.querySelector("#upload")'),true);
 const source=await fs.readFile(new URL('../extension/dom-ops.js',import.meta.url),'utf8');
 await evaluate(source+'\n;true');
 const a=Buffer.from([0,1,2,255,254,17]),b=Buffer.from('Synthetic Cyrillic: проверка\n');
 // A valid 2048 × 1024 24-bit BMP exercises an ordinary image above the
 // former 2 MiB ceiling through browser selection and the HTTP receiver.
 const large=Buffer.alloc(54+2048*1024*3,165);
 large.fill(0,0,54);large.write('BM');large.writeUInt32LE(large.length,2);
 large.writeUInt32LE(54,10);large.writeUInt32LE(40,14);
 large.writeInt32LE(2048,18);large.writeInt32LE(1024,22);
 large.writeUInt16LE(1,26);large.writeUInt16LE(24,28);
 large.writeUInt32LE(large.length-54,34);
 const expected=[{name:'binary.bin',mimeType:'application/octet-stream',size:a.length,sha256:digest(a)},{name:'тест.txt',mimeType:'text/plain',size:b.length,sha256:digest(b)},{name:'large-image.bmp',mimeType:'image/bmp',size:large.length,sha256:digest(large)}];
 const files=expected.map((f,i)=>({...f,dataBase64:[a,b,large][i].toString('base64')}));
 const result=await evaluate('(async()=>{const files=await self.luchVerifyPreparedFiles('+JSON.stringify(files)+'); const origin='+JSON.stringify(origin)+'; const call=(selector,expectedOrigin=origin)=>self.luchAttachPreparedFiles({selector,files,expectedOrigin});const negative=[call("#upload","https://different.example"),call("input[type=file]"),call("#text"),call("#protected"),call("#single")];const receipt=call("#upload");const uploaded=await window.uploadPromise;return {negative,receipt,uploaded,events:window.events};})()');
 assert.deepEqual(result.negative.map(x=>x.error),['TAB_ORIGIN_CHANGED_BEFORE_ACTION','ATTACHMENT_TARGET_AMBIGUOUS','FILE_INPUT_REQUIRED','ATTACHMENT_TARGET_UNAVAILABLE','ATTACHMENT_MULTIPLE_NOT_ACCEPTED']);
 assert.equal(result.receipt.ok,true);
 assert.equal(result.receipt.data.attached,true);
 assert.equal(result.receipt.data.serverUploadVerified,false);
 assert.equal(result.receipt.data.selectionRetained,false);
 assert.deepEqual(result.receipt.data.files,expected);
 assert.deepEqual(result.uploaded,expected);
 assert.deepEqual(result.events,['input','change']);
 console.log(JSON.stringify({ok:true,syntheticOnly:true,browser:'real Chromium',files:result.uploaded,totalBytes:expected.reduce((n,f)=>n+f.size,0),events:result.events,negativeChecks:result.negative.map(x=>x.error),multipartReceiverVerified:true},null,2));
}finally{
 try{ws?.close()}catch{}
 if(chrome&&!chrome.killed){chrome.kill('SIGTERM');await Promise.race([new Promise(r=>chrome.once('exit',r)),delay(2500)]);if(chrome.exitCode===null)chrome.kill('SIGKILL')}
 await new Promise(r=>server.close(r));
 await fs.rm(profile,{recursive:true,force:true}).catch(()=>{});
}
