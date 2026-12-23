const fs=require("node:fs"),vm=require("node:vm"),test=require("node:test"),assert=require("node:assert/strict")
const src=fs.readFileSync(process.argv[2],"utf8")
const id="42763bc7-38dc-4c62-974f-bb46708335e7",scope="local-a",text="one list"
const intent={id,scope,text}
const wait=()=>new Promise(resolve=>setImmediate(resolve))
class Box extends Map {
 get length(){return this.size} key(i){return [...this.keys()][i]}
 getItem(k){return this.get(k)??null} setItem(k,v){this.set(k,v)} removeItem(k){this.delete(k)}
}
function ui({pending,ready=false,stored,switched,fail}={}){
 const window={localStorage:new Box,sessionStorage:new Box,addEventListener(k,f){this[k]=f}}
 const key="luch.home.recovery."+scope+"."+id
 if(pending)window.localStorage.setItem(key,JSON.stringify(intent))
 const nodes=new Map
 function node(k){
  if(!nodes.has(k))nodes.set(k,{value:"",replaceChildren(){},addEventListener(name,fn){this[name]=fn}})
  return nodes.get(k)
 }
 const document={visibilityState:"visible",getElementById:node}
 const el=k=>node("core-task-"+k)
 let accountScope=scope
 const sent=[],reads=[],actions=[]
 const request=async (path,query)=>{
  if(path==="core/tasks/submit"){
   sent.push(query)
   if(fail)throw Error("transport")
   return {ok:true,id,scope}
  }
  assert.equal(path,"core/tasks/history")
  reads.push(query.view||"feed")
  if(query.view==="task-availability"){ready=true;return {scope}}
  if(query.view==="workspace-task")return {scope:switched?"other":scope,task:stored||null}
  return {scope:accountScope,tasks:[],available:ready,task_gate:{connected:true,blocked:ready?{}:{task_submit:"unconfirmed"}}}
 }
 vm.runInNewContext(src,{window,document,sessionStorage:window.sessionStorage,TextEncoder,crypto:{randomUUID:()=>id},
  setTimeout:()=>0,clearTimeout(){}})
 const panel=window.createHomeRecoveryTasks(request,(en,ru)=>ru,()=>"user",
   {selected:()=>null,openTask:id=>actions.push(id),update(){}})
 panel.sync({session_ready:true})
 return {window,el,reads,sent,actions,key,
  async change(s){accountScope=s;window.focus();await wait()},
  input(v){el("lines").value=v;el("lines").input()},
  async click(){el("form").submit({preventDefault(){}});await wait()},
  async restored(){ready=true;window.focus();await wait()}}
}
test("connected 74/77 keeps editor; check never sends or starts consent; explicit Start sends once",async()=>{
 const v=ui();await wait()
 assert.equal(v.el("lines").disabled,false)
 assert.equal(v.el("submit").textContent,"Проверить снова")
 assert.match(v.el("status").textContent,/Отправка недоступна/)
 v.input(text);await v.click()
 assert.equal(v.sent.length,0);assert.equal(v.el("lines").value,text)
 assert.equal(v.el("submit").textContent,"Начать")
 assert.ok(v.reads.includes("task-availability"))
 await v.click();assert.equal(v.sent.length,1);assert.equal(v.sent[0].text,text)
 assert.equal(v.actions[0],id)
})
test("prior pending intent is resolved by ID on focus; restoring grants is not a request",async()=>{
 const v=ui({pending:true});await wait();await v.restored()
 v.window.online();await wait()
 assert.equal(v.sent.length,0);assert.equal(v.el("lines").value,text)
 await v.click()
 assert.equal(v.sent.length,1);assert.equal(v.sent[0].id,id);assert.equal(v.sent[0].text,text)
})
test("exact receipt outside the first page never creates a second effect",async()=>{
 const v=ui({pending:true,ready:true,stored:{id,intent:text,state:"VERIFIED"}})
 await wait();assert.equal(v.sent.length,0);assert.equal(v.actions[0],id)
 assert.equal(v.window.localStorage.has(v.key),false)
})
test("scope switch, stale text or lost acknowledgement cannot be blindly retried",async()=>{
 for(const data of [{switched:true},{stored:{id,intent:"changed"}},{fail:true}]){
  const v=ui({ready:true,pending:true,...data});await wait();await v.click()
  v.window.online();await wait();await v.restored()
  assert.equal(v.sent.length,data.fail?1:0);assert.equal(v.actions.length,0)
  assert.ok(v.window.localStorage.has(v.key))
 }
})
test("another tab's pending text never replaces the local draft on A to B to A",async()=>{
 const v=ui({ready:true});await wait()
 v.input("my working draft")
 v.window.localStorage.setItem(v.key,JSON.stringify(intent))
 v.window.storage({key:v.key});await wait()
 assert.equal(v.el("lines").value,text)
 await v.change("other")
 assert.equal(v.el("lines").value,"")
 v.window.localStorage.removeItem(v.key)
 await v.change(scope)
 assert.equal(v.el("lines").value,"my working draft")
 assert.equal(v.sent.length,0)
})
