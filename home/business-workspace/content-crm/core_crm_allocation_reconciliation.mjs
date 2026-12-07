/**
 * LUCH E6 / F349–350: draft workload allocation and evidence-bound
 * reconciliation of existing CRM, Inbox and order records.
 * Pure supplied-data operations, no customer profiling, network, provider,
 * assignment, persistence, merge, delete, send or other external action.
 */
import {createHash} from "node:crypto";

/** @typedef {{system:"crm"|"inbox"|"orders",namespace:string,kind:"deal"|"activity"|"order",id:string}} RecordRef */
/** @typedef {{ref:RecordRef,source_id:string,observed_at?:string|null,fields?:object}} SuppliedRecord */
/** @typedef {{source_id:string,relation:"same_record"|"deal_activity"|"deal_order"|"order_activity",left:RecordRef,right:RecordRef,observed_at?:string|null}} SuppliedLink */
/** @typedef {{manager_id:string,source_id:string,skills?:object,workload?:object,availability?:object}} ManagerSnapshot */
/** @typedef {{lead_id:string,source_id:string,observed_at?:string|null,required_skills?:string[],requested_units?:number,priority?:number,allowed_manager_ids?:string[],assignment?:object}} LeadSnapshot */

const SCHEMA="luch.crm.allocation-reconciliation.v1", FRAME_BYTES=512*1024,UNIT=1000000n,BPS=10000;
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const object=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
const uniq=xs=>[...new Set(xs)];
const cmp=(a,b)=>a<b?-1:a>b?1:0;
const sha256=v=>createHash("sha256").update(v).digest("hex");
const str=(max=160)=>({type:"string",minLength:1,maxLength:max});
const pattern=(max,p)=>({...str(max),pattern:p});
const en=(...values)=>({type:"string",enum:values});
const int=(min,max)=>({type:"integer",minimum:min,maximum:max});
const bool={type:"boolean"};
const list=(items,max,min=0)=>({type:"array",items,minItems:min,maxItems:max});
const shape=(properties,required=Object.keys(properties))=>({type:"object",properties,required,additionalProperties:false});
const nullable=s=>({anyOf:[s,{type:"null"}]});
const timestamp=pattern(35,"^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d{1,3})?(?:Z|[+-]\\d{2}:\\d{2})$");
const currency=pattern(3,"^[A-Za-z]{3}$");
const decimal={anyOf:[pattern(26,"^-?(?:0|[1-9][0-9]{0,17})(?:\\.[0-9]{1,6})?$"),
  {type:"number",minimum:-Number.MAX_SAFE_INTEGER,maximum:Number.MAX_SAFE_INTEGER}]};
const age=int(0,315360000),units=int(0,1000000000);
const observed={source_id:str(),observed_at:nullable(timestamp)};
const managerSchema=shape({manager_id:str(),source_id:str(),
  skills:nullable(shape({...observed,items:list(str(),100)},["source_id"])),
  workload:nullable(shape({...observed,active_units:nullable(units),capacity_units:nullable(units)},["source_id"])),
  availability:nullable(shape({...observed,state:en("available","unavailable","unknown"),from:nullable(timestamp),through:nullable(timestamp)},
    ["source_id","state"]))},["manager_id","source_id"]);
const leadSchema=shape({lead_id:str(),...observed,required_skills:list(str(),100),requested_units:int(1,1000000000),
  priority:int(0,1000000000),allowed_manager_ids:list(str(),200),
  assignment:nullable(shape({...observed,state:en("unassigned","assigned","unknown"),manager_id:nullable(str())},["source_id","state"]))},
  ["lead_id","source_id"]);
const allocationRules=shape({source_id:str(),lead_sequence:en("priority_desc","provided_order","lead_id"),
  ranking:en("lowest_projected_utilization","lowest_projected_workload"),skill_match:en("all","any"),
  tie_breaker:en("stable_manager_id","review_required"),max_utilization_basis_points:int(0,BPS),
  max_age_seconds:shape({lead:age,assignment:age,skills:age,workload:age,availability:age})},[]);
const allocationSchema=shape({as_of:timestamp,leads:list(leadSchema,400),managers:list(managerSchema,200),
  rules:allocationRules,export_format:en("json","csv")},["as_of","rules"]);

const system=en("crm","inbox","orders"),kind=en("deal","activity","order");
const refSchema=shape({system,namespace:str(),kind,id:str()});
const relation=en("same_record","deal_activity","deal_order","order_activity");
const fields=["status","stage_id","owner_id","amount","occurred_at","due_at"];
const amountBasis=en("deal_value","order_total","confirmed_paid","net_paid","outstanding_balance","other");
const fieldSchema=shape({status:nullable(str(240)),stage_id:nullable(str()),owner_id:nullable(str()),
  amount:nullable(shape({value:nullable(decimal),currency:nullable(currency),basis:nullable(amountBasis)},[])),
  occurred_at:nullable(timestamp),due_at:nullable(timestamp)},[]);
