const fs=require('node:fs'),vm=require('node:vm'),test=require('node:test'),assert=require('node:assert/strict')
const text=fs.readFileSync(process.argv[2],"utf8")
const src=text.slice(text.indexOf('  async function load(reason="")'),text.indexOf('  async function save(name,wanted)'))+
          text.match(/  async function save\(name,wanted\) \{[\s\S]*?\n  \}/)[0]
async function run({error,actual=true,linked=true,rotate=false}={}){
 let writes=0,reads=0,events=0
 const state=(revision,enabled)=>({revision,tools:[{name:"task_status",enabled}]})
 const ctx={signed:true,snapshot:state(12,false),busy:false,epoch:1,notice:"",link:null,paint(){},valid:()=>true,Event,
  window:{dispatchEvent(){events++}},root:{dispatchEvent(){}},
  request:async(path,q)=>{
   if(q){writes++;assert.equal(q.revision,12);assert.equal(q.enabled.task_status,true)
    if(rotate)ctx.epoch++
    if(error)throw {status:error}
    return state(13,actual)}
   if(path==="core-settings-link")return {stage:linked?"LINKED":"UNLINKED"}
   reads++;return state(13,actual)
  }}
 await vm.runInNewContext(src+'\nsave("task_status",true)',ctx)
 return {writes,reads,events,notice:ctx.notice}
}
test("one explicit change and one catalogue invalidation",async()=>{
 assert.deepEqual(await run(),{writes:1,reads:0,events:1,notice:"saved"})
})
test("conflicting preference or lost response read back once without a second change",async()=>{
 for(const error of [409,503]){
  const r=await run({error,actual:false});assert.equal(r.writes,1);assert.equal(r.reads,1)
  assert.equal(r.notice,error===409?"conflict":"unknown")
  const same=await run({error});assert.equal(same.writes,1);assert.equal(same.notice,"connected")
 }
})
test("no settings request for a missing link, no late notification for another identity",async()=>{
 assert.equal((await run({error:409,linked:false})).reads,0)
 assert.equal((await run({rotate:true})).events,0)
})
