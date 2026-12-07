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
