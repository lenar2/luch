// Synthetic DOM/API fixtures, exercising the exact Agent001 frontend block.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[2] || path.join(__dirname, '../frontend/app.js'), 'utf8');
const start = source.indexOf('let agentEpoch=');
const end = source.indexOf('\nlet coreEpoch=', start);
assert(start >= 0);
const block = source.slice(start, end < 0 ? undefined : end);
function node(){return {hidden:false,disabled:false,textContent:'',value:'',children:[],replaceChildren(){this.children=[]},append(x){this.children.push(x)},addEventListener(){}}}
async function check(lang, fixture){
  const nodes = new Map();
  const $ = id => { if (!nodes.has(id)) nodes.set(id,node()); return nodes.get(id); };
  const ctx = vm.createContext({lang,$,text:(id,t)=>{$(id).textContent=t},state:{authenticated:true,username:'owner'},document:{createElement:node},request:async()=>fixture,clearTimeout(){},setTimeout(){return 1}});
  vm.runInContext(block,ctx);
  await vm.runInContext('refreshAgent()',ctx);
  return $;
}
(async()=>{
  let count=0;
  for (const lang of ['en','ru']) {
    const make=(configured,status_configured,authorized,jobs=[])=>({configured,status_configured,authorized,jobs});
    let $=await check(lang,make(false,false,false));
    assert($('agent-send').disabled && $('agent-core-status').hidden && $('agent-grant').hidden && $('agent-revoke').hidden);count++;
    $=await check(lang,make(false,true,false));
    assert(!$('agent-grant').hidden && $('agent-core-status').hidden && $('agent-send').disabled);count++;
    $=await check(lang,make(false,true,true));
    assert($('agent-send').disabled && !$('agent-core-status').hidden && !$('agent-revoke').hidden && $('agent-grant').hidden);count++;
    $=await check(lang,make(true,false,true));
    assert(!$('agent-send').disabled && $('agent-core-status').hidden && !$('agent-revoke').hidden);count++;
    $=await check(lang,make(false,false,true,[{message:'status',state:'done',tool:'chat_bridge_status',receipt:{ready:false,request_id:'proof'}}]));
    assert($('agent-send').disabled && $('agent-core-status').hidden && !$('agent-revoke').hidden);
    assert.match($('agent-dialogue').children[0].textContent,/previous observations|предыдущие результаты/);
    assert.match($('agent-dialogue').children[2].textContent,/Observed route status|Наблюдавшийся статус/);count++;
    $=await check(lang,make(false,true,true,[{message:'status',state:'pending',tool:'chat_bridge_status'}]));
    assert($('agent-core-status').disabled && $('agent-send').disabled);
    assert.match($('agent-dialogue').children[2].textContent,/Checking route status|Проверяется статус/);count++;
  }
  console.log(JSON.stringify({status:'PASS',cases:count,synthetic_dom:true,real_browser:false}));
})().catch(e=>{console.error(e);process.exitCode=1});
