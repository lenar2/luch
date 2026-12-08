/**
 * LUCH E2 — F335/F336, one supplied-record calculation for both existing Core
 * registries. No CRM/provider I/O, account lookup, network, model, persistence,
 * FX inference, permission changes or actual-revenue/payment assertion.
 */
import {createHash} from "node:crypto";

/** @typedef {string|number} DecimalInput */
/** @typedef {"open"|"won"|"lost"} DealStatus */
/** @typedef {{deal_id:string,stage?:string|null,status?:DealStatus|null,amount?:DecimalInput|null,currency?:string|null,probability?:DecimalInput|null,close_date?:string|null}} DealInput */
/** @typedef {{stage:string,status?:DealStatus|null,probability?:DecimalInput|null}} StageAssumption */
/** @typedef {{target_id:string,currency?:string|null,amount?:DecimalInput|null}} TargetInput */
/** @typedef {{id:string,label?:string,deal_probabilities?:{deal_id:string,probability:DecimalInput}[],stage_probabilities?:{stage:string,probability:DecimalInput}[]}} ScenarioInput */
/** @typedef {{start_date:string,end_date:string,as_of:string}} ForecastPeriod */
/** @typedef {{period:ForecastPeriod,deals:DealInput[],stage_assumptions?:StageAssumption[],targets?:TargetInput[],scenarios?:ScenarioInput[],overdue_policy?:"exclude_until_replanned"|"include_as_supplied",materiality_fraction?:DecimalInput,export_format?:"json"|"csv"}} ForecastInput */

const SCHEMA = "luch.crm.forecast.v1";
const SCALE = 6, UNIT = 1000000n, WEIGHT_SCALE = 12;
// Existing Core/Telegram MCP JSON/SSE frame. Never silently truncate rows.
const FRAME_BYTES = 512 * 1024;
const own = (value,key) => Object.prototype.hasOwnProperty.call(value,key);
const obj = value => value !== null && typeof value === "object" && !Array.isArray(value);
const digest = value => createHash("sha256").update(value).digest("hex");
const cmp = (a,b) => a<b?-1:a>b?1:0;
const sum = values => values.reduce((a,b)=>a+b,0n);
const gap = (target,value) => target>value?target-value:0n;
const str = (max=160) => ({type:"string",minLength:1,maxLength:max});
const pattern = (max,p) => ({...str(max),pattern:p});
const en = (...values) => ({type:"string",enum:values});
const array = (items,max) => ({type:"array",items,maxItems:max});
const shape = (properties,required=Object.keys(properties)) => ({type:"object",properties,required,additionalProperties:false});
const nullable = schema => ({anyOf:[schema,{type:"null"}]});
const date = pattern(10,"^\\d{4}-\\d{2}-\\d{2}$");
const currency = pattern(3,"^[A-Za-z]{3}$");
const amount = {anyOf:[pattern(25,"^(?:0|[1-9][0-9]{0,17})(?:\\.[0-9]{1,6})?$"),
  {type:"number",minimum:0,maximum:Number.MAX_SAFE_INTEGER}]};
const probability = {anyOf:[pattern(8,"^(?:0(?:\\.[0-9]{1,6})?|1(?:\\.0{1,6})?)$"),
  {type:"number",minimum:0,maximum:1}]};
const status = en("open","won","lost");
const dealSchema = shape({deal_id:str(),stage:nullable(str(240)),status:nullable(status),
  amount:nullable(amount),currency:nullable(currency),probability:nullable(probability),close_date:nullable(date)},["deal_id"]);
const stageSchema = shape({stage:str(240),status:nullable(status),probability:nullable(probability)},["stage"]);
const targetSchema = shape({target_id:str(),currency:nullable(currency),amount:nullable(amount)},["target_id"]);
const scenarioSchema = shape({id:str(),label:str(240),
  deal_probabilities:array(shape({deal_id:str(),probability}),500),
  stage_probabilities:array(shape({stage:str(240),probability}),120)},["id"]);
const inputSchema = shape({period:shape({start_date:date,end_date:date,as_of:date}),
  deals:array(dealSchema,500),stage_assumptions:array(stageSchema,120),targets:array(targetSchema,100),
  scenarios:array(scenarioSchema,6),overdue_policy:en("exclude_until_replanned","include_as_supplied"),
  materiality_fraction:probability,export_format:en("json","csv")},["period","deals"]);
