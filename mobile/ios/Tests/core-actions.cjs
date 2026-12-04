// Run on a machine with Swift and Node: swiftc Sources/RoutePolicy.swift Tests/ActionScripts/main.swift -o /tmp/luch-actions; /tmp/luch-actions | node Tests/core-actions.cjs
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');let count=0;
const scripts=JSON.parse(fs.readFileSync(0,'utf8'));
for(const id of ['home-core-read','home-core-jobs-refresh']){
 const script=scripts[id]; assert.ok(script);
 for(const c of [{name:'visible',clicks:1},{name:'navigate',hidden:true,clicks:1,navClicks:1},{name:'guest',hidden:true,noNav:true,clicks:0},{name:'disabled',disabled:true,clicks:0},{name:'hidden control',buttonHidden:true,clicks:0},{name:'unrelated control',foreign:true,clicks:0},{name:'no control',missing:true,clicks:0},{name:'navigation not ready',hidden:true,noReveal:true,clicks:0,navClicks:1}]){
  let clicks=0,navClicks=0;
  const pane={hidden:!!c.hidden,closest(){return this.hidden?this:null},getClientRects(){return this.hidden?[]:[1]},contains(){return !c.foreign}};
  const nav={closest(){return null},getClientRects(){return [1]},click(){navClicks++;if(!c.noReveal)pane.hidden=false}};
  const button={disabled:!!c.disabled,closest(){return c.buttonHidden||pane.hidden?this:null},getClientRects(){return [1]},click(){clicks++}};
  const document={querySelector:s=>s==='[data-page="assistants"]'?pane:null,querySelectorAll:s=>s==='button[data-go="assistants"]'&&!c.noNav?[nav]:[],getElementById:x=>x===id&&!c.missing?button:null};
  assert.equal(vm.runInNewContext(script,{document}),c.clicks?'activated':'unavailable');assert.equal(clicks,c.clicks);assert.equal(navClicks,c.navClicks||0);count++;
 }
}
console.log(count+'/'+count+' generated action-script cases passed');

for(const c of [{name:'ready',ok:true},{name:'unpaired',hidden:true},{name:'busy',disabled:true},{name:'wrong type',type:'text'},{name:'foreign button',foreign:true},{name:'absent',missing:true}]){
 let scrolls=0,clicks=0;
 const card={closest(){return c.hidden?this:null},getClientRects(){return c.hidden?[]:[1]},contains(x){return !c.foreign||x===input},scrollIntoView(){scrolls++}};
 const input={type:c.type||'file',closest(){return c.hidden?card:null},getClientRects(){return [1]},click(){clicks++}};
 const button={disabled:!!c.disabled,closest(){return null},getClientRects(){return [1]},click(){clicks++}};
 const document={getElementById:id=>({quickMediaCard:card,quickFiles:c.missing?null:input,quickSync:button})[id]};
 assert.equal(vm.runInNewContext(scripts.media,{document}),!!c.ok,c.name);assert.equal(scrolls,c.ok?1:0);assert.equal(clicks,0);count++;
}
for(const c of [{name:'ready',ok:true},{name:'navigate',hidden:true,ok:true,navs:1},{name:'signed out',hidden:true,noNav:true},{name:'busy',disabled:true},{name:'foreign form',foreign:true},{name:'foreign input',foreignInput:true},{name:'hidden form',formHidden:true},{name:'not revealed',hidden:true,noReveal:true,navs:1}]){
 let clicks=0,navs=0,inputs=0;
 const pane={hidden:!!c.hidden,closest(){return this.hidden?this:null},getClientRects(){return this.hidden?[]:[1]},contains(){return !c.foreign}};
 const nav={closest(){return null},getClientRects(){return [1]},click(){navs++;if(!c.noReveal)pane.hidden=false}};
 const form={hidden:!!c.formHidden,closest(){return this.hidden||pane.hidden?this:null},getClientRects(){return [1]},contains(x){return !c.foreignInput||x!==input}};
 const input={value:'old',closest(){return null},getClientRects(){return [1]},dispatchEvent(){inputs++}};
 const button={disabled:!!c.disabled,closest(){return null},getClientRects(){return [1]},click(){clicks++}};
 const document={querySelector:s=>s==='[data-page="assistants"]'?pane:null,querySelectorAll:()=>c.noNav?[]:[nav],getElementById:id=>({'home-core-artifact':form,'home-core-artifact-id':input,'home-core-artifact-download':button})[id]};
 assert.equal(vm.runInNewContext(scripts.artifact,{document,Event:class{}}),!!c.ok,c.name);assert.equal(clicks,c.ok?1:0);assert.equal(navs,c.navs||0);
 assert.equal(input.value,c.ok?'00112233-4455-6677-8899-aabbccddeeff':'old');count++;
}
console.log(count+'/'+count+' total generated action-script cases passed');
