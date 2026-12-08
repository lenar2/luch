import test from "node:test";
import assert from "node:assert/strict";
import {executeOrdinaryORD1,ORD1_NAMES,ORD1_REQUIREMENTS,ORD1_SKILLS} from "../app/core_ordinary_intelligence_ord1.mjs";
import {digest} from "../app/core_getcourse_supplied_data.mjs";
const as_of="2026-12-07T08:00:00Z",account_ref="account",at="2026-12-06T00:00:00Z";
function run(name,args){const r=executeOrdinaryORD1(name,{as_of,account_ref,...args});assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_status,"not_configured");assert.equal(r.provider_action,"none");return r.result;}
const listing={listing_id:"l1",provider_ref:"source",kind:"contract",title:"Design a report",summary:"Create an editable design report",
  posted_at:at,deadline:"2026-12-10T00:00:00Z",work_mode:"remote",status:"open",currency:"USD",budget_min_minor:10000,
  budget_max_minor:20000,required_hours:4,skill_tags:["design"],url:"https://example.com/listing",source_ref:"listing"};
test("F201: search supplied listings with exact dedup and explicit constraints",()=>{
  const snapshot={account_ref,snapshot_id:"s1",observed_at:at,completeness:"partial",source_ref:"supplied-list",
    listings:[listing,{...listing},{...listing,listing_id:"closed",status:"closed"},{...listing,listing_id:"low",budget_min_minor:100,budget_max_minor:200}]};
  const criteria={terms:["design"],match_mode:"all",kinds:["contract"],work_modes:["remote"],include_unknown_status:false,
    minimum_budget_minor:1000,currency:"USD",posted_not_before:null,deadline_not_before:null,limit:10};
  const r=run("lead_supplied_opportunity_search",{snapshot,criteria});
  assert.equal(r.matched_count,1);assert.equal(r.duplicate_count,1);assert.equal(r.listings[0].listing_id,"l1");
  assert.equal(r.excluded_reason_counts.closed_or_expired,1);assert.equal(r.excluded_reason_counts.below_minimum,1);
  assert.equal(r.provider_search_performed,false);assert.equal(r.contact_collected,false);
});
test("F202: exact fit criteria and unknown requirement evidence",()=>{
  const requirements=[{requirement_id:"r1",description:"Can prepare editable report",mandatory:true,source_ref:"requirement"},{requirement_id:"r2",description:"Can use supplied layout",mandatory:true,source_ref:"requirement"}];
  const evidence=[{evidence_id:"e1",requirement_id:"r1",status:"meets",source_ref:"portfolio"}];
  const constraints={allowed_work_modes:["remote"],available_start:"2026-12-08T00:00:00Z",available_hours:6,minimum_fee_minor:5000,currency:"USD"};
  const r=run("lead_opportunity_fit_review",{listing,requirements,evidence,constraints});
  assert.equal(r.status,"needs_information");assert.equal(r.confirmed_mandatory_count,1);
  const complete=run("lead_opportunity_fit_review",{listing,requirements,evidence:[...evidence,{evidence_id:"e2",requirement_id:"r2",status:"meets",source_ref:"sample"}],constraints});
  assert.equal(complete.status,"fits_supplied_criteria");assert.equal(complete.proposal_submitted,false);
});
test("F201: a listing posted after the snapshot cannot become a match",()=>{
  const snapshot={account_ref,snapshot_id:"s1",observed_at:at,completeness:"complete",source_ref:"supplied-list",
    listings:[listing,{...listing,listing_id:"later",posted_at:"2026-12-06T01:00:00Z"}]};
  const criteria={terms:[],match_mode:"all",kinds:[],work_modes:[],include_unknown_status:false,
    minimum_budget_minor:null,currency:null,posted_not_before:null,deadline_not_before:null,limit:10};
  const r=run("lead_supplied_opportunity_search",{snapshot,criteria});
  assert.deepEqual(r.listings.map(x=>x.listing_id),["l1"]);
  assert.equal(r.excluded_reason_counts.posted_after_snapshot,1);
});
test("F206: confirmed price drop, partial absence and stable notification identity",()=>{
  const scope_ref="products",resource_kind="prices";
  const item=(item_ref,price)=>({item_ref,fields:[{field_id:"price",type:"integer",value:price,unit:"USD-minor"}],source_ref:"item-"+item_ref});
  const a={account_ref,scope_ref,resource_kind,snapshot_id:"s1",observed_at:"2026-12-05T00:00:00Z",coverage:"complete",items:[item("a",1000),item("b",500)],source_ref:"old"};
  const b={...a,snapshot_id:"s2",observed_at:at,coverage:"partial",items:[item("a",800),item("c",600)],source_ref:"new"};
  const rules=[{rule_id:"drop",item_ref:null,field_id:"price",kind:"decrease_at_least",threshold:100,target_value:null,target_unit:"USD-minor"},{rule_id:"new",item_ref:null,field_id:null,kind:"item_added",threshold:null,target_value:null,target_unit:null}];
  const args={scope_ref,resource_kind,baseline:a,current:b,rules,already_notified_draft_ids:[]};
  const r=run("automation_supplied_snapshot_monitor",args);
  assert.equal(r.notification_draft.change_count,2);assert.equal(r.uncertain_observations[0].kind,"absence_in_partial_current");
  assert.equal(r.changes.find(x=>x.item_ref==="a").delta,-200);assert.equal(r.notification_sent,false);
  const again=run("automation_supplied_snapshot_monitor",{...args,rules:rules.slice().reverse(),already_notified_draft_ids:[r.notification_draft.draft_id]});
  assert.equal(again.notification_draft.status,"previous_notification_id_supplied");
});
const call={call_ref:"call1",contact_ref:"existing-contact",provider_ref:"phone-provider",purpose_ref:"purpose1"};
test("F236: one exact supplied call authorization, no dial or recording",()=>{
  const authorization={account_ref,contact_ref:call.contact_ref,purpose_ref:call.purpose_ref,call_allowed:true,observed_at:at,valid_until:null,source_ref:"user-consent"};
  const capability={account_ref,provider_ref:call.provider_ref,call_available:true,recording_available:true,observed_at:at,valid_until:null,source_ref:"provider-capability"};
  const args={...call,purpose:"Confirm reservation time",questions:["Is the reservation at noon?"],desired_result:"Confirmed time",recording_requested:false,authorization,capability,recording_policy:null};
  const r=run("personal_call_intent_review",args);
  assert.equal(r.status,"ready_source_only");assert.equal(r.call_placed,false);assert.equal(r.artifact.sha256,digest(r.artifact.text));
  const unresolved=run("personal_call_intent_review",{...args,recording_requested:true});
  assert.equal(unresolved.status,"call_draft_recording_unresolved");assert.equal(unresolved.recording_started,false);
});
test("F236: accepted attempt versus exact completed requested result",()=>{
  const accepted={...call,account_ref,receipt_id:"r1",attempt_ref:"attempt1",status:"accepted",observed_at:at,duration_ms:null,
    result_status:"unknown",result_ref:null,result_summary:null,recording_status:"not_requested",recording_ref:null,source_ref:"accepted"};
  let r=run("personal_call_receipt_review",{...call,receipts:[accepted]});
  assert.equal(r.confirmed_requested_result,false);assert.equal(r.status,"accepted");
  const completed={...accepted,receipt_id:"r2",status:"completed",observed_at:"2026-12-06T01:00:00Z",duration_ms:60000,
    result_status:"confirmed",result_ref:"result1",result_summary:"Confirmed noon",source_ref:"completed"};
  r=run("personal_call_receipt_review",{...call,receipts:[accepted,completed]});
  assert.equal(r.confirmed_requested_result,true);assert.equal(r.recommendation,"no_further_call_action");
  assert.equal(r.call_placed,false);
});
test("canonical four F-IDs and five exact source tools",()=>{
  assert.equal(ORD1_NAMES.length,5);assert.equal(new Set(ORD1_NAMES).size,5);
  assert.deepEqual([...new Set(Object.values(ORD1_REQUIREMENTS).flat())].sort(),["F201","F202","F206","F236"]);
  assert.equal(ORD1_SKILLS.length,3);
});
test("F236: mutually exclusive terminal outcomes conflict within one call attempt",()=>{
  const noAnswer={...call,account_ref,receipt_id:"r1",attempt_ref:"attempt1",status:"no_answer",observed_at:at,duration_ms:null,
    result_status:"unknown",result_ref:null,result_summary:null,recording_status:"not_requested",recording_ref:null,source_ref:"no-answer"};
  const completed={...noAnswer,receipt_id:"r2",status:"completed",observed_at:"2026-12-06T01:00:00Z",duration_ms:60000,
    result_status:"confirmed",result_ref:"result1",result_summary:"Confirmed noon",source_ref:"completed"};
  const review=state=>run("personal_call_receipt_review",{...call,receipts:[state,completed]});
  const conflict=review(noAnswer);
  assert.equal(conflict.status,"conflicting_receipts");
  assert.equal(conflict.confirmed_requested_result,false);
  assert.deepEqual(conflict.attempts[0].terminal_receipt_ids,["r1","r2"]);
  assert.equal(review({...noAnswer,status:"answered"}).confirmed_requested_result,true);
});
