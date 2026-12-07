import test from "node:test";
import assert from "node:assert/strict";
import {executeGetcourseWebinar,GETCOURSE_WEBINAR_DESCRIPTORS,GETCOURSE_WEBINAR_REQUIREMENTS,
  GETCOURSE_WEBINAR_SKILL,registerGetcourseWebinarPort} from "../app/core_getcourse_webinar.mjs";
const funnel="getcourse_webinar_funnel_draft",reminders="getcourse_webinar_reminder_draft";
const t=(d,h="10:00")=>"2026-12-"+d+"T"+h+":00Z";
const s=(id,d)=>({id,starts_at:t(d),ends_at:t(d,"11:00"),registration_opens_at:t("01"),registration_closes_at:t(d,"09:55")});
const page=(extra={})=>({campaign_id:"c1",title:"Урок <script>alert(1)</script>",description:"Описание & детали",language:"ru",
  mode:"automated",sessions:[s("s2","13"),s("s1","12")],registration_url:"https://example.com/register?a=1&b=2",
  registration_fields:["name","email"],consent_notice:"Участие добровольно",...extra});
const evidence=(status,observed_at=t("09"))=>({status,source_id:"s1",observed_at,campaign_id:"c1",session_id:"s1",attendee_ref:"ref1"});
const consent=(status="granted",valid_until=null,observed_at=t("09"),purpose="reminder")=>({...evidence(status,observed_at),purpose,valid_until});
const scopes=(reminder=consent())=>({reminder,missed_event:consent("granted",null,t("09"),"missed_event"),materials:consent("granted",null,t("09"),"materials")});
const base=(extra={})=>({as_of:t("10"),language:"ru",campaign_id:"c1",title:"Вебинар",session:{id:"s1",starts_at:t("12"),ends_at:t("12","11:00")},
  attendee_ref:"ref1",registration:evidence("confirmed"),attendance:evidence("unknown"),consent:scopes(),
  materials:{...evidence("unknown"),url:null},reminder_offsets_minutes:[60,1440],missed_event_delay_minutes:120,materials_delay_minutes:180,...extra});
