/** LUCH ORD1 / F236: one authorized personal-call intent and supplied receipt review. */
import {
  str,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,scope,instant,observed,artifact,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
const ref=str(512);
const terminalStatuses=new Set(["completed","no_answer","failed"]);
const authorization=shape({
  account_ref:id,contact_ref:id,purpose_ref:id,call_allowed:bool,observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const capability=shape({
  account_ref:id,provider_ref:id,call_available:bool,recording_available:bool,observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const recordingPolicy=shape({
  account_ref:id,contact_ref:id,provider_ref:id,call_ref:id,
  notice_requirement:en("not_required","required","unknown"),
  notice_status:en("provided","not_provided","unknown"),
  consent_status:en("granted","not_granted","unknown"),
  observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const receipt=shape({
  receipt_id:id,account_ref:id,call_ref:id,contact_ref:id,provider_ref:id,purpose_ref:id,attempt_ref:id,
  status:en("accepted","ringing","answered","completed","no_answer","failed","unknown"),
  observed_at:stamp,duration_ms:nullable(integer(0,1_000_000_000)),
  result_status:en("confirmed","partial","unknown"),result_ref:nullable(id),result_summary:nullable(str(4000)),
  recording_status:en("not_requested","unavailable","available","unknown"),recording_ref:nullable(id),source_ref:ref
});
export const ORD1_CALL_DEFS=[
  {name:"personal_call_intent_review",title:"Prepare an authorized personal call plan",
    description:"Prepare one exact personal call intent from supplied contact binding, purpose, existing capability and permission evidence. No dial, contact, recording or legal claim.",
    requirements:["F236"],annotations:READ_ONLY,inputSchema:shape({
      as_of:stamp,account_ref:id,call_ref:id,contact_ref:id,provider_ref:id,purpose_ref:id,purpose:str(500),
      questions:list(str(1000),20),desired_result:str(1000),recording_requested:bool,
      authorization:nullable(authorization),capability:nullable(capability),recording_policy:nullable(recordingPolicy)
    })},
  {name:"personal_call_receipt_review",title:"Review a supplied personal call outcome",
    description:"Reconcile exact supplied call attempt receipts, confirmed outcome evidence and recording status. No dial, repeated attempt, recording access or provider read.",
    requirements:["F236"],annotations:READ_ONLY,inputSchema:shape({
      as_of:stamp,account_ref:id,call_ref:id,contact_ref:id,provider_ref:id,purpose_ref:id,receipts:list(receipt,200)
    })}
];
export const ORD1_CALL_SKILL={id:"luch-personal-assistant",requirements:["F236"],tools:ORD1_CALL_DEFS.map(d=>d.name)};
export const ORD1_CALL_HINTS=["phone call","telephone call","телефонный звонок","позвони"];
function currentWitness(w,a,keys,now,field){
  if(w===null)return false;
  scope(w,a,keys,field);
  const at=observed(w.observed_at,now,field+".observed_at");
  if(w.valid_until===null)return true;
  const expires=instant(w.valid_until,field+".valid_until");if(expires<at)fail("invalid_validity",field);
  return expires>=now;
}
function intent(a){
  const now=instant(a.as_of,"as_of");
  const configured=currentWitness(a.capability,a,["account_ref","provider_ref"],now,"capability")&&a.capability.call_available;
  const permitted=currentWitness(a.authorization,a,["account_ref","contact_ref","purpose_ref"],now,"authorization")&&a.authorization.call_allowed;
  let recordingStatus="not_requested";
  if(a.recording_requested){
    const policyCurrent=currentWitness(a.recording_policy,a,["account_ref","contact_ref","provider_ref","call_ref"],now,"recording_policy");
    const p=a.recording_policy;
    recordingStatus=!configured||!a.capability.recording_available?"not_configured":
      !policyCurrent?"missing_current_supplied_policy":
      p.consent_status!=="granted"?"recording_consent_not_established":
      p.notice_requirement==="unknown"?"notice_requirement_unknown":
      p.notice_requirement==="required"&&p.notice_status!=="provided"?"required_notice_not_established":
      "supplied_recording_evidence_current";
  }
  const status=!configured?"not_configured":!permitted?"authorization_not_established":
    a.recording_requested&&recordingStatus!=="supplied_recording_evidence_current"?"call_draft_recording_unresolved":"ready_source_only";
  const doc={schema:"luch.personal-call-intent.v1",as_of:a.as_of,account_ref:a.account_ref,call_ref:a.call_ref,
    contact_ref:a.contact_ref,provider_ref:a.provider_ref,purpose_ref:a.purpose_ref,purpose:a.purpose,questions:a.questions,
    desired_result:a.desired_result,status,capability_source_ref:a.capability?.source_ref??null,
    authorization_source_ref:a.authorization?.source_ref??null,recording_requested:a.recording_requested,
    recording_status:recordingStatus,recording_policy_source_ref:a.recording_policy?.source_ref??null,
    call_placed:false,recording_started:false};
  return {...doc,artifact:artifact("luch-personal-call-intent.json","application/json",doc)};
}
function receipts(a){
  const now=instant(a.as_of,"as_of");unique(a.receipts,r=>r.receipt_id,"receipts");
  const attempts=new Map(),unmatched=[];
  for(const [i,r] of a.receipts.entries()){
    const f="receipts["+i+"]";scope(r,a,["account_ref"],f);observed(r.observed_at,now,f+".observed_at");
    if(["call_ref","contact_ref","provider_ref","purpose_ref"].some(k=>r[k]!==a[k])){
      unmatched.push({receipt_id:r.receipt_id,reason:"different_call_scope"});continue;
    }
    if(r.result_status==="confirmed"&&(r.status!=="completed"||r.result_ref===null))fail("inconsistent_confirmed_result",f);
    if((r.recording_status==="available")!==(r.recording_ref!==null))fail("inconsistent_recording_ref",f);
    if(!attempts.has(r.attempt_ref))attempts.set(r.attempt_ref,[]);
    attempts.get(r.attempt_ref).push(r);
  }
  const rows=[...attempts].map(([attempt_ref,rs])=>{
    rs.sort((x,y)=>cmp(x.observed_at,y.observed_at)||cmp(x.receipt_id,y.receipt_id));
    const last=rs.at(-1),latest=rs.filter(x=>x.observed_at===last.observed_at);
    const resultRefs=[...new Set(rs.filter(x=>x.result_status==="confirmed").map(x=>x.result_ref))];
    const states=new Set(latest.map(x=>x.status+"|"+x.result_status+"|"+(x.result_ref||"")));
    const terminal=rs.filter(x=>terminalStatuses.has(x.status));
    const terminalConflict=new Set(terminal.map(x=>x.status)).size>1;
    const status=terminalConflict||resultRefs.length>1||states.size>1?"conflicting_receipts":
      last.status==="completed"&&last.result_status==="confirmed"?"supplied_completed_result":
      resultRefs.length?"confirmed_result_with_later_uncertainty":
      last.status==="completed"?"call_completed_result_unconfirmed":
      last.status==="answered"?"answered_not_completed":last.status;
    return {attempt_ref,status,latest_receipt_ids:latest.map(x=>x.receipt_id),latest_receipts:latest,
      terminal_receipt_ids:terminal.map(x=>x.receipt_id),confirmed_result_refs:resultRefs};
  });
  const success=rows.filter(x=>x.status==="supplied_completed_result");
  const state=success.length===1&&rows.length===1?"supplied_completed_result":
    success.length||rows.length>1?"reconcile_multiple_or_uncertain_attempts":rows[0]?.status??"missing_receipt";
  return {as_of:a.as_of,account_ref:a.account_ref,call_ref:a.call_ref,contact_ref:a.contact_ref,provider_ref:a.provider_ref,purpose_ref:a.purpose_ref,
    attempts:rows,unmatched_receipts:unmatched,status:state,
    confirmed_requested_result:state==="supplied_completed_result",
    recommendation:state==="supplied_completed_result"?"no_further_call_action":"reconcile_existing_attempt_before_any_repeat",
    call_placed:false,recording_accessed:false};
}
export const ORD1_CALL_HANDLERS={personal_call_intent_review:intent,personal_call_receipt_review:receipts};