const recordSchema=shape({ref:refSchema,...observed,fields:fieldSchema},["ref","source_id"]);
const linkSchema=shape({...observed,relation,left:refSchema,right:refSchema},["source_id","relation","left","right"]);
const snapshotSchema=shape({system,namespace:str(),kind,...observed,complete:bool},["system","namespace","kind","source_id"]);
const selectorProperties={system,kind,namespace:str()};
const selector=shape(selectorProperties,["system","kind"]);
const fieldSelector=shape({...selectorProperties,field:en(...fields)},["system","kind","field"]);
const mapping=list(shape({raw:str(240),normalized:str(240)}),150);
const checkSchema=shape({rule_id:str(),source_id:str(),relation,left:fieldSelector,right:fieldSelector,
  mode:en("exact_text","mapped_text","amount_same_currency","instant_exact"),
  mappings:shape({left:mapping,right:mapping}),left_amount_basis:amountBasis,right_amount_basis:amountBasis},
  ["rule_id","source_id","relation","left","right","mode"]);
const expectationSchema=shape({rule_id:str(),source_id:str(),relation,from:selector,to:selector,
  cardinality:en("exactly_one","at_least_one")});
const reconciliationRules=shape({source_id:str(),snapshot_selection:en("latest_observed"),max_record_age_seconds:age,max_link_age_seconds:age,
  field_checks:list(checkSchema,80),link_expectations:list(expectationSchema,80)},[]);
const reconciliationSchema=shape({as_of:timestamp,records:list(recordSchema,1400),links:list(linkSchema,1600),
  source_snapshots:list(snapshotSchema,200),rules:reconciliationRules,export_format:en("json","csv")},["as_of","rules"]);

const annotations={readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const CRM_ALLOCATION_RECONCILIATION_DESCRIPTORS=[
  {name:"crm_lead_allocation_recommendations",title:"Draft lead allocation recommendations",
    description:"Recommend unassigned leads using supplied operational skill tags, workload, availability and explicit caller rules. Capacity is simulated only; no assignment or customer profiling.",
    inputSchema:allocationSchema,annotations},
  {name:"crm_cross_source_reconciliation",title:"Reconcile existing CRM, Inbox and order evidence",
    description:"Compare supplied source-qualified deal, activity and order references and explicit links, reporting duplicates, conflicts and missing evidence under caller rules. No matching by identity inference, merge, mutation or second CRM.",
    inputSchema:reconciliationSchema,annotations}
];
export const CRM_ALLOCATION_RECONCILIATION_NAMES=CRM_ALLOCATION_RECONCILIATION_DESCRIPTORS.map(d=>d.name);
export const CRM_ALLOCATION_RECONCILIATION_REQUIREMENTS={crm_lead_allocation_recommendations:["F349"],crm_cross_source_reconciliation:["F350"]};
export const CRM_ALLOCATION_RECONCILIATION_SKILL={id:"luch-crm-intelligence",tool_prefix:"crm_",requirements:["F349","F350"]};

class AnalysisError extends Error{constructor(code,field){super(code);this.code=code;this.field=field;}}
function fail(code,field){throw new AnalysisError("crm_allocation_reconciliation_"+code,field);}
function checked(s,v,field="$"){
  if(s.anyOf){for(const x of s.anyOf){try{checked(x,v,field);return;}catch(e){if(!(e instanceof AnalysisError))throw e;}}fail("invalid_argument",field);}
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
      if(typeof v!=="string"||!v.trim()||v.length>s.maxLength||/[\u0000-\u001f\ud800-\udfff]/u.test(v)||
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
function instant(v,field){
  if(v==null)return null;
  const m=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,3}))?(Z|[+-]\d{2}:\d{2})$/u.exec(v);
  if(!m||m[1]==="0000"||+m[4]>23||+m[5]>59||+m[6]>59)fail("invalid_timestamp",field);
  const local=Date.parse(v.slice(0,10)+"T00:00:00Z");
  if(!Number.isFinite(local)||new Date(local).toISOString().slice(0,10)!==v.slice(0,10)||
    (m[8]!=="Z"&&(+m[8].slice(1,3)>23||+m[8].slice(4)>59||m[8]==="-00:00")))
    fail("invalid_timestamp",field);
  const parsed=Date.parse(v);
  if(!Number.isFinite(parsed))fail("invalid_timestamp",field);return parsed;
}
const iso=v=>v===null?null:new Date(v).toISOString();
function fixed(v,field){
  if(v==null)return null;const s=typeof v==="number"?String(v):v;
  if(!/^-?(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,6})?$/u.test(s))fail("decimal_precision",field);
  const neg=s.startsWith("-"),[whole,frac=""]=(neg?s.slice(1):s).split(".");
  return (neg?-1n:1n)*(BigInt(whole)*UNIT+BigInt(frac.padEnd(6,"0")));
}
function amount(n){
  const neg=n<0n,s=(neg?-n:n).toString().padStart(7,"0"),f=s.slice(-6).replace(/0+$/u,"");
  return (neg?"-":"")+s.slice(0,-6)+(f?"."+f:"");
}
function freshness(v,asOf,maxAge,field){
  const t=instant(v,field);
  return {time:t,reason:t===null?"observation_time_missing":t>asOf?"observation_after_as_of":
    asOf-t>maxAge*1000?"observation_older_than_caller_rule":null};
}
const fresh=(r,asOf,maxAge,field)=>freshness(r?.observed_at,asOf,maxAge,field);
const common=(a)=>({as_of:a.as_of,provider_status:"not_configured",
  provider_status_scope:"offline_supplied_data_operation_no_provider_connection_test_or_call",
  execution:"recommendation_only_existing_owner_review_no_external_action",evidence_basis:"caller_supplied_records_only"});
