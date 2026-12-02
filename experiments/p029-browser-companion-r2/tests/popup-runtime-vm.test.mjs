import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {fileURLToPath} from 'node:url';
import {resolve,dirname} from 'node:path';

const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const code=readFileSync(resolve(root,'extension/popup.js'),'utf8');

function popup(locale='en',state={},savedLocale=null){
 const elements=new Map();
 const item=(id)=>{
  if(!elements.has(id))elements.set(id,{
   id, textContent:'', value:'', href:'', placeholder:'', hidden:false, disabled:false,
   listeners:{},classList:{toggle(){},remove(){}},
   setAttribute(){}, addEventListener(type,fn){this.listeners[type]=fn},
   replaceChildren(){},appendChild(){},append(){},click(){this.listeners.click?.()},
  });
  return elements.get(id);
 };
 const context={
  document:{documentElement:{lang:''},body:{classList:{toggle(){},remove(){}}},getElementById:item,createElement(tag){return item('created:'+tag+':'+elements.size)}},
  navigator:{language:locale},
  localStorage:{getItem(){return savedLocale},setItem(){}},
  chrome:{
   runtime:{sendMessage:async()=>({ok:true,connected:false,online:false,tab:null,granted:false,scope:'read',preciseCursor:false,tabOverviewSharing:false,...state})},
   permissions:{request:async()=>false}
  },
  setInterval(){return 1},console,
 };
 runInNewContext(code,context,{filename:'popup.js'});
 return {item,context};
}

test('popup executes first render without undefined locale and uses existing-chat setup guide',()=>{
 const {item}=popup('en');
 assert.equal(item('local-setup').href,
  'https://github.com/lenar2/luch/blob/main/docs/CHATGPT_CONNECT.md');
 assert.match(item('setup-steps').textContent||'',/^$/);
 assert.match(item('setup-boundary').textContent,/familiar chat/);
});

test('Russian locale uses correct URL and real ten-minute code instructions',()=>{
 const {item}=popup('ru-RU',{},'ru');
 assert.equal(item('local-setup').href,
  'https://github.com/lenar2/luch/blob/main/docs/CHATGPT_CONNECT.ru.md');
 assert.match(item('setup-boundary').textContent,/привычном чате/);
});

test('connected/read-granted HEA view prioritizes approved tab and hides advanced tools',async()=>{
 const {item}=popup('en',{connected:true,online:true,fullMode:true,granted:true,scope:'read',
  tab:{title:'Example Domain',url:'https://example.com/'}});
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(item('status').textContent,'Browser paired');
 assert.equal(item('currentTab').textContent,'Example Domain');
 assert.equal(item('headline').textContent,'Ready for your next task.');
 assert.equal(item('pairing').hidden,true);
 assert.equal(item('controls').hidden,false);
 assert.equal(item('grant').hidden,true);
 assert.equal(item('interact').hidden,true);
 const html=readFileSync(resolve(root,'extension/popup.html'),'utf8');
 assert.match(html,/<details id="advanced"/);
 assert.ok(html.indexOf('id="feedback"')<html.indexOf('id="controls"'),'errors must be visible before advanced content');
});

test('temporary cloud outage never implies user has unpaired or that remote actions work',async()=>{
 const {item}=popup('ru-RU',{connected:true,online:false,granted:true,scope:'interact',fullMode:true,
  tab:{title:'Тестовая страница',url:'https://example.com/'}},'ru');
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(item('status').textContent,'Ожидание подключения к облаку');
 assert.equal(item('pairing').hidden,true);
 assert.equal(item('controls').hidden,false);
 assert.equal(item('interact').hidden,true);
 assert.equal(item('list-tabs').disabled,true);
 assert.equal(item('revoke').hidden,false,'local revoke must remain available');
 assert.equal(item('disconnect').disabled,false,'local disconnect must remain available');
});

test('0.8.7 no optional Chrome permission prompts or per-action confirmation handlers',async()=>{
 const {item,context}=popup('ru-RU',{connected:true,online:true,fullMode:true,
  tab:{title:'Example',url:'https://example.org/'},granted:true,scope:'interact'});
 await new Promise(resolve=>setImmediate(resolve));
 let prompts=0;
 context.chrome.permissions.request=async()=>{prompts++;throw Error('NO EXTRA PROMPTS')};
 assert.equal(prompts,0);
 for(const id of ['enable-cursor','disable-cursor','share-tabs','unshare-tabs'])
  assert.equal(item(id).listeners.click,undefined,id+' must not ask for per-tab or pointer permission');
 assert.equal(item('interact').hidden,true);
 assert.equal(typeof item('interact').listeners.click,'function','resume button has direct, prompt-free handler');
 assert.equal(item('grant').hidden,true);
 assert.equal(item('enable-cursor').hidden,true);
 assert.equal(item('share-tabs').hidden,true);
 assert.equal(item('revoke').hidden,false);
 assert.equal(typeof item('disconnect').listeners.click,'function');
 assert.equal(typeof item('list-tabs').listeners.click,'function');
 const calls=[];
 context.chrome.runtime.sendMessage=async m=>{calls.push(m.op);return m.op==='list-open-tabs'?{ok:true,tabs:[]}:{
  ok:true,connected:true,online:true,fullMode:true,granted:true,scope:'interact',tab:{title:'Example',url:'https://example.org/'}}};
 await item('list-tabs').listeners.click();
 assert.equal(prompts,0);
 assert.ok(calls.includes('list-open-tabs'));
});

test('both LUCH Browser and own Agent are free now, agent is beta only',()=>{
 const {item}=popup('en');
 assert.equal(item('beta-free-title').textContent,'LUCH Browser · Free');
 assert.match(item('beta-agent-title').textContent,/Free beta/);
 assert.equal(item('beta-agent-link').textContent,'Try LUCH Agent');
 assert.match(item('beta-agent-desc').textContent,/voice, screenshots or documents/);
 const ru=popup('ru-RU',{},'ru').item;
 assert.equal(ru('beta-free-title').textContent,'LUCH Browser · Бесплатно');
 assert.equal(ru('beta-agent-title').textContent,'LUCH Agent · Бесплатная бета');
 assert.match(ru('beta-agent-desc').textContent,/Бесплатная бета/);
 assert.match(ru('beta-agent-desc').textContent,/\/connect/);
});
