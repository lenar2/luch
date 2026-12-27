// Run with Node 18+. Executes the deployed client against deterministic in-memory responses.
const fs=require("node:fs"),vm=require("node:vm"),test=require("node:test"),assert=require("node:assert/strict")
const source=fs.readFileSync(process.argv[2]||require("node:path").join(__dirname,"app/src/mobile/assets/HomeContinuity.js"),"utf8")
const id="42763bc7-38dc-4c62-974f-bb46708335e7",scope="own",text="check this\none item"
const task={id,intent:text,state:"SAVED",surface:"home",revision:2}
function client({historyAt, stateAt, summaryAt, artifactHeader, artifactBytes=new Uint8Array([0,41,255]), rows=[],scopeAtPage=scope,auth=true,failBefore=false,chats=[],files=[],fileName="report.pdf",changeAfter=10,ack=id,lost=false,exact=task,http=202,
  href="https://luchone.com/home/api/state",page,telegram=true,cursor,afterPage=scope}={}){
 let states=0,sends=0,reads=0,lists=0,downloads=0,bodies=0
 const fetch=async (url,options)=>{
   assert.equal(options.credentials,"same-origin")
   assert.equal(options.cache,"no-store")
   assert.equal(options.redirect,"error")
   const json=(data,status=200)=>({ok:status<300,status,json:async()=>data})
   if (failBefore) throw Error()
   if(url.endsWith("/artifacts/"+id)){
     downloads++
     const headers=new Map([
       ["Content-Disposition",'attachment; filename="'+fileName+'"'],["Content-Type","application/octet-stream"]
     ])
     if(artifactHeader!==undefined)headers.set("X-LUCH-Artifact-Scope",artifactHeader)
     return {ok:true,headers,arrayBuffer:async()=>{bodies++;return artifactBytes.buffer}}
   }
   if(url.endsWith("/chats"))return json({jobs:chats})
   if(url.endsWith("/native-jobs"))return json(summaryAt?.(++lists) ?? {jobs:files})
   if(url.endsWith("/state")){
     const state={authenticated:auth,username:"A",csrf:++states>changeAfter?"B":"private"}
     return json(stateAt?.(states,state) ?? state)
   }
   assert.equal(options.headers["X-LUCH-CSRF"],"private")
   const q=JSON.parse(options.body)
   if (url.endsWith("/tasks/submit")) {
     sends++
     assert.deepEqual(q,{id,scope,text})
     if(lost)throw Error()
     return json({id:ack,scope,ok:true},http)
   }
   assert.ok(url.endsWith("/tasks/history"));reads++
   const failed=historyAt?.(reads,q)
   if(failed)return json(failed.body || {},failed.status)
   if(q.view==="workspace-task")return json({scope,task:exact})
   if(q.view==="workspace-history")return json({scope:scopeAtPage,tasks:typeof page==="function"?page(q):page,next_cursor:cursor})
   return json({scope:reads>2?afterPage:scope,tasks:rows,available:true,telegram_history_available:telegram,workspace_history:!!page})
 }
 const fn=vm.runInNewContext(source,{fetch,btoa,location:{href},AbortController,TextEncoder,setTimeout,clearTimeout})
 return {run:op=>fn({kind:"refresh",...op}),sends:()=>sends,reads:()=>reads,downloads:()=>downloads,bodies:()=>bodies}
}
const send={kind:"send",id,scope,text}
test("guest and wrong origins cannot dispatch", async()=>{
 for (const arg of [{auth:false},{href:"https://luchone.com.evil/home/api/state"}]){
  const c=client(arg);await c.run(send);assert.equal(c.sends()+c.reads(),0)
 }
})
test("same task across two pages is rendered once without session data",async()=>{
 const r=await client({rows:[task],page:[task]}).run()
 assert.equal(r.items.length,1);assert.equal(r.items[0].version,"2");assert.ok(!JSON.stringify(r).includes("private"))
})
test("conflicting revisions are not merged",async()=>{
 const r=await client({rows:[task],page:[{...task,state:"VERIFIED",revision:3}]}).run()
 assert.equal(r.status,"conflict");assert.equal(r.items,undefined)
})
test("cross-account reads and late replies are discarded",async()=>{
 for(const a of [{changeAfter:1},{page:[task],scopeAtPage:"other"}]){
  const r=await client(a).run();assert.equal(r.status,"changed");assert.ok(!r.items)
 }
})
test("preflight account changes block send",async()=>{
 const c=client({changeAfter:1}); assert.equal((await c.run(send)).status,"changed");assert.equal(c.sends(),0)
})
test("single acknowledgement isn't a completed result",async()=>{
 const c=client();const r=await c.run(send)
 assert.equal(c.sends(),1);assert.equal(r.focus,id);assert.equal(r.items[0].state,"SAVED");assert.equal(r.items[0].result,"")
})
test("if delivery is unknown only resolve by the original id",async()=>{
 const c=client({lost:true});assert.equal((await c.run(send)).status,"unknown")
 assert.equal((await c.run({...send,kind:"resolve"})).focus,id);assert.equal(c.sends(),1)
})
test("wrong acknowledgements, mismatched answer and 409 never confirm",async()=>{
 for(const a of [{ack:"other"},{exact:{...task,intent:"different"}},{http:409}]){
  const c=client(a);const r=await c.run(send);assert.ok(["unknown","conflict"].includes(r.status));assert.equal(c.sends(),1)
 }
})
test("Unicode byte limit stops before dispatch",async()=>{
 const c=client();assert.equal((await c.run({...send,text:"🍃".repeat(1025)})).status,"invalid");assert.equal(c.sends(),0)
})
test("a missing channel remains visible as partial history",async()=>{
 const r=await client({telegram:false}).run();assert.equal(r.telegram,false)
})

