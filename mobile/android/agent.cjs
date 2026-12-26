// Offline only. Executes the Android asset with an explicit allowlist of simulated Home and Agent responses.
const fs=require("node:fs"),vm=require("node:vm"),test=require("node:test"),assert=require("node:assert/strict")
const source=fs.readFileSync(__dirname+"/app/src/mobile/assets/HomeAgent.js","utf8")
const id="a".repeat(32),owner="account-scope",user="fixture",subject="binding",text="Как это работает?"
const op={kind:"ask",id,owner,user,text,lang:"ru"}
const base="/home/api/",agent="/home/telegram/oauth/agent/"
const task={subject,channel:"browser",id,question:text,state:"COMPLETED",answer:"Проверенный ответ"}
function fixture(options={}) {
 const calls=[]
 const fetch=async (path,config)=>{
   const body=JSON.parse(config.body||'{}')
   calls.push({path,body,config})
   const n=calls.filter(c=>c.path===path).length
   const response=data=>({ok:true,json:async()=>data})
   switch(path){
    case base+'state': return response({authenticated:true,csrf:'test-only',username:n===options.switchAt?'changed':user})
    case base+'core/tasks/history':return response({scope:options.scopeAt===n?'other':owner})
    case base+'browser/binding':return response({ok:n!==options.denyAt})
    case agent+'auth/home':return response({ok:true,signed_in:true})
    case agent+'status':return response({ok:true,signed_in:true,remaining:options.empty?0:1,subject})
    case agent+'chat':
       if(options.lost)throw Error('offline')
       return response({ok:true,id:options.badReceipt?'other':id})
    case agent+'history':return response({ok:true,tasks:options.rows||[task]})
    default:throw Error('unexpected path')
   }
 }
 const fn=vm.runInNewContext(source,{fetch,location:{href:options.href||'https://luchone.com/home/api/state'},
     TextEncoder,AbortController,setTimeout,clearTimeout})
 return {run:patch=>fn({...op,...patch}),calls,asked:()=>calls.filter(c=>c.path===agent+'chat').length}
}
test("a confirmed question uses Agent once, never task submission",async()=>{
 const c=fixture(),r=await c.run()
 assert.equal(r.state,"verified");assert.equal(r.rows[0].result,task.answer)
 assert.equal(r.rows[0].id,'agent:'+id);assert.equal(r.rows[0].state,"ANSWER")
 assert.equal(c.asked(),1)
 assert.deepEqual(c.calls.find(x=>x.path===agent+'chat').body,{channel:'web',expected_subject:subject,id,text,lang:'ru'})
 assert.ok(!c.calls.some(x=>x.path.endsWith('tasks/submit')))
 for(const {path,config} of c.calls){
   assert.equal(config.credentials,'same-origin');assert.equal(config.redirect,'error');assert.equal(config.cache,'no-store')
   if(path===base+'browser/binding')assert.equal(config.headers['X-LUCH-Browser-Subject'],subject)
   if(path===base+'core/tasks/history')assert.equal(config.headers['X-LUCH-CSRF'],'test-only')
 }
 assert.ok(!JSON.stringify(r).includes('test-only'))
})
test("lost receipt recovers only by the original result id",async()=>{
 const c=fixture({lost:true});const first=await c.run()
 assert.equal(first.state,"unknown");assert.equal(first.notSent,false)
 for(let i=0;i<2;i++)assert.equal((await c.run({kind:"read"})).rows[0].result,task.answer)
 assert.equal(c.asked(),1)
 assert.deepEqual(c.calls.filter(x=>x.path===agent+'history').map(x=>x.body.result_id),[id,id])
})
test("invalid inputs, account, binding, budget and wrong origin never send",async()=>{
 for(const a of [{empty:true},{scopeAt:1},{switchAt:1},{switchAt:2},{denyAt:1},{href:'https://example.invalid/home/api/state'}]){
   const c=fixture(a);const r=await c.run()
   assert.equal(c.asked(),0);assert.ok(!r?.rows)
   if(a.empty)assert.equal(r.state,'budget')
 }
 for(const patch of [{owner:'other'},{id:'invalid'},{text:' '},{text:'я'.repeat(2049)},{kind:'submit'}]){
   const c=fixture();assert.ok(!(await c.run(patch))?.rows);assert.equal(c.asked(),0)
 }
})
test("mismatched or multiple replies and account changes cannot disclose answers",async()=>{
 for(const a of [{scopeAt:2},{switchAt:3},{denyAt:2},{badReceipt:true},{rows:[task,task]},
      ...[{id:'other'},{channel:'telegram'},{subject:'other'},{question:'different'}].map(p=>({rows:[{...task,...p}]}))]){
    const c=fixture(a);const r=await c.run()
    assert.equal(c.asked(),1);assert.ok(!r.rows);assert.equal(r.notSent,false)
 }
})
test("reading pending, missing and incomplete answers never repeats a charge",async()=>{
 for(const rows of [[],[{...task,state:'PROCESSING'}],[{...task,state:'INCOMPLETE'}]]){
   const c=fixture({rows});const r=await c.run({kind:'read'})
   assert.equal(c.asked(),0);assert.ok(!r.rows[0]?.result)
 }
})
