// F242/F253 ordinary supplied-data cashflow, budget, subscription schedule and
// comparable tariff arithmetic. No financial trade, provider contact or switch.
import {str,pattern,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,fail,instant,observed,
  scope,unique,canonicalText,artifact,executeSupplied,registerSupplied,cmp} from "./core_getcourse_supplied_data.mjs";
import {amount,opaque,denom,denomOf,sameDenom,quoteEvidence,maxAge,quoteFresh,exactAmount,sumAmounts,optionalTime} from "./core_personal_quote.mjs";
const account={account_ref:id},seen={source_id:id,observed_at:stamp};
const transaction=shape({...account,...denom,...seen,entry_ref:id,occurred_at:stamp,direction:en("in","out"),amount_minor_units:amount,
  state:en("posted","pending","unknown"),classification:en("external","internal_transfer","unknown"),category_ref:nullable(id),transfer_ref:nullable(id)});
const budget=shape({...denom,category_ref:id,limit_minor_units:amount,source_id:id});
const scheduledCharge=shape({...account,...denom,...seen,subscription_ref:id,occurrence_ref:id,due_at:stamp,amount_minor_units:nullable(amount),state:en("scheduled","cancelled","unknown")});
const budgetSchema=shape({...account,as_of:stamp,period_start:stamp,period_end:stamp,observed_period_coverage_complete:bool,
  transactions:list(transaction,1000),budgets:list(budget,100),subscription_charges:list(scheduledCharge,500)});
const tariffScope={...account,request_ref:id,service_ref:opaque},tariffKeys=Object.keys(tariffScope);
const month=pattern(7,"^\\d{4}-\\d{2}$"),monthCost=shape({month,recurring_all_in_minor_units:nullable(amount)});
const tariffQuote=shape({...tariffScope,...denom,...quoteEvidence,provider_ref:opaque,plan_ref:opaque,revision_ref:opaque,
  availability:en("available","unavailable","unknown"),requirements_coverage:en("complete","partial","unknown"),covered_requirement_refs:list(id,100),
  monthly_costs:list(monthCost,36),one_time_total_minor_units:nullable(amount),condition_summary:nullable(str(500))});
const compareSchema=shape({...tariffScope,as_of:stamp,max_quote_age_minutes:maxAge,start_month:month,horizon_months:integer(1,36),
  required_requirement_refs:list(id,100),current_plan:tariffQuote,alternatives:list(tariffQuote,100)});
const changeAction=en("negotiate_lower_rate","switch_plan","cancel_subscription");
const tariffCurrent=shape({...tariffScope,...denom,...seen,provider_ref:opaque,plan_ref:opaque,revision_ref:opaque,
  state:en("active","cancelled","unknown"),current_monthly_minor_units:nullable(amount),payment_state:en("current","pending","unknown")});
const tariffIntent=shape({...tariffScope,...seen,action:changeAction,state:en("confirmed","withdrawn","unknown"),provider_ref:opaque,plan_ref:opaque,expected_revision_ref:opaque,
  target_provider_ref:nullable(opaque),target_plan_ref:nullable(opaque),target_quote_source_id:nullable(id),desired_monthly_minor_units:nullable(amount)});
const tariffTerms=shape({...tariffScope,...denom,...quoteEvidence,action:changeAction,provider_ref:opaque,plan_ref:opaque,expected_revision_ref:opaque,
  target_provider_ref:nullable(opaque),target_plan_ref:nullable(opaque),target_quote_source_id:nullable(id),
  disposition:en("allowed_in_supplied_terms","manual_review","not_supported","unknown"),one_time_change_fee_minor_units:nullable(amount),
  effective_at:nullable(stamp),condition_summary:nullable(str(500))});