test("preflight network failure never locks a draft in unknown delivery",async()=>{
 const c=client({failBefore:true});assert.equal((await c.run(send)).status,"unsent");assert.equal(c.sends(),0)
})
test("retain older messages for search, one visible conversation and eligible files",async()=>{
 const j={id:'a'.repeat(32),device:'phone',provider:'a',thread:'safe',message:'Hi',created:1,state:'done',reply:'OK'}
 const f={id,tool:'files_read',state:'DONE'}
 const c=client({chats:[j,{...j,id:'b'.repeat(32),created:2}],files:[f,{...f,id:'a'+id.slice(1),outcomeUnknown:true}]})
 const r=await c.run({channels:true});assert.equal(r.items.length,3)
 assert.equal(r.items.filter(x=>!x.earlier).length,2)
 assert.equal(r.items[2].id,'chat:'+'a'.repeat(32))
 assert.equal(r.items[0].id,'chat:'+'b'.repeat(32));assert.equal(r.items[1].id,'file:'+id)
 assert.equal(r.items[0].result,'OK')
})

test("download only the exact verified original and reject stale session or unsafe name",async()=>{
 const files=[{id,tool:'files_read',state:'DONE'}], op={kind:'artifact',id,scope}
 const ok=await client({files}).run(op)
 assert.equal(ok.data,"ACn/");assert.equal(ok.id,id)
 for(const config of [{files,changeAfter:2},{files,fileName:'../x'},{files:[{...files[0],outcomeUnknown:true}]}]){
   const r=await client(config).run(op);assert.equal(r.data,undefined)
 }
})

test("killed after reservation and missing in both reads offers the same id without dispatch",async()=>{
 const c=client({exact:null})
 const r=await c.run({...send,kind:"resolve"})
 assert.equal(r.status,"retry");assert.equal(r.scope,scope);assert.equal(c.sends(),0)
 const late=client({exact:null,rows:[task]})
 assert.equal((await late.run({...send,kind:"resolve"})).status,"unknown");assert.equal(late.sends(),0)
 const changed=client({exact:null,changeAfter:1})
 assert.equal((await changed.run({...send,kind:"resolve"})).status,"changed")
})

test("preflight failure on an explicit retry cannot discard a prior uncertain id",async()=>{
 const c=client({failBefore:true})
 assert.equal((await c.run({...send,reusing:true})).status,"unknown")
 assert.equal(c.sends(),0)
 const found=client()
 assert.equal((await found.run({...send,kind:"resolve"})).focus,id)
 assert.equal(found.sends(),0)
})

