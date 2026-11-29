// Real Chromium regressions for live fields, visible controls and native
// pointer selection. Uses an isolated context and synthetic localhost only.
// Run where Playwright and its Chromium binary are installed.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import http from 'node:http';
import {createRequire} from 'node:module';
const {chromium}=createRequire(import.meta.url)('playwright');
const source=await fs.readFile(new URL('../extension/dom-ops.js',import.meta.url),'utf8');
const currentValue=('Действующее значение, не исходный текст.\n').repeat(20);
const fixture='<!doctype html><meta charset="utf-8"><style>body{margin:24px}button{padding:16px}textarea{width:500px;height:90px}.covered{position:relative;width:150px;height:55px}.covered button,.cover{position:absolute;inset:0}.cover{background:white;z-index:2}</style>'+
 '<aside hidden>'+Array.from({length:240},(_,i)=>'<button class="probe" id="hidden-'+i+'">Hidden '+i+'</button>').join('')+'</aside>'+
 '<main><textarea id="settings">Stale initial content</textarea><input id="standalone" value="Original"><select id="choice"><option value="a">First</option><option value="b" selected>Second</option></select>'+
 '<input id="password" type="password" value="do-not-read-password"><input id="hidden-token" type="hidden" value="do-not-read-hidden"><input id="otp" autocomplete="one-time-code" value="do-not-read-otp">'+
 '<form id="owned"><input name="owned" id="owned-input" value="Owned value"></form><input form="owned" id="external-owned" value="External owned value">'+
 '<button class="probe" id="trigger" aria-expanded="false"><span id="trigger-label">Open menu</span></button><section id="menu" hidden>Menu opened</section>'+
 '<button id="disabled" disabled>Disabled</button><div class="covered"><button id="covered">Covered</button><div class="cover"></div></div></main>'+
 '<script>const trigger=document.getElementById("trigger");window.pointerEvents=[];window.clicks=0;trigger.addEventListener("pointerdown",event=>{window.pointerEvents.push({trusted:event.isTrusted,button:event.button,pointerType:event.pointerType});if(event.button===0&&!event.ctrlKey){trigger.setAttribute("aria-expanded","true");document.getElementById("menu").hidden=false;event.preventDefault()}});trigger.addEventListener("click",()=>window.clicks++);</script>';
const server=http.createServer((_req,res)=>{res.writeHead(200,{'content-type':'text/html; charset=utf-8'});res.end(fixture)});
let browser;
try{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const origin='http://127.0.0.1:'+server.address().port;
 browser=await chromium.launch({headless:true,executablePath:process.env.LUCH_TEST_CHROME||chromium.executablePath()});
 const page=await browser.newPage({viewport:{width:1100,height:850}});
 await page.goto(origin);
 await page.addScriptTag({content:source});
 const run=(op,args={})=>page.evaluate(({op,args,origin})=>self.luchDomExecutor({op,args,expectedOrigin:origin}),{op,args,origin});
 await page.locator('#settings').fill(currentValue);
 assert.equal(await page.locator('#settings').textContent(),'Stale initial content');
 assert.equal((await run('read_text',{selector:'#settings'})).data.text,currentValue);
 assert.equal((await run('query_elements',{selector:'#settings'})).data[0].text,currentValue.replace(/\s+/g,' ').trim().slice(0,280));
 assert.equal((await run('fill',{selector:'#standalone',text:'Updated field'})).ok,true);
 assert.equal((await run('read_text',{selector:'#standalone'})).data.text,'Updated field');
 assert.equal((await run('read_text',{selector:'#choice'})).data.text,'Second');
 assert.equal((await run('read_text',{selector:'#password'})).error,'SENSITIVE_ELEMENT_DENIED');
 assert.equal((await run('read_text',{selector:'#hidden-token'})).data.text,'');
 const forms=(await run('get_forms')).data;
 const unowned=forms.find(f=>f.unowned);
 assert.ok(unowned.fields.some(f=>f.id==='settings'&&f.value===currentValue));
 assert.ok(unowned.fields.some(f=>f.id==='standalone'&&f.value==='Updated field'));
 assert.ok(!unowned.fields.some(f=>f.id==='external-owned'));
 assert.ok(forms.find(f=>f.id==='owned').fields.some(f=>f.id==='external-owned'));
 assert.ok(!JSON.stringify(forms).includes('do-not-read'));
 const controls=(await run('query_elements',{selector:'.probe'})).data;
 assert.equal(controls.length,80);
 assert.equal(controls[0].id,'trigger');
 assert.equal(controls[0].visible,true);
 assert.ok(controls.some(e=>e.id==='hidden-0'&&e.visible===false));
 assert.ok((await run('accessibility_snapshot')).data.some(e=>e.id==='trigger'));
 // Demonstrate the original failure and then use the resolver with real
 // native browser input: only pointerdown opens this Radix-style trigger.
 await page.evaluate(()=>document.getElementById('trigger').click());
 assert.equal(await page.locator('#trigger').getAttribute('aria-expanded'),'false');
 await page.evaluate(()=>{window.clicks=0});
 const resolved=await run('resolve_pointer_target',{selector:'#trigger-label'});
 assert.equal(resolved.ok,true);
 const client=await page.context().newCDPSession(page);
 const {x,y}=resolved.data;
 await client.send('Input.dispatchMouseEvent',{type:'mouseMoved',x,y});
 await client.send('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',buttons:1,clickCount:1});
 await client.send('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',buttons:0,clickCount:1});
 assert.equal(await page.locator('#trigger').getAttribute('aria-expanded'),'true');
 assert.deepEqual(await page.evaluate(()=>({events:window.pointerEvents,clicks:window.clicks})),{events:[{trusted:true,button:0,pointerType:'mouse'}],clicks:1});
 assert.equal((await run('resolve_pointer_target',{selector:'#disabled'})).error,'ELEMENT_DISABLED');
 assert.equal((await run('resolve_pointer_target',{selector:'#covered'})).error,'ELEMENT_COVERED');
 assert.equal((await run('resolve_pointer_target',{selector:'#hidden-0'})).error,'ELEMENT_NOT_VISIBLE');
 assert.equal((await run('resolve_pointer_target',{selector:'#password'})).error,'SENSITIVE_ELEMENT_DENIED');
 assert.equal((await page.evaluate(()=>self.luchDomExecutor({op:'resolve_pointer_target',args:{selector:'#trigger'},expectedOrigin:'https://different.example'}))).error,'TAB_ORIGIN_CHANGED_BEFORE_ACTION');
 console.log(JSON.stringify({ok:true,browser:'real Chromium',currentFieldReadback:true,standaloneFormControls:true,hiddenControlsDoNotDisplaceVisibleControls:true,nativePointerOpensMenu:true,exactlyOneClick:true,protectedValuesOmitted:true,targetFailures:['disabled','covered','hidden','protected','wrong-origin']}));
}finally{
 await browser?.close();
 await new Promise(resolve=>server.close(resolve));
}
