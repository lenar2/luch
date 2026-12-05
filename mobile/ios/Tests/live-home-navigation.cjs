const {webkit}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs');
const scripts=JSON.parse(fs.readFileSync('/work/actions.json','utf8')),origin='https://luch.lenarsalimov.ru',root=origin+'/home/';
(async()=>{let b=await webkit.launch({headless:true});let passed=0;
try{for(const cfg of [{w:390,h:844,lang:'ru',signed:true},{w:768,h:1024,lang:'en',signed:true},{w:390,h:844,lang:'en',signed:false}]){
 const c=await b.newContext({viewport:{width:cfg.w,height:cfg.h},hasTouch:true,isMobile:true});
 const p=await c.newPage();let writes=[],errors=[],docLoads=0; p.on('pageerror',e=>errors.push(String(e)));
 await p.route('**/*',async r=>{
 const q=r.request(),u=new URL(q.url());if(q.method()!=='GET'){writes.push(q.method()+' '+u.pathname);return r.fulfill({status:403,body:'{}'})}
 if(u.origin!==origin)return r.abort(); if(u.pathname.startsWith('/home/api/')){
 const key=u.pathname.slice(10);let data={};
 if(key==='state')data=cfg.signed?{authenticated:true,username:'synthetic-nav-only',csrf:'fixture',grant:null,checks:[],activity:[]}:{authenticated:false};
 else if(key==='core')data={configured:true,linked:false,session_ready:false,jobs:[],catalog:{tools:[]}};
 else if(key==='agent')data={configured:false,authorized:false,jobs:[]};
 return r.fulfill({json:data});}
 const f=u.pathname==='/home/'?'index.html':u.pathname.split('/').pop(); if(!['index.html','app.js','app.css','core-settings-panel.js','core-settings-panel.css','direct-browser.js','direct-browser.css','mark.svg'].includes(f))return r.abort();
 if(f==='index.html')docLoads++;return r.fulfill({path:'/work/'+f,contentType:f.endsWith('.js')?'application/javascript':f.endsWith('.css')?'text/css':f.endsWith('.svg')?'image/svg+xml':'text/html'});});
 await p.goto(root+'?lang='+cfg.lang);await p.waitForFunction(s=>document.getElementById(s).hidden===false,cfg.signed?'workspace':'guest');
 await p.evaluate(()=>window.__nativeNavTest='same-document');
 if(cfg.signed){
 await p.waitForSelector('[data-page=overview]',{state:'visible'});
 assert.equal(await p.evaluate(s=>eval(s),scripts['browser-section']),'ready');
 assert.equal(new URL(p.url()).hash,'#browser');assert.equal(await p.locator('#db-open').isVisible(),true);assert.equal(await p.locator('#db-status').innerText(),cfg.lang==='ru'?'Готов к подключению':'Ready to connect');
 assert.equal(await p.evaluate(s=>eval(s),scripts['conversation-section']),'ready');
 assert.equal(new URL(p.url()).hash,'#assistants');assert.equal(await p.locator('#account-chat-panel').isVisible(),true);
 assert.equal(await p.evaluate(s=>eval(s),scripts['browser-section']),'ready');assert.equal(await p.evaluate(()=>window.__nativeNavTest),'same-document');assert.equal(docLoads,1);
 }else{assert.equal(await p.evaluate(s=>eval(s),scripts['browser-section']),'signin');assert.equal(await p.locator('#login-pane').isVisible(),true);assert.equal(await p.locator('#db-panel').isVisible(),false);}
 assert.deepEqual(writes,[]);assert.deepEqual(errors,[]);console.log('PASS '+JSON.stringify(cfg)+' exact live assets, no writes, one document');passed++;await c.close();}
 console.log(passed+'/'+passed+' new WebKit live-asset navigation scenarios');
}finally{await b.close()}})().catch(e=>{console.error(e);process.exit(1)});