test("older pages keep opaque Home cursors, scope, revision and original ids",async()=>{
 const token={id:"more",offset:42}
 const first=await client({page:[task],cursor:token}).run()
 assert.ok(first.more)
 const next={...task,id:"bbc4c5fd-e140-4074-8848-53622a21d8f6",revision:9,surface:"extension"}
 const c=client({rows:[task],page:q=>{assert.deepEqual(q.cursor,token);return [task,next]}})
 const r=await c.run({kind:"older",cursor:first.cursor,scope,user:"A"})
 assert.equal(r.status,"ready");assert.equal(r.items.length,2)
 assert.equal(r.items[1].version,"9");assert.equal(r.items[1].source,"extension")
 assert.equal(r.more,false);assert.equal(c.sends(),0)
})
test("an older page cannot cross account or scope, even after its response",async()=>{
 const op={kind:"older",cursor:'"next"',scope,user:"A"}
 for(const [changes,config] of [[{scope:"wrong"},{}],[{user:"B"},{}],[{cursor:"not-json"},{}],
     [{},{scopeAtPage:"B"}],[{},{afterPage:"B"}],[{},{changeAfter:1}],[{},{page:undefined}]]) {
   const c=client({page:[task],...config});const r=await c.run({...op,...changes})
   assert.equal(r.status,"changed");assert.ok(!r.items);assert.equal(c.sends(),0)
 }
})
test("a repeated cursor and a changed version both stop pagination",async()=>{
 for(const a of [{page:[task],cursor:"next"},{rows:[task],page:[{...task,revision:4}]}]){
   const c=client(a);const r=await c.run({kind:"older",cursor:'"next"',scope,user:"A"})
   assert.equal(r.status,"conflict");assert.equal(r.items,undefined);assert.equal(c.sends(),0)
 }
})

test("history failure does not sign out a confirmed owner or expose stale content", async()=>{
 for (const failed of [{status:401},{status:403},{status:503},{status:200,body:{ok:false}},
                        {status:200,body:{scope,tasks:null}}]) {
   const c=client({historyAt:()=>failed})
   const r=await c.run()
   assert.equal(r.status,"history")
   assert.deepEqual(Object.keys(r),["status"])
   assert.equal(c.reads(),1); assert.equal(c.sends(),0)
 }
})
test("history readback needs an authenticated unchanged session", async()=>{
 for(const [state,status] of [[{authenticated:false},"guest"],[{},"offline"],
       [{authenticated:true,username:"B",csrf:"private"},"changed"]]){
   const c=client({historyAt:()=>({status:403}),stateAt:(n,s)=>n===1?s:state})
   assert.equal((await c.run()).status,status)
 }
 assert.equal((await client({stateAt:()=>({})}).run()).status,"offline")
})
test("history errors before and after submission preserve uncertainty without repeating",async()=>{
 const pre=client({historyAt:()=>({status:401})})
 assert.equal((await pre.run(send)).status,"unsent"); assert.equal(pre.sends(),0)
 const c=client({historyAt:(n,q)=>q.view==="workspace-task"?{status:403}:null})
 assert.equal((await c.run(send)).status,"unknown")
 assert.equal((await c.run({...send,kind:"resolve"})).status,"unknown")
 assert.equal(c.sends(),1)
})
test("failure on a later page hides stale rows and a manual refresh recovers",async()=>{
 const c=client({rows:[task],page:[task],historyAt:n=>n===2?{status:401}:null})
 const failed=await c.run()
 assert.equal(failed.status,"history");assert.ok(!failed.items)
 const fresh=await c.run()
 assert.equal(fresh.items.length,1);assert.equal(c.sends(),0)
})

test("a stale owner is rejected even when history is unavailable",async()=>{
 const c=client({historyAt:()=>({status:403})})
 assert.equal((await c.run({knownUser:"B"})).status,"changed")
 assert.equal(c.reads(),0);assert.equal(c.sends(),0)
})

