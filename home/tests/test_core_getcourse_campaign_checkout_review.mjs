import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {executeGetcourseCampaignReview as run,registerGetcourseCampaignReviewPort,
  GETCOURSE_CAMPAIGN_REVIEW_NAMES,GETCOURSE_CAMPAIGN_REVIEW_REQUIREMENTS} from "../app/core_getcourse_campaign_checkout_review.mjs";
const bundle="getcourse_bundle_price_review",promo="getcourse_personal_promotion_review",checkout="getcourse_prelaunch_checkout_review",
  access="getcourse_paid_access_gap_review",support="getcourse_refund_cancellation_review";
const t=(d,h="10:00")=>"2026-12-"+d+"T"+h+":00Z",as_of=t("07"),denom={currency:"USD",minor_unit_exponent:2};
const school={school_id:"school1"},bs={...school,bundle_id:"bundle1"};
const window={valid_from:t("01"),valid_until:t("30")};
const product=(i,n,extra={})=>({...bs,...denom,product_id:"product"+i,offer_id:"offer"+i,revision_id:"r"+i,quantity:1,source_id:"offer_src"+i,
  observed_at:t("06"),unit_price_minor_units:n,availability:"available",...extra});
const rule={kind:"percentage",fixed_minor_units:null,rate_basis_points:1250,basis:"running_total",rounding:"nearest_half_up"};
const discount=(i,extra={})=>({...bs,...denom,...window,...rule,discount_id:"discount"+i,source_id:"discount_src"+i,observed_at:t("06"),...extra});
const parts=[product(1,10003),product(2,2000,{quantity:2})],discounts=[discount(1),discount(2,{kind:"fixed",fixed_minor_units:500,rate_basis_points:null})];
const refs=p=>p.map(x=>({product_id:x.product_id,offer_id:x.offer_id,revision_id:x.revision_id,quantity:x.quantity}));
const drefs=d=>d.map(x=>({discount_id:x.discount_id,source_id:x.source_id}));
const compat=(extra={})=>({...bs,...window,source_id:"compat1",observed_at:t("06"),components:refs(parts),ordered_discounts:drefs(discounts),state:"compatible",...extra});
const quote=(extra={})=>({...bs,...denom,source_id:"quote1",observed_at:as_of,components:refs(parts),ordered_discounts:drefs(discounts),amount_minor_units:11753,...extra});
const bundleArgs=(extra={})=>({...bs,...denom,as_of,products:parts,discounts,compatibility:compat(),observed_quote:quote(),...extra});
const ps={...school,customer_ref:"customer1",offer_id:"offer1",promotion_ref:"promo1"};
const offer=(extra={})=>({school_id:ps.school_id,customer_ref:ps.customer_ref,offer_id:ps.offer_id,...denom,revision_id:"r1",source_id:"offer_src",
  observed_at:t("06"),amount_minor_units:10005,...extra});
const assignment=(extra={})=>({...ps,...denom,...window,...rule,offer_revision_id:"r1",source_id:"assignment1",observed_at:t("06"),state:"active",remaining_uses:1,...extra});
const applicability=(extra={})=>({...ps,...denom,offer_revision_id:"r1",assignment_source_id:"assignment1",source_id:"applicability1",observed_at:as_of,
  state:"applicable",quoted_amount_minor_units:8754,...extra});
const promoArgs=(extra={})=>({...ps,as_of,offer:offer(),assignment:assignment(),observed_applicability:applicability(),...extra});
const ts={...school,campaign_id:"campaign1",test_run_id:"test1"};
const intended=(extra={})=>({...ts,...denom,source_id:"intent1",observed_at:t("05"),page_id:"page1",form_id:"form1",offer_id:"offer1",
  offer_revision_id:"r1",amount_minor_units:2500,...extra});
const surface=(extra={})=>({...ts,source_id:"surface1",observed_at:t("06","11:00"),environment:"sandbox",page_id:"page1",form_id:"form1",
  page_state:"available",form_state:"accepted",checked_at:t("06","09:00"),...extra});
const testQuote=(extra={})=>({...ts,...denom,source_id:"offer1",observed_at:t("06","11:00"),environment:"sandbox",page_id:"page1",form_id:"form1",offer_id:"offer1",
  offer_revision_id:"r1",amount_minor_units:2500,checked_at:t("06","09:05"),...extra});
