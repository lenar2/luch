// Composed Home UI regression adapted from the existing settings owner's test-link-ui.cjs (manifest 25f9e4e82ea05aeaa7ea5ccdc91b43b9b83b5fbc).
const fs=require("fs"),path=require("path"),assert=require("node:assert/strict"),http=require("http"),{firefox}=require("/app/node_modules/playwright-core");
const root="/work/frontend",catalog=JSON.parse(fs.readFileSync("/work/catalog.json"));
const stages={A:"UNLINKED",B:"UNLINKED"},confirmed=[],tests=[];
let writes=0,authorizes=0;
let taskLinked=true,taskReads=0,taskJobs=[];

const send=(res,code,data)=>{res.writeHead(code,{"Content-Type":"application/json","Cache-Control":"no-store"});res.end(JSON.stringify(data))};
const types={".html":"text/html; charset=utf-8",".css":"text/css; charset=utf-8",".js":"application/javascript; charset=utf-8",".svg":"image/svg+xml"};
const server=http.createServer(async(req,res)=>{
 const u=new URL(req.url,"http://127.0.0.1"),uid=/(?:^|; *)fixture=(A|B)/.exec(req.headers.cookie||"")?.[1];
 if(u.pathname==="/home/api/state")return send(res,200,{ok:true,authenticated:!!uid,username:"Fixture-"+uid,csrf:"csrf-"+uid,grant:null,checks:[],events:[],ai_connected:false});
 if(u.pathname==="/home/api/logout"){res.setHeader("Set-Cookie","fixture=; Max-Age=0; Path=/");return send(res,200,{ok:true})}
 if(u.pathname==="/home/api/agent")return send(res,200,{configured:false,status_configured:false,authorized:false,jobs:[],tools_connected:false});
 if(u.pathname==="/home/api/core")return send(res,200,{configured:true,linked:taskLinked,session_ready:taskLinked,catalog:taskLinked?{observed_at:1700000000,tools:[{name:"device_list",available:true}]}:null,jobs:taskLinked?taskJobs:[]});
 if(u.pathname==="/home/api/core/devices"){
  assert.equal(req.headers["x-luch-csrf"],"csrf-"+uid);assert(taskLinked);let raw="";for await(const chunk of req)raw+=chunk;
  const body=JSON.parse(raw);assert.equal(body.consent,true);taskReads++;
  taskJobs.push({id:body.id,state:"done",created:1700000000,result:{count:1,devices:[{name:"fixture-A-device",online:true}]}});
  return send(res,202,{ok:true,id:body.id,state:"pending"});
 }
 if(u.pathname==="/home/api/core/revoke"){assert.equal(req.headers["x-luch-csrf"],"csrf-"+uid);taskLinked=false;taskJobs=[];return send(res,200,{ok:true})}
 if(u.pathname==="/home/api/core-settings-link")return send(res,200,{ok:true,stage:stages[uid],subject:"core-"+uid,account:stages[uid]==="UNLINKED"?null:"fixture-"+uid+"@example.test"});
 if(u.pathname==="/home/api/core-settings-connect"){assert.equal(req.headers["x-luch-csrf"],"csrf-"+uid);authorizes++;return send(res,200,{ok:true,authorize_url:"https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1/oauth/authorize?state=fixture"})}
 if(u.pathname==="/home/api/core-settings-confirm"){
  let raw="";for await(const chunk of req)raw+=chunk;
  assert.equal(req.headers["x-luch-csrf"],"csrf-"+uid);assert.equal(JSON.parse(raw).subject,"core-"+uid);assert.equal(stages[uid],"AUTHORIZED");
  confirmed.push(uid);stages[uid]="LINKED";return send(res,200,{ok:true,stage:"LINKED"});
 }
 if(u.pathname==="/home/api/core-settings-disconnect"){assert.equal(req.headers["x-luch-csrf"],"csrf-"+uid);stages[uid]="UNLINKED";return send(res,200,{ok:true,stage:"UNLINKED"})}
 if(u.pathname==="/home/api/core-settings"){
  if(stages[uid]!=="LINKED")return send(res,403,{ok:false,error:"CORE_ACCOUNT_LINK_REQUIRED"});
  if(req.method!=="GET")writes++;
  return send(res,200,{ok:true,total:166,revision:0,tools:catalog.map(t=>({...t,enabled:true}))});
 }
 const file=path.resolve(root,u.pathname.replace(/^\/home\//,"")||"index.html");
 if(!file.startsWith(root+"/")||!fs.existsSync(file)){res.writeHead(404);return res.end()}
 res.writeHead(200,{"Content-Type":types[path.extname(file)]||"application/octet-stream"});res.end(fs.readFileSync(file));
});
const pass=name=>{tests.push(name);console.log("PASS",name)};
(async()=>{let browser;
 try{
 await new Promise(resolve=>server.listen(18779,"127.0.0.1",resolve));browser=await firefox.launch({headless:true});
 const origin="http://127.0.0.1:18779";
 const ctx=await browser.newContext({viewport:{width:1280,height:900}});
 await ctx.addCookies([{name:"fixture",value:"A",url:origin}]);
 const p=await ctx.newPage();p.on("pageerror",e=>console.log("PAGE_ERROR",e.message));
 await p.route("https://axeudbiyabdqtdvjjhns.supabase.co/**",async route=>{
  assert.equal(new URL(route.request().url()).pathname,"/auth/v1/oauth/authorize");
  stages.A="AUTHORIZED";await route.fulfill({status:302,headers:{location:origin+"/home/#permissions"},body:""});
 });
 await p.goto(origin+"/home/#permissions");
 const panel=p.locator("#core-settings-panel"),list=panel.locator("input[role=switch]");
 const connect=panel.getByRole("button",{name:"Connect CORE account",exact:true});
 await connect.waitFor();assert.equal(await list.count(),0);pass("unlinked Home shows connect action, no switches");
 await connect.click();
 const confirm=panel.getByRole("button",{name:"Confirm account",exact:true});await confirm.waitFor({timeout:15000});
 assert.equal(authorizes,1);assert.equal(await list.count(),0);assert.match(await panel.innerText(),/fixture-A@example.test/);pass("browser authorization returns to Home with issuer account, no premature settings");
 await confirm.click();await list.first().waitFor({timeout:15000});assert.equal(await list.count(),166);assert.deepEqual(confirmed,["A"]);assert.equal(stages.B,"UNLINKED");pass("explicit account confirmation exposes exact 166 controls");
 await p.reload();await list.first().waitFor();assert.equal(await list.count(),166);pass("reload preserves confirmed fixture session");
 await p.locator('#side-nav [data-go="assistants"]').click();
 await p.locator("#home-core-read").waitFor();
 await p.locator("#home-core-read").click();
 await p.locator("#home-core-history").getByText("fixture-A-device",{exact:false}).waitFor();
 assert.equal(taskReads,1);assert.equal(stages.A,"LINKED");pass("both scopes coexist and a device result is visible");
 assert.equal(await p.locator("#agent-send").isDisabled(),true);pass("task result never enables private model send");
 await p.locator("#home-core-revoke").click();await p.locator("#home-core-revoke").waitFor({state:"hidden"});
 assert.equal(taskLinked,false);assert.equal(await p.locator("#home-core-history").innerText(),"");
 await p.locator('#side-nav [data-go="permissions"]').click();await list.first().waitFor();
 assert.equal(await list.count(),166);assert.equal(stages.A,"LINKED");pass("task disconnect does not disconnect settings or remove its controls");
 await panel.getByRole("button",{name:"Disconnect CORE account",exact:true}).click();
 await connect.waitFor();assert.equal(await list.count(),0);assert.equal(stages.A,"UNLINKED");pass("disconnect hides controls without preference writes");
 await p.locator("#logout").click();await p.waitForFunction(()=>document.querySelector("#core-settings-panel").hidden);assert.equal(writes,0);pass("logout clears UI, no unrelated preference mutation");
 console.log(JSON.stringify({passed:tests.length,tests,scope:"isolated Firefox combined actual Home UI with fixture API responses; no real OAuth or Core",writes}));
 }catch(e){console.error(e.stack);process.exitCode=1}
 finally{if(browser)await browser.close();await new Promise(r=>server.close(r))}
})();
