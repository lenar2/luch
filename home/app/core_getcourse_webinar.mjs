// F369/F370: supplied webinar artifacts and consent-aware, single-attendee drafts.
// No provider calls, form submission, publishing, queue creation, or sending.
const str=(max=80)=>({type:"string",minLength:1,maxLength:max});
const id={...str(),pattern:"^[A-Za-z0-9_-]+$"};
const time={...str(20),pattern:"^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z$"};
const en=(...v)=>({type:"string",enum:v});
const integer=(min,max)=>({type:"integer",minimum:min,maximum:max});
const nullable=x=>({anyOf:[x,{type:"null"}]});
const list=(items,max,min=0)=>({type:"array",items,minItems:min,maxItems:max});
const shape=(properties,required=Object.keys(properties))=>({type:"object",properties,required,additionalProperties:false});
const session=shape({id,starts_at:time,ends_at:time,registration_opens_at:time,registration_closes_at:time});
const eventRef=shape({id,starts_at:time,ends_at:time});
const draftSchema=shape({campaign_id:id,title:str(200),description:str(3000),language:en("ru","en"),
  mode:en("live","automated"),sessions:list(session,30,1),
  registration_url:nullable(str(2048)),registration_fields:list(en("name","email","phone"),3),
  consent_notice:nullable(str(1000))});
const evidenceScope={campaign_id:id,session_id:id,attendee_ref:id,source_id:id,observed_at:time};
const evidence=(...statuses)=>shape({status:en(...statuses),...evidenceScope});
const consent=purpose=>shape({status:en("granted","denied","unknown","withdrawn"),purpose:en(purpose),...evidenceScope,valid_until:nullable(time)});
const reminderSchema=shape({as_of:time,language:en("ru","en"),campaign_id:id,title:str(200),session:eventRef,
  attendee_ref:id,registration:evidence("confirmed","cancelled","unknown"),attendance:evidence("attended","missed","unknown"),
  consent:shape({reminder:consent("reminder"),missed_event:consent("missed_event"),materials:consent("materials")}),
  materials:shape({status:en("granted","denied","unknown"),...evidenceScope,url:nullable(str(2048))}),
  reminder_offsets_minutes:list(integer(1,10080),5),
  missed_event_delay_minutes:nullable(integer(0,10080)),materials_delay_minutes:nullable(integer(0,10080))});
