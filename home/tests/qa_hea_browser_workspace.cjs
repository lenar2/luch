// Genuine Chromium rendering + actual Home API/SQLite + isolated DCR HTTP issuer.
// Run in the existing p024-browser-capability image with network=none.
const {chromium}=require('/app/node_modules/playwright-core');
const {spawn}=require('node:child_process');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const crypto=require('node:crypto');
const fixture=String.raw`
import json,threading,uuid,sys
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import server
class Issuer(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_POST(self):
        x=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        assert x["client_type"]=="public" and x["token_endpoint_auth_method"]=="none"
        out={**x,"client_id":str(uuid.uuid4()),"response_types":["code"]}
        self.send_response(201);self.send_header("Content-Type","application/json");self.end_headers();self.wfile.write(json.dumps(out).encode())
issuer=ThreadingHTTPServer(("127.0.0.1",0),Issuer)
threading.Thread(target=issuer.serve_forever,daemon=True).start()
server.studio.studio_oauth.REGISTRATION_ENDPOINT="http://127.0.0.1:"+str(issuer.server_port)+"/oauth/clients/register"
class Home(server.Handler):
    def do_GET(self):
        if self.path.startswith("/home/"):self.path=self.path[5:]
        return super().do_GET()
    def do_POST(self):
        if self.path.startswith("/home/"):self.path=self.path[5:]
        return super().do_POST()
server.initialize()
home=server.BoundedServer(("127.0.0.1",0),Home)
server.PUBLIC_ORIGIN="http://127.0.0.1:"+str(home.server_port)
print("READY "+server.PUBLIC_ORIGIN,flush=True)
home.serve_forever()
`;
const proc=spawn('python3',['-u','-c',fixture],{cwd:'/src/home/app',env:{...process.env,LUCH_HOME_DB:'/tmp/studio-browser-'+process.pid+'.sqlite'},stdio:['ignore','pipe','pipe']});
function ready(){return new Promise((resolve,reject)=>{
 let data='';const timer=setTimeout(()=>reject(Error('Home not ready')),10000);
 proc.stdout.on('data',chunk=>{data+=chunk;const m=data.match(/READY (http:\/\/127\.0\.0\.1:\d+)/);if(m){clearTimeout(timer);resolve(m[1]);}});
 proc.on('exit',code=>{clearTimeout(timer);reject(Error('Home exited '+code));});
});}
let browser;let base;const checks=[];
function ck(name,ok){assert.ok(ok,name);checks.push(name)}
(async()=>{
base=await ready();browser=await chromium.launch({headless:true});
const context=await browser.newContext({viewport:{width:390,height:844}}),page=await context.newPage();
const errors=[];page.on('pageerror',e=>errors.push(String(e)));
await page.goto(base+'/home/?lang=ru#browser');
await page.locator('#guest').waitFor({state:'visible'});
ck('RU first-load guest', (await page.locator('[data-i18n=browserGuestTitle]').textContent()).includes('Работайте'));
ck('RU guest link',(await page.locator('.browser-guest-entry a').getAttribute('href'))==='/ru/browser/');
await page.locator('.mobile-lang').click();
ck('RU to EN restores original',(await page.locator('[data-i18n=browserGuestTitle]').textContent())==='Work in a browser with LUCH');
await page.locator('.mobile-lang').click();
await page.locator('[data-create-shortcut]').click();
await page.locator('#register-username').fill('heabrowsera');
await page.locator('#register-password').fill('synthetic-browser-only-password');
await page.locator('#terms-agreement').check();
await page.locator('#register-form button[type=submit]').click();
await page.locator('#recovery-dialog').waitFor({state:'visible'});
await page.locator('#recovery-saved').check();
await page.locator('#close-recovery').click();
await page.locator('#workspace').waitFor({state:'visible'});
ck('real authenticated Home from UI',await page.locator('#user-chip').textContent()==='heabrowsera');
await page.locator('.nav-link[data-go=browser]').click();
ck('browser workspace visible',await page.locator('[data-page=browser]').isVisible());
ck('browser navigation selected',(await page.locator('.nav-link[data-go=browser]').getAttribute('aria-current'))==='page');
ck('three real mode cards',await page.locator('.browser-mode').count()===3);
ck('RU personal pilot preserves language',(await page.locator('[data-personal-cloud-entry]').getAttribute('href'))==='/home/telegram/oauth/agent/personal/?lang=ru');
ck('RU cloud state is honest',(await page.locator('.browser-mode-cloud .browser-mode-note').textContent()).includes('недоступны'));
await page.locator('#browser-core-status').waitFor({state:'visible'});
await page.waitForFunction(()=>!document.querySelector('#browser-core-status').textContent.includes('Проверяем'));
ck('account connection not falsely ready',(await page.locator('#browser-core-status').textContent()).includes('не подключён'));
await page.locator('#toast').waitFor({state:'hidden',timeout:8000});
for(const [w,h] of [[320,720],[390,844],[768,1024],[1280,800]]){
 await page.setViewportSize({width:w,height:h});
 ck('no horizontal overflow '+w,await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 ck('all cards inside viewport '+w,await page.locator('.browser-mode').evaluateAll(ns=>ns.every(n=>n.getBoundingClientRect().left>=0&&n.getBoundingClientRect().right<=innerWidth+1)));
 if(w<=760)ck('all six mobile destinations visible '+w,await page.locator('.side-nav .nav-link').evaluateAll(ns=>ns.length===6&&ns.every(n=>n.getBoundingClientRect().height>=44)));
 if(w===390||w===1280)await page.screenshot({path:'/out/ru-'+w+'.jpg',type:'jpeg',quality:76,fullPage:true});
}
await page.locator('.desktop-lang').click();
ck('browser RU to EN',await page.locator('[data-i18n=cloudTitle]').textContent()==='Personal cloud browser');
ck('EN pilot link',(await page.locator('[data-personal-cloud-entry]').getAttribute('href'))==='/home/telegram/oauth/agent/personal/?lang=en');
await page.reload();await page.locator('[data-page=browser]').waitFor({state:'visible'});
ck('browser deep link survives reload',await page.locator('[data-page=browser]').isVisible());
await page.locator('.browser-mode button[data-go=check]').click();
ck('real website check route',await page.locator('#grant-form').isVisible());
await page.locator('.nav-link[data-go=browser]').click();
await page.locator('.browser-account button').click();
ck('existing Core connection route',await page.locator('#home-core-panel').isVisible());
await page.locator('.nav-link[data-go=browser]').click();
await page.locator('#logout').click();
await page.locator('#guest').waitFor({state:'visible'});
ck('browser page inaccessible after sign out',!await page.locator('[data-page=browser]').isVisible());
ck('no page errors',errors.length===0);
console.log(JSON.stringify({ok:true,count:checks.length,checks,errors}));
})().catch(e=>{console.error(e);process.exitCode=1;console.log(JSON.stringify({ok:false,checks}));}).finally(async()=>{if(browser)await browser.close();proc.kill()});