const testOrder=(extra={})=>({...ts,...denom,source_id:"order1",observed_at:t("06","11:00"),environment:"sandbox",order_id:"test_order1",offer_id:"offer1",
  offer_revision_id:"r1",amount_minor_units:2500,created_at:t("06","09:10"),state:"created",marked_test_order:true,...extra});
const testPayment=(extra={})=>({...ts,source_id:"payment1",observed_at:as_of,environment:"sandbox",order_id:"test_order1",state:"none_posted_confirmed",...extra});
const testArgs=(extra={})=>({...ts,as_of,environment:"sandbox",intended:intended(),observed_surface:surface(),observed_offer:testQuote(),
  observed_order:testOrder(),observed_payment:testPayment(),...extra});
const os={...school,customer_ref:"customer1",order_id:"order1"};
const order=(extra={})=>({...os,...denom,offer_id:"offer1",source_id:"order_src",observed_at:as_of,created_at:t("02"),status:"completed",
  total_due_minor_units:10000,payment_history_complete:true,checkout_key:null,...extra});
const pay=(entry_id,amount_minor_units,extra={})=>({...school,...denom,order_id:os.order_id,entry_id,source_id:"pay_"+entry_id,observed_at:as_of,
  occurred_at:t("03"),kind:"charge",state:"posted",amount_minor_units,related_charge_id:null,...extra});
const entitlement=(extra={})=>({...os,...window,source_id:"terms1",observed_at:t("04"),offer_id:"offer1",terms_revision_id:"rev1",product_id:"product1",access_ref:"course1",...extra});
const purchase=(extra={})=>({...os,source_id:"purchase_src",observed_at:t("05"),purchase_id:"purchase1",product_id:"product1",payment_entry_id:"charge1",state:"confirmed",...extra});
const witness=(extra={})=>({...os,source_id:"access_src",observed_at:as_of,purchase_id:"purchase1",product_id:"product1",access_ref:"course1",state:"denied",...extra});
const accessArgs=(extra={})=>({...os,as_of,order:order(),payments:[pay("charge1",10000)],expected_entitlements:[entitlement()],purchases:[purchase()],access_evidence:[witness()],...extra});
const cs={...os,case_id:"case1"};
const request=(extra={})=>({...cs,source_id:"request1",observed_at:as_of,action:"refund",state:"confirmed",requested_refund_minor_units:3000,...extra});
const policy=(extra={})=>({...cs,...window,...denom,source_id:"policy1",observed_at:t("06"),offer_id:"offer1",policy_revision_id:"rev1",action:"refund",
  disposition:"allowed_in_supplied_policy",max_refund_minor_units:5000,...extra});
const supportArgs=(extra={})=>({...cs,as_of,order:order(),payments:[pay("charge1",10000)],request:request(),policy:policy(),...extra});
function artifactCheck(a){assert.equal(a.bytes,Buffer.byteLength(a.text));assert.equal(a.sha256,createHash("sha256").update(a.text).digest("hex"));return JSON.parse(a.text);}

