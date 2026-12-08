import test from "node:test";
import assert from "node:assert/strict";
import {executeGetcourseCommerceReview as run,GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS,GETCOURSE_COMMERCE_REVIEW_REQUIREMENTS,
  registerGetcourseCommerceReviewPort} from "../app/core_getcourse_commerce_review.mjs";
const unpaid="getcourse_unpaid_order_review",checkout="getcourse_checkout_diagnostics",dupes="getcourse_duplicate_order_review",
  installment="getcourse_installment_schedule_review",partner="getcourse_partner_commission_review";
const t=(d,h="10:00")=>"2026-12-"+d+"T"+h+":00Z";
const sc={school_id:"school1"},denom={currency:"USD",minor_unit_exponent:2};
const order=(order_id,extra={})=>({...sc,...denom,order_id,customer_ref:"customer1",offer_id:"offer1",
  source_id:"order_export",observed_at:t("07"),created_at:t("01"),status:"open",total_due_minor_units:10000,
  payment_history_complete:true,checkout_key:null,...extra});
const pay=(entry_id,amount_minor_units,extra={})=>({...sc,...denom,order_id:"o1",entry_id,source_id:"payment_export",
  observed_at:t("07"),occurred_at:t("02"),kind:"charge",state:"posted",amount_minor_units,related_charge_id:null,...extra});
const orderArgs=(extra={})=>({...sc,as_of:t("07"),orders:[order("o1")],payments:[],...extra});
const cscope={...sc,checkout_id:"checkout1",attempt_id:"try1",customer_ref:"customer1"};
const offer=(extra={})=>({...sc,...denom,offer_id:"offer1",amount_minor_units:10000,source_id:"expected1",observed_at:t("06"),...extra});
const obsOffer=(extra={})=>({...cscope,...denom,offer_id:"offer1",amount_minor_units:10000,source_id:"observed1",observed_at:t("07"),...extra});
const check=(extra={})=>({...cscope,as_of:t("07"),expected_offer:offer(),observed_offer:obsOffer(),checkout_outcome:"failed",
  checkout_outcome_source_id:"checkout_result",checkout_observed_at:t("07"),
  payment_evidence:{...cscope,source_id:"payment_status",observed_at:t("07"),state:"none_posted_confirmed"},
  issues:[],...extra});
const issue=(category,extra={})=>({...cscope,source_id:"issue1",observed_at:t("07"),category,detail:"Supplied checkout issue",...extra});
const inst=(installment_id,amount_minor_units,due_at,allocated_paid_minor_units=null,extra={})=>({installment_id,amount_minor_units,due_at,allocated_paid_minor_units,
  allocation_source_id:allocated_paid_minor_units===null?null:"allocation1",allocation_observed_at:allocated_paid_minor_units===null?null:t("07"),...extra});
const instArgs=(extra={})=>({...sc,as_of:t("07"),order:order("o1"),payments:[pay("p1",4000)],schedule_source_id:"terms1",
  terms_revision_id:"r1",schedule_observed_at:t("01"),installments:[inst("i1",5000,t("05"),4000),inst("i2",5000,t("12"),0)],...extra});
const sale=(sale_id,extra={})=>({...sc,...denom,sale_id,partner_id:"partner1",source_id:"sales_export",attribution_source_id:"attribution1",
  observed_at:t("07"),occurred_at:t("02"),state:"confirmed_sale",qualifying_basis:10000,basis_kind:"net_paid",...extra});
const terms=(extra={})=>({...sc,...denom,partner_id:"partner1",terms_id:"terms1",source_id:"terms_export",
  observed_at:t("07"),effective_from:t("01"),effective_until:null,rate_basis_points:1250,basis_kind:"net_paid",rounding:"nearest_half_up",...extra});
const ac=(entry_id,amount_minor_units,extra={})=>({...sc,...denom,partner_id:"partner1",sale_id:"s1",entry_id,source_id:"accrual1",
  observed_at:t("07"),occurred_at:t("03"),state:"posted",amount_minor_units,...extra});
