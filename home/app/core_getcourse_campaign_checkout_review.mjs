// F360–364: supplied campaign/quote, checkout, entitlement and support evidence.
// Reuses the existing GC5 settlement calculation; no provider call, charge,
// code issuance, order creation, refund, cancellation or access change.
import {str,pattern,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,fail,instant,observed,
  scope,unique,artifact,executeSupplied,registerSupplied,cmp} from "./core_getcourse_supplied_data.mjs";
import {GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS,executeGetcourseCommerceReview} from "./core_getcourse_commerce_review.mjs";

const MAX_AMOUNT=1_000_000_000_000,amount=integer(0,MAX_AMOUNT),bps=integer(0,10000);
const denom={currency:pattern(3,"^[A-Z]{3}$"),minor_unit_exponent:integer(0,3)};
const seen={source_id:id,observed_at:stamp},windowFields={valid_from:stamp,valid_until:nullable(stamp)};
const ruleFields={kind:en("fixed","percentage"),fixed_minor_units:nullable(amount),rate_basis_points:nullable(bps),
  basis:en("original_subtotal","running_total"),rounding:en("floor","nearest_half_up")};
const bundleScope={school_id:id,bundle_id:id},bundleKeys=Object.keys(bundleScope);
const bundleProduct=shape({...bundleScope,...denom,...seen,product_id:id,offer_id:id,revision_id:id,quantity:integer(1,100),
  unit_price_minor_units:nullable(amount),availability:en("available","unavailable","unknown")});
const bundleDiscount=shape({...bundleScope,...denom,...seen,...windowFields,...ruleFields,discount_id:id});
const componentRef=shape({product_id:id,offer_id:id,revision_id:id,quantity:integer(1,100)});
const discountRef=shape({discount_id:id,source_id:id});
const compatibility=shape({...bundleScope,...seen,...windowFields,components:list(componentRef,100,1),ordered_discounts:list(discountRef,30),
  state:en("compatible","incompatible","unknown")});
const bundleQuote=shape({...bundleScope,...denom,...seen,components:list(componentRef,100,1),ordered_discounts:list(discountRef,30),amount_minor_units:amount});
const bundleSchema=shape({...bundleScope,...denom,as_of:stamp,products:list(bundleProduct,100,1),discounts:list(bundleDiscount,30),
  compatibility:nullable(compatibility),observed_quote:nullable(bundleQuote)});

const offerScope={school_id:id,customer_ref:id,offer_id:id},offerKeys=Object.keys(offerScope),promoScope={...offerScope,promotion_ref:id};
const promoOffer=shape({...offerScope,...denom,...seen,revision_id:id,amount_minor_units:nullable(amount)});
const promoAssignment=shape({...promoScope,...denom,...seen,...windowFields,...ruleFields,offer_revision_id:id,
  state:en("active","revoked","unknown"),remaining_uses:nullable(integer(0,100000))});
const promoWitness=shape({...promoScope,...denom,...seen,offer_revision_id:id,assignment_source_id:id,
  state:en("applicable","not_applicable","unknown"),quoted_amount_minor_units:nullable(amount)});
const promoSchema=shape({...promoScope,as_of:stamp,offer:promoOffer,assignment:nullable(promoAssignment),observed_applicability:nullable(promoWitness)});

const testScope={school_id:id,campaign_id:id,test_run_id:id},testKeys=Object.keys(testScope);
const testEnv=en("sandbox","provider_test_mode","production","unknown");
const intended=shape({...testScope,...denom,...seen,page_id:id,form_id:id,offer_id:id,offer_revision_id:id,amount_minor_units:amount});
const surface=shape({...testScope,...seen,environment:testEnv,page_id:id,form_id:id,page_state:en("available","unavailable","unknown"),
  form_state:en("accepted","rejected","not_submitted","unknown"),checked_at:stamp});
const testOffer=shape({...testScope,...denom,...seen,environment:testEnv,page_id:id,form_id:id,offer_id:id,offer_revision_id:id,amount_minor_units:amount,checked_at:stamp});
const testOrder=shape({...testScope,...denom,...seen,environment:testEnv,order_id:id,offer_id:id,offer_revision_id:id,
  amount_minor_units:amount,created_at:stamp,state:en("created","failed","unknown"),marked_test_order:bool});
