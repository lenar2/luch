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
    case base+'browser/binding':return {ok:false,status:403,json:async()=>({ok:false})}
    case base+'entitlements':
       return response({ok:n!==options.denyAt,account_id:n===options.accountAt?options.account:subject})
    case agent+'auth/home':return response({ok:true,signed_in:true})
    case agent+'status':return response({ok:true,signed_in:!options.missingSession||n>1,remaining:options.empty?0:1,subject})
    case agent+'chat':
       if(options.lost)throw Error('offline')
       if(options.denied)return response(options.denied)
       return response({ok:true,id:options.badReceipt?'other':id})
    case agent+'history':if(options.historyError)return response(options.historyError)
       return response({ok:true,tasks:options.historyAt?.(n)??options.rows??[task]})
    case agent+'result-ready':
       if(options.waitAt)return options.waitAt(config)
       return response({ok:true,ready:[id]})
    default:throw Error('unexpected path')
   }
 }
 const fn=vm.runInNewContext(source,{fetch,location:{href:options.href||'https://luchone.com/home/api/state'},
     TextEncoder,AbortController,setTimeout:options.timer||setTimeout,clearTimeout})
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
   assert.notEqual(path,base+'browser/binding')
   assert.equal(config.headers['X-LUCH-Browser-Subject'],undefined)
   if(path===base+'entitlements'){
     assert.equal(config.method||'GET','GET');assert.equal(config.body,undefined)
   }
   if(path===base+'core/tasks/history')assert.equal(config.headers['X-LUCH-CSRF'],'test-only')
 }
 assert.equal(c.calls.filter(x=>x.path===base+'entitlements').length,2)
 assert.ok(!JSON.stringify(r).includes('test-only'))
 assert.ok(!JSON.stringify(r).includes('account_id'))
 assert.ok(!JSON.stringify(r).includes(subject))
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
 for(const rows of [[],[{...task,state:'PROCESSING'}],[{...task,state:'INCOMPLETE',answer:''}]]){
   const c=fixture({rows});const r=await c.run({kind:'read'})
   assert.equal(c.asked(),0);assert.ok(!r.rows[0]?.result)
 }
})

test("missing, malformed or different Home identity cannot submit or read history",async()=>{
 for(const account of [undefined,null,12,'', 'other','binding ']){
   for(const kind of ['ask','read']){
     const c=fixture({accountAt:1,account}),r=await c.run({kind})
     assert.equal(r.state,'changed');assert.ok(!r.rows);assert.equal(c.asked(),0)
     assert.equal(c.calls.filter(x=>x.path===agent+'history').length,0)
     assert.equal(r.notSent,kind==='ask')
     assert.ok(!JSON.stringify(r).includes('account_id'))
   }
 }
})
test("Home identity changed after the reply hides it without replaying the question",async()=>{
 for(const kind of ['ask','read']){
   const c=fixture({accountAt:2,account:'other'}),r=await c.run({kind})
   assert.equal(r.state,'changed');assert.ok(!r.rows)
   assert.equal(c.asked(),kind==='ask'?1:0);assert.equal(r.notSent,false)
   assert.equal(c.calls.filter(x=>x.path===base+'entitlements').length,2)
   assert.ok(!JSON.stringify(r).includes('other'))
 }
})
test('a confirmed incomplete model response ends the request without exposing a service message',async()=>{
 for(const answer of ['Модель не вернула завершённого текстового ответа.',
                      'No completed text result was returned by the model.','']){
   for(const state of ['INCOMPLETE','COMPLETED']){
     const c=fixture({rows:[{...task,state,answer}]})
     const r=await c.run()
     assert.equal(r.state,'verified');assert.equal(r.rows[0].state,'UNAVAILABLE')
     assert.equal(r.rows[0].result,'');assert.equal(r.rows[0].title,text)
     assert.equal(r.rows[0].id,'agent:'+id)
     if(answer)assert.ok(!JSON.stringify(r).includes(answer))
     assert.equal(c.asked(),1)
     const checked=await c.run({kind:'read'})
     assert.equal(checked.rows[0].state,'UNAVAILABLE');assert.equal(c.asked(),1)
     assert.equal(c.calls.filter(x=>x.path===base+'entitlements').length,4)
   }
 }
})
test('unavailability cannot be attributed to a different owner or question',async()=>{
 const row={...task,state:'INCOMPLETE',answer:'No completed text result was returned by the model.'}
 for(const o of [{scopeAt:2},{accountAt:2,account:'other'},{switchAt:3},
                 {rows:[{...row,subject:'other'}]},{rows:[{...row,question:'changed'}]},{rows:[{...row,id:'other'}]}]){
   const c=fixture({rows:[row],...o}),r=await c.run()
   assert.ok(!r.rows);assert.equal(c.asked(),1);assert.notEqual(r.state,'budget')
 }
})
test('processing and empty history still wait, completed real answers are unchanged',async()=>{
 const c=fixture({rows:[{...task,state:'PROCESSING',answer:''}]})
 assert.equal((await c.run({kind:'read'})).rows[0].state,'PENDING')
 assert.equal(c.asked(),0)
 const missing=fixture({rows:[]})
 assert.equal((await missing.run({kind:'read'})).rows.length,0);assert.equal(missing.asked(),0)
 const valid=fixture({rows:[{...task,answer:'No completed text result was returned by the model. See the attached report.'}]})
 assert.equal((await valid.run({kind:'read'})).rows[0].state,'ANSWER')
})