const annotations={readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const GETCOURSE_WEBINAR_DESCRIPTORS=[
  {name:"getcourse_webinar_funnel_draft",title:"Prepare an editable webinar funnel and registration page",
    description:"Validate caller-supplied live/automated webinar sessions and generate a static editable registration-page draft and schedule. Does not publish or collect registrations.",
    inputSchema:draftSchema,annotations},
  {name:"getcourse_webinar_reminder_draft",title:"Prepare a single webinar attendee reminder review",
    description:"Draft reminder, missed-event or materials follow-up candidates for one supplied attendee using explicit current purpose-specific consent, time and attendance/access evidence. Never sends or schedules messages.",
    inputSchema:reminderSchema,annotations}
];
export const GETCOURSE_WEBINAR_NAMES=GETCOURSE_WEBINAR_DESCRIPTORS.map(d=>d.name);
export const GETCOURSE_WEBINAR_REQUIREMENTS={getcourse_webinar_funnel_draft:["F369"],getcourse_webinar_reminder_draft:["F370"]};
export const GETCOURSE_WEBINAR_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",requirements:["F369","F370"]};
export const GETCOURSE_WEBINAR_INTENT_HINTS=["вебинар","автовебинар","webinar"];
class InputError extends Error{constructor(code,field){super(code);this.code=code;this.field=field;}}
const fail=(code,field)=>{throw new InputError(code,field);};
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
function validate(s,v,p="$"){
  if(s.anyOf){for(const x of s.anyOf){try{validate(x,v,p);return;}catch(e){if(!(e instanceof InputError))throw e;}}fail("invalid_argument",p);}
  if(s.enum){if(!s.enum.includes(v))fail("invalid_argument",p);return;}
  switch(s.type){
    case "null":if(v!==null)fail("invalid_argument",p);return;
    case "string":if(typeof v!=="string"||!v.trim()||v.length>s.maxLength||/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/u.test(v)||(s.pattern&&!new RegExp(s.pattern,"u").test(v)))fail("invalid_argument",p);return;
    case "integer":if(!Number.isSafeInteger(v)||v<s.minimum||v>s.maximum)fail("invalid_argument",p);return;
    case "object":
      if(v===null||typeof v!=="object"||Array.isArray(v))fail("invalid_argument",p);
      for(const k of Object.keys(v))if(!own(s.properties,k))fail("unknown_argument",p);
      for(const k of s.required)if(!own(v,k))fail("missing_argument",p+"."+k);
      for(const k of Object.keys(s.properties))if(own(v,k))validate(s.properties[k],v[k],p+"."+k);
      return;
    case "array":
      if(!Array.isArray(v)||v.length<s.minItems||v.length>s.maxItems)fail("invalid_argument",p);
      v.forEach((x,i)=>validate(s.items,x,p+"["+i+"]"));return;
    default:fail("invalid_schema",p);
  }
}
const MIN=60000;
const iso=t=>new Date(t).toISOString().replace(".000Z","Z");
function instant(value,field){
  const parsed=Date.parse(value);
  if(value.startsWith("0000")||!Number.isFinite(parsed)||iso(parsed)!==value)fail("invalid_timestamp",field);
  return parsed;
}
function unique(items,key,p){
  const seen=new Set();for(const x of items){const k=key(x);if(seen.has(k))fail("duplicate_id",p);seen.add(k);}
}
function httpsUrl(value,field){
  if(value===null)return null;
  if(!/^https:\/\//u.test(value)||/[\s\\]/u.test(value))fail("invalid_https_url",field);
  let url;try{url=new URL(value);}catch{fail("invalid_https_url",field);}
  if(url.protocol!=="https:"||!url.hostname||url.username||url.password)fail("invalid_https_url",field);
  return url.href;
}
const esc=x=>String(x).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const labels={
  ru:{draft:"Черновик страницы регистрации",schedule:"Расписание (UTC)",registration:"Регистрация",closed:"Ссылка на регистрацию ещё не задана.",open:"Открытие",close:"Закрытие",cta:"Перейти к регистрации",preview:"Черновик — не опубликован. Эта страница не собирает данные.",fields:"Планируемые поля",name:"Имя",email:"Электронная почта",phone:"Телефон",consent:"Условия согласия",notice:"Условия согласия ещё не заданы.",modeLive:"Живой вебинар",modeAuto:"Автовебинар"},
  en:{draft:"Registration page draft",schedule:"Schedule (UTC)",registration:"Registration",closed:"Registration link has not been supplied.",open:"Opens",close:"Closes",cta:"Open registration",preview:"Draft — not published. This page collects no data.",fields:"Planned fields",name:"Name",email:"Email",phone:"Phone",consent:"Consent notice",notice:"Consent notice has not been supplied.",modeLive:"Live webinar",modeAuto:"Automated webinar"}
};
function eventTimes(s,p,reg=false){
  const start=instant(s.starts_at,p+".starts_at"),end=instant(s.ends_at,p+".ends_at");
  if(end<=start)fail("invalid_session_interval",p);
  if(!reg)return {start,end};
  const open=instant(s.registration_opens_at,p+".registration_opens_at"),close=instant(s.registration_closes_at,p+".registration_closes_at");
  if(open>=close||close>start)fail("invalid_registration_interval",p);
  return {start,end,open,close};
}
function draftFunnel(input){
  unique(input.sessions,s=>s.id,"sessions");unique(input.registration_fields,x=>x,"registration_fields");
  const url=httpsUrl(input.registration_url,"registration_url"),l=labels[input.language];
  const sorted=input.sessions.map(s=>({s,...eventTimes(s,"sessions."+s.id,true)})).sort((a,b)=>a.start-b.start||a.s.id.localeCompare(b.s.id,"en"));
  const warnings=[];
  if(!url)warnings.push("registration_url_not_supplied");
  if(!input.consent_notice)warnings.push("consent_notice_not_supplied");
  for(let i=0;i<sorted.length;i++)for(let j=i+1;j<sorted.length&&sorted[j].start<sorted[i].end;j++)
    warnings.push("overlapping_sessions:"+sorted[i].s.id+":"+sorted[j].s.id);
  const t=v=>'<time datetime="'+esc(v)+'">'+esc(v)+'</time>';
  const rows=sorted.map(({s})=>'<li><strong>'+esc(s.id)+'</strong>: '+t(s.starts_at)+' – '+t(s.ends_at)+'<br>'+esc(l.open)+': '+t(s.registration_opens_at)+'; '+esc(l.close)+': '+t(s.registration_closes_at)+'</li>').join("");
  const link=url?'<a href="'+esc(url)+'">'+esc(l.cta)+'</a>':'<p>'+esc(l.closed)+'</p>';
  const html='<!doctype html><html lang="'+input.language+'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(input.title)+'</title><style>body{font-family:system-ui,sans-serif;line-height:1.55;max-width:48rem;margin:2rem auto;padding:0 1rem;color:#222}li{margin:0.6rem 0}a{color:#174a9e}p.description{white-space:pre-wrap}</style></head><body><main><p>'+esc(l.preview)+'</p><p>'+esc(input.mode==="live"?l.modeLive:l.modeAuto)+'</p><h1>'+esc(input.title)+'</h1><p class="description">'+esc(input.description)+'</p><h2>'+esc(l.schedule)+'</h2><ul>'+rows+'</ul><h2>'+esc(l.registration)+'</h2>'+link+'<h3>'+esc(l.fields)+'</h3><ul>'+input.registration_fields.map(f=>'<li>'+esc(l[f])+'</li>').join("")+'</ul><h3>'+esc(l.consent)+'</h3><p>'+esc(input.consent_notice??l.notice)+'</p></main></body></html>';
  return {campaign_id:input.campaign_id,mode:input.mode,language:input.language,sessions:sorted.map(x=>x.s),
    registration:{url,fields:input.registration_fields,consent_notice:input.consent_notice,status:url?"supplied_url_unverified":"not_configured"},
    stages:["registration","session","attendance_review","materials_access_review"],warnings,
    artifact:{filename:"webinar-registration.html",mime_type:"text/html; charset=utf-8",text:html},
    publication_status:"draft_only",interpretation:"Static editable HTML. No form, scripts, tracking, submission, registration or provider publication."};
}
function evidenceTime(e,scope,asOf,p){
  if(e.campaign_id!==scope.campaign_id||e.session_id!==scope.session.id||e.attendee_ref!==scope.attendee_ref)fail("evidence_scope_mismatch",p);
  const observed=instant(e.observed_at,p+".observed_at");if(observed>asOf)fail("future_evidence",p);return observed;
}
function draftReminders(input){
  const asOf=instant(input.as_of,"as_of"),{start,end}=eventTimes(input.session,"session");
  const registeredAt=evidenceTime(input.registration,input,asOf,"registration");
  const attendedAt=evidenceTime(input.attendance,input,asOf,"attendance");
  const materialAt=evidenceTime(input.materials,input,asOf,"materials");
  if(input.attendance.status==="missed"&&attendedAt<end)fail("premature_missed_evidence","attendance");
  if(input.attendance.status==="attended"&&attendedAt<start)fail("premature_attended_evidence","attendance");
  unique(input.reminder_offsets_minutes,x=>x,"reminder_offsets_minutes");
  const consents={};
  for(const key of ["reminder","missed_event","materials"]){
    const c=input.consent[key],observed=evidenceTime(c,input,asOf,"consent."+key),
      validUntil=c.valid_until===null?null:instant(c.valid_until,"consent."+key+".valid_until");
    if(validUntil!==null&&validUntil<observed)fail("invalid_consent_window","consent."+key);
    consents[key]={...c,observed,validUntil};
  }
  const materialUrl=httpsUrl(input.materials.url,"materials.url");
  const ru=input.language==="ru";
  const messages={
    reminder:ru?"Напоминание о вебинаре «"+input.title+"». Начало: "+input.session.starts_at+" (UTC).":"Reminder: "+input.title+" begins at "+input.session.starts_at+" (UTC).",
    missed_event:ru?"Вебинар «"+input.title+"» завершился. Если вам удобно, можно уточнить доступные материалы.":"The webinar '"+input.title+"' has ended. If helpful, you may ask about available materials.",
    materials:ru?"Материалы вебинара «"+input.title+"» доступны по предоставленной ссылке: ":"Materials for '"+input.title+"' are available at the supplied link: "
  };
  const candidates=[];
  function candidate(purpose,at,prerequisite){
    let scheduled;try{scheduled=iso(at);}catch{fail("invalid_schedule","session");}
    if(!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/u.test(scheduled)||scheduled.startsWith("0000"))fail("invalid_schedule","session");
    const c=consents[purpose];
    let reason=null;
    if(input.registration.status!=="confirmed")reason="registration_not_confirmed";
    else if(c.status!=="granted")reason="consent_not_granted";
    else if(c.validUntil!==null&&(c.validUntil<asOf||c.validUntil<at))reason="consent_expired";
    else if(at<asOf)reason="scheduled_time_elapsed";
    else if(at<registeredAt||at<c.observed)reason="candidate_precedes_evidence";
    else if(prerequisite)reason=prerequisite;
    const row={purpose,scheduled_at:scheduled,status:reason?"not_ready":"draft_candidate",reason,
      evidence:{registration:input.registration.source_id,consent:c.source_id},
      requires_fresh_scope_and_consent_check:true};
    if(purpose==="missed_event")row.evidence.attendance=input.attendance.source_id;
    if(purpose==="materials")row.evidence.material_access=input.materials.source_id;
    if(!reason)row.text=messages[purpose]+(purpose==="materials"?materialUrl:"");
    candidates.push(row);
  }
  for(const offset of [...input.reminder_offsets_minutes].sort((a,b)=>b-a))
    candidate("reminder",start-offset*MIN,null);
  if(input.missed_event_delay_minutes!==null){
    const at=end+input.missed_event_delay_minutes*MIN;
    candidate("missed_event",at,asOf<end?"session_not_ended":input.attendance.status!=="missed"?"missed_attendance_not_confirmed":at<attendedAt?"candidate_precedes_attendance_evidence":null);
  }
  if(input.materials_delay_minutes!==null){
    const at=end+input.materials_delay_minutes*MIN;
    candidate("materials",at,asOf<end?"session_not_ended":input.materials.status!=="granted"?"materials_access_not_confirmed":!materialUrl?"materials_url_not_supplied":at<materialAt?"candidate_precedes_access_evidence":null);
  }
  return {campaign_id:input.campaign_id,session_id:input.session.id,attendee_ref:input.attendee_ref,as_of:input.as_of,
    candidates,execution_status:"draft_only",interpretation:"No contact or queue was created. Drafts are not send authorization; refresh actual registration, consent, attendance/access and time before an existing permitted route is used."};
}
export function executeGetcourseWebinar(name,args){
  const d=GETCOURSE_WEBINAR_DESCRIPTORS.find(x=>x.name===name);
  if(!d)return {ok:false,error:"unknown_getcourse_webinar_tool"};
  try{
    validate(d.inputSchema,args);
    const result=name==="getcourse_webinar_funnel_draft"?draftFunnel(args):draftReminders(args);
    const response={ok:true,evidence:"provided_data_only",provider_action:"none",result};
    if(Buffer.byteLength(JSON.stringify(response),"utf8")>480*1024)return {ok:false,error:"result_too_large"};
    return response;
  }catch(e){if(e instanceof InputError)return {ok:false,error:e.code,field:e.field};throw e;}
}
function zodSchema(z,s){
  if(s.anyOf)return z.union(s.anyOf.map(p=>zodSchema(z,p)));
  if(s.enum)return z.enum(s.enum);
  if(s.type==="null")return z.null();
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const v=zodSchema(z,p);return [k,s.required.includes(k)?v:v.optional()];}))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);return s.pattern?v.regex(new RegExp(s.pattern,"u")):v;}
  return z.number().int().min(s.minimum).max(s.maximum);
}
export function registerGetcourseWebinarPort(s,{z,jsonText,appToolMeta}){
  for(const d of GETCOURSE_WEBINAR_DESCRIPTORS)s.registerTool(d.name,{title:d.title,description:d.description,
    inputSchema:zodSchema(z,d.inputSchema).shape,annotations:d.annotations,_meta:appToolMeta},async args=>{
    const result=executeGetcourseWebinar(d.name,args);
    return result.ok?jsonText(result):{isError:true,content:[{type:"text",text:JSON.stringify(result)}]};
  });
}
