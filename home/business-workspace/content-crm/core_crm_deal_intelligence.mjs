/**
 * LUCH E3 — F333/F334/F345. Pure, provider-neutral calculations on supplied
 * deal/activity/feedback records. The existing Core owns authorization.
 * No provider read, write, contact, model, persistence or account discovery.
 */
import {createHash} from "node:crypto";

/** @typedef {string|number} InstantInput ISO offset timestamp or Unix seconds */
/** @typedef {{at:InstantInput,source_id:string,observed_through?:InstantInput|null}} Snapshot */
/** @typedef {{deal_id:string,stage?:string|null,status?:"open"|"active"|"won"|"lost"|"paused"|"unknown"|null,created_at?:InstantInput|null,last_movement?:Snapshot|null,last_contact?:Snapshot|null,history_coverage?:{from:InstantInput,through:InstantInput,complete:boolean,source_id?:string}|null,contact_policy?:"allow_suggestion"|"do_not_contact"|"unknown"|null,source_tool?:string}} DealInput */
/** @typedef {{activity_id:string,deal_id:string,kind:string,source_id?:string,source_tool?:string,occurred_at?:InstantInput|null,due_at?:InstantInput|null,completed_at?:InstantInput|null,state?:"open"|"completed"|"cancelled"|"unknown"|null,obligation_kind?:"commitment"|"follow_up"|"task"|"none"|null,text?:string|null,text_truncated?:boolean}} ActivityInput */
/** @typedef {{rule_id:string,priority:number,when:{stages?:string[],flags?:string[],match?:"all"|"any"},action:{kind:"internal_review"|"prepare_contact"|"prepare_crm_change",label:string,instruction?:string}}} ActionRule */
/** @typedef {{source_id:string,deal_id?:string|null,activity_id?:string|null,source_tool?:string,occurred_at?:InstantInput|null,text?:string|null,text_truncated?:boolean,labels?:{category:"objection"|"loss_reason"|"missing_feature"|"competitor",label:string,quote?:string|null}[]}} FeedbackInput */

const SCHEMA="luch.crm.deal-intelligence.v1", FRAME_BYTES=512*1024, HOUR=3600000;
const MAX_EPOCH=253402300799;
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
const timestamp={anyOf:[pattern(40,"^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d{1,3})?(?:Z|[+-]\\d{2}:\\d{2})$"),integer(0,MAX_EPOCH)]};
const dealStatus=en("open","active","won","lost","paused","unknown");
const obligationKind=en("commitment","follow_up","task","none");
const snap=shape({at:timestamp,source_id:str(),observed_through:nullable(timestamp)},["at","source_id"]);
const coverage=shape({from:timestamp,through:timestamp,complete:bool,source_id:str()},["from","through","complete"]);
const dealSchema=shape({deal_id:str(),stage:nullable(str(240)),status:nullable(dealStatus),
  source_tool:str(120),created_at:nullable(timestamp),last_movement:nullable(snap),last_contact:nullable(snap),
  history_coverage:nullable(coverage),contact_policy:nullable(en("allow_suggestion","do_not_contact","unknown"))},["deal_id"]);
const activitySchema=shape({activity_id:str(),deal_id:str(),kind:str(240),source_id:str(),source_tool:str(120),
  occurred_at:nullable(timestamp),due_at:nullable(timestamp),completed_at:nullable(timestamp),
  state:nullable(en("open","completed","cancelled","unknown")),obligation_kind:nullable(obligationKind),
  text:nullable(str(6000)),text_truncated:bool},["activity_id","deal_id","kind"]);
const FLAGS=["active","stale","possible_stale","overdue_commitment","overdue_follow_up","overdue_task",
  "overdue_unclassified","missed_follow_up","possible_missed_follow_up","follow_up_scheduled_after_cadence",
  "due_now","late_completion","missing_evidence"];
const actionRule=shape({rule_id:str(),priority:integer(0,1000000),
  when:shape({stages:array(str(240),80),flags:array(en(...FLAGS),FLAGS.length),match:en("all","any")},[]),
  action:shape({kind:en("internal_review","prepare_contact","prepare_crm_change"),label:str(320),instruction:str(1800)},["kind","label"])});
const hours=integer(1,87600);
const rulesSchema=shape({default_stale_after_hours:hours,default_follow_up_after_hours:hours,
  stage_rules:array(shape({stage:str(240),status:nullable(dealStatus),stale_after_hours:hours,follow_up_after_hours:hours},["stage"]),120),
  activity_rules:array(shape({kind:str(240),movement:bool,contact:bool,obligation_kind:obligationKind},["kind"]),120),
  action_rules:array(actionRule,100)},[]);
const healthSchema=shape({as_of:timestamp,deals:array(dealSchema,300),activities:array(activitySchema,800),rules:rulesSchema,
  export_format:en("json","csv")},["as_of","deals","activities","rules"]);
const category=en("objection","loss_reason","missing_feature","competitor");
const feedbackLabel=shape({category,label:str(320),quote:nullable(str(2000))},["category","label"]);
const feedbackSource=shape({source_id:str(),deal_id:nullable(str()),activity_id:nullable(str()),source_tool:str(120),
  occurred_at:nullable(timestamp),text:nullable(str(6000)),text_truncated:bool,labels:array(feedbackLabel,24)},["source_id"]);
const feedbackRule=shape({rule_id:str(),category,label:str(320),phrases:array(str(240),24,1)});
const feedbackSchema=shape({as_of:timestamp,deals:array(dealSchema,300),sources:array(feedbackSource,500),
  classification_rules:array(feedbackRule,120),export_format:en("json","csv")},["as_of","sources"]);