test("F360 exact compatible bundle, explicit ordered discounts and provider amount",()=>{
  const r=run(bundle,bundleArgs());assert.equal(r.ok,true);assert.equal(r.result.subtotal_minor_units,14003);
  assert.deepEqual(r.result.applied_discounts.map(x=>x.deduction_minor_units),[1750,500]);
  assert.equal(r.result.computed_total_minor_units,11753);assert.equal(r.result.status,"matches_supplied_provider_quote");assert.equal(r.result.quote_difference_minor_units,0);assert.equal(r.result.offer_changed,false);
});
test("F360 exact revisions and quantities, ordering, expiry and quote discrepancy are distinct",()=>{
  assert.equal(run(bundle,bundleArgs({compatibility:compat({components:refs([parts[0],{...parts[1],quantity:1}])})})).result.status,"exact_compatibility_not_evidenced");
  assert.equal(run(bundle,bundleArgs({compatibility:compat({ordered_discounts:drefs([...discounts].reverse())})})).result.status,"exact_compatibility_not_evidenced");
  assert.equal(run(bundle,bundleArgs({observed_quote:quote({components:refs([parts[0],{...parts[1],revision_id:"old"}])})})).result.status,"quote_scope_or_freshness_differs");
  assert.equal(run(bundle,bundleArgs({observed_quote:quote({amount_minor_units:11754})})).result.quote_difference_minor_units,1);
  assert.equal(run(bundle,bundleArgs({discounts:[discount(1,{valid_until:t("06")}),discounts[1]]})).result.status,"discount_not_current");
  assert.equal(run(bundle,bundleArgs({products:[{...parts[0],currency:"EUR"},parts[1]]})).error,"denomination_mismatch");
});
test("F361 exact buyer and current use-limited assignment with observed quoted amount",()=>{
  const r=run(promo,promoArgs()).result;assert.equal(r.status,"applicable_and_quote_matches_in_supplied_witness");
  assert.equal(r.computed_price_minor_units,8754);assert.equal(r.promotion_issued,false);assert.equal(r.promotion_redeemed,false);
  assert.equal(run(promo,promoArgs({observed_applicability:null})).result.status,"terms_candidate_provider_applicability_not_configured");
  assert.equal(run(promo,promoArgs({assignment:assignment({remaining_uses:0})})).result.status,"supplied_use_limit_exhausted");
  assert.equal(run(promo,promoArgs({observed_applicability:applicability({assignment_source_id:"old"})})).result.status,"provider_witness_scope_or_freshness_differs");
  assert.equal(run(promo,promoArgs({assignment:assignment({customer_ref:"other"})})).error,"scope_mismatch");
});
test("F362 page/form, exact offer, test-order and no-charge witnesses across actual event times",()=>{
  const r=run(checkout,testArgs()).result;assert.equal(r.status,"non_charging_test_matches_supplied_witnesses");
  assert.ok(r.stages.every(x=>x.state==="matches"));assert.equal(r.test_executed,false);assert.equal(r.order_created,false);
  const file=artifactCheck(r.artifact);assert.equal(file.intended_amount_minor_units,2500);assert.equal(file.environment,"sandbox");
});
test("F362 unrelated or incomplete tests, wrong amount, pending or posted charge cannot pass",()=>{
  assert.equal(run(checkout,testArgs({observed_offer:testQuote({amount_minor_units:2501})})).result.status,"test_evidence_incomplete_or_differs");
  assert.equal(run(checkout,testArgs({observed_order:testOrder({marked_test_order:false})})).result.status,"test_evidence_incomplete_or_differs");
  assert.equal(run(checkout,testArgs({environment:"production"})).result.status,"provider_test_environment_not_evidenced");
  assert.equal(run(checkout,testArgs({observed_payment:testPayment({state:"posted"})})).result.status,"payment_outcome_requires_reconciliation_no_repeat");
  assert.equal(run(checkout,testArgs({observed_payment:testPayment({state:"pending"})})).result.status,"payment_outcome_requires_reconciliation_no_repeat");
  assert.equal(run(checkout,testArgs({observed_payment:testPayment({order_id:"different"})})).result.status,"test_evidence_incomplete_or_differs");
  assert.equal(run(checkout,testArgs({observed_surface:surface({test_run_id:"other"})})).error,"scope_mismatch");
});
test("F363 paid ledger through exact linked purchase to observed denied access",()=>{
  const r=run(access,accessArgs()).result;assert.equal(r.settlement.settlement_state,"paid_in_supplied_ledger");
  assert.deepEqual(r.observed_paid_access_gaps,["course1"]);assert.equal(r.entitlements[0].purchase_id,"purchase1");
  assert.deepEqual(r.entitlements[0].access_source_ids,["access_src"]);assert.equal(r.access_changed,false);
  assert.equal(run(access,accessArgs({access_evidence:[witness({state:"granted"})]})).result.entitlements[0].status,"access_observed_granted");
  assert.equal(run(access,accessArgs({access_evidence:[]})).result.entitlements[0].status,"current_access_verification_not_supplied");
});
test("F363 unknown ledger, expired access, refunded linkage and conflicting access remain explicit",()=>{
  assert.equal(run(access,accessArgs({payments:[pay("charge1",10000,{state:"pending"})]})).result.entitlements[0].status,"settled_paid_order_not_evidenced");
  assert.equal(run(access,accessArgs({expected_entitlements:[entitlement({valid_until:t("06")})]})).result.entitlements[0].status,"entitlement_not_current_in_supplied_terms");
  const r=run(access,accessArgs({payments:[pay("charge1",10000),pay("refund1",10000,{kind:"refund",related_charge_id:"charge1",occurred_at:t("04")}),pay("charge2",10000,{occurred_at:t("05")})]})).result;
  assert.equal(r.settlement.settlement_state,"paid_in_supplied_ledger");assert.equal(r.entitlements[0].status,"linked_purchase_payment_refunded_requires_review");
  assert.equal(run(access,accessArgs({access_evidence:[witness(),witness({source_id:"other",state:"granted"})]})).result.entitlements[0].status,"conflicting_access_evidence");
  assert.equal(run(access,accessArgs({purchases:[purchase({customer_ref:"other"})]})).error,"scope_mismatch");
});
test("F363 retains contradictory linkage without calling pre-payment access a paid gap",()=>{
  const r=run(access,accessArgs({payments:[pay("charge1",10000,{occurred_at:t("06")})],
    access_evidence:[witness({observed_at:t("05","11:00")})]}));
  assert.equal(r.provider_status,"not_configured");
  assert.equal(r.result.settlement.settlement_state,"paid_in_supplied_ledger");
  assert.equal(r.result.entitlements[0].status,"linked_payment_after_purchase_observation");
  assert.equal(r.result.entitlements[0].purchase_id,"purchase1");
  assert.equal(r.result.entitlements[0].payment_entry_id,"charge1");
  assert.deepEqual(r.result.observed_paid_access_gaps,[]);
  const current=run(access,accessArgs({payments:[pay("charge1",10000,{occurred_at:t("05")})]}));
  assert.equal(current.result.entitlements[0].status,"paid_access_gap_observed");
});
test("F364 explicit current remaining refund policy and posted net produce draft only",()=>{
  const r=run(support,supportArgs()).result;assert.equal(r.status,"review_draft_candidate");assert.equal(r.refund_performed,false);
  const file=artifactCheck(r.artifact);assert.equal(file.policy_revision_id,"rev1");assert.equal(file.requested_refund_minor_units,3000);
  assert.equal(file.posted_net_minor_units,10000);assert.equal(file.provider_action_status,"not_configured");
  assert.equal(run(support,supportArgs({request:request({requested_refund_minor_units:6000})})).result.status,"requested_amount_exceeds_supplied_policy_or_posted_net");
  assert.equal(run(support,supportArgs({policy:policy({max_refund_minor_units:null})})).result.status,"policy_amount_not_evidenced");
  assert.equal(run(support,supportArgs({payments:[pay("charge1",10000,{state:"pending"})]})).result.status,"payment_reconciliation_needed");
});
test("F364 cancellation draft remains separate from an unsettled payment, no refund or actual cancellation",()=>{
  const a=supportArgs({order:order({status:"pending"}),payments:[pay("charge1",10000,{state:"pending"})],
    request:request({action:"cancel_order",requested_refund_minor_units:null}),policy:policy({action:"cancel_order",max_refund_minor_units:null})});
  const r=run(support,a).result;assert.equal(r.status,"review_draft_candidate");assert.equal(r.payment_reconciliation_needed,true);
  const file=artifactCheck(r.artifact);assert.equal(file.posted_net_minor_units,null);assert.equal(file.requested_action,"cancel_order");assert.equal(r.cancellation_performed,false);
  assert.equal(run(support,{...a,request:{...a.request,state:"withdrawn"}}).result.status,"request_not_confirmed");
  assert.equal(run(support,{...a,policy:policy({action:"cancel_order",max_refund_minor_units:null,customer_ref:"other"})}).error,"scope_mismatch");
});
test("five exact types and reachable positive source handlers at both isolated registrar fixtures",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  assert.deepEqual(Object.values(GETCOURSE_CAMPAIGN_REVIEW_REQUIREMENTS).flat(),["F360","F361","F362","F363","F364"]);
  for(const port of [9253,9254]){
    const m=new Map();registerGetcourseCampaignReviewPort({registerTool:(name,metadata,handler)=>m.set(name,{metadata,handler})},{z,jsonText:x=>x,appToolMeta:{fixture_port:port}});
    assert.deepEqual([...m.keys()],GETCOURSE_CAMPAIGN_REVIEW_NAMES);
    for(const [name,args] of [[bundle,bundleArgs()],[promo,promoArgs()],[checkout,testArgs()],[access,accessArgs()],[support,supportArgs()]]){
      assert.equal(m.get(name).metadata.annotations.readOnlyHint,true);
      const r=await m.get(name).handler(args);assert.equal(r.ok,true);assert.equal(r.provider_status,"not_configured");assert.equal(r.provider_action,"none");
    }
  }
});