const annotations = {readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
const commonDescription = "Supplied records only; ISO date-only period and as_of, close_date is supplied actual won or expected open close date; decimal amounts and probability fractions 0..1 (up to six fractional digits; prefer decimal strings); no FX or implied probability.";
export const CRM_FORECAST_DESCRIPTORS = [
  {name:"crm_revenue_forecast",title:"Dated CRM revenue forecast",
    description:"Calculate booked and weighted pipeline by stage/currency, explicit scenario bounds and optional supplied scenario overrides. "+commonDescription,
    inputSchema,annotations},
  {name:"crm_plan_risk",title:"CRM target-gap and deal-dependency projection",
    description:"Calculate target gaps and material source-deal dependencies in the same forecast, with unknown data and comparable currency buckets explicit. "+commonDescription,
    inputSchema,annotations}
];
export const CRM_FORECAST_NAMES = CRM_FORECAST_DESCRIPTORS.map(d=>d.name);
export const CRM_FORECAST_REQUIREMENTS = {crm_revenue_forecast:["F335"],crm_plan_risk:["F335","F336"]};
// Canonical and A74 routers already use the crm_ prefix and own both F-IDs.
export const CRM_FORECAST_SKILL = {id:"luch-crm-intelligence",tool_prefix:"crm_",requirements:["F335","F336"]};

class ForecastError extends Error {
  constructor(code,field){super(code);this.code=code;this.field=field;}
}
function fail(code,field){throw new ForecastError("crm_forecast_"+code,field);}
function checked(schema,value,field="$") {
  if(schema.anyOf) {
    for(const option of schema.anyOf) {
      try {checked(option,value,field);return;}
      catch(error){if(!(error instanceof ForecastError))throw error;}
    }
    fail("invalid_argument",field);
  }
  if(schema.enum&&!schema.enum.includes(value))fail("invalid_argument",field);
  switch(schema.type){
    case "null": if(value!==null)fail("invalid_argument",field);break;
    case "object":
      if(!obj(value))fail("invalid_argument",field);
      for(const k of schema.required||[])if(!own(value,k))fail("missing_argument",field+"."+k);
      if(Object.keys(value).some(k=>!own(schema.properties,k)))fail("unknown_argument",field);
      for(const k of Object.keys(schema.properties))if(own(value,k))checked(schema.properties[k],value[k],field+"."+k);
      break;
    case "array":
      if(!Array.isArray(value)||value.length>schema.maxItems)fail("invalid_argument",field);
      value.forEach((v,i)=>checked(schema.items,v,field+"["+i+"]"));break;
    case "string":
      if(typeof value!=="string"||!value.trim()||value.length>(schema.maxLength??Infinity)||
        /[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/u.test(value)||
        (schema.pattern&&!new RegExp(schema.pattern,"u").test(value)))fail("invalid_argument",field);
      break;
    case "number":
      if(typeof value!=="number"||!Number.isFinite(value)||value<schema.minimum||value>schema.maximum)
        fail("invalid_argument",field);
      break;
    default:fail("invalid_schema",field);
  }
}
function canonical(value,depth=0){
  if(depth>32)fail("input_depth","$");
  if(value===null||typeof value==="string"||typeof value==="boolean"||Number.isFinite(value))return value;
  if(Array.isArray(value))return value.map(v=>canonical(v,depth+1));
  if(obj(value)&&(Object.getPrototypeOf(value)===Object.prototype||Object.getPrototypeOf(value)===null))
    return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k],depth+1)]));
  fail("invalid_json","$");
}
function canonicalJSON(value){return JSON.stringify(canonical(value));}
function unique(items,key,field){
  const seen=new Set();
  for(const item of items){const k=key(item);if(seen.has(k))fail("duplicate_record",field);seen.add(k);}
}
function exactDate(v,field){
  if(typeof v!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(v)||v.startsWith("0000"))
    fail("invalid_date",field);
  const n=Date.parse(v+"T00:00:00.000Z");
  if(!Number.isFinite(n)||new Date(n).toISOString().slice(0,10)!==v)fail("invalid_date",field);
  return v;
}
function fixed(value,field,isProbability=false){
  if(value===null||value===undefined)return null;
  const s=typeof value==="number"?String(value):value;
  // No binary arithmetic or implicit rounding; strings are preferable for
  // values beyond JSON's exact numeric precision. Fraction must be explicit.
  if(!/^(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,6})?$/.test(s))fail("decimal_precision",field);
  const [whole,fraction=""]=s.split(".");
  const n=BigInt(whole)*UNIT+BigInt(fraction.padEnd(SCALE,"0"));
  if(isProbability&&n>UNIT)fail("invalid_probability",field);
  return n;
}
function decimal(n,scale=SCALE){
  if(n===null||n===undefined)return null;
  const s=n.toString().padStart(scale+1,"0");
  const fraction=s.slice(-scale).replace(/0+$/u,"");
  return s.slice(0,-scale)+(fraction?"."+fraction:"");
}
const money = n=>decimal(n,WEIGHT_SCALE); // weighted quantities have 12 exact decimal places
const asWeight = n=>n*UNIT;
const normCurrency = v=>v==null?null:v.toUpperCase();
const unresolved = r=>r.disposition==="unresolved"||r.disposition==="overdue_excluded";
const eligible = r=>r.disposition==="eligible_open";
const booked = r=>r.disposition==="booked_won";
const ids = rows=>rows.map(r=>r.deal_id);