const annotations={readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const CRM_DEAL_INTELLIGENCE_DESCRIPTORS=[
  {name:"crm_next_actions",title:"Explainable next-action suggestions",
    description:"For active deals, rank explicit caller action rules against supplied stale/obligation/follow-up evidence and stage. Suggestions only; no contact or CRM change. as_of and timestamps: offset ISO or Unix seconds.",
    inputSchema:healthSchema,annotations},
  {name:"crm_deal_health",title:"CRM stale deals and overdue obligations",
    description:"Evaluate supplied deal/activity history against explicit as_of and caller thresholds; distinguish observed recent movement, complete-coverage findings, uncertain stale/follow-up candidates and explicit due/state. No provider reads or inferred semantic task classification.",
    inputSchema:healthSchema,annotations},
  {name:"crm_feedback_analytics",title:"CRM objections, losses, feature gaps and competitors",
    description:"Aggregate supplied labels and exact literal matches of caller classification rules, with source IDs, quote evidence and missing-evidence flags. No semantic guesses or external calls. Editable JSON/CSV export.",
    inputSchema:feedbackSchema,annotations}
];
export const CRM_DEAL_INTELLIGENCE_NAMES=CRM_DEAL_INTELLIGENCE_DESCRIPTORS.map(d=>d.name);
export const CRM_DEAL_INTELLIGENCE_REQUIREMENTS={crm_next_actions:["F333"],crm_deal_health:["F334"],crm_feedback_analytics:["F345"]};
export const CRM_DEAL_INTELLIGENCE_SKILL={id:"luch-crm-intelligence",tool_prefix:"crm_",requirements:["F333","F334","F345"]};

class DealError extends Error{constructor(code,field){super(code);this.code=code;this.field=field;}}
function fail(code,field){throw new DealError("crm_deal_"+code,field);}
function checked(schema,value,field="$"){
  if(schema.anyOf){for(const s of schema.anyOf){try{checked(s,value,field);return;}catch(e){if(!(e instanceof DealError))throw e;}}fail("invalid_argument",field);}
  if(schema.enum&&!schema.enum.includes(value))fail("invalid_argument",field);
  switch(schema.type){
    case "null":if(value!==null)fail("invalid_argument",field);break;
    case "object":
      if(!object(value))fail("invalid_argument",field);
      for(const k of schema.required||[])if(!own(value,k))fail("missing_argument",field+"."+k);
      if(Object.keys(value).some(k=>!own(schema.properties,k)))fail("unknown_argument",field);
      for(const k of Object.keys(schema.properties))if(own(value,k))checked(schema.properties[k],value[k],field+"."+k);
      break;
    case "array":
      if(!Array.isArray(value)||value.length<schema.minItems||value.length>schema.maxItems)fail("invalid_argument",field);
      value.forEach((v,i)=>checked(schema.items,v,field+"["+i+"]"));break;
    case "string":
      if(typeof value!=="string"||!value.trim()||value.length>schema.maxLength||
        /[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/u.test(value)||
        (schema.pattern&&!new RegExp(schema.pattern,"u").test(value)))fail("invalid_argument",field);
      break;
    case "integer":
      if(!Number.isSafeInteger(value)||value<schema.minimum||value>schema.maximum)fail("invalid_argument",field);break;
    case "boolean":if(typeof value!=="boolean")fail("invalid_argument",field);break;
    default:fail("invalid_schema",field);
  }
}
function canonical(v,depth=0){
  if(depth>32)fail("input_depth","$");
  if(v===null||typeof v==="boolean"||typeof v==="string"||Number.isFinite(v))return v;
  if(Array.isArray(v))return v.map(x=>canonical(x,depth+1));
  if(object(v)&&(Object.getPrototypeOf(v)===Object.prototype||Object.getPrototypeOf(v)===null))
    return Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k],depth+1)]));
  fail("invalid_json","$");
}
const json=v=>JSON.stringify(canonical(v));
function unique(items,key,field){
  const seen=new Set();
  for(const item of items){const k=key(item);if(seen.has(k))fail("duplicate_record",field);seen.add(k);}
}
function time(v,field){
  if(v==null)return null;
  if(typeof v==="number"){
    if(!Number.isSafeInteger(v)||v<0||v>MAX_EPOCH)fail("invalid_timestamp",field);
    return v*1000;
  }
  if(!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?(?:Z|[+-]\d{2}:\d{2})$/.test(v)||v.startsWith("0000"))
    fail("invalid_timestamp",field);
  const day=Date.parse(v.slice(0,10)+"T00:00:00Z");
  if(!Number.isFinite(day)||new Date(day).toISOString().slice(0,10)!==v.slice(0,10)||
    +v.slice(11,13)>23||+v.slice(14,16)>59||+v.slice(17,19)>59)fail("invalid_timestamp",field);
  const n=Date.parse(v);
  if(!Number.isFinite(n))fail("invalid_timestamp",field);
  return n;
}
const iso=n=>n==null?null:new Date(n).toISOString();
const elapsed=(from,to)=>Math.floor((to-from)/HOUR);
const activeStatus=s=>s==="active"||s==="open";
const normalizedStatus=s=>activeStatus(s)?"active":s??"unknown";
function snapshot(v,name){
  if(v==null)return null;
  const at=time(v.at,name+".at"),through=time(v.observed_through,name+".observed_through");
  if(through!==null&&through<at)fail("invalid_snapshot_coverage",name);
  return {at,through,source_id:v.source_id};
}
function normalizeDeal(d,stageMap){
  const rule=stageMap.get(d.stage),input=normalizedStatus(d.status),defaultStatus=normalizedStatus(rule?.status);
  const status=input!=="unknown"?input:defaultStatus;
  const statusSource=input!=="unknown"?"supplied_deal":defaultStatus!=="unknown"?"caller_stage_rule":"missing";
  const c=d.history_coverage;
  let history=null;
  if(c){const from=time(c.from,"history_coverage.from"),through=time(c.through,"history_coverage.through");
    if(from>through)fail("invalid_coverage","history_coverage");
    history={from,through,complete:c.complete,source_id:c.source_id??d.deal_id};}
  return {deal_id:d.deal_id,stage:d.stage??null,status,statusSource,source_tool:d.source_tool??null,
    contact_policy:d.contact_policy??"unknown",created:time(d.created_at,"deals.created_at"),
    movement:snapshot(d.last_movement,"last_movement"),contact:snapshot(d.last_contact,"last_contact"),
    history,rule,notes:input!=="unknown"&&defaultStatus!=="unknown"&&input!==defaultStatus?["supplied_status_overrides_stage_rule"]:[]};
}
function normalizeActivity(a,activityMap){
  const rule=activityMap.get(a.kind),explicit=a.obligation_kind??null;
  let classification=explicit??rule?.obligation_kind??null,classificationSource=explicit!==null?"supplied_activity":rule?.obligation_kind?"caller_activity_rule":"missing";
  const at=time(a.occurred_at,"activities.occurred_at"),due=time(a.due_at,"activities.due_at"),completed=time(a.completed_at,"activities.completed_at");
  if(classification===null&&(due!==null||["kommo_list_lead_tasks","kommo_list_open_sales_tasks"].includes(a.source_tool)))
    classification="unclassified";
  return {activity_id:a.activity_id,deal_id:a.deal_id,source_id:a.source_id??a.activity_id,source_tool:a.source_tool??null,
    kind:a.kind,at,due,completed,state:a.state??"unknown",classification,classificationSource,
    movement:rule?.movement===true,contact:rule?.contact===true};
}
function latestEvidence(deal,activities,role,ctx){
  const asOf=ctx.asOf,roleConfigured=role==="movement"?ctx.movementConfigured:ctx.contactConfigured;
  const direct=deal[role],entries=[];
  if(direct&&direct.at<=asOf)entries.push({at:direct.at,source_id:direct.source_id,basis:"supplied_last_"+role});
  for(const a of activities)if(a[role]&&a.at!==null&&a.at<=asOf&&a.state!=="cancelled")
    entries.push({at:a.at,source_id:a.source_id,activity_id:a.activity_id,basis:"caller_activity_rule"});
  entries.sort((a,b)=>b.at-a.at||cmp(a.source_id,b.source_id));
  const latest=entries[0]??null;
  const directFresh=Boolean(direct&&direct.at<=asOf&&direct.through!==null&&direct.through>=asOf&&latest&&latest.at===direct.at);
  const warnings=[];
  const missingTimes=activities.filter(a=>a[role]&&a.at===null&&a.state!=="cancelled");
  if(direct?.at>asOf)warnings.push("supplied_last_"+role+"_after_as_of");
  if(direct&&direct.at<=asOf&&latest&&latest.at>direct.at)warnings.push("supplied_last_"+role+"_superseded_by_later_activity");
  if(!roleConfigured&&!directFresh)warnings.push("caller_"+role+"_classification_rules_not_supplied");
  if(missingTimes.length)warnings.push("classified_"+role+"_activity_time_missing");
  const completeSince=from=>directFresh||(roleConfigured&&!missingTimes.length&&deal.history?.complete===true&&deal.history.from<=from&&deal.history.through>=asOf);
  const coverageIds=()=>directFresh?[direct.source_id]:deal.history?.complete?[deal.history.source_id]:[];
  return {latest,completeSince,coverageIds,warnings};
}
function staleFinding(d,activities,ctx){
  if(d.status!=="active")return {status:d.status==="unknown"?"unassessed_status":"not_applicable_inactive",
    source_ids:[d.deal_id],missing_evidence:d.status==="unknown"?["active_status_not_supplied"]:[]};
  const threshold=d.rule?.stale_after_hours??ctx.rules.default_stale_after_hours;
  if(threshold===undefined)return {status:"not_configured",source_ids:[d.deal_id],missing_evidence:["stale_threshold_not_supplied"]};
  const evidence=latestEvidence(d,activities,"movement",ctx),last=evidence.latest;
  const created=d.created!==null&&d.created<=ctx.asOf?d.created:null;
  const anchor=last&& (created===null||last.at>=created)?{at:last.at,id:last.source_id,basis:last.basis}:
    created!==null?{at:created,id:d.deal_id,basis:"supplied_creation_not_movement"}:null;
  const cutoff=ctx.asOf-threshold*HOUR,complete=evidence.completeSince(cutoff);
  const sources=uniq([d.deal_id,...(anchor?[anchor.id]:[]),...(complete?evidence.coverageIds():[])]);
  const details={threshold_hours:threshold,threshold_source:d.rule?.stale_after_hours!==undefined?"caller_stage_rule":"caller_default",
    last_movement_at:iso(last?.at),anchor_at:iso(anchor?.at),anchor_basis:anchor?.basis??null,
    elapsed_hours:anchor?elapsed(anchor.at,ctx.asOf):null,source_ids:sources,
    coverage_status:complete?"caller_asserted_complete":"partial_or_missing",notes:evidence.warnings};
  if(!anchor)return {...details,status:"unknown_movement_age",missing_evidence:["movement_or_creation_anchor_missing"]};
  if(anchor.at>cutoff)return {...details,status:"not_stale_on_supplied_evidence",missing_evidence:[]};
  return {...details,status:complete?"stale_on_supplied_coverage":"possible_stale_incomplete_history",
    missing_evidence:complete?[]:["relevant_movement_history_not_complete_through_as_of"]};
}
function obligationFinding(a,asOf){
  if(a.classification===null||a.classification==="none")return null;
  const missing=[];
  if(a.classification==="unclassified")missing.push("obligation_classification_not_supplied");
  let status,delay=null;
  if(a.at!==null&&a.at>asOf)status="future_record";
  else if(a.state==="cancelled")status="cancelled";
  else if((a.state==="completed"&&a.completed!==null&&a.completed>asOf)||
    (a.state==="open"&&a.completed!==null&&a.completed<=asOf)||
    (a.completed!==null&&a.at!==null&&a.completed<a.at)){
    status="state_time_conflict";missing.push("consistent_state_as_of_not_established");
  }else if(a.due===null){status="missing_due";missing.push("deadline_not_supplied");}
  else if(a.state==="completed"){
    if(a.completed===null){status="completed_timing_unknown";missing.push("completion_time_not_supplied");}
    else if(a.completed>a.due){status="completed_late";delay=elapsed(a.due,a.completed);}
    else status="completed_on_time";
  }else if(a.state==="open"){
    if(a.due<asOf){status="overdue_open";delay=elapsed(a.due,asOf);}
    else status=a.due===asOf?"due_now":"upcoming";
  }else {status=a.due<asOf?"due_passed_state_unknown":"state_unknown";missing.push("current_obligation_state_not_supplied");}
  return {activity_id:a.activity_id,deal_id:a.deal_id,source_id:a.source_id,source_tool:a.source_tool,kind:a.kind,
    obligation_kind:a.classification,classification_source:a.classificationSource,state:a.state,
    occurred_at:iso(a.at),due_at:iso(a.due),completed_at:iso(a.completed),status,delay_hours:delay,missing_evidence:missing};
}
function followUpFinding(d,activities,obligations,ctx){
  if(d.status!=="active")return {status:d.status==="unknown"?"unassessed_status":"not_applicable_inactive",
    source_ids:[d.deal_id],missing_evidence:d.status==="unknown"?["active_status_not_supplied"]:[]};
  if(d.contact_policy==="do_not_contact")return {status:"suppressed_supplied_contact_policy",source_ids:[d.deal_id],missing_evidence:[]};
  const threshold=d.rule?.follow_up_after_hours??ctx.rules.default_follow_up_after_hours;
  if(threshold===undefined)return {status:"not_configured",source_ids:[d.deal_id],missing_evidence:["follow_up_cadence_not_supplied"]};
  const e=latestEvidence(d,activities,"contact",ctx),last=e.latest;
  if(!last)return {status:"unknown_last_contact",threshold_hours:threshold,source_ids:[d.deal_id],notes:e.warnings,
    missing_evidence:["last_actual_contact_not_supplied"]};
  const due=last.at+threshold*HOUR,complete=e.completeSince(last.at);
  const details={threshold_hours:threshold,threshold_source:d.rule?.follow_up_after_hours!==undefined?"caller_stage_rule":"caller_default",
    last_contact_at:iso(last.at),rule_due_at:iso(due),source_ids:uniq([d.deal_id,last.source_id,...(complete?e.coverageIds():[])]),
    coverage_status:complete?"caller_asserted_complete":"partial_or_missing",notes:e.warnings};
  if(due>=ctx.asOf)return {...details,status:due===ctx.asOf?(complete?"due_now":"possible_due_now_incomplete_history"):"upcoming",
    missing_evidence:due===ctx.asOf&&!complete?["relevant_contact_history_not_complete_through_as_of"]:[]};
  const follow=obligations.filter(o=>o.obligation_kind==="follow_up");
  const open=follow.filter(o=>["overdue_open","due_now","upcoming"].includes(o.status));
  if(open.length){
    const overdue=open.some(o=>o.status==="overdue_open");
    return {...details,status:overdue?"covered_by_explicit_overdue_follow_up":complete?"explicit_follow_up_scheduled_after_cadence":"possible_missed_follow_up_incomplete_history",
      related_activity_ids:open.map(o=>o.activity_id),source_ids:uniq([...details.source_ids,...open.map(o=>o.source_id)]),
      missing_evidence:!overdue&&!complete?["relevant_contact_history_not_complete_through_as_of"]:[]};
  }
  const unknown=follow.filter(o=>["due_passed_state_unknown","state_unknown","state_time_conflict","missing_due"].includes(o.status));
  if(unknown.length)return {...details,status:"possible_missed_follow_up_incomplete_history",
    related_activity_ids:unknown.map(o=>o.activity_id),source_ids:uniq([...details.source_ids,...unknown.map(o=>o.source_id)]),
    missing_evidence:["explicit_follow_up_state_or_deadline_unresolved"]};
  return {...details,status:complete?"missed_follow_up_on_supplied_coverage":"possible_missed_follow_up_incomplete_history",
    missing_evidence:complete?[]:["relevant_contact_history_not_complete_through_as_of"]};
}
function evidenceFlags(d,stale,cadence,obligations){
  const flags=new Map(),add=(k,ids)=>flags.set(k,uniq([...(flags.get(k)||[]),...ids]));
  if(d.status==="active")add("active",[d.deal_id]);
  if(stale.status==="stale_on_supplied_coverage")add("stale",stale.source_ids);
  if(stale.status==="possible_stale_incomplete_history")add("possible_stale",stale.source_ids);
  if(cadence.status==="missed_follow_up_on_supplied_coverage")add("missed_follow_up",cadence.source_ids);
  if(cadence.status==="possible_missed_follow_up_incomplete_history")add("possible_missed_follow_up",cadence.source_ids);
  if(cadence.status==="explicit_follow_up_scheduled_after_cadence")add("follow_up_scheduled_after_cadence",cadence.source_ids);
  if(cadence.status==="due_now")add("due_now",cadence.source_ids);
  for(const o of obligations){
    if(o.status==="overdue_open")add("overdue_"+o.obligation_kind,[o.source_id]);
    if(o.status==="due_now")add("due_now",[o.source_id]);
    if(o.status==="completed_late")add("late_completion",[o.source_id]);
    if(o.missing_evidence.length&&o.status!=="future_record")add("missing_evidence",[o.source_id]);
  }
  if(stale.missing_evidence.length&&stale.status!=="not_configured")add("missing_evidence",stale.source_ids);
  if(cadence.missing_evidence.length&&cadence.status!=="not_configured")add("missing_evidence",cadence.source_ids);
  return Object.fromEntries(flags);
}
function recommend(d,flags,rules){
  if(d.status!=="active")return {status:d.status==="unknown"?"unassessed_status":"not_applicable_inactive",next_action:null,alternatives:[],blocked:[]};
  if(!rules.length)return {status:"not_configured",next_action:null,alternatives:[],blocked:[],missing_evidence:["caller_action_rules_not_supplied"]};
  const candidates=[],blocked=[];
  for(const rule of rules){
    const when=rule.when,fs=when.flags||[],stages=when.stages||[];
    if(stages.length&&!stages.includes(d.stage))continue;
    const matched=fs.filter(f=>own(flags,f));
    if(fs.length&&(when.match==="any"?!matched.length:matched.length!==fs.length))continue;
    const evidence=uniq([d.deal_id,...matched.flatMap(f=>flags[f])]);
    const c={rule_id:rule.rule_id,priority:rule.priority,action:rule.action,matched_flags:matched,
      matched_stage:d.stage,source_ids:evidence,execution:"suggestion_only_not_executed",
      execution_route_status:"not_configured_for_offline_operation"};
    if(rule.action.kind==="prepare_contact"&&d.contact_policy!=="allow_suggestion"){
      blocked.push({...c,reason:d.contact_policy==="do_not_contact"?"supplied_do_not_contact":"contact_suggestion_policy_not_supplied"});
    }else candidates.push(c);
  }
  const order=(a,b)=>b.priority-a.priority||cmp(a.rule_id,b.rule_id);
  candidates.sort(order);blocked.sort(order);
  return {status:candidates.length?"suggested":blocked.length?"contact_suggestion_not_eligible":"no_matching_rule",
    next_action:candidates[0]??null,alternatives:candidates.slice(1),blocked};
}
function health(args,withActions){
  const asOf=time(args.as_of,"as_of"),rules=args.rules,stageRules=rules.stage_rules||[],activityRules=rules.activity_rules||[],actions=rules.action_rules||[];
  unique(args.deals,d=>d.deal_id,"deals.deal_id");unique(args.activities,a=>a.activity_id,"activities.activity_id");
  unique(stageRules,r=>r.stage,"stage_rules.stage");unique(activityRules,r=>r.kind,"activity_rules.kind");unique(actions,r=>r.rule_id,"action_rules.rule_id");
  for(const r of actions){
    const stages=r.when.stages||[],flags=r.when.flags||[];
    if(!stages.length&&!flags.length)fail("empty_action_condition","action_rules.when");
    unique(stages,s=>s,"action_rules.when.stages");unique(flags,s=>s,"action_rules.when.flags");
  }
  const stageMap=new Map(stageRules.map(r=>[r.stage,r])),activityMap=new Map(activityRules.map(r=>[r.kind,r]));
  const deals=args.deals.map(d=>normalizeDeal(d,stageMap)),all=args.activities.map(a=>normalizeActivity(a,activityMap));
  const known=new Set(deals.map(d=>d.deal_id)),buckets=new Map();
  for(const a of all){const rows=buckets.get(a.deal_id)||[];rows.push(a);buckets.set(a.deal_id,rows);}
  const ctx={asOf,rules,movementConfigured:activityRules.some(r=>r.movement===true),
    contactConfigured:activityRules.some(r=>r.contact===true)};
  const reports=deals.map(d=>{
    const activities=buckets.get(d.deal_id)||[];
    if(d.created!==null&&d.created>asOf){
      const future={status:"not_applicable_future_deal",source_ids:[d.deal_id],missing_evidence:["deal_created_after_as_of"]};
      return {deal_id:d.deal_id,stage:d.stage,status:"future_deal_record",supplied_status:d.status,status_source:"created_after_as_of",
        source_tool:d.source_tool,contact_policy:d.contact_policy,notes:[...d.notes,"deal_created_after_as_of"],
        stale:future,follow_up_cadence:future,obligations:[],evidence_flags:{missing_evidence:[d.deal_id]},
        future_activity_ids:activities.filter(a=>a.at!==null&&a.at>asOf).map(a=>a.activity_id),
        unassessed_activity_ids:activities.map(a=>a.activity_id),missing_actual_activity_time_ids:[],
        ...(withActions?{recommendation:{status:"not_applicable_future_deal",next_action:null,alternatives:[],blocked:[]}}:{})};
    }
    const obligations=activities.map(a=>obligationFinding(a,asOf)).filter(Boolean);
    const stale=staleFinding(d,activities,ctx),cadence=followUpFinding(d,activities,obligations,ctx);
    const flags=evidenceFlags(d,stale,cadence,obligations);
    const missingTimes=activities.filter(a=>(a.movement||a.contact)&&a.at===null&&a.state!=="cancelled");
    if(missingTimes.length)flags.missing_evidence=uniq([...(flags.missing_evidence||[]),...missingTimes.map(a=>a.source_id)]);
    return {deal_id:d.deal_id,stage:d.stage,status:d.status,status_source:d.statusSource,source_tool:d.source_tool,
      contact_policy:d.contact_policy,notes:d.notes,stale,follow_up_cadence:cadence,obligations,evidence_flags:flags,
      future_activity_ids:activities.filter(a=>a.at!==null&&a.at>asOf).map(a=>a.activity_id),
      missing_actual_activity_time_ids:missingTimes.map(a=>a.activity_id),
      ...(withActions?{recommendation:recommend(d,flags,actions)}:{})};
  });
  const allObligations=reports.flatMap(d=>d.obligations);
  const count=(kind,status)=>allObligations.filter(o=>o.obligation_kind===kind&&o.status===status).length;
  return {status:"analysis_from_supplied_records",provider_status:"not_configured",
    provider_status_scope:"offline_module_does_not_query_or_verify_provider_connection",
    as_of:iso(asOf),assumptions:{time_basis:"explicit_as_of_offset_iso_or_unix_seconds_elapsed_24h_not_business_calendar",
      stale_boundary:"elapsed_time_at_least_caller_threshold",obligation_boundary:"due_strictly_before_as_of",
      coverage:"caller_asserted_relevant_history_only_never_inferred_from_empty_or_paginated_results",
      activity_basis:"actual_occurred_at_and_explicit_caller_kind_rules_not_provider_updated_at_or_note_text",
      action_basis:"caller_rule_priority_then_rule_id_suggestions_only",business_rules:rules},
    summary:{supplied_deals:reports.length,active_deals:reports.filter(d=>d.status==="active").length,
      stale_deals:reports.filter(d=>d.stale.status==="stale_on_supplied_coverage").length,
      possible_stale_deals:reports.filter(d=>d.stale.status==="possible_stale_incomplete_history").length,
      overdue_open_commitments:count("commitment","overdue_open"),overdue_open_follow_ups:count("follow_up","overdue_open"),
      overdue_generic_tasks:count("task","overdue_open"),overdue_unclassified:count("unclassified","overdue_open"),
      missed_cadence_follow_ups:reports.filter(d=>d.follow_up_cadence.status==="missed_follow_up_on_supplied_coverage").length,
      possible_missed_cadence:reports.filter(d=>d.follow_up_cadence.status==="possible_missed_follow_up_incomplete_history").length,
      late_completed_obligations:allObligations.filter(o=>o.status==="completed_late").length},
    orphan_activity_ids:all.filter(a=>!known.has(a.deal_id)).map(a=>a.activity_id),
    deals:reports};
}

