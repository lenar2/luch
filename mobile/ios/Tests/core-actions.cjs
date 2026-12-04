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
