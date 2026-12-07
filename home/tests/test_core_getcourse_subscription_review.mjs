import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {executeGetcourseSubscription as run,registerGetcourseSubscriptionPort,
  GETCOURSE_SUBSCRIPTION_NAMES,GETCOURSE_SUBSCRIPTION_REQUIREMENTS} from "../app/core_getcourse_subscription_review.mjs";

const renewal="getcourse_subscription_renewal_review",failed="getcourse_failed_renewal_review",
  continuity="getcourse_subscription_continuity_review",self="getcourse_subscription_self_service_draft",plan="getcourse_subscription_plan_transition_draft";
const scope={school_id:"school1",customer_ref:"customer1",subscription_id:"sub1"};
const denom={currency:"USD",minor_unit_exponent:2};
const t=(d,h="10:00")=>"2026-12-"+d+"T"+h+":00Z";
const sub=(extra={})=>({...scope,...denom,product_id:"course1",plan_id:"basic",revision_id:"r1",source_id:"sub_export",observed_at:t("07"),
  status:"active",renewal_mode:"manual",billing_state:"current",payment_method_state:"available",period_start:t("01"),period_end:t("15"),
  next_renewal_at:t("15"),access_through:t("15"),renewal_amount_minor_units:2000,purchase_refs:["p1"],access_refs:["a1"],...extra});
const terms=(extra={})=>({...scope,product_id:"course1",plan_id:"basic",terms_revision_id:"v1",source_id:"terms1",observed_at:t("06"),valid_until:t("30"),
  supported_actions:["manual_renewal","automatic_renewal","update_payment_method","pause","resume","cancel","set_manual_renewal","disable_automatic_renewal","change_plan"],...extra});
const intent=(action,extra={})=>({...scope,revision_id:"r1",action,source_id:"request1",observed_at:t("07"),state:"confirmed",...extra});
const args=(extra={})=>({...scope,as_of:t("07"),subscription:sub(),terms:terms(),...extra});
const renewArgs=(extra={})=>args({requested_mode:"manual",intent:intent("manual_renewal"),...extra});
const failure=(extra={})=>({...scope,attempt_id:"attempt1",source_id:"failure1",occurred_at:t("06"),observed_at:t("06","11:00"),
  reason:"payment_declined",payment_state:"none_posted_confirmed",payment_source_id:"payment1",payment_observed_at:t("07"),provider_next_retry_at:null,...extra});
const consent=(extra={})=>({...scope,purpose:"renewal_failure_notice",source_id:"consent1",observed_at:t("05"),state:"granted",valid_until:t("10"),...extra});
const failedArgs=(extra={})=>args({subscription:sub({billing_state:"failed"}),language:"en",failure:failure(),notification_consent:consent(),...extra});
const activity=(extra={})=>({...scope,course_id:"course1",learner_ref:"learner1",link_source_id:"enrollment1",source_id:"activity1",observed_at:t("07"),
  window_start:t("01"),window_end:t("06"),state:"no_activity_observed_in_covered_window",...extra});
const event=(event_id,kind,day="06",extra={})=>({...scope,event_id,source_id:event_id+"_source",observed_at:t("07"),occurred_at:t(day),kind,...extra});
const contArgs=(extra={})=>args({activity_evidence:activity(),max_activity_age_days:7,purchase_history:[],renewal_due_window_days:10,...extra});
const effect=(action,extra={})=>({...scope,revision_id:"r1",action,source_id:"effect1",observed_at:t("07"),effective_at:t("08"),
  resulting_status:"cancelled",resulting_renewal_mode:"off",resulting_access_through:t("15"),...extra});
const selfArgs=(extra={})=>args({requested_action:"cancel",intent:intent("cancel"),effect:effect("cancel"),...extra});
const target=(extra={})=>({...scope,...denom,product_id:"course1",plan_id:"premium",source_id:"target1",observed_at:t("07"),
  renewal_amount_minor_units:3000,availability:"available",...extra});
const transition=(extra={})=>({...scope,...denom,from_revision_id:"r1",target_product_id:"course1",target_plan_id:"premium",source_id:"transition1",
  observed_at:t("07"),valid_until:t("30"),effective_at:t("08"),preserved_purchase_refs:["p1"],preserved_access_refs:["a1"],
  resulting_access_through:t("15"),adjustment_kind:"pay",adjustment_minor_units:500,...extra});