const po=(entry_id,amount_minor_units,extra={})=>({...sc,...denom,partner_id:"partner1",sale_id:"s1",entry_id,source_id:"payout1",
  observed_at:t("07"),occurred_at:t("04"),state:"posted",amount_minor_units,...extra});
const partnerArgs=(extra={})=>({...sc,as_of:t("07"),sales:[sale("s1")],terms:[terms()],accruals:[],payouts:[],
  complete_accruals:true,complete_payouts:true,...extra});
test("F351 distinguishes unpaid/partial/paid/cancelled and complete posted refunds",()=>{
  const a=orderArgs({orders:[order("o1"),order("o2"),order("o3"),order("o4",{status:"cancelled"})],
    payments:[pay("c1",8000),pay("r1",2000,{kind:"refund",related_charge_id:"c1",occurred_at:t("03")}),pay("c2",10000,{order_id:"o2"})]});
  const r=run(unpaid,a);assert.equal(r.ok,true);assert.equal(r.provider_status,"not_configured");
  assert.deepEqual(r.result.rows.map(x=>x.settlement_state),["partially_paid_in_supplied_ledger","paid_in_supplied_ledger","unpaid_in_supplied_ledger","unpaid_in_supplied_ledger"]);
  assert.equal(r.result.rows[0].reconciled_posted_net_minor_units,6000);
  assert.equal(r.result.rows[0].outstanding_minor_units,4000);
  assert.deepEqual(r.result.unpaid_or_partial_review_order_ids,["o1","o3"]);
});
test("F351 in-flight, incomplete ledgers, unknown amount and completed-state conflicts do not suggest another payment",()=>{
  const pending=run(unpaid,orderArgs({payments:[pay("p1",10000,{state:"pending"})]})).result.rows[0];
  assert.equal(pending.settlement_state,"in_flight_or_unknown_payment");assert.equal(pending.outstanding_minor_units,null);
  assert.equal(pending.posted_balance_difference_minor_units,10000);
  assert.equal(pending.next_review,"reconcile_existing_payment_before_any_retry");
  const p=run(unpaid,orderArgs({orders:[order("o1",{payment_history_complete:false})],payments:[pay("p1",3000)]})).result.rows[0];
  assert.equal(p.reconciled_posted_net_minor_units,null);assert.equal(p.observed_posted_charges_minor_units,3000);
  assert.equal(run(unpaid,orderArgs({orders:[order("o1",{total_due_minor_units:null})]})).result.rows[0].settlement_state,"incomplete_payment_evidence");
  assert.equal(run(unpaid,orderArgs({orders:[order("o1",{status:"completed"})]})).result.rows[0].next_review,"order_state_conflicts_with_supplied_balance");
});
test("F351 latest duplicate payment snapshots counted once; conflicts/refund mismatch block balance",()=>{
  const a=pay("p1",5000,{state:"pending",observed_at:t("06")}),b=pay("p1",5000);
  const r=run(unpaid,orderArgs({payments:[a,b,{...b,source_id:"other"}]})).result.rows[0];
  assert.equal(r.reconciled_posted_net_minor_units,5000);
  const conflict=run(unpaid,orderArgs({payments:[b,{...b,source_id:"other",state:"failed"}]})).result.rows[0];
  assert.equal(conflict.settlement_state,"conflicting_ledger_evidence");assert.equal(conflict.outstanding_minor_units,null);
  const refund=run(unpaid,orderArgs({payments:[b,pay("r1",6000,{kind:"refund",related_charge_id:"p1",occurred_at:t("03")})]})).result.rows[0];
  assert.equal(refund.conflicts[0].reason,"refund_total_exceeds_charge");assert.equal(refund.reconciled_posted_net_minor_units,null);
  const foreign=run(unpaid,orderArgs({payments:[pay("p1",5000,{currency:"EUR"})]})).result.rows[0];
  assert.equal(foreign.conflicts[0].reason,"currency_or_minor_unit_mismatch");
});
test("F351 unmatched refund and foreign order are visible, scope mismatch rejected",()=>{
  const r=run(unpaid,orderArgs({payments:[pay("r1",1000,{kind:"refund",related_charge_id:"missing"}),pay("p2",5000,{order_id:"other"})]})).result;
  assert.equal(r.rows[0].conflicts[0].reason,"posted_refund_without_matching_prior_charge");
  assert.equal(r.unlinked_payment_issues[0].reason,"order_not_supplied");
  assert.equal(run(unpaid,orderArgs({payments:[pay("p1",1000,{school_id:"foreign"})]})).error,"scope_mismatch");
});
test("F352 exact observed offer mismatch, explicit form and link evidence, no retry",()=>{
  const r=run(checkout,check({observed_offer:obsOffer({offer_id:"wrong",amount_minor_units:20000}),
    issues:[issue("form_error"),issue("link_unavailable",{source_id:"issue2"})]}));
  assert.equal(r.ok,true);assert.equal(r.result.status,"supplied_defect_evidence");
  assert.deepEqual(r.result.diagnostics.map(x=>x.category),["tariff_mismatch","form_error","link_unavailable"]);
  assert.equal(r.result.repair_status,"not_configured");assert.equal(r.result.retry_performed,false);
});
test("F352 posted, pending, stale negative and foreign evidence remain distinct",()=>{
  const c=check({issues:[issue("provider_error")]});
  assert.equal(run(checkout,{...c,payment_evidence:{...c.payment_evidence,state:"posted"}}).result.status,"possible_completed_payment_review");
  assert.equal(run(checkout,{...c,payment_evidence:{...c.payment_evidence,state:"pending"}}).result.status,"verify_payment_before_retry");
  assert.equal(run(checkout,{...c,payment_evidence:{...c.payment_evidence,observed_at:t("06")}}).result.status,"verify_payment_before_retry");
  assert.equal(run(checkout,{...c,observed_offer:obsOffer({attempt_id:"foreign"})}).error,"scope_mismatch");
  assert.equal(run(checkout,{...c,issues:[issue("form_error",{customer_ref:"other"})]}).error,"scope_mismatch");
});
test("F353 exact checkout-key groups and nearby same-buyer/offer pairs, no name matching",()=>{
  const r=run(dupes,{...orderArgs({orders:[order("o1",{checkout_key:"key1"}),order("o2",{checkout_key:"key1",created_at:t("01","10:05")}),
    order("o3",{created_at:t("01","10:10")}),order("o4",{customer_ref:"other",checkout_key:"key1",created_at:t("01","10:04")})],
    payments:[pay("p1",10000),pay("p2",10000,{order_id:"o2",state:"pending"})]}),near_window_minutes:15}).result;
  assert.equal(r.checkout_key_groups[0].status,"checkout_key_scope_or_amount_conflict");
  assert.equal(r.near_pair_count,2);assert.ok(r.near_pairs.every(x=>!x.order_ids.includes("o4")));
  assert.equal(r.settlement_evidence.find(x=>x.order_id==="o2").settlement_state,"in_flight_or_unknown_payment");
  assert.equal(r.resolution_status,"review_only");
});
test("F353 bounded pair output, explicit unknown total, duplicate current order snapshot rejected",()=>{
  const orders=Array.from({length:40},(_,i)=>order("o"+i));
  const r=run(dupes,{...orderArgs({orders}),near_window_minutes:10}).result;
  assert.equal(r.near_pair_count,780);assert.equal(r.near_pairs.length,500);assert.equal(r.near_pairs_truncated,true);
  const group=run(dupes,{...orderArgs({orders:[order("a",{checkout_key:"same"}),order("b",{checkout_key:"same",total_due_minor_units:null})]}),near_window_minutes:10}).result;
  assert.equal(group.checkout_key_groups[0].status,"shared_checkout_key_amount_unknown");
  assert.equal(run(dupes,{...orderArgs({orders:[order("o1"),order("o1")]}),near_window_minutes:10}).error,"duplicate_id");
});
test("F354 contractual installments, explicit allocations and overdue balance match actual posted net",()=>{
  const r=run(installment,instArgs()).result;
  assert.equal(r.terms_status,"schedule_total_matches");
  assert.equal(r.allocation_status,"supplied_allocation_matches_posted_net");
  assert.equal(r.installments[0].outstanding_minor_units,1000);
  assert.equal(r.installments[0].review_state,"overdue_balance_in_supplied_allocation");
  assert.equal(r.installments[1].review_state,"future_balance_in_supplied_allocation");
});
test("F354 unknown allocations not zero; mismatching totals, excess and missing evidence explicit",()=>{
  const a=instArgs({installments:[inst("i1",4000,t("05"),null),inst("i2",5000,t("12"),null)]});
  const r=run(installment,a).result;
  assert.equal(r.terms_status,"schedule_total_differs");assert.equal(r.allocation_status,"allocation_or_ledger_incomplete");
  assert.equal(r.installments[0].outstanding_minor_units,null);
  const x=run(installment,instArgs({installments:[inst("i1",5000,t("05"),5000),inst("i2",5000,t("12"),null)]})).result;
  assert.equal(x.allocation_status,"known_allocation_exceeds_posted_net");
  assert.equal(run(installment,instArgs({installments:[inst("i1",5000,t("05"),1000,{allocation_source_id:null})]})).error,"missing_allocation_evidence");
});
test("F379 exact rounded commission, posted signed accruals and linked payout differences",()=>{
  const r=run(partner,partnerArgs({sales:[sale("s1",{qualifying_basis:10005})],accruals:[ac("a1",1300),ac("a2",-49)],
    payouts:[po("p1",1000)]})).result.rows[0];
  assert.equal(r.expected_commission_minor_units,1251);
  assert.equal(r.observed_posted_accrual_minor_units,1251);assert.equal(r.posted_accrual_minus_expected_minor_units,0);
  assert.equal(r.posted_accrual_minus_linked_payout_minor_units,251);
});
test("F379 unknown/refunded basis, overlapping terms and unallocated payouts never invented",()=>{
  const r=run(partner,partnerArgs({sales:[sale("s1",{state:"unknown"})]})).result.rows[0];
  assert.equal(r.expected_commission_minor_units,null);assert.equal(r.terms_status,"sale_basis_not_confirmed");
  const overlap=run(partner,partnerArgs({terms:[terms(),terms({terms_id:"t2"})]})).result.rows[0];
  assert.equal(overlap.terms_status,"overlapping_applicable_terms");
  const incorrect=run(partner,partnerArgs({accruals:[ac("a1",1250,{currency:"EUR"})]})).result.rows[0];
  assert.equal(incorrect.accrual_evidence_complete,false);assert.equal(incorrect.posted_accrual_minus_expected_minor_units,null);
  const a=run(partner,partnerArgs({accruals:[ac("a1",1250)],payouts:[po("p1",1250,{sale_id:null})]})).result;
  assert.equal(a.unallocated_payouts.length,1);assert.equal(a.rows[0].posted_accrual_minus_linked_payout_minor_units,null);
});
test("F379 duplicate posted payout counted once; conflicting unallocated records suppress per-sale conclusion",()=>{
  const p=po("p1",1250);
  const r=run(partner,partnerArgs({accruals:[ac("a1",1250)],payouts:[p,{...p,source_id:"another"}]})).result.rows[0];
  assert.equal(r.observed_linked_posted_payout_minor_units,1250);
  assert.equal(r.payout_state,"supplied_payout_matches_accrual");
  const x=po("unassigned",500,{sale_id:null});
  const conflicted=run(partner,partnerArgs({accruals:[ac("a1",1250)],payouts:[x,{...x,source_id:"other",amount_minor_units:600}]})).result;
  assert.equal(conflicted.unlinked_ledger_issues.length,1);
  assert.equal(conflicted.rows[0].linked_payout_evidence_complete,false);
});
test("F351 posted charge or refund cannot be erased by later non-posted evidence",()=>{
  const charge=pay("p1",10000,{observed_at:t("06")});
  for(const state of ["failed","pending","unknown"]){
    const later={...charge,state,observed_at:t("07"),source_id:"later"};
    const review=run(unpaid,orderArgs({payments:[later,charge]})).result;
    const row=review.rows[0];
    assert.equal(row.settlement_state,"conflicting_ledger_evidence");
    assert.equal(row.outstanding_minor_units,null);
    assert.equal(row.reconciled_posted_net_minor_units,null);
    assert.equal(row.conflicts[0].reason,"posted_state_regression_requires_review");
    assert.deepEqual(review.unpaid_or_partial_review_order_ids,[]);
  }
  const refund=pay("r1",2000,{kind:"refund",related_charge_id:"p1",occurred_at:t("03"),observed_at:t("06")});
  const r=run(unpaid,orderArgs({payments:[charge,refund,{...refund,state:"failed",observed_at:t("07")}]})).result.rows[0];
  assert.equal(r.settlement_state,"conflicting_ledger_evidence");
  assert.equal(r.reconciled_posted_net_minor_units,null);
  assert.equal(r.outstanding_minor_units,null);
});
test("F353 and F354 expose the same contradiction rather than a new unpaid amount",()=>{
  const p=pay("p1",4000,{observed_at:t("06")});
  const payments=[p,{...p,state:"failed",observed_at:t("07")}];
  const d=run(dupes,{...orderArgs({orders:[order("o1",{checkout_key:"same"}),order("o2",{checkout_key:"same"})],payments}),near_window_minutes:10}).result;
  const row=d.settlement_evidence.find(x=>x.order_id==="o1");
  assert.equal(row.settlement_state,"conflicting_ledger_evidence");
  assert.equal(row.reconciled_posted_net_minor_units,null);
  const i=run(installment,instArgs({payments})).result;
  assert.equal(i.allocation_status,"allocation_or_ledger_incomplete");
  assert.equal(i.order_settlement.outstanding_minor_units,null);
});
test("F379 posted accrual, payout and unallocated payout contradictions suppress monetary conclusions",()=>{
  const a=ac("a1",1250,{observed_at:t("06")});
  const p=po("p1",1250,{observed_at:t("06")});
  const accrue=run(partner,partnerArgs({accruals:[a,{...a,state:"voided",observed_at:t("07")}],payouts:[p]})).result.rows[0];
  assert.equal(accrue.accrual_evidence_complete,false);
  assert.equal(accrue.posted_accrual_minus_expected_minor_units,null);
  assert.equal(accrue.posted_accrual_minus_linked_payout_minor_units,null);
  const payout=run(partner,partnerArgs({accruals:[a],payouts:[p,{...p,state:"failed",observed_at:t("07")}]})).result.rows[0];
  assert.equal(payout.linked_payout_evidence_complete,false);
  assert.equal(payout.posted_accrual_minus_linked_payout_minor_units,null);
  const u={...p,sale_id:null};
  const unallocated=run(partner,partnerArgs({accruals:[a],payouts:[u,{...u,state:"failed",observed_at:t("07")}]})).result;
  assert.equal(unallocated.unlinked_ledger_issues[0].reason,"posted_state_regression_requires_review");
  assert.equal(unallocated.rows[0].linked_payout_evidence_complete,false);
});
test("posted confirmation after pending remains counted once; new posted refund remains distinct",()=>{
  const charge=pay("p1",10000,{observed_at:t("07")});
  const pending={...charge,state:"pending",observed_at:t("06")};
  const refund=pay("r1",2000,{kind:"refund",related_charge_id:"p1",occurred_at:t("03")});
  const r=run(unpaid,orderArgs({payments:[refund,charge,pending]})).result.rows[0];
  assert.equal(r.reconciled_posted_net_minor_units,8000);
  assert.equal(r.outstanding_minor_units,2000);
  assert.deepEqual(r.conflicts,[]);
});
test("existing registrar exposes five typed review operations",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  const found=[];registerGetcourseCommerceReviewPort({registerTool:(name,metadata,handler)=>found.push({name,metadata,handler})},{z,jsonText:x=>x,appToolMeta:{}});
  assert.deepEqual(found.map(x=>x.name),GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS.map(x=>x.name));
  assert.equal(new Set(Object.values(GETCOURSE_COMMERCE_REVIEW_REQUIREMENTS).flat()).size,5);
  assert.ok(found.every(x=>x.metadata.annotations.readOnlyHint));
  assert.equal((await found[0].handler(orderArgs())).ok,true);
  assert.equal((await found[0].handler(orderArgs({school_id:"foreign"}))).isError,true);
});