test('a real incomplete reply is visible as a partial answer with no automatic follow-up',async()=>{
 for(const answer of ['Какой файл изменить?', 'Which file should I edit?', 'First part of a longer answer.']){
   const rows=[{...task,state:'INCOMPLETE',answer}]
   const c=fixture({rows})
   const r=await c.run()
   assert.equal(r.state,'verified');assert.equal(r.rows[0].state,'PARTIAL')
   assert.equal(r.rows[0].result,answer);assert.equal(r.rows[0].title,text)
   assert.equal(c.asked(),1)
   const read=await c.run({kind:'read'})
   assert.equal(read.rows[0].result,answer);assert.equal(read.rows[0].state,'PARTIAL')
   assert.equal(c.asked(),1);assert.ok(!c.calls.some(x=>x.path.endsWith('tasks/submit')))
   for(const option of [{switchAt:2},{accountAt:2,account:'other'},{scopeAt:2}]){
     const stale=fixture({rows,...option})
     const reply=await stale.run({kind:'read'})
     assert.ok(!reply.rows);assert.equal(stale.asked(),0)
   }
 }
})

// Run both packaged assets exactly as the Android history worker composes them.
const homeSource=fs.readFileSync(__dirname+"/app/src/mobile/assets/HomeContinuity.js","utf8")
const workspaceId="a1bdaffe-3abc-41a3-88f8-8499ebc54468"
async function library(options={}){
 const calls=[]
 const fetch=async (url,config)=>{
   const path=url.replace("https://luchone.com","")
   const body=JSON.parse(config.body||'{}')
   calls.push({path,body})
   const n=calls.filter(c=>c.path===path).length
   const response=data=>({ok:true,json:async()=>data})
   assert.equal(config.credentials,'same-origin')
   assert.equal(config.cache,'no-store')
   assert.equal(config.redirect,'error')
   switch(path){
    case base+'state':return response({authenticated:!options.guest,username:options.switchAt===n?'other':user,csrf:'test-only'})
    case base+'core/tasks/history':return response({scope:options.scopeAt===n?'other':owner,
        available:false,telegram_history_available:true,tasks:[{id:workspaceId,intent:"Альпы",state:"ACTIVE",surface:"telegram"}]})
    case base+'core/chats':case base+'core/native-jobs':return response({jobs:[]})
    case agent+'status':return response({ok:true,signed_in:!options.signedOut,subject,remaining:0})
    case base+'entitlements':return response({ok:true,account_id:options.accountAt===n?'other':subject})
    case agent+'history':
       if(options.offline)throw Error('offline')
       return response({ok:true,tasks:options.rows||[task]})
    default:throw Error('unexpected path')
   }
 }
 const fn=vm.runInNewContext(`(op=>(${homeSource})(op,(${source})))`,
   {fetch,location:{href:'https://luchone.com/home/api/state'},TextEncoder,AbortController,setTimeout,clearTimeout})
 const result=await fn({kind:'refresh',channels:true,...options.op})
 assert.ok(!calls.some(c=>[agent+'chat',agent+'auth/home',base+'core/tasks/submit'].includes(c.path)))
 assert.ok(!JSON.stringify(result).includes('test-only'))
 assert.ok(!JSON.stringify(result).includes(subject))
 return {calls,result}
}
test('native history displays verified browser answers together with CORE without spending or relinking',async()=>{
 const row={...task,created:123,revision:7}
 const {calls,result}=await library({rows:[row,row,{...row,channel:'telegram'}]})
 assert.equal(result.status,'ready')
 assert.equal(result.canSend,false)
 assert.equal(result.channels.agent,true)
 assert.equal(result.items.length,2)
 const answer=result.items.find(x=>x.source==='agent')
 assert.equal(answer.id,'agent:'+id)
 assert.equal(answer.result,task.answer)
 assert.equal(answer.version,'7')
 assert.equal(answer.updated,'123')
 assert.equal(result.items.filter(x=>x.source==='telegram').length,1)
 assert.deepEqual(calls.filter(c=>c.path===agent+'history').map(c=>c.body),[{channel:'web',expected_subject:subject}])
 assert.equal(calls.filter(c=>c.path===base+'core/tasks/history').length,2)
 assert.equal(calls.filter(c=>c.path===base+'entitlements').length,2)
})
test('unavailable Agent preserves verified tasks, and never shows mixed or ambiguous answers',async()=>{
 for(const option of [{offline:true},{signedOut:true},{accountAt:1},{accountAt:2},{rows:[{...task,subject:'other'}]},
      {rows:[task,{...task,answer:'changed'}]},{rows:[task,{...task,tombstone:true}]},
      {rows:[{...task,id:'bad'}]},{rows:[{...task,revision_id:'first'},{...task,revision_id:'last'}]}]){
   const {result}=await library(option)
   assert.equal(result.status,'ready')
   assert.equal(result.channels.agent,false)
   assert.equal(result.items.length,1)
   assert.equal(result.items[0].id,workspaceId)
   assert.ok(!JSON.stringify(result).includes(task.answer))
 }
})
test('Home account change during optional history invalidates all rows',async()=>{
 for(const option of [{scopeAt:2},{switchAt:2}]){
   const {result}=await library(option)
   assert.equal(result.status,'changed')
   assert.ok(!result.items)
 }
})
test('native history hides service placeholders, unfinished output and removed entries',async()=>{
 const {result}=await library({rows:[
   {...task,state:'INCOMPLETE',answer:'No completed text result was returned by the model.'},
   {...task,state:'INCOMPLETE',answer:'Уточните место',id:'B'.repeat(16)},
   {...task,state:'PROCESSING',id:'c'.repeat(32)},
   {...task,state:'DELETED',id:'d'.repeat(32)},
   {...task,tombstone:true,id:'e'.repeat(32)},
   {...task,state:'UNKNOWN',id:'f'.repeat(32)}
 ]})
 assert.equal(result.channels.agent,true)
 const found=result.items.filter(r=>r.source==='agent')
 assert.equal(found.length,4)
 assert.equal(found.find(x=>x.state==='PARTIAL').result,'Уточните место')
 for(const state of ['UNAVAILABLE','PENDING','UNKNOWN'])assert.equal(found.find(x=>x.state===state).result,'')
 assert.ok(!JSON.stringify(result).includes(task.answer))
})
test('no Agent projection on start, guest or another account',async()=>{
 for(const option of [{guest:true},{op:{channels:false}},{op:{knownUser:'other'}}]){
   const {calls}=await library(option)
   assert.ok(!calls.some(c=>c.path.startsWith(agent)))
 }
})