const planArgs=(extra={})=>args({intent:intent("change_plan"),target_plan:target(),transition_terms:transition(),...extra});
function artifactCheck(a){assert.equal(a.bytes,Buffer.byteLength(a.text));assert.equal(a.sha256,createHash("sha256").update(a.text).digest("hex"));return JSON.parse(a.text);}

test("F355 manual and automatic renewal evidence produces a draft only",()=>{
  const manual=run(renewal,renewArgs());assert.equal(manual.ok,true);assert.equal(manual.provider_status,"not_configured");
  assert.equal(manual.result.status,"draft_candidate");assert.equal(manual.result.candidate.expected_revision_id,"r1");
  assert.equal(manual.result.renewal_performed,false);
  const auto=run(renewal,renewArgs({requested_mode:"automatic",intent:intent("automatic_renewal")}));
  assert.equal(auto.result.status,"draft_candidate");assert.equal(auto.result.requested_action,"automatic_renewal");
  assert.equal(run(renewal,renewArgs({subscription:sub({billing_state:"pending"})})).result.status,"payment_state_needs_reconciliation");
  assert.equal(run(renewal,renewArgs({intent:intent("manual_renewal",{state:"withdrawn"})})).result.status,"intent_withdrawn");
  assert.equal(run(renewal,renewArgs({intent:intent("manual_renewal",{revision_id:"other"})})).error,"intent_scope_or_revision_mismatch");
});
test("F355 existing automatic renewal, stale terms, and unavailable method are separate states",()=>{
  const a=renewArgs({requested_mode:"automatic",intent:intent("automatic_renewal")});
  assert.equal(run(renewal,{...a,subscription:sub({renewal_mode:"automatic"})}).result.status,"automatic_renewal_already_configured_in_supplied_record");
  assert.equal(run(renewal,{...a,terms:terms({observed_at:t("01"),valid_until:t("06")})}).result.status,"terms_not_configured_or_stale");
  assert.equal(run(renewal,{...a,subscription:sub({payment_method_state:"unavailable"})}).result.status,"payment_method_needs_review");
});
test("F356 a confirmed failed attempt and consent can produce a notice draft, never a retry or send",()=>{
  const r=run(failed,failedArgs()).result;assert.equal(r.status,"failure_evidence_review");
  assert.ok(r.notification_draft.text.includes("do not repeat"));assert.equal(r.notification_draft.consent_source_id,"consent1");
  assert.equal(r.notification_sent,false);assert.equal(r.retry_performed,false);assert.equal(r.method_changed,false);
  assert.equal(run(failed,failedArgs({notification_consent:null})).result.notification_draft,null);
  assert.equal(run(failed,failedArgs({notification_consent:consent({state:"withdrawn"})})).result.notification_draft,null);
  assert.equal(run(failed,failedArgs({notification_consent:consent({valid_until:t("06")})})).result.notification_draft,null);
});
test("F356 posted, unknown, stale and existing provider retry suppress additional charge suggestions",()=>{
  for(const [f,state] of [[failure({payment_state:"posted"}),"posted_payment_review"],[failure({payment_state:"pending"}),"payment_outcome_unknown_or_in_flight"],
    [failure({payment_observed_at:t("06")}),"payment_outcome_unknown_or_in_flight"],[failure({provider_next_retry_at:t("08")}),"existing_provider_retry_scheduled_review"]]){
    const r=run(failed,failedArgs({failure:f})).result;assert.equal(r.status,state);assert.equal(r.notification_draft,null);
  }
  assert.equal(run(failed,failedArgs({failure:failure({customer_ref:"other"})})).error,"scope_mismatch");
});
test("F357 scoped recent activity and explicit history produce explainable observations, not predictions",()=>{
  const r=run(continuity,contArgs({purchase_history:[event("e1","renewal_confirmed","05"),event("e2","renewal_failed")]})).result;
  assert.deepEqual(r.signals.map(s=>s.kind),["latest_renewal_failure_observed","renewal_due_in_supplied_window","no_activity_observed_in_supplied_covered_window"]);
  assert.equal(r.signals[2].source_id,"activity1");assert.equal(r.signals[2].link_source_id,"enrollment1");
  assert.equal(r.review_status,"evidenced_signals_for_human_review");assert.ok(!("churn_probability" in r));
  const old=run(continuity,contArgs({max_activity_age_days:0,activity_evidence:activity()})).result;
  assert.equal(old.activity_evidence_state,"stale_activity_evidence");assert.ok(old.signals.every(s=>!s.kind.startsWith("no_activity")));
  assert.equal(run(continuity,contArgs({activity_evidence:activity({school_id:"other"})})).error,"scope_mismatch");
  const conflict=run(continuity,contArgs({purchase_history:[event("e1","renewal_failed"),event("e2","renewal_confirmed")]})).result;
  assert.equal(conflict.signals[0].kind,"conflicting_same_time_renewal_history");
});
test("F358 requested cancellation preserves the exact effect even when billing is pending",()=>{
  const r=run(self,selfArgs({subscription:sub({billing_state:"pending"})})).result;
  assert.equal(r.status,"draft_candidate");assert.equal(r.change_performed,false);
  const a=artifactCheck(r.artifact);assert.equal(a.action,"cancel");assert.equal(a.expected_revision_id,"r1");
  assert.equal(a.supplied_effect.resulting_access_through,t("15"));assert.equal(a.provider_action_status,"not_configured");
  const p=run(self,selfArgs({requested_action:"pause",intent:intent("pause"),effect:effect("pause",{resulting_status:"paused"})})).result;
  assert.equal(p.status,"draft_candidate");assert.equal(p.supplied_effect.resulting_status,"paused");
  assert.equal(run(self,selfArgs({effect:effect("cancel",{resulting_status:"active"})})).error,"requested_action_effect_mismatch");
  assert.equal(run(self,selfArgs({effect:null})).result.status,"effect_not_supplied");
  assert.equal(run(self,selfArgs({terms:terms({valid_until:t("07","11:00")})})).result.status,"terms_expire_before_effect");
});
test("F359 same-denomination transition has exact difference, explicit adjustment and preserved access",()=>{
  const r=run(plan,planArgs()).result;assert.equal(r.status,"draft_candidate");assert.equal(r.renewal_price_difference_minor_units,1000);
  assert.equal(r.transition_performed,false);const a=artifactCheck(r.artifact);assert.equal(a.supplied_transition_terms.adjustment_minor_units,500);
  assert.deepEqual(a.supplied_transition_terms.preserved_purchase_refs,["p1"]);assert.equal(a.provider_action_status,"not_configured");
  const x=run(plan,planArgs({target_plan:target({currency:"EUR"}),transition_terms:transition({currency:"EUR"})})).result;
  assert.equal(x.status,"draft_candidate");assert.equal(x.renewal_price_difference_minor_units,null);assert.equal(x.same_denomination,false);
});
test("F359 missing proof, shorter access, unknown adjustment or expired terms cannot yield a ready draft",()=>{
  for(const [e,state] of [[transition({preserved_purchase_refs:[]}),"preservation_not_evidenced"],
    [transition({resulting_access_through:null}),"access_end_not_evidenced"],[transition({resulting_access_through:t("10")}),"access_end_change_requires_review"],
    [transition({adjustment_kind:"unknown",adjustment_minor_units:null}),"adjustment_or_target_amount_unknown"],
    [transition({valid_until:t("07","11:00")}),"terms_expire_before_effect"]]){
    const r=run(plan,planArgs({transition_terms:e})).result;assert.equal(r.status,state);assert.equal(r.artifact,null);
  }
  assert.equal(run(plan,planArgs({transition_terms:transition({target_plan_id:"different"})})).error,"transition_target_or_revision_mismatch");
});
test("five schemas and callable handlers on each isolated registrar fixture, no new grants",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  assert.deepEqual(Object.values(GETCOURSE_SUBSCRIPTION_REQUIREMENTS).flat(),["F355","F356","F357","F358","F359"]);
  for(const port of [9253,9254]){
    const found=new Map();registerGetcourseSubscriptionPort({registerTool:(name,metadata,handler)=>found.set(name,{metadata,handler})},{z,jsonText:x=>x,appToolMeta:{fixture_port:port}});
    assert.deepEqual([...found.keys()],GETCOURSE_SUBSCRIPTION_NAMES);
    for(const [name,input] of [[renewal,renewArgs()],[failed,failedArgs()],[continuity,contArgs()],[self,selfArgs()],[plan,planArgs()]]){
      assert.equal(found.get(name).metadata.annotations.readOnlyHint,true);
      const r=await found.get(name).handler(input);assert.equal(r.ok,true);assert.equal(r.provider_status,"not_configured");assert.equal(r.provider_action,"none");
    }
  }
});
