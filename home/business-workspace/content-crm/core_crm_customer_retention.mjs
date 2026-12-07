/**
 * LUCH E5 / F346–348 — supplied-record retention signals, repeat/upsell
 * eligibility and fixed-window historical cohort/LTV calculations.
 * No provider/network/model I/O, customer contact, CRM write, purchase,
 * inferred probability, causal attribution or future LTV.
 */
import {createHash} from "node:crypto";

/** @typedef {{source_id:string,domain:"usage"|"support"|"renewals"|"purchases"|"money"|"costs",from:string,through:string,complete:boolean}} Coverage */
/** @typedef {{customer_id:string,cohort_on?:string|null,cohort_source_id?:string|null,coverage?:Coverage[],offer_eligibility?:object|null}} Customer */
/** @typedef {{source_id:string,customer_id:string,occurred_on?:string|null,kind:string,units?:number}} UsageRecord */
/** @typedef {{source_id:string,customer_id:string,purchase_id:string,paid_on?:string|null,observed_on?:string|null,state?:string|null,payment_source_id?:string|null,product_ids?:string[]}} PurchaseRecord */
/** @typedef {{source_id:string,customer_id:string,purchase_id?:string|null,occurred_on?:string|null,kind:"payment"|"refund"|"direct_cost",amount?:string|number|null,currency?:string|null,verification?:"caller_confirmed"|"unverified"}} MoneyEvent */

const SCHEMA="luch.crm.customer-retention.v1", DAY=86400000, UNIT=1000000n, SCALE=6, FRAME_BYTES=512*1024;
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const object=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
const digest=v=>createHash("sha256").update(v).digest("hex");
const cmp=(a,b)=>a<b?-1:a>b?1:0;
const uniq=xs=>[...new Set(xs)];
const str=(max=160)=>({type:"string",minLength:1,maxLength:max});
const pattern=(max,p)=>({...str(max),pattern:p});
const en=(...values)=>({type:"string",enum:values});
const integer=(min,max)=>({type:"integer",minimum:min,maximum:max});
const array=(items,max,min=0)=>({type:"array",items,minItems:min,maxItems:max});
const shape=(properties,required=Object.keys(properties))=>({type:"object",properties,required,additionalProperties:false});
const nullable=s=>({anyOf:[s,{type:"null"}]});
const bool={type:"boolean"};
const date=pattern(10,"^\\d{4}-\\d{2}-\\d{2}$"),currency=pattern(3,"^[A-Za-z]{3}$");
const moneyInput={anyOf:[pattern(25,"^(?:0|[1-9][0-9]{0,17})(?:\\.[0-9]{1,6})?$"),{type:"number",minimum:0,maximum:Number.MAX_SAFE_INTEGER}]};
const domain=en("usage","support","renewals","purchases","money","costs");
const validity=shape({from:date,through:nullable(date)});
const coverageSchema=shape({source_id:str(),domain,from:date,through:date,complete:bool});
const customerSchema=shape({customer_id:str(),cohort_on:nullable(date),cohort_source_id:nullable(str()),
  coverage:array(coverageSchema,100),offer_eligibility:nullable(shape({source_id:str(),status:en("allowed","blocked","unknown"),observed_on:nullable(date)},["source_id","status"]))},["customer_id"]);
const usageSchema=shape({source_id:str(),customer_id:str(),occurred_on:nullable(date),kind:str(240),units:integer(0,1000000000)},["source_id","customer_id","kind"]);
const supportSchema=shape({source_id:str(),customer_id:str(),case_id:str(),opened_on:nullable(date),observed_on:nullable(date),
  state:nullable(en("open","resolved","cancelled","unknown")),resolved_on:nullable(date)},["source_id","customer_id","case_id"]);
const renewalSchema=shape({source_id:str(),customer_id:str(),renewal_id:str(),subscription_id:nullable(str()),product_id:nullable(str()),
  due_on:nullable(date),observed_on:nullable(date),state:nullable(en("pending","renewed","failed","cancelled","unknown")),
  renewed_on:nullable(date),renewal_source_id:nullable(str())},["source_id","customer_id","renewal_id"]);
const purchaseSchema=shape({source_id:str(),customer_id:str(),purchase_id:str(),paid_on:nullable(date),observed_on:nullable(date),
  state:nullable(en("paid","partially_refunded","fully_refunded","partial_payment","cancelled","unknown")),
  payment_source_id:nullable(str()),product_ids:array(str(),200)},["source_id","customer_id","purchase_id"]);
const moneySchema=shape({source_id:str(),customer_id:str(),purchase_id:nullable(str()),occurred_on:nullable(date),
  kind:en("payment","refund","direct_cost"),amount:nullable(moneyInput),currency:nullable(currency),
  verification:en("caller_confirmed","unverified")},["source_id","customer_id","kind"]);
const catalogSchema=shape({product_id:str(),name:nullable(str(320)),availability:nullable(shape({source_id:str(),
  state:en("available","unavailable","unknown"),verification:en("caller_verified","unverified"),observed_on:nullable(date),
  validity:nullable(validity)},["source_id","state"]))},["product_id"]);
const qualifyingStates=array(en("paid","partially_refunded"),2,1);
const days=integer(1,36500);
const SIGNALS=["usage_inactivity","support_open_duration","renewal_overdue","renewal_failed","renewal_cancelled","renewal_due_soon"];
const riskRules=shape({
  usage:shape({kinds:array(str(240),100,1),inactivity_days:days}),
  support:shape({lookback_days:days,open_after_days:days}),
  renewals:shape({lookback_days:days,overdue_grace_days:integer(0,36500),due_soon_days:integer(0,36500),flag_failed:bool,flag_cancelled:bool}),
  signal_weights:array(shape({signal:en(...SIGNALS),weight:integer(0,1000000)}),SIGNALS.length)
},[]);
const offerRule=shape({rule_id:str(),kind:en("repeat_purchase","upsell"),target_product_id:str(),
  required_prior_product_ids:array(str(),100),match:en("all","any"),
  min_days_since_last_source_purchase:integer(0,36500),max_days_since_last_source_purchase:integer(0,36500),
  target_policy:en("must_not_have_purchased","allow_existing"),require_customer_eligibility:bool,priority:integer(0,1000000)},
  ["rule_id","kind","target_product_id","target_policy","priority"]);
const offerRules=shape({qualifying_purchase_states:qualifyingStates,catalog_max_age_days:integer(0,36500),
  offer_rules:array(offerRule,120)},[]);
const windowSchema=shape({from:date,through:date});
const populationSchema=shape({source_id:str(),from:date,through:date,complete:bool});
const cohortRules=shape({cohort_window:windowSchema,cohort_grain:en("day","month"),period_days:days,
  period_count:integer(1,60),retention_basis:en("usage","purchases","renewals"),usage_kinds:array(str(240),100,1),
  qualifying_purchase_states:qualifyingStates,repeat_min_purchases:integer(2,20),
  ltv_horizon_days:days,ltv_currencies:array(currency,80,1),cost_basis:en("net_revenue_only","recorded_direct_costs"),
  population_coverage:nullable(populationSchema)},[]);
const riskSchema=shape({as_of:date,customers:array(customerSchema,400),usage:array(usageSchema,1500),
  support:array(supportSchema,1000),renewals:array(renewalSchema,1000),rules:riskRules,export_format:en("json","csv")},
  ["as_of","customers","rules"]);
