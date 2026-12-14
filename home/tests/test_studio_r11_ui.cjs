// Actual Studio script executed in Node with test-only DOM/fetch/sessionStorage fixtures.
// This is not a browser, Home auth, OAuth or Core integration test.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const crypto=require('node:crypto').webcrypto;
const source=fs.readFileSync(path.join(__dirname,'../frontend/studio.js'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../frontend/studio.html'),'utf8');
const storage=new Map(),sandboxRuns=new Map(),apps=[],calls=[],checks=[];
let lostPost=false,lostGet=false,loseBefore=false,invalid=false,account='a',sandboxEnabled=false,lostSandboxPost=false;
let loseReadAfterSandboxReplay=false,lostOAuthReply=false,exactSandboxRead=true;
function check(label,condition){assert.ok(condition,label);checks.push(label);}
function element(){return {value:'',textContent:'',hidden:false,disabled:false,dataset:{},children:[],handlers:{},focus(){},replaceChildren(){this.children=[];},append(x){this.children.push(x);},addEventListener(k,f){this.handlers[k]=f;}};}
function setup(){
 const nodes=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>[m[1],element()]));
 const translations=[...html.matchAll(/data-t="([^"]+)"[^>]*>([^<]*)/g)].map(m=>({...element(),dataset:{t:m[1]},textContent:m[2]}));
 nodes.scope.value='files_read';
 const response=(status,data)=>({ok:status<300,status,json:async()=>structuredClone(data)});
 const fetch=async(url,opts)=>{
  const route=url.replace('/home/api/',''),method=opts.method||'GET';calls.push({route,method,account,body:opts.body?JSON.parse(opts.body):null});
  if(route==='state')return response(200,{ok:true,authenticated:true,csrf:'test'});
  if(route==='studio'||route.startsWith('studio?')){
   if(lostGet){lostGet=false;throw new Error('injected readback failure');}
   const owned=apps.filter(x=>x.owner===account);
   const view={ok:true,account_key:account,isolated_sandbox_available:sandboxEnabled,apps:owned.map(x=>({...x,configuration_digest:x.configuration_digest||'a'.repeat(64)}))};
   if(exactSandboxRead&&route.startsWith('studio?')){
    const query=new URLSearchParams(route.slice('studio?'.length));
    const run=sandboxRuns.get(query.get('job_id'));
    const app=owned.find(x=>x.id===query.get('app_id'));
    view.requested_sandbox_job=app&&run?.appId===app.id?run.job:null;
   }
   return response(200,view);
  }
  const body=JSON.parse(opts.body);
  if(route==='studio/oauth/register'){
   const app=apps.find(x=>x.id===body.id&&x.owner===account);
   if(!app||body.draft_revision!==app.draft_revision)return response(409,{ok:false,error:'draft_changed'});
   app.oauth_registration={status:'registered',configuration_current:true,client_id:'test-client-id'};
   if(lostOAuthReply){lostOAuthReply=false;throw new Error('injected reply loss');}
   return response(201,{ok:true,registration:app.oauth_registration});
  }
  if(route==='studio/sandbox/start'){
   const app=apps.find(x=>x.id===body.id&&x.owner===account);
   if(!app||body.synthetic_consent!==true)return response(400,{ok:false});
   if(body.configuration_digest!==(app.configuration_digest||'a'.repeat(64)))return response(409,{ok:false,error:'configuration_changed'});
   const prior=sandboxRuns.get(body.intent_key);
   if(prior){
    if(loseReadAfterSandboxReplay){loseReadAfterSandboxReplay=false;lostGet=true;}
    return response(200,{ok:true,...prior.job});
   }
   app.sandbox_job={job_id:body.intent_key,status:'queued',configuration_current:true};
   sandboxRuns.set(body.intent_key,{appId:app.id,job:app.sandbox_job});
   if(lostSandboxPost){lostSandboxPost=false;throw new Error('injected launch response loss');}
   return response(202,{ok:true,...app.sandbox_job});
  }
  if(route==='studio/configure'){
   if(invalid){invalid=false;return response(400,{ok:false,error:'invalid_redirect'});}
   const a=apps.find(x=>x.id===body.id&&x.owner===account);if(!a)return response(404,{ok:false});Object.assign(a,body);return response(200,{ok:true,id:a.id});
  }
  if(route==='studio/register'){
   if(loseBefore){loseBefore=false;throw new Error('injected before commit');}
   if(invalid){invalid=false;return response(400,{ok:false,error:'invalid_redirect'});}
   let a=apps.find(x=>x.intent_key===body.intent_key&&x.owner===account);
   if(!a){a={...body,id:String(apps.length+1),owner:account};apps.push(a);}
   if(lostPost){lostPost=false;throw new Error('injected response loss after commit');}
   return response(201,{ok:true,id:a.id});
  }
  throw Error('unexpected route '+route);
 };
 const sessionStorage={getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)};
 const location=new URL('https://studio-fixture.invalid/home/studio');
 const history={replaceState(_,__,next){location.href=new URL(next,location.href).href;}};
 const ctx=vm.createContext({document:{getElementById:id=>nodes[id],querySelectorAll:()=>translations,createElement:()=>element(),documentElement:{}},location,history,URL,URLSearchParams,crypto,Uint8Array,fetch,sessionStorage,console});
 vm.runInContext(source,ctx);return nodes;
}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
async function form(n,name='Reader'){n.name.value=name;n.redirect.value='https://example.com/callback';n.description.value='Demo';await n.form.handlers.submit({preventDefault(){}});}
const registers=()=>calls.filter(x=>x.route==='studio/register');
(async()=>{
 let n=setup();await tick();check('workspace visible',n.workspace.hidden===false);
 await form(n);check('normal create',apps.length===1&&n['preview-name'].textContent==='Reader'&&n.status.textContent==='Private draft saved.');
 await form(n,'Updated');check('edit does not create',apps.length===1&&registers().length===1&&n['preview-name'].textContent==='Updated');
 invalid=true;n.redirect.value='http://example.com/callback';n.description.value='Unsaved input';
 await n.form.handlers.submit({preventDefault(){}});
 check('definite edit validation rejection preserves the editable form',apps[0].redirect_uri==='https://example.com/callback'&&n.redirect.value==='http://example.com/callback'&&n.description.value==='Unsaved input'&&!n.save.disabled&&n.status.textContent.startsWith('Check the exact'));
 n.new.handlers.click();lostGet=true;await form(n,'GET fails');
 check('known committed POST + failed GET distinguished',apps.length===2&&n.status.textContent.startsWith('Draft saved.')&&n.save.disabled);
 n=setup();await tick();check('known commit survives reload with accurate status',n.name.value==='GET fails'&&n.status.textContent.startsWith('Draft saved.')&&n.save.disabled);
 let before=registers().length;await n.recover.handlers.click();check('known commit readback only',registers().length===before&&n['preview-name'].textContent==='GET fails'&&!n.save.disabled);
 n.new.handlers.click();lostPost=true;await form(n,'POST reply lost');
 check('unknown outcome keeps exact pending intent',apps.length===3&&storage.size===1&&n.new.disabled&&n.status.textContent.startsWith('Save outcome unknown.'));
 before=registers().length;await form(n,'Should not submit');check('blocked double submit while unresolved',registers().length===before);
 n=setup();await tick();check('reload restores original pending form',n.name.value==='POST reply lost'&&n.save.disabled);
 await n.recover.handlers.click();check('readback finds commit without repeat POST',registers().length===before&&apps.length===3&&storage.size===0&&n['preview-name'].textContent==='POST reply lost');
 n.new.handlers.click();await form(n,'POST reply lost');check('intentional identical new draft allowed',apps.length===4&&registers().at(-1).body.intent_key!==registers().at(-2).body.intent_key);
 n.new.handlers.click();loseBefore=true;await form(n,'Before commit');let pendingKey=registers().at(-1).body.intent_key;
 check('precommit failure stores intent with no row',apps.length===4&&storage.size===1);
 let callStart=calls.length;await n.recover.handlers.click();check('explicit retry first reads then reuses exact key',apps.length===5&&calls[callStart].route==='studio'&&registers().at(-1).body.intent_key===pendingKey);
 n.new.handlers.click();invalid=true;await form(n,'Bad request');check('definite validation rejection can be corrected',apps.length===5&&storage.size===0&&!n.save.disabled&&n.status.textContent.startsWith('Check the exact'));
 n.new.handlers.click();loseBefore=true;await form(n,'Bad request after network loss');invalid=true;await n.recover.handlers.click();check('definite rejection after readback permits correction',apps.length===5&&storage.size===0&&!n.save.disabled);
 n.new.handlers.click();lostPost=true;await form(n,'Account A pending');account='b';n=setup();await tick();check('different account cannot restore A intent',n.name.value===''&&!n.save.disabled&&n.apps.children.length===0);
 account='a';n=setup();await tick();check('A pending preserved separately',n.name.value==='Account A pending'&&n.save.disabled);await n.recover.handlers.click();
 check('recovered pending cleared',storage.size===0);
 apps[0].sandbox_receipt={check_count:39,configuration_current:true};n=setup();await tick();await n.apps.children[0].handlers.click();
 check('verified historical sandbox result visible',!n['sandbox-evidence'].hidden&&n['sandbox-evidence'].textContent.includes('39 checks passed')&&n['sandbox-evidence'].textContent.includes('not a live connection'));
 n.language.handlers.click();check('sandbox result localized',n['sandbox-evidence'].textContent.includes('Тестовые ресурсы'));
 apps[0].sandbox_receipt.configuration_current=false;n=setup();await tick();await n.apps.children[0].handlers.click();check('stale result not displayed as passed',n['sandbox-evidence'].textContent.startsWith('Configuration changed'));
 n.language.handlers.click(); // return to RU
 n.name.value='Unsaved input';
 apps[0].sandbox_receipt={check_count:40,configuration_current:true};
 let reads=calls.length;await n['refresh-result'].handlers.click();
 check('new stored result fetched without a write',calls.length===reads+1&&calls.at(-1).method==='GET'&&n['sandbox-evidence'].textContent.includes('40'));
 check('result refresh preserves unsaved input',n.name.value==='Unsaved input');
 lostGet=true;await n['refresh-result'].handlers.click();check('refresh failure is visible and retains saved result',n.status.textContent.includes('Не удалось обновить')&&n['sandbox-evidence'].textContent.includes('40'));
 apps[0].name='Changed in another session';apps[0].sandbox_receipt.configuration_current=false;
 await n.apps.children[0].handlers.click();check('reopening reads latest saved metadata and stale evidence',n.name.value==='Changed in another session'&&n['sandbox-evidence'].textContent.includes('Конфигурация изменилась'));
 n.new.handlers.click();check('no previous app result on new draft',n['sandbox-evidence'].hidden&&n['sandbox-evidence'].textContent===''&&n['refresh-result'].disabled);

 sandboxEnabled=true;n=setup();await tick();await n.apps.children[0].handlers.click();
 check('staging launch visible and needs consent',!n['sandbox-launch'].hidden&&n['sandbox-start'].disabled);
 n['sandbox-consent'].checked=true;n['sandbox-consent'].handlers.change();
 check('explicit consent enables launch',!n['sandbox-start'].disabled);
 let launchCount=()=>calls.filter(x=>x.route==='studio/sandbox/start').length;
 lostSandboxPost=true;await n['sandbox-start'].handlers.click();
 check('unknown launch retains intent and does not claim success',storage.size===1&&n.status.textContent.includes('not confirmed')&&launchCount()===1);
 await n['sandbox-start'].handlers.click();
 check('lost launch recovered by GET without duplicate POST',launchCount()===1&&storage.size===0&&n['sandbox-start'].disabled&&n['sandbox-job'].textContent.includes('Queued'));
 apps[0].sandbox_job.status='passed';apps[0].sandbox_receipt={check_count:39,configuration_current:true};
 await n['refresh-result'].handlers.click();
 check('completed job and current receipt displayed',n['sandbox-job'].textContent.includes('completed')&&n['sandbox-evidence'].textContent.startsWith('Isolated test: 39 checks'));
 n['sandbox-consent'].checked=true;n['sandbox-consent'].handlers.change();
 await n['sandbox-start'].handlers.click();
 check('new launch immediately labels previous receipt',n['sandbox-job'].textContent.includes('Queued')&&n['sandbox-evidence'].textContent.startsWith('Saved receipt from an earlier isolated test: 39 checks'));
 await n.apps.children[0].handlers.click();
 check('reopening queued job keeps previous receipt labeled',n['sandbox-evidence'].textContent.startsWith('Saved receipt from an earlier isolated test: 39 checks'));
 apps[0].sandbox_job.status='interrupted';
 let beforeInterrupt=launchCount();await n['refresh-result'].handlers.click();
 check('interrupted outcome honest and historical receipt retained',n['sandbox-job'].textContent.includes('Outcome not confirmed')&&n['sandbox-evidence'].textContent.startsWith('Saved receipt from an earlier isolated test: 39 checks'));
 check('interrupted refresh does not replay and requires fresh consent',launchCount()===beforeInterrupt&&n['sandbox-start'].disabled);
 n.language.handlers.click();check('interruption and historical receipt localized',n['sandbox-job'].textContent.includes('Тест прерван')&&n['sandbox-evidence'].textContent.startsWith('Квитанция предыдущего изолированного теста'));
 n.language.handlers.click();
 n['sandbox-consent'].checked=true;n['sandbox-consent'].handlers.change();await n['sandbox-start'].handlers.click();
 apps[0].sandbox_job.status='failed';
 await n['refresh-result'].handlers.click();
 check('failed latest run cannot look like success',n['sandbox-job'].textContent.includes('Test failed')&&n['sandbox-evidence'].textContent.startsWith('Saved receipt from an earlier isolated test: 39 checks'));
 n['sandbox-consent'].checked=true;n['sandbox-consent'].handlers.change();await n['sandbox-start'].handlers.click();
 apps[0].sandbox_job.status='passed';apps[0].sandbox_receipt={check_count:41,configuration_current:true};
 await n['refresh-result'].handlers.click();
 check('new pass replaces historical receipt',n['sandbox-job'].textContent.includes('completed')&&n['sandbox-evidence'].textContent.startsWith('Isolated test: 41 checks'));
 n['sandbox-consent'].checked=true;lostSandboxPost=true;await n['sandbox-start'].handlers.click();
 const older=apps[0].sandbox_job;older.status='passed';
 apps[0].sandbox_job={job_id:'newer-tab-job',status:'failed',configuration_current:true};
 exactSandboxRead=false;
 await n['refresh-result'].handlers.click();
 n.name.value='Unsaved input during recovery';
 loseReadAfterSandboxReplay=true;
 n['sandbox-consent'].checked=true;callStart=calls.length;await n['sandbox-start'].handlers.click();
 check('failed post-replay readback keeps the original intent and latest known outcome',calls.slice(callStart).map(x=>x.method).join(',')==='GET,POST,GET'&&JSON.parse([...storage.values()][0]).intent===older.job_id&&n.status.textContent.includes('not confirmed')&&n['sandbox-job'].textContent.startsWith('Test failed'));
 n['sandbox-consent'].checked=true;callStart=calls.length;await n['sandbox-start'].handlers.click();
 check('another saved job cannot confirm the prior intent on a legacy server',calls.slice(callStart).map(x=>x.method).join(',')==='GET,POST,GET'&&calls[callStart+1].body.intent_key===older.job_id&&JSON.parse([...storage.values()][0]).intent===older.job_id&&n.status.textContent.includes('not confirmed'));
 exactSandboxRead=true;
 n['sandbox-consent'].checked=true;callStart=calls.length;await n['sandbox-start'].handlers.click();
 check('recovered old success retains the latest saved failure and historical receipt',n['sandbox-job'].textContent.startsWith('Test failed')&&n['sandbox-evidence'].textContent.startsWith('Saved receipt from an earlier isolated test')&&apps[0].sandbox_job.job_id==='newer-tab-job');
 check('exact owner read recovers the prior intent without replay and preserves unsaved input',calls.length===callStart+1&&calls[callStart].route.endsWith('&job_id='+older.job_id)&&n.status.textContent.includes(older.job_id.slice(0,8))&&n.name.value==='Unsaved input during recovery'&&storage.size===0&&n['sandbox-start'].disabled);
 n['sandbox-consent'].checked=true;n['sandbox-consent'].handlers.change();
 apps[0].configuration_digest='b'.repeat(64);apps[0].redirect_uri='https://app.invalid/new';
 await n['sandbox-start'].handlers.click();
 check('stale preview cannot launch changed configuration',n['sandbox-start'].disabled&&n.status.textContent.includes('rejected')&&calls.at(-1).body.configuration_digest==='a'.repeat(64));
 await n['refresh-result'].handlers.click();
 check('new saved callback visible and consent reset',n['preview-callback'].textContent==='https://app.invalid/new'&&n['sandbox-start'].disabled);
 n['sandbox-consent'].checked=true;n['sandbox-consent'].handlers.change();await n['sandbox-start'].handlers.click();
 check('fresh consent sends exact new digest',calls.at(-1).body.configuration_digest==='b'.repeat(64)&&n['sandbox-job'].textContent.includes('Queued'));
 sandboxEnabled=false;n=setup();await tick();await n.apps.children[0].handlers.click();
 check('launch hidden without isolated staging capability',n['sandbox-launch'].hidden);
 apps[0].draft_revision='d'.repeat(64);n=setup();await tick();await n.apps.children[0].handlers.click();
 check('OAuth registration available for saved draft',!n['oauth-register'].disabled);
 n.name.value='unsaved OAuth input';lostOAuthReply=true;let dcrStart=calls.length;await n['oauth-register'].handlers.click();
 check('OAuth lost POST reply recovered with owner GET and no repeat',calls.slice(dcrStart).map(x=>x.method).join(',')==='POST,GET'&&calls[dcrStart].body.draft_revision==='d'.repeat(64));
 check('real registration separate from Core grant and preserves editor',n['oauth-status'].textContent.includes('Core access are not verified')&&n['oauth-client-id'].textContent==='test-client-id'&&!n['oauth-config'].hidden&&n.name.value==='unsaved OAuth input');
 check('registered app cannot accidentally create second client',n['oauth-register'].disabled);
 apps[0].oauth_registration.configuration_current=false;await n['refresh-result'].handlers.click();
 check('stale client not offered as current OAuth configuration',n['oauth-config'].hidden&&n['oauth-register'].disabled&&n['oauth-status'].textContent.includes('configuration changed'));
 n.language.handlers.click();check('OAuth stale status localized',n['oauth-status'].textContent.includes('OAuth-конфигурация изменилась'));
 console.log(JSON.stringify({passed:checks.length,checks,mode:'actual JS in Node; DOM/fetch fixtures, not browser'},null,2));
})().catch(e=>{console.error(e);process.exitCode=1;});