test('native history retains revision_id and a full page of more than 40 answers',async()=>{
 const rows=Array.from({length:52},(_,n)=>({...task,id:String(n).padStart(32,'0'),revision:1,revision_id:'v'+n}))
 const {result}=await library({rows})
 assert.equal(result.channels.agent,true)
 assert.equal(result.items.filter(x=>x.source==='agent').length,52)
 assert.equal(result.items.find(x=>x.id==='agent:'+rows.at(-1).id).version,'v51')
})
test('a removed single receipt cannot recover old answer text',async()=>{
 for(const patch of [{deleted:true},{tombstone:true},{state:'CLEARED'},{state:'DELETED'}]){
    const c=fixture({rows:[{...task,...patch}]})
    const r=await c.run({kind:'read'})
    assert.equal(r.state,'verified')
    assert.equal(r.rows.length,0)
    assert.deepEqual([...r.removed],['agent:'+id])
    assert.equal(c.asked(),0)
    assert.ok(!JSON.stringify(r).includes(task.answer))
 }
})

test('only explicit verified browser tombstones reach the Home removed set',async()=>{
 const marker={id,channel:'browser',subject,tombstone:true}
 const {result}=await library({rows:[marker,marker,{...marker,id:'e'.repeat(32),channel:'telegram'}]})
 assert.deepEqual([...result.removed],['agent:'+id])
 for(const options of [{rows:[]},{rows:[marker],accountAt:2},{rows:[{...marker,subject:'other'}]}]){
    const {result}=await library(options)
    assert.deepEqual([...result.removed],[])
 }
})