function prepare(a){
  const period={...a.period};
  for(const k of Object.keys(period))exactDate(period[k],"period."+k);
  if(period.start_date>period.end_date)fail("invalid_period","period");
  unique(a.deals,d=>d.deal_id,"deals.deal_id");
  const stages=a.stage_assumptions||[];
  unique(stages,s=>s.stage,"stage_assumptions.stage");
  const stageMap=new Map(stages.map(s=>[s.stage,{status:s.status??null,
    probability:fixed(s.probability,"stage_assumptions.probability",true)}]));
  const targets=(a.targets||[]).map(t=>({target_id:t.target_id,currency:normCurrency(t.currency),
    amount:fixed(t.amount,"targets.amount")}));
  unique(targets,t=>t.target_id,"targets.target_id");
  unique(targets.filter(t=>t.currency!==null),t=>t.currency,"targets.currency");
  const targetMap=new Map(targets.filter(t=>t.currency!==null).map(t=>[t.currency,t]));
  const scenarios=a.scenarios||[],dealSet=new Set(a.deals.map(d=>d.deal_id));
  unique(scenarios,s=>s.id,"scenarios.id");
  const cfgs=scenarios.map(s=>{
    if(s.id==="base")fail("reserved_scenario_id","scenarios.id");
    const deal=s.deal_probabilities||[],stage=s.stage_probabilities||[];
    unique(deal,d=>d.deal_id,"scenarios.deal_probabilities");unique(stage,d=>d.stage,"scenarios.stage_probabilities");
    if(deal.some(d=>!dealSet.has(d.deal_id)))fail("unknown_scenario_deal","scenarios.deal_probabilities");
    return {id:s.id,label:s.label??s.id,deal:new Map(deal.map(d=>[d.deal_id,fixed(d.probability,"scenarios.deal_probability",true)])),
      stage:new Map(stage.map(d=>[d.stage,fixed(d.probability,"scenarios.stage_probability",true)]))};
  });
  return {period,stageMap,targets,targetMap,cfgs,overdue:a.overdue_policy??"exclude_until_replanned",
    materiality:fixed(a.materiality_fraction??"0.1","materiality_fraction",true)};
}