const norm=s=>s.normalize("NFKC").toLowerCase().trim().replace(/\s+/gu," ");
const words=s=>norm(s).match(/[\p{L}\p{N}\p{M}]+/gu)?.join(" ")||"";
function literalPattern(phrase){
  if(!words(phrase))fail("empty_literal_phrase","classification_rules.phrases");
  const p=norm(phrase),characters=[...p],word=c=>/[\p{L}\p{N}\p{M}]/u.test(c);
  // Preserve punctuation in the caller's phrase (e.g. C++ is not C).
  const escaped=p.replace(/[\\^$.*+?()[\]{}|]/gu,"\\$&");
  return new RegExp((word(characters[0])?"(?<![\\p{L}\\p{N}\\p{M}])":"")+escaped+
    (word(characters.at(-1))?"(?![\\p{L}\\p{N}\\p{M}])":""),"u");
}
function feedback(args){
  const asOf=time(args.as_of,"as_of"),rules=args.classification_rules||[],deals=args.deals||[];
  unique(args.sources,s=>s.source_id,"sources.source_id");unique(rules,r=>r.rule_id,"classification_rules.rule_id");
  unique(deals,d=>d.deal_id,"deals.deal_id");
  const compiled=rules.map(r=>({...r,terms:r.phrases.map(p=>({p,pattern:literalPattern(p)}))}));
  const dealStatusMap=new Map(deals.map(d=>[d.deal_id,d.created_at!=null&&time(d.created_at,"deals.created_at")>asOf?"unknown":normalizedStatus(d.status)]));
  const groups=new Map(),unclassified=[],undated=[],future=[],sourcesWithoutText=[];
  for(const s of args.sources){
    const at=time(s.occurred_at,"sources.occurred_at");
    if(at!==null&&at>asOf){future.push(s.source_id);continue;}
    if(at===null)undated.push(s.source_id);
    if(!s.text)sourcesWithoutText.push(s.source_id);
    const matches=new Map();
    const entry=(category,label)=>{
      const key=json([category,norm(label)]);
      let row=matches.get(key);
      if(!row){row={key,category,label,variants:[],bases:[],quotes:[],literalQuotes:[],terms:[],rule_ids:[],missing:[],literal:false};matches.set(key,row);}
      row.variants.push(label);return row;
    };
    for(const l of s.labels||[]){
      const m=entry(l.category,l.label);m.bases.push("supplied_label");
      if(l.quote&&s.text&&s.text.includes(l.quote)){m.literal=true;m.quotes.push(l.quote);m.literalQuotes.push(l.quote);}
      else if(l.quote){m.missing.push(s.text?"supplied_quote_not_in_source_excerpt":"source_text_for_quote_not_supplied");m.quotes.push(l.quote);}
      else m.missing.push("literal_quote_not_supplied_for_label");
    }
    const normalizedText=s.text?norm(s.text):null;
    if(normalizedText)for(const r of compiled){
      const terms=r.terms.filter(t=>t.pattern.test(normalizedText)).map(t=>t.p);
      if(!terms.length)continue;
      const m=entry(r.category,r.label);m.bases.push("caller_literal_rule");m.literal=true;m.terms.push(...terms);m.rule_ids.push(r.rule_id);
    }
    if(!matches.size){unclassified.push(s.source_id);continue;}
    for(const m of matches.values()){
      const dstatus=s.deal_id?dealStatusMap.get(s.deal_id)??"unknown":"unknown";
      if(!s.deal_id)m.missing.push("deal_id_not_supplied");
      if(s.deal_id&&!dealStatusMap.has(s.deal_id))m.missing.push("deal_metadata_not_supplied");
      if(at===null)m.missing.push("source_time_not_supplied");
      if(m.category==="loss_reason"&&dstatus!=="lost")m.missing.push("closed_lost_status_not_established");
      const witness={source_id:s.source_id,deal_id:s.deal_id??null,activity_id:s.activity_id??null,source_tool:s.source_tool??null,
        occurred_at:iso(at),time_status:at===null?"undated_supplied":"on_or_before_as_of",
        classification_bases:uniq(m.bases),rule_ids:uniq(m.rule_ids),supplied_quotes:uniq(m.quotes),matched_source_quotes:uniq(m.literalQuotes),
        matched_literal_phrases:uniq(m.terms),evidence_status:m.literal?"literal_support_in_supplied_text":"label_only_missing_literal_support",
        text_truncated:s.text_truncated===true,deal_status:dstatus,missing_evidence:uniq(m.missing)};
      const group=groups.get(m.key)||{category:m.category,label:m.label,label_variants:[],evidence:[]};
      group.label_variants.push(...m.variants);group.evidence.push(witness);groups.set(m.key,group);
    }
  }
  const rows=[...groups.values()].map(g=>({
    category:g.category,label:g.label,label_variants:uniq(g.label_variants),
    source_count:g.evidence.length,source_ids:g.evidence.map(e=>e.source_id),
    deal_ids:uniq(g.evidence.map(e=>e.deal_id).filter(v=>v!==null)),
    distinct_deal_count:uniq(g.evidence.map(e=>e.deal_id).filter(v=>v!==null)).length,
    dated_source_count:g.evidence.filter(e=>e.time_status==="on_or_before_as_of").length,
    literal_support_count:g.evidence.filter(e=>e.evidence_status==="literal_support_in_supplied_text").length,
    label_only_source_ids:g.evidence.filter(e=>e.evidence_status==="label_only_missing_literal_support").map(e=>e.source_id),
    undated_source_ids:g.evidence.filter(e=>e.time_status==="undated_supplied").map(e=>e.source_id),
    supplied_lost_deal_ids:g.category==="loss_reason"?uniq(g.evidence.filter(e=>e.deal_status==="lost").map(e=>e.deal_id)):[],
    evidence:g.evidence
  })).sort((a,b)=>cmp(a.category,b.category)||b.source_count-a.source_count||cmp(norm(a.label),norm(b.label)));
  return {status:rows.length?"aggregation_from_supplied_records":"insufficient_classified_evidence",
    provider_status:"not_configured",provider_status_scope:"offline_module_does_not_query_or_verify_provider_connection",
    as_of:iso(asOf),assumptions:{classification:"supplied_labels_or_caller_literal_phrase_rules_not_semantic_inference",
      counting:"distinct_source_per_category_normalized_label_not_mentions_or_verified_customers",
      time_basis:"future_sources_excluded_undated_supplied_sources_counted_separately",
      loss_basis:"lost_status_only_if_explicitly_supplied",classification_rules:rules},
    supplied_source_count:args.sources.length,future_source_ids:future,undated_source_ids:undated,
    missing_text_source_ids:sourcesWithoutText,unclassified_source_ids:unclassified,groups:rows};
}