const speak={kind:'speak',version:'rev7'}
const audible={...task,revision_id:'rev7'}
test('manual speech checks the original receipt without relinking, charging, or transmitting the answer',async()=>{
 const c=fixture({empty:true,rows:[audible]})
 const r=await c.run(speak)
 assert.equal(r.state,'verified')
 assert.equal(r.rows[0].version,'rev7')
 assert.equal(r.rows[0].result,audible.answer)
 assert.deepEqual(c.calls.filter(x=>x.path===agent+'history').map(x=>x.body),
   [{channel:'web',expected_subject:subject,result_id:id}])
 assert.equal(c.asked(),0)
 assert.ok(!c.calls.some(x=>x.path===agent+'auth/home'||x.path.endsWith('/submit')))
 assert.ok(!JSON.stringify(c.calls).includes(audible.answer))
 assert.ok(!JSON.stringify(c.calls).includes(text))
})
test('voice history accepts an existing browser ID without casting it to a new mobile request',async()=>{
 const old='browser-turn_32050'
 const c=fixture({rows:[{...audible,id:old}]})
 const r=await c.run({...speak,id:old})
 assert.equal(r.rows[0].id,'agent:'+old)
 assert.equal(c.asked(),0)
 for(const patch of [{id:'wrong'},{text:''},{version:undefined},{version:7}]){
   const f=fixture({rows:[audible]})
   assert.ok(!(await f.run({...speak,...patch}))?.rows)
   assert.equal(f.calls.length,0)
 }
})
test('revoked, replaced, pending, partial or placeholder replies cannot be read aloud',async()=>{
 for(const patch of [{deleted:true},{tombstone:true},{state:'CLEARED'},{state:'DELETED'},
        {revision_id:'rev8'},{state:'PROCESSING'},{answer:''},{state:'INCOMPLETE'},
        {answer:'Модель не вернула завершённого текстового ответа.'},{question:'different'},
        {channel:'telegram'},{subject:'other'},{id:'different'}]) {
   const c=fixture({rows:[{...audible,...patch}]})
   const r=await c.run(speak)
   assert.ok(!r.rows?.length)
   assert.equal(c.asked(),0)
   assert.ok(!c.calls.some(x=>x.path===agent+'auth/home'))
 }
})
test('a passive speaker request checks identity on both sides of the read',async()=>{
 for(const opts of [{accountAt:1,account:'other'},{accountAt:2,account:'other'},
      {scopeAt:1},{scopeAt:2},{switchAt:1},{switchAt:2},{rows:[audible,audible]}]) {
    const c=fixture({rows:[audible],...opts})
    const r=await c.run(speak)
    assert.ok(!r.rows?.length)
    assert.equal(c.asked(),0)
 }
})
test('original, recovered and manually replayed answer keep the same version and body',async()=>{
 for(const patch of [{revision_id:'v5',revision:4,version:3},{revision:4},{version:3},{created:999}]) {
   const c=fixture({rows:[{...task,...patch}]})
   const first=(await c.run()).rows[0]
   assert.equal(first.version,String(patch.revision_id??patch.revision??patch.version??''))
   assert.deepEqual((await c.run({kind:'read'})).rows[0],first)
   assert.deepEqual((await c.run({...speak,version:first.version})).rows[0],first)
   assert.equal(c.asked(),1)
 }
})

