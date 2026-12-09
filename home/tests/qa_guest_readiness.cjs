const fs = require('node:fs');
const http = require('node:http');
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const [beforeRoot, afterRoot, evidence] = process.argv.slice(2);
if (!beforeRoot || !afterRoot || !evidence) throw new Error('Provide baseline directory, staged directory and receipt filename.');
const sources = { '/': 'index.html', '/ru/': 'ru/index.html', '/assets/guest-task-focus-1.js': 'assets/guest-task-focus-1.js' };
const read = root => Object.fromEntries(Object.entries(sources).map(([route, name])=>[route, fs.readFileSync(path.join(root,name),'utf8')]));
const files = read(beforeRoot), after = read(afterRoot);
let candidate;
const server=http.createServer((req,res)=>{
 const pathname=new URL(req.url,'http://127.0.0.1').pathname;
 const source=(candidate?after:files)[pathname];
 if(req.method!=='GET'||!source)return res.writeHead(404).end();
 res.writeHead(200,{'Content-Type':pathname.endsWith('.js')?'application/javascript':'text/html'}).end(source);
});
(async()=>{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const origin=`http://127.0.0.1:${server.address().port}`;
 const browser=await chromium.launch({executablePath:'/usr/bin/chromium',args:['--no-sandbox']});
 const samples=[];
 try {
  for(const viewport of [{width:320,height:844},{width:1280,height:900}])for(const route of ['/','/ru/'])for(const fixed of [false,true]){
   candidate=fixed;
   const context=await browser.newContext({viewport});
   const page=await context.newPage();
   let release;
   const gated=new Promise(resolve=>{release=resolve;});
   let submit=0,navigations=0;
   page.on('framenavigated',frame=>{if(frame===page.mainFrame())navigations++;});
   await context.route('**/*',async request=>{
    const resource=new URL(request.request().url());
    if(resource.origin!==origin)return request.abort();
    if(resource.pathname.endsWith('/submit') && request.request().method()==='POST') {
     submit++;
     return request.fulfill({status:200,json:{state:'COMPLETED',answer:'Recovered checklist result',question:'Keep this real draft while the browser is starting.'}});
    }
    if(request.request().method()!=='GET')return request.abort();
    if(resource.pathname.endsWith('/guest-task-focus-1.js'))await gated;
    await request.continue().catch(()=>{});
   });
   await page.goto(origin+route,{waitUntil:'commit'});
   const input=page.locator('#guest-text'), button=page.locator('#guest-send');
   await input.fill('Keep this real draft while the browser is starting.');
   const initialGet=navigations, disabled=await button.isDisabled();
   assert.equal(disabled,fixed);
   // Physical click also exercises the browser's default form behavior before the handler binds.
   const point=await button.boundingBox();
   await page.mouse.click(point.x+point.width/2,point.y+point.height/2);
   if(!fixed)await page.waitForFunction(()=>document.querySelector('#guest-text')?.value==='');
   release();
   await page.locator('#guest-question').waitFor({state:'attached'});
   const draftPreserved=(await input.inputValue())==='Keep this real draft while the browser is starting.';
   assert.equal(draftPreserved,fixed);
   assert.equal(submit,0);
   assert.equal(await button.isDisabled(),false);
   if(fixed) {
    await button.click();
    await page.locator('#guest-answer').getByText('Recovered checklist result').waitFor();
    assert.equal(submit,1);
   }
   samples.push({route,width:viewport.width,candidate:fixed,disabledBeforeReady:disabled,draftPreserved,documentNavigations:navigations-initialGet,fixtureSubmissions:submit});
   await context.close();
  }
  fs.writeFileSync(evidence,JSON.stringify(samples,null,2)+'\n');
  console.log(samples);
 } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>server.close());
