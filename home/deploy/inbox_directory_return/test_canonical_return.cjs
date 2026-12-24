const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const https=require('node:https'),os=require('node:os'),cp=require('node:child_process');
const base='https://luchone.com',root='/work/served',key='luch.home.integration-return.v1';
(async()=>{
 const tlsdir=fs.mkdtempSync(path.join(os.tmpdir(),'home-fixture-')),keyFile=path.join(tlsdir,'fixture-key.pem'),certFile=path.join(tlsdir,'fixture.pem');
 cp.execFileSync('openssl',['req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=luchone.com','-keyout',keyFile,'-out',certFile],{stdio:'ignore'});
 let serve;
 const server=https.createServer({key:fs.readFileSync(keyFile),cert:fs.readFileSync(certFile)},async(req,res)=>{
  if(!serve){res.writeHead(404);res.end();return}
  try{
   let data='';for await(const chunk of req)data+=chunk;
   await serve({request:()=>({url:()=>base+req.url,method:()=>req.method,postDataJSON:()=>JSON.parse(data),headers:()=>req.headers}),fulfill:async resp=>{
    res.writeHead(resp.status||200,{'Content-Type':resp.contentType||'text/plain','Cache-Control':'no-store',...(resp.headers||{})});
    res.end(resp.path?fs.readFileSync(resp.path):resp.body||'');
   }});
  }catch(err){console.error(err);if(!res.headersSent)res.writeHead(500);res.end();}
 });
 await new Promise((ok,fail)=>{server.on('error',fail);server.listen(443,'127.0.0.1',ok)});
 const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome-stable',args:['--no-sandbox','--disable-dev-shm-usage','--no-proxy-server','--host-resolver-rules=MAP luchone.com 127.0.0.1']});
 let count=0;
 try{
 for(const [name,lang,width] of [['approve ru','ru',390],['approve en','en',1180],['deny','ru',390],['switch-session','ru',390],['stale','en',1180],['generic','en',1180],['storage-blocked','en',390],['no-marker','ru',390]]){
  const context=await browser.newContext({viewport:{width,height:830},ignoreHTTPSErrors:true,locale:lang==='ru'?'ru-RU':'en-US'});
  if(name==='storage-blocked')await context.addInitScript(()=>{Object.defineProperty(window,'sessionStorage',{get(){throw Error('Storage unavailable')}})});
  const page=await context.newPage();const errs=[],writes=[],catalog=[];
  page.setDefaultTimeout(6000);page.on('pageerror',e=>errs.push(e.message));
  let returned=false, token='csrf-private-000-test-only', username='test-home-user',ready=false;
  serve=async route=>{
   const q=route.request(),u=new URL(q.url()),p=u.pathname;
   const json=(body,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(body)});
   if(u.origin!==base)return route.fulfill({status:404,body:''});
   if(p==='/home/api/state')return json({ok:true,authenticated:true,username,csrf:token,grant:null,checks:[],events:[]});
   if(p==='/home/api/integrations'){
    catalog.push(ready);
    return json({ok:true,inbox_state:ready?'ready':'unlinked',services:ready?[{id:'instagram',name:'Instagram',category:'social',origin:'https://example.test',path:'/oauth',status:'unconfigured',can_connect:false,description:{ru:'Тест',en:'Test'}}]:[]});
   }
   if(p==='/home/api/core/link'){
    assert.equal(q.method(),'POST');
    assert.deepEqual(q.postDataJSON(),{});
    assert.equal(q.headers()['x-luch-csrf'],token);
    writes.push(p);return json({ok:true,authorization_url:base+'/browser-bridge-v1/oauth/consent?authorization_id=fixture'});
   }
   if(p==='/browser-bridge-v1/oauth/consent'){
    return route.fulfill({contentType:'text/html',body:'<a id=finish href="/home/api/core/callback?state=fixture&code=fixture">Continue</a>'});
   }
   if(p==='/home/api/core/callback'){
    returned=true; ready=name!=='deny';
    if(name==='switch-session')token='other-session-csrf-test';
    return route.fulfill({status:303,headers:{location:'/home/?core='+(ready?'linked':'not-connected')+'#assistants'}});
   }
   if(p.startsWith('/home/api/'))return json({ok:false,error:'fixture service unavailable'},503);
   const n=p==='/home/'?'index.html':p.split('/').pop();
   if(!/^[a-z0-9.-]+$/.test(n)||!fs.existsSync(path.join(root,n)))return route.fulfill({status:404,body:''});
   return route.fulfill({path:path.join(root,n),contentType:n.endsWith('.js')?'application/javascript':n.endsWith('.html')?'text/html':n.endsWith('.css')?'text/css':'image/svg+xml'});
  };
  let restore=name.startsWith('approve')||name==='deny';
  try {
   if(name==='no-marker'){
    await page.goto(base+'/home/?core=linked&lang='+lang+'#assistants');
   } else {
    await page.goto(base+'/home/?legacy=1&lang='+lang+'#permissions');
    await page.waitForSelector('body.signed-in');
    if(name==='generic'){
      await page.locator('[data-page=assistants]').evaluate(el=>{el.hidden=false});
      await page.locator('#home-core-link').evaluate(el=>{el.disabled=false;el.hidden=false;el.click()});
    }else{
      await page.locator('.integrations-hub button').first().click();
      await page.locator('.integration-core-connect:visible').click();
    }
    await page.waitForURL('**/browser-bridge-v1/oauth/consent?*');
    if(name!=='storage-blocked'){
      const m=await page.evaluate(key=>sessionStorage.getItem(key),key);
      if(name==='generic')assert.equal(m,null);else{
        assert(m&&!m.includes(token)&&!m.includes(username),name+' stored a credential');
        assert.match(JSON.parse(m).session,/^[a-f0-9]{64}$/);
      }
      if(name==='stale')await page.evaluate(key=>{let v=JSON.parse(sessionStorage.getItem(key));v.expires=1;sessionStorage.setItem(key,JSON.stringify(v))},key);
    }
    await page.locator('#finish').click();
    await page.waitForURL(url=>url.pathname==='/home/');
    assert(returned);
   }
   await page.waitForSelector('body.signed-in');
   if(restore){
    await page.locator('dialog[open] .integrations-header').waitFor();
    await page.waitForFunction(()=>location.hash==='#permissions'&&document.querySelector('.integration-row'));
    assert.equal(await page.locator('html').getAttribute('lang'),lang);
    assert.equal(catalog.length,2);
    assert.equal(catalog[1],name!=='deny');
    if(name==='deny')assert(await page.locator('.integration-core-connect').isVisible());
    else assert((await page.locator('.integration-row').allTextContents()).some(x=>x.includes('Instagram')));
    assert.equal(await page.evaluate(key=>sessionStorage.getItem(key),key),null);
    await page.goto(base+'/home/?core=linked#assistants');
    await page.waitForSelector('body.signed-in');
    assert.equal(await page.locator('dialog[open]').count(),0);
   }else{
    await page.waitForTimeout(120);
    assert.equal(await page.locator('dialog[open]').count(),0,name);
    assert.equal(new URL(page.url()).hash,'#assistants',name);
   }
   assert.equal(writes.length,name==='no-marker'?0:1);
   assert.deepEqual(errs,[]);
   console.log('PASS',name);count++;
  }catch(e){console.error(name,'url',page.url(),'catalog',JSON.stringify(catalog),'errors',JSON.stringify(errs));throw e}
  finally {await context.close();}
 }
 }finally{await browser.close();await new Promise(ok=>server.close(ok));fs.rmSync(tlsdir,{recursive:true,force:true});}
 console.log(count+' Chromium scenarios passed');
})().catch(e=>{console.error(e);process.exitCode=1});