// Home summary-v1 combines three sources. Only companion owns these files.
const fileScope="artifact-fixture"
const job={id,listingSource:"companion",deviceId:"device-1",tool:"files_read",state:"DONE",name:"report.pdf",revision:"r7"}
const stable={available:true,partial:false}
const summary={ok:true,partial:true,jobs:[job],sources:{
  companion:stable,transport_router:{available:false},direct_agent_relay:stable
}}
const openFile={kind:"artifact",id,scope,version:job.revision,knownUser:"A"}
function fileClient(patch={}) {
 return client({summaryAt:()=>summary,stateAt:(_,s)=>({...s,artifact_scope:fileScope}),artifactHeader:fileScope,...patch})
}
test("a complete companion file stays available when only a different source reports partial",async()=>{
 for(const value of [summary,{...summary,sources:{...summary.sources,transport_router:stable,
       direct_agent_relay:{available:true,partial:true}}},{...summary,partial:false}]){
   const c=fileClient({summaryAt:()=>value})
   const list=await c.run({channels:true,knownUser:"A"})
   assert.equal(list.status,"ready");assert.equal(list.channels.files,true)
   assert.equal(list.items.length,1);assert.equal(list.items[0].id,"file:"+id)
   assert.equal(list.items[0].version,job.revision)
   assert.equal(c.downloads(),0)
   const result=await c.run(openFile)
   assert.equal(result.status,"artifact");assert.equal(result.data,"ACn/")
   assert.equal(c.downloads(),1);assert.equal(c.bodies(),1);assert.equal(c.sends(),0)
   assert.ok(!JSON.stringify([list,result]).includes(fileScope))
 }
})
test("incomplete or unknown file sources cannot authorize an artifact",async()=>{
 for(const value of [
     {...summary,sources:{...summary.sources,companion:{...stable,partial:true}}},
     {...summary,sources:{...summary.sources,companion:{available:false,partial:false}}},
     {...summary,sources:{...summary.sources,companion:{available:true}}},
     {...summary,sources:{...summary.sources,transport_router:stable}},
     {...summary,sources:null},{...summary,ok:false},{jobs:[job],partial:true},
     {jobs:[job]},{jobs:[{id,tool:"files_read",state:"DONE",version:"r7"}]}]){
   const c=fileClient({summaryAt:()=>value})
   const list=await c.run({channels:true})
   assert.equal(list.status,"ready");assert.equal(list.channels.files,false)
   assert.equal(list.items.length,0)
   assert.equal((await c.run(openFile)).status,"missing")
   assert.equal(c.downloads(),0);assert.equal(c.sends(),0)
 }
})
test("wrong source, missing revision or duplicate file ID cannot select an artifact",async()=>{
 for(const jobs of [[{...job,listingSource:"transport_router"}],[{...job,revision:7}],
        [{...job,revision:""}],[{...job,listingSource:undefined}],[{...job,tombstone:true}],[job,job]]){
   const c=fileClient({summaryAt:()=>({...summary,jobs})})
   if(jobs.length===1)assert.equal((await c.run({channels:true})).items.length,0)
   assert.equal((await c.run(openFile)).status,"missing");assert.equal(c.downloads(),0)
 }
 for(const version of [undefined,"","r6"]){
   const c=fileClient()
   assert.equal((await c.run({...openFile,version})).data,undefined);assert.equal(c.downloads(),0)
 }
})
test("artifact ownership must match the Home session, GET response and final state",async()=>{
 for(const artifactHeader of [undefined,"","other"]){
   const c=fileClient({artifactHeader})
   assert.equal((await c.run(openFile)).status,"changed")
   assert.equal(c.downloads(),1);assert.equal(c.bodies(),0)
 }
 for(const failAt of [1,2,3]){
   const c=fileClient({stateAt:(n,s)=>({...s,artifact_scope:n===failAt?"other":fileScope})})
   const result=await c.run(openFile)
   assert.equal(result.status,"changed");assert.equal(result.data,undefined)
   assert.equal(c.downloads(),failAt===3?1:0)
 }
 for(const value of [summary,{jobs:[job]}]){
   const missing=fileClient({stateAt:(_,s)=>s,summaryAt:()=>value})
   const list=await missing.run({channels:true})
   assert.equal(list.channels.files,false);assert.equal(list.items.length,0)
   assert.equal((await missing.run(openFile)).status,"missing");assert.equal(missing.downloads(),0)
 }
})
test("replaced device, version, source or eligibility during a file transfer discards downloaded bytes",async()=>{
 for(const replacement of [{deviceId:"device-2"},{revision:"r8"},{listingSource:"direct_agent_relay"},
                            {name:"replacement.pdf"},{deleted:true},{outcomeUnknown:true}]){
   const c=fileClient({summaryAt:n=>n===1?summary:{...summary,jobs:[{...job,...replacement}]}})
   const result=await c.run(openFile)
   assert.equal(result.status,"conflict");assert.equal(result.data,undefined)
   assert.equal(c.downloads(),1);assert.equal(c.bodies(),1);assert.equal(c.sends(),0)
 }
})

