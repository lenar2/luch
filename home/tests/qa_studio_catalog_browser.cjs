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
 base=await ready();browser=await firefox.launch({headless:true});
 const a=await browser.newContext(),page=await a.newPage(),b=await browser.newContext(),other=await b.newPage(),g=await browser.newContext(),guest=await g.newPage();
 const ac=await signup(page,'catalogownera'),bc=await signup(other,'catalogownerb');
 async function request(p,route,body,csrf){
   return p.evaluate(async ({route,body,csrf})=>{
     const r=await fetch('/home/api/'+route,body===null?{}:{method:'POST',headers:{'Content-Type':'application/json','X-LUCH-CSRF':csrf||''},body:JSON.stringify(body)});
     return {status:r.status,...await r.json()};
   },{route,body,csrf});
 }
 const catalog=()=>request(guest,'catalog',null);
 await guest.goto(base+'/home/catalog?lang=ru');
 ck('guest Russian empty catalog',await guest.locator('h1').textContent()==='Каталог приложений'&&(await catalog()).apps.length===0);
 await page.locator('#name').fill('App <script>bad</script>');
 await page.locator('#redirect').fill('https://app.example.com/callback');
 await page.locator('#description').fill('Read your files <img src=x>');
 await page.locator('#save').click();await page.locator('#preview').waitFor({state:'visible'});
 const app=() => request(page,'studio',null).then(x=>x.apps[0]);
 let x=await app();const id=x.id,website='https://app.example.com/start';
 const payload=()=>({id,draft_revision:x.draft_revision,website,public_consent:true});
 ck('private by default',x.listing===null&&(await catalog()).apps.length===0);
 ck('unregistered cannot publish',(await request(page,'studio/publish',payload(),ac)).status===409);
 await page.locator('#oauth-register').click();await page.locator('#oauth-client-row').waitFor({state:'visible'});
 x=await app();
 ck('registration alone does not publish',x.listing===null&&(await catalog()).apps.length===0);
 ck('cross-owner publish denied',(await request(other,'studio/publish',payload(),bc)).status===404);
 ck('missing CSRF denied',(await request(page,'studio/publish',payload())).status===403);
 ck('explicit public intent required',(await request(page,'studio/publish',{...payload(),public_consent:false},ac)).status===400);
 ck('stale revision denied',(await request(page,'studio/publish',{...payload(),draft_revision:'f'.repeat(64)},ac)).status===409);
 ck('private callback not a public website',(await request(page,'studio/publish',{...payload(),website:x.redirect_uri},ac)).status===400);
 for(const alias of ['https://APP.example.com/callback','https://app.example.com:443/callback','https://app.example.com/other/../callback','https://app.example.com/other/%2E%2e/callback','https://app.example.com/./callback']){
  ck('callback alias denied '+alias,(await request(page,'studio/publish',{...payload(),website:alias},ac)).status===400&&(await catalog()).apps.length===0);
 }
 ck('query-bearing URL denied',(await request(page,'studio/publish',{...payload(),website:website+'?token=example'},ac)).status===400);
 ck('publish button waits for consent',await page.locator('#publish').isDisabled());
 await page.locator('#publication-website').fill(website);await page.locator('#publication-consent').check();
 await page.locator('#publish').click();
 await page.waitForFunction(()=>document.querySelector('#publication-state').textContent==='Карточка опубликована.');
 const entries=(await catalog()).apps;ck('actual persisted guest listing',entries.length===1&&entries[0].website===website);
 ck('public response excludes private data',Object.keys(entries[0]).sort().join(',')==='description,name,published,website');
 await guest.reload();
 ck('escaped text rendered and no injected tags',await guest.locator('section h2').textContent()===x.name&&await guest.locator('section script,section img').count()===0);
 ck('clickable external link points to chosen site',await guest.locator('section a').getAttribute('href')===website);
 ck('catalog not claiming verified integration',(await guest.locator('main .note').first().textContent()).includes('не подтверждает'));
 ck('cross-owner unpublish denied',(await request(other,'studio/unpublish',{id},bc)).status===404);
 ck('cross-owner private config stays denied',(await request(other,'studio/oauth-config/'+id,null)).status===404);
 await page.reload();await page.locator('#workspace').waitFor({state:'visible'});await page.locator('#apps button').first().click();await page.locator('#unpublish').waitFor({state:'visible'});
 await page.locator('#unpublish').click();await page.waitForFunction(()=>document.querySelector('#publication-state').textContent==='Карточка не опубликована.');
 ck('actual unpublish hides guest entry',(await catalog()).apps.length===0);
 x=await app();ck('idempotent publish exact readback',(await request(page,'studio/publish',payload(),ac)).status===200);
 ck('republish not duplicate',(await request(page,'studio/publish',payload(),ac)).status===200&&(await catalog()).apps.length===1);
 await page.locator('#description').fill('Updated text');await page.locator('#save').click();await page.waitForFunction(()=>document.querySelector('#preview-description').textContent==='Updated text');
 ck('edit removes public listing',(await catalog()).apps.length===0);
 x=await app();ck('publish new revision',(await request(page,'studio/publish',payload(),ac)).status===200&&(await catalog()).apps[0].description==='Updated text');
 ck('owner delete cascades listing',(await request(page,'delete-account',{username:'catalogownera'},ac)).status===200&&(await catalog()).apps.length===0);
 await a.close();await b.close();await g.close();
 console.log(JSON.stringify({passed:checks.length,checks,mode:'isolated Firefox+actual Home HTTP/SQLite and local issuer fixture; not production consent or Core verification'}));
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();proc.kill();});