const offersSchema=shape({as_of:date,customers:array(customerSchema,400),purchases:array(purchaseSchema,1200),
  catalog:array(catalogSchema,500),rules:offerRules,export_format:en("json","csv")},["as_of","customers","rules"]);
const cohortsSchema=shape({as_of:date,customers:array(customerSchema,400),usage:array(usageSchema,1500),
  renewals:array(renewalSchema,1000),purchases:array(purchaseSchema,1200),money_events:array(moneySchema,1500),
  rules:cohortRules,export_format:en("json","csv")},["as_of","customers","rules"]);
const annotations={readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const CRM_CUSTOMER_RETENTION_DESCRIPTORS=[
  {name:"crm_customer_retention_risk",title:"Observed customer retention-risk signals",
    description:"Evaluate supplied dated usage/support/renewal records using explicit thresholds and coverage; possible/unknown signals remain separate. No churn probability or causal inference.",
    inputSchema:riskSchema,annotations},
  {name:"crm_repeat_purchase_suggestions",title:"Eligible repeat-purchase and upsell suggestions",
    description:"Match caller product rules to evidenced prior purchases, observation coverage and current supplied catalog availability. Suggestions only; no contact or purchase.",
    inputSchema:offersSchema,annotations},
  {name:"crm_cohort_retention_ltv",title:"Historical cohort retention, repeat sales and observed LTV",
    description:"Calculate mature fixed-age cohort windows with coverage/censoring, observed repeat purchases and fixed-horizon confirmed net cash events by currency and explicit cost basis. No future LTV or FX.",
    inputSchema:cohortsSchema,annotations}
];
export const CRM_CUSTOMER_RETENTION_NAMES=CRM_CUSTOMER_RETENTION_DESCRIPTORS.map(d=>d.name);
export const CRM_CUSTOMER_RETENTION_REQUIREMENTS={crm_customer_retention_risk:["F346"],crm_repeat_purchase_suggestions:["F347"],crm_cohort_retention_ltv:["F348"]};
export const CRM_CUSTOMER_RETENTION_SKILL={id:"luch-crm-intelligence",tool_prefix:"crm_",requirements:["F346","F347","F348"]};

class RetentionError extends Error{constructor(code,field){super(code);this.code=code;this.field=field;}}
function fail(code,field){throw new RetentionError("crm_retention_"+code,field);}
function checked(s,v,field="$"){
  if(s.anyOf){for(const x of s.anyOf){try{checked(x,v,field);return;}catch(e){if(!(e instanceof RetentionError))throw e;}}fail("invalid_argument",field);}
  if(s.enum&&!s.enum.includes(v))fail("invalid_argument",field);
  switch(s.type){
    case "null":if(v!==null)fail("invalid_argument",field);break;
    case "object":
      if(!object(v))fail("invalid_argument",field);
      for(const k of s.required)if(!own(v,k))fail("missing_argument",field+"."+k);
      if(Object.keys(v).some(k=>!own(s.properties,k)))fail("unknown_argument",field);
      for(const k of Object.keys(s.properties))if(own(v,k))checked(s.properties[k],v[k],field+"."+k);break;
    case "array":
      if(!Array.isArray(v)||v.length<s.minItems||v.length>s.maxItems)fail("invalid_argument",field);
      v.forEach((x,i)=>checked(s.items,x,field+"["+i+"]"));break;
    case "string":
      if(typeof v!=="string"||!v.trim()||v.length>s.maxLength||/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/u.test(v)||
        (s.pattern&&!new RegExp(s.pattern,"u").test(v)))fail("invalid_argument",field);break;
    case "integer":case "number":
      if(typeof v!=="number"||!Number.isFinite(v)||(s.type==="integer"&&!Number.isSafeInteger(v))||v<s.minimum||v>s.maximum)
        fail("invalid_argument",field);break;
    case "boolean":if(typeof v!=="boolean")fail("invalid_argument",field);break;
    default:fail("invalid_schema",field);
  }
}
function canonical(v,depth=0){
  if(depth>32)fail("input_depth","$");
  if(v===null||typeof v==="string"||typeof v==="boolean"||Number.isFinite(v))return v;
  if(Array.isArray(v))return v.map(x=>canonical(x,depth+1));
  if(object(v)&&(Object.getPrototypeOf(v)===Object.prototype||Object.getPrototypeOf(v)===null))
    return Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k],depth+1)]));
  fail("invalid_json","$");
}
const json=v=>JSON.stringify(canonical(v));
function unique(items,key,field){
  const seen=new Set();for(const x of items){const k=key(x);if(seen.has(k))fail("duplicate_record",field);seen.add(k);}
}
function day(v,field){
  if(v==null)return null;if(!/^\d{4}-\d{2}-\d{2}$/.test(v)||v.startsWith("0000"))fail("invalid_date",field);
  const n=Date.parse(v+"T00:00:00Z");
  if(!Number.isFinite(n)||new Date(n).toISOString().slice(0,10)!==v)fail("invalid_date",field);
  return n/DAY;
}
function ds(n){
  if(n==null)return null;const d=new Date(n*DAY);
  if(!Number.isFinite(d.getTime())||d.getUTCFullYear()<1||d.getUTCFullYear()>9999)fail("date_range","window");
  return d.toISOString().slice(0,10);
}
const window=(from,through)=>({from:ds(from),through:ds(through)});
const inWindow=(d,from,through)=>d!==null&&d>=from&&d<=through;
function fixed(v,field){
  if(v==null)return null;const s=typeof v==="number"?String(v):v;
  if(!/^(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,6})?$/.test(s))fail("decimal_precision",field);
  const [whole,f=""]=s.split(".");return BigInt(whole)*UNIT+BigInt(f.padEnd(SCALE,"0"));
}
function amount(n){
  if(n==null)return null;const neg=n<0n,s=(neg?-n:n).toString().padStart(SCALE+1,"0");
  const f=s.slice(-SCALE).replace(/0+$/u,"");return (neg?"-":"")+s.slice(0,-SCALE)+(f?"."+f:"");
}
function fraction(n,d){
  if(!d)return null;const scaled=BigInt(n)*UNIT/BigInt(d);
  return {numerator:n,denominator:d,fraction_display_truncated:amount(scaled)};
}
const currencyCode=v=>v==null?null:v.toUpperCase();
const sum=xs=>xs.reduce((a,b)=>a+b,0n);
const sourceIds=rows=>uniq(rows.map(r=>r.source_id));