// Supported operations share the existing artifact route. They are read-only
// results of completed jobs, never a request to create or edit an Office file.
const operations=[
  ["office_presentation_create","pptx"],["office_presentation_edit","pptx"],
  ["office_document_create","docx"],["office_document_edit","docx"],
  ["meeting_minutes_docx","docx"],["business_opportunity_proposal_draft","docx"],
  ["office_workbook_create","xlsx"],["office_workbook_edit","xlsx"],
  ["pdf_document_export","pdf"],["business_document_bundle_export","zip"]
]
const officeJob={...job,tool:"office_document_create",deviceId:"core:office",name:undefined}
const openOffice=(tool=officeJob.tool)=>({...openFile,version:JSON.stringify([tool,officeJob.revision])})
function officeClient(patch={},overrides={}){
 return fileClient({fileName:"report.docx",summaryAt:()=>({...summary,jobs:[{...officeJob,...patch}]}),...overrides})
}
test("every supported Office result lists and downloads once through the original companion ID",async()=>{
 for(const [tool,extension] of operations){
   const fileName="report."+extension
   const c=officeClient({tool},{fileName})
   const list=await c.run({channels:true})
   assert.equal(list.status,"ready");assert.equal(list.channels.files,true)
   assert.equal(list.items.length,1);const row=list.items[0]
   assert.equal(row.id,"file:"+id);assert.equal(row.version,JSON.stringify([tool,officeJob.revision]))
   assert.equal(row.source,"file");assert.equal(row.state,"FILE")
   assert.equal(row.title,extension.toUpperCase());assert.equal(c.downloads(),0)
   const result=await c.run({...openFile,version:row.version})
   assert.equal(result.status,"artifact");assert.equal(result.data,"ACn/")
   assert.equal(result.name,fileName);assert.equal(result.id,id)
   assert.equal(c.downloads(),1);assert.equal(c.bodies(),1);assert.equal(c.sends(),0)
 }
 const titled=await officeClient({name:"Встреча.docx"}).run({channels:true})
 assert.equal(titled.items[0].title,"Встреча.docx")
})
test("Office requires a completed companion operation on core:office with an explicit revision",async()=>{
 for(const patch of [{tool:"office_unknown"},{deviceId:"core:other"},{deviceId:undefined},
     {listingSource:"direct_agent_relay"},{listingSource:undefined},{revision:undefined},{revision:7},
     {state:"RUNNING"},{state:"FAILED"},{outcomeUnknown:true},{error:true},{deleted:true},{tombstone:true}]){
   const c=officeClient(patch)
   assert.equal((await c.run({channels:true})).items.length,0)
   assert.equal((await c.run(openOffice())).status,"missing")
   assert.equal(c.downloads(),0);assert.equal(c.sends(),0)
 }
 const legacy=client({files:[{...officeJob,listingSource:undefined}],fileName:"report.docx"})
 assert.equal((await legacy.run({channels:true})).items.length,0)
 assert.equal((await legacy.run(openOffice())).status,"missing");assert.equal(legacy.downloads(),0)
 const incomplete=officeClient({}, {summaryAt:()=>({...summary,jobs:[officeJob],
     sources:{...summary.sources,companion:{...stable,partial:true}}})})
 assert.equal((await incomplete.run({channels:true})).items.length,0)
 assert.equal((await incomplete.run(openOffice())).status,"missing");assert.equal(incomplete.downloads(),0)
})
test("Office download validates the operation's expected extension before reading any bytes",async()=>{
 for(const [tool,ext] of operations){
   for(const fileName of ["wrong.bin","report."+ext+".bin","report."+ext.toUpperCase()]){
     const c=officeClient({tool},{fileName})
     assert.equal((await c.run(openOffice(tool))).status,"missing")
     assert.equal(c.downloads(),1);assert.equal(c.bodies(),0)
   }
 }
 for(const size of [0,2097153]){
   const c=officeClient({}, {artifactBytes:new Uint8Array(size)})
   assert.equal((await c.run(openOffice())).status,"missing");assert.equal(c.bodies(),1)
 }
})
test("Office rejects a substituted operation or changed revision after the GET, even with the same extension",async()=>{
 for(const change of [{tool:"office_document_edit"},{tool:"meeting_minutes_docx"},{tool:"files_read"},
      {deviceId:"replacement"},{revision:"r8"},{listingSource:"transport_router"}]){
   const c=officeClient({}, {summaryAt:n=>({...summary,jobs:[n===1?officeJob:{...officeJob,...change}]})})
   const result=await c.run(openOffice())
   assert.equal(result.status,"conflict");assert.equal(result.data,undefined)
   assert.equal(c.downloads(),1);assert.equal(c.bodies(),1);assert.equal(c.sends(),0)
 }
})
test("an Office operation replaced between the list and the tap never starts the download",async()=>{
 for(const tool of ["office_document_edit","meeting_minutes_docx","files_read","pdf_document_export"]){
   const c=officeClient({}, {summaryAt:n=>({...summary,jobs:[n===1?officeJob:{...officeJob,tool}]})})
   const list=await c.run({channels:true})
   assert.equal(list.items.length,1)
   const result=await c.run({...openFile,version:list.items[0].version})
   assert.equal(result.status,"conflict");assert.equal(result.data,undefined)
   assert.equal(c.downloads(),0);assert.equal(c.bodies(),0);assert.equal(c.sends(),0)
 }
})
