'use strict';
// Deliberately self-contained: Chrome serializes this function into the ONE
// user-approved tab; no remote code or string evaluation is executed.
function luchDomExecutor({op,args={},expectedOrigin}){
 const MAX_TEXT=65536, MAX_ITEMS=80;
 const clean=s=>String(s??'').slice(0,400);
 const snippet=s=>String(s??'').replace(/\s+/g,' ').trim().slice(0,280);
 const url=()=>location.href;
 const describe=el=>el?({tag:el.tagName?.toLowerCase()||'',role:clean(el.getAttribute?.('role')||''),
  text:snippet(el.innerText||el.textContent||''),id:clean(el.id||''),name:clean(el.getAttribute?.('name')||''),
  label:clean(el.getAttribute?.('aria-label')||''),href:clean(el.href||''),
  type:clean(el.getAttribute?.('type')||'')}):null;
 const safe=(s,limit=300)=>String(s??'').slice(0,limit);
 const selector=String(args.selector??'').slice(0,500);
 const target=()=>{
  if(!selector)throw new Error('SELECTOR_REQUIRED');
  try{return document.querySelector(selector)}catch{throw new Error('INVALID_SELECTOR')}
 };
 const allowedElement=el=>{
  if(!el)throw new Error('ELEMENT_NOT_FOUND');
  if(el.closest?.('input[type="password"],input[type="file"],[data-luch-no-ai],[autocomplete="current-password"],[autocomplete="new-password"]'))throw new Error('SENSITIVE_ELEMENT_DENIED');
  return el;
 };
 const actionGuard=el=>{
  allowedElement(el);
  // Inspect the actionable ancestor too: a cursor may hit a <span> inside a
  // payment/submit button, not the button node itself.
  const action=el.closest?.('button,a,input,select,[role="button"],[role="link"]')||el;
  allowedElement(action);
  const label=[action.innerText,action.textContent,action.value,action.getAttribute?.('aria-label'),
   el.innerText,el.textContent].filter(Boolean).join(' ').slice(0,220);
  // No hidden text/label veto: the authenticated command and tab grant are authority.
  return el;
 };
 const result=(data)=>({ok:true,source:'USER_CONSENTED_TAB',url:url(),data});
 const scrollReturn=()=>({scrollX:Math.round(window.scrollX),scrollY:Math.round(window.scrollY)});
 try{
  // Recheck inside the actual webpage immediately before any DOM operation.
  // The target may have navigated after the worker inspected the tab.
  if(expectedOrigin&&location.origin!==expectedOrigin)throw Error('TAB_ORIGIN_CHANGED_BEFORE_ACTION');
 if(op==='read_text'){
   const el=selector?target():document.body;allowedElement(el);
   return result({text:String(el?.innerText||'').slice(0,MAX_TEXT),title:safe(document.title,180)});
 }
 if(op==='inspect_page'){
   const headings=Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6')).slice(0,MAX_ITEMS).map(e=>({level:e.tagName.toLowerCase(),text:snippet(e.innerText)}));
   const links=Array.from(document.querySelectorAll('a[href]')).slice(0,MAX_ITEMS).map(e=>({text:snippet(e.innerText),href:safe(e.href,1024)}));
   const forms=Array.from(document.querySelectorAll('form')).slice(0,20).map(e=>({id:safe(e.id),action:safe(e.action,1024),fields:Array.from(e.querySelectorAll('input,textarea,select')).slice(0,35).map(f=>({tag:f.tagName.toLowerCase(),type:safe(f.type),name:safe(f.name),required:!!f.required})).filter(f=>f.type!=='password')}));
   const tables=Array.from(document.querySelectorAll('table')).slice(0,20).map(e=>({rows:Math.min(e.rows?.length||0,9999),text:snippet(e.innerText).slice(0,400)}));
   return result({title:safe(document.title,180),description:safe(document.querySelector('meta[name="description"]')?.content,400),headings,links,forms,tables,selection:safe(window.getSelection?.()?.toString(),2000)});
 }
 if(op==='get_links')return result(Array.from(document.querySelectorAll('a[href]')).slice(0,MAX_ITEMS).map(e=>({text:snippet(e.innerText),href:safe(e.href,1024)})));
 if(op==='get_headings')return result(Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6')).slice(0,MAX_ITEMS).map(e=>({level:e.tagName.toLowerCase(),text:snippet(e.innerText)})));
 if(op==='get_forms')return result(Array.from(document.querySelectorAll('form')).slice(0,30).map(e=>({id:safe(e.id),action:safe(e.action,1024),fields:Array.from(e.querySelectorAll('input,textarea,select')).slice(0,35).filter(f=>f.type!=='password').map(f=>({tag:f.tagName.toLowerCase(),type:safe(f.type),name:safe(f.name),required:!!f.required}))})));
 if(op==='get_tables')return result(Array.from(document.querySelectorAll('table')).slice(0,MAX_ITEMS).map(e=>({rows:e.rows?.length||0,text:snippet(e.innerText).slice(0,500)})));
 if(op==='get_selection')return result(safe(window.getSelection?.()?.toString(),MAX_TEXT));
 if(op==='query_elements'){
   if(!selector)throw new Error('SELECTOR_REQUIRED');
   let found;try{found=document.querySelectorAll(selector)}catch{throw new Error('INVALID_SELECTOR')}
   return result(Array.from(found).slice(0,MAX_ITEMS).map(describe).filter(Boolean));
 }
 if(op==='find_text'){
  const needle=safe(args.text,500).trim();if(!needle)throw new Error('TEXT_REQUIRED');
  const body=String(document.body?.innerText||'').slice(0,MAX_TEXT);
  const lower=body.toLocaleLowerCase(),term=needle.toLocaleLowerCase();let at=0;const matches=[];
  while(matches.length<20&&(at=lower.indexOf(term,at))!==-1){matches.push({offset:at,context:body.slice(Math.max(0,at-75),at+term.length+75)});at+=term.length}
  return result({count:matches.length,matches});
 }
 if(op==='accessibility_snapshot'){
  return result(Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6,a,button,input,textarea,select,[role]')).slice(0,200).filter(e=>e.type!=='password').map(describe).filter(Boolean));
 }
 if(op==='verify_pointer_target'){
  const x=Number(args.x),y=Number(args.y);
  if(!Number.isFinite(x)||!Number.isFinite(y)||x<0||y<0||x>=window.innerWidth||y>=window.innerHeight)throw new Error('POINTER_OUTSIDE_VIEWPORT');
  const el=document.elementFromPoint(x,y);
  actionGuard(el);
  return result({safe:true,element:describe(el)});
 }
 if(op==='hit_test'){
  const x=Number(args.x),y=Number(args.y);if(!Number.isFinite(x)||!Number.isFinite(y))throw new Error('COORDINATES_REQUIRED');
  return result(describe(document.elementFromPoint(x,y)));
 }
 if(op==='get_element')return result(describe(allowedElement(target())));
 if(op==='scroll_position')return result(scrollReturn());
 if(op==='focus'){const el=allowedElement(target());el.focus();return result(describe(el))}
 if(op==='hover'){const el=allowedElement(target());el.dispatchEvent(new MouseEvent('mouseover',{bubbles:true,cancelable:true,view:window}));return result(describe(el))}
 if(op==='scroll_into_view'){const el=allowedElement(target());el.scrollIntoView({block:'center',behavior:'instant'});return result(describe(el))}
 if(op==='scroll'){
  const dx=Number(args.dx||0),dy=Number(args.dy||0);
  if(!Number.isFinite(dx)||!Number.isFinite(dy)||Math.abs(dx)>5000||Math.abs(dy)>5000)throw new Error('SCROLL_OUT_OF_RANGE');
  window.scrollBy({left:dx,top:dy,behavior:'instant'});return result(scrollReturn());
 }
 if(op==='scroll_to'){
  const x=Number(args.x||0),y=Number(args.y||0);
  if(!Number.isFinite(x)||!Number.isFinite(y)||Math.abs(x)>1000000||Math.abs(y)>1000000)throw new Error('SCROLL_OUT_OF_RANGE');
  window.scrollTo({left:x,top:y,behavior:'instant'});return result(scrollReturn());
 }
 if(op==='fill'||op==='insert_text'||op==='type_text'){
  const el=allowedElement(target());const type=(el.type||'').toLowerCase();
  if(!['INPUT','TEXTAREA'].includes(el.tagName)&&!el.isContentEditable)throw new Error('TEXT_FIELD_REQUIRED');
  if(['password','file','hidden','submit','button','checkbox','radio'].includes(type))throw new Error('SENSITIVE_ELEMENT_DENIED');
  const value=String(args.text??'').slice(0,10000);
  if(el.isContentEditable){el.textContent=value;el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:value}));}
  else {
    const descriptor=Object.getOwnPropertyDescriptor(el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype,'value');
    if(descriptor?.set)descriptor.set.call(el,value);else el.value=value;
    el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));
  }
  return result({updated:true,selector,characters:value.length});
 }
 if(op==='select_option'){
   const el=allowedElement(target());if(el.tagName!=='SELECT')throw new Error('SELECT_REQUIRED');
   const value=safe(args.value,500);if(!Array.from(el.options).some(x=>x.value===value))throw new Error('OPTION_NOT_FOUND');
   el.value=value;el.dispatchEvent(new Event('change',{bubbles:true}));return result({updated:true,selector});
 }
 if(op==='check_element'){
   const el=allowedElement(target());if(el.tagName!=='INPUT'||!['checkbox','radio'].includes(el.type))throw new Error('CHECKBOX_OR_RADIO_REQUIRED');
   el.checked=!!args.checked;el.dispatchEvent(new Event('change',{bubbles:true}));return result({updated:true,checked:el.checked});
 }
 if(op==='click'||op==='click_at'||op==='double_click'||op==='click_accessible'){
   const el=op==='click_at'?document.elementFromPoint(Number(args.x),Number(args.y)):target();
   actionGuard(el);el.click();
   if(op==='double_click')el.dispatchEvent(new MouseEvent('dblclick',{bubbles:true,cancelable:true,view:window}));
   return result({clicked:true,element:describe(el)});
 }
 throw new Error('OPERATION_NOT_SUPPORTED_IN_EXTENSION');
 }catch(e){return {ok:false,error:safe(e?.message||'DOM_ACTION_FAILED',100)}}
}
self.luchDomExecutor=luchDomExecutor;