function prepare(a){
  const asOf=day(a.as_of,"as_of");
  unique(a.customers,c=>c.customer_id,"customers.customer_id");
  const customers=a.customers.map(c=>{
    const cover=(c.coverage||[]).map(r=>{
      const from=day(r.from,"coverage.from"),through=day(r.through,"coverage.through");
      if(from>through)fail("invalid_coverage_interval","coverage");
      return {...r,start:from,end:through};
    });
    unique(cover,r=>r.source_id,"customers.coverage.source_id");
    const entry=day(c.cohort_on,"customers.cohort_on");
    const eligibility=c.offer_eligibility?{...c.offer_eligibility,date:day(c.offer_eligibility.observed_on,"offer_eligibility.observed_on")}:null;
    return {...c,entry,entryKnown:entry!==null&&c.cohort_source_id!=null,cover,eligibility};
  });
  const known=new Set(customers.map(c=>c.customer_id)),byType={},orphans={},futureSources={},linkConflicts=[];
  const purchaseOwners=new Map((a.purchases||[]).map(p=>[p.purchase_id,p.customer_id]));
  const dateFields={usage:["occurred_on"],support:["opened_on","observed_on","resolved_on"],
    renewals:["due_on","observed_on","renewed_on"],purchases:["paid_on","observed_on"],money_events:["occurred_on"]};
  for(const [type,fields] of Object.entries(dateFields)){
    const input=a[type]||[];unique(input,r=>r.source_id,type+".source_id");
    if(type==="support")unique(input,r=>json([r.customer_id,r.case_id]),type+".case_id");
    if(type==="renewals")unique(input,r=>json([r.customer_id,r.renewal_id]),type+".renewal_id");
    if(type==="purchases")unique(input,r=>r.purchase_id,type+".purchase_id");
    const records=input.map(r=>{
      const times=Object.fromEntries(fields.map(f=>[f,day(r[f],type+"."+f)]));
      const linkConflict=type==="money_events"&&r.purchase_id!=null&&purchaseOwners.has(r.purchase_id)&&purchaseOwners.get(r.purchase_id)!==r.customer_id;
      if(linkConflict)linkConflicts.push(r.source_id);
      return {...r,times,...(type==="money_events"?{value:fixed(r.amount,"money_events.amount"),code:currencyCode(r.currency),linkConflict}:{})};
    });
    const map=new Map();for(const r of records)if(known.has(r.customer_id)){const rows=map.get(r.customer_id)||[];rows.push(r);map.set(r.customer_id,rows);}
    byType[type]=map;orphans[type]=sourceIds(records.filter(r=>!known.has(r.customer_id)));
    futureSources[type]=sourceIds(records.filter(r=>(type==="renewals"?
      [r.times.observed_on,r.times.renewed_on]:Object.values(r.times)).some(v=>v!==null&&v>asOf)));
  }
  return {a,asOf,customers,byType,orphans,futureSources,linkConflicts,rows:(type,c)=>byType[type].get(c.customer_id)||[],provided:type=>own(a,type)};
}
// Full negative evidence requires a union of caller-asserted complete intervals.
// The future portion of an asserted interval is never used.
function coverage(c,domain,from,through,asOf){
  if(through<from||through>asOf)return {complete:false,source_ids:[],window:window(from,through)};
  const spans=c.cover.filter(s=>s.domain===domain&&s.complete&&s.start<=through&&s.end>=from)
    .map(s=>({from:Math.max(from,s.start),through:Math.min(through,s.end,asOf),source_id:s.source_id}))
    .filter(s=>s.from<=s.through).sort((a,b)=>a.from-b.from||b.through-a.through||cmp(a.source_id,b.source_id));
  let next=from;const ids=[];
  for(const span of spans){
    if(span.through<next)continue;
    if(span.from>next)break;
    ids.push(span.source_id);next=span.through+1;if(next>through)break;
  }
  return {complete:next>through,source_ids:uniq(ids),window:window(from,through)};
}
function currentState(r,c,domain,asOf){
  const observed=r.times.observed_on;
  if(observed===null||observed>asOf)return {current:false,source_ids:[],reason:observed===null?"state_observation_date_missing":"state_observation_after_as_of"};
  if(observed===asOf)return {current:true,source_ids:[r.source_id],reason:"supplied_as_of_snapshot"};
  const cv=coverage(c,domain,observed,asOf,asOf);
  return {current:cv.complete,source_ids:uniq([r.source_id,...cv.source_ids]),reason:cv.complete?"caller_asserted_state_history_through_as_of":"state_snapshot_not_current_on_supplied_coverage"};
}
function common(ctx){
  return {provider_status:"not_configured",provider_status_scope:"offline_module_does_not_query_or_verify_provider_connection",
    as_of:ctx.a.as_of,orphan_source_ids:ctx.orphans,future_dated_source_ids:ctx.futureSources,
    conflicting_purchase_customer_link_source_ids:ctx.linkConflicts,
    assumptions:{time:"caller_calendar_dates_inclusive_no_implicit_today",
      coverage:"only_explicit_complete_intervals_support_absence_future_coverage_not_used",
      usage_basis:"dated_record_of_caller_qualifying_kind_is_occurrence_explicit_zero_units_excluded_no_quantity_inferred",
      purchase_basis:"caller_selected_supplied_paid_state_date_and_payment_source_not_observed_access_current_eligibility_requires_current_state",
      evidence:"caller_supplied_records_only_no_live_verification_probability_or_causal_claim"}};
}
function signal(name,status,w,ids=[],missing=[],details={}){
  return {signal:name,status,window:w,source_ids:uniq(ids),missing_evidence:uniq(missing),...details};
}
function usageSignal(c,ctx,rule){
  if(!rule)return signal("usage_inactivity","not_configured",null,[],["caller_usage_rule_missing"]);
  const from=ctx.asOf-rule.inactivity_days+1,w=window(from,ctx.asOf);
  if(!ctx.provided("usage"))return signal("usage_inactivity","not_configured",w,[],["usage_records_not_supplied"]);
  const rows=ctx.rows("usage",c).filter(r=>rule.kinds.includes(r.kind)&&r.units!==0);
  const known=rows.filter(r=>r.times.occurred_on!==null&&r.times.occurred_on<=ctx.asOf);
  const recent=known.filter(r=>r.times.occurred_on>=from);
  const missing=rows.filter(r=>r.times.occurred_on===null),cv=coverage(c,"usage",from,ctx.asOf,ctx.asOf);
  const last=known.reduce((n,r)=>n===null||r.times.occurred_on>n?r.times.occurred_on:n,null);
  const anchor=(c.entryKnown&&c.entry<=from)||last!==null&&last<from;
  const details={last_known_qualifying_use_on:ds(last),coverage:cv,missing_activity_date_source_ids:sourceIds(missing)};
  if(recent.length)return signal("usage_inactivity","not_observed",w,sourceIds(recent),[],details);
  if(c.entryKnown&&c.entry>from&&c.entry<=ctx.asOf)
    return signal("usage_inactivity","not_yet_observable",w,[c.cohort_source_id],["customer_observed_age_shorter_than_rule"],details);
  const reasons=[];
  if(!anchor)reasons.push("customer_age_or_prior_use_not_established");
  if(!cv.complete)reasons.push("usage_window_coverage_incomplete");
  if(missing.length)reasons.push("qualifying_usage_date_missing");
  const ids=uniq([...sourceIds(known.filter(r=>r.times.occurred_on===last)),...cv.source_ids,...(c.entryKnown?[c.cohort_source_id]:[]),...sourceIds(missing)]);
  return signal("usage_inactivity",reasons.length?(anchor?"possible_signal":"unknown"):"observed_signal",w,ids,reasons,details);
}
function supportSignal(c,ctx,rule){
  if(!rule)return signal("support_open_duration","not_configured",null,[],["caller_support_rule_missing"]);
  const from=ctx.asOf-rule.lookback_days+1,w=window(from,ctx.asOf);
  if(!ctx.provided("support"))return signal("support_open_duration","not_configured",w,[],["support_records_not_supplied"]);
  const observed=[],possible=[],unresolved=[],cv=coverage(c,"support",from,ctx.asOf,ctx.asOf);
  for(const r of ctx.rows("support",c)){
    const {opened_on:o,observed_on:seen,resolved_on:closed}=r.times;
    if(o!==null&&(o<from||o>ctx.asOf))continue;
    if(seen!==null&&seen>ctx.asOf)continue;
    const state=currentState(r,c,"support",ctx.asOf);
    if((r.state==="open"&&closed!==null&&closed<=ctx.asOf)||(r.state==="resolved"&&closed!==null&&closed>ctx.asOf)||
      (o!==null&&closed!==null&&closed<o)||(o!==null&&seen!==null&&seen<o)){
      unresolved.push({case_id:r.case_id,source_id:r.source_id,reason:"support_state_date_conflict"});continue;
    }
    if(r.state==="resolved"||r.state==="cancelled"){if(!state.current)unresolved.push({case_id:r.case_id,source_id:r.source_id,reason:state.reason});continue;}
    if(o===null||!r.state||r.state==="unknown"){
      unresolved.push({case_id:r.case_id,source_id:r.source_id,reason:o===null?"support_open_date_missing":"support_state_unknown"});continue;
    }
    if(r.state==="open"&&ctx.asOf-o>=rule.open_after_days){
      (state.current?observed:possible).push({case_id:r.case_id,source_id:r.source_id,opened_on:ds(o),
        elapsed_days:ctx.asOf-o,state_basis:state.reason,source_ids:state.source_ids});
    }
  }
  const missing=[...(!cv.complete?["support_window_coverage_incomplete"]:[]),...(unresolved.length?["support_state_or_date_unresolved"]:[]),
    ...(possible.length?["open_support_snapshot_not_current"]:[])];
  const ids=uniq([...observed,...possible].flatMap(r=>[r.source_id,...r.source_ids]).concat(unresolved.map(r=>r.source_id),cv.source_ids));
  return signal("support_open_duration",observed.length?"observed_signal":possible.length?"possible_signal":missing.length?"unknown":"not_observed",
    w,ids,missing,{observed_cases:observed,possible_cases:possible,unresolved_cases:unresolved,coverage:cv});
}
function renewalSignals(c,ctx,rule){
  const names=["renewal_overdue","renewal_failed","renewal_cancelled","renewal_due_soon"];
  if(!rule||!ctx.provided("renewals"))return names.map(n=>signal(n,"not_configured",null,[],[!rule?"caller_renewal_rule_missing":"renewal_records_not_supplied"]));
  const from=ctx.asOf-rule.lookback_days+1,through=ctx.asOf+rule.due_soon_days;
  const cv=coverage(c,"renewals",from,ctx.asOf,ctx.asOf),groups=new Map(names.map(n=>[n,{observed:[],possible:[],unknown:[]}]));
  for(const r of ctx.rows("renewals",c)){
    const {due_on:due,observed_on:seen,renewed_on:done}=r.times;
    if(seen!==null&&seen>ctx.asOf)continue;
    if(due!==null&&(due<from||due>through))continue;
    const s=currentState(r,c,"renewals",ctx.asOf);
    const row={renewal_id:r.renewal_id,source_id:r.source_id,due_on:ds(due),state:r.state??"unknown",
      observation_date:ds(seen),state_basis:s.reason,source_ids:s.source_ids};
    const put=(name,kind)=>groups.get(name)[kind].push(row);
    if((done!==null&&done<=ctx.asOf&&r.state==="pending")||(r.state==="renewed"&&done!==null&&done>ctx.asOf)){
      for(const n of names)put(n,"unknown");continue;
    }
    if(r.state==="renewed"){
      if(done===null||!r.renewal_source_id||seen===null||seen<done)for(const n of names)put(n,"unknown");
      continue;
    }
    if(!r.state||r.state==="unknown"){for(const n of names)put(n,"unknown");continue;}
    if(r.state==="failed"&&rule.flag_failed)put("renewal_failed",s.current?"observed":"possible");
    if(r.state==="cancelled"&&rule.flag_cancelled)put("renewal_cancelled",s.current?"observed":"possible");
    if(r.state==="pending"||r.state==="failed"){
      if(due===null){put("renewal_overdue","unknown");put("renewal_due_soon","unknown");}
      else if(due+rule.overdue_grace_days<ctx.asOf)put("renewal_overdue",s.current?"observed":"possible");
      else if(due>=ctx.asOf&&due<=through)put("renewal_due_soon",s.current?"observed":"possible");
    }
  }
  return names.map(n=>{
    if(n==="renewal_failed"&&!rule.flag_failed||n==="renewal_cancelled"&&!rule.flag_cancelled)
      return signal(n,"not_configured",window(from,ctx.asOf),[],["caller_rule_does_not_flag_this_state"]);
    const g=groups.get(n),w=n==="renewal_due_soon"?window(ctx.asOf,through):window(from,ctx.asOf);
    const missing=[...(!cv.complete?["renewal_history_coverage_incomplete"]:[]),
      ...(g.possible.length?["renewal_state_snapshot_not_current"]:[]),...(g.unknown.length?["renewal_date_or_state_unresolved"]:[])];
    if(n==="renewal_due_soon"&&!g.observed.length&&!g.possible.length)missing.push("absence_of_future_due_schedule_not_established");
    const ids=uniq([...g.observed,...g.possible,...g.unknown].flatMap(r=>[r.source_id,...r.source_ids]).concat(cv.source_ids));
    return signal(n,g.observed.length?"observed_signal":g.possible.length?"possible_signal":missing.length?"unknown":"not_observed",
      w,ids,missing,{observed_renewals:g.observed,possible_renewals:g.possible,unresolved_renewals:g.unknown,
        coverage:cv,informational_schedule_only:n==="renewal_due_soon"});
  });
}
function risk(input){
  const ctx=prepare(input),rules=input.rules;
  unique(rules.signal_weights||[],v=>v.signal,"rules.signal_weights.signal");
  if(rules.usage)unique(rules.usage.kinds,k=>k,"rules.usage.kinds");
  const weights=new Map((rules.signal_weights||[]).map(v=>[v.signal,v.weight]));
  const customers=ctx.customers.map(c=>{
    if(c.entryKnown&&c.entry>ctx.asOf)return {customer_id:c.customer_id,status:"future_customer_record",signals:[],score:null};
    const signals=[usageSignal(c,ctx,rules.usage),supportSignal(c,ctx,rules.support),...renewalSignals(c,ctx,rules.renewals)];
    const relevant=signals.filter(s=>s.signal!=="renewal_due_soon"||weights.has(s.signal));
    const observed=relevant.filter(s=>s.status==="observed_signal"),possible=relevant.filter(s=>s.status==="possible_signal");
    const unknown=relevant.filter(s=>s.status==="unknown"||s.status==="not_yet_observable"),configured=relevant.filter(s=>s.status!=="not_configured");
    const status=observed.length?"observed_retention_risk_signals":possible.length?"possible_retention_risk_signals":
      unknown.length?"insufficient_evidence":configured.length?"no_observed_risk_signals_under_supplied_rules":"not_configured";
    const score=weights.size?{basis:"caller_weighted_signal_score_not_probability",
      observed_score:observed.reduce((n,s)=>n+(weights.get(s.signal)||0),0),
      possible_additional_score:possible.reduce((n,s)=>n+(weights.get(s.signal)||0),0),
      complete:[...unknown,...possible,...relevant.filter(s=>s.status==="not_configured")].every(s=>!weights.has(s.signal)),
      caller_weights:rules.signal_weights}:null;
    return {customer_id:c.customer_id,status,signals,score,observed_signal_ids:observed.map(s=>s.signal),possible_signal_ids:possible.map(s=>s.signal)};
  });
  return {...common(ctx),status:"analysis_from_supplied_records",caller_rules:rules,customers,
    summary:{customers:customers.length,observed_risk_customers:customers.filter(c=>c.status==="observed_retention_risk_signals").length,
      possible_risk_customers:customers.filter(c=>c.status==="possible_retention_risk_signals").length,
      insufficient_evidence_customers:customers.filter(c=>c.status==="insufficient_evidence").length}};
}

