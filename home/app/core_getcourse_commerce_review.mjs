// F351–354 and F379: exact supplied-order/checkout/ledger/partner review.
// No provider requests, payment attempts, retries, transfers, messages or mutations.
import {str,pattern,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,fail,instant,observed,
  scope,unique,canonicalText,artifact,executeSupplied,registerSupplied,cmp,MINUTE} from "./core_getcourse_supplied_data.mjs";
const amount=integer(0,1_000_000_000_000);
const signedAmount=integer(-1_000_000_000_000,1_000_000_000_000);
const currency=pattern(3,"^[A-Z]{3}$"),exponent=integer(0,3);
const denom={currency,minor_unit_exponent:exponent};
const school={school_id:id};
const order=shape({...school,...denom,order_id:id,customer_ref:id,offer_id:id,source_id:id,observed_at:stamp,created_at:stamp,
  status:en("open","pending","completed","cancelled","unknown"),total_due_minor_units:nullable(amount),
  payment_history_complete:bool,checkout_key:nullable(id)});
const payment=shape({...school,...denom,order_id:id,entry_id:id,source_id:id,observed_at:stamp,occurred_at:stamp,
  kind:en("charge","refund"),state:en("posted","pending","failed","unknown"),amount_minor_units:amount,related_charge_id:nullable(id)});
const orderInput={...school,as_of:stamp,orders:list(order,150),payments:list(payment,600)};
const unpaidSchema=shape(orderInput);
const duplicateSchema=shape({...orderInput,near_window_minutes:integer(1,1440)});
const checkoutScope={...school,checkout_id:id,attempt_id:id,customer_ref:id};
const checkoutIssue=shape({...checkoutScope,source_id:id,observed_at:stamp,
  category:en("form_error","tariff_mismatch","payment_method_unavailable","link_unavailable","provider_error","unknown"),
  detail:str(500)});
const paymentWitness=shape({...checkoutScope,source_id:id,observed_at:stamp,
  state:en("none_posted_confirmed","posted","pending","unknown")});
const offerAmount={offer_id:id,...denom,amount_minor_units:amount,source_id:id,observed_at:stamp};
const checkoutSchema=shape({...checkoutScope,as_of:stamp,expected_offer:nullable(shape({...school,...offerAmount})),observed_offer:nullable(shape({...checkoutScope,...offerAmount})),
  checkout_outcome:en("not_completed","failed","pending","succeeded","unknown"),checkout_outcome_source_id:id,checkout_observed_at:stamp,
  payment_evidence:paymentWitness,issues:list(checkoutIssue,30)});
const installment=shape({installment_id:id,due_at:stamp,amount_minor_units:amount,
  allocated_paid_minor_units:nullable(amount),allocation_source_id:nullable(id),allocation_observed_at:nullable(stamp)});
const installmentSchema=shape({...school,as_of:stamp,order, payments:list(payment,600),
  schedule_source_id:id,terms_revision_id:id,schedule_observed_at:stamp,installments:list(installment,60,1)});
const basisKind=en("net_paid","gross_sale","explicit_terms_amount");
const sale=shape({...school,...denom,sale_id:id,partner_id:id,source_id:id,attribution_source_id:id,observed_at:stamp,
  occurred_at:stamp,state:en("confirmed_sale","confirmed_adjusted_basis","cancelled","unknown"),
  qualifying_basis:nullable(amount),basis_kind:basisKind});
const terms=shape({...school,...denom,partner_id:id,terms_id:id,source_id:id,observed_at:stamp,
  effective_from:stamp,effective_until:nullable(stamp),rate_basis_points:integer(0,10000),
  basis_kind:basisKind,rounding:en("floor","nearest_half_up")});
const accrual=shape({...school,...denom,partner_id:id,sale_id:id,entry_id:id,source_id:id,observed_at:stamp,
  occurred_at:stamp,state:en("posted","pending","voided","unknown"),amount_minor_units:signedAmount});
const payout=shape({...school,...denom,partner_id:id,sale_id:nullable(id),entry_id:id,source_id:id,observed_at:stamp,
  occurred_at:stamp,state:en("posted","pending","failed","unknown"),amount_minor_units:amount});