const testPayment=shape({...testScope,...seen,environment:testEnv,order_id:nullable(id),state:en("none_posted_confirmed","posted","pending","unknown")});
const prelaunchSchema=shape({...testScope,as_of:stamp,environment:testEnv,intended,observed_surface:nullable(surface),observed_offer:nullable(testOffer),
  observed_order:nullable(testOrder),observed_payment:nullable(testPayment)});

// Use the very same typed order and payment schema/handler as F351.
const existingLedger=GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS.find(d=>d.name==="getcourse_unpaid_order_review").inputSchema.properties;
const order=existingLedger.orders.items,payments=existingLedger.payments;
const orderScope={school_id:id,order_id:id,customer_ref:id},orderKeys=Object.keys(orderScope);
const orderBase={...orderScope,as_of:stamp,order,payments};
const entitlement=shape({...orderScope,...seen,...windowFields,offer_id:id,terms_revision_id:id,product_id:id,access_ref:id});
const purchase=shape({...orderScope,...seen,purchase_id:id,product_id:id,payment_entry_id:id,state:en("confirmed","voided","unknown")});
const access=shape({...orderScope,...seen,purchase_id:id,product_id:id,access_ref:id,state:en("granted","denied","revoked","unknown")});
const paidAccessSchema=shape({...orderBase,expected_entitlements:list(entitlement,100,1),purchases:list(purchase,200),access_evidence:list(access,400)});
const caseScope={...orderScope,case_id:id},caseKeys=Object.keys(caseScope),caseAction=en("refund","cancel_order");
const request=shape({...caseScope,...seen,action:caseAction,state:en("confirmed","withdrawn","unknown"),requested_refund_minor_units:nullable(amount)});
const supportPolicy=shape({...caseScope,...denom,...seen,...windowFields,offer_id:id,policy_revision_id:id,action:caseAction,
  disposition:en("allowed_in_supplied_policy","manual_review","not_covered","unknown"),max_refund_minor_units:nullable(amount)});
const supportSchema=shape({...orderBase,case_id:id,request,policy:nullable(supportPolicy)});

export const GETCOURSE_CAMPAIGN_REVIEW_DESCRIPTORS=[
  {name:"getcourse_bundle_price_review",title:"Review a course bundle and combined discounts",description:"Calculate exact integer amounts from supplied component offers and explicitly compatible ordered discount terms; compare a supplied provider quote. No offer or price change.",inputSchema:bundleSchema,annotations:READ_ONLY},
  {name:"getcourse_personal_promotion_review",title:"Review a personal promotion for a specific buyer",description:"Check exact supplied assignment, current offer revision, expiry/use count and observed provider applicability; calculate the stated discount only. No issuance, redemption or search for other buyers.",inputSchema:promoSchema,annotations:READ_ONLY},
  {name:"getcourse_prelaunch_checkout_review",title:"Review non-charging campaign checkout test evidence",description:"Compare supplied page, form, offer, price and test-order witnesses with a verified no-charge witness from the same test. No actual browser submission, order creation or payment.",inputSchema:prelaunchSchema,annotations:READ_ONLY},
  {name:"getcourse_paid_access_gap_review",title:"Review a paid-order access gap",description:"Reuse existing order settlement and reconcile exact expected entitlement, linked purchase and supplied current access evidence. Identify missing or denied access separately; no new grant.",inputSchema:paidAccessSchema,annotations:READ_ONLY},
  {name:"getcourse_refund_cancellation_review",title:"Review a refund or cancellation request",description:"Review an exact supplied request, current policy evidence and existing payment reconciliation, preparing an editable draft for the authorized operator. No refund, cancellation, rights determination or contact.",inputSchema:supportSchema,annotations:READ_ONLY}
];
export const GETCOURSE_CAMPAIGN_REVIEW_NAMES=GETCOURSE_CAMPAIGN_REVIEW_DESCRIPTORS.map(d=>d.name);
export const GETCOURSE_CAMPAIGN_REVIEW_REQUIREMENTS={getcourse_bundle_price_review:["F360"],getcourse_personal_promotion_review:["F361"],
  getcourse_prelaunch_checkout_review:["F362"],getcourse_paid_access_gap_review:["F363"],getcourse_refund_cancellation_review:["F364"]};