// The worker receives short base64 pages. The wire format remains a single
// Agent chat body and the response must include the exact filename in its title.
function fileQuestion({name="Документ 1.pdf",input="  Что в файле?  ",bytes=Buffer.from("one file")}={}){
 const expected=(input.trim()?input.trim()+'\n':'')+'['+name+']'
 const parts=[]
 for(let i=0;i<bytes.length;i+=49152)parts.push(bytes.subarray(i,i+49152).toString('base64'))
 return {text:input,expected,filename:name,attachment:{name,size:bytes.length,parts}}
}
test("a single confirmed file, no caption or a trimmed caption, becomes one chat request",async()=>{
 for(const input of ["", "  ", "  Какой итог?  "]) {
   const q=fileQuestion({name:'Данные "Май".CSV',input})
   const c=fixture({rows:[{...task,question:q.expected}]})
   const r=await c.run(q)
   assert.equal(r.state,"verified");assert.equal(r.rows[0].title,q.expected)
   assert.equal(c.asked(),1)
   const {body}=c.calls.find(x=>x.path===agent+"chat")
   assert.deepEqual(body,{channel:"web",expected_subject:subject,id,text:input,lang:"ru",
       attachment:{name:q.filename,base64:Buffer.from("one file").toString("base64")}})
   assert.equal(q.attachment.parts.length,0)
   assert.equal(c.calls.filter(x=>x.body.attachment).length,1)
   assert.ok(!JSON.stringify(r).includes("base64"))
   assert.ok(!c.calls.some(x=>x.path.endsWith('tasks/submit')))
 }
})
test("attachment read after a lost response has no bytes, only the original ID and exact title",async()=>{
 const q=fileQuestion({input:""}),c=fixture({lost:true,rows:[{...task,question:q.expected}]})
 assert.equal((await c.run(q)).state,"unknown")
 const {attachment,...saved}=q
 for(let i=0;i<2;i++)assert.equal((await c.run({...saved,kind:"read"})).rows[0].result,task.answer)
 assert.equal(c.asked(),1)
 assert.deepEqual(c.calls.filter(x=>x.path===agent+"history").map(x=>x.body),
   Array(2).fill({channel:"web",expected_subject:subject,result_id:id}))
 for(const question of [text,"[Other.pdf]","detail\n"+q.expected]){
   const wrong=fixture({rows:[{...task,question}]})
   assert.equal((await wrong.run({...saved,kind:"read"})).rows,undefined)
   assert.equal(wrong.asked(),0)
 }
})
test("file-only voice playback checks the same title, never sends file data",async()=>{
 const q=fileQuestion({name:"Photo.jpg",input:""}),c=fixture({rows:[{...task,question:q.expected}]})
 const r=await c.run({kind:"speak",text:q.expected,version:""})
 assert.equal(r.rows[0].title,"[Photo.jpg]");assert.equal(c.asked(),0)
 assert.ok(!c.calls.some(x=>x.body.attachment||x.path===agent+"auth/home"))
})
test("a failed account check or exhausted balance before upload leaves every page unsent",async()=>{
 for(const options of [{accountAt:1,account:"different"},{scopeAt:1},{switchAt:2},{empty:true}]){
   const q=fileQuestion(),c=fixture(options),r=await c.run(q)
   assert.equal(r.notSent,true);assert.equal(c.asked(),0)
   assert.ok(!c.calls.some(x=>x.body.attachment))
 }
})
test("missing, malformed, oversized or wrong-file staging cannot send a text-only replacement",async()=>{
 const good=fileQuestion()
 for(const q of [
     {...good,attachment:undefined},{...good,filename:undefined},{...good,expected:text},
     {...good,attachment:{...good.attachment,name:'Other.pdf'}},
     {...good,attachment:{...good.attachment,size:123}},
     {...good,attachment:{...good.attachment,parts:["a+?="]}},
     {...good,attachment:{...good.attachment,parts:["YQ==","aGVsbG8="]}},
     {...good,attachment:{...good.attachment,parts:Array(428).fill('AAAA')}},
     {...good,kind:'read'},{...good,kind:'speak',version:''},
     fileQuestion({bytes:Buffer.alloc(0)}),
     ...[".jpg","bad.pdf ","bad\nname.txt","path/file.pdf","back\\slash.png","x.exe","a".repeat(157)+".pdf"]
       .map(name=>fileQuestion({name}))]){
   const c=fixture(),r=await c.run(q)
   assert.equal(r.state,'file');assert.equal(c.calls.length,0)
 }
})
test("20 MiB in 427 ordered pages fits the single existing 29 MiB JSON body, one more byte is rejected",async()=>{
 const bytes=Buffer.alloc(20*1024*1024+1)
 for(let i=0;i<bytes.length;i+=49152)bytes[i]=(i/49152)%256
 const q=fileQuestion({bytes:bytes.subarray(0,-1)})
 assert.equal(q.attachment.parts.length,427)
 assert.ok(q.attachment.parts.every(v=>v.length<=65536))
 const c=fixture({rows:[{...task,question:q.expected}]})
 const r=await c.run(q)
 assert.equal(r.state,'verified');assert.equal(c.asked(),1)
 const chat=c.calls.find(x=>x.path===agent+"chat")
 assert.ok(Buffer.byteLength(chat.config.body)<29*1024*1024)
 assert.ok(Buffer.from(chat.body.attachment.base64,"base64").equals(bytes.subarray(0,-1)))
 const tooLarge=fixture()
 assert.equal((await tooLarge.run(fileQuestion({bytes}))).state,"file")
 assert.equal(tooLarge.calls.length,0)
})
test("file recovery cannot restore or replace an Agent session, authenticated asks skip relinking",async()=>{
 const q=fileQuestion(),{attachment,...journal}=q
 for(const missingSession of [false,true]){
   const c=fixture({missingSession,rows:[{...task,question:q.expected}]})
   const result=await c.run({...journal,kind:"read"})
   assert.equal(result.state,missingSession?"session":"verified")
   assert.equal(c.calls.filter(x=>x.path===agent+"auth/home").length,0)
   assert.equal(c.asked(),0)
   const send=fixture({missingSession,rows:[{...task,question:q.expected}]})
   assert.equal((await send.run(fileQuestion())).state,"verified")
   assert.equal(send.calls.filter(x=>x.path===agent+"auth/home").length,missingSession?1:0)
   assert.equal(send.asked(),1)
 }
})