const missingRules=(rules,keys)=>keys.filter(k=>rules[k]===undefined).map(k=>"caller_rule_missing:"+k);
const issuesOf=(issues,codes,status)=>issues.push(...codes.map(code=>({code,status})));
const ids=xs=>uniq(xs.filter(x=>x!=null));

function candidate(m,l,rules,asOf,reserved){
  const issues=[],sources=[l.source_id,l.assignment?.source_id,m.source_id,rules.source_id],
    required=l.required_skills,sk=m.skills,w=m.workload,av=m.availability;
  const connected=(entry,domain)=>{
    if(entry?.source_id)sources.push(entry.source_id);
    if(!entry){issues.push({code:domain+"_not_supplied",status:"missing"});return false;}
    const f=fresh(entry,asOf,rules.max_age_seconds[domain],domain+".observed_at");
    if(f.reason){issues.push({code:domain+":"+f.reason,status:"missing"});return false;}return true;
  };
  if(l.allowed_manager_ids&&!l.allowed_manager_ids.includes(m.manager_id))
    issues.push({code:"manager_not_in_caller_allowed_ids",status:"ineligible"});
  let matched=[],missingSkills=[];
  if(required.length&&connected(sk,"skills")){
    if(!sk.items)issues.push({code:"skills_items_not_supplied",status:"missing"});
    else {
      matched=required.filter(k=>sk.items.includes(k));missingSkills=required.filter(k=>!sk.items.includes(k));
      if(rules.skill_match==="all"?missingSkills.length:!matched.length)
        issues.push({code:"required_operational_skills_not_matched",status:"ineligible"});
    }
  }
  let projected=null,capacity=null,baseline=null;
  if(connected(w,"workload")){
    if(w.active_units==null||w.capacity_units==null)issues.push({code:"workload_or_capacity_missing",status:"missing"});
    else{
      baseline=w.active_units;capacity=w.capacity_units;projected=baseline+reserved+l.requested_units;
      if(capacity===0||BigInt(projected)*BigInt(BPS)>BigInt(capacity)*BigInt(rules.max_utilization_basis_points))
        issues.push({code:"projected_workload_exceeds_caller_capacity",status:"ineligible"});
    }
  }
  if(connected(av,"availability")){
    const from=instant(av.from,"availability.from"),through=instant(av.through,"availability.through");
    if(from===null||through===null||from>=through||asOf<from||asOf>=through)
      issues.push({code:"availability_window_not_established_at_as_of",status:"missing"});
    else if(av.state==="unknown")issues.push({code:"availability_state_unknown",status:"missing"});
    else if(av.state==="unavailable")issues.push({code:"manager_unavailable_at_as_of",status:"ineligible"});
  }
  const status=issues.some(i=>i.status==="ineligible")?"ineligible_on_supplied_rules":issues.length?"insufficient_evidence":"eligible_on_supplied_rules";
  return {manager_id:m.manager_id,status,source_ids:ids(sources),issues,matched_required_skills:matched,
    known_missing_required_skills:missingSkills,baseline_units:baseline,prior_draft_units:reserved,projected_units:projected,
    capacity_units:capacity,projected_utilization:projected!==null&&capacity>0?{numerator_units:projected,denominator_units:capacity}:null};
}
function allocation(a){
  const asOf=instant(a.as_of,"as_of"),rules=a.rules;
  const missing=[...missingRules(rules,Object.keys(allocationRules.properties)),
    ...(!own(a,"leads")?["lead_records_not_supplied"]:[]),...(!own(a,"managers")?["manager_records_not_supplied"]:[])];
  if(missing.length)return {...common(a),status:"not_configured",missing_evidence:missing,recommendations:[],lead_results:[]};
  unique(a.leads,l=>l.lead_id,"leads.lead_id");unique(a.managers,m=>m.manager_id,"managers.manager_id");
  for(const l of a.leads){unique(l.required_skills||[],v=>v,"leads.required_skills");unique(l.allowed_manager_ids||[],v=>v,"leads.allowed_manager_ids");}
  for(const m of a.managers)unique(m.skills?.items||[],v=>v,"managers.skills.items");
  const ordered=[...a.leads];
  if(rules.lead_sequence==="priority_desc")ordered.sort((x,y)=>(y.priority??-1)-(x.priority??-1)||cmp(x.lead_id,y.lead_id));
  if(rules.lead_sequence==="lead_id")ordered.sort((x,y)=>cmp(x.lead_id,y.lead_id));
  const loads=new Map(a.managers.map(m=>[m.manager_id,0])),results=[],suggestions=[];
  const rank=(x,y)=>rules.ranking==="lowest_projected_workload"?cmp(x.projected_units,y.projected_units):
    cmp(BigInt(x.projected_units)*BigInt(y.capacity_units),BigInt(y.projected_units)*BigInt(x.capacity_units));
  for(const l of ordered){
    const problems=[],ass=l.assignment,src=ids([l.source_id,ass?.source_id,rules.source_id]),
      base={lead_id:l.lead_id,source_ids:src,requested_units:l.requested_units??null,priority:l.priority??null,
        assignment_performed:false,recommended_manager_id:null};
    const f=fresh(l,asOf,rules.max_age_seconds.lead,"lead.observed_at");
    if(f.reason)problems.push("lead:"+f.reason);
    if(!ass)problems.push("assignment_state_not_supplied");
    else{
      const observed=fresh(ass,asOf,rules.max_age_seconds.assignment,"assignment.observed_at");
      if(observed.reason)problems.push("assignment:"+observed.reason);
      if(ass.state==="unknown"||ass.state==="unassigned"&&ass.manager_id!=null||ass.state==="assigned"&&ass.manager_id==null)
        problems.push("assignment_state_missing_or_conflicting");
      if(!problems.length&&ass.state==="assigned"){
        results.push({...base,status:"existing_assignment_preserved",existing_manager_id:ass.manager_id,missing_evidence:[],candidates:[]});continue;}
    }
    if(l.required_skills===undefined)problems.push("required_operational_skills_not_supplied");
    if(l.requested_units===undefined)problems.push("requested_workload_units_not_supplied");
    if(rules.lead_sequence==="priority_desc"&&l.priority===undefined)problems.push("lead_priority_not_supplied");
    if(problems.length){results.push({...base,status:"insufficient_evidence",missing_evidence:problems,candidates:[]});continue;}
    const candidates=a.managers.map(m=>candidate(m,l,rules,asOf,loads.get(m.manager_id)));
    const eligible=candidates.filter(c=>c.status==="eligible_on_supplied_rules").sort((x,y)=>rank(x,y)||cmp(x.manager_id,y.manager_id));
    const absentAllowed=(l.allowed_manager_ids||[]).filter(id=>!loads.has(id));
    const unknown=ids([...candidates.filter(c=>c.status==="insufficient_evidence").map(c=>c.manager_id),...absentAllowed]);
    const evidence={...base,candidates,unassessed_manager_ids:unknown,ranking_scope:"eligible_on_supplied_records_only",
      allowed_manager_records_not_supplied:absentAllowed,ranked_eligible_manager_ids:eligible.map(c=>c.manager_id)};
    if(!eligible.length){
      results.push({...evidence,status:unknown.length||!a.managers.length?"insufficient_evidence":"no_eligible_manager_on_supplied_rules",
        missing_evidence:!a.managers.length?["no_manager_records_supplied"]:unknown.length?["one_or_more_manager_records_unassessable"]:[]});continue;}
    const tied=eligible.filter(c=>rank(c,eligible[0])===0);
    if(tied.length>1&&rules.tie_breaker==="review_required"){
      results.push({...evidence,status:"caller_review_required_for_tied_managers",
        tied_manager_ids:tied.map(c=>c.manager_id),missing_evidence:[]});continue;}
    const chosen=eligible[0];loads.set(chosen.manager_id,loads.get(chosen.manager_id)+l.requested_units);
    const recommendation={lead_id:l.lead_id,manager_id:chosen.manager_id,status:"draft_recommendation_only",
      source_ids:chosen.source_ids,requested_units:l.requested_units,projected_units_after_draft:chosen.projected_units,
      capacity_units:chosen.capacity_units,matched_required_skills:chosen.matched_required_skills,assignment_performed:false};
    suggestions.push(recommendation);
    results.push({...evidence,status:"draft_recommendation_only",recommended_manager_id:chosen.manager_id,
      recommendation,tied_manager_ids:tied.map(c=>c.manager_id),missing_evidence:unknown.length?["other_manager_eligibility_unestablished"]:[]});
  }
  return {...common(a),status:"draft_allocation_from_supplied_records",caller_rules:rules,assignment_performed:false,
    assumptions:{skills:"only_explicit_operational_skill_tags_no_customer_or_personal_profile_inference",
      availability:"caller_supplied_current_snapshot_and_half_open_validity_interval",
      workload:"caller_common_workload_units_not_inferred_headcount_or_time",
      reservation:"only_prior_selected_draft_recommendations_added_in_caller_order_no_external_reservation_or_reassignment",
      ranking:"greedy_caller_order_only_not_global_optimum_or_verified_live_capacity"},
    recommendations:suggestions,lead_results:results,
    draft_added_units_by_manager:a.managers.map(m=>({manager_id:m.manager_id,draft_added_units:loads.get(m.manager_id),source_id:m.source_id})),
    summary:{lead_count:a.leads.length,manager_count:a.managers.length,draft_recommendation_count:suggestions.length,
      unresolved_lead_count:results.filter(x=>!["draft_recommendation_only","existing_assignment_preserved"].includes(x.status)).length}};
}

