// Real MV3 worker, unchanged candidate permissions, isolated profile and
// synthetic localhost broker/pages only. No external npm dependency.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import {spawn} from 'node:child_process';
const tmp=await fs.mkdtemp(path.join(os.tmpdir(),'luch-effective-worker-'));
const ext=path.join(tmp,'extension'),delay=ms=>new Promise(r=>setTimeout(r,ms));
const server=http.createServer((req,res)=>{
 if(req.url.startsWith('/luch/browser/')){res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify({ok:true,paired:true,jobs:[]}));return}
 const red=req.url==='/target';res.writeHead(200,{'content-type':'text/html; charset=utf-8'});
 res.end('<!doctype html><title>'+(red?'Target red':'Other blue')+'</title><style>html,body{margin:0;min-height:100%;background:'+(red?'rgb(220,20,20)':'rgb(20,20,220)')+'}button{margin:40px;padding:20px}</style>'+(red?'<button id="trigger" aria-expanded="false"><span id="label">Open menu</span></button><textarea id="field">Old value</textarea><div id="menu" hidden>Menu</div><script>window.clicks=0;window.pointer=[];const b=document.getElementById("trigger");b.addEventListener("pointerdown",e=>{window.pointer.push({trusted:e.isTrusted,pointerType:e.pointerType});if(e.button===0&&!e.ctrlKey){b.setAttribute("aria-expanded","true");document.getElementById("menu").hidden=false;e.preventDefault()}});b.addEventListener("click",()=>window.clicks++)</script>':'<h1>Unrelated active tab</h1>'));
});
let chrome,cdp,stderr='',stage='start',report;
const pending=new Map();
const phase=name=>{stage=name;console.log('PHASE',name)};
try{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const origin='http://127.0.0.1:'+server.address().port;
 await fs.cp(new URL('../extension/',import.meta.url),ext,{recursive:true});
 const manifest=JSON.parse(await fs.readFile(path.join(ext,'manifest.json'),'utf8'));
 assert.ok(manifest.permissions.includes('debugger'));assert.ok(!manifest.host_permissions.includes('<all_urls>'));
 const bgPath=path.join(ext,'background.js'),source=await fs.readFile(bgPath,'utf8');
 assert.ok(source.includes("const BASE='https://api.lenarsalimov.ru/luch/browser'"));
 // Change only the temporary copy's broker endpoint, not permissions/code.
 await fs.writeFile(bgPath,source.replace("const BASE='https://api.lenarsalimov.ru/luch/browser'","const BASE='"+origin+"/luch/browser'"));
 chrome=spawn(process.env.LUCH_TEST_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-sync','--no-sandbox','--window-size=1000,760','--user-data-dir='+path.join(tmp,'profile'),'--remote-debugging-pipe','--enable-unsafe-extension-debugging','about:blank'],{stdio:['ignore','ignore','pipe','pipe','pipe']});
 chrome.stderr.on('data',c=>{stderr=(stderr+c.toString()).slice(-3000)});
 let serial=0,buffer='';
 chrome.stdio[4].on('data',chunk=>{
  buffer+=chunk.toString();let at;while((at=buffer.indexOf('\0'))!==-1){
   const raw=buffer.slice(0,at);buffer=buffer.slice(at+1);if(!raw)continue;
   const msg=JSON.parse(raw),p=pending.get(msg.id);if(!p)continue;
   pending.delete(msg.id);clearTimeout(p.timer);if(msg.error)p.reject(Error(msg.error.message));else p.resolve(msg.result);
  }
 });
 cdp=(method,params={},sessionId)=>new Promise((resolve,reject)=>{
  const id=++serial,timer=setTimeout(()=>{pending.delete(id);reject(Error(stage+': '+method+' timeout; '+stderr))},15000);
  pending.set(id,{resolve,reject,timer});chrome.stdio[3].write(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})})+'\0');
 });
 const evaluate=async(sessionId,fn,arg)=>{
  const r=await cdp('Runtime.evaluate',{expression:'('+fn.toString()+')('+JSON.stringify(arg??null)+')',awaitPromise:true,returnByValue:true},sessionId);
  if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;
 };
 const waitFor=async check=>{const end=Date.now()+12000;let v;while(!(v=await check())&&Date.now()<end)await delay(100);assert.ok(v,'browser condition timed out');return v};
 phase('version');const version=await cdp('Browser.getVersion');
 phase('load-extension');
 const extension=await cdp('Extensions.loadUnpacked',{path:ext});
 phase('worker');const workerInfo=await waitFor(async()=>(await cdp('Target.getTargets')).targetInfos.find(t=>t.type==='service_worker'&&t.url==='chrome-extension://'+extension.id+'/background.js'));
 const worker=(await cdp('Target.attachToTarget',{targetId:workerInfo.targetId,flatten:true})).sessionId;
 const open=async suffix=>{const {targetId}=await cdp('Target.createTarget',{url:origin+suffix});return (await cdp('Target.attachToTarget',{targetId,flatten:true})).sessionId};
 phase('pages');const targetPage=await open('/target'),otherPage=await open('/other');
 await waitFor(()=>evaluate(targetPage,()=>!!document.getElementById('trigger')));
 phase('tabs');const tabs=await evaluate(worker,()=>chrome.tabs.query({}));
 const targetTab=tabs.find(t=>t.url===origin+'/target'),otherTab=tabs.find(t=>t.url===origin+'/other');assert.ok(targetTab&&otherTab);
 const grantId='d'.repeat(24),targetId='ext:'+targetTab.id+':'+grantId;
 phase('fixture-grants');await evaluate(worker,async({tab,otherId,origin,grantId})=>{
  await chrome.storage.local.set({auth:{token:'SYNTHETIC_LOCAL_QA_ONLY'},fullMode:false});
  await chrome.storage.session.set({grants:{[tab.id]:{tabId:tab.id,grantId,origin,url:tab.url,scope:'interact',title:tab.title,preciseCursor:true}},ownedTabs:[]});
  await chrome.tabs.update(otherId,{active:true});
 },{tab:targetTab,otherId:otherTab.id,origin,grantId});
 assert.equal((await evaluate(worker,id=>chrome.tabs.get(id),targetTab.id)).active,false);
 phase('capture-baseline');const directCaptureError=await evaluate(worker,async windowId=>{try{await chrome.tabs.captureVisibleTab(windowId,{format:'jpeg'});return null}catch(e){return String(e.message)}},otherTab.windowId);
 assert.match(directCaptureError,/<all_urls>|activeTab/);
 const action=(op,args={})=>evaluate(worker,({targetId,op,args})=>performJob({targetId,op,args}),{targetId,op,args});
 phase('native-click');const clicked=await action('click',{selector:'#label'});assert.equal(clicked.ok,true,JSON.stringify(clicked));assert.equal(clicked.data.method,'native-pointer');
 assert.equal(await evaluate(targetPage,()=>document.getElementById('trigger').getAttribute('aria-expanded')),'true');
 assert.deepEqual(await evaluate(targetPage,()=>({clicks:window.clicks,pointer:window.pointer})),{clicks:1,pointer:[{trusted:true,pointerType:'mouse'}]});
 phase('field-readback');assert.equal((await action('fill',{selector:'#field',text:'Verified worker readback'})).ok,true);
 assert.equal((await action('read_text',{selector:'#field'})).data.text,'Verified worker readback');
 phase('screenshot');const screenshot=await action('screenshot');assert.equal(screenshot.ok,true,JSON.stringify(screenshot));
 assert.ok(screenshot.data.dataUrl.startsWith('data:image/jpeg;base64,'));
 phase('image-pixel');const pixel=await evaluate(otherPage,async dataUrl=>{
  const img=new Image();img.src=dataUrl;await img.decode();const canvas=document.createElement('canvas');canvas.width=img.width;canvas.height=img.height;
  const ctx=canvas.getContext('2d');ctx.drawImage(img,0,0);return {width:img.width,height:img.height,rgba:Array.from(ctx.getImageData(img.width-20,img.height-20,1,1).data)};
 },screenshot.data.dataUrl);
 assert.ok(pixel.rgba[0]>180&&pixel.rgba[1]<60&&pixel.rgba[2]<60,'Screenshot must contain red target, not blue active tab: '+JSON.stringify(pixel));
 assert.equal((await evaluate(worker,id=>chrome.tabs.get(id),otherTab.id)).active,true);
 phase('debugger-detach');assert.equal(await evaluate(worker,async tabId=>{const t={tabId};await chrome.debugger.attach(t,'1.3');await chrome.debugger.detach(t);return true},targetTab.id),true);
 report={ok:true,browser:version.product,extensionVersion:manifest.version,realMV3Worker:true,manifestPermissionsUnchanged:true,activeTabCaptureRejected:true,nativeClickOpensMenu:true,exactlyOneClick:true,fieldReadback:true,inactiveTargetScreenshot:true,otherTabRemainsActive:true,debuggerDetached:true,screenshotPixel:pixel};
}finally{
 if(chrome&&chrome.exitCode===null){try{await cdp?.('Browser.close')}catch{}await Promise.race([new Promise(r=>chrome.once('exit',r)),delay(1500)]);if(chrome.exitCode===null)chrome.kill('SIGTERM')}
 for(const p of pending.values())clearTimeout(p.timer);pending.clear();
 // On macOS an updater may inherit Chrome's diagnostic pipe. Close only
 // this test's handles; never terminate another browser/updater process.
 for(const stream of chrome?.stdio||[])stream?.destroy?.();chrome?.unref();
 server.closeAllConnections();await new Promise(r=>server.close(r));
 await fs.rm(tmp,{recursive:true,force:true});
}
console.log(JSON.stringify(report));