function purchaseEvidence(r,c,ctx,states,requireCurrent){
  const {paid_on:paid,observed_on:seen}=r.times;
  const ids=uniq([r.source_id,...(r.payment_source_id?[r.payment_source_id]:[])]);
  const result={purchase_id:r.purchase_id,source_id:r.source_id,source_ids:ids,date:paid,product_ids:r.product_ids??null};
  if(paid!==null&&paid>ctx.asOf||seen!==null&&seen>ctx.asOf)return {...result,status:"future",reasons:["purchase_or_state_after_as_of"]};
  const missing=[];
  if(seen===null)missing.push("purchase_state_observation_date_missing");
  if(!r.state||r.state==="unknown")missing.push("purchase_state_unknown");
  if(paid!==null&&seen!==null&&seen<paid)missing.push("paid_state_observed_before_payment_date");
  if(r.state&&r.state!=="unknown"&&!states.includes(r.state)&&!missing.length){
    if(requireCurrent&&!currentState(r,c,"purchases",ctx.asOf).current)return {...result,status:"unknown",reasons:["purchase_state_not_current"]};
    return {...result,status:"not_qualifying",reasons:["supplied_purchase_state_not_in_caller_rule"]};
  }
  if(paid===null)missing.push("paid_date_missing");
  if(!r.payment_source_id)missing.push("confirmed_payment_source_not_supplied");
  if(requireCurrent){
    const s=currentState(r,c,"purchases",ctx.asOf);if(!s.current)missing.push(s.reason);result.source_ids=uniq([...ids,...s.source_ids]);
  }
  return {...result,status:missing.length?"unknown":"qualifying",reasons:missing};
}
function availability(item,ctx,maxAge){
  const a=item?.availability,issues=[];
  if(!item||!a)return {status:"unknown",source_id:null,issues:["catalog_availability_not_supplied"]};
  const observed=day(a.observed_on,"catalog.availability.observed_on");
  if(a.verification!=="caller_verified")issues.push("catalog_availability_verification_not_supplied");
  if(observed===null||observed>ctx.asOf)issues.push("catalog_observation_date_missing_or_future");
  else if(maxAge!==undefined&&ctx.asOf-observed>maxAge)issues.push("catalog_observation_older_than_caller_rule");
  if(a.validity){
    const from=day(a.validity.from,"catalog.validity.from"),through=day(a.validity.through,"catalog.validity.through");
    if(through!==null&&through<from||from>ctx.asOf||through!==null&&through<ctx.asOf)issues.push("catalog_availability_not_valid_at_as_of");
  }else if(observed!==ctx.asOf)issues.push("catalog_availability_not_current_on_supplied_evidence");
  return {status:issues.length||a.state==="unknown"?"unknown":a.state,source_id:a.source_id,observed_on:a.observed_on??null,
    supplied_state:a.state,issues,independently_verified:false};
}
function evaluateOffer(c,rule,purchases,item,ctx){
  const issues=[],evidence=[],av=availability(item,ctx,ctx.a.rules.catalog_max_age_days);
  const add=(code,status="unknown")=>issues.push({code,status});
  if(av.source_id)evidence.push(av.source_id);
  if(av.status==="unavailable")add("target_product_unavailable_on_supplied_record","fail");
  else if(av.status!=="available")add("target_product_availability_not_established");
  const eligibility=c.eligibility;
  if(eligibility?.source_id)evidence.push(eligibility.source_id);
  if(eligibility?.status==="blocked")add("supplied_customer_eligibility_blocks_suggestion",eligibility.date===ctx.asOf?"fail":"unknown");
  else if(rule.require_customer_eligibility===true&&!(eligibility?.status==="allowed"&&eligibility.date===ctx.asOf))
    add("current_customer_eligibility_not_supplied");
  const required=rule.kind==="repeat_purchase"?uniq([rule.target_product_id,...(rule.required_prior_product_ids||[])]):rule.required_prior_product_ids||[];
  const matches=purchases.filter(p=>p.status==="qualifying"&&p.product_ids&&required.some(id=>p.product_ids.includes(id)));
  const uncertain=purchases.filter(p=>p.status==="unknown"||p.status==="qualifying"&&!p.product_ids?.length);
  const found=new Set(matches.flatMap(p=>p.product_ids));
  const match=rule.kind==="repeat_purchase"||rule.match!=="any"?required.every(id=>found.has(id)):required.some(id=>found.has(id));
  const history=c.entryKnown&&c.entry<=ctx.asOf?coverage(c,"purchases",c.entry,ctx.asOf,ctx.asOf):{complete:false,source_ids:[]};
  evidence.push(...matches.flatMap(m=>m.source_ids));
  if(!match){
    const knownAbsent=history.complete&&!uncertain.length;
    add("required_prior_purchase_not_established",knownAbsent?"fail":"unknown");
    evidence.push(...history.source_ids,...uncertain.flatMap(p=>p.source_ids));
  }
  const target=purchases.filter(p=>p.status==="qualifying"&&p.product_ids?.includes(rule.target_product_id));
  if(rule.target_policy==="must_not_have_purchased"){
    if(target.length){add("target_already_purchased_on_supplied_history","fail");evidence.push(...target.flatMap(p=>p.source_ids));}
    else if(!history.complete||uncertain.length){add("absence_of_prior_target_purchase_not_established");evidence.push(...history.source_ids,...uncertain.flatMap(p=>p.source_ids));}
    else evidence.push(...history.source_ids);
  }
  const last=matches.reduce((n,p)=>p.date!==null&&(n===null||p.date>n)?p.date:n,null);
  const min=rule.min_days_since_last_source_purchase,max=rule.max_days_since_last_source_purchase;
  if(min!==undefined||max!==undefined){
    if(last===null)add("source_purchase_recency_unknown");
    else {
      const cv=coverage(c,"purchases",last,ctx.asOf,ctx.asOf);evidence.push(...cv.source_ids);
      const laterUnknown=uncertain.some(p=>p.date===null||p.date>=last);
      if(!cv.complete||laterUnknown)add("last_source_purchase_recency_not_established");
      else if(min!==undefined&&ctx.asOf-last<min)add("repeat_interval_below_caller_minimum","fail");
      else if(max!==undefined&&ctx.asOf-last>max)add("source_purchase_beyond_caller_maximum_age","fail");
    }
  }
  const status=issues.some(i=>i.status==="fail")?"not_eligible_on_supplied_rules":issues.length?"insufficient_evidence":"eligible_on_supplied_rules_suggestion_only";
  return {rule_id:rule.rule_id,kind:rule.kind,target_product_id:rule.target_product_id,target_product_name:item?.name??null,
    priority:rule.priority,status,source_purchase_ids:matches.map(p=>p.purchase_id),last_known_source_purchase_on:ds(last),
    availability:av,source_ids:uniq(evidence),issues,execution:"suggestion_only_not_contacted_or_purchased",
    execution_route_status:"not_configured_for_offline_operation"};
}
function offers(input){
  const ctx=prepare(input),rules=input.rules,states=rules.qualifying_purchase_states,offerRules=rules.offer_rules||[];
  unique(states||[],s=>s,"rules.qualifying_purchase_states");
  unique(offerRules,r=>r.rule_id,"rules.offer_rules.rule_id");
  unique(input.catalog||[],i=>i.product_id,"catalog.product_id");
  for(const r of offerRules){
    unique(r.required_prior_product_ids||[],id=>id,"offer_rules.required_prior_product_ids");
    if(r.kind==="upsell"&&(!(r.required_prior_product_ids||[]).length||!r.match))
      fail("upsell_prior_product_rule_missing","offer_rules");
    if(r.kind==="upsell"&&r.required_prior_product_ids.includes(r.target_product_id))
      fail("upsell_target_in_prior_products","offer_rules");
    if(r.kind==="repeat_purchase"&&r.target_policy!=="allow_existing")fail("repeat_target_policy_conflict","offer_rules");
    if(r.kind==="repeat_purchase"&&r.match==="any"&&(r.required_prior_product_ids||[]).length)
      fail("repeat_additional_prior_products_require_all","offer_rules");
    if(r.min_days_since_last_source_purchase!==undefined&&r.max_days_since_last_source_purchase!==undefined&&
      r.min_days_since_last_source_purchase>r.max_days_since_last_source_purchase)fail("invalid_recency_interval","offer_rules");
  }
  const missing=[...(!states?["qualifying_purchase_states_not_supplied"]:[]),...(!offerRules.length?["caller_offer_rules_not_supplied"]:[]),
    ...(!ctx.provided("purchases")?["purchase_records_not_supplied"]:[]),...(!ctx.provided("catalog")?["catalog_records_not_supplied"]:[])];
  if(missing.length)return {...common(ctx),status:"not_configured",missing_evidence:missing,customers:[],suggestion_count:0};
  const catalog=new Map(input.catalog.map(i=>[i.product_id,i]));
  const customers=ctx.customers.map(c=>{
    if(c.entryKnown&&c.entry>ctx.asOf)return {customer_id:c.customer_id,status:"future_customer_record",suggestions:[],evaluations:[]};
    const history=ctx.rows("purchases",c).map(p=>purchaseEvidence(p,c,ctx,states,true));
    const evaluations=offerRules.map(r=>evaluateOffer(c,r,history,catalog.get(r.target_product_id),ctx))
      .sort((a,b)=>b.priority-a.priority||cmp(a.rule_id,b.rule_id));
    const suggestions=evaluations.filter(e=>e.status==="eligible_on_supplied_rules_suggestion_only");
    return {customer_id:c.customer_id,status:suggestions.length?"eligible_suggestions":"no_established_eligible_suggestion",suggestions,evaluations};
  });
  return {...common(ctx),status:"analysis_from_supplied_records",caller_rules:rules,
    eligibility_basis:"caller_purchase_history_product_rules_and_availability_not_live_authority_or_future_demand",
    customers,suggestion_count:customers.reduce((n,c)=>n+c.suggestions.length,0)};
}

