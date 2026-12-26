// Run against exactly the file packaged by either client. A foreground read
// must never call submit, modify a grant, or pick a nearby goal instead.
const vm=require('node:vm'),assert=require('node:assert/strict'),test=require('node:test');
const src=require('node:fs').readFileSync(process.argv[2]||__dirname+'/../Resources/HomeContinuity.js','utf8');
const focus='10fcb36e-4982-4191-9875-4baaf54e72d8',scope='example';
const selected={id:focus,intent:'original',state:'VERIFIED',revision:'3',surface:'telegram',result:'revised'};
const nearby={...selected,id:'f'+focus.slice(1),intent:'not selected'};
async function run({tasks=[nearby],exact=selected,gate={connected:true},page=[],swap=false,op={},identityChange=false}={}){
 let calls=[],states=0;
 const fetch=async (url,options)=>{
   let q=options.body?JSON.parse(options.body):{};
   const resource=url.split('/api/')[1];calls.push(q.view||resource);
   const reply=obj=>({ok:true,json:async()=>obj});
   if(resource==='state')return reply({authenticated:true,username:identityChange&&states++?'B':'A',csrf:'fixture'});
   if(resource!=='core/tasks/history')throw Error('unexpected write');
   if(q.view==='workspace-task'){
      assert.equal(q.id,focus);return reply({scope:swap?'new':scope,task:exact})
   }
   if(q.view==='workspace-history')return reply(typeof page==='function' ? page(q.cursor) : {scope,tasks:page});
   return reply({scope,tasks,workspace_history:true,task_gate:gate,available:false})
 };
 const fn=vm.runInNewContext(src,{location:{href:'https://luchone.com/home/api/state'},fetch,AbortController,setTimeout,clearTimeout,TextEncoder});
 const r=await fn({kind:'refresh',focus,scope,...op});
 assert.ok(calls.every(c=>['state','core/tasks/history','workspace-task','workspace-history'].includes(c)));
 return {r,calls}
}
test('return beyond first page reads original Telegram ID and latest result once',async()=>{
 const {r,calls}=await run();assert.equal(r.resume,focus);assert.equal(r.items.find(x=>x.id===focus).result,'revised');
 assert.equal(calls.filter(x=>x==='workspace-task').length,1)
});
test('recent or paged goal reuses one row without an extra lookup',async()=>{
 for(const option of [{tasks:[selected],page:[selected]},{page:[selected]}]){
 const {r,calls}=await run(option);assert.equal(r.resume,focus);assert.equal(r.items.filter(x=>x.id===focus).length,1);assert.ok(!calls.includes('workspace-task'))
 }
});
test('checking status keeps the second page and refreshes its neighbours with new cursors',async()=>{
 const item={...selected,id:'3'+focus.slice(1),intent:'another match'};
 const op={user:'A',pageCount:2};
 const cursor={v:'latest',position:1}, tail={v:'latest',position:2};
 const page=x=>x ? {scope,snapshot:x.v,tasks:[selected,item],next_cursor:tail} :
                    {scope,snapshot:cursor.v,tasks:[nearby],next_cursor:cursor};
 const {r,calls}=await run({op,page});
 assert.equal(r.status,'ready');
 assert.equal(r.resume,focus);
 assert.equal(r.items.length,3);
 assert.equal(r.consumed[0],JSON.stringify(cursor));
 assert.equal(r.cursor,JSON.stringify(tail));
 assert.equal(calls.filter(x=>x==='workspace-history').length,2);
 assert.ok(!calls.includes('workspace-task'));
 for (let bad of [{snapshot:'changed'},{next_cursor:cursor},{scope:'other'}]){
  let out=await run({op,page:x=>x?{...page(x),...bad}:page(x)});
  assert.equal(out.r.status,bad.scope?'changed':'conflict');
  assert.equal(out.r.items,undefined)
 }
 const shortened=await run({op,page:[],exact:null});
 assert.equal(shortened.r.resume,'');
 assert.equal(shortened.r.consumed.length,0);
 assert.equal(shortened.r.items.length,1);
 const invalid=await run({op:{...op,user:'other'},page});
 assert.equal(invalid.r.status,'changed');
 assert.equal(invalid.calls.includes('workspace-history'),false);
});
test('removed goal never selects another item or resurrects the old value',async()=>{
 for(const exact of [null,{...selected,state:'DELETED'},{...selected,tombstone:true}]){
 const {r}=await run({exact});assert.equal(r.resume,'');assert.ok(r.removed.includes(focus));assert.equal(r.items.length,1)
 }
});
test('changed owner, malformed selection and wrong reply do not show results',async()=>{
 for(const args of [{swap:true},{op:{scope:''}},{op:{scope:'other'}},{op:{focus:'chat:123'}},{identityChange:true},{exact:nearby}]){
 const {r}=await run(args);assert.ok(['conflict','changed'].includes(r.status));assert.equal(r.items,undefined)
 }
});
test('gate identifies disabled vs unlinked and never invokes reauthorization',async()=>{
 for(const [gate,expected] of [[{connected:true,blocked:{task_status:'disabled'}},'disabled'],[{connected:false},'unlinked'],[{connected:true,blocked:{task_submit:'missing'}},'unavailable']]){
 const {r}=await run({gate});assert.equal(r.gate,expected);assert.equal(r.canSend,false);assert.equal(r.resume,focus)
 }
})

test('a late 400 after acceptance never releases the original ID',async()=>{
 for(const phase of ['submit','workspace-task','last-state']){
  let sent=0,fail=true
  const fetch=async(url,o)=>{
   const q=JSON.parse(o.body||'{}'),path=url.split('/api/')[1]
   const json=(obj,status=200)=>({ok:status<300,status,json:async()=>obj})
   if(path==='state')return fail&&sent&&phase==='last-state'?json({},400):json({username:'A',csrf:'fixture',authenticated:true})
   if(path==='core/tasks/submit'){sent++; return phase==='submit'?json({},400):json({scope,id:focus,ok:true},202)}
   if(q.view==='workspace-task')return fail&&phase==='workspace-task'?json({},400):json({scope,task:selected})
   return json({scope,tasks:[],available:true})
  };
  const fn=vm.runInNewContext(src,{location:{href:'https://luchone.com/home/api/state'},fetch,AbortController,setTimeout,clearTimeout,TextEncoder});
  const op={scope,id:focus,text:selected.intent}
  const out=await fn({...op,kind:'send'})
  assert.equal(out.status,phase==='submit'?'invalid':'unknown')
  if(phase!=='submit'){
    fail=false;assert.equal((await fn({...op,kind:'resolve'})).focus,focus)
  }
  assert.equal(sent,1)
 }
})