const actionSchema=shape({...tariffScope,as_of:stamp,max_evidence_age_minutes:maxAge,language:en("ru","en"),current:tariffCurrent,intent:tariffIntent,terms:nullable(tariffTerms)});
export const FINANCIAL_BUDGET_DESCRIPTORS=[
  {name:"financial_cashflow_budget_review",title:"Review cashflow, budgets and subscription charges",description:"Group exact supplied posted external transactions by currency and category, distinguish paired internal transfers, unknown coverage, pending and planned subscription charges; no financial trade.",inputSchema:budgetSchema,annotations:READ_ONLY},
  {name:"financial_tariff_savings_compare",title:"Compare full-horizon service tariff costs",description:"Compare explicit same-service requirement coverage, monthly all-in amounts and one-time costs over an exact calendar horizon; same currency savings only. No provider search or switch.",inputSchema:compareSchema,annotations:READ_ONLY},
  {name:"financial_tariff_change_draft",title:"Draft a requested tariff negotiation, switch or cancellation",description:"Review exact supplied current plan and revision, selected target source, terms and payment state; editable request draft only, no contact, negotiation or account mutation.",inputSchema:actionSchema,annotations:READ_ONLY}
];
export const FINANCIAL_BUDGET_NAMES=FINANCIAL_BUDGET_DESCRIPTORS.map(d=>d.name);
export const FINANCIAL_BUDGET_REQUIREMENTS={financial_cashflow_budget_review:["F242"],financial_tariff_savings_compare:["F253"],financial_tariff_change_draft:["F253"]};
export const FINANCIAL_BUDGET_INTENT_HINTS=["анализ расходов","денежный поток","расходы по категориям","расходы на подписки","сравни тарифы","выгодный тариф","снизить счёт",
  "сменить тариф","отменить платную подписку","cashflow review","subscription expenses","tariff comparison","switch plan","cancel paid subscription"];
