// Pass the shipping iOS or Android asset. No browser, account or network.
const fs=require("node:fs"),vm=require("node:vm"),test=require("node:test"),assert=require("node:assert/strict")
const src=fs.readFileSync(process.argv[2],"utf8")
const id="42763bc7-38dc-4c62-974f-bb46708335e7",scope="local-a",uid="synthetic"
const t={id,intent:"list",state:"VERIFIED",surface:"home",revision:"v1",result:"A"}
const f={id,tool:"files_read",state:"DONE",revision:"1"}
function run({first={},pages={},files=[],chats=[],swap=false,gate=true}={}){
 let calls=[], reads=0, lookups=0, checks=0
 const api=async(url,o)=>{
  const path=url.split("/api/")[1]
  const q=o.body?JSON.parse(o.body):{}
  calls.push(q.view||path)
  const json=(body,status=200)=>({ok:status<300,status,json:async()=>body})
  if(path==="state") return json({authenticated:true,username:uid,csrf:"synthetic"})
  if(path==="core/tasks/history"){
   if(q.view==="task-availability"){checks++;return json({scope:swap?"changed":scope,available:gate})}
   if(q.view==="workspace-history")return json({scope,tasks:[],...pages})
   return json({scope,tasks:[],task_gate:{connected:true},available:checks>0 && gate,...(typeof first==="function"?first(++reads):first)})
  }
  if(path==="core/chats")return json({jobs:chats})
  if(path==="core/native-jobs")return json({jobs:typeof files==="function"?files(++lookups):files})
  if(path==="core/artifacts/"+id)return {ok:true,headers:new Map([["Content-Type","application/octet-stream"],["Content-Disposition",'attachment; filename="a.txt"']]),arrayBuffer:async()=>new Uint8Array([0,24]).buffer}
  throw Error("unexpected request")
 }
 const fn=vm.runInNewContext(src,{location:{href:"https://luchone.com/home/api/state"},fetch:api,AbortController,TextEncoder,setTimeout,clearTimeout,btoa})
 return {calls,read:op=>fn({kind:"refresh",scope,...op})}
}
test("a connected blocked account stays in its scope. Only an explicit check asks for discovery",async()=>{
 const c=run(), first=await c.read()
 assert.equal(first.status,"ready");assert.equal(first.canSend,false)
 assert.ok(!c.calls.includes("task-availability"))
 assert.equal((await c.read({recheck:true})).canSend,true)
 assert.equal(c.calls.filter(x=>x==="task-availability").length,1)
 assert.equal(c.calls.filter(x=>x==="core/tasks/submit").length,0)
})
test("changed account during discovery, wrong account or blocked send never dispatch",async()=>{
 const c=run({swap:true,gate:false})
 assert.equal((await c.read({recheck:true})).status,"changed")
 assert.equal((await c.read({scope:"other",recheck:true})).status,"changed")
 assert.equal((await c.read({kind:"send",id,text:"test"})).status,"unsent")
 assert.ok(!c.calls.includes("core/tasks/submit"))
})
test("deleted result removes its original ID, overlapping contradictory pages stop",async()=>{
 const d={id,deleted:true,revision:"2"}
 const r=await run({first:{tasks:[d]}}).read()
 assert.equal(r.items.length,0);assert.equal(r.removed[0],id)
 assert.equal((await run({first:{tasks:[t],workspace_history:true},pages:{tasks:[d]}}).read()).status,"conflict")
})
test("no page of a different version or stale result during a channel refresh",async()=>{
 const r=await run({first:{workspace_history:true},pages:{snapshot:"b"}}).read({kind:"older",cursor:JSON.stringify({v:"a",offset:20}),user:uid})
 assert.equal(r.status,"conflict")
 const a=await run({first:n=>({feed_revision:n})}).read({channels:true})
 assert.equal(a.status,"conflict")
})
test("preserve earlier messages, deduplicate identical receipts, reject divergent and revoked messages",async()=>{
 const m={id:"a".repeat(32),thread:"demo",message:"A",state:"done",reply:"ok",provider:"A",device:"a",created:2}
 const rows=[m,{...m,id:"b".repeat(32),created:1},m,{...m,id:"c".repeat(32),deleted:true}]
 const c=await run({chats:rows}).read({channels:true});assert.equal(c.items.length,2)
 assert.equal(c.items[1].earlier,true);assert.equal(c.items[0].result,"ok")
 assert.equal((await run({chats:[m,{...m,reply:"different"}]}).read({channels:true})).status,"conflict")
})
test("require exact file version before and after read, never export a replacement",async()=>{
 const q={kind:"artifact",id,version:"1"}
 assert.equal((await run({files:[f]}).read(q)).status,"artifact")
 for(const files of [[{...f,revision:"2"}], n=>n===1?[f]:[],n=>n===1?[f]:[{...f,revision:"2"}],[{...f,deleted:true}],[f,f]]){
  const c=await run({files}).read(q);assert.ok(["missing","conflict"].includes(c.status));assert.equal(c.data,undefined)
 }
})
