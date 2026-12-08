// F252: supplied consumer warranty/complaint evidence; existing local retail_return_credit_review owns refund reconciliation.
// No provider action, contact, legal determination or new runtime.
import {id,str,stamp,en,bool,nullable,list,shape,READ_ONLY,scope,observed,instant,fail,artifact,executeSupplied,registerSupplied} from "./core_getcourse_supplied_data.mjs";
const caseScope={account_ref:id,order_ref:id,item_ref:id,case_ref:id};
const evidence={...caseScope,source_id:id,observed_at:stamp};
const purchase=shape({...evidence,purchased_at:stamp});
const issue=shape({...evidence,occurred_at:stamp,detail:str(1500)});
const terms=shape({...evidence,starts_at:stamp,ends_at:stamp,terms_summary:str(1500)});
const event=shape({...evidence,event_ref:id,occurred_at:stamp,state:en("received","under_review","accepted","declined","resolved","unknown"),detail:str(1000)});
const schema=shape({...caseScope,as_of:stamp,locale:en("ru","en"),purchase:nullable(purchase),issue,terms:nullable(terms),seller_observations:list(event,100),observations_complete:bool,requested_remedy:str(1000)});
export const PERSONAL_WARRANTY_DESCRIPTORS=[{name:"personal_warranty_case_review",title:"Review warranty and complaint evidence",description:"Organize supplied order, issue, stated seller warranty window and dated case observations; surface conflicts and missing evidence and prepare an editable complaint draft. No legal coverage decision, filing, payment or provider lookup.",inputSchema:schema,annotations:READ_ONLY}];
export const PERSONAL_WARRANTY_REQUIREMENTS={personal_warranty_case_review:["F252"]};
export const PERSONAL_WARRANTY_SKILL={id:"luch-personal-assistant",tools:["personal_warranty_case_review"],requirements:["F252"]};
export const PERSONAL_WARRANTY_INTENT_HINTS=["гарантия","гарантийный случай","претензия продавцу","warranty claim","seller complaint"];
function buildConsumerWarrantyCase(input) {
  const keys=["account_ref","order_ref","item_ref","case_ref"];
  const asOf=instant(input.as_of,"as_of");
  const check=(r,p)=>{scope(r,input,keys,p);return observed(r.observed_at,asOf,p+".observed_at");};
  const reported=check(input.issue,"issue");
  const happened=observed(input.issue.occurred_at,asOf,"issue.occurred_at");
  if(happened>reported)fail("issue_after_observation","issue");
  if(input.purchase){
    check(input.purchase,"purchase");
    const purchased=observed(input.purchase.purchased_at,asOf,"purchase.purchased_at");
    if(purchased>Date.parse(input.purchase.observed_at))fail("purchase_after_observation","purchase");
    if(purchased>happened)fail("issue_before_purchase","issue");
  }
  let termsStatus="seller_terms_not_supplied";
  if(input.terms){
    check(input.terms,"terms");
    const start=instant(input.terms.starts_at,"terms.starts_at"),end=instant(input.terms.ends_at,"terms.ends_at");
    if(end<start)fail("invalid_stated_terms_window","terms");
    termsStatus=happened<start?"issue_before_stated_window":happened>end?"issue_after_stated_window":"issue_within_stated_window";
  }
  const groups=new Map();
  for(const row of input.seller_observations){
    check(row,"seller_observations");
    const t=observed(row.occurred_at,asOf,"seller_observations.occurred_at");
    if(t>Date.parse(row.observed_at))fail("event_after_observation","seller_observations");
    if(input.purchase && t<Date.parse(input.purchase.purchased_at))fail("event_before_purchase","seller_observations");
    if(t<happened)fail("event_before_issue","seller_observations");
    if(!groups.has(row.event_ref))groups.set(row.event_ref,[]);
    groups.get(row.event_ref).push(row);
  }
  const events=[],conflicts=[];
  for(const [ref,rows] of groups){
    const variants=new Set(rows.map(r=>JSON.stringify([r.state,r.occurred_at,r.detail])));
    const sources=[...new Set(rows.map(r=>r.source_id))].sort();
    if(variants.size>1){conflicts.push({event_ref:ref,source_ids:sources,reason:"incompatible_event_observations"});continue;}
    const r=rows[0];events.push({event_ref:ref,state:r.state,occurred_at:r.occurred_at,detail:r.detail,source_ids:sources});
  }
  events.sort((a,b)=>a.occurred_at.localeCompare(b.occurred_at)||a.event_ref.localeCompare(b.event_ref));
  conflicts.sort((a,b)=>a.event_ref.localeCompare(b.event_ref));
  const latest=events.length?events.filter(e=>e.occurred_at===events[events.length-1].occurred_at):[];
  const stateSet=new Set(latest.map(e=>e.state));
  const status=conflicts.length||stateSet.size>1?"conflicting_seller_evidence":!latest.length?"seller_case_state_not_supplied":latest[0].state;
  const gaps=[];
  if(!input.purchase)gaps.push("purchase_evidence_not_supplied");
  if(!input.terms)gaps.push("stated_warranty_terms_not_supplied");
  if(!input.seller_observations.length)gaps.push("seller_case_evidence_not_supplied");
  if(!input.observations_complete)gaps.push("seller_case_history_incomplete");
  if(status==="conflicting_seller_evidence")gaps.push("reconcile_conflicting_seller_evidence");
  if(status==="unknown")gaps.push("seller_case_state_unknown");
  const facts={...Object.fromEntries(keys.map(k=>[k,input[k]])),as_of:input.as_of,purchase:input.purchase,
    issue:input.issue,stated_terms:input.terms,stated_window_comparison:termsStatus,
    seller_case_state:status,seller_history_complete:input.observations_complete,
    seller_events:events,conflicting_events:conflicts,evidence_gaps:gaps,requested_remedy:input.requested_remedy};
  const ru=input.locale==="ru";
  const draft={
    title:ru?"Черновик обращения продавцу":"Draft to the seller",
    text:ru?`Заказ ${input.order_ref}, товар ${input.item_ref}. ${input.issue.occurred_at}: ${input.issue.detail}. Прошу рассмотреть обращение ${input.case_ref}. Мой запрос: ${input.requested_remedy}.`:
      `Order ${input.order_ref}, item ${input.item_ref}. ${input.issue.occurred_at}: ${input.issue.detail}. Please review case ${input.case_ref}. My requested remedy: ${input.requested_remedy}.`,
    source_ids:[input.issue.source_id,...(input.purchase?[input.purchase.source_id]:[]),...(input.terms?[input.terms.source_id]:[])],
    delivery_status:"draft_only_not_sent"};
  return {...facts,draft,interpretation:"Comparison with caller-supplied seller terms is not a legal entitlement or coverage decision. Seller case status is supplied evidence only; it does not establish a payment, repair or refund. No provider lookup, filing, contact or mutation.",
    artifact:artifact("consumer-case-evidence.json","application/json",{facts,draft})};
}

export function executePersonalWarranty(name,args){return executeSupplied(PERSONAL_WARRANTY_DESCRIPTORS,{personal_warranty_case_review:buildConsumerWarrantyCase},name,args);}
export function registerPersonalWarrantyPort(s,deps){return registerSupplied(PERSONAL_WARRANTY_DESCRIPTORS,executePersonalWarranty,s,deps);}