function qualifyingEvents(c,ctx,basis,rules,from,through){
  const positives=[],unknown=[];
  if(basis==="usage"){
    for(const r of ctx.rows("usage",c)){
      if(!rules.usage_kinds.includes(r.kind)||r.units===0)continue;
      const date=r.times.occurred_on;
      if(date===null)unknown.push(r.source_id);else if(inWindow(date,from,through))positives.push({identity:r.source_id,source_ids:[r.source_id]});
    }
  }else if(basis==="purchases"){
    for(const r of ctx.rows("purchases",c)){
      const p=purchaseEvidence(r,c,ctx,rules.qualifying_purchase_states,false);
      if(p.status==="qualifying"&&inWindow(p.date,from,through))positives.push({identity:p.purchase_id,source_ids:p.source_ids});
      else if(p.status==="unknown"&&(p.date===null||inWindow(p.date,from,through)))unknown.push(...p.source_ids);
    }
  }else{
    for(const r of ctx.rows("renewals",c)){
      if(r.times.observed_on!==null&&r.times.observed_on>ctx.asOf)continue;
      const date=r.times.renewed_on;
      if(r.state==="renewed"&&date!==null&&date<=ctx.asOf&&r.renewal_source_id&&r.times.observed_on!==null&&r.times.observed_on>=date){
        if(inWindow(date,from,through))positives.push({identity:r.renewal_id,source_ids:[r.source_id,r.renewal_source_id]});
      }else if(r.state==="renewed"||!r.state||r.state==="unknown"||r.times.observed_on===null||date!==null){
        if(date===null||inWindow(date,from,through))unknown.push(r.source_id);
      }
    }
  }
  return {positive_count:uniq(positives.map(p=>p.identity)).length,source_ids:uniq(positives.flatMap(p=>p.source_ids)),unknown:uniq(unknown)};
}
function observedMetric(customers,ctx,basis,rules,offset,width,minimum){
  const configured=ctx.provided(basis)&&
    (basis!=="usage"||rules.usage_kinds?.length)&&(basis!=="purchases"||rules.qualifying_purchase_states?.length);
  if(!configured)return {status:"not_configured",basis,minimum,missing_evidence:["relevant_records_or_caller_qualification_rule_missing"]};
  const complete=[],positiveComplete=[],positivePartial=[],unknownMature=[],censored=[],rows=[];
  for(const c of customers){
    const from=c.entry+offset,through=from+width-1;
    if(through>ctx.asOf){censored.push(c.customer_id);rows.push({customer_id:c.customer_id,window:window(from,through),status:"right_censored"});continue;}
    const cv=coverage(c,basis,from,through,ctx.asOf),ev=qualifyingEvents(c,ctx,basis,rules,from,through);
    const positive=ev.positive_count>=minimum,assessable=cv.complete&&(positive||!ev.unknown.length);
    const detail={customer_id:c.customer_id,window:window(from,through),known_event_count:ev.positive_count,
      source_ids:uniq([...ev.source_ids,...cv.source_ids]),missing_event_source_ids:ev.unknown,coverage_complete:cv.complete};
    if(assessable){complete.push(c.customer_id);if(positive)positiveComplete.push(c.customer_id);detail.status=positive?"observed_positive":"observed_negative";}
    else if(positive){positivePartial.push(c.customer_id);detail.status="positive_partial_coverage";}
    else {unknownMature.push(c.customer_id);detail.status="unknown_mature_window";}
    rows.push(detail);
  }
  const mature=customers.length-censored.length,knownPositive=positiveComplete.length+positivePartial.length;
  return {status:mature?"observed_windows":"no_mature_windows",basis,minimum,window_offset_days:offset,window_length_days:width,
    mature_customer_count:mature,right_censored_customer_ids:censored,complete_case_customer_ids:complete,
    positive_complete_customer_ids:positiveComplete,positive_partial_customer_ids:positivePartial,
    unknown_mature_customer_ids:unknownMature,complete_case_rate:fraction(positiveComplete.length,complete.length),
    supplied_mature_population_bounds:{lower:fraction(knownPositive,mature),upper:fraction(knownPositive+unknownMature.length,mature),
      basis:"unknown_mature_windows_not_assumed_negative"},
    customer_windows:rows};
}
function meanAmount(n,count){
  if(!count)return null;
  return {exact:{numerator_millionths:n.toString(),denominator_customers:count},amount_display_truncated:amount(n/BigInt(count))};
}
function historicalMoney(customers,ctx,rules){
  if(!rules.ltv_horizon_days||!ctx.provided("money_events"))return {status:"not_configured",missing_evidence:["fixed_ltv_horizon_or_dated_money_records_not_supplied"]};
  const horizon=rules.ltv_horizon_days,direct=rules.cost_basis==="recorded_direct_costs";
  const currencies=rules.ltv_currencies?.map(currencyCode)||uniq(customers.flatMap(c=>ctx.rows("money_events",c)
    .filter(r=>r.code&&r.value!==null&&!r.linkConflict&&r.verification==="caller_confirmed"&&r.times.occurred_on!==null&&
      r.times.occurred_on<=ctx.asOf&&(direct||r.kind!=="direct_cost")).map(r=>r.code))).sort();
  unique(currencies,c=>c,"rules.ltv_currencies");
  if(!currencies.length)return {status:"not_configured",missing_evidence:["currency_scope_not_supplied_or_observed"]};
  const censored=[],mature=[],outside=new Set();
  for(const c of customers){
    const from=c.entry,through=from+horizon-1;
    if(through>ctx.asOf){censored.push({customer_id:c.customer_id,window:window(from,through)});continue;}
    const moneyCoverage=coverage(c,"money",from,through,ctx.asOf),costCoverage=coverage(c,"costs",from,through,ctx.asOf);
    const unknownMoney=[],unknownCosts=[],moneySources=[],costSources=[],buckets=new Map();
    for(const r of ctx.rows("money_events",c)){
      const date=r.times.occurred_on,cost=r.kind==="direct_cost";
      if(date!==null&&!inWindow(date,from,through))continue;
      if(cost&&!direct)continue;
      const unknown=date===null||r.value===null||r.code===null||r.verification!=="caller_confirmed"||r.linkConflict;
      if(unknown){(cost?unknownCosts:unknownMoney).push(r.source_id);continue;}
      if(!currencies.includes(r.code))outside.add(r.code);
      const b=buckets.get(r.code)||{net:0n,cost:0n,netEvents:0,costEvents:0};buckets.set(r.code,b);
      if(cost){b.cost+=r.value;b.costEvents++;costSources.push(r.source_id);}else {b.net+=r.kind==="payment"?r.value:-r.value;b.netEvents++;moneySources.push(r.source_id);}
    }
    const financialComplete=moneyCoverage.complete&&!unknownMoney.length,
      costComplete=direct&&costCoverage.complete&&!unknownCosts.length;
    mature.push({customer_id:c.customer_id,from,through,buckets,financialComplete,costComplete,unknownMoney,unknownCosts,
      moneySources:uniq([...moneySources,...moneyCoverage.source_ids]),costSources:uniq([...costSources,...costCoverage.source_ids]),
      moneyCoverage,costCoverage});
  }
  const complete=mature.filter(c=>c.financialComplete),contributionComplete=mature.filter(c=>c.financialComplete&&c.costComplete);
  const rows=currencies.map(code=>{
    const net=r=>r.buckets.get(code)?.net??0n,cost=r=>r.buckets.get(code)?.cost??0n;
    const knownNet=sum(mature.map(net)),fullNet=sum(complete.map(net)),cNet=sum(contributionComplete.map(net)),cCost=sum(contributionComplete.map(cost));
    const anyKnown=mature.some(c=>c.financialComplete||(c.buckets.get(code)?.netEvents||0)>0);
    return {currency:code,known_net_on_matured_records:anyKnown?amount(knownNet):null,
      complete_case_net_revenue_total:complete.length?amount(fullNet):null,
      observed_net_ltv_per_complete_customer:meanAmount(fullNet,complete.length),
      contribution_case_count:direct?contributionComplete.length:null,
      contribution_case_net_revenue_total:direct&&contributionComplete.length?amount(cNet):null,
      contribution_case_direct_cost_total:direct&&contributionComplete.length?amount(cCost):null,
      observed_direct_contribution_ltv_per_complete_customer:direct?meanAmount(cNet-cCost,contributionComplete.length):null};
  });
  return {status:mature.length?"historical_fixed_horizon_only":"no_mature_windows",horizon_days:horizon,
    future_ltv_projected:false,customer_denominator_basis:"mature_fixed_window_customers_with_complete_relevant_records_including_zero_only_when_coverage_complete",
    money_basis:"caller_confirmed_dated_payments_minus_refunds_not_accounting_revenue_or_order_total",
    cost_basis:rules.cost_basis??"not_configured",currency_policy:"separate_currencies_no_fx",
    contribution_basis:"recorded_direct_costs_in_same_currency_only_not_consolidated_profit",
    currency_scope:rules.ltv_currencies?"caller_selected_currency_codes":"supplied_confirmed_observed_currency_codes_only",
    outside_selected_currency_codes:[...outside].sort(),mature_customer_count:mature.length,right_censored_customers:censored,
    financial_complete_customer_ids:complete.map(c=>c.customer_id),
    cost_and_financial_complete_customer_ids:direct?contributionComplete.map(c=>c.customer_id):[],
    currencies:rows,customer_windows:mature.map(c=>({customer_id:c.customer_id,window:window(c.from,c.through),
      financial_complete:c.financialComplete,cost_complete:c.costComplete,
      money_source_ids:c.moneySources,cost_source_ids:c.costSources,unknown_money_source_ids:c.unknownMoney,unknown_cost_source_ids:c.unknownCosts,
      known_currency_amounts:[...c.buckets].sort(([a],[b])=>cmp(a,b)).map(([currency,b])=>({currency,
        known_net:c.financialComplete||b.netEvents?amount(b.net):null,
        known_direct_cost:direct&&(c.costComplete||b.costEvents)?amount(b.cost):null}))}))};
}
function cohorts(input){
  const ctx=prepare(input),r=input.rules;
  const missing=["cohort_window","cohort_grain","period_days","period_count","retention_basis"].filter(k=>r[k]===undefined);
  if(missing.length)return {...common(ctx),status:"not_configured",missing_evidence:missing.map(k=>"caller_"+k+"_missing"),cohorts:[]};
  if(r.usage_kinds)unique(r.usage_kinds,k=>k,"rules.usage_kinds");
  if(r.qualifying_purchase_states)unique(r.qualifying_purchase_states,k=>k,"rules.qualifying_purchase_states");
  const from=day(r.cohort_window.from,"cohort_window.from"),through=day(r.cohort_window.through,"cohort_window.through");
  if(from>through||through>ctx.asOf)fail("invalid_cohort_selection_window","cohort_window");
  const population=r.population_coverage,pcFrom=day(population?.from,"population_coverage.from"),pcThrough=day(population?.through,"population_coverage.through");
  if(population&&pcFrom>pcThrough)fail("invalid_population_coverage","population_coverage");
  const groups=new Map(),missingCohort=[],future=[],outside=[];
  for(const c of ctx.customers){
    if(!c.entryKnown){missingCohort.push(c.customer_id);continue;}
    if(c.entry>ctx.asOf){future.push(c.customer_id);continue;}
    if(!inWindow(c.entry,from,through)){outside.push(c.customer_id);continue;}
    const date=ds(c.entry),key=r.cohort_grain==="month"?date.slice(0,7):date;
    const rows=groups.get(key)||[];rows.push(c);groups.set(key,rows);
  }
  const repeatMin=r.repeat_min_purchases??2;
  const result=[...groups].sort(([a],[b])=>cmp(a,b)).map(([key,customers])=>{
    const buckets=Array.from({length:r.period_count},(_,index)=>{
      const offset=index*r.period_days,width=r.period_days;
      return {index,retention:observedMetric(customers,ctx,r.retention_basis,r,offset,width,1),
        cumulative_repeat_purchase:observedMetric(customers,ctx,"purchases",r,0,offset+width,repeatMin)};
    });
    return {cohort_key:key,supplied_customer_count:customers.length,customer_ids:customers.map(c=>c.customer_id),
      cohort_source_ids:uniq(customers.map(c=>c.cohort_source_id)),buckets,historical_ltv:historicalMoney(customers,ctx,r)};
  });
  const populationComplete=population?.complete===true&&pcFrom<=from&&pcThrough>=through&&!missingCohort.length;
  return {...common(ctx),status:"historical_cohort_analysis_only",caller_rules:r,selection_window:window(from,through),
    cohort_population_status:populationComplete?"caller_asserted_complete_population_within_selection_window":"supplied_sample_only",
    population_source_id:population?.source_id??null,repeat_purchase_definition:"at_least_"+repeatMin+"_distinct_qualifying_purchase_ids_cumulative_from_cohort_date",
    missing_cohort_evidence_customer_ids:missingCohort,future_customer_ids:future,outside_selection_customer_ids:outside,
    future_ltv_projected:false,cohorts:result};
}

