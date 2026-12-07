/** F326: supplied inbound origin review; no provider action or contact processing. */
import {str,id,stamp,en,bool,nullable,list,shape,READ_ONLY,unique,scope,instant,
  observed,canonicalText,digest,artifact,executeSupplied,registerSupplied,cmp}
  from "./core_getcourse_supplied_data.mjs";
const ref=str(512),sc={account_ref:id,workspace_ref:id},base={...sc,as_of:stamp},w={...sc,observed_at:stamp,source_ref:ref};
const origin={provider_ref:id,provider_account_ref:id,event_ref:id};
const event=shape({...w,...origin,kind:en("incoming_message","submitted_form","supported_ad_event"),occurred_at:stamp,
  status:en("confirmed","unknown","failed"),intake_authorized:bool,authorization_source_ref:nullable(ref),
  source_object_ref:id,campaign_ref:nullable(id)});
const receipt=shape({...w,...origin,receipt_ref:id,attempt_ref:id,lead_ref:nullable(id),
  status:en("created","accepted","failed","unknown")});
const defs=[{name:"crm_inbound_origin_review",title:"Review confirmed inbound lead origin",
  description:"Prepare supplied inbound-event attribution and deduplication review. No contact extraction or CRM lead creation.",
  requirements:["F326"],annotations:READ_ONLY,inputSchema:shape({...base,event,prior_receipts:list(receipt,300)})}];
function review(a){
  const now=instant(a.as_of,"as_of"),e=a.event,keys=Object.keys(sc);
  scope(e,a,keys,"event");observed(e.observed_at,now,"event.observed_at");
  const occurred=observed(e.occurred_at,instant(e.observed_at,"event.observed_at"),"event.occurred_at");
  unique(a.prior_receipts,r=>r.receipt_ref,"prior_receipts");
  const match=[],excluded=[],attempts=new Map();
  for(const r of a.prior_receipts){
    scope(r,a,keys,"prior_receipts");const at=observed(r.observed_at,now,"prior_receipts.observed_at");
    if(!Object.keys(origin).every(k=>r[k]===e[k])){excluded.push({receipt_ref:r.receipt_ref,reason:"different_origin"});continue;}
    if(at<occurred){excluded.push({receipt_ref:r.receipt_ref,reason:"receipt_precedes_event",source_ref:r.source_ref});continue;}
    match.push(r);
    if(!attempts.has(r.attempt_ref))attempts.set(r.attempt_ref,[]);
    attempts.get(r.attempt_ref).push(r);
  }
  const created=new Set(match.filter(r=>r.status==="created"&&r.lead_ref!==null).map(r=>r.lead_ref));
  const attempt_reviews=[...attempts].sort(([x],[y])=>cmp(x,y)).map(([attempt_ref,rs])=>{
    rs.sort((x,y)=>cmp(x.observed_at,y.observed_at)||cmp(x.receipt_ref,y.receipt_ref));
    const last=rs.at(-1),latest=rs.filter(r=>r.observed_at===last.observed_at);
    const latestStates=new Set(latest.map(r=>canonicalText([r.status,r.lead_ref])));
    const known=[...new Set(rs.filter(r=>r.status==="created"&&r.lead_ref!==null).map(r=>r.lead_ref))];
    const terminalFailure=rs.some(r=>r.status==="failed"),terminalCreation=rs.some(r=>r.status==="created");
    const conflict=latestStates.size>1||known.length>1||terminalFailure&&terminalCreation;
    const status=conflict?"conflicting":last.status==="created"&&last.lead_ref!==null?"created":
      known.length?"created_with_later_uncertainty":last.status==="failed"?"failed":"unresolved";
    return {attempt_ref,status,latest_receipt_refs:latest.map(r=>r.receipt_ref),
      known_created_lead_refs:known,receipt_refs:rs.map(r=>r.receipt_ref)};
  });
  const unresolved=attempt_reviews.some(r=>r.status==="unresolved"||r.status==="created_with_later_uncertainty");
  const conflict=attempt_reviews.some(r=>r.status==="conflicting");
  const invalidChronology=excluded.some(r=>r.reason==="receipt_precedes_event");
  const status=!e.intake_authorized||e.authorization_source_ref===null?"not_configured":
    e.status!=="confirmed"?"incoming_event_not_confirmed":created.size>1?"conflicting_supplied_leads":
    conflict?"conflicting_supplied_receipts":invalidChronology?"prior_receipt_chronology_unresolved":
    created.size===1&&unresolved?"existing_creation_with_unresolved_attempt":
    created.size===1?"existing_creation_receipt_supplied":unresolved?"prior_attempt_unresolved":
    match.length?"failed_attempt_review_needed":"draft_origin_metadata";
  const origin_key=digest(canonicalText([a.account_ref,a.workspace_ref,e.provider_ref,e.provider_account_ref,e.event_ref]));
  const doc={schema:"luch.crm-inbound-origin-review.v1",account_ref:a.account_ref,workspace_ref:a.workspace_ref,as_of:a.as_of,
    status,origin_key,source_event_ref:e.event_ref,source_ref:e.source_ref,matching_receipts:match,excluded_receipts:excluded,attempt_reviews,
    proposed_metadata:status==="draft_origin_metadata"?{origin_key,origin_kind:e.kind,provider_ref:e.provider_ref,provider_account_ref:e.provider_account_ref,
      event_ref:e.event_ref,source_object_ref:e.source_object_ref,campaign_ref:e.campaign_ref,occurred_at:e.occurred_at,source_ref:e.source_ref}:null,
    external_action_performed:false,lead_created:false,contact_processed:false,provider_verified:false};
  return {...doc,artifact:artifact("luch-crm-inbound-origin-review.json","application/json",doc)};
}
const handlers={crm_inbound_origin_review:review};
export const CRM9_DESCRIPTORS=defs.map(({requirements,...d})=>d);
export const CRM9_NAMES=defs.map(d=>d.name);
export const CRM9_REQUIREMENTS=Object.fromEntries(defs.map(d=>[d.name,d.requirements]));
export const CRM9_SKILL={id:"luch-crm-intelligence",requirements:["F326"],tools:CRM9_NAMES};
export const executeCrmCRM9=(name,args)=>executeSupplied(CRM9_DESCRIPTORS,handlers,name,args);
export const registerCrmCRM9Port=(s,deps)=>registerSupplied(CRM9_DESCRIPTORS,executeCrmCRM9,s,deps);