function normalizeDeal(d,ctx){
  const date=d.close_date==null?null:exactDate(d.close_date,"deals.close_date");
  const amount=fixed(d.amount,"deals.amount"),currency=normCurrency(d.currency),stage=d.stage??null;
  const defaults=ctx.stageMap.get(stage);
  const inputStatus=d.status??null,stageStatus=defaults?.status??null;
  const status=inputStatus??stageStatus??"unclassified";
  const statusSource=inputStatus!==null?"deal":stageStatus!==null?"stage_assumption":"missing";
  const inputProbability=fixed(d.probability,"deals.probability",true),stageProbability=defaults?.probability??null;
  const probability=status==="lost"||status==="won"?null:inputProbability??stageProbability;
  const probabilitySource=status==="lost"||status==="won"?"not_applicable_to_closed_status":
    inputProbability!==null?"deal":stageProbability!==null?"stage_assumption":"missing";
  const missing=[],notes=[],reasons=[];
  if(stage===null)missing.push("stage");
  if(statusSource==="missing"){missing.push("status");notes.push("unclassified_projected_only_not_booked");}
  if(amount===null)missing.push("amount");
  if(currency===null)missing.push("currency");
  if(date===null)missing.push("close_date");
  if(probabilitySource==="missing")missing.push("probability");
  if(inputStatus!==null&&stageStatus!==null&&inputStatus!==stageStatus)notes.push("explicit_deal_status_overrides_stage_assumption");
  if(inputProbability!==null&&stageProbability!==null&&inputProbability!==stageProbability)
    notes.push("explicit_deal_probability_overrides_stage_assumption");
  if((status==="won"||status==="lost")&&inputProbability!==null)notes.push("closed_status_probability_not_used");
  const p=ctx.period;
  let disposition;
  if(status==="lost"){disposition="closed_lost";reasons.push("supplied_lost_status");}
  else if(date!==null&&(date<p.start_date||date>p.end_date)){disposition="outside_period";reasons.push("supplied_close_date_outside_period");}
  else if(date===null){disposition="unresolved";reasons.push("missing_close_date");}
  else if(status==="won"&&date>p.as_of){disposition="unresolved";reasons.push("won_date_after_as_of");}
  else if(status==="open"&&p.as_of>p.end_date){disposition="period_closed_open";reasons.push("period_ended_open_not_booked");}
  else if(status==="unclassified"&&p.as_of>p.end_date){disposition="unresolved";reasons.push("unclassified_status_after_period");}
  else if(status!=="won"&&date<p.as_of&&ctx.overdue==="exclude_until_replanned"){
    disposition="overdue_excluded";reasons.push("expected_close_date_passed_replan_needed");
  }else if(status==="won"){disposition="booked_won";}
  else {disposition="eligible_open";if(date<p.as_of)notes.push("overdue_included_by_explicit_policy");}
  if(disposition==="booked_won"||disposition==="eligible_open"||disposition==="unresolved"||disposition==="overdue_excluded"){
    if(amount===null)reasons.push("missing_amount");
    if(currency===null)reasons.push("missing_currency");
    if((amount===null||currency===null)&&disposition!=="overdue_excluded")disposition="unresolved";
  }
  const weighted=booked({disposition})?asWeight(amount):eligible({disposition})&&probability!==null?amount*probability:null;
  return {deal_id:d.deal_id,stage,input_status:inputStatus,status,status_source:statusSource,amount,currency,close_date:date,
    input_probability:inputProbability,stage_probability:stageProbability,probability,probability_source:probabilitySource,
    disposition,weighted,missing_fields:missing,notes,reasons};
}
function publicDeal(r){
  return {deal_id:r.deal_id,stage:r.stage,input_status:r.input_status,status:r.status,status_source:r.status_source,
    amount:decimal(r.amount),currency:r.currency,close_date:r.close_date,input_probability:decimal(r.input_probability),
    stage_probability:decimal(r.stage_probability),probability_used:eligible(r)?decimal(r.probability):null,
    probability_source:r.probability_source,disposition:r.disposition,weighted_contribution:money(r.weighted),
    missing_fields:r.missing_fields,notes:r.notes,reasons:r.reasons};
}
function probabilityInScenario(r,cfg){
  if(cfg.deal.has(r.deal_id))return {p:cfg.deal.get(r.deal_id),source:"scenario_deal"};
  if(cfg.stage.has(r.stage))return {p:cfg.stage.get(r.stage),source:"scenario_stage"};
  return {p:r.probability,source:r.probability===null?"missing":"base_"+r.probability_source};
}
function stageRows(rows){
  const groups=new Map();
  for(const r of rows){const items=groups.get(r.stage)||[];items.push(r);groups.set(r.stage,items);}
  return [...groups].sort(([a],[b])=>cmp(a??"",b??"")).map(([stage,rs])=>{
    const b=rs.filter(booked),e=rs.filter(eligible),m=e.filter(r=>r.probability===null);
    return {stage,source_deal_ids:ids(rs),booked_amount:decimal(sum(b.map(r=>r.amount))),
      eligible_open_amount:decimal(sum(e.map(r=>r.amount))),
      known_weighted_total:money(sum([...b,...e].filter(r=>r.weighted!==null).map(r=>r.weighted))),
      missing_probability_deal_ids:ids(m),unresolved_deal_ids:ids(rs.filter(unresolved))};
  });
}
function calculateBucket(currency,rows,unknownCurrency,ctx){
  const b=rows.filter(booked),e=rows.filter(eligible),m=e.filter(r=>r.probability===null);
  const incomplete=[...rows.filter(unresolved),...unknownCurrency];
  const bookedAmount=sum(b.map(r=>r.amount)),openAmount=sum(e.map(r=>r.amount));
  const bookedWeight=asWeight(bookedAmount),upper=asWeight(bookedAmount+openAmount);
  const knownWeighted=bookedWeight+sum(e.filter(r=>r.weighted!==null).map(r=>r.weighted));
  const structuralComplete=!incomplete.length,weightedComplete=structuralComplete&&!m.length;
  const scenarios=ctx.cfgs.map(cfg=>{
    let total=bookedWeight;
    const missing=[],overrides=[];
    for(const r of e){
      const {p,source}=probabilityInScenario(r,cfg);
      if(p===null)missing.push(r.deal_id);
      else total+=r.amount*p;
      if(source.startsWith("scenario_"))overrides.push({deal_id:r.deal_id,probability:decimal(p),source});
    }
    return {id:cfg.id,label:cfg.label,known:total,complete:structuralComplete&&!missing.length,
      missing,overrides};
  });
  return {currency,rows,b,e,m,incomplete,bookedAmount,openAmount,bookedWeight,knownWeighted,upper,
    structuralComplete,weightedComplete,scenarios};
}
function describeBucket(c){
  const completeScenarios=c.scenarios.filter(s=>s.complete);
  const values=completeScenarios.map(s=>s.known).sort(cmp);
  const customRange=c.scenarios.length?{
    basis:"caller_supplied_scenario_probability_overrides_not_confidence_interval",
    complete:completeScenarios.length===c.scenarios.length,
    min:completeScenarios.length===c.scenarios.length?money(values[0]):null,
    max:completeScenarios.length===c.scenarios.length?money(values.at(-1)):null,
    complete_scenario_ids:completeScenarios.map(s=>s.id)}:null;
  return {currency:c.currency,source_deal_ids:ids(c.rows),booked_deal_ids:ids(c.b),
    eligible_open_deal_ids:ids(c.e),unresolved_deal_ids:ids(c.incomplete),
    missing_probability_deal_ids:ids(c.m),excluded_deal_ids:ids(c.rows.filter(r=>!booked(r)&&!eligible(r)&&!unresolved(r))),
    booked_amount:decimal(c.bookedAmount),eligible_open_amount:decimal(c.openAmount),
    known_weighted_total:money(c.knownWeighted),weighted_total:c.weightedComplete?money(c.knownWeighted):null,
    weighted_complete:c.weightedComplete,structural_complete:c.structuralComplete,
    missing_probability_nominal_amount:decimal(sum(c.m.map(r=>r.amount))),
    unresolved_known_amount_in_currency:decimal(sum(c.incomplete.filter(r=>r.currency===c.currency&&r.amount!==null).map(r=>r.amount))),
    range:{basis:"booked_only_vs_all_eligible_open_close_not_probability_estimates",
      known_floor:money(c.bookedWeight),known_ceiling:money(c.upper),complete:c.structuralComplete,
      ceiling:c.structuralComplete?money(c.upper):null},
    probability_uncertainty:{basis:"unknown_probability_contribution_between_zero_and_nominal_no_estimate",
      known_contribution:money(c.knownWeighted),
      ceiling_if_unknown_probabilities_all_close:c.structuralComplete?money(c.knownWeighted+asWeight(sum(c.m.map(r=>r.amount)))):null},
    scenarios:c.scenarios.map(s=>({id:s.id,label:s.label,known_weighted_total:money(s.known),
      weighted_total:s.complete?money(s.known):null,complete:s.complete,missing_probability_deal_ids:s.missing,
      applied_overrides:s.overrides})),
    configured_scenario_range:customRange,by_stage:stageRows(c.rows)};
}