export const GETCOURSE_CAMPAIGN_REVIEW_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",requirements:["F360","F361","F362","F363","F364"]};
export const GETCOURSE_CAMPAIGN_REVIEW_INTENT_HINTS=["комплект курсов","скидки на курсы","персональный промокод курса","проверка промокода курса",
  "тест покупки курса","тестирование акции школы","оплачено но нет доступа к курсу","оплачено доступ не выдан","course bundle",
  "personal course promotion","course checkout test","course refund request"];

const sameDenom=(a,b)=>a.currency===b.currency&&a.minor_unit_exponent===b.minor_unit_exponent;
const denomOf=x=>({currency:x.currency,minor_unit_exponent:x.minor_unit_exponent});
const sameOrder=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
const sameSet=(a,b)=>sameOrder([...a].sort(cmp),[...b].sort(cmp));
const componentKey=x=>JSON.stringify([x.product_id,x.offer_id,x.revision_id,x.quantity]);
const discountKey=x=>JSON.stringify([x.discount_id,x.source_id]);
function readEvidence(x,input,keys,asOf,p){scope(x,input,keys,p);return observed(x.observed_at,asOf,p+".observed_at");}
function windowState(x,asOf,p){
  const start=instant(x.valid_from,p+".valid_from"),end=x.valid_until===null?null:instant(x.valid_until,p+".valid_until");
  if(end!==null&&end<start)fail("invalid_validity_window",p);
  return start<=asOf&&(end===null||asOf<=end);
}
function exactAmount(n,p){if(n<0n||n>BigInt(MAX_AMOUNT))fail("amount_out_of_range",p);return Number(n);}
function ruleDeduction(r,subtotal,remaining,p){
  if(r.kind==="fixed"){
    if(r.fixed_minor_units===null||r.rate_basis_points!==null)fail("invalid_discount_terms",p);
    return r.fixed_minor_units;
  }
  if(r.fixed_minor_units!==null||r.rate_basis_points===null)fail("invalid_discount_terms",p);
  const base=r.basis==="original_subtotal"?subtotal:remaining;
  const n=BigInt(base)*BigInt(r.rate_basis_points);
  return exactAmount((n+(r.rounding==="nearest_half_up"?5000n:0n))/10000n,p);
}
function bundleReview(input){
  const asOf=instant(input.as_of,"as_of"),products=input.products,discounts=input.discounts,c=input.compatibility,q=input.observed_quote;
  unique(products,x=>x.offer_id,"products.offer_id");unique(products,x=>x.product_id,"products.product_id");unique(discounts,x=>x.discount_id,"discounts");
  for(const [key,items] of [["products",products],["discounts",discounts]])for(const x of items){
    readEvidence(x,input,bundleKeys,asOf,key);if(!sameDenom(x,input))fail("denomination_mismatch",key);
    if(key==="discounts"){windowState(x,asOf,key);ruleDeduction(x,0,0,key);}
  }
  const offers=products.map(x=>x.offer_id),ids=discounts.map(x=>x.discount_id);
  const exactBundle=x=>{unique(x.components,c=>c.offer_id,"bundle_witness.components");unique(x.ordered_discounts,d=>d.discount_id,"bundle_witness.ordered_discounts");
    return sameSet(x.components.map(componentKey),products.map(componentKey))&&sameOrder(x.ordered_discounts.map(discountKey),discounts.map(discountKey));};
  let compatCurrent=false,quoteMatchesScope=false;
  if(c){readEvidence(c,input,bundleKeys,asOf,"compatibility");
    compatCurrent=windowState(c,asOf,"compatibility")&&exactBundle(c);}
  if(q){readEvidence(q,input,bundleKeys,asOf,"observed_quote");
    quoteMatchesScope=sameDenom(q,input)&&exactBundle(q)&&
      Date.parse(q.observed_at)>=Math.max(...products.map(x=>Date.parse(x.observed_at)),...discounts.map(x=>Date.parse(x.observed_at)),c?Date.parse(c.observed_at):-Infinity);}
  const subtotal=products.some(x=>x.unit_price_minor_units===null)?null:exactAmount(products.reduce((n,x)=>n+BigInt(x.quantity)*BigInt(x.unit_price_minor_units),0n),"subtotal");
  let status,computed=null,applied=[];
  if(products.some(x=>x.availability!=="available"))status="product_availability_not_confirmed";
  else if(subtotal===null)status="component_price_unknown";
  else if(!compatCurrent)status="exact_compatibility_not_evidenced";
  else if(c.state!=="compatible")status=c.state==="incompatible"?"incompatible_bundle_or_discounts":"compatibility_unknown";
  else if(discounts.some(r=>!windowState(r,asOf,"discounts")))status="discount_not_current";
  else{
    let remaining=subtotal;
    for(const r of discounts){const d=ruleDeduction(r,subtotal,remaining,"discounts."+r.discount_id);
      if(d>remaining){status="discount_exceeds_remaining_total";break;}
      remaining-=d;applied.push({discount_id:r.discount_id,source_id:r.source_id,deduction_minor_units:d,remaining_minor_units:remaining});}
    if(!status){computed=remaining;status=!q?"computed_from_supplied_terms":!quoteMatchesScope?"quote_scope_or_freshness_differs":q.amount_minor_units===computed?"matches_supplied_provider_quote":"supplied_quote_amount_differs";}
    else applied=[];
  }
  return {...bundleScopeValues(input),...denomOf(input),status,offer_ids:offers,ordered_discount_ids:ids,subtotal_minor_units:subtotal,
    computed_total_minor_units:computed,applied_discounts:applied,observed_quote_minor_units:q?.amount_minor_units??null,
    quote_difference_minor_units:computed!==null&&quoteMatchesScope?q.amount_minor_units-computed:null,quote_source_id:q?.source_id??null,
    compatibility_source_id:c?.source_id??null,component_source_ids:products.map(x=>x.source_id),offer_changed:false,
    interpretation:"Integer calculation follows only the exact supplied ordered terms. A matching supplied quote is not a payment or live provider action."};
}
const bundleScopeValues=x=>({school_id:x.school_id,bundle_id:x.bundle_id});
function promotionReview(input){
  const asOf=instant(input.as_of,"as_of"),o=input.offer,a=input.assignment,w=input.observed_applicability,keys=Object.keys(promoScope);
  readEvidence(o,input,offerKeys,asOf,"offer");let active=false;
  if(a){readEvidence(a,input,keys,asOf,"assignment");if(a.offer_revision_id!==o.revision_id||!sameDenom(a,o))fail("promotion_offer_or_denomination_mismatch","assignment");
    active=windowState(a,asOf,"assignment");ruleDeduction(a,0,0,"assignment");}
  let witnessMatches=false;
  if(w){readEvidence(w,input,keys,asOf,"observed_applicability");witnessMatches=!!a&&w.offer_revision_id===o.revision_id&&sameDenom(w,o)&&
    w.assignment_source_id===a.source_id&&Date.parse(w.observed_at)>=Math.max(Date.parse(a.observed_at),Date.parse(o.observed_at));}
  let status,computed=null;
  if(!a)status="assignment_not_supplied";
  else if(a.state!=="active"||!active)status="assignment_not_active_in_supplied_terms";
  else if(a.remaining_uses===null)status="remaining_uses_unknown";
  else if(a.remaining_uses===0)status="supplied_use_limit_exhausted";
  else if(o.amount_minor_units===null)status="offer_amount_unknown";
  else{
    const d=ruleDeduction(a,o.amount_minor_units,o.amount_minor_units,"assignment");
    if(d>o.amount_minor_units)status="discount_exceeds_offer_amount";
    else{
      computed=o.amount_minor_units-d;
      status=!w?"terms_candidate_provider_applicability_not_configured":!witnessMatches?"provider_witness_scope_or_freshness_differs":
        w.state!=="applicable"?w.state==="not_applicable"?"provider_not_applicable_in_supplied_witness":"provider_applicability_unknown":
        w.quoted_amount_minor_units===null?"provider_quote_unknown":w.quoted_amount_minor_units===computed?"applicable_and_quote_matches_in_supplied_witness":"provider_quote_differs";
    }
  }
  return {school_id:input.school_id,customer_ref:input.customer_ref,offer_id:input.offer_id,promotion_ref:input.promotion_ref,...denomOf(o),
    status,offer_revision_id:o.revision_id,offer_source_id:o.source_id,assignment_source_id:a?.source_id??null,applicability_source_id:w?.source_id??null,
    computed_price_minor_units:computed,observed_quote_minor_units:w?.quoted_amount_minor_units??null,remaining_uses:a?.remaining_uses??null,
    promotion_issued:false,promotion_redeemed:false,interpretation:"Exact existing pseudonymous buyer/offer assignment only, never infer from a name or issue/redeem a code."};
}
function prelaunchReview(input){
  const asOf=instant(input.as_of,"as_of"),i=input.intended,s=input.observed_surface,q=input.observed_offer,o=input.observed_order,p=input.observed_payment;
  readEvidence(i,input,testKeys,asOf,"intended");
  for(const [name,x] of [["observed_surface",s],["observed_offer",q],["observed_order",o],["observed_payment",p]])if(x)readEvidence(x,input,testKeys,asOf,name);
  for(const [name,x] of [["observed_surface",s],["observed_offer",q]])if(x&&instant(x.checked_at,name+".checked_at")>Date.parse(x.observed_at))fail("check_after_observation",name);
  if(o&&instant(o.created_at,"observed_order.created_at")>Date.parse(o.observed_at))fail("order_after_observation","observed_order");
  const fresh=x=>x.environment===input.environment&&Date.parse(x.observed_at)>=Date.parse(i.observed_at);
  const checkedAfterIntent=x=>Date.parse(x.checked_at)>=Date.parse(i.observed_at);
  const amountMatches=x=>sameDenom(x,i)&&x.amount_minor_units===i.amount_minor_units;
  const stage=(name,record,matches)=>({stage:name,state:!record?"not_supplied":matches?"matches":"differs_or_unconfirmed",source_id:record?.source_id??null});
  const stages=[stage("page_and_form",s,s&&fresh(s)&&checkedAfterIntent(s)&&s.page_id===i.page_id&&s.form_id===i.form_id&&s.page_state==="available"&&s.form_state==="accepted"),
    stage("offer_and_amount",q,q&&fresh(q)&&checkedAfterIntent(q)&&q.page_id===i.page_id&&q.form_id===i.form_id&&q.offer_id===i.offer_id&&q.offer_revision_id===i.offer_revision_id&&amountMatches(q)),
    stage("test_order",o,o&&fresh(o)&&o.offer_id===i.offer_id&&o.offer_revision_id===i.offer_revision_id&&amountMatches(o)&&o.state==="created"&&o.marked_test_order&&
      !!s&&!!q&&Date.parse(o.created_at)>=Math.max(Date.parse(s.checked_at),Date.parse(q.checked_at))),
    stage("no_posted_payment",p,p&&fresh(p)&&!!o&&p.order_id===o.order_id&&p.state==="none_posted_confirmed"&&Date.parse(p.observed_at)>=Date.parse(o.observed_at))];
  let status;
  if(p&&p.state!=="none_posted_confirmed")status="payment_outcome_requires_reconciliation_no_repeat";
  else if(!["sandbox","provider_test_mode"].includes(input.environment))status="provider_test_environment_not_evidenced";
  else if(stages.every(x=>x.state==="matches"))status="non_charging_test_matches_supplied_witnesses";
  else status="test_evidence_incomplete_or_differs";
  const checklist={school_id:input.school_id,campaign_id:input.campaign_id,test_run_id:input.test_run_id,environment:input.environment,
    intended_offer:i.offer_id,intended_revision:i.offer_revision_id,...denomOf(i),intended_amount_minor_units:i.amount_minor_units,stages,status};
  return {...checklist,observed_order_id:o?.order_id??null,payment_state:p?.state??"not_supplied",test_executed:false,order_created:false,
    artifact:artifact("checkout-test-review.json","application/json; charset=utf-8",checklist),
    interpretation:"Supplied evidence review, not a live checkout test. Use the existing authorized provider test mode; do not repeat or create a real charge."};
}
function settlement(input){
  scope(input.order,input,orderKeys,"order");
  // Only payment records for this order, not unrelated account exports.
  for(const p of input.payments)scope(p,input,["school_id","order_id"],"payments");
  const r=executeGetcourseCommerceReview("getcourse_unpaid_order_review",{school_id:input.school_id,as_of:input.as_of,orders:[input.order],payments:input.payments});
  if(!r.ok)fail(r.error,r.field??"payment_reconciliation");
  return r.result.rows[0];
}
function accessGap(input){
  const asOf=instant(input.as_of,"as_of"),l=settlement(input),rows=[];
  unique(input.expected_entitlements,x=>[x.product_id,x.access_ref].join(":"),"expected_entitlements");
  unique(input.purchases,x=>x.purchase_id,"purchases");
  for(const e of input.expected_entitlements){readEvidence(e,input,orderKeys,asOf,"expected_entitlements");windowState(e,asOf,"expected_entitlements");if(e.offer_id!==input.order.offer_id)fail("entitlement_offer_mismatch","expected_entitlements");}
  for(const x of input.purchases)readEvidence(x,input,orderKeys,asOf,"purchases");
  for(const x of input.access_evidence)readEvidence(x,input,orderKeys,asOf,"access_evidence");
  const isPaid=["paid_in_supplied_ledger","overpaid_in_supplied_ledger"].includes(l.settlement_state)&&l.total_due_minor_units>0&&input.order.status!=="cancelled";
  // F351 already reconciles and deduplicates entries. Retain its exact matched
  // refund IDs to distinguish a fully returned linked charge from the current paid order.
  const entries=new Map(input.payments.map(p=>[p.entry_id,p])),fullyRefunded=new Set();
  for(const id of l.posted_charge_ids){
    const charge=entries.get(id),returned=l.matched_refund_ids.map(id=>entries.get(id)).filter(p=>p.related_charge_id===id).reduce((n,p)=>n+p.amount_minor_units,0);
    if(charge.amount_minor_units>0&&returned>=charge.amount_minor_units)fullyRefunded.add(id);
  }
  for(const e of input.expected_entitlements){
    const candidates=input.purchases.filter(p=>p.product_id===e.product_id&&p.state==="confirmed"&&l.posted_charge_ids.includes(p.payment_entry_id));
    let status,match=null,evidence=[];
    if(!isPaid)status="settled_paid_order_not_evidenced";
    else if(!windowState(e,asOf,"expected_entitlements"))status="entitlement_not_current_in_supplied_terms";
    else if(candidates.length!==1)status=candidates.length?"multiple_linked_purchases_require_review":"confirmed_linked_purchase_not_supplied";
    else{
      match=candidates[0];
      const charge=entries.get(match.payment_entry_id);
      if(charge.occurred_at>match.observed_at)status="linked_payment_after_purchase_observation";
      else if(fullyRefunded.has(match.payment_entry_id))status="linked_purchase_payment_refunded_requires_review";
      else{
        const notBefore=Math.max(Date.parse(match.observed_at),Date.parse(e.observed_at),Date.parse(e.valid_from));
        const current=input.access_evidence.filter(a=>a.product_id===e.product_id&&a.purchase_id===match.purchase_id&&
          a.access_ref===e.access_ref&&Date.parse(a.observed_at)>=notBefore);
        const newest=Math.max(-Infinity,...current.map(x=>Date.parse(x.observed_at)));
        evidence=current.filter(x=>Date.parse(x.observed_at)===newest);
        const states=new Set(evidence.map(x=>x.state));
        status=!evidence.length?"current_access_verification_not_supplied":states.size>1?"conflicting_access_evidence":
          states.has("granted")?"access_observed_granted":states.has("denied")||states.has("revoked")?"paid_access_gap_observed":"access_state_unknown";
      }
    }
    rows.push({product_id:e.product_id,access_ref:e.access_ref,terms_revision_id:e.terms_revision_id,terms_source_id:e.source_id,
      status,purchase_id:match?.purchase_id??null,purchase_source_id:match?.source_id??null,payment_entry_id:match?.payment_entry_id??null,
      access_source_ids:[...new Set(evidence.map(x=>x.source_id))].sort(cmp)});
  }
  return {school_id:input.school_id,customer_ref:input.customer_ref,order_id:input.order_id,settlement:l,entitlements:rows,
    observed_paid_access_gaps:rows.filter(r=>r.status==="paid_access_gap_observed").map(r=>r.access_ref),access_changed:false,
    next_route:"Use existing F186/F187 payment and access verification/update only through its authorized provider route; no second verifier or grant here.",
    interpretation:"Missing verification is not denial. An observed gap needs a confirmed paid order, exact linked purchase and current denied/revoked witness."};
}
function refundCancellation(input){
  const asOf=instant(input.as_of,"as_of"),r=input.request,p=input.policy,l=settlement(input),cancel=r.action==="cancel_order";
  readEvidence(r,input,caseKeys,asOf,"request");
  if(cancel?r.requested_refund_minor_units!==null:r.requested_refund_minor_units===null||r.requested_refund_minor_units===0)fail("request_amount_or_action_mismatch","request");
  let current=false;
  if(p){readEvidence(p,input,caseKeys,asOf,"policy");if(p.action!==r.action||p.offer_id!==input.order.offer_id||!sameDenom(p,input.order))fail("policy_scope_or_action_mismatch","policy");current=windowState(p,asOf,"policy");}
  const moneyUnknown=l.reconciled_posted_net_minor_units===null||l.in_flight_entry_ids.length>0;
  let status;
  if(r.state!=="confirmed")status="request_not_confirmed";
  else if(cancel&&input.order.status==="cancelled")status="order_already_cancelled_in_supplied_record";
  else if(!p||!current)status="current_policy_not_supplied";
  else if(p.disposition!=="allowed_in_supplied_policy")status="policy_requires_operator_review";
  else if(!cancel&&moneyUnknown)status="payment_reconciliation_needed";
  else if(!cancel&&p.max_refund_minor_units===null)status="policy_amount_not_evidenced";
  else if(!cancel&&(r.requested_refund_minor_units>p.max_refund_minor_units||r.requested_refund_minor_units>l.reconciled_posted_net_minor_units))status="requested_amount_exceeds_supplied_policy_or_posted_net";
  else status="review_draft_candidate";
  const draft=status==="review_draft_candidate"?{school_id:input.school_id,customer_ref:input.customer_ref,order_id:input.order_id,case_id:input.case_id,
    requested_action:r.action,requested_refund_minor_units:r.requested_refund_minor_units,request_source_id:r.source_id,policy_revision_id:p.policy_revision_id,
    policy_source_id:p.source_id,order_source_id:input.order.source_id,...denomOf(input.order),
    posted_net_minor_units:moneyUnknown?null:l.reconciled_posted_net_minor_units,payment_reconciliation_needed:moneyUnknown,provider_action_status:"not_configured"}:null;
  return {school_id:input.school_id,customer_ref:input.customer_ref,order_id:input.order_id,case_id:input.case_id,status,requested_action:r.action,
    requested_refund_minor_units:r.requested_refund_minor_units,policy_disposition:p?.disposition??"not_supplied",policy_source_id:p?.source_id??null,
    settlement:l,payment_reconciliation_needed:moneyUnknown,artifact:draft?artifact("order-support-review.json","application/json; charset=utf-8",draft):null,
    refund_performed:false,cancellation_performed:false,interpretation:"The draft records supplied policy and request evidence, not a determination of legal rights. Review a cancellation request separately from unsettled payment; no actual transaction or state change."};
}
const handlers={getcourse_bundle_price_review:bundleReview,getcourse_personal_promotion_review:promotionReview,
  getcourse_prelaunch_checkout_review:prelaunchReview,getcourse_paid_access_gap_review:accessGap,getcourse_refund_cancellation_review:refundCancellation};
export const executeGetcourseCampaignReview=(name,args)=>executeSupplied(GETCOURSE_CAMPAIGN_REVIEW_DESCRIPTORS,handlers,name,args);
export const registerGetcourseCampaignReviewPort=(s,deps)=>registerSupplied(GETCOURSE_CAMPAIGN_REVIEW_DESCRIPTORS,executeGetcourseCampaignReview,s,deps);