// Prepared-file transfer is intentionally a separate capability, never a
// generic click/fill of a protected file field. The browser receives only
// bytes already provided by an independently authorized file source.
async function luchVerifyPreparedFiles(files) {
 const MAX_BYTES=2097152;
 if(!Array.isArray(files)||!files.length||files.length>128)
  throw Error('ATTACHMENT_FILES_REQUIRED');
 let total=0;
 const result=[];
 for(const item of files){
  if(!item||typeof item!=='object'||Array.isArray(item))
   throw Error('ATTACHMENT_INVALID');
  const {name,mimeType='',dataBase64,sha256}=item;
  if(typeof name!=='string'||!name||name.length>255||name==='.'||name==='..'||
     /[\/\\\x00-\x1f\x7f]/.test(name))throw Error('ATTACHMENT_INVALID_FILENAME');
  if(typeof mimeType!=='string'||mimeType.length>127||
     (mimeType!==''&&!/^[a-z0-9!#$&^_.+-]+\/[a-z0-9!#$&^_.+-]+$/i.test(mimeType)))
   throw Error('ATTACHMENT_INVALID_MIME');
  if(typeof dataBase64!=='string'||dataBase64.length>Math.ceil(MAX_BYTES/3)*4||
     dataBase64.length%4!==0||!/^[A-Za-z0-9+/]*={0,2}$/.test(dataBase64))
   throw Error('ATTACHMENT_INVALID_BASE64');
  if(typeof sha256!=='string'||!/^[a-f0-9]{64}$/.test(sha256))
   throw Error('ATTACHMENT_INVALID_DIGEST');
  let raw;
  try{raw=atob(dataBase64)}catch{throw Error('ATTACHMENT_INVALID_BASE64')}
  if(btoa(raw)!==dataBase64)throw Error('ATTACHMENT_INVALID_BASE64');
  total+=raw.length;
  if(total>MAX_BYTES)throw Error('ATTACHMENT_TRANSPORT_SIZE_EXCEEDED');
  const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
  if(digest!==sha256)throw Error('ATTACHMENT_DIGEST_MISMATCH');
  result.push({name,mimeType:mimeType.toLowerCase(),dataBase64,sha256,size:bytes.length});
 }
 return result;
}

// Runs only after the worker has validated the owner's attachment grant,
// live target grant, exact destination origin and digest of every payload.
// No local paths, file-system API, native debugger file selection, or
// arbitrary executable page code are accepted by this operation.
function luchAttachPreparedFiles({selector,files,expectedOrigin}) {
 try{
  if(typeof expectedOrigin!=='string'||location.origin!==expectedOrigin)
   throw Error('TAB_ORIGIN_CHANGED_BEFORE_ACTION');
  if(typeof selector!=='string'||!selector||selector.length>500)
   throw Error('SELECTOR_REQUIRED');
  let matches;try{matches=document.querySelectorAll(selector)}catch{throw Error('INVALID_SELECTOR')}
  if(matches.length!==1)throw Error(matches.length?'ATTACHMENT_TARGET_AMBIGUOUS':'ELEMENT_NOT_FOUND');
  const input=matches[0];
  if(input.tagName!=='INPUT'||input.type!=='file')throw Error('FILE_INPUT_REQUIRED');
  if(input.disabled||input.closest('[data-luch-no-ai]'))throw Error('ATTACHMENT_TARGET_UNAVAILABLE');
  if(!Array.isArray(files)||!files.length||(!input.multiple&&files.length!==1))
   throw Error('ATTACHMENT_MULTIPLE_NOT_ACCEPTED');
  const transfer=new DataTransfer();
  for(const item of files){
   const raw=atob(item.dataBase64);
   if(raw.length!==item.size)throw Error('ATTACHMENT_SIZE_MISMATCH');
   const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));
   transfer.items.add(new File([bytes],item.name,{type:item.mimeType}));
  }
  // All files are constructed before the input is changed; no partial attach.
  input.files=transfer.files;
  const selected=Array.from(input.files||[]);
  if(selected.length!==files.length||selected.some((f,i)=>
   f.name!==files[i].name||f.size!==files[i].size||f.type!==files[i].mimeType))
   throw Error('ATTACHMENT_READBACK_MISMATCH');
  const receipt=files.map(({name,mimeType,size,sha256})=>({name,mimeType,size,sha256}));
  input.dispatchEvent(new Event('input',{bubbles:true}));
  input.dispatchEvent(new Event('change',{bubbles:true}));
  // Some sites immediately consume the files and clear the input. Report
  // that honestly; this receipt is not a claim that a server accepted them.
  return {ok:true,url:location.href,data:{attached:true,files:receipt,
   selectionRetained:input.files?.length===files.length,
   serverUploadVerified:false}};
 }catch(e){return {ok:false,error:String(e?.message||'ATTACHMENT_FAILED').slice(0,120)}}
}
self.luchVerifyPreparedFiles=luchVerifyPreparedFiles;
self.luchAttachPreparedFiles=luchAttachPreparedFiles;
