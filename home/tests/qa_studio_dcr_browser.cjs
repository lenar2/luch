// Genuine Firefox rendering + actual Home API/SQLite + isolated DCR HTTP issuer.
// Run in the existing p024-browser-capability image with network=none.
const {firefox}=require('/app/node_modules/playwright-core');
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
let browser;
const checks=[];
function ck(label,value){assert.ok(value,label);checks.push(label);}
async function signup(page,name){
 await page.goto(base+'/home/studio?lang=ru');
 await page.locator('#guest').waitFor({state:'visible'});
 const result=await page.evaluate(async username=>{
  const r=await fetch('/home/api/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username,password:'synthetic-browser-only-password',accepted_terms:true})});
  return {status:r.status,...await r.json()};
 },name);
 assert.equal(result.status,200);
 await page.reload();await page.locator('#workspace').waitFor({state:'visible'});
 return result.csrf;
}
let base;
(async()=>{
 base=await ready();
 browser=await firefox.launch({headless:true});
 const a=await browser.newContext({viewport:{width:1280,height:800}}),page=await a.newPage();
 await signup(page,'studiobrowsera');
 ck('actual authenticated Studio visible',await page.locator('#workspace').isVisible());
 await page.locator('#name').fill('Browser private app');
 await page.locator('#redirect').fill('https://app.example.com/callback?studio=1');
 await page.locator('#description').fill('Private developer browser test');
 await page.locator('#save').click();
 await page.locator('#preview').waitFor({state:'visible'});
 ck('saved app name rendered',await page.locator('#preview-name').textContent()==='Browser private app');
 ck('OAuth registration button enabled',await page.locator('#oauth-register').isEnabled());
 await page.locator('#oauth-register').click();
 await page.locator('#oauth-client-row').waitFor({state:'visible'});
 const client=await page.locator('#oauth-client-id').textContent();
 ck('actual DCR response rendered in Russian',/^[0-9a-f-]{36}$/.test(client)&&/Клиент зарегистрирован/.test(await page.locator('#oauth-status').textContent()));
 ck('no resource grant claim',/доступ к Core ещё не проверены/.test(await page.locator('#oauth-status').textContent()));
 const href=await page.locator('#oauth-config').getAttribute('href');
 const config=await page.evaluate(async path=>{const r=await fetch(path);return {status:r.status,...await r.json()};},href);
 ck('download endpoint returns registered client and exact callback',config.status===200&&config.client_id===client&&config.redirect_uri==='https://app.example.com/callback?studio=1'&&config.core_grant_verified===false);
 const manifestHref=await page.locator('#sdk-config').getAttribute('href');
 const manifest=await page.evaluate(async path=>await (await fetch(path)).json(),manifestHref);
 ck('two downloaded configurations bind the same app',config.app_id===manifest.app_id&&config.redirect_uri===manifest.redirect_uri);
 ck('real visible registered-client SDK launch command',await page.locator('code').last().isVisible()&&(await page.locator('code').last().textContent()).includes('--oauth-config studio-oauth-client.json'));
 ck('Russian instruction distinguishes login from resource consent',/вход OAuth не дают доступа/.test(await page.locator('[data-t="quickHelp"]').textContent()));
 ck('no duplicate registration button',await page.locator('#oauth-register').isDisabled());
 await page.screenshot({path:'/out/desktop.png',fullPage:true});
 await page.setViewportSize({width:390,height:844});
 ck('mobile page has no horizontal overflow',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 await page.screenshot({path:'/out/mobile.png',fullPage:true});
 await page.reload();await page.locator('#workspace').waitFor({state:'visible'});
 await page.locator('#apps button').first().click();
 await page.locator('#oauth-client-row').waitFor({state:'visible'});
 ck('reload recovers exact client',await page.locator('#oauth-client-id').textContent()===client);
 const b=await browser.newContext(),other=await b.newPage();
 await signup(other,'studiobrowserb');
 ck('other account has empty private listing',await other.locator('#empty').isVisible()&&await other.locator('#apps button').count()===0);
 ck('other account cannot fetch first account client',await other.evaluate(async path=>(await fetch(path)).status,href)===404);
 await a.close();await b.close();
 const screenshots=['desktop.png','mobile.png'].map(file=>({file,sha256:crypto.createHash('sha256').update(fs.readFileSync('/out/'+file)).digest('hex')}));
 console.log(JSON.stringify({passed:checks.length,checks,screenshots,mode:'real isolated Firefox+Home HTTP+SQLite+DCR fixture; no live client or Core grant'}));
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();proc.kill();});