function targetRisk(c,target,ctx){
  if(!target||target.amount===null)return {status:"not_configured",target_id:target?.target_id??null,target_amount:null,
    reason:"no_amount_for_this_currency",material_deals:[],data_dependencies:[]};
  const t=asWeight(target.amount),remaining=gap(t,c.bookedWeight);
  const knownGap=gap(t,c.knownWeighted),knownCeilingGap=gap(t,c.upper);
  let status;
  if(remaining===0n)status="met_on_supplied_booked_amount";
  else if(c.structuralComplete&&knownCeilingGap>0n)status="shortfall_even_if_all_eligible_close";
  else if(!c.structuralComplete)status="incomplete_data_risk";
  else if(!c.weightedComplete)status="missing_probability_risk";
  else if(knownGap>0n)status="at_risk_weighted_gap";
  else status="weighted_on_track_not_guaranteed";
  const important=[];
  if(remaining>0n)for(const r of c.e){
    const nominal=asWeight(r.amount),withoutAll=c.upper-nominal;
    const required=c.upper>=t&&withoutAll<t;
    const withoutWeighted=r.weighted===null?null:c.knownWeighted-r.weighted;
    const weightedCritical=c.weightedComplete&&withoutWeighted!==null&&c.knownWeighted>=t&&withoutWeighted<t;
    const material=nominal*UNIT>=remaining*ctx.materiality;
    if(!required&&!weightedCritical&&!material)continue;
    const reasons=[];
    if(required)reasons.push("required_if_only_known_eligible_deals_close");
    if(weightedCritical)reasons.push("weighted_target_falls_short_without_deal");
    if(material)reasons.push("nominal_amount_meets_materiality_of_booked_gap");
    if(r.probability===null)reasons.push("missing_probability");
    important.push({r,required,weightedCritical,reasons,withoutAll,withoutWeighted});
  }
  important.sort((a,b)=>Number(b.required)-Number(a.required)||Number(b.weightedCritical)-Number(a.weightedCritical)||
    cmp(b.r.amount,a.r.amount)||cmp(a.r.deal_id,b.r.deal_id));
  const dataDependencies=remaining>0n?c.incomplete.filter(r=>r.amount===null||r.currency===null||
    asWeight(r.amount)*UNIT>=remaining*ctx.materiality).map(r=>({deal_id:r.deal_id,currency:r.currency,
      amount:decimal(r.amount),close_date:r.close_date,disposition:r.disposition,reasons:r.reasons,
      impact:"not_included_in_known_projection"})):[];
  return {status,target_id:target.target_id,target_amount:decimal(target.amount),
    gap_at_booked:money(remaining),gap_at_known_weighted:money(knownGap),
    gap_at_weighted:c.weightedComplete?money(knownGap):null,
    gap_if_all_known_eligible_close:money(knownCeilingGap),
    gap_if_all_eligible_close:c.structuralComplete?money(knownCeilingGap):null,
    weighted_complete:c.weightedComplete,structural_complete:c.structuralComplete,
    scenario_gaps:c.scenarios.map(s=>({id:s.id,gap_at_known_weighted:money(gap(t,s.known)),
      gap_at_weighted:s.complete?money(gap(t,s.known)):null})),
    materiality_fraction_of_booked_gap:decimal(ctx.materiality),
    material_deals:important.map(({r,required,weightedCritical,reasons,withoutAll,withoutWeighted})=>({
      deal_id:r.deal_id,stage:r.stage,close_date:r.close_date,nominal_amount:decimal(r.amount),
      probability_used:decimal(r.probability),probability_source:r.probability_source,
      weighted_contribution:money(r.weighted),reasons,
      required_on_known_pipeline:required,required_on_complete_supplied_pipeline:c.structuralComplete?required:null,
      weighted_critical:c.weightedComplete?weightedCritical:null,
      gap_if_deal_misses_at_known_ceiling:money(gap(t,withoutAll)),
      gap_if_deal_misses_at_known_weighted:withoutWeighted===null?null:money(gap(t,withoutWeighted)),
      gap_if_deal_misses_at_weighted:c.weightedComplete&&withoutWeighted!==null?money(gap(t,withoutWeighted)):null})),
    data_dependencies:dataDependencies,interpretation:"conditional_on_supplied_pipeline_not_guaranteed_revenue"};
}
function project(a,includeRisk){
  const ctx=prepare(a),rows=a.deals.map(d=>normalizeDeal(d,ctx));
  const unallocated=rows.filter(r=>r.currency===null&&unresolved(r));
  const codes=[...new Set([...rows.map(r=>r.currency),...ctx.targets.map(t=>t.currency)].filter(v=>v!==null))].sort();
  const buckets=codes.map(code=>calculateBucket(code,rows.filter(r=>r.currency===code),unallocated,ctx));
  const targets=ctx.targets.map(t=>({target_id:t.target_id,currency:t.currency,amount:decimal(t.amount),
    status:t.currency===null||t.amount===null?"not_configured":"configured_from_supplied_record"}));
  return {status:"projection_from_supplied_records",provider_status:"not_configured",
    provider_status_scope:"no_live_provider_query_or_connection_check_in_this_operation",
    period:ctx.period,currency_policy:"currency_buckets_only_no_fx_no_cross_currency_total",
    assumptions:{amount_precision:"exact_decimal_strings_up_to_6_input_fractional_digits_weighted_up_to_12",
      date_basis:"inclusive_supplied_close_date_and_explicit_as_of_no_implicit_today",
      booked_basis:"supplied_won_status_and_close_date_not_verified_payment_or_accounting_revenue",
      status_precedence:"deal_then_explicit_stage_assumption_else_unclassified_projected_not_booked",
      probability_precedence:"deal_then_explicit_stage_assumption_missing_not_zero",
      overdue_policy:ctx.overdue,scenario_bounds:"booked_only_and_all_eligible_close_structural_not_confidence_interval",
      scenario_precedence:"explicit_scenario_deal_then_scenario_stage_then_supplied_base_probability",
      materiality_fraction_of_booked_gap:decimal(ctx.materiality),
      stage_assumptions:(a.stage_assumptions||[]),scenario_assumptions:(a.scenarios||[])},
    target_status:targets.some(t=>t.status==="configured_from_supplied_record")?"configured_from_supplied_records":"not_configured",
    targets,unallocated_deal_ids:ids(unallocated),
    currencies:buckets.map(c=>({...describeBucket(c),...(includeRisk?{risk:targetRisk(c,ctx.targetMap.get(c.currency),ctx)}:{})})),
    deals:rows.map(publicDeal)};
}

