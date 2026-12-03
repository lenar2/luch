'use strict';
const ext=globalThis.browser||globalThis.chrome;
const webMode=location.protocol==='https:';
const storage=webMode?{
 get:async keys=>Object.fromEntries(keys.map(k=>[k,sessionStorage.getItem(k)||''])),
 set:async data=>{for(const [k,v] of Object.entries(data))if(k!=='luch_agent_session')sessionStorage.setItem(k,v)},
 remove:async keys=>{for(const k of (Array.isArray(keys)?keys:[keys]))sessionStorage.removeItem(k)}
}:ext.storage.local;
const API='https://luch.lenarsalimov.ru/home/telegram/oauth/agent';
const $=id=>document.getElementById(id);
const historyButton=$('history-older');
const historyPageSize=40;
const artifactForm=$('artifact-form');
const nativeFileJob=/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
let session='',claim='',attachment=null,recording=null,lang=localStorage.getItem('luch_locale')==='ru'?'ru':'en';
let authGeneration=0;
let memoryGeneration=0,draftRevision=0,restoredSession=null;
const budgetButtons=[];
function clearBudgetAction(){
 for(const button of budgetButtons.splice(0))button.remove();
}
function editedDraft(){
 ++draftRevision;clearBudgetAction();
 if(!$('message').value&&!attachment)restoredSession=null;
 if(isFindRequest($('message').value)&&$('memory-answer').querySelector('button'))clearMemoryAnswer();
}
const peerAuth=typeof BroadcastChannel==='function'?new BroadcastChannel('luch-agent-panel-auth'):null;
function clearMemoryAnswer(){
 ++memoryGeneration;
 const output=$('memory-answer');
 output.textContent='';output.hidden=true;
}
const isMemoryCommand=text=>/^\s*\/memory(?:@luchagentbot)?(?:\s|$)/i.test(text);
const findAlias=/^[\p{L}\p{N}][\p{L}\p{N}_-]{0,63}$/u;
const isFindRequest=text=>/^\s*\/memory(?:@luchagentbot)?\s+find(?:\s|$)/i.test(text);
function findRequest(text){
 if(!isFindRequest(text))return null;
 const [,action,...args]=text.trim().split(/[\s\u0085\u001c-\u001f]+/u);
 if(action!=='find')return null;
 let after='';
 if(args[0]==='--after'){
  if(!args[1]||!findAlias.test(args[1]))return null;
  after=args[1];args.splice(0,2);
 }
 const query=args.join(' ');
 if(!query||args.length>8||new TextEncoder().encode(query).length>256)return null;
 return {query,after};
}
function findChoices(search,answer){
 if(!search)return null;
 const lines=answer.split('\n'),rows=[],aliases=new Set();
 const ru=lang==='ru',empty=ru?'На этой странице совпадений нет.':'No matching entries on this page.';
 const types=ru?['заметка','способ']:['note','method'];
 if(lines.length>26)return null;
 for(const [index,line] of lines.entries()){
  if(index===0&&line===empty){rows.push({text:line});continue;}
  const next=line.match(/^\/memory find --after (\S+) (.+)$/u);
  if(next){
   if(index===0||index!==lines.length-1||!findAlias.test(next[1])||next[1]===search.after||next[2]!==search.query)return null;
   rows.push({text:line,label:ru?'Следующие результаты':'Next results',command:'/memory find --after '+next[1]+' '+search.query,next:true});
   continue;
  }
  const [name,kind,...extra]=line.split(' — ');
  if(extra.length||!findAlias.test(name)||!types.includes(kind)||aliases.has(name)||aliases.size===25||lines[0]===empty)return null;
  aliases.add(name);
  rows.push({text:name,kind,label:(ru?'Открыть ':'Open ')+name,command:'/memory show '+name});
 }
 return rows.some(row=>row.command)?rows:null;
}
function displayMemoryAnswer(output,control){
 if(!control.choices){output.textContent=control.answer;output.hidden=false;return;}
 output.textContent='';
 for(const [index,row] of control.choices.entries()){
  if(index)output.append('\n');
  if(!row.command){output.append(row.text);continue;}
  const button=document.createElement('button');
  button.type='button';button.className='subtle';button.setAttribute('aria-label',row.label);
  button.textContent=row.next?row.label:row.text;
  button.onclick=()=>{
   if(control.generation===memoryGeneration&&!document.hidden&&output.contains(button)){
    sendMessage(row.command,null,null,control.session,true);
   }
  };
  if(row.next)output.append(row.text+'\n');
  output.append(button);
  if(row.kind)output.append(' — '+row.kind);
 }
 output.hidden=false;
}