const refKey=r=>json([r.system,r.namespace,r.kind,r.id]);
const scopeKey=r=>json([r.system,r.namespace,r.kind]);
const matches=(r,s)=>r.system===s.system&&r.kind===s.kind&&(!s.namespace||r.namespace===s.namespace);
const pairKinds={deal_activity:["activity","deal"],deal_order:["deal","order"],order_activity:["activity","order"]};
function relationFits(relation,left,right){
  return relation==="same_record"?left.kind===right.kind:json([left.kind,right.kind].sort())===json(pairKinds[relation]);
}
const recordFields=row=>row.fields||{};
function normalizeField(v,field,mode,rule,side){
  if(v==null)return {status:"missing",reason:"field_not_supplied"};
  if(mode==="exact_text")return {status:"known",key:v,value:v};
  if(mode==="mapped_text"){
    const entry=rule.mappings[side].find(x=>x.raw===v);
    return entry?{status:"known",key:entry.normalized,value:entry.normalized,raw:v}:{status:"missing",reason:"caller_value_mapping_missing",raw:v};
  }
  if(mode==="instant_exact"){
    const n=instant(v,field);return {status:"known",key:n,value:iso(n),raw:v};
  }
  if(v.value==null||v.currency==null||v.basis==null)return {status:"missing",reason:"amount_currency_or_basis_not_supplied",raw:v};
  const expected=side==="left"?rule.left_amount_basis:rule.right_amount_basis;
  if(v.basis!==expected)return {status:"incomparable",reason:"amount_basis_differs_from_caller_rule",raw:v};
  const value=amount(fixed(v.value,field+".value")),code=v.currency.toUpperCase();
  return {status:"known",key:json([code,value]),value:{amount:value,currency:code,basis:v.basis},raw:v};
}
function validateRecordFields(row){
  for(const f of ["occurred_at","due_at"])if(row.fields?.[f]!=null)instant(row.fields[f],"records.fields."+f);
  if(row.fields?.amount?.value!=null)fixed(row.fields.amount.value,"records.fields.amount.value");
}
function intrinsicField(field,value){
  if(value==null)return null;
  if(field==="amount"){
    if(value.value==null||value.currency==null||value.basis==null)return null;
    return json([value.basis,value.currency.toUpperCase(),amount(fixed(value.value,"records.fields.amount.value"))]);
  }
  if(field==="occurred_at"||field==="due_at")return json(instant(value,"records.fields."+field));
  return json(value);
}
function validateCheck(rule){
  if(!relationFits(rule.relation,rule.left,rule.right))fail("comparison_relation_kind_mismatch","rules.field_checks");
  const fs=[rule.left.field,rule.right.field];
  if(rule.mode==="amount_same_currency"){
    if(fs.some(f=>f!=="amount")||!rule.left_amount_basis||!rule.right_amount_basis)fail("explicit_amount_comparison_basis_required","rules.field_checks");
  }else if(rule.mode==="instant_exact"){
    if(fs.some(f=>!["occurred_at","due_at"].includes(f)))fail("comparison_field_type_mismatch","rules.field_checks");
  }else if(fs.some(f=>!["status","stage_id","owner_id"].includes(f)))fail("comparison_field_type_mismatch","rules.field_checks");
  if(rule.mode==="mapped_text"){
    if(!rule.mappings)fail("caller_value_mappings_required","rules.field_checks");
    for(const k of ["left","right"])unique(rule.mappings[k],v=>v.raw,"rules.field_checks.mappings."+k);
  }
}
function groupRecords(records,asOf,maxAge){
  const groups=new Map();
  for(const row of records){
    validateRecordFields(row);
    const k=refKey(row.ref),g=groups.get(k)||{key:k,ref:row.ref,rows:[]},f=fresh(row,asOf,maxAge,"records.observed_at");
    g.rows.push({...row,f});groups.set(k,g);
  }
  for(const g of groups.values()){
    const eligible=g.rows.filter(r=>!r.f.reason),latest=eligible.length?Math.max(...eligible.map(r=>r.f.time)):null;
    g.selected=eligible.filter(r=>r.f.time===latest);
    const byPayload=new Map();
    for(const r of g.rows){
      const key=json([r.f.time,recordFields(r)]),rows=byPayload.get(key)||[];rows.push(r);byPayload.set(key,rows);
    }
    const conflicts=[],partiallyMissing=[];
    for(const field of fields){
      const observed=g.selected.map(r=>({row:r,key:intrinsicField(field,recordFields(r)[field])}));
      const known=observed.filter(r=>r.key!==null);
      const keys=uniq(known.map(r=>r.key));
      if(keys.length>1)conflicts.push({field,values:known.map(({row:r})=>({value:recordFields(r)[field],source_id:r.source_id}))});
      if(known.length&&known.length!==g.selected.length)partiallyMissing.push(field);
    }
    g.result={ref:g.ref,supplied_row_count:g.rows.length,source_ids:ids(g.rows.map(r=>r.source_id)),
      selected_observed_at:iso(latest),selected_source_ids:ids(g.selected.map(r=>r.source_id)),
      historical_current_window_source_ids:ids(eligible.filter(r=>r.f.time!==latest).map(r=>r.source_id)),
      excluded_observations:g.rows.filter(r=>r.f.reason).map(r=>({source_id:r.source_id,reason:r.f.reason})),
      exact_duplicate_payload_groups:[...byPayload.values()].filter(rs=>rs.length>1).map(rs=>({
        observed_at:iso(rs[0].f.time),row_count:rs.length,source_ids:ids(rs.map(r=>r.source_id))})),
      latest_field_conflicts:conflicts,latest_partially_missing_fields:partiallyMissing,
      status:!g.selected.length?"current_record_evidence_missing":conflicts.length?"conflicting_latest_supplied_rows":"latest_supplied_rows"};
  }
  return groups;
}
function snapshotStatus(snapshots,ref,asOf){
  const exact=snapshots.filter(s=>scopeKey(s)===scopeKey(ref)&&instant(s.observed_at,"source_snapshots.observed_at")===asOf);
  return {status:exact.length&&exact.every(s=>s.complete===true)?"absent_from_caller_asserted_complete_supplied_snapshot":"not_in_supplied_records",
    source_ids:ids(exact.map(s=>s.source_id))};
}
function prepareLinks(a,groups,asOf){
  const grouped=new Map();
  for(const link of a.links||[]){
    const l=refKey(link.left),r=refKey(link.right),left=l<=r?link.left:link.right,right=l<=r?link.right:link.left;
    const key=json([link.relation,refKey(left),refKey(right)]),g=grouped.get(key)||{relation:link.relation,left,right,rows:[]};
    g.rows.push({...link,f:fresh(link,asOf,a.rules.max_link_age_seconds,"links.observed_at")});grouped.set(key,g);
  }
  const links=[];
  for(const g of grouped.values()){
    const left=groups.get(refKey(g.left)),right=groups.get(refKey(g.right)),active=g.rows.filter(r=>!r.f.reason),
      missing=[...(!left?[{ref:g.left,...snapshotStatus(a.source_snapshots||[],g.left,asOf)}]:[]),
        ...(!right?[{ref:g.right,...snapshotStatus(a.source_snapshots||[],g.right,asOf)}]:[])],
      valid=refKey(g.left)!==refKey(g.right)&&relationFits(g.relation,g.left,g.right);
    const conflicting=valid?null:refKey(g.left)===refKey(g.right)?"self_reference":"relation_kind_mismatch";
    links.push({relation:g.relation,left:g.left,right:g.right,source_ids:ids(g.rows.map(r=>r.source_id)),
      current_link_source_ids:ids(active.map(r=>r.source_id)),repeated_link_row_count:g.rows.length-1,
      excluded_link_observations:g.rows.filter(r=>r.f.reason).map(r=>({source_id:r.source_id,reason:r.f.reason})),
      status:conflicting?"conflicting_link_evidence":!active.length?"current_link_evidence_missing":
        missing.length?"linked_record_not_supplied":!left.selected.length||!right.selected.length?"linked_current_record_evidence_missing":"explicit_link_on_supplied_records",
      link_conflict:conflicting,unresolved_references:missing});
  }
  return links.sort((a,b)=>cmp(json([a.relation,a.left,a.right]),json([b.relation,b.left,b.right])));
}
const activeLink=l=>!l.link_conflict&&l.current_link_source_ids.length>0;
function readSide(groups,ref,spec,rule,side){
  const group=groups.get(refKey(ref));
  if(!group||!group.selected.length)return {status:"missing",reason:group?"current_record_evidence_missing":"linked_record_not_supplied",
    source_ids:group?.result.source_ids||[],field:spec.field};
  const evidence=group.selected.map(row=>({source_id:row.source_id,...normalizeField(recordFields(row)[spec.field],spec.field,rule.mode,rule,side)})),
    sources=ids(evidence.map(e=>e.source_id)),known=evidence.filter(e=>e.status==="known"),
    distinct=uniq(known.map(e=>json(e.key)));
  if(distinct.length>1)return {status:"conflict",reason:"conflicting_current_values_in_source",source_ids:sources,field:spec.field,evidence};
  if(known.length!==evidence.length)return {status:evidence.some(e=>e.status==="incomparable")?"incomparable":"missing",
    reason:"current_field_evidence_incomplete_or_incomparable",source_ids:sources,field:spec.field,evidence};
  return {status:"known",key:known[0].key,value:known[0].value,field:spec.field,source_ids:sources,evidence};
}
function compareLink(link,rule,groups){
  const directions=[];
  if(matches(link.left,rule.left)&&matches(link.right,rule.right))directions.push([link.left,link.right]);
  // Symmetric selectors can match both ways. A directional field mapping or
  // different amount basis is caller-defined; retain both explicit directions.
  if(matches(link.right,rule.left)&&matches(link.left,rule.right)&&
    (!directions.length||rule.left.field!==rule.right.field||rule.mode==="mapped_text"||
      rule.left_amount_basis!==rule.right_amount_basis))directions.push([link.right,link.left]);
  return directions.map(([left,right])=>{
    const l=readSide(groups,left,rule.left,rule,"left"),r=readSide(groups,right,rule.right,rule,"right");
    let status,reason;
    if(l.status==="conflict"||r.status==="conflict"){status="conflict";reason="conflicting_current_source_evidence";}
    else if(l.status==="incomparable"||r.status==="incomparable"){status="not_comparable";reason="caller_declared_field_basis_not_established";}
    else if(l.status!=="known"||r.status!=="known"){status="insufficient_evidence";reason="current_field_value_or_mapping_missing";}
    else if(rule.mode==="amount_same_currency"&&l.value.currency!==r.value.currency){status="not_comparable";reason="mixed_currency_no_fx";}
    else if(l.key===r.key){status="matched_on_supplied_rule";reason="explicit_comparison_values_equal";}
    else{status="conflict";reason="explicit_comparison_values_differ";}
    return {rule_id:rule.rule_id,relation:link.relation,left,right,status,reason,left_evidence:l,right_evidence:r,
      source_ids:ids([rule.source_id,...link.current_link_source_ids,...l.source_ids,...r.source_ids]),
      next_review:status==="matched_on_supplied_rule"?null:status==="conflict"?
        "review_both_native_records_and_confirm_correct_value_in_existing_owner_workflow":
        "obtain_missing_or_comparable_source_evidence_before_resolving"};
  });
}
function expectedLinks(rule,groups,incident,provided){
  return [...groups.values()].filter(g=>matches(g.ref,rule.from)).map(group=>{
    const candidates=new Map();
    for(const l of (incident.get(group.key)||[]).filter(l=>l.relation===rule.relation)){
      const other=refKey(l.left)===group.key?l.right:refKey(l.right)===group.key?l.left:null;
      if(!other||!matches(other,rule.to))continue;
      const key=refKey(other);candidates.set(key,{ref:other,source_ids:ids([...(candidates.get(key)?.source_ids||[]),...l.current_link_source_ids]),
        current_record_evidenced:!!groups.get(key)?.selected.length});
    }
    const targets=[...candidates.values()].sort((a,b)=>cmp(refKey(a.ref),refKey(b.ref)));
    const status=!provided?"link_records_not_supplied":!group.selected.length?"source_current_record_evidence_missing":
      !targets.length?"required_link_evidence_missing":rule.cardinality==="exactly_one"&&targets.length>1?"ambiguous_link_cardinality":
      targets.some(t=>t.current_record_evidenced)?"satisfied_on_supplied_links":"linked_target_current_evidence_missing";
    return {rule_id:rule.rule_id,ref:group.ref,expected_cardinality:rule.cardinality,relation:rule.relation,status,targets,
      source_ids:ids([rule.source_id,...group.result.selected_source_ids,...targets.flatMap(t=>t.source_ids)]),
      next_review:status==="satisfied_on_supplied_links"?null:"review_explicit_link_or_obtain_missing_native_record"};
  });
}
function identityClusters(groups,links){
  const adjacency=new Map();
  for(const l of links.filter(l=>l.relation==="same_record"&&activeLink(l))){
    const a=refKey(l.left),b=refKey(l.right);if(!groups.has(a)||!groups.has(b))continue;
    const v=adjacency.get(a)||[];v.push({key:b,source_ids:l.current_link_source_ids});adjacency.set(a,v);
    const w=adjacency.get(b)||[];w.push({key:a,source_ids:l.current_link_source_ids});adjacency.set(b,w);
  }
  const seen=new Set(),result=[];
  for(const root of [...adjacency.keys()].sort(cmp)){
    if(seen.has(root))continue;const stack=[root],members=[],evidence=[],scopes=new Map();
    while(stack.length){const k=stack.pop();if(seen.has(k))continue;seen.add(k);const ref=groups.get(k).ref;members.push(ref);
      const s=scopeKey(ref),rs=scopes.get(s)||[];rs.push(ref);scopes.set(s,rs);
      for(const next of adjacency.get(k)||[]){evidence.push(...next.source_ids);if(!seen.has(next.key))stack.push(next.key);}}
    const duplicateScopes=[...scopes.values()].filter(rs=>rs.length>1);
    result.push({status:duplicateScopes.length?"possible_duplicate_native_ids_or_conflicting_identity_links":"linked_identity_evidence_only",
      members:members.sort((a,b)=>cmp(refKey(a),refKey(b))),multiple_native_ids_in_same_scope:duplicateScopes,
      source_ids:ids(evidence),automatic_merge_performed:false});
  }
  return result;
}
function reconciliation(a){
  const asOf=instant(a.as_of,"as_of"),rules=a.rules;
  const missing=[...missingRules(rules,["source_id","snapshot_selection","max_record_age_seconds","max_link_age_seconds"]),
    ...(!own(a,"records")?["source_records_not_supplied"]:[])];
  if(missing.length)return {...common(a),status:"not_configured",missing_evidence:missing,records:[],links:[],comparisons:[]};
  const checks=rules.field_checks||[],expectations=rules.link_expectations||[];
  unique([...checks,...expectations],r=>r.rule_id,"rules.rule_id");
  for(const r of checks)validateCheck(r);
  for(const r of expectations)if(!relationFits(r.relation,r.from,r.to))fail("expectation_relation_kind_mismatch","rules.link_expectations");
  for(const s of a.source_snapshots||[])instant(s.observed_at,"source_snapshots.observed_at");
  const groups=groupRecords(a.records,asOf,rules.max_record_age_seconds),links=prepareLinks(a,groups,asOf);
  const active=links.filter(activeLink),incident=new Map();
  for(const l of active)for(const ref of [l.left,l.right]){
    const key=refKey(ref),rows=incident.get(key)||[];rows.push(l);incident.set(key,rows);
  }
  const comparisons=active.flatMap(l=>checks.filter(r=>r.relation===l.relation).flatMap(r=>compareLink(l,r,groups)));
  const expected=expectations.flatMap(r=>expectedLinks(r,groups,incident,own(a,"links"))),clusters=identityClusters(groups,links);
  const records=[...groups.values()].sort((a,b)=>cmp(a.key,b.key)).map(g=>g.result);
  return {...common(a),status:"reconciliation_draft_from_supplied_records",caller_rules:rules,
    assumptions:{identity:"exact_system_namespace_kind_native_id_only_opaque_supplied_namespace_not_provider_lookup",
      relationships:"only_explicit_dated_caller_links_no_identity_inference_or_automatic_merge",
      snapshots:"latest_eligible_observation_no_overwrite_no_field_filling_from_historical_versions",
      fields:"compare_only_caller_selected_fields_and_semantics_no_order_payment_access_or_deal_state_equivalence_by_default",
      missing:"absence_from_supplied_records_is_not_live_provider_absence",
      amount:"exact_decimal_and_caller_declared_comparable_basis_same_currency_no_fx"},
    missing_evidence:[...(!own(a,"links")?["explicit_link_records_not_supplied"]:[]),...(!checks.length?["caller_field_comparison_rules_not_supplied"]:[]),
      ...(!expectations.length?["caller_link_expectations_not_supplied"]:[])],
    records,links,comparisons,link_expectations:expected,identity_clusters:clusters,
    unlinked_records:records.filter(r=>!incident.has(refKey(r.ref))).map(r=>({ref:r.ref,source_ids:r.source_ids,status:"no_explicit_current_link_supplied"})),
    summary:{supplied_row_count:a.records.length,distinct_qualified_record_count:records.length,
      repeated_native_key_row_count:a.records.length-records.length,
      records_with_conflicting_latest_fields:records.filter(r=>r.latest_field_conflicts.length).length,
      conflict_comparison_count:comparisons.filter(c=>c.status==="conflict").length,
      unresolved_link_count:links.filter(l=>l.status!=="explicit_link_on_supplied_records").length,
      ambiguous_identity_cluster_count:clusters.filter(c=>c.multiple_native_ids_in_same_scope.length).length},
    mutation_performed:false,assignment_performed:false,merge_performed:false,delete_performed:false};
}