const referralSchema=shape({...school,as_of:stamp,sales:list(sale,200),terms:list(terms,200),
  accruals:list(accrual,600),payouts:list(payout,600),
  complete_accruals:bool,complete_payouts:bool});
export const GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS=[
  {name:"getcourse_unpaid_order_review",title:"Review unpaid and partially paid school orders",
    description:"Reconcile exact supplied order totals, posted charges/refunds, incomplete histories and in-flight payments. Flag observed outstanding amounts without initiating payment or contact.",inputSchema:unpaidSchema,annotations:READ_ONLY},
  {name:"getcourse_checkout_diagnostics",title:"Diagnose supplied checkout evidence",
    description:"Compare intended and observed offer and amount, explicit checkout issues and current supplied payment evidence. Return defect-specific next checks; no retry or repair.",inputSchema:checkoutSchema,annotations:READ_ONLY},
  {name:"getcourse_duplicate_order_review",title:"Review possible duplicate school orders",
    description:"Detect exact shared checkout-key conflicts and same-customer/offer/amount recent order pairs; show observed settlement state, no merging, cancellation or charging.",inputSchema:duplicateSchema,annotations:READ_ONLY},
  {name:"getcourse_installment_schedule_review",title:"Reconcile an installment schedule",
    description:"Compare explicit contractual installments and allocated payment evidence against supplied posted order settlement. Do not allocate payments by guessing or charge an installment.",inputSchema:installmentSchema,annotations:READ_ONLY},
  {name:"getcourse_partner_commission_review",title:"Reconcile supplied partner sales, accruals and payouts",
    description:"Calculate exact stated commission terms per sale, compare posted accrual and explicitly linked payout evidence separately by currency. No contract interpretation, payout or transfer.",inputSchema:referralSchema,annotations:READ_ONLY}
];
export const GETCOURSE_COMMERCE_REVIEW_NAMES=GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS.map(d=>d.name);
export const GETCOURSE_COMMERCE_REVIEW_REQUIREMENTS={
  getcourse_unpaid_order_review:["F351"],getcourse_checkout_diagnostics:["F352"],getcourse_duplicate_order_review:["F353"],
  getcourse_installment_schedule_review:["F354"],getcourse_partner_commission_review:["F379"]
};
export const GETCOURSE_COMMERCE_REVIEW_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",requirements:["F351","F352","F353","F354","F379"]};
export const GETCOURSE_COMMERCE_REVIEW_INTENT_HINTS=["неоплаченные заказы","незавершенная оплата","незавершённая оплата","дубли заказов",
  "график рассрочки","партнерские начисления","партнёрские начисления","unpaid orders","checkout failure","duplicate orders","installment schedule","partner commissions"];
