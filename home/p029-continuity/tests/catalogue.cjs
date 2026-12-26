// Pass the registration source after applying protected-r615.patch. Does not execute a task.
const fs=require("node:fs"),vm=require("node:vm"),test=require("node:test"),assert=require("node:assert/strict")
const src=fs.readFileSync(process.argv[2],"utf8")
const fn=src.match(/function r615Register\([\s\S]*?\n\}/)[0]
const both=["task_submit","task_status"], subject="example",client="home"
function discover({owner=subject,app=client,allow=both,enabled=true,metadata={},portable=true}={}){
 const meta={},string={min(){return this},max(){return this},optional(){return this},regex(){return this}}
 vm.runInNewContext(fn+'\nr615Register(server,user,principal,portable)',{
  server:{registerTool(name,options){meta[name]=options._meta}}, user:subject,principal:{subject:owner,client:app},
  z:{string:()=>string},R615_ID:/test/,portable,appToolMeta:metadata,
  PUBLIC_CORE_ALLOWED_TOOLS:new Set(allow),CORE_HOME_TASK_CLIENT:client,
  coreR614ToolEnabled:()=>enabled,R615_DESCRIPTORS:both.map(name=>({name}))})
 return meta
}
test("only both current Home registrations can qualify, no global metadata mutation",()=>{
 const metadata={x:1}
 const m=discover({metadata})
 for(const name of both) {assert.equal(m[name]["luch/availability"],"AVAILABLE");assert.equal(m[name]["luch/enabled"],true)}
 assert.deepEqual(metadata,{x:1});assert.equal(m.job_status,undefined)
 assert.equal(discover({metadata,portable:false}).task_submit,metadata)
})
test("wrong principal, client, unverified provider, negative grant or setting stay blocked",()=>{
 for(const c of [{owner:"B"},{app:"different"},{allow:[]},{enabled:false},
      {metadata:{"luch/preferenceState":"ENABLED_PROVIDER_NOT_VERIFIED"}},
      {metadata:{"luch/enabled":false}},{metadata:{"luch/availability":"UNRELEASED"}}]){
  for (const m of Object.values(discover(c))) assert.equal(m["luch/enabled"],false)
 }
 assert.equal(discover({allow:["task_status"]}).task_submit["luch/enabled"],false)
})
