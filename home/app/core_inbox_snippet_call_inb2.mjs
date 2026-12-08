/** LUCH INB2 / F316,F321. Literal verified fact rendering and missed-call draft review. */
import {
  str,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,unique,scope,
  instant,observed,suppliedHttps,canonicalText,artifact,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
const ref=str(512);
const scalar={anyOf:[str(4000),integer(-1_000_000_000_000,1_000_000_000_000),bool,{type:"null"}]};
const slot=shape({slot_id:id,type:en("text","integer","boolean","date","https_reference"),scope:en("account","thread"),required:bool});
const snippet=shape({
  account_ref:id,thread_ref:nullable(id),snippet_ref:id,revision:id,body:str(12000),
  slots:list(slot,60),approved:bool,observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const fact=shape({
  account_ref:id,thread_ref:nullable(id),fact_ref:id,slot_id:id,scope:en("account","thread"),
  value:scalar,verification:en("verified","unverified","unknown"),observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const missedCall=shape({
  account_ref:id,event_ref:id,call_ref:id,contact_ref:id,provider_ref:id,
  status:en("missed","no_answer","answered","unknown"),observed_at:stamp,source_ref:ref
});
const channel=shape({
  account_ref:id,contact_ref:id,purpose_ref:id,channel_ref:id,kind:en("chat","email","phone"),
  available:bool,authorization:en("granted","denied","unknown"),observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const followupReceipt=shape({
  account_ref:id,event_ref:id,contact_ref:id,purpose_ref:id,followup_ref:id,channel_ref:id,receipt_ref:id,attempt_ref:id,
  status:en("accepted","sent","delivered","read","failed","unknown"),observed_at:stamp,source_ref:ref
});
export const INB2_SNIPPET_DEFS=[
  {name:"inbox_verified_snippet_draft",title:"Render a verified-fact reply snippet",
    description:"Render only exact literal slots in one supplied approved snippet revision using current verified same-scope facts, leaving missing/conflicting slots unresolved. No eval, retrieval or send.",
    requirements:["F316"],annotations:READ_ONLY,inputSchema:shape({
      as_of:stamp,account_ref:id,thread_ref:id,snippet,expected_revision:id,facts:list(fact,300)
    })},
  {name:"inbox_missed_call_followup_review",title:"Review a missed-call follow-up draft",
    description:"Prepare one user-supplied follow-up text for an exact missed call through a supplied eligible contact channel and reconcile previous receipts. No dial or send.",
    requirements:["F321"],annotations:READ_ONLY,inputSchema:shape({
      as_of:stamp,account_ref:id,purpose_ref:id,followup_ref:id,call:missedCall,
      channels:list(channel,30),channel_priority:list(id,30),prior_receipts:list(followupReceipt,200),message_draft:str(6000)
    })}
];
function witnessCurrent(w,now,field){
  const at=observed(w.observed_at,now,field+".observed_at");
  if(w.valid_until===null)return true;
  const until=instant(w.valid_until,field+".valid_until");if(until<at)fail("invalid_validity",field);
  return until>=now;
}
function typedValue(slot,value,field){
  if(value===null)return null;
  if(slot.type==="integer"){if(!Number.isSafeInteger(value))fail("fact_type_mismatch",field);return String(value);}
  if(slot.type==="boolean"){if(typeof value!=="boolean")fail("fact_type_mismatch",field);return value?"true":"false";}
  if(typeof value!=="string")fail("fact_type_mismatch",field);
  if(slot.type==="date"){
    if(!/^\d{4}-\d{2}-\d{2}$/u.test(value))fail("invalid_date",field);
    instant(value+"T00:00:00Z",field);
  }
  if(slot.type==="https_reference")return suppliedHttps(value,field);
  return value;
}
function snippetDraft(a){
  const now=instant(a.as_of,"as_of"),s=a.snippet;scope(s,a,["account_ref"],"snippet");
  if(s.thread_ref!==null&&s.thread_ref!==a.thread_ref)fail("snippet_thread_scope_mismatch","snippet.thread_ref");
  if(s.revision!==a.expected_revision)fail("snippet_revision_mismatch","expected_revision");
  const current=witnessCurrent(s,now,"snippet");
  unique(s.slots,x=>x.slot_id,"snippet.slots");unique(a.facts,x=>x.fact_ref,"facts");
  const slots=new Map(s.slots.map(x=>[x.slot_id,x]));
  const placeholders=new Set([...s.body.matchAll(/\{\{([A-Za-z0-9_-]+)\}\}/gu)].map(m=>m[1]));
  const leftover=s.body.replace(/\{\{[A-Za-z0-9_-]+\}\}/gu,"");
  if(leftover.includes("{{")||leftover.includes("}}"))fail("invalid_literal_placeholder","snippet.body");
  for(const key of placeholders)if(!slots.has(key))fail("undeclared_placeholder","snippet.body");
  for(const slot of s.slots)if(slot.required&&!placeholders.has(slot.slot_id))
    fail("required_slot_missing_from_body","snippet.body");
  const grouped=new Map(),ignored=[];
  for(const [i,f] of a.facts.entries()){
    const field="facts["+i+"]";scope(f,a,["account_ref"],field);
    const valid=witnessCurrent(f,now,field),spec=slots.get(f.slot_id);
    const reason=!spec?"unknown_slot":spec.scope!==f.scope?"fact_scope_type_mismatch":
      f.scope==="thread"&&f.thread_ref!==a.thread_ref||f.scope==="account"&&f.thread_ref!==null?"fact_thread_scope_mismatch":
      f.verification!=="verified"?"unverified_fact":!valid?"expired_fact":f.value===null?"missing_fact_value":null;
    if(reason){ignored.push({fact_ref:f.fact_ref,reason});continue;}
    if(!placeholders.has(f.slot_id)){ignored.push({fact_ref:f.fact_ref,reason:"slot_not_used_in_body"});continue;}
    const value=typedValue(spec,f.value,field+".value");
    if(!grouped.has(f.slot_id))grouped.set(f.slot_id,[]);
    grouped.get(f.slot_id).push({...f,rendered_value:value});
  }
  const values=new Map();
  const rows=[...placeholders].map(k=>{
    const facts=grouped.get(k)||[],distinct=new Set(facts.map(f=>f.rendered_value));
    const status=!facts.length?"missing_verified_fact":distinct.size>1?"conflicting_verified_facts":"verified_value_supplied";
    if(status==="verified_value_supplied")values.set(k,facts[0].rendered_value);
    return {slot_id:k,required:slots.get(k).required,status,fact_refs:facts.map(f=>f.fact_ref),source_refs:facts.map(f=>f.source_ref)};
  });
  const status=!s.approved?"snippet_not_approved":!current?"snippet_expired":rows.some(x=>x.status!=="verified_value_supplied")?"unresolved_placeholders":"draft_ready";
  const rendered=!s.approved||!current?null:s.body.replace(/\{\{([A-Za-z0-9_-]+)\}\}/gu,(match,k)=>values.has(k)?values.get(k):match);
  return {as_of:a.as_of,account_ref:a.account_ref,thread_ref:a.thread_ref,snippet_ref:s.snippet_ref,revision:s.revision,
    snippet_source_ref:s.source_ref,status,slots:rows,ignored_facts:ignored,draft_text:rendered,
    artifact:rendered===null?null:artifact("luch-verified-reply-draft.txt","text/plain",rendered),message_sent:false};
}
function missed(a){
  const now=instant(a.as_of,"as_of"),c=a.call;scope(c,a,["account_ref"],"call");observed(c.observed_at,now,"call.observed_at");
  unique(a.channels,x=>x.channel_ref,"channels");unique(a.channel_priority,x=>x,"channel_priority");
  unique(a.prior_receipts,x=>x.receipt_ref,"prior_receipts");
  const eligible=[],channelRows=[];
  for(const [i,ch] of a.channels.entries()){
    const f="channels["+i+"]";scope(ch,a,["account_ref","purpose_ref"],f);
    const current=witnessCurrent(ch,now,f);
    const status=ch.contact_ref!==c.contact_ref?"different_contact":!current?"expired_channel_witness":
      ch.authorization!=="granted"?"channel_authorization_not_established":!ch.available?"channel_unavailable":"supplied_eligible_channel";
    channelRows.push({channel_ref:ch.channel_ref,kind:ch.kind,status,source_ref:ch.source_ref});
    if(status==="supplied_eligible_channel")eligible.push(ch);
  }
  const matching=[],unmatched=[];
  for(const [i,r] of a.prior_receipts.entries()){
    scope(r,a,["account_ref"],"prior_receipts["+i+"]");observed(r.observed_at,now,"prior_receipts["+i+"].observed_at");
    const exact=r.event_ref===c.event_ref&&r.contact_ref===c.contact_ref&&r.purpose_ref===a.purpose_ref&&r.followup_ref===a.followup_ref;
    if(exact)matching.push(r);else unmatched.push({receipt_ref:r.receipt_ref,reason:"different_followup_scope"});
  }
  const priorEffect=matching.some(r=>["sent","delivered","read"].includes(r.status));
  const latestAttempts = new Map();
  for (const receipt of matching) {
    const key = canonicalText([receipt.channel_ref, receipt.attempt_ref]);
    const prior = latestAttempts.get(key);
    const pending = receipt.status === "accepted" || receipt.status === "unknown";
    if (!prior || receipt.observed_at > prior.observedAt) {
      latestAttempts.set(key, { observedAt: receipt.observed_at, pending });
    } else if (receipt.observed_at === prior.observedAt && pending) {
      prior.pending = true;
    }
  }
  const unresolved = [...latestAttempts.values()].some(attempt => attempt.pending);
  const prioritized=a.channel_priority.map(k=>eligible.find(x=>x.channel_ref===k)).filter(Boolean);
  const selected=prioritized[0]??(eligible.length===1?eligible[0]:null);
  const status=!["missed","no_answer"].includes(c.status)?"missed_call_not_established":
    priorEffect?"existing_followup_effect_supplied":unresolved?"existing_followup_unresolved":matching.length?"existing_failed_attempt_review":
    !eligible.length?"not_configured":!selected?"channel_choice_unresolved":"draft_ready";
  const doc={schema:"luch.inbox-missed-call-followup.v1",as_of:a.as_of,account_ref:a.account_ref,purpose_ref:a.purpose_ref,
    followup_ref:a.followup_ref,call:c,status,channels:channelRows,
    selected_channel_ref:status==="draft_ready"?selected.channel_ref:null,
    selected_channel_kind:status==="draft_ready"?selected.kind:null,
    draft_text:status==="draft_ready"?a.message_draft:null,
    prior_receipts:matching,unmatched_receipts:unmatched,
    call_placed:false,message_sent:false,contact_performed:false};
  return {...doc,artifact:artifact("luch-missed-call-followup.json","application/json",doc)};
}
export const INB2_SNIPPET_HANDLERS={inbox_verified_snippet_draft:snippetDraft,inbox_missed_call_followup_review:missed};