const sum=(a,f)=>a.reduce((n,x)=>n+f(x),0);
const sameDenom=(a,b)=>a.currency===b.currency&&a.minor_unit_exponent===b.minor_unit_exponent;
const denomOf=x=>({currency:x.currency,minor_unit_exponent:x.minor_unit_exponent});
function ledgerRows(items,asOf,scopeValue,field,identityFields){
  const grouped=new Map();
  for(const row of items){
    scope(row,scopeValue,["school_id"],field+"."+row.entry_id);
    const time=observed(row.observed_at,asOf,field+"."+row.entry_id+".observed_at"),
      occurred=instant(row.occurred_at,field+"."+row.entry_id+".occurred_at");
    if(occurred>time)fail("ledger_occurs_after_observation",field+"."+row.entry_id);
    if(!grouped.has(row.entry_id))grouped.set(row.entry_id,[]);
    grouped.get(row.entry_id).push({row,time});
  }
  const latest=[],conflicts=[];
  for(const [entry_id,group] of grouped){
    const identities=new Set(group.map(({row})=>canonicalText(identityFields.map(k=>row[k]))));
    const maxTime=Math.max(...group.map(x=>x.time));
    const rows=group.filter(x=>x.time===maxTime).map(x=>x.row);
    const state=new Set(rows.map(r=>r.state));
    // A later non-posted observation cannot settle the fate of a previously
    // posted immutable entry. Reconcile the contradiction rather than erase
    // money; independent refund or signed adjustment entries stay separate.
    const postedRegression=!state.has("posted")&&group.some(x=>x.row.state==="posted");
    if(identities.size>1||state.size>1||postedRegression){
      conflicts.push({entry_id,records:group.map(x=>x.row),reason:identities.size>1?"entry_identity_conflict":
        state.size>1?"latest_state_conflict":"posted_state_regression_requires_review"});
      continue;
    }
    latest.push({...rows[0],source_ids:[...new Set(rows.map(r=>r.source_id))].sort(cmp)});
  }
  return {latest,conflicts};
}
function reconcileOrders(input){
  const asOf=instant(input.as_of,"as_of");
  unique(input.orders,o=>o.order_id,"orders");
  const byOrder=new Map();
  for(const o of input.orders){
    scope(o,input,["school_id"],"orders."+o.order_id);
    const at=observed(o.observed_at,asOf,"orders."+o.order_id+".observed_at"),created=instant(o.created_at,"orders."+o.order_id+".created_at");
    if(created>at)fail("invalid_order_times","orders."+o.order_id);
    byOrder.set(o.order_id,{...o,created});
  }
  const ledger=ledgerRows(input.payments,asOf,input,"payments",["order_id","currency","minor_unit_exponent","kind","amount_minor_units","related_charge_id","occurred_at"]);
  const issues=new Map(input.orders.map(o=>[o.order_id,[]])),unlinked=[];
  const issue=(order_id,entry_id,reason)=>{
    const x={entry_id,reason};
    if(issues.has(order_id))issues.get(order_id).push(x);else unlinked.push({order_id,...x});
  };
  for(const c of ledger.conflicts)for(const order_id of new Set(c.records.map(x=>x.order_id)))issue(order_id,c.entry_id,c.reason);
  const valid=[];
  for(const p of ledger.latest){
    const order=byOrder.get(p.order_id);
    if(!order){issue(p.order_id,p.entry_id,"order_not_supplied");continue;}
    if(!sameDenom(p,order)){issue(p.order_id,p.entry_id,"currency_or_minor_unit_mismatch");continue;}
    if(instant(p.occurred_at,"payments."+p.entry_id+".occurred_at")<order.created){issue(p.order_id,p.entry_id,"payment_precedes_order");continue;}
    if(p.kind==="charge"&&p.related_charge_id!==null){issue(p.order_id,p.entry_id,"charge_has_refund_link");continue;}
    valid.push(p);
  }
  const postedCharges=new Map(valid.filter(p=>p.kind==="charge"&&p.state==="posted").map(p=>[p.entry_id,p]));
  const refundGroups=new Map();
  for(const p of valid)if(p.kind==="refund"&&p.state==="posted"){
    const charge=postedCharges.get(p.related_charge_id);
    if(!charge||charge.order_id!==p.order_id||!sameDenom(charge,p)||p.occurred_at<charge.occurred_at){
      issue(p.order_id,p.entry_id,"posted_refund_without_matching_prior_charge");continue;
    }
    if(!refundGroups.has(charge.entry_id))refundGroups.set(charge.entry_id,[]);
    refundGroups.get(charge.entry_id).push(p);
  }
  const verifiedRefunds=[];
  for(const [chargeId,refunds] of refundGroups){
    const charge=postedCharges.get(chargeId);
    if(sum(refunds,r=>r.amount_minor_units)>charge.amount_minor_units){
      for(const r of refunds)issue(r.order_id,r.entry_id,"refund_total_exceeds_charge");
    }else verifiedRefunds.push(...refunds);
  }
  const results=input.orders.map(o=>{
    const all=valid.filter(p=>p.order_id===o.order_id);
    const posted=all.filter(p=>p.kind==="charge"&&p.state==="posted");
    const reversed=verifiedRefunds.filter(p=>p.order_id===o.order_id);
    const pending=all.filter(p=>p.state==="pending"||p.state==="unknown");
    const errors=issues.get(o.order_id);
    const charges=sum(posted,p=>p.amount_minor_units),refunds=sum(reversed,p=>p.amount_minor_units);
    const knownNet=charges-refunds;
    const reconciled=o.payment_history_complete&&!errors.length?knownNet:null;
    const due=o.total_due_minor_units;
    const postedBalanceDifference=reconciled===null||due===null?null:due-reconciled;
    const outstanding=postedBalanceDifference===null||pending.length?null:Math.max(0,postedBalanceDifference);
    const excess=postedBalanceDifference===null||pending.length?null:Math.max(0,-postedBalanceDifference);
    let settlement;
    if(errors.length)settlement="conflicting_ledger_evidence";
    else if(!o.payment_history_complete||due===null)settlement="incomplete_payment_evidence";
    else if(pending.length)settlement="in_flight_or_unknown_payment";
    else if(excess>0)settlement="overpaid_in_supplied_ledger";
    else if(outstanding===0)settlement=due===0?"no_amount_due":"paid_in_supplied_ledger";
    else settlement=reconciled===0?"unpaid_in_supplied_ledger":"partially_paid_in_supplied_ledger";
    let next;
    if(o.status==="cancelled")next="review_cancelled_order_only";
    else if(errors.length||pending.length||!o.payment_history_complete||due===null)next="reconcile_existing_payment_before_any_retry";
    else if(o.status==="completed"&&outstanding>0)next="order_state_conflicts_with_supplied_balance";
    else if(o.status==="open"||o.status==="pending")next=outstanding>0?"review_existing_balance_and_authorized_payment_assistance":"no_new_payment_needed";
    else next="review_order_state";
    return {order_id:o.order_id,customer_ref:o.customer_ref,offer_id:o.offer_id,order_source_id:o.source_id,order_status:o.status,...denomOf(o),
      total_due_minor_units:due,observed_posted_charges_minor_units:charges,observed_matched_refunds_minor_units:refunds,
      reconciled_posted_net_minor_units:reconciled,posted_balance_difference_minor_units:postedBalanceDifference,
      outstanding_minor_units:outstanding,excess_minor_units:excess,
      payment_history_complete:o.payment_history_complete,posted_charge_ids:posted.map(p=>p.entry_id).sort(cmp),
      matched_refund_ids:reversed.map(p=>p.entry_id).sort(cmp),in_flight_entry_ids:pending.map(p=>p.entry_id).sort(cmp),
      failed_entry_ids:all.filter(p=>p.state==="failed").map(p=>p.entry_id).sort(cmp),
      conflicts:errors,settlement_state:settlement,next_review:next};
  });
  return {rows:results,unlinked_payment_issues:unlinked};
}
function unpaidReview(input){
  const r=reconcileOrders(input);
  const actionable=r.rows.filter(o=>o.next_review==="review_existing_balance_and_authorized_payment_assistance").map(o=>o.order_id);
  return {school_id:input.school_id,as_of:input.as_of,...r,unpaid_or_partial_review_order_ids:actionable,
    interpretation:"Only supplied complete posted settlement and explicit order totals justify an observed outstanding amount. In-flight, conflicting and missing histories are not new payment instructions; no contact or transaction occurred."};
}
function checkoutDiagnostics(input){
  const asOf=instant(input.as_of,"as_of");
  const checkoutAt=observed(input.checkout_observed_at,asOf,"checkout_observed_at");
  const keys=["school_id","checkout_id","attempt_id","customer_ref"];
  scope(input.payment_evidence,input,keys,"payment_evidence");
  const paymentAt=observed(input.payment_evidence.observed_at,asOf,"payment_evidence.observed_at");
  const diagnostics=[];
  for(const [name,row] of [["expected_offer",input.expected_offer],["observed_offer",input.observed_offer]])
    if(row){
      scope(row,input,name==="expected_offer"?["school_id"]:keys,name);
      observed(row.observed_at,asOf,name+".observed_at");
    }
  if(input.expected_offer&&input.observed_offer){
    const e=input.expected_offer,o=input.observed_offer;
    if(e.offer_id!==o.offer_id||!sameDenom(e,o)||e.amount_minor_units!==o.amount_minor_units)
      diagnostics.push({category:"tariff_mismatch",basis:"supplied_expected_vs_observed_offer",source_ids:[e.source_id,o.source_id],
        offer_id_matches:e.offer_id===o.offer_id,denomination_matches:sameDenom(e,o),
        amount_matches:sameDenom(e,o)?e.amount_minor_units===o.amount_minor_units:null});
  }
  for(const x of input.issues){
    scope(x,input,keys,"issues."+x.source_id);observed(x.observed_at,asOf,"issues."+x.source_id+".observed_at");
    diagnostics.push({category:x.category,basis:"supplied_issue",source_ids:[x.source_id],observed_at:x.observed_at,detail:x.detail});
  }
  const actions={
    form_error:"Inspect the exact observed form field/validation error in the existing authorized checkout.",
    tariff_mismatch:"Reconcile the current offer, currency, amount and tariff terms in the existing provider.",
    payment_method_unavailable:"Verify the provider's currently configured eligible payment methods.",
    link_unavailable:"Verify the original checkout URL and its current status through the existing authorized route.",
    provider_error:"Review the existing provider error receipt and current order/payment status.",
    unknown:"Collect the missing exact checkout/receipt evidence."
  };
  const p=input.payment_evidence.state;
  const status=p==="posted"||input.checkout_outcome==="succeeded"?"possible_completed_payment_review":
    p==="pending"||p==="unknown"||input.checkout_outcome==="pending"||paymentAt<checkoutAt?"verify_payment_before_retry":
    diagnostics.length?"supplied_defect_evidence":"cause_not_established";
  return {school_id:input.school_id,checkout_id:input.checkout_id,attempt_id:input.attempt_id,customer_ref:input.customer_ref,
    status,checkout_outcome:input.checkout_outcome,checkout_outcome_source_id:input.checkout_outcome_source_id,
    payment_state:p,payment_source_id:input.payment_evidence.source_id,diagnostics,
    next_checks:[...new Set(diagnostics.map(d=>actions[d.category]))],repair_status:"not_configured",retry_performed:false,
    interpretation:"A supplied checkout failure does not prove that no payment posted. Verify current authoritative payment/order state before any separately authorized repair or retry. No provider change occurred."};
}
function duplicateReview(input){
  const r=reconcileOrders(input),byId=new Map(r.rows.map(o=>[o.order_id,o]));
  const groups=new Map();
  for(const o of input.orders)if(o.checkout_key!==null){
    if(!groups.has(o.checkout_key))groups.set(o.checkout_key,[]);groups.get(o.checkout_key).push(o);
  }
  const checkout_key_groups=[];
  const sameScope=(a,b)=>a.customer_ref===b.customer_ref&&a.offer_id===b.offer_id&&sameDenom(a,b);
  const sameOffer=(a,b)=>sameScope(a,b)&&
    a.total_due_minor_units!==null&&a.total_due_minor_units===b.total_due_minor_units;
  for(const [checkout_key,a] of groups)if(a.length>1){
    const scoped=a.every(o=>sameScope(a[0],o)), knownAmounts=new Set(a.filter(o=>o.total_due_minor_units!==null).map(o=>o.total_due_minor_units));
    checkout_key_groups.push({checkout_key,order_ids:a.map(o=>o.order_id).sort(cmp),
      status:!scoped||knownAmounts.size>1?"checkout_key_scope_or_amount_conflict":a.some(o=>o.total_due_minor_units===null)?"shared_checkout_key_amount_unknown":"possible_duplicate_checkout_key"});
  }
  const near_pairs=[];let near_pair_count=0;const nearIds=new Set();
  const sorted=[...input.orders].sort((a,b)=>cmp(a.created_at,b.created_at)||cmp(a.order_id,b.order_id));
  for(let i=0;i<sorted.length;i++)for(let j=i+1;j<sorted.length;j++){
    const a=sorted[i],b=sorted[j],delta=(Date.parse(b.created_at)-Date.parse(a.created_at))/MINUTE;
    if(delta>input.near_window_minutes)break;
    if(!sameOffer(a,b)||a.checkout_key!==null&&a.checkout_key===b.checkout_key)continue;
    near_pair_count++;nearIds.add(a.order_id);nearIds.add(b.order_id);
    if(near_pairs.length<500)near_pairs.push({order_ids:[a.order_id,b.order_id],created_delta_minutes:delta,status:"possible_duplicate_same_scope"});
  }
  const ids=new Set([...checkout_key_groups.flatMap(g=>g.order_ids),...nearIds]);
  const settlement_evidence=[...ids].sort(cmp).map(order_id=>{
    const o=byId.get(order_id);
    return {order_id,settlement_state:o.settlement_state,order_status:o.order_status,...denomOf(o),
      reconciled_posted_net_minor_units:o.reconciled_posted_net_minor_units,
      in_flight_entry_ids:o.in_flight_entry_ids,posted_charge_ids:o.posted_charge_ids,conflicts:o.conflicts};
  });
  return {school_id:input.school_id,as_of:input.as_of,near_window_minutes:input.near_window_minutes,
    checkout_key_groups,near_pairs,near_pair_count,near_pairs_truncated:near_pair_count>near_pairs.length,
    settlement_evidence,unlinked_payment_issues:r.unlinked_payment_issues,
    resolution_status:"review_only",interpretation:"Shared checkout keys and close matching customer/offer/amount records are candidates, not a confirmed duplicate or authorization to cancel, merge or charge. Review current authoritative original receipts."};
}
function installmentReview(input){
  const asOf=instant(input.as_of,"as_of");
  observed(input.schedule_observed_at,asOf,"schedule_observed_at");
  const r=reconcileOrders({...input,orders:[input.order]}),o=r.rows[0];
  unique(input.installments,x=>x.installment_id,"installments");
  const scheduleTotal=sum(input.installments,x=>x.amount_minor_units);
  const knownAllocated=sum(input.installments,x=>x.allocated_paid_minor_units??0);
  const unknownAllocated=input.installments.filter(x=>x.allocated_paid_minor_units===null).length;
  const rows=input.installments.map(x=>{
    const p="installments."+x.installment_id,due=instant(x.due_at,p+".due_at");
    if(due<Date.parse(input.order.created_at))fail("installment_precedes_order",p);
    if(x.allocated_paid_minor_units!==null){
      if(x.allocation_source_id===null||x.allocation_observed_at===null)fail("missing_allocation_evidence",p);
      if(observed(x.allocation_observed_at,asOf,p+".allocation_observed_at")<Date.parse(input.order.created_at))fail("allocation_precedes_order",p);
    }else if(x.allocation_source_id!==null||x.allocation_observed_at!==null)fail("unknown_allocation_has_evidence_fields",p);
    const outstanding=x.allocated_paid_minor_units===null?null:Math.max(0,x.amount_minor_units-x.allocated_paid_minor_units);
    const state=outstanding===null?"allocation_unknown":x.allocated_paid_minor_units>x.amount_minor_units?"allocation_exceeds_installment":
      outstanding===0?"covered_in_supplied_allocation":due<asOf?"overdue_balance_in_supplied_allocation":due===asOf?"due_now_in_supplied_allocation":"future_balance_in_supplied_allocation";
    return {...x,outstanding_minor_units:outstanding,review_state:state};
  }).sort((a,b)=>cmp(a.due_at,b.due_at)||cmp(a.installment_id,b.installment_id));
  let termsStatus=o.total_due_minor_units===null?"order_total_unknown":scheduleTotal===o.total_due_minor_units?"schedule_total_matches":"schedule_total_differs";
  let allocationStatus;
  if(rows.some(x=>x.review_state==="allocation_exceeds_installment"))allocationStatus="allocation_exceeds_installment";
  else if(o.reconciled_posted_net_minor_units!==null&&knownAllocated>o.reconciled_posted_net_minor_units)allocationStatus="known_allocation_exceeds_posted_net";
  else if(o.reconciled_posted_net_minor_units===null||unknownAllocated>0)allocationStatus="allocation_or_ledger_incomplete";
  else allocationStatus=knownAllocated===o.reconciled_posted_net_minor_units?"supplied_allocation_matches_posted_net":"supplied_allocation_differs_from_posted_net";
  return {school_id:input.school_id,as_of:input.as_of,order_id:input.order.order_id,...denomOf(o),terms_revision_id:input.terms_revision_id,
    schedule_source_id:input.schedule_source_id,schedule_total_minor_units:scheduleTotal,terms_status:termsStatus,
    known_allocated_paid_minor_units:knownAllocated,unknown_allocation_count:unknownAllocated,allocation_status:allocationStatus,
    installments:rows,order_settlement:o,unlinked_payment_issues:r.unlinked_payment_issues,
    interpretation:"Installment allocation is supplied explicitly, never FIFO or guessed. Compare the current contract and confirmed payment evidence before interpreting an installment balance; no charge or payment allocation occurred."};
}
function partnerReview(input){
  const asOf=instant(input.as_of,"as_of");
  unique(input.sales,s=>s.sale_id,"sales");unique(input.terms,t=>t.terms_id,"terms");
  const sales=new Map(),terms=[];
  for(const s of input.sales){
    scope(s,input,["school_id"],"sales."+s.sale_id);
    const seen=observed(s.observed_at,asOf,"sales."+s.sale_id+".observed_at"),occurred=instant(s.occurred_at,"sales."+s.sale_id+".occurred_at");
    if(occurred>seen)fail("sale_occurs_after_observation","sales."+s.sale_id);
    sales.set(s.sale_id,{...s,occurred});
  }
  for(const t of input.terms){
    scope(t,input,["school_id"],"terms."+t.terms_id);observed(t.observed_at,asOf,"terms."+t.terms_id+".observed_at");
    const from=instant(t.effective_from,"terms."+t.terms_id+".effective_from"),until=t.effective_until===null?null:instant(t.effective_until,"terms."+t.terms_id+".effective_until");
    if(until!==null&&until<=from)fail("invalid_terms_window","terms."+t.terms_id);
    terms.push({...t,from,until});
  }
  const a=ledgerRows(input.accruals,asOf,input,"accruals",["partner_id","sale_id","currency","minor_unit_exponent","amount_minor_units","occurred_at"]);
  const p=ledgerRows(input.payouts,asOf,input,"payouts",["partner_id","sale_id","currency","minor_unit_exponent","amount_minor_units","occurred_at"]);
  const conflictSales=new Map(),unlinked=[],unresolvedUnallocatedPayouts=new Set();
  const partnerDenom=x=>JSON.stringify([x.partner_id,x.currency,x.minor_unit_exponent]);
  const issue=(sale_id,entry_id,type,reason)=>{
    const value={entry_id,type,reason};
    if(!sales.has(sale_id)){unlinked.push({sale_id,...value});return;}
    if(!conflictSales.has(sale_id))conflictSales.set(sale_id,[]);conflictSales.get(sale_id).push(value);
  };
  for(const [type,ledger] of [["accrual",a],["payout",p]])for(const c of ledger.conflicts){
    for(const sale_id of new Set(c.records.map(r=>r.sale_id)))issue(sale_id,c.entry_id,type,c.reason);
    if(type==="payout")for(const row of c.records)if(row.sale_id===null)unresolvedUnallocatedPayouts.add(partnerDenom(row));
  }
  const validAccruals=[],validPayouts=[],unallocatedPayouts=[];
  for(const [type,records] of [["accrual",a.latest],["payout",p.latest]])for(const x of records){
    if(type==="payout"&&x.sale_id===null){
      unallocatedPayouts.push({entry_id:x.entry_id,partner_id:x.partner_id,...denomOf(x),state:x.state,amount_minor_units:x.amount_minor_units,source_ids:x.source_ids});
      continue;
    }
    const s=sales.get(x.sale_id);
    if(!s){issue(x.sale_id,x.entry_id,type,"sale_not_supplied");continue;}
    if(s.partner_id!==x.partner_id||!sameDenom(s,x)){issue(x.sale_id,x.entry_id,type,"partner_or_denomination_mismatch");continue;}
    if(instant(x.occurred_at,type+"."+x.entry_id+".occurred_at")<s.occurred){issue(x.sale_id,x.entry_id,type,"ledger_entry_precedes_sale");continue;}
    (type==="accrual"?validAccruals:validPayouts).push(x);
  }
  const rows=input.sales.map(s=>{
    const row=sales.get(s.sale_id);
    const t=terms.filter(t=>t.partner_id===s.partner_id&&sameDenom(t,s)&&t.basis_kind===s.basis_kind&&
      t.from<=row.occurred&&(t.until===null||row.occurred<t.until));
    let expected=null,terms_status;
    if(s.state!=="confirmed_sale"&&s.state!=="confirmed_adjusted_basis")terms_status="sale_basis_not_confirmed";
    else if(s.qualifying_basis===null)terms_status="qualifying_basis_missing";
    else if(t.length!==1)terms_status=t.length?"overlapping_applicable_terms":"no_matching_terms";
    else {
      const numerator=BigInt(s.qualifying_basis)*BigInt(t[0].rate_basis_points);
      expected=Number((numerator+(t[0].rounding==="nearest_half_up"?5000n:0n))/10000n);
      terms_status="supplied_terms_calculated";
    }
    const errors=conflictSales.get(s.sale_id)??[];
    const ar=validAccruals.filter(x=>x.sale_id===s.sale_id),pr=validPayouts.filter(x=>x.sale_id===s.sale_id);
    const postedAccrual=sum(ar.filter(x=>x.state==="posted"),x=>x.amount_minor_units);
    const postedPayout=sum(pr.filter(x=>x.state==="posted"),x=>x.amount_minor_units);
    const accrualComplete=input.complete_accruals&&!errors.some(e=>e.type==="accrual")&&!ar.some(x=>x.state==="unknown"||x.state==="pending");
    const payoutComplete=input.complete_payouts&&!errors.some(e=>e.type==="payout")&&!pr.some(x=>x.state==="unknown"||x.state==="pending")&&
      !unresolvedUnallocatedPayouts.has(partnerDenom(s))&&
      !unallocatedPayouts.some(x=>x.partner_id===s.partner_id&&sameDenom(x,s)&&x.state!=="failed");
    const accrualGap=expected===null||!accrualComplete?null:postedAccrual-expected;
    const payoutGap=!accrualComplete||!payoutComplete?null:postedAccrual-postedPayout;
    return {sale_id:s.sale_id,partner_id:s.partner_id,...denomOf(s),sale_source_id:s.source_id,attribution_source_id:s.attribution_source_id,
      terms_status,applicable_terms_ids:t.map(x=>x.terms_id).sort(cmp),expected_commission_minor_units:expected,
      observed_posted_accrual_minor_units:postedAccrual,observed_linked_posted_payout_minor_units:postedPayout,
      accrual_evidence_complete:accrualComplete,linked_payout_evidence_complete:payoutComplete,
      posted_accrual_minus_expected_minor_units:accrualGap,posted_accrual_minus_linked_payout_minor_units:payoutGap,
      accrual_state:accrualGap===null?"unresolved":accrualGap===0?"supplied_accrual_matches_terms":"supplied_accrual_difference",
      payout_state:payoutGap===null?"unresolved":payoutGap===0?"supplied_payout_matches_accrual":"supplied_payout_difference",
      posted_accrual_ids:ar.filter(x=>x.state==="posted").map(x=>x.entry_id).sort(cmp),
      linked_posted_payout_ids:pr.filter(x=>x.state==="posted").map(x=>x.entry_id).sort(cmp),conflicts:errors};
  });
  return {school_id:input.school_id,as_of:input.as_of,rows,unallocated_payouts:unallocatedPayouts,unlinked_ledger_issues:unlinked,
    status:"review_only",interpretation:"Commission uses only supplied effective terms, qualifying basis and rounding, without FX or inferred eligibility. Unallocated payouts remain separate; no payout, transfer or contract decision occurred."};
}
const handlers={getcourse_unpaid_order_review:unpaidReview,getcourse_checkout_diagnostics:checkoutDiagnostics,
  getcourse_duplicate_order_review:duplicateReview,getcourse_installment_schedule_review:installmentReview,
  getcourse_partner_commission_review:partnerReview};
export const executeGetcourseCommerceReview=(name,args)=>executeSupplied(GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS,handlers,name,args);
export const registerGetcourseCommerceReviewPort=(s,deps)=>registerSupplied(GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS,executeGetcourseCommerceReview,s,deps);
