// Generate scripts using Tests/ActionScripts/main.swift; pipe its JSON here.
// Independent DOM fixture of the exact existing Home IDs. No network or provider operation.
const assert=require('node:assert/strict'), vm=require('node:vm'), fs=require('node:fs');
const scripts=JSON.parse(process.argv.length>1&&process.argv[1].startsWith('{')?process.argv.slice(1).join(''):fs.readFileSync(0,'utf8'));
let passed=0;
function run(name,{paneVisible=true,targetVisible=true,targetInPane=true,panelVisible=true,guest=false,navAvailable=true,expected,scroll,navCount=0,script='saved-files'}){
  const events=[];
  function el(id,hidden=false,inPane=true){return {id,hidden,disabled:false,inPane,closest(){return this.hidden?{}:null},getClientRects(){return this.hidden?[]:[{}]},scrollIntoView(){events.push('scroll:'+id)},click(){events.push('unexpected-click:'+id)}}}
  const pane=el('assistants',!paneVisible);
  pane.contains=x=>x?.inPane===true;
  const target=el('home-core-jobs-refresh',!targetVisible,targetInPane);
  const panel=el('home-core-panel',!panelVisible);
  const chat=el('account-chat-panel');
  const workspace=el('workspace',guest);
  const google=el('google-signin',!guest);
  const nav=el('nav-assistants',true);
  nav.classList={contains:x=>x==='nav-link'};
  nav.click=()=>{events.push('nav');pane.hidden=false};
  const ids={workspace,'google-signin':google,'home-core-jobs-refresh':target,'home-core-panel':panel,'account-chat-panel':chat};
  const document={getElementById:id=>ids[id]||null,querySelector:s=>s==='[data-page="assistants"]'?pane:null,querySelectorAll:s=>s==='button[data-go="assistants"]'&&navAvailable?[nav]:[]};
  const value=vm.runInNewContext(scripts[script],{document});
  assert.equal(value,expected,name);
  assert.deepEqual(events,[...Array(navCount).fill('nav'),...(scroll?['scroll:'+scroll]:[])],name);
  passed++;console.log('PASS '+name+' '+value+' '+events.join(','));
}
run('visible saved jobs',{expected:'ready',scroll:'home-core-jobs-refresh'});
run('collapsed mobile sidebar',{paneVisible:false,expected:'ready',scroll:'home-core-jobs-refresh',navCount:1});
run('unlinked or unavailable list',{targetVisible:false,expected:'section-only',scroll:'home-core-panel'});
run('foreign target cannot be focused',{targetInPane:false,expected:'section-only',scroll:'home-core-panel'});
run('both result and fallback hidden',{targetVisible:false,panelVisible:false,expected:'section-only'});
run('ordinary consent requires sign-in',{guest:true,expected:'signin'});
run('no navigation available',{paneVisible:false,navAvailable:false,expected:'unavailable'});
run('existing AI focus unchanged',{script:'conversation-section',expected:'ready',scroll:'account-chat-panel'});
console.log(passed+'/'+passed+' fixture cases, no download, read, send or task click');