const run=(name,args)=>executeGetcourseWebinar(name,args);
test("actual editable HTML draft with ordered sessions, safe text and no form/tracking",()=>{
  const r=run(funnel,page());assert.equal(r.ok,true);assert.equal(r.provider_action,"none");
  const d=r.result;assert.equal(d.publication_status,"draft_only");
  assert.deepEqual(d.sessions.map(x=>x.id),["s1","s2"]);assert.equal(d.artifact.mime_type,"text/html; charset=utf-8");
  assert.match(d.artifact.text,/&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.match(d.artifact.text,/href="https:\/\/example\.com\/register\?a=1&amp;b=2"/);
  assert.ok(!/<script|<form|<input|<iframe|<img/i.test(d.artifact.text));
  assert.equal(d.registration.status,"supplied_url_unverified");
});
test("missing link and notice remain explicit; live and English supported",()=>{
  const r=run(funnel,page({language:"en",mode:"live",registration_url:null,consent_notice:null})).result;
  assert.equal(r.registration.status,"not_configured");assert.deepEqual(r.warnings,["registration_url_not_supplied","consent_notice_not_supplied"]);
  assert.ok(!r.artifact.text.includes("<a href="));assert.match(r.artifact.text,/Live webinar/);
});
test("duplicate sessions, impossible registration window and invalid calendar date rejected",()=>{
  assert.equal(run(funnel,page({sessions:[s("s1","12"),s("s1","13")]})).error,"duplicate_id");
  assert.equal(run(funnel,page({sessions:[{...s("s1","12"),registration_closes_at:t("12","10:01")}]})).error,"invalid_registration_interval");
  assert.equal(run(funnel,page({sessions:[{...s("s1","12"),starts_at:"2026-02-30T10:00:00Z"}]})).error,"invalid_timestamp");
  assert.equal(run(funnel,page({sessions:[{...s("s1","12"),ends_at:t("12","09:00")}]})).error,"invalid_session_interval");
  assert.equal(run(funnel,page({registration_fields:["email","email"]})).error,"duplicate_id");
});
test("reject active scheme, userinfo and malformed URLs; overlap stays visible",()=>{
  for(const u of ["javascript:alert(1)","https://user:pass@example.com/","https://example.com/\nabc","https://"])assert.equal(run(funnel,page({registration_url:u})).error,"invalid_https_url");
  const r=run(funnel,page({sessions:[s("s1","12"),s("s2","12")]})).result;
  assert.deepEqual(r.warnings,["overlapping_sessions:s1:s2"]);
});
test("future reminders ready only as drafts; follow-ups wait for evidence",()=>{
  const r=run(reminders,base());assert.equal(r.ok,true);assert.equal(r.result.execution_status,"draft_only");
  const c=r.result.candidates;assert.deepEqual(c.map(x=>x.scheduled_at),[t("11"),t("12","09:00"),t("12","13:00"),t("12","14:00")]);
  assert.deepEqual(c.map(x=>x.status),["draft_candidate","draft_candidate","not_ready","not_ready"]);
  assert.equal(c[2].reason,"session_not_ended");assert.ok(!("text" in c[2]));
  assert.ok(c.every(x=>x.requires_fresh_scope_and_consent_check));
});
test("withdrawn consent, expired future scope and cancelled registration suppress text",()=>{
  const a=base({consent:scopes(consent("withdrawn"))});
  assert.ok(run(reminders,a).result.candidates.slice(0,2).every(c=>c.reason==="consent_not_granted"&&!c.text));
  const b=base({consent:scopes(consent("granted",t("11","12:00")))});
  assert.deepEqual(run(reminders,b).result.candidates.slice(0,2).map(c=>c.reason),[null,"consent_expired"]);
  assert.ok(run(reminders,base({registration:evidence("cancelled")})).result.candidates.every(c=>c.reason==="registration_not_confirmed"&&!c.text));
});
test("missed follow-up and material link require final distinct supplied evidence",()=>{
  const after=t("12","12:00");
  const a=base({as_of:after,attendance:evidence("missed",t("12","11:30")),materials:{...evidence("granted",t("12","11:45")),url:"https://example.com/materials"}});
  const c=run(reminders,a).result.candidates;
  assert.deepEqual(c.map(x=>x.reason),["scheduled_time_elapsed","scheduled_time_elapsed",null,null]);
  assert.match(c[3].text,/https:\/\/example\.com\/materials/);
  assert.equal(run(reminders,{...a,attendance:evidence("unknown",after)}).result.candidates[2].reason,"missed_attendance_not_confirmed");
  const denied=run(reminders,{...a,materials:{...a.materials,status:"denied"}}).result.candidates[3];
  assert.equal(denied.reason,"materials_access_not_confirmed");assert.ok(!("text" in denied));
  assert.equal(run(reminders,{...a,materials:{...a.materials,url:null}}).result.candidates[3].reason,"materials_url_not_supplied");
});
test("future and premature attendance evidence, duplicate offsets and scope dates rejected",()=>{
  assert.equal(run(reminders,base({attendance:evidence("missed",t("09"))})).error,"premature_missed_evidence");
  assert.equal(run(reminders,base({attendance:evidence("attended",t("09"))})).error,"premature_attended_evidence");
  assert.equal(run(reminders,base({registration:evidence("confirmed",t("11"))})).error,"future_evidence");
  assert.equal(run(reminders,base({reminder_offsets_minutes:[60,60]})).error,"duplicate_id");
  assert.equal(run(reminders,base({consent:scopes(consent("granted",t("08")))})).error,"invalid_consent_window");
});
test("foreign participant, campaign, session or consent purpose rejected",()=>{
  assert.equal(run(reminders,base({registration:{...evidence("confirmed"),attendee_ref:"other"}})).error,"evidence_scope_mismatch");
  assert.equal(run(reminders,base({attendance:{...evidence("unknown"),session_id:"other"}})).error,"evidence_scope_mismatch");
  assert.equal(run(reminders,base({materials:{...evidence("unknown"),campaign_id:"other",url:null}})).error,"evidence_scope_mismatch");
  assert.equal(run(reminders,base({consent:scopes({...consent(),purpose:"materials"})})).error,"invalid_argument");
  assert.equal(run(reminders,base({consent:scopes({...consent(),attendee_ref:"other"})})).error,"evidence_scope_mismatch");
});
test("typed registration and handler fixture",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,null:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  const found=[];registerGetcourseWebinarPort({registerTool:(name,metadata,handler)=>found.push({name,metadata,handler})},{z,jsonText:x=>x,appToolMeta:{}});
  assert.deepEqual(found.map(x=>x.name),GETCOURSE_WEBINAR_DESCRIPTORS.map(x=>x.name));
  assert.deepEqual(GETCOURSE_WEBINAR_REQUIREMENTS,{[funnel]:["F369"],[reminders]:["F370"]});
  assert.equal(GETCOURSE_WEBINAR_SKILL.id,"luch-getcourse-sales");
  assert.ok(found.every(x=>x.metadata.annotations.readOnlyHint));
  assert.equal((await found[0].handler(page())).ok,true);
  assert.equal((await found[1].handler(base({reminder_offsets_minutes:[0]}))).isError,true);
});
