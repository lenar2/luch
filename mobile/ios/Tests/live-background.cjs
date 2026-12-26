// Pass the shared Live client asset. This test never opens a microphone or a paid provider.
const vm=require("node:vm"),fs=require("node:fs"),test=require("node:test"),assert=require("node:assert/strict")
const src=fs.readFileSync(process.argv[2],"utf8")
const Live=vm.runInNewContext(src.slice(src.indexOf("class Live"),src.indexOf("window.LUCHLive="))+"\nLive",
  {clearInterval,document:{activeElement:null}})
function setup(){
 let owner="A",stopped=0,files=1,closes=0
 const ui={reviewing:()=>true,status:{},files:{replaceChildren(){files=0}},start:{},voice:{},stop:{}}
 const host={lang:()=>"en",canKeepShownFiles:id=>id===owner}
 const live=new Live(host,ui)
 Object.assign(live,{active:true,identity:"A",early:new Set(),stream:{getTracks:()=>[{stop(){stopped++}}]},
  dc:{close(){closes++}},pc:{close(){closes++}}})
 return {live,state:()=>({owner,stopped,files,closes}),switch(){owner="B"}}
}
test("native background and visibilitychange close capture once and keep the verified file review",()=>{
 const a=setup()
 a.live.stop(undefined,true);a.live.stop(undefined,true)
 assert.deepEqual(a.state(),{owner:"A",stopped:1,files:1,closes:2})
 assert.equal(a.live.active,false)
 a.live.stop();assert.equal(a.state().files,0)
})
test("owner change invalidates a file whether it happens before or after background",()=>{
 for(const late of [false,true]){
  const a=setup()
  if(!late)a.switch()
  a.live.stop(undefined,true)
  if(late){a.switch();a.live.recheckRetainedFiles()}
  assert.deepEqual(a.state(),{owner:"B",stopped:1,files:0,closes:2})
 }
})