function csvCell(v){
  let s=String(v??"");if(/^\s*[=+\-@]/u.test(s)||/^[\t\r\n]/u.test(s))s="'"+s;
  return '"'+s.replace(/"/gu,'""')+'"';
}
function csv(a,data){
  const columns=["record_type","lead_id","manager_id","system","namespace","kind","native_id","relation","rule_id","status","source_ids","data_json"],rows=[];
  const add=(record_type,row={},payload=row)=>{
    const ref=row.ref||row.left||row;
    rows.push({record_type,...row,system:ref.system,namespace:ref.namespace,kind:ref.kind,native_id:ref.id,
      source_ids:json(row.source_ids||ids([row.source_id])),data_json:json(payload)});
  };
  add("configuration",{}, {as_of:a.as_of,rules:a.rules});
  for(const k of ["leads","managers","records","links","source_snapshots"])for(const r of a[k]||[])add("input_"+k,r);
  for(const r of data.lead_results||[]){
    add("lead_result",r,{...r,candidates:[]});
    for(const c of r.candidates||[])add("allocation_candidate",{...c,lead_id:r.lead_id},c);
  }
  for(const k of ["recommendations","records","links","comparisons","link_expectations","identity_clusters","unlinked_records"])
    for(const r of data[k]||[])add("result_"+k,r);
  return [columns,...rows.map(r=>columns.map(c=>r[c]))].map(col=>col.map(csvCell).join(",")).join("\r\n")+"\r\n";
}
function exported(name,input,hash,data,format){
  const raw=format==="json"?JSON.stringify(canonical({schema:SCHEMA,operation:name,input_sha256:hash,input,result:data}),null,2)+"\n":csv(input,data),
    bytes=Buffer.from(raw,"utf8"),sha=sha256(bytes);
  return {artifact:{file_name:"crm-allocation-reconciliation-"+sha.slice(0,12)+"."+format,media_type:format==="json"?"application/json":"text/csv",
    encoding:"base64",bytes:bytes.length,sha256:sha,content:bytes.toString("base64")},
    delivery:{tool:"files_write",arguments:{operation:"create",encoding:"base64"},content_from:"artifact.content",
      destination:"caller_selected_authorized_path",readback_tool:"files_read",expected_sha256:sha,write_performed:false},status:"export_bytes_prepared"};
}
export function executeCrmAllocationReconciliation(name,args){
  const descriptor=CRM_ALLOCATION_RECONCILIATION_DESCRIPTORS.find(d=>d.name===name);
  if(!descriptor)fail("unknown_operation","operation");
  if(Buffer.byteLength(json(args))>FRAME_BYTES-1024)fail("input_too_large","$");
  checked(descriptor.inputSchema,args);
  const {export_format,...input}=args,hash=sha256(json(input)),
    data=name==="crm_lead_allocation_recommendations"?allocation(input):reconciliation(input);
  const response={schema:SCHEMA,operation:name,requirement_ids:CRM_ALLOCATION_RECONCILIATION_REQUIREMENTS[name],input_sha256:hash,
    evidence:"provided_data_only",result:export_format?{...data,export:exported(name,input,hash,data,export_format)}:data};
  const wire={jsonrpc:"2.0",id:Number.MAX_SAFE_INTEGER,result:{content:[{type:"text",text:JSON.stringify(response)}]}};
  if(Buffer.byteLength(JSON.stringify(wire))+1024>FRAME_BYTES)fail("result_too_large","$");
  return response;
}
function zodSchema(z,s){
  if(s.anyOf)return z.union(s.anyOf.map(p=>zodSchema(z,p)));
  if(s.enum)return z.enum(s.enum);if(s.type==="null")return z.null();if(s.type==="boolean")return z.boolean();
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const v=zodSchema(z,p);return [k,s.required.includes(k)?v:v.optional()];}))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);if(s.pattern)v=v.regex(new RegExp(s.pattern,"u"));return v;}
  let v=z.number();if(s.type==="integer")v=v.int();return v.min(s.minimum).max(s.maximum);
}
export function registerCrmAllocationReconciliationPort(s,{z,jsonText,appToolMeta}){
  for(const d of CRM_ALLOCATION_RECONCILIATION_DESCRIPTORS)s.registerTool(d.name,{title:d.title,description:d.description,
    inputSchema:zodSchema(z,d.inputSchema).shape,annotations:d.annotations,_meta:appToolMeta},async args=>{
    try{return jsonText(executeCrmAllocationReconciliation(d.name,args));}
    catch(error){const data=error instanceof AnalysisError?{ok:false,error:error.code,field:error.field}:{ok:false,error:"crm_allocation_reconciliation_failed"};
      return {isError:true,content:[{type:"text",text:JSON.stringify(data)}]};}
  });
}