/**
 * Optional pure consumer for ALREADY supplied results of the existing
 * PR35/R7 Kommo reads. The caller must obtain them through the current
 * authorized tools/list/call path; this function never performs or verifies
 * that read. It deliberately does not infer a complete paginated history,
 * actual contact/completion from updated_at, or semantic task categories.
 */
export function normalizeSuppliedKommoRead(operation,result){
  if(!object(result)||result.provider!=="kommo")fail("invalid_supplied_kommo_result","result.provider");
  const id=(v,field)=>{
    if(typeof v!=="string"||!/^[1-9]\d{0,18}$/.test(v)||BigInt(v)>9223372036854775807n)
      fail("invalid_supplied_kommo_id",field);
    return v;
  };
  const lead=ref=>id(ref?.id,"lead_ref.id");
  const page=(name)=>{if(!Array.isArray(result[name]))fail("invalid_supplied_kommo_result","result."+name);return result[name];};
  const suppliedTime=(v,field)=>{if(v==null)return null;if(typeof v!=="number")fail("invalid_supplied_kommo_time",field);time(v,field);return v;};
  const textFields=r=>({...(typeof r.text==="string"&&r.text.trim()?{text:r.text}:{}),
    text_truncated:r.text_truncated===true});
  const dealFrom=(r,ref)=>{
    const deal_id=lead(ref);
    if(!object(r)||id(r.id,"lead.id")!==deal_id)fail("supplied_kommo_lead_mismatch","lead.id");
    return {deal_id,stage:r.status_id==null?null:id(r.status_id,"lead.status_id"),source_tool:operation};
  };
  const out={source_tool:operation,provider_status:"not_configured",
    provider_status_scope:"supplied_read_result_only_no_live_connection_check",
    history_coverage:"not_established_from_supplied_read_result",deals:[],activities:[],feedback_sources:[]};
  if(operation==="kommo_read_lead_status"){
    out.deals.push({deal_id:lead(result.lead_ref),stage:id(result.status?.id,"status.id"),source_tool:operation});
  }else if(operation==="kommo_read_lead"){
    out.deals.push(dealFrom(result.lead,result.lead_ref));
  }else if(operation==="kommo_list_leads"||operation==="kommo_list_contact_leads"){
    out.deals=page("leads").map(r=>dealFrom(r,r?.lead_ref));
  }else if(operation==="kommo_list_lead_tasks"){
    const deal_id=lead(result.lead_ref);
    out.activities=page("tasks").map(r=>{
      if(!object(r)||typeof r.is_completed!=="boolean")fail("invalid_supplied_kommo_result","tasks.is_completed");
      const source_id=id(r.id,"tasks.id");
      return {activity_id:"kommo-task:"+source_id,deal_id,source_id,source_tool:operation,
        kind:r.task_type_id==null?"kommo_task":"kommo_task_type:"+id(r.task_type_id,"tasks.task_type_id"),
        due_at:suppliedTime(r.complete_till,"tasks.complete_till"),state:r.is_completed?"completed":"open",...textFields(r)};
    });
  }else if(operation==="kommo_list_open_sales_tasks"){
    out.activities=page("tasks").map(r=>{
      if(!object(r)||r.task_ref?.entity!=="task")fail("invalid_supplied_kommo_result","tasks.task_ref");
      const source_id=id(r.task_ref.id,"tasks.task_ref.id");
      return {activity_id:"kommo-task:"+source_id,deal_id:lead(r.lead_ref),source_id,source_tool:operation,
        kind:"kommo_task",due_at:suppliedTime(r.complete_till,"tasks.complete_till"),state:"open",...textFields(r)};
    });
  }else if(operation==="kommo_list_lead_notes"){
    const deal_id=lead(result.lead_ref);
    out.feedback_sources=page("notes").map(r=>{
      if(!object(r))fail("invalid_supplied_kommo_result","notes");
      const source_id=id(r.id,"notes.id");
      return {source_id,deal_id,activity_id:"kommo-note:"+source_id,source_tool:operation,
        occurred_at:suppliedTime(r.created_at,"notes.created_at"),...textFields(r)};
    });
  }else fail("unsupported_supplied_kommo_read","operation");
  for(const d of out.deals)checked(dealSchema,d,"deal");
  for(const a of out.activities)checked(activitySchema,a,"activity");
  for(const s of out.feedback_sources)checked(feedbackSource,s,"feedback_source");
  return out;
}