function closeMethodForms(){
 document.querySelectorAll('.method-form').forEach(form=>form.remove());
}
function clearMemoryForAuth(){
 cancelRecording();invalidateArtifact();
 if(restoredSession){$('message').value='';clearAttachment();$('file').value='';}
 restoredSession=null;clearBudgetAction();closeMethodForms();clearMemoryAnswer();
 if(isMemoryCommand($('message').value))$('message').value='';
}
function authChanged(){
 clearMemoryForAuth();peerAuth?.postMessage('auth-change');
}
if(peerAuth)peerAuth.onmessage=event=>{
 if(event.data!=='auth-change')return;
 ++authGeneration;
 clearMemoryForAuth();resetHistoryPagination();
 pendingSend=null;$('send').disabled=signingOut;
 showTasks([]);balance(NaN);notice('');
};
if(!webMode&&ext.storage.onChanged)ext.storage.onChanged.addListener((changes,area)=>{
 if(area!=='local'||!changes.luch_agent_session)return;
 clearMemoryForAuth();
 if((changes.luch_agent_session.newValue||'')!==session){
  ++authGeneration;session='';
  location.reload();
 }
});
function hidePrivateControls(){clearBudgetAction();clearMemoryAnswer();closeMethodForms();}
window.addEventListener('pagehide',()=>{cancelRecording();hidePrivateControls()});
window.addEventListener('visibilitychange',()=>{if(document.hidden)hidePrivateControls()});
let memorySourceSelection=false;
let historyCursor=null,historyExpired=false,historyRead=null,showingOlderHistory=false;
let pendingSend=null,signingOut=false;
let artifactReadback=false,pendingArtifact=null;
if(webMode){
 document.body.classList.add('website');
 const frame=document.querySelector('#browser-settings iframe');if(frame)frame.removeAttribute('src');
 $('settings-toggle').hidden=true;$('open-web').hidden=true;$('open-extension').hidden=false;
 // A website cannot promise to open a native sidebar on an arbitrary browser.
 // The store link and toolbar instructions remain usable even before installation.
 if(new URLSearchParams(location.search).get('open')==='browser')$('browser-guide').hidden=false;
}
const copy={
 en:{beta:'Free beta',signed:'Signed in to LUCH',unsigned:'Sign in to LUCH',login:'Sign in',logout:'Sign out',title:'What can I do for you?',intro:'Ask a question, explore the web, or delegate a task in your connected browser.',placeholder:'Ask or delegate a task…',footer:'Free beta · Check important results.',settings:'Browser connection',weather:'Weather',research:'Research',browser:'Browser task',thinking:'Working on your task…',loginWait:'Finish signing in in the browser tab, then return here.',loginNeeded:'Sign in to LUCH to start chatting.',incomplete:'Incomplete result',unknown:'Result is not confirmed. Check history before repeating this task.',failed:'Could not complete the request.',allowance:'Free balance',recording:'Recording… tap the microphone to stop.',voiceFailed:'Microphone unavailable. You can attach an audio file.',large:'Choose a file up to 20 MB.',budget:'Your free beta allowance has been used.',you:'You'},
 ru:{beta:'Бесплатная бета',signed:'Аккаунт LUCH подключён',unsigned:'Войдите в LUCH',login:'Войти',logout:'Выйти',title:'Что мне сделать для вас?',intro:'Задайте вопрос, найдите информацию или поручите работу в подключённом браузере.',placeholder:'Спросите или поручите задачу…',footer:'Бесплатная бета · Проверяйте важные результаты.',settings:'Подключение браузера',weather:'Погода',research:'Исследование',browser:'Задача в браузере',thinking:'Выполняю поручение…',loginWait:'Завершите вход в открытой вкладке и вернитесь сюда.',loginNeeded:'Войдите в аккаунт LUCH, чтобы начать диалог.',incomplete:'Неполный результат',unknown:'Результат не подтверждён. Проверьте историю перед повтором задачи.',failed:'Не удалось завершить запрос.',allowance:'Бесплатный баланс',recording:'Запись… нажмите микрофон, чтобы остановить.',voiceFailed:'Микрофон недоступен. Можно прикрепить аудиофайл.',large:'Выберите файл до 20 МБ.',budget:'Бесплатный бюджет бета-версии исчерпан.',you:'Вы'}
};
const historyCopy={
 en:{older:'Load older messages',refresh:'Refresh history',expired:'This history page expired. Refresh history to start again.'},
 ru:{older:'Загрузить прежние сообщения',refresh:'Обновить историю',expired:'Срок действия страницы истории истёк. Обновите историю.'}
};
const artifactCopy={
 en:{title:'Saved file',id:'Core job ID',button:'Download',invalid:'Enter the UUID of the Core job.',failed:'This saved file is unavailable.'},
 ru:{title:'Сохранённый файл',id:'ID задания Core',button:'Скачать',invalid:'Введите UUID задания Core.',failed:'Сохранённый файл недоступен.'},
};
const t=k=>copy[lang][k];
function locale(){
 $('lang').value=lang;
 for(const [id,key] of Object.entries({beta:'beta','sign-in':'login','sign-out':'logout','welcome-title':'title','welcome-text':'intro','footer-note':'footer','settings-title':'settings','suggest-weather':'weather','suggest-research':'research','suggest-browser':'browser'}))$(id).textContent=t(key);
 $('message').placeholder=t('placeholder');$('account-status').textContent=t(session?'signed':'unsigned');
 $('sign-in').hidden=!!session;$('sign-out').hidden=!session;
 $('memory-help').hidden=!session;$('memory-help').textContent=lang==='ru'?'Память':'Memory';
 $('open-web').textContent=lang==='ru'?'Сайт LUCH':'LUCH website';
 $('open-telegram').textContent='Telegram';
 $('open-extension').textContent=lang==='ru'?'Расширение LUCH':'Browser extension';
 $('browser-guide').textContent=lang==='ru'?'Если LUCH установлен, откройте его боковую панель кнопкой расширения в браузере и войдите в тот же аккаунт. Если ещё не установлен — используйте ссылку «Расширение LUCH».':'If LUCH is installed, open its sidebar from the browser toolbar and sign in to the same account. Otherwise use the Browser extension link.';
 updateHistoryButton();
 updateArtifactControl();
}
function notice(s){$('notice').textContent=s||''}
function balance(n){$('balance').textContent=Number.isFinite(n)?t('allowance')+': $'+(n/1e6).toFixed(2):''}
async function request(path,data={},token=session){
 const headers={'Content-Type':'application/json'};if(token&&!webMode)headers.Authorization='Bearer '+token;
 const r=await fetch(API+'/'+path,{method:'POST',headers,body:JSON.stringify(webMode?{...data,channel:'web'}:data),cache:'no-store',credentials:webMode?'same-origin':'omit'});
 const out=await r.json();
 if(!r.ok||!out.ok){
  const error=Error(out.error||'request_failed');
  error.httpStatus=r.status;
  if(r.status===400&&error.message==='beta_budget'&&typeof out.memory_session==='string')error.memorySession=out.memory_session;
  throw error;
 }
 return out;
}
async function put(data){await storage.set(data)}
function accountSnapshot(){return {token:session,generation:authGeneration};}
function currentAccount(snapshot){return session===snapshot.token&&authGeneration===snapshot.generation;}
function hasIncompleteResult(task){
 return task.state==='INCOMPLETE'&&typeof task.answer==='string'&&task.answer.trim()!=='';
}
function appendAnswer(parent,text){
 // Keep the stored answer text and link only the source-list URLs.
 const appendText=value=>parent.append(document.createTextNode(value));
 const lines=text.split('\n'),heading=lines.lastIndexOf('Sources / Источники:');
 if(heading===-1){appendText(text);return;}
 appendText(lines.slice(0,heading+1).join('\n'));
 let inSources=true;
 for(const line of lines.slice(heading+1)){
  if(!line.trim())inSources=false;
  const citation=inSources&&line.match(/^(.+ — )(https?:\/\/[^\s<>"\\\x00-\x1f\x7f]+)$/i);
  if(!citation){appendText('\n'+line);continue;}
  const [,title,url]=citation;
  try{
   const parsed=new URL(url);
   if(parsed.username||parsed.password){appendText('\n'+line);continue;}
  }catch{appendText('\n'+line);continue;}
  const link=document.createElement('a');
  link.href=url;link.target='_blank';link.rel='noopener noreferrer';link.textContent=url;
  appendText('\n'+title);parent.append(link);
 }
}
function bubble(role,text,pending=false,incomplete=false){
 const div=document.createElement('div');div.className='bubble '+role+(pending?' pending':'');
 const label=document.createElement('span');label.className='who';
 label.textContent=role==='user'?t('you'):incomplete?'LUCH · '+t('incomplete'):'LUCH';
 div.append(label);
 const content=String(text||'');
 if(role==='assistant'&&!pending)appendAnswer(div,content);
 else div.append(document.createTextNode(content));
 return div;
}
function add(role,text,pending=false){
 $('welcome').hidden=true;
 const messages=$('messages'),div=bubble(role,text,pending);
 messages.append(div);messages.scrollTop=messages.scrollHeight;return div;
}
function methodButton(task){
 const action=document.createElement('button');
 action.type='button';action.className='save-method';
 action.textContent=lang==='ru'?'Сохранить способ':'Save method';
 action.onclick=()=>{
  if(pendingSend||signingOut||!session)return;
  closeMethodForms();
  const form=document.createElement('form'),label=document.createElement('label');
  const field=document.createElement('input'),submit=document.createElement('button'),cancel=document.createElement('button');
  form.className='method-form';
  label.textContent=lang==='ru'?'Название способа':'Method name';
  field.required=true;field.autocomplete='off';field.oninput=()=>field.setCustomValidity('');
  label.append(field);submit.type='submit';submit.className='subtle';submit.textContent=lang==='ru'?'Сохранить':'Save';
  cancel.type='button';cancel.textContent=lang==='ru'?'Отмена':'Cancel';
  cancel.onclick=()=>{form.remove();action.focus()};
  form.onsubmit=event=>{
   event.preventDefault();
   const name=field.value.trim().normalize('NFC');
   if(!/^[\p{L}\p{N}][\p{L}\p{N}_-]{0,63}$/u.test(name)){
    field.setCustomValidity(lang==='ru'?'Введите до 64 букв, цифр, дефисов или подчёркиваний.':'Use up to 64 letters, digits, hyphens or underscores.');
    field.reportValidity();return;
   }
   sendMessage('/memory skill '+name+' '+task.id,null,task.memory_source);
  };
  form.append(label,submit,cancel);action.after(form);field.focus();
 };
 return action;
}
function taskBubbles(tasks){
 return tasks.flatMap(task=>{
  const answer=bubble('assistant',task.answer||t(task.state==='PROCESSING'?'thinking':'unknown'),!task.answer,hasIncompleteResult(task));
  if(task.state==='COMPLETED'&&typeof task.memory_source==='string'&&task.memory_source)
   answer.append(methodButton(task));
  return [bubble('user',task.question),answer];
 });
}
function showTasks(tasks){
 const messages=$('messages');
 showingOlderHistory=false;
 messages.querySelectorAll('.bubble').forEach(e=>e.remove());$('welcome').hidden=tasks.length>0;
 messages.append(...taskBubbles(tasks));messages.scrollTop=messages.scrollHeight;
}
function updateHistoryButton(){
 if(!historyButton)return;
 historyButton.hidden=!session||(!historyCursor&&!historyExpired);
 historyButton.disabled=Boolean(historyRead);
 historyButton.textContent=historyCopy[lang][historyExpired?'refresh':'older'];
}
function startHistoryRead(){
 const read=accountSnapshot();
 historyRead=read;updateHistoryButton();return read;
}
function activeHistoryRead(read){
 return historyRead===read&&currentAccount(read);
}
function finishHistoryRead(read){
 if(activeHistoryRead(read)){historyRead=null;updateHistoryButton();}
}
function resetHistoryPagination(){
 memorySourceSelection=false;historyRead=null;historyCursor=null;historyExpired=false;showingOlderHistory=false;updateHistoryButton();
}
async function expireSession(){
 authChanged();++authGeneration;session='';resetHistoryPagination();resetArtifactReadback();clearComposer();showTasks([]);locale();balance(NaN);notice(t('loginNeeded'));
 await storage.remove('luch_agent_session');
}
async function reload(control,expectedSession=null){
 if(!control)clearMemoryAnswer();
 if(!session){locale();balance(NaN);return}
 const read=startHistoryRead();
 try{
  const draftSession=restoredSession;
  const a=await request('status',(control||draftSession||expectedSession)?{memory_session:true}:{},read.token);
  if(!activeHistoryRead(read))return;
  if(draftSession&&draftSession===restoredSession&&draftSession!==a.memory_session)clearMemoryForAuth();
  const query=historyButton?{limit:historyPageSize}:{};
  if(a.memory_source_selection===true)query.memory_sources=true;
  const h=await request('history',query,read.token);
  if(!activeHistoryRead(read))return;
  historyCursor=typeof h.next_cursor==='string'?h.next_cursor:null;historyExpired=false;
  memorySourceSelection=a.memory_source_selection===true;
  artifactReadback=a.artifact_readback===true;
  balance(a.remaining);showTasks(h.tasks||[]);locale();notice('');
  if(control&&control.generation===memoryGeneration&&control.session===a.memory_session&&!document.hidden){
   if(control.choices||control.fromFind){
    // History is a separate authenticated read. Check the recipient again before displaying a search choice or its answer.
    const current=await request('status',{memory_session:true},read.token);
    if(!activeHistoryRead(read)||control.generation!==memoryGeneration||control.session!==current.memory_session||document.hidden)return;
   }
   displayMemoryAnswer($('memory-answer'),control);
  }
  return a.memory_session;

 }catch(e){
  if(!activeHistoryRead(read))return;
  if(e.message==='sign_in_required')await expireSession();else notice(t('failed'));
 }finally{finishHistoryRead(read);}
}
async function loadHistoryPage(){
 if(!session||historyRead||(!historyCursor&&!historyExpired))return;
 const cursor=historyCursor,read=startHistoryRead();
 try{
  const query={limit:historyPageSize};if(cursor)query.cursor=cursor;
  if(memorySourceSelection)query.memory_sources=true;
  const h=await request('history',query,read.token);
  if(!activeHistoryRead(read))return;
  if(!cursor)showTasks(h.tasks||[]);
  else if(Object.hasOwn(h,'next_cursor')){
   const bubbles=taskBubbles(h.tasks||[]);
   historyButton.after(...bubbles);$('messages').scrollTop=0;
   showingOlderHistory=showingOlderHistory||bubbles.length>0;
  }
  historyCursor=typeof h.next_cursor==='string'?h.next_cursor:null;historyExpired=false;notice('');
 }catch(e){
  if(!activeHistoryRead(read))return;
  if(e.message==='sign_in_required')await expireSession();
  else if(e.message==='history_cursor_invalid'){
   historyCursor=null;historyExpired=true;notice(historyCopy[lang].expired);
  }else notice(t('failed'));
 }finally{finishHistoryRead(read);}
}
if(historyButton)historyButton.onclick=loadHistoryPage;
function updateArtifactControl(){
 if(!artifactForm)return;
 $('artifact-readback').hidden=!session||!artifactReadback;
 $('artifact-download').disabled=signingOut||Boolean(pendingArtifact);
 const labels=artifactCopy[lang];
 $('artifact-summary').textContent=labels.title;
 $('artifact-id-label').textContent=labels.id;
 $('artifact-download').textContent=labels.button;
}
function invalidateArtifact(){
 pendingArtifact=null;
 if(artifactForm)$('artifact-id').value='';
 updateArtifactControl();
}
function resetArtifactReadback(){artifactReadback=false;invalidateArtifact();}
async function verifiedArtifactBytes(file, jobId){
 if(file?.jobId!==jobId||typeof file.name!=='string'||!file.name||typeof file.base64!=='string'||
    typeof file.sha256!=='string'||!/^[a-f0-9]{64}$/.test(file.sha256)||
    !Number.isSafeInteger(file.size)||file.size<0||file.size>2*1024*1024||file.base64.length!==4*Math.ceil(file.size/3))
  throw Error('artifact_unavailable');
 const bytes=Uint8Array.from(atob(file.base64),character=>character.charCodeAt(0));
 if(bytes.length!==file.size)throw Error('artifact_unavailable');
 const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
 const sha256=Array.from(digest,byte=>byte.toString(16).padStart(2,'0')).join('');
 if(sha256!==file.sha256)throw Error('artifact_unavailable');
 return bytes;
}
function saveArtifact(file, bytes){
 const preferred=file.preferredName;
 const safePreferred=typeof preferred==='string'&&preferred.length<=180&&
  /^[\p{L}\p{M}\p{N}._ -]+$/u.test(preferred)&&!/^[ .]|[ .]$/.test(preferred)&&
  new TextEncoder().encode(preferred).length<=180;
 const url=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}));
 const link=document.createElement('a');link.href=url;link.download=safePreferred?preferred:file.name;link.hidden=true;
 document.body.append(link);
 try{link.click();}finally{link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
}
if(artifactForm)artifactForm.onsubmit=async e=>{
 e.preventDefault();
 if(!session||!artifactReadback||signingOut||pendingArtifact)return;
 const jobId=$('artifact-id').value.trim();
 if(!nativeFileJob.test(jobId)){notice(artifactCopy[lang].invalid);return;}
 const read=accountSnapshot();pendingArtifact=read;updateArtifactControl();notice('');
 const active=()=>pendingArtifact===read&&currentAccount(read);
 try{
  const result=await request('artifact',{jobId},read.token);
  if(!active())return;
  const bytes=await verifiedArtifactBytes(result.artifact,jobId);
  if(active())saveArtifact(result.artifact,bytes);
 }catch(e){
  if(!active())return;
  if(e.message==='sign_in_required')await expireSession();else notice(artifactCopy[lang].failed);
 }finally{if(active()){pendingArtifact=null;updateArtifactControl();}}
};
async function pollLogin(g){
 for(let i=0;i<200&&g===authGeneration&&claim;i++){
  try{
   const r=await request('auth/finish',{claim},'');
   if(g!==authGeneration)return;
   if(r.session||(webMode&&r.signed_in)){authChanged();session=webMode?'web':r.session;claim='';if(!webMode)await put({luch_agent_session:session});await storage.remove('luch_agent_claim');locale();await reload();return}
  }catch(e){if(g===authGeneration){claim='';await storage.remove('luch_agent_claim');notice(t('failed'))}return}
  await new Promise(r=>setTimeout(r,2800))
 }
}
async function signIn(){
 authChanged();const g=++authGeneration;
 try{
  const r=await request('auth/start',{},'');
  if(g!==authGeneration)return;
  claim=r.claim;await put({luch_agent_claim:claim});notice(t('loginWait'));if(webMode){location.assign(r.authorization_url);return}await ext.tabs.create({url:r.authorization_url});pollLogin(g)
 }catch(e){notice(t('failed'))}
}
$('sign-in').onclick=signIn;
$('sign-out').onclick=async()=>{
 if(!session||signingOut)return;
 signingOut=true;
 authChanged();++authGeneration;const logout=accountSnapshot();
 $('send').disabled=true;resetHistoryPagination();
 try{await request('logout',{},logout.token)}
 catch(e){
  if(currentAccount(logout)){releaseSend();notice(t('failed'));}
  return;
 }finally{
  signingOut=false;updateArtifactControl();
  if(!currentAccount(logout))$('send').disabled=Boolean(pendingSend);
 }
 if(!currentAccount(logout))return;
 session='';claim='';resetHistoryPagination();resetArtifactReadback();clearComposer();showTasks([]);balance(NaN);notice('');
 await storage.remove(['luch_agent_session','luch_agent_claim']);
 peerAuth?.postMessage('auth-change');
 if(authGeneration===logout.generation)locale();
};
$('lang').onchange=e=>{lang=e.target.value==='ru'?'ru':'en';localStorage.setItem('luch_locale',lang);locale();if(session)reload()};
$('settings-toggle').onclick=()=>{$('browser-settings').hidden=false};
$('close-settings').onclick=()=>{$('browser-settings').hidden=true};
$('attach').onclick=()=>$('file').click();
function attach(file,duration){
 if(file.size>20*1024*1024){notice(t('large'));return}
 attachment={file,duration};editedDraft();$('attachment-name').textContent=file.name;$('attachment-chip').hidden=false;
}
$('file').onchange=e=>{if(e.target.files[0])attach(e.target.files[0]);e.target.value=''};
function clearAttachment(){attachment=null;$('attachment-name').textContent='';$('attachment-chip').hidden=true;}
$('remove-attachment').onclick=()=>{clearAttachment();editedDraft()};
function releaseRecording(capture){
 capture.stream?.getTracks().forEach(track=>track.stop());
 if(recording!==capture)return false;
 recording=null;$('record').classList.remove('recording');
 if($('notice').textContent===capture.notice)notice('');
 return true;
}
function cancelRecording(){
 const capture=recording;
 if(!capture)return;
 if(capture.recorder?.state==='recording')capture.recorder.stop();
 releaseRecording(capture);
}
$('record').onclick=async()=>{
 if(recording){
  if(recording.recorder?.state==='recording')recording.recorder.stop();
  return;
 }
 if(signingOut)return;
 editedDraft();
 const capture={account:accountSnapshot(),stream:null,recorder:null,notice:t('recording')};
 recording=capture;
 try{
  capture.stream=await navigator.mediaDevices.getUserMedia({audio:true});
  if(recording!==capture||!currentAccount(capture.account)){releaseRecording(capture);return;}
  const mime=['audio/webm;codecs=opus','audio/mp4','audio/ogg;codecs=opus'].find(x=>MediaRecorder.isTypeSupported(x));
  const recorder=mime?new MediaRecorder(capture.stream,{mimeType:mime}):new MediaRecorder(capture.stream);
  capture.recorder=recorder;
  const chunks=[],started=Date.now();
  recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
  recorder.onstop=()=>{
   if(!releaseRecording(capture)||!currentAccount(capture.account)||!chunks.length)return;
   const type=recorder.mimeType||'audio/webm';
   const suffix=type.includes('mp4')?'m4a':type.includes('ogg')?'ogg':'webm';
   attach(new File(chunks,'voice.'+suffix,{type}),Math.max(1,(Date.now()-started)/1000));
  };
  recorder.start();$('record').classList.add('recording');notice(capture.notice);
 }catch(e){if(releaseRecording(capture)&&currentAccount(capture.account))notice(t('voiceFailed'))}
};
function encode(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file)})}
function activeSend(send){return pendingSend===send&&currentAccount(send);}
function releaseSend(){pendingSend=null;$('send').disabled=false;}
function clearComposer(){releaseSend();clearAttachment();$('message').value='';$('file').value='';}
function offerSavedEntry(name,marker,role='entry'){
 const labels={
  entry:['Open saved entry for free','Бесплатно открыть запись'],
  plan:['Open plan for free','Бесплатно открыть план'],
  outcome:['Open outcome for free','Бесплатно открыть результат'],
 };
 const button=document.createElement('button');
 button.id=role==='entry'?'memory-budget-show':'memory-budget-'+role;
 button.type='button';button.className='subtle';button.textContent=labels[role][lang==='ru'?1:0];
 button.onclick=()=>{if(budgetButtons.includes(button)&&!document.hidden)sendMessage('/memory show '+name.normalize('NFC'),null,null,marker)};
 (budgetButtons.at(-1)||$('notice')).after(button);budgetButtons.push(button);
}
async function sendMessage(text,a,source=null,viewSession=null,fromFind=false){
 if(pendingSend||signingOut||(!text&&!a))return;
 // A revision has two references. Keep both choices available while explicitly reading them.
 if(!viewSession||budgetButtons.length<2)clearBudgetAction();
 clearMemoryAnswer();closeMethodForms();
 if(!session){notice(t('loginNeeded'));return}
 const managed=isMemoryCommand(text);
 if(managed&&a){
  notice(lang==='ru'?'Команды памяти принимают только текст. Уберите вложение для отправки.':
   'Memory commands accept text only. Remove the attachment to send.');
  return;
 }
 const send=accountSnapshot(),generation=memoryGeneration;
 const recovery=!a&&!viewSession&&text.match(/^\s*\/memory(?:@luchagentbot)?\s+(use|revise)\s+(\S+)\s+(\S+)/i);
 const expectedSession=viewSession||(!source&&restoredSession);
 const guardedDraft=Boolean(expectedSession&&!viewSession&&!source);
 const original=(recovery||guardedDraft)?$('message').value:null,revision=draftRevision;
 const currentView=()=>activeSend(send)&&generation===memoryGeneration&&!document.hidden;
 const restoreDraft=async marker=>{
  if(!marker||original===null||!currentView()||draftRevision!==revision)return false;
  let current;
  try{current=await request('status',{memory_session:true},send.token)}
  catch(error){if(currentView()&&error.message==='sign_in_required')await expireSession();return false;}
  if(!currentView()||current.memory_session!==marker||draftRevision!==revision||$('message').value||attachment)return false;
  $('message').value=original;restoredSession=marker;
  if(a)attach(a.file,a.duration);
  return true;
 };
 pendingSend=send;$('send').disabled=true;notice('');
 let rendered=false;
 try{
  if(expectedSession){
   const current=await request('status',{memory_session:true},send.token);
   if(!currentView()||revision!==draftRevision)return;
   if(expectedSession!==current.memory_session){clearMemoryForAuth();return;}
  }
  const input={id:crypto.randomUUID().replace(/-/g,''),text};
  if(expectedSession){
   // A previous receiver rejects this ID before it can read or dispatch the task.
   input.id+='@session';input.expected_memory_session=expectedSession;
  }
  if(managed||a)input.lang=lang;
  if(recovery)input.memory_budget_recovery=true;
  if(source){
   // Older handlers reject this source ID if they receive a previously staged save.
   input.text=text+'@reviewed';
   input.memory_source=source;
  }
  if(a)input.attachment={name:a.file.name,base64:await encode(a.file),duration:a.duration||0};
  if(expectedSession&&(!currentView()||draftRevision!==revision))return;
  if(!activeSend(send)||(managed&&generation!==memoryGeneration))return;
  if(!managed&&!expectedSession)add('user',text+(a?'\n['+a.file.name+']':''));
  rendered=true;
  if(!source&&!viewSession){restoredSession=null;$('message').value='';clearAttachment();}
  if(managed||expectedSession)notice(t('thinking'));else add('assistant',t('thinking'),true);
  const r=await request('chat',input,send.token);
  if(!activeSend(send)||(managed&&generation!==memoryGeneration))return;
  if(viewSession&&r.memory_session!==viewSession){clearMemoryForAuth();return;}
  const control=managed&&typeof r.memory_session==='string'&&typeof r.answer==='string'
   ?{answer:r.answer,session:r.memory_session,generation,fromFind,
      choices:r.state==='COMPLETED'&&/^[A-Za-z0-9_-]{43}$/.test(r.memory_session)?findChoices(findRequest(text),r.answer):null}:null;
  const displayedSession=await reload(control,expectedSession);
  if(!activeSend(send)||(expectedSession&&displayedSession!==expectedSession))return;
  if(r.state!=='COMPLETED'&&!hasIncompleteResult(r))notice(t('unknown'));
  if(!control&&!expectedSession)balance(r.remaining);
 }catch(e){
  if(!activeSend(send)||(managed&&generation!==memoryGeneration))return;
  if(e.message==='sign_in_required'){await expireSession();return;}
  if(expectedSession&&e.message==='memory_session_changed'){
   clearMemoryForAuth();notice(lang==='ru'?'Сессия изменилась.':'Your session changed.');return;
  }
  if(rendered&&guardedDraft&&e.httpStatus===400&&e.message==='request_id_invalid'){
   const restored=await restoreDraft(expectedSession);
   if(currentView())notice(restored
    ?(lang==='ru'?'Сервер отклонил задачу. Черновик сохранён.':'The server declined the task. Your draft was restored.')
    :(lang==='ru'?'Сервер отклонил задачу.':'The server declined the task.'));
   return;
  }
  if(source&&e.message==='memory_source_changed'){
   await reload();
   if(activeSend(send))notice(lang==='ru'?'Источник изменился. Проверьте ответ в истории и выберите его снова.':'The source changed. Check the answer in history and select it again.');
  }else if(e.message==='beta_budget'){
   notice(t('budget'));
   if(!recovery||!await restoreDraft(e.memorySession))return;
   notice(t('budget')+' '+(lang==='ru'?'Задача не начата.':'Your task was not started.'));
   if(recovery[1].toLowerCase()==='revise'){
    offerSavedEntry(recovery[2],e.memorySession,'plan');
    offerSavedEntry(recovery[3],e.memorySession,'outcome');
   }else offerSavedEntry(recovery[2],e.memorySession);
  }
  else if(rendered){
   await reload();
   if(!activeSend(send))return;
   notice(t('unknown'));
  }else notice(t('failed'));
  if(!rendered&&!source&&!expectedSession){$('message').value=text;attachment=a}
 }finally{if(activeSend(send))releaseSend();}
}
$('composer').onsubmit=e=>{e.preventDefault();return sendMessage($('message').value.trim(),attachment)};
$('memory-help').onclick=()=>{
 if(!session||pendingSend||signingOut)return;
 clearMemoryAnswer();
 if($('message').value.trim()||attachment){
  notice(lang==='ru'?'Команда /memory показывает, как сохранить, посмотреть и применить заметку.':'Send /memory to see how to save, inspect and use a note.');
  $('message').focus();return;
 }
 $('message').value='/memory';$('composer').requestSubmit();
};
$('message').addEventListener('input',editedDraft);
$('message').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('composer').requestSubmit()}});
const prompts={en:{weather:'What is the current weather in ',research:'Research ',browser:'In my connected browser, '},ru:{weather:'Какая сейчас погода в ',research:'Исследуй ',browser:'В моём подключённом браузере '}};document.querySelectorAll('[data-prompt]').forEach(b=>b.onclick=()=>{editedDraft();$('message').value=prompts[lang][b.dataset.prompt];$('message').focus()});
(async()=>{locale();try{
 const x=await storage.get(['luch_agent_session','luch_agent_claim']);session=x.luch_agent_session||'';claim=x.luch_agent_claim||'';
 if(webMode&&new URLSearchParams(location.search).get('login')==='failed'){claim='';await storage.remove('luch_agent_claim');notice(t('failed'));return}
 if(claim){notice(t('loginWait'));pollLogin(++authGeneration);return}
 if(webMode)session='web';
 locale();if(session)await reload();
}catch(e){notice(t('failed'))}})();
window.addEventListener('focus',()=>{if(session&&!pendingSend&&!signingOut&&!claim&&!historyRead&&!historyExpired&&!showingOlderHistory)reload()});