function csvCell(value){
  let s=String(value??"");
  // User supplied deal IDs/text remain literal when opened in a spreadsheet.
  if(/^\s*[=+\-@]/u.test(s)||/^[\t\r\n]/u.test(s))s="'"+s;
  return '"'+s.replace(/"/gu,'""')+'"';
}
function asCSV(data){
  const columns=["record_type","period_start_date","period_end_date","as_of","overdue_policy","materiality_fraction",
    "deal_id","target_id","stage","input_status","effective_status","close_date","currency",
    "amount","input_probability","probability_used","probability_source","disposition","weighted_contribution",
    "booked_amount","eligible_open_amount","known_weighted_total","weighted_total","known_ceiling","target_amount",
    "gap_at_known_weighted","gap_at_weighted","gap_if_all_known_eligible_close","risk_status","material_deal_ids",
    "scenario_id","source_deal_ids","notes"];
  const lines=[{record_type:"period",period_start_date:data.period.start_date,period_end_date:data.period.end_date,
    as_of:data.period.as_of,overdue_policy:data.assumptions.overdue_policy,
    materiality_fraction:data.assumptions.materiality_fraction_of_booked_gap,
    notes:JSON.stringify({currency_policy:data.currency_policy,booked_basis:data.assumptions.booked_basis})}];
  for(const d of data.deals)lines.push({...d,record_type:"deal",effective_status:d.status,
    notes:JSON.stringify([...d.missing_fields,...d.notes,...d.reasons])});
  for(const t of data.targets)lines.push({...t,record_type:"target",target_amount:t.amount,risk_status:t.status});
  for(const s of data.assumptions.stage_assumptions)lines.push({record_type:"stage_assumption",stage:s.stage,
    input_status:s.status,input_probability:s.probability});
  for(const c of data.currencies){
    const r=c.risk;
    lines.push({...c,record_type:"currency_summary",known_ceiling:c.range.known_ceiling,target_id:r?.target_id,target_amount:r?.target_amount,
      gap_at_known_weighted:r?.gap_at_known_weighted,gap_at_weighted:r?.gap_at_weighted,
      gap_if_all_known_eligible_close:r?.gap_if_all_known_eligible_close,risk_status:r?.status,
      material_deal_ids:r?JSON.stringify(r.material_deals.map(d=>d.deal_id)):"",
      source_deal_ids:JSON.stringify(c.source_deal_ids),notes:JSON.stringify({weighted_complete:c.weighted_complete,structural_complete:c.structural_complete})});
    for(const s of c.by_stage)lines.push({...s,record_type:"stage_summary",currency:c.currency,
      source_deal_ids:JSON.stringify(s.source_deal_ids)});
    for(const s of c.scenarios){
      const g=r?.scenario_gaps.find(v=>v.id===s.id);
      lines.push({record_type:"scenario_summary",scenario_id:s.id,currency:c.currency,known_weighted_total:s.known_weighted_total,
        weighted_total:s.weighted_total,gap_at_known_weighted:g?.gap_at_known_weighted,gap_at_weighted:g?.gap_at_weighted,
        notes:JSON.stringify({complete:s.complete,missing_probability_deal_ids:s.missing_probability_deal_ids})});
    }
  }
  for(const s of data.assumptions.scenario_assumptions){
    for(const d of s.deal_probabilities||[])lines.push({record_type:"scenario_deal_assumption",scenario_id:s.id,
      deal_id:d.deal_id,input_probability:d.probability});
    for(const d of s.stage_probabilities||[])lines.push({record_type:"scenario_stage_assumption",scenario_id:s.id,
      stage:d.stage,input_probability:d.probability});
  }
  return [columns,...lines.map(row=>columns.map(k=>row[k]))].map(row=>row.map(csvCell).join(",")).join("\r\n")+"\r\n";
}
function exportResult(name,input,hash,result,format){
  const raw=format==="json"?JSON.stringify(canonical({schema:SCHEMA,operation:name,input_sha256:hash,input,result}),null,2)+"\n":asCSV(result);
  const bytes=Buffer.from(raw,"utf8"),sha=digest(bytes);
  return {artifact:{file_name:"crm-forecast-"+sha.slice(0,12)+"."+format,media_type:format==="json"?"application/json":"text/csv",
    encoding:"base64",bytes:bytes.length,sha256:sha,content:bytes.toString("base64")},
    delivery:{tool:"files_write",arguments:{operation:"create",encoding:"base64"},content_from:"artifact.content",
      destination:"caller_selected_authorized_path",readback_tool:"files_read",expected_sha256:sha,write_performed:false},
    status:"export_bytes_prepared"};
}
export function executeCrmForecast(name,args){
  if(!CRM_FORECAST_NAMES.includes(name))fail("unknown_operation","operation");
  const wireInput=canonicalJSON(args);
  if(Buffer.byteLength(wireInput)>FRAME_BYTES-1024)fail("input_too_large","$");
  checked(inputSchema,args);
  const {export_format,...input}=args,hash=digest(canonicalJSON(input));
  const data=project(input,name==="crm_plan_risk");
  const result=export_format?{...data,export:exportResult(name,input,hash,data,export_format)}:data;
  const response={schema:SCHEMA,operation:name,requirement_ids:CRM_FORECAST_REQUIREMENTS[name],
    input_sha256:hash,evidence:"provided_data_only",result};
  const wire={jsonrpc:"2.0",id:Number.MAX_SAFE_INTEGER,result:{content:[{type:"text",text:JSON.stringify(response)}]}};
  if(Buffer.byteLength(JSON.stringify(wire))+1024>FRAME_BYTES)fail("result_too_large","$");
  return response;
}

// Derive ordinary SDK raw shapes from the same authoritative JSON schema.
// The existing Core owner's wrapped registrar retains all authorization.
function zodSchema(z,s){
  if(s.anyOf)return z.union(s.anyOf.map(v=>zodSchema(z,v)));
  if(s.enum)return z.enum(s.enum);
  if(s.type==="null")return z.null();
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const member=zodSchema(z,p);return [k,s.required.includes(k)?member:member.optional()];
  }))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).max(s.maxItems);
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);if(s.pattern)v=v.regex(new RegExp(s.pattern,"u"));return v;}
  return z.number().min(s.minimum).max(s.maximum);
}
export function registerCrmForecastPort(s,{z,jsonText,appToolMeta}){
  for(const d of CRM_FORECAST_DESCRIPTORS)s.registerTool(d.name,{title:d.title,description:d.description,
    inputSchema:zodSchema(z,d.inputSchema).shape,annotations:d.annotations,_meta:appToolMeta},async args=>{
    try{return jsonText(executeCrmForecast(d.name,args));}
    catch(error){const data=error instanceof ForecastError?{ok:false,error:error.code,field:error.field}:{ok:false,error:"crm_forecast_failed"};
      return {isError:true,content:[{type:"text",text:JSON.stringify(data)}]};}
  });
}