const keyDenom=x=>x.currency+":"+x.minor_unit_exponent,keyCategory=x=>canonicalText([keyDenom(x),x.category_ref]);
const keyPlan=x=>canonicalText([x.provider_ref,x.plan_ref,x.revision_ref]);
function read(x,input,keys,asOf,p){scope(x,input,keys,p);return observed(x.observed_at,asOf,p+".observed_at");}
function cashflow(input){
  const asOf=instant(input.as_of,"as_of"),start=instant(input.period_start,"period_start"),end=instant(input.period_end,"period_end");if(end<=start)fail("invalid_period","period_end");
  unique(input.budgets,keyCategory,"budgets");unique(input.subscription_charges,x=>x.occurrence_ref,"subscription_charges");
  const groups=new Map(),conflicts=[],outside=[],dedup=[],conflictDenominations=new Map();
  for(const x of input.transactions){const at=read(x,input,["account_ref"],asOf,"transactions"),when=instant(x.occurred_at,"transactions.occurred_at");if(when>at)fail("transaction_after_observation","transactions");
    if((x.classification==="internal_transfer")!==(x.transfer_ref!==null))fail("transfer_classification_mismatch","transactions");
    if(!groups.has(x.entry_ref))groups.set(x.entry_ref,[]);groups.get(x.entry_ref).push(x);}
  for(const [entry_ref,rs] of groups){const identities=new Set(rs.map(x=>canonicalText([x.currency,x.minor_unit_exponent,x.occurred_at,x.direction,x.amount_minor_units,x.classification,x.category_ref,x.transfer_ref])));
    const time=Math.max(...rs.map(x=>Date.parse(x.observed_at))),newest=rs.filter(x=>Date.parse(x.observed_at)===time),states=new Set(newest.map(x=>x.state));
    const regression=rs.some(x=>x.state==="posted")&&!states.has("posted");
    if(identities.size!==1||states.size!==1||regression){
      conflicts.push({entry_ref,source_ids:[...new Set(rs.map(x=>x.source_id))].sort(cmp),
        reason:identities.size!==1||states.size!==1?"entry_identity_or_latest_state_conflict":"posted_state_regression_requires_review"});
      for(const row of rs)if(Date.parse(row.occurred_at)>=start&&Date.parse(row.occurred_at)<end)
        conflictDenominations.set(keyDenom(row),denomOf(row));
      continue;
    }
    const x=newest[0],when=Date.parse(x.occurred_at);if(when<start||when>=end){outside.push(entry_ref);continue;}dedup.push(x);}
  const transfers=new Map(),external=[],pending=[],unclassified=[],unknownPostingDenominations=new Set();
  for(const x of dedup){if(x.state!=="posted"){
    pending.push(x);
    if(x.state==="unknown")unknownPostingDenominations.add(keyDenom(x));
    continue;
  }if(x.classification==="external")external.push(x);
    else if(x.classification==="unknown")unclassified.push(x);else{if(!transfers.has(x.transfer_ref))transfers.set(x.transfer_ref,[]);transfers.get(x.transfer_ref).push(x);}}
  const paired=[],unresolvedTransfers=[],unresolvedDenominations=new Set();
  for(const [transfer_ref,rows] of transfers){const ok=rows.length===2&&rows[0].direction!==rows[1].direction&&sameDenom(rows[0],rows[1])&&rows[0].amount_minor_units===rows[1].amount_minor_units;
    (ok?paired:unresolvedTransfers).push({transfer_ref,entry_refs:rows.map(x=>x.entry_ref),source_ids:rows.map(x=>x.source_id)});
    if(!ok)for(const row of rows)unresolvedDenominations.add(keyDenom(row));
  }
  const scheduled=[],unknownSchedule=[];for(const x of input.subscription_charges){read(x,input,["account_ref"],asOf,"subscription_charges");const due=instant(x.due_at,"subscription_charges.due_at");
    if(due<Math.max(start,asOf)||due>=end||x.state==="cancelled")continue;
    if(x.state==="scheduled"&&x.amount_minor_units!==null)scheduled.push(x);else unknownSchedule.push(x);}
  const denominations=new Map(conflictDenominations);for(const x of [...dedup,...input.budgets,...scheduled,...unknownSchedule])denominations.set(keyDenom(x),denomOf(x));
  const groupOut=[];for(const [key,d] of denominations){const rows=external.filter(x=>keyDenom(x)===key),inside=rows.filter(x=>x.direction==="in"),out=rows.filter(x=>x.direction==="out");
    const inAmount=inside.reduce((n,x)=>n+x.amount_minor_units,0),outAmount=out.reduce((n,x)=>n+x.amount_minor_units,0);
    const complete=asOf>=start&&input.observed_period_coverage_complete&&!conflictDenominations.has(key)&&
      !unknownPostingDenominations.has(key)&&!unresolvedDenominations.has(key)&&!unclassified.some(x=>keyDenom(x)===key);
    const categories=new Map();for(const x of out){const k=x.category_ref;categories.set(k,(categories.get(k)||0)+x.amount_minor_units);}
    const budgetRows=input.budgets.filter(x=>keyDenom(x)===key).map(x=>{const used=categories.get(x.category_ref)||0;return {category_ref:x.category_ref,limit_minor_units:x.limit_minor_units,observed_spend_minor_units:used,
      remaining_minor_units:complete&&!categories.has(null)?x.limit_minor_units-used:null,source_id:x.source_id};});
    groupOut.push({...d,coverage_complete_for_observed_external_cashflow:complete,observed_external_in_minor_units:inAmount,observed_external_out_minor_units:outAmount,observed_external_net_minor_units:inAmount-outAmount,
      observed_expense_categories:[...categories].map(([category_ref,observed_minor_units])=>({category_ref,observed_minor_units})),budgets:budgetRows,
      known_future_subscription_charges_minor_units:scheduled.filter(x=>keyDenom(x)===key).reduce((n,x)=>n+x.amount_minor_units,0),future_subscription_amount_unknown:unknownSchedule.some(x=>keyDenom(x)===key)});}
  return {account_ref:input.account_ref,period_start:input.period_start,period_end:input.period_end,observed_through:asOf<start?null:new Date(Math.min(asOf,end)).toISOString().replace(".000Z","Z"),
    groups:groupOut.sort((a,b)=>cmp(keyDenom(a),keyDenom(b))),paired_internal_transfers:paired,unresolved_internal_transfers:unresolvedTransfers,
    conflicting_entries:conflicts,outside_period_entry_refs:outside,pending_or_unknown_entry_refs:pending.map(x=>x.entry_ref),unclassified_posted_entry_refs:unclassified.map(x=>x.entry_ref),
    future_subscription_occurrence_refs:scheduled.map(x=>x.occurrence_ref),unknown_subscription_occurrence_refs:unknownSchedule.map(x=>x.occurrence_ref),financial_action_performed:false,
    interpretation:"Actual posted external cashflow and explicit future subscription schedule stay separate. No inferred category, conversion, investment or tax advice."};
}
function monthIndex(value,p){const year=Number(value.slice(0,4)),m=Number(value.slice(5,7));if(year<1||m<1||m>12)fail("invalid_month",p);return year*12+m-1;}
function monthText(i){return String(Math.floor(i/12)).padStart(4,"0")+"-"+String(i%12+1).padStart(2,"0");}
function tariffCompare(input){
  const asOf=instant(input.as_of,"as_of"),start=monthIndex(input.start_month,"start_month"),months=Array.from({length:input.horizon_months},(_,i)=>monthText(start+i));
  if(start+input.horizon_months-1>=10000*12)fail("horizon_out_of_range","horizon_months");unique(input.required_requirement_refs,x=>x,"required_requirement_refs");
  unique([input.current_plan,...input.alternatives],keyPlan,"plans");
  function study(q){scope(q,input,tariffKeys,"plans");const freshness=quoteFresh(q,asOf,input.max_quote_age_minutes,"plans");unique(q.covered_requirement_refs,x=>x,"covered_requirement_refs");
    unique(q.monthly_costs,x=>x.month,"monthly_costs");for(const r of q.monthly_costs)monthIndex(r.month,"monthly_costs.month");
    const map=new Map(q.monthly_costs.map(x=>[x.month,x.recurring_all_in_minor_units])),schedule=months.map(month=>({month,amount_minor_units:map.get(month)??null}));
    const missing=input.required_requirement_refs.filter(x=>!q.covered_requirement_refs.includes(x)),recurring=sumAmounts(schedule,x=>x.amount_minor_units,"recurring_total");
    const total=recurring===null||q.one_time_total_minor_units===null?null:exactAmount(BigInt(recurring)+BigInt(q.one_time_total_minor_units),"horizon_total");
    let status;if(freshness!=="within_supplied_freshness_window")status=freshness;else if(q.availability!=="available")status="availability_not_confirmed";
    else if(q.requirements_coverage!=="complete"||missing.length)status="service_requirements_not_evidenced";else if(total===null)status="full_horizon_cost_unknown";else status="comparable_supplied_plan";
    return {provider_ref:q.provider_ref,plan_ref:q.plan_ref,revision_ref:q.revision_ref,source_id:q.source_id,...denomOf(q),status,freshness,schedule,missing_requirement_refs:missing,
      recurring_total_minor_units:recurring,one_time_total_minor_units:q.one_time_total_minor_units,horizon_total_minor_units:total,condition_summary:q.condition_summary};}
  const current=study(input.current_plan),alternatives=input.alternatives.map(q=>{const r=study(q),comparable=current.status==="comparable_supplied_plan"&&r.status==="comparable_supplied_plan"&&sameDenom(r,current);
    let diffs=[],savings=null,breakEven=null;if(comparable){let cumulative=current.one_time_total_minor_units-r.one_time_total_minor_units;
      for(let i=0;i<months.length;i++){cumulative+=current.schedule[i].amount_minor_units-r.schedule[i].amount_minor_units;diffs.push({month:months[i],cumulative_savings_minor_units:cumulative});}
      savings=current.horizon_total_minor_units-r.horizon_total_minor_units;
      const idx=diffs.findIndex((x,i)=>diffs.slice(i).every(y=>y.cumulative_savings_minor_units>=0));breakEven=idx<0?null:diffs[idx].month;}
    return {...r,comparable_to_current:comparable,horizon_savings_minor_units:savings,sustained_break_even_month:breakEven,cumulative_savings:diffs};});
  const ranking=alternatives.filter(x=>x.comparable_to_current).sort((a,b)=>b.horizon_savings_minor_units-a.horizon_savings_minor_units||cmp(keyPlan(a),keyPlan(b)))
    .map(x=>({provider_ref:x.provider_ref,plan_ref:x.plan_ref,revision_ref:x.revision_ref,horizon_savings_minor_units:x.horizon_savings_minor_units}));
  return {account_ref:input.account_ref,request_ref:input.request_ref,service_ref:input.service_ref,months,current_plan:current,alternatives,savings_ranking:ranking,provider_search_performed:false,
    interpretation:"Only exact supplied same-service requirements, monthly all-in costs and one-time costs; promotional months are not extended by assumption, different currencies not compared. No provider recommendation or switch performed."};
}
function tariffDraft(input){
  const asOf=instant(input.as_of,"as_of"),c=input.current,r=input.intent,t=input.terms,sw=r.action==="switch_plan",cancel=r.action==="cancel_subscription";
  read(c,input,tariffKeys,asOf,"current");read(r,input,tariffKeys,asOf,"intent");
  if(sw?(r.target_provider_ref===null||r.target_plan_ref===null||r.target_quote_source_id===null):(r.target_provider_ref!==null||r.target_plan_ref!==null||r.target_quote_source_id!==null))fail("target_selection_mismatch","intent");
  let termsMatch=false;if(t){scope(t,input,tariffKeys,"terms");const f=quoteFresh(t,asOf,input.max_evidence_age_minutes,"terms");optionalTime(t.effective_at,"terms.effective_at");
    termsMatch=f==="within_supplied_freshness_window"&&sameDenom(t,c)&&["action","provider_ref","plan_ref","expected_revision_ref","target_provider_ref","target_plan_ref","target_quote_source_id"].every(k=>t[k]===r[k]);}
  let status;
  if(r.state!=="confirmed")status="intent_not_confirmed";else if(c.provider_ref!==r.provider_ref||c.plan_ref!==r.plan_ref||c.revision_ref!==r.expected_revision_ref||asOf-Date.parse(c.observed_at)>input.max_evidence_age_minutes*60_000)status="current_plan_scope_revision_or_freshness_differs";
  else if(cancel&&c.state==="cancelled")status="already_cancelled_in_supplied_record";else if(!cancel&&c.state!=="active")status="current_plan_state_not_confirmed";
  else if(sw&&c.payment_state!=="current")status="current_payment_state_requires_reconciliation";
  else if(sw&&(!termsMatch||t.disposition!=="allowed_in_supplied_terms"))status="selected_switch_terms_require_review";
  else if(r.action==="negotiate_lower_rate"||cancel&&!termsMatch)status="terms_inquiry_draft_candidate";
  else if(t.disposition!=="allowed_in_supplied_terms")status="terms_inquiry_draft_candidate";else status="draft_candidate";
  const inquiry=status==="terms_inquiry_draft_candidate",ready=inquiry||status==="draft_candidate",ru=input.language==="ru";
  const cancellation=ru
    ?inquiry?"сообщить условия отмены подписки, возможные сборы и дату окончания доступа":"отменить подписку и подтвердить дату окончания доступа и условия"
    :inquiry?"provide the subscription cancellation terms, any fees, and the date access would end":"review cancellation and confirm the access end date and terms";
  const msg=!ready?null:ru?`Прошу ${cancel?cancellation:sw?"проверить возможность перехода на выбранный тариф и подтвердить итоговые условия":"проверить более выгодные условия для текущего тарифа"}. Текущий тариф: ${c.plan_ref}. ${r.desired_monthly_minor_units===null?"":"Целевая ежемесячная сумма (в минимальных денежных единицах): "+r.desired_monthly_minor_units+" "+c.currency+"."}`:
    `Please ${cancel?cancellation:sw?"review the selected plan switch and confirm its full terms":"review a lower rate for the current plan"}. Current plan: ${c.plan_ref}. ${r.desired_monthly_minor_units===null?"":"Desired monthly amount in minor units: "+r.desired_monthly_minor_units+" "+c.currency+"."}`;
  const draft=ready?{account_ref:input.account_ref,request_ref:input.request_ref,service_ref:input.service_ref,requested_action:r.action,provider_ref:c.provider_ref,plan_ref:c.plan_ref,expected_revision_ref:c.revision_ref,
    target_provider_ref:r.target_provider_ref,target_plan_ref:r.target_plan_ref,target_quote_source_id:r.target_quote_source_id,desired_monthly_minor_units:r.desired_monthly_minor_units,
    current_source_id:c.source_id,intent_source_id:r.source_id,terms_source_id:termsMatch?t.source_id:null,terms_current_in_supplied_record:termsMatch,
    supplied_change_fee_minor_units:termsMatch?t.one_time_change_fee_minor_units:null,supplied_effective_at:termsMatch?t.effective_at:null,payment_state:c.payment_state,
    draft_kind:inquiry?"terms_inquiry":"change_request",message:msg,provider_action_status:"not_configured"}:null;
  return {account_ref:input.account_ref,request_ref:input.request_ref,status,action:r.action,terms_current_in_supplied_record:termsMatch,payment_state:c.payment_state,
    artifact:draft?artifact("tariff-request-draft.json","application/json; charset=utf-8",draft):null,contact_performed:false,plan_changed:false,
    interpretation:"An editable requested provider review only; cancellation inquiry is separate from pending payment. No negotiation, cancellation, switch or payment performed."};
}
const handlers={financial_cashflow_budget_review:cashflow,financial_tariff_savings_compare:tariffCompare,financial_tariff_change_draft:tariffDraft};
export const executeFinancialBudget=(name,args)=>executeSupplied(FINANCIAL_BUDGET_DESCRIPTORS,handlers,name,args);
export const registerFinancialBudgetPort=(s,deps)=>registerSupplied(FINANCIAL_BUDGET_DESCRIPTORS,executeFinancialBudget,s,deps);