function csvCell(v){
  let s=String(v??"");if(/^\s*[=+\-@]/u.test(s)||/^[\t\r\n]/u.test(s))s="'"+s;
  return '"'+s.replace(/"/gu,'""')+'"';
}
function csv(input,data){
  const columns=["record_type","customer_id","source_id","cohort_key","period_index","signal","rule_id","product_id","status",
    "currency","source_ids","data_json"];
  const rows=[],add=(record_type,row={},payload=row)=>rows.push({record_type,...row,data_json:json(payload)});
  add("configuration",{}, {as_of:input.as_of,rules:input.rules});
  for(const k of ["customers","usage","support","renewals","purchases","money_events","catalog"])
    for(const r of input[k]||[])add("input_"+k,r);
  for(const c of data.customers||[]){
    add("customer_result",{customer_id:c.customer_id,status:c.status},{customer_id:c.customer_id,status:c.status,score:c.score??null});
    for(const s of c.signals||[])add("risk_signal",{customer_id:c.customer_id,signal:s.signal,status:s.status,source_ids:json(s.source_ids)},s);
    for(const e of c.evaluations||[])add("offer_evaluation",{customer_id:c.customer_id,rule_id:e.rule_id,product_id:e.target_product_id,
      status:e.status,source_ids:json(e.source_ids)},e);
  }
  for(const c of data.cohorts||[]){
    add("cohort",{cohort_key:c.cohort_key},{cohort_key:c.cohort_key,customer_ids:c.customer_ids,cohort_source_ids:c.cohort_source_ids});
    for(const b of c.buckets)for(const [kind,m] of [["retention",b.retention],["repeat_purchase",b.cumulative_repeat_purchase]]){
      add(kind+"_summary",{cohort_key:c.cohort_key,period_index:b.index,status:m.status},{...m,customer_windows:[]});
      for(const w of m.customer_windows||[])add(kind+"_customer_window",{cohort_key:c.cohort_key,period_index:b.index,customer_id:w.customer_id,status:w.status},w);
    }
    const l=c.historical_ltv;
    add("ltv_summary",{cohort_key:c.cohort_key,status:l.status},{...l,customer_windows:[]});
    for(const w of l.customer_windows||[])add("ltv_customer_window",{cohort_key:c.cohort_key,customer_id:w.customer_id},w);
  }
  return [columns,...rows.map(r=>columns.map(k=>r[k]))].map(row=>row.map(csvCell).join(",")).join("\r\n")+"\r\n";
}
function exported(name,input,hash,data,format){
  const raw=format==="json"?JSON.stringify(canonical({schema:SCHEMA,operation:name,input_sha256:hash,input,result:data}),null,2)+"\n":csv(input,data);
  const bytes=Buffer.from(raw,"utf8"),sha=digest(bytes);
  return {artifact:{file_name:"crm-retention-"+sha.slice(0,12)+"."+format,media_type:format==="json"?"application/json":"text/csv",
    encoding:"base64",bytes:bytes.length,sha256:sha,content:bytes.toString("base64")},
    delivery:{tool:"files_write",arguments:{operation:"create",encoding:"base64"},content_from:"artifact.content",
      destination:"caller_selected_authorized_path",readback_tool:"files_read",expected_sha256:sha,write_performed:false},status:"export_bytes_prepared"};
}
export function executeCrmCustomerRetention(name,args){
  const descriptor=CRM_CUSTOMER_RETENTION_DESCRIPTORS.find(d=>d.name===name);
  if(!descriptor)fail("unknown_operation","operation");
  if(Buffer.byteLength(json(args))>FRAME_BYTES-1024)fail("input_too_large","$");
  checked(descriptor.inputSchema,args);
  const {export_format,...input}=args,hash=digest(json(input));
  const data=name==="crm_customer_retention_risk"?risk(input):name==="crm_repeat_purchase_suggestions"?offers(input):cohorts(input);
  const result=export_format?{...data,export:exported(name,input,hash,data,export_format)}:data;
  const response={schema:SCHEMA,operation:name,requirement_ids:CRM_CUSTOMER_RETENTION_REQUIREMENTS[name],input_sha256:hash,evidence:"provided_data_only",result};
  const wire={jsonrpc:"2.0",id:Number.MAX_SAFE_INTEGER,result:{content:[{type:"text",text:JSON.stringify(response)}]}};
  if(Buffer.byteLength(JSON.stringify(wire))+1024>FRAME_BYTES)fail("result_too_large","$");
  return response;
}
function zodSchema(z,s){
  if(s.anyOf)return z.union(s.anyOf.map(p=>zodSchema(z,p)));
  if(s.enum)return z.enum(s.enum);if(s.type==="null")return z.null();if(s.type==="boolean")return z.boolean();
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const member=zodSchema(z,p);return [k,s.required.includes(k)?member:member.optional()];
  }))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);if(s.pattern)v=v.regex(new RegExp(s.pattern,"u"));return v;}
  let v=z.number();if(s.type==="integer")v=v.int();return v.min(s.minimum).max(s.maximum);
}
export function registerCrmCustomerRetentionPort(s,{z,jsonText,appToolMeta}){
  for(const d of CRM_CUSTOMER_RETENTION_DESCRIPTORS)s.registerTool(d.name,{title:d.title,description:d.description,
    inputSchema:zodSchema(z,d.inputSchema).shape,annotations:d.annotations,_meta:appToolMeta},async args=>{
    try{return jsonText(executeCrmCustomerRetention(d.name,args));}
    catch(error){const data=error instanceof RetentionError?{ok:false,error:error.code,field:error.field}:{ok:false,error:"crm_retention_failed"};
      return {isError:true,content:[{type:"text",text:JSON.stringify(data)}]};}
  });
}
