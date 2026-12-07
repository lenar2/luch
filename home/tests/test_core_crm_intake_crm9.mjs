import test from "node:test";
import assert from "node:assert/strict";
import {executeCrmCRM9 as run} from "../app/core_crm_intake_crm9.mjs";
const t="2026-12-07T10:00:00Z",b={account_ref:"ac",workspace_ref:"ws"},base={...b,as_of:t},w={...b,observed_at:t,source_ref:"source"};
const event={...w,provider_ref:"forms",provider_account_ref:"pa",event_ref:"e",kind:"submitted_form",occurred_at:t,status:"confirmed",
  intake_authorized:true,authorization_source_ref:"owner-consent",source_object_ref:"form1",campaign_ref:null};
test("F326 supplied authorized origin draft and exact receipt dedup",()=>{
  const args={...base,event,prior_receipts:[]};
  let r=run("crm_inbound_origin_review",args);
  assert.equal(r.ok,true);assert.equal(r.provider_status,"not_configured");assert.equal(r.result.status,"draft_origin_metadata");assert.equal(r.result.lead_created,false);
  const receipt={...w,provider_ref:"forms",provider_account_ref:"pa",event_ref:"e",receipt_ref:"r",attempt_ref:"a",lead_ref:"lead",status:"created"};
  r=run("crm_inbound_origin_review",{...args,prior_receipts:[receipt]});
  assert.equal(r.result.status,"existing_creation_receipt_supplied");assert.equal(r.result.proposed_metadata,null);
  assert.equal(run("crm_inbound_origin_review",{...args,event:{...event,intake_authorized:false}}).result.status,"not_configured");
});
const later="2026-12-07T10:15:00Z",end="2026-12-07T11:00:00Z";
const args=(receipts)=>({...base,as_of:end,event,prior_receipts:receipts});
const receipt=(receipt_ref,attempt_ref,status,observed_at,lead_ref=null)=>({...w,observed_at,provider_ref:"forms",
  provider_account_ref:"pa",event_ref:"e",receipt_ref,attempt_ref,status,lead_ref});
test("same attempt accepted then terminal failure is no longer unresolved; never drafts a retry",()=>{
  const r=run("crm_inbound_origin_review",args([receipt("a","try1","accepted",t),receipt("b","try1","failed",later)])).result;
  assert.equal(r.status,"failed_attempt_review_needed");
  assert.equal(r.attempt_reviews[0].status,"failed");
  assert.equal(r.proposed_metadata,null);
});
test("different attempt remains unresolved despite a prior final failure or known creation",()=>{
  let r=run("crm_inbound_origin_review",args([receipt("a","try1","failed",t),receipt("b","try2","accepted",later)])).result;
  assert.equal(r.status,"prior_attempt_unresolved");
  r=run("crm_inbound_origin_review",args([receipt("a","try1","created",t,"lead"),receipt("b","try2","accepted",later)])).result;
  assert.equal(r.status,"existing_creation_with_unresolved_attempt");assert.equal(r.proposed_metadata,null);
});
test("terminal contradiction and pre-event supplied receipt cannot establish a clean lead outcome",()=>{
  let r=run("crm_inbound_origin_review",args([receipt("a","try1","created",t,"lead"),receipt("b","try1","failed",later)])).result;
  assert.equal(r.status,"conflicting_supplied_receipts");assert.equal(r.proposed_metadata,null);
  r=run("crm_inbound_origin_review",args([receipt("old","try1","created","2026-12-07T09:00:00Z","lead")])).result;
  assert.equal(r.status,"prior_receipt_chronology_unresolved");assert.equal(r.proposed_metadata,null);
  assert.equal(r.excluded_receipts[0].reason,"receipt_precedes_event");
});
test("same-time conflicting observations and later uncertainty remain review-only",()=>{
  let r=run("crm_inbound_origin_review",args([receipt("a","try1","accepted",t),receipt("b","try1","failed",t)])).result;
  assert.equal(r.status,"conflicting_supplied_receipts");
  r=run("crm_inbound_origin_review",args([receipt("a","try1","created",t,"lead"),receipt("b","try1","unknown",later)])).result;
  assert.equal(r.status,"existing_creation_with_unresolved_attempt");
  assert.equal(r.attempt_reviews[0].status,"created_with_later_uncertainty");
  assert.equal(r.proposed_metadata,null);
});