function csvCell(value){
  let s=String(value??"");
  if(/^\s*[=+\-@]/u.test(s)||/^[\t\r\n]/u.test(s))s="'"+s;
  return '"'+s.replace(/"/gu,'""')+'"';
}
function csv(input,data){
  const columns=["record_type","as_of","deal_id","activity_id","source_id","stage","status","kind","occurred_at","due_at",
    "rule_id","priority","action_kind","action_label","category","label","source_count","literal_support_count","source_ids","missing_evidence","data_json"];
  const lines=[],add=(record_type,row={},payload=row)=>lines.push({record_type,...row,data_json:json(payload)});
  add("configuration",{as_of:data.as_of},{as_of:input.as_of,rules:input.rules??null,classification_rules:input.classification_rules??null});
  for(const d of input.deals||[])add("input_deal",d);
  for(const a of input.activities||[])add("input_activity",a);
  for(const s of input.sources||[])add("input_feedback_source",s);
  for(const d of data.deals||[]){
    add("stale_finding",{deal_id:d.deal_id,stage:d.stage,status:d.stale.status,source_ids:json(d.stale.source_ids),
      missing_evidence:json(d.stale.missing_evidence)},d.stale);
    add("follow_up_finding",{deal_id:d.deal_id,stage:d.stage,status:d.follow_up_cadence.status,source_ids:json(d.follow_up_cadence.source_ids),
      missing_evidence:json(d.follow_up_cadence.missing_evidence)},d.follow_up_cadence);
    for(const o of d.obligations)add("obligation_finding",{...o,kind:o.obligation_kind,missing_evidence:json(o.missing_evidence)},o);
    if(d.recommendation){
      for(const a of [d.recommendation.next_action,...d.recommendation.alternatives,...d.recommendation.blocked].filter(Boolean))
        add("action_suggestion",{deal_id:d.deal_id,status:a.reason??"suggestion_only",rule_id:a.rule_id,priority:a.priority,
          action_kind:a.action.kind,action_label:a.action.label,source_ids:json(a.source_ids)},a);
    }
  }
  for(const g of data.groups||[]){
    add("feedback_group",{category:g.category,label:g.label,source_count:g.source_count,literal_support_count:g.literal_support_count,
      source_ids:json(g.source_ids)},{...g,evidence:[]});
    for(const e of g.evidence)add("feedback_evidence",{...e,category:g.category,label:g.label,status:e.evidence_status,
      missing_evidence:json(e.missing_evidence)},e);
  }
  return [columns,...lines.map(r=>columns.map(k=>r[k]))].map(row=>row.map(csvCell).join(",")).join("\r\n")+"\r\n";
}
function artifact(name,input,hash,data,format){
  const raw=format==="json"?JSON.stringify(canonical({schema:SCHEMA,operation:name,input_sha256:hash,input,result:data}),null,2)+"\n":csv(input,data);
  const bytes=Buffer.from(raw,"utf8"),sha=digest(bytes);
  return {artifact:{file_name:"crm-deal-intelligence-"+sha.slice(0,12)+"."+format,media_type:format==="json"?"application/json":"text/csv",
    encoding:"base64",bytes:bytes.length,sha256:sha,content:bytes.toString("base64")},
    delivery:{tool:"files_write",arguments:{operation:"create",encoding:"base64"},content_from:"artifact.content",
      destination:"caller_selected_authorized_path",readback_tool:"files_read",expected_sha256:sha,write_performed:false},status:"export_bytes_prepared"};
}
export function executeCrmDealIntelligence(name,args){
  const descriptor=CRM_DEAL_INTELLIGENCE_DESCRIPTORS.find(d=>d.name===name);
  if(!descriptor)fail("unknown_operation","operation");
  if(Buffer.byteLength(json(args))>FRAME_BYTES-1024)fail("input_too_large","$");
  checked(descriptor.inputSchema,args);
  const {export_format,...input}=args,hash=digest(json(input));
  const data=name==="crm_feedback_analytics"?feedback(input):health(input,name==="crm_next_actions");
  const result=export_format?{...data,export:artifact(name,input,hash,data,export_format)}:data;
  const response={schema:SCHEMA,operation:name,requirement_ids:CRM_DEAL_INTELLIGENCE_REQUIREMENTS[name],input_sha256:hash,evidence:"provided_data_only",result};
  const wire={jsonrpc:"2.0",id:Number.MAX_SAFE_INTEGER,result:{content:[{type:"text",text:JSON.stringify(response)}]}};
  if(Buffer.byteLength(JSON.stringify(wire))+1024>FRAME_BYTES)fail("result_too_large","$");
  return response;
}
// Existing Core SDK raw shapes, registered only after its existing wrapper.
function zodSchema(z,s){
  if(s.anyOf)return z.union(s.anyOf.map(p=>zodSchema(z,p)));
  if(s.enum)return z.enum(s.enum);
  if(s.type==="null")return z.null();
  if(s.type==="boolean")return z.boolean();
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const member=zodSchema(z,p);return [k,s.required.includes(k)?member:member.optional()];
  }))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);if(s.pattern)v=v.regex(new RegExp(s.pattern,"u"));return v;}
  return z.number().int().min(s.minimum).max(s.maximum);
}
export function registerCrmDealIntelligencePort(s,{z,jsonText,appToolMeta}){
  for(const d of CRM_DEAL_INTELLIGENCE_DESCRIPTORS)s.registerTool(d.name,{title:d.title,description:d.description,
    inputSchema:zodSchema(z,d.inputSchema).shape,annotations:d.annotations,_meta:appToolMeta},async args=>{
    try{return jsonText(executeCrmDealIntelligence(d.name,args));}
    catch(error){const data=error instanceof DealError?{ok:false,error:error.code,field:error.field}:{ok:false,error:"crm_deal_failed"};
      return {isError:true,content:[{type:"text",text:JSON.stringify(data)}]};}
  });
}