// A bounded ready hint only wakes up the next exact authenticated read.
const processing={...task,state:"PROCESSING",answer:"unverified"}
const afterFirst=first=>n=>n===1?first:[task]
const count=(c,name)=>c.calls.filter(x=>x.path===agent+name).length
test("late text and file answers complete without a second tap or a second chat",async()=>{
 for(const kind of ["ask","read"])for(const useFile of [false,true])for(const seen of [true,false]){
   const q=useFile?fileQuestion({input:"",name:"Фото.jpg"}):op
   const question=q.expected??q.text
   const request={...q,kind}
   if(kind==="read")delete request.attachment
   const c=fixture({empty:kind==="read",historyAt:n=>n===1?
    (seen?[{...processing,question}]:[]):[{...task,question,revision_id:'r7'}]})
   const r=await c.run(request)
   assert.equal(r.state,"verified")
   assert.equal(r.rows[0].state,"ANSWER")
   assert.equal(r.rows[0].result,task.answer)
   assert.equal(r.rows[0].version,"r7")
   assert.equal(c.asked(),kind==="ask"?1:0)
   assert.equal(count(c,'auth/home'),0)
   assert.equal(c.calls.filter(x=>x.body.attachment).length,useFile && kind==="ask"?1:0)
   assert.deepEqual(c.calls.filter(x=>x.path===agent+'result-ready').map(x=>x.body),
     [{channel:"web",ids:[id],expected_subject:subject}])
   assert.deepEqual(c.calls.filter(x=>x.path===agent+'history').map(x=>x.body),
     Array(2).fill({channel:"web",result_id:id,expected_subject:subject}))
 }
})
test("fast answers, partial results, withdrawals, playback and wrong receipts never wait",async()=>{
 for(const rows of [[task],[{...task,state:"INCOMPLETE"}],[{...task,state:"CLEARED"}],
     [{...processing,deleted:true}],[{...processing,tombstone:true}],[{...processing,id:"other"}],
     [{...processing,subject:"other"}],[{...processing,channel:"telegram"}],[{...processing,question:"other"}],
     [processing,processing],[{...processing,state:"UNKNOWN"}]]){
   const c=fixture({rows})
   await c.run()
   assert.equal(c.asked(),1)
   assert.equal(count(c,"result-ready"),0)
   assert.equal(count(c,"history"),1)
 }
 for(const rows of [[],[processing]]){
   const c=fixture({rows})
   await c.run(speak)
   assert.equal(count(c,"result-ready"),0)
   assert.equal(c.asked(),0)
 }
})
test("readiness hints, errors or expiry cannot supply the spoken answer",async()=>{
 for(const waitAt of [
   async()=>({ok:true,json:async()=>({ok:true,tasks:[{...task,answer:'not the answer'}]})}),
   async()=>({ok:false,status:404,json:async()=>({ok:false,error:"missing"})}),
   async()=>({ok:false,status:404,json:async()=>JSON.parse("<html>")}),
   async()=>{throw Error("network")},
   async config=>new Promise((_,reject)=>config.signal.addEventListener("abort",()=>reject(Error("timeout"))))]){
    const c=fixture({waitAt,historyAt:afterFirst([processing]),timer:(fn,ms)=>setTimeout(fn,ms===24000?1:ms)})
    const r=await c.run()
    assert.equal(r.rows[0].result,task.answer)
    assert.equal(count(c,'history'),2)
    assert.equal(c.asked(),1)
 }
 for(const rows of [[],[processing]]){
   const c=fixture({rows})
   const r=await c.run()
   assert.equal(count(c,"result-ready"),1)
   assert.equal(count(c,"history"),2)
   assert.ok(!r.rows[0]?.result)
   assert.equal(c.asked(),1)
 }
})
test("a denied notification with JSON, HTML or no body stops history checks and automatic recovery",async()=>{
 for(const status of [401,403])for(const kind of ["ask","read"])for(const body of ["", "<html>", '{"ok":false}']){
   const waitAt=async()=>({ok:false,status,json:async()=>JSON.parse(body)})
   const c=fixture({waitAt,historyAt:afterFirst([processing])}),r=await c.run({kind})
   assert.equal(r.state,"session")
   assert.equal(r.notSent,false)
   assert.equal(r.rows,undefined)
   assert.equal(count(c,"history"),1)
   assert.equal(count(c,"result-ready"),1)
   assert.equal(c.asked(),kind==="ask"?1:0)
   assert.equal(count(c,"auth/home"),0)
 }
})
test("failed identity checks during or after waiting cannot unlock an answer",async()=>{
 for(const extra of [{scopeAt:2},{switchAt:3},{switchAt:4},{accountAt:2,account:'other'},
       {waitAt:async()=>({ok:false,status:409,json:async()=>({ok:false,error:"account_mismatch"})})}]){
   const c=fixture({historyAt:afterFirst([processing]),...extra})
   const r=await c.run()
   assert.equal(r.rows,undefined)
   assert.equal(count(c,'result-ready'),1)
   assert.equal(c.asked(),1)
   assert.equal(count(c,'auth/home'),0)
 }
})
test("recovery checks the original user, title, channel and ID again after the hint",async()=>{
 for(const rows of [[{...task,question:'other'}],[{...task,subject:'other'}],[{...task,id:'other'}],
                     [{...task,channel:'telegram'}],[task,task]]){
   const c=fixture({historyAt:n=>n===1?[processing]:rows})
   const r=await c.run({kind:"read"})
   assert.equal(r.rows,undefined)
   assert.equal(c.asked(),0)
   assert.equal(count(c,'history'),2)
   assert.equal(count(c,'result-ready'),1)
   assert.equal(count(c,'auth/home'),0)
 }
})
test("late partial and empty replies stay silent and never submit an extra request",async()=>{
 for(const [row,expected] of [[{...task,state:'INCOMPLETE'},'PARTIAL'],[{...task,answer:''},'UNAVAILABLE']]){
   const c=fixture({historyAt:n=>n===1?[processing]:[row]})
   const r=await c.run()
   assert.equal(r.rows[0].state,expected)
   assert.equal(c.asked(),1)
   assert.equal(count(c,'history'),2)
 }
})
test("when credits change after preflight only an explicit refusal by this chat releases its ID",async()=>{
 const refusal={ok:false,error:"beta_budget",admitted:false,id,subject}
 for(const denied of [refusal,{ok:false,error:"beta_budget",admitted:false}]){
   const c=fixture({denied}),r=await c.run()
   assert.equal(r.state,"budget")
   assert.equal(r.notSent,true)
   assert.equal(c.asked(),1)
   assert.equal(count(c,'history'),0)
   assert.equal(count(c,'result-ready'),0)
 }
 for(const change of [{admitted:true},{admitted:undefined},{admitted:"false"},{id:"other"},
                       {subject:"other"},{error:"temporary_failure"}]){
   const c=fixture({denied:{...refusal,...change}}),r=await c.run()
   assert.equal(r.state,"unknown")
   assert.equal(r.notSent,false)
   assert.equal(c.asked(),1)
 }
 const c=fixture({historyError:refusal}),r=await c.run()
 assert.equal(r.state,"unknown")
 assert.equal(r.notSent,false)
 assert.equal(c.asked(),1)
})
