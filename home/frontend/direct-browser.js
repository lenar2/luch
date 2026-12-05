/* LUCH Home: direct, account-scoped browser channel. No model or polling in input path. */
(()=>{
'use strict';
const $=id=>document.getElementById(id);
const panel=$('db-panel');if(!panel)return;
const canvas=$('db-frame'),ctx=canvas.getContext('2d',{alpha:false});
const base='/home/telegram/oauth/agent/personal/home-browser';
const auth='/home/telegram/oauth/agent/personal/api/auth/start';
const words={
 en:{title:'Your personal browser',intro:'Continue the same browser session on any connected device.',open:'Open browser',close:'Disconnect',connect:'Connect browser account',core:'Connect LUCH Core',idle:'Ready to connect',connecting:'Opening your browser…',ready:'Connected',disconnected:'Disconnected. Open to resume.',other:'Continued on another device.',unknown:'Connection interrupted; last action may have completed. Reconnect to see the page.',personal_sign_in_required:'Connect your existing LUCH browser account once.',home_core_unlinked:'Connect your LUCH Core account first.',home_sign_in_required:'Sign in to LUCH Home.',account_mismatch:'The two connected accounts do not match.',browser_unavailable:'The browser is temporarily unavailable.',home_binding_unavailable:'Cannot verify the account connection.',direct_stream_unavailable:'Direct streaming is not available for this browser profile.',oldProfile:'This existing profile uses the previous engine. Its data has been preserved.',revoked:'Browser access was revoked.',agent:'Give control to AI',human:'Take control',manual:'AI control is not enabled for this browser provider yet.',owned:'You control the browser',aiOwned:'AI controls the browser',url:'Search or enter an address',invalid_address:'Enter an HTTP or HTTPS address.',go:'Go',newTab:'New tab',back:'Back',forward:'Forward',reload:'Reload',input:'Type here on mobile',tab:'Tab',busy:'Working…',target_changed:'Page changed. Review the current frame.',control_changed:'Control has changed.',browser_operation_failed:'The browser action could not be completed.',last_tab:'Keep at least one tab open.',invalid_point:'Point outside the current page.'},
 ru:{title:'Ваш личный браузер',intro:'Продолжайте ту же браузерную сессию с любого подключённого устройства.',open:'Открыть браузер',close:'Отключиться',connect:'Подключить аккаунт браузера',core:'Подключить LUCH Core',idle:'Готов к подключению',connecting:'Открываем ваш браузер…',ready:'Подключено',disconnected:'Связь закрыта. Откройте браузер для продолжения.',other:'Работа продолжена на другом устройстве.',unknown:'Связь прервалась, последнее действие могло выполниться. Подключитесь, чтобы увидеть страницу.',personal_sign_in_required:'Один раз подключите существующий аккаунт браузера LUCH.',home_core_unlinked:'Сначала подключите аккаунт LUCH Core.',home_sign_in_required:'Войдите в LUCH Home.',account_mismatch:'Подключённые аккаунты не совпадают.',browser_unavailable:'Браузер временно недоступен.',home_binding_unavailable:'Не удалось подтвердить связь аккаунтов.',direct_stream_unavailable:'Прямая трансляция пока недоступна для этого профиля.',oldProfile:'Профиль работает на предыдущем движке. Его данные сохранены.',revoked:'Доступ к браузеру отозван.',agent:'Передать управление ИИ',human:'Взять управление',manual:'Управление ИИ для этого браузерного провайдера ещё не подключено.',owned:'Управляете вы',aiOwned:'Управляет ИИ',url:'Введите запрос или адрес',invalid_address:'Введите адрес HTTP или HTTPS.',go:'Перейти',newTab:'Новая вкладка',back:'Назад',forward:'Вперёд',reload:'Обновить',input:'Введите текст на телефоне',tab:'Вкладка',busy:'Выполняется…',target_changed:'Страница изменилась. Посмотрите на текущий кадр.',control_changed:'Управление изменилось.',browser_operation_failed:'Не удалось выполнить действие браузера.',last_tab:'Оставьте хотя бы одну вкладку.',invalid_point:'Точка за пределами текущей страницы.'}
};
let lang='en',signed=false,identity=null,socket=null,generation=0,st=null,displayed=null,manual=true,statusKey='idle',inFlight=null,pending=[],nextId=0,framePending=null,decoding=false,timer=null,gesture=null,composing=false,controlBusy=false,lastSize=null;
function address(value){
 const text=value.trim();
 if(!text||/\s/.test(text))return null;
 const hasScheme=/^https?:\/\//i.test(text);
 if(!hasScheme&&!/^(?:[^/:?#@]+\.)+[^/:?#@]+(?::\d+)?(?:[/?#].*)?$/u.test(text))return null;
 try{
  const url=new URL(hasScheme?text:'https://'+text);
  if((url.protocol==='http:'||url.protocol==='https:')&&!url.username&&!url.password)return url.href;
 }catch{}
 return null;
}
const entry=new URL(location.href);
let launchURL=entry.hash==='#browser'?address(entry.searchParams.get('url')||''):null;
let openOnEntry=entry.hash==='#browser';
function clearLaunch(){
 launchURL=null;
 const current=new URL(location.href);
 if(current.searchParams.has('url')){
  current.searchParams.delete('url');
  history.replaceState(history.state,'',current.pathname+current.search+current.hash);
 }
}
function visitLaunchURL(){
 if(!launchURL||location.hash!=='#browser'||!displayed||!st||st.mode!=='HUMAN')return;
 if(displayed.epoch!==st.epoch||displayed.tab!==st.tab||displayed.document!==st.document)return;
 if(st.url===launchURL||queue('navigate',{url:launchURL}))clearLaunch();
}
const tx=k=>words[lang]?.[k]||words.en[k]||words[lang].browser_operation_failed;
function status(k){statusKey=k;$('db-status').textContent=tx(k)}
function localize(){
 panel.querySelectorAll('[data-db-label]').forEach(el=>el.textContent=tx(el.dataset.dbLabel));
 panel.querySelectorAll('[data-db-title]').forEach(el=>{el.title=tx(el.dataset.dbTitle);el.setAttribute('aria-label',el.title)});
 $('db-address').placeholder=tx('url');$('db-address').setAttribute('aria-label',tx('url'));$('db-input').placeholder=tx('input');status(statusKey);renderState();
}
async function request(path,data){
 const r=await fetch(path,{method:'POST',credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 let out={};try{out=await r.json()}catch{}
 if(!r.ok||out.ok===false)throw Error(out.error||'browser_unavailable');return out
}
function resetFrame(){displayed=null;framePending=null;ctx.clearRect(0,0,canvas.width,canvas.height);$('db-live').hidden=true}
function stop(reason='disconnected'){
 generation++;const old=socket;socket=null;if(old)old.close();clearTimeout(timer);timer=null;
 inFlight=null;pending=[];st=null;controlBusy=false;lastSize=null;gesture=null;
 resetFrame();$('db-open').disabled=false;$('db-close').hidden=true;
 $('db-connect').hidden=reason!=='personal_sign_in_required';$('db-core').hidden=reason!=='home_core_unlinked';
 status(reason);renderState();
}
function renderState(){
 const can=!!(socket&&socket.readyState===1&&displayed&&st?.mode==='HUMAN'&&!controlBusy);
 panel.querySelectorAll('[data-db-human]').forEach(el=>el.disabled=!can);
 $('db-control').disabled=!st||!socket||!displayed||controlBusy||(st.mode==='HUMAN'&&manual);
 $('db-control').textContent=tx(st?.mode==='AGENT'?'human':'agent');
 $('db-owner').textContent=st?.mode==='AGENT'?tx('aiOwned'):st?tx('owned'):'';
 $('db-manual').hidden=!st||!manual;
 const tabs=$('db-tabs');tabs.replaceChildren();
 if(st?.tabs)st.tabs.forEach((t,i)=>{
  const item=document.createElement('span');item.className='db-tab';
  const select=document.createElement('button');select.type='button';select.textContent=tx('tab')+' '+(i+1);
  select.setAttribute('aria-selected',String(!!t.active));select.disabled=!can;select.onclick=()=>queue('tab.select',{target:t.id});
  const close=document.createElement('button');close.type='button';close.textContent='×';close.setAttribute('aria-label',tx('close')+' '+(i+1));close.disabled=!can||st.tabs.length===1;close.onclick=()=>queue('tab.close',{target:t.id});
  item.append(select,close);tabs.append(item)
 });
 if(st?.url&&document.activeElement!==$('db-address'))$('db-address').value=st.url==='about:blank'?'':st.url;
}
function applyState(m){
 if(!m.tab)return;
 if(st&&(m.epoch!==st.epoch||m.tab!==st.tab||m.document!==st.document)){
  pending=pending.filter(c=>c.epoch===m.epoch&&c.tab===m.tab&&c.document===m.document)
 }
 st={...st,...m};renderState();visitLaunchURL()
}
function pump(){
 if(inFlight||!pending.length||!socket||socket.readyState!==1||!st)return;
 const m=pending.shift();
 if(st.mode!=='HUMAN'||m.epoch!==st.epoch||m.tab!==st.tab||m.document!==st.document){pending=[];status('target_changed');return}
 m.id=String(++nextId);inFlight=m;socket.send(JSON.stringify(m));
 timer=setTimeout(()=>stop('unknown'),40000)
}
function queue(op,args={}){
 if(!socket||socket.readyState!==1||!st||st.mode!=='HUMAN'||!displayed||controlBusy)return;
 const target={epoch:st.epoch,tab:st.tab,document:st.document};
 if(displayed.tab!==target.tab||displayed.document!==target.document){status('target_changed');return}
 const prev=pending.at(-1);
 if(op==='input'&&prev?.op==='input'&&prev.tab===target.tab&&prev.document===target.document&&prev.text.length+args.text.length<=4096){prev.text+=args.text;return}
 if(op==='scroll'&&prev?.op==='scroll'&&prev.tab===target.tab&&prev.document===target.document&&Math.abs(prev.dy+args.dy)<=2000){prev.dy+=args.dy;return}
 pending.push({op,...args,...target});pump();return true;
}
async function decode(){
 if(decoding)return;
 decoding=true;
 try{
  while(framePending){
   const f=framePending;framePending=null;
   if(f.gen!==generation)continue;
   let image;
   try{image=await createImageBitmap(new Blob([f.jpeg],{type:'image/jpeg'}))}catch{
    const url=await new Promise((ok,fail)=>{const reader=new FileReader();reader.onload=()=>ok(reader.result);reader.onerror=fail;reader.readAsDataURL(new Blob([f.jpeg],{type:'image/jpeg'}))});
    image=await new Promise((ok,fail)=>{const i=new Image();i.onload=()=>ok(i);i.onerror=fail;i.src=url});
   }
   if(f.gen===generation&&socket?.readyState===1&&(!st||f.meta.tab===st.tab&&f.meta.epoch===st.epoch)){
    canvas.width=image.width;canvas.height=image.height;ctx.drawImage(image,0,0);
    const first=!displayed;displayed=f.meta;$('db-live').hidden=false;
    if(first){status('ready');renderState();requestAnimationFrame(resize)}
    visitLaunchURL();
    canvas.dispatchEvent(new CustomEvent('luch-frame',{detail:{seq:displayed.seq}}));
   }
   if(image.close)image.close()
  }
 }catch{if(socket)stop('browser_unavailable')}finally{decoding=false;if(framePending)void decode()}
}
function frame(buf,gen){
 if(!(buf instanceof ArrayBuffer)||buf.byteLength<12)return;
 const n=new DataView(buf).getUint32(0);
 if(n<2||n>4096||n+4>=buf.byteLength)return;
 let m;try{m=JSON.parse(new TextDecoder().decode(new Uint8Array(buf,4,n)))}catch{return}
 if(!Number.isFinite(m.width)||!Number.isFinite(m.height)||m.width<=0||m.height<=0||typeof m.tab!=='string'||typeof m.document!=='string')return;
 framePending={gen,meta:m,jpeg:buf.slice(4+n)};void decode();
}
async function start(){
 if(!signed||socket||$('db-open').disabled)return;
 const gen=++generation;$('db-open').disabled=true;$('db-connect').hidden=true;$('db-core').hidden=true;status('connecting');
 try{
  const s=await request(base+'/status',{});if(gen!==generation)return;
  manual=s.manual_only!==false;
  if(s.browser_engine!=='chromium'){stop('oldProfile');return}
  if(s.mode==='REVOKED'){stop('revoked');return}
  const u=new URL(base+'/ws',location.href);u.protocol=location.protocol==='https:'?'wss:':'ws:';
  const ws=new WebSocket(u);ws.binaryType='arraybuffer';socket=ws;
  $('db-close').hidden=false;
  ws.onmessage=e=>{
   if(gen!==generation||socket!==ws)return;
   if(typeof e.data!=='string'){frame(e.data,gen);return}
   let m;try{m=JSON.parse(e.data)}catch{return}
   if(m.type==='state'){applyState(m);return}
   if(m.id&&m.id===inFlight?.id){clearTimeout(timer);timer=null;inFlight=null;applyState(m);if(m.type==='error')status(m.error);else status('ready');pump()}
   else if(m.type==='error')stop(m.error||'browser_unavailable')
  };
  ws.onclose=e=>{if(gen===generation&&socket===ws)stop(inFlight?'unknown':e.code===4001?'other':e.code===4003?'revoked':displayed?'disconnected':'browser_unavailable')};
  ws.onerror=()=>{};
 }catch(e){if(gen===generation)stop(e.message)}
}
function resize(){
 if(!displayed||!st||st.mode!=='HUMAN'||!socket)return;
 const w=Math.min(1600,Math.max(320,Math.floor($('db-frame-wrap').clientWidth)));
 const h=Math.min(1200,Math.max(480,Math.floor(window.innerHeight*.65)));
 const key=w+'x'+h;if(key===lastSize)return;lastSize=key;
 if(w!==displayed.width||h!==displayed.height)queue('viewport',{width:w,height:h});
}
$('db-open').onclick=start;$('db-close').onclick=()=>stop(inFlight?'unknown':'disconnected');
$('db-connect').onclick=async()=>{
 try{
  const r=await request(auth,{mode:'login'}),u=new URL(r.auth_url,location.href);
  if(u.origin!==location.origin||!u.pathname.startsWith('/home/telegram/oauth/agent/personal/auth/'))throw Error('browser_unavailable');
  sessionStorage.setItem('luch-home-direct-return','1');location.assign(u.href)
 }catch(e){status(e.message)}
};
$('db-control').onclick=async()=>{
 if(!st||controlBusy)return;controlBusy=true;pending=[];renderState();
 try{const v=await request(base+'/control',{epoch:st.epoch,mode:st.mode==='AGENT'?'HUMAN':'AGENT'});if(st){st={...st,...v};pending=[];renderState();status('ready')}}catch(e){status(e.message)}finally{controlBusy=false;renderState()}
};
$('db-address-form').onsubmit=e=>{
 e.preventDefault();
 const text=$('db-address').value.trim();
 if(!text)return;
 clearLaunch();
 const url=address(text);
 if(url){queue('navigate',{url});canvas.focus();return}
 if(/^[a-z][a-z0-9+.-]*:\/\//i.test(text)||/^(?:javascript|data|file|mailto|about):/i.test(text)){
  status('invalid_address');return;
 }
 const site=location.hostname==='luch.lenarsalimov.ru'?'https://luchone.com':location.origin;
 const search=new URL('/search/',site);
 search.searchParams.set('q',text);
 search.searchParams.set('lang',lang);
 location.assign(search.href);
};
$('db-new-tab').onclick=()=>queue('tab.new');
for(const op of ['back','forward','reload'])$('db-'+op).onclick=()=>queue(op);
function point(e){
 const r=canvas.getBoundingClientRect();return {x:(e.clientX-r.left)*displayed.width/r.width,y:(e.clientY-r.top)*displayed.height/r.height,frameWidth:displayed.width,frameHeight:displayed.height}
}
canvas.addEventListener('pointerdown',e=>{if(!displayed||st?.mode!=='HUMAN')return;e.preventDefault();canvas.focus();gesture={id:e.pointerId,x:e.clientX,y:e.clientY,last:e.clientY,moved:false};try{canvas.setPointerCapture(e.pointerId)}catch{}});
canvas.addEventListener('pointermove',e=>{if(!gesture||gesture.id!==e.pointerId||e.pointerType==='mouse')return;if(Math.abs(e.clientY-gesture.y)>8||Math.abs(e.clientX-gesture.x)>8)gesture.moved=true;if(gesture.moved){const dy=(gesture.last-e.clientY)*displayed.height/canvas.getBoundingClientRect().height;gesture.last=e.clientY;if(Math.abs(dy)>=1)queue('scroll',{dy:Math.max(-2000,Math.min(2000,dy))})}});
canvas.addEventListener('pointerup',e=>{if(!gesture||gesture.id!==e.pointerId)return;const g=gesture;gesture=null;if(!g.moved&&displayed&&Math.hypot(e.clientX-g.x,e.clientY-g.y)<10)queue('click',point(e))});
canvas.addEventListener('pointercancel',()=>{gesture=null});
canvas.addEventListener('wheel',e=>{if(st?.mode==='HUMAN'){e.preventDefault();queue('scroll',{dy:Math.max(-2000,Math.min(2000,e.deltaY))})}},{passive:false});
canvas.addEventListener('keydown',e=>{
 if(st?.mode!=='HUMAN')return;
 const k=e.key;
 if((e.ctrlKey||e.metaKey)&&k.toLowerCase()==='a'){e.preventDefault();queue('key',{key:'Control+a'})}
 else if(!e.ctrlKey&&!e.metaKey&&!e.altKey&&k.length===1){e.preventDefault();queue('input',{text:k})}
 else if(['Enter','Tab','Backspace','Delete','Escape','ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Home','End'].includes(k)){e.preventDefault();queue('key',{key:k==='Tab'&&e.shiftKey?'Shift+Tab':k})}
});
canvas.addEventListener('paste',e=>{const t=e.clipboardData?.getData('text');if(t){e.preventDefault();for(let i=0;i<t.length;i+=4096)queue('input',{text:t.slice(i,i+4096)})}});
const input=$('db-input');
function flushInput(){const t=input.value;input.value='';if(t)for(let i=0;i<t.length;i+=4096)queue('input',{text:t.slice(i,i+4096)})}
input.addEventListener('compositionstart',()=>composing=true);
input.addEventListener('compositionend',()=>{composing=false;flushInput()});
input.addEventListener('input',()=>{if(!composing)flushInput()});
input.addEventListener('keydown',e=>{if(!composing&&['Enter','Backspace','Delete','Tab'].includes(e.key)){e.preventDefault();queue('key',{key:e.key})}});
window.addEventListener('resize',()=>{clearTimeout(resize._t);resize._t=setTimeout(resize,120)});
window.LUCHDirectBrowser={sync(authenticated,locale,page,who){
 if(identity!==who||!authenticated&&signed)stop('idle');
 signed=authenticated;identity=who;lang=locale==='ru'?'ru':'en';localize();
 if(signed&&page==='browser'&&(openOnEntry||sessionStorage.getItem('luch-home-direct-open')==='1')){
  openOnEntry=false;sessionStorage.removeItem('luch-home-direct-open');void start()
 }
}};
localize();
})();
