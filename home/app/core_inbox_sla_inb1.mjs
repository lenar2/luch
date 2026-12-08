/**
 * LUCH INB1 / F305,F307,F309. Supplied business calendar and support SLA.
 * No Inbox store, actual queue mutation, schedule, assignment or notification.
 */
import {
  str,id,stamp,sha,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,scope,instant,observed,iso,canonicalText,digest,artifact,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
const ref=str(512),MINUTE=60000;
const timeWindow=shape({start_at:stamp,end_at:stamp});
const interval=shape({start_at:stamp,end_at:stamp,kind:en("business","on_call"),source_ref:ref});
const holiday=shape({start_at:stamp,end_at:stamp,source_ref:ref});
const calendar=shape({
  account_ref:id,calendar_ref:id,responsible_ref:nullable(id),timezone:str(128),observed_at:stamp,
  coverage:en("complete","partial","unknown"),coverage_window:timeWindow,
  intervals:list(interval,1000),holidays:list(holiday,300),source_ref:ref
});
const metric=en("first_response","resolution");
const evidenceCoverage=en("complete","partial","unknown");
const policy=shape({
  policy_ref:id,metric,priority:integer(0,1000),tariff_ref:nullable(id),client_class:nullable(id),issue_type:nullable(id),
  target_minutes:integer(1,10080),clock:en("calendar","business"),
  calendar_ref:nullable(id),calendar_scope:en("team","assigned_responsible"),
  include_on_call:bool,allow_on_call_during_holidays:bool,source_ref:ref
});
const supportCase=shape({
  account_ref:id,thread_ref:id,received_at:stamp,tariff_ref:nullable(id),client_class:nullable(id),issue_type:nullable(id),
  responsible_ref:nullable(id),first_response_at:nullable(stamp),resolved_at:nullable(stamp),
  first_response_coverage:evidenceCoverage,resolution_coverage:evidenceCoverage,source_ref:ref
});
const slaRequest=shape({as_of:stamp,account_ref:id,policies:list(policy,100,1),calendars:list(calendar,100),cases:list(supportCase,500,1)});
const escalationRule=shape({
  escalation_rule_ref:id,policy_ref:id,minimum_overdue_clock_minutes:integer(0,10080),responsible_ref:nullable(id),source_ref:ref
});
const def=(name,title,description,fid,inputSchema)=>({name,title,description,inputSchema,annotations:READ_ONLY,requirements:[fid]});
export const INB1_SLA_DEFS=[
  def("inbox_business_availability_review","Review business and on-call availability",
    "Calculate exact supplied working-window union, holiday exclusions and known next availability for one calendar without inventing time outside its coverage.",
    "F309",shape({as_of:stamp,account_ref:id,calendar,requested_responsible_ref:nullable(id),query_window:timeWindow,include_on_call:bool,allow_on_call_during_holidays:bool})),
  def("inbox_sla_policy_review","Review support SLA against supplied policy",
    "Resolve explicit tariff/client/type policies and calculate supplied calendar or business-clock deadlines and breach evidence. No queue mutation.",
    "F305",slaRequest),
  def("inbox_sla_escalation_review","Prepare overdue SLA review recommendations",
    "Reuse the supplied SLA calculation for overdue unresolved cases and produce stable deduplicated escalation drafts. No assignment or notification.",
    "F307",shape({review:slaRequest,escalation_rules:list(escalationRule,100,1),already_escalated_draft_ids:list(sha,1000)}))
];
function windowOf(w,f){
  const start=instant(w.start_at,f+".start_at"),end=instant(w.end_at,f+".end_at");
  if(start>=end)fail("invalid_window",f);return {start,end};
}
function merge(xs){
  const out=[];
  for(const x of xs.slice().sort((a,b)=>a.start-b.start||a.end-b.end)){
    const last=out.at(-1);if(last&&x.start<=last.end)last.end=Math.max(last.end,x.end);
    else out.push({...x});
  }
  return out;
}
function subtract(xs,exclusions){
  let out=xs;
  for(const e of exclusions){
    const next=[];
    for(const x of out){
      if(e.end<=x.start||e.start>=x.end){next.push(x);continue;}
      if(e.start>x.start)next.push({start:x.start,end:Math.min(e.start,x.end)});
      if(e.end<x.end)next.push({start:Math.max(e.end,x.start),end:x.end});
    }
    out=next;
  }
  return out;
}
function clip(xs,start,end){return xs.map(x=>({start:Math.max(x.start,start),end:Math.min(x.end,end)})).filter(x=>x.end>x.start);}
function compile(c,a,now,label){
  scope(c,a,["account_ref"],label);observed(c.observed_at,now,label+".observed_at");
  try{new Intl.DateTimeFormat("en",{timeZone:c.timezone});}catch{fail("invalid_timezone",label+".timezone");}
  const coverage=windowOf(c.coverage_window,label+".coverage_window");
  const items=c.intervals.map((x,i)=>{
    const w=windowOf(x,label+".intervals["+i+"]");
    if(w.start<coverage.start||w.end>coverage.end)fail("interval_outside_coverage",label+".intervals");
    return {...w,kind:x.kind};
  });
  const holidays=c.holidays.map((x,i)=>windowOf(x,label+".holidays["+i+"]"));
  return {c,coverage,items,holidays:merge(holidays)};
}
function effective(comp,includeOnCall,allowHolidayOnCall){
  const work=comp.items.filter(x=>x.kind==="business").map(({start,end})=>({start,end}));
  const calls=comp.items.filter(x=>x.kind==="on_call").map(({start,end})=>({start,end}));
  return merge([...subtract(merge(work),comp.holidays),...(includeOnCall?(allowHolidayOnCall?merge(calls):subtract(merge(calls),comp.holidays)):[])]);
}
function exactCoverage(c,start,end){return c.c.coverage==="complete"&&start>=c.coverage.start&&end<=c.coverage.end;}
function elapsed(xs,start,end){return clip(xs,start,end).reduce((n,x)=>n+x.end-x.start,0);}
function dueFrom(xs,start,target){
  let remaining=target;
  for(const x of xs){
    const begin=Math.max(start,x.start);if(begin>=x.end)continue;
    const span=x.end-begin;if(span>=remaining)return begin+remaining;
    remaining-=span;
  }
  return null;
}
function availability(a){
  const now=instant(a.as_of,"as_of"),c=compile(a.calendar,a,now,"calendar");
  if(a.requested_responsible_ref!==c.c.responsible_ref)fail("calendar_responsible_scope_mismatch","requested_responsible_ref");
  const q=windowOf(a.query_window,"query_window"),xs=effective(c,a.include_on_call,a.allow_on_call_during_holidays);
  const intervals=clip(xs,q.start,q.end),measured=elapsed(xs,q.start,q.end),exact=exactCoverage(c,q.start,q.end);
  const startKnown=xs.some(x=>x.start<=q.start&&x.end>q.start);
  return {as_of:a.as_of,account_ref:a.account_ref,calendar_ref:c.c.calendar_ref,responsible_ref:c.c.responsible_ref,timezone:c.c.timezone,
    calendar_source_ref:c.c.source_ref,query_window:a.query_window,coverage_exact:exact,
    supplied_working_ms:measured,exact_working_ms:exact?measured:null,
    available_at_query_start:startKnown?true:exact?false:null,next_known_available_at:intervals.length?iso(intervals[0].start):null,
    effective_intervals:intervals.map(x=>({start_at:iso(x.start),end_at:iso(x.end)})),actual_availability_checked:false};
}
function policyMatches(p,c){return ["tariff_ref","client_class","issue_type"].every(k=>p[k]===null||p[k]===c[k]);}
const specificity=p=>["tariff_ref","client_class","issue_type"].filter(k=>p[k]!==null).length;
function sla(a){
  const now=instant(a.as_of,"as_of");unique(a.policies,p=>p.policy_ref,"policies");unique(a.cases,c=>c.thread_ref,"cases");
  unique(a.calendars,c=>canonicalText([c.calendar_ref,c.responsible_ref]),"calendars");
  const calendars=new Map(a.calendars.map((c,i)=>[canonicalText([c.calendar_ref,c.responsible_ref]),compile(c,a,now,"calendars["+i+"]")]));
  for(const p of a.policies)if((p.clock==="business")!==(p.calendar_ref!==null))fail("invalid_policy_calendar","policies."+p.policy_ref);
  const metrics=[...new Set(a.policies.map(p=>p.metric))],rows=[];
  for(const [i,c] of a.cases.entries()){
    const f="cases["+i+"]";scope(c,a,["account_ref"],f);const start=observed(c.received_at,now,f+".received_at");
    const times={first_response:c.first_response_at===null?null:observed(c.first_response_at,now,f+".first_response_at"),
      resolution:c.resolved_at===null?null:observed(c.resolved_at,now,f+".resolved_at")};
    for(const [k,v] of Object.entries(times))if(v!==null&&v<start)fail("completion_before_receipt",f+"."+k);
    for(const m of metrics){
      const base={thread_ref:c.thread_ref,metric:m,received_at:c.received_at,responsible_ref:c.responsible_ref,case_source_ref:c.source_ref};
      const applicable=a.policies.filter(p=>p.metric===m&&policyMatches(p,c)).sort((x,y)=>y.priority-x.priority||specificity(y)-specificity(x)||cmp(x.policy_ref,y.policy_ref));
      const p=applicable[0];
      if(!p){rows.push({...base,status:"policy_not_supplied",policy_ref:null});continue;}
      const ties=applicable.filter(x=>x.priority===p.priority&&specificity(x)===specificity(p));
      if(ties.length>1){rows.push({...base,status:"policy_conflict",policy_ref:null,candidate_policy_refs:ties.map(x=>x.policy_ref)});continue;}
      const complete=times[m],end=complete??now,target=p.target_minutes*MINUTE;
      const outcomeCoverage=m==="first_response"?c.first_response_coverage:c.resolution_coverage;
      const outcomeKnown=complete!==null||outcomeCoverage==="complete";
      let due=null,measured=null,exact=false,calendarSource=null;
      if(p.clock==="calendar"){due=start+target;measured=end-start;exact=true;}
      else{
        const responsible=p.calendar_scope==="assigned_responsible"?c.responsible_ref:null;
        const cal=p.calendar_scope==="assigned_responsible"&&responsible===null?null:calendars.get(canonicalText([p.calendar_ref,responsible]));
        if(cal){
          const xs=effective(cal,p.include_on_call,p.allow_on_call_during_holidays);
          measured=elapsed(xs,start,end);exact=exactCoverage(cal,start,end);calendarSource=cal.c.source_ref;
          if(cal.c.coverage==="complete"&&start>=cal.coverage.start&&start<=cal.coverage.end)due=dueFrom(xs,start,target);
        }
      }
      const lowerExcess=measured===null?null:Math.max(0,measured-target);
      let status;
      if(!outcomeKnown)status="completion_evidence_missing";
      else if(due!==null)status=complete!==null?(complete<=due?"met":"completed_late"):(now>due?"overdue":now===due?"due_now":"open_on_time");
      else if(measured!==null&&measured>target)status=complete!==null?"completed_late_lower_bound":"overdue_lower_bound";
      else if(exact&&complete!==null&&measured!==null&&measured<=target)status="met";
      else status=measured===null?"calendar_not_configured":"clock_coverage_unknown";
      rows.push({...base,policy_ref:p.policy_ref,policy_source_ref:p.source_ref,clock:p.clock,target_minutes:p.target_minutes,
        completion_at:complete===null?null:iso(complete),completion_coverage:outcomeCoverage,
        status,due_at:due===null?null:iso(due),calendar_source_ref:calendarSource,elapsed_clock_exact:exact,
        supplied_elapsed_clock_ms:measured,exact_elapsed_clock_ms:exact?measured:null,
        overdue_clock_lower_bound_ms:lowerExcess,exact_overdue_clock_ms:exact?lowerExcess:null});
    }
  }
  return {as_of:a.as_of,account_ref:a.account_ref,rows,provider_state_changed:false};
}
function escalation(a){
  const r=sla(a.review);unique(a.escalation_rules,x=>x.escalation_rule_ref,"escalation_rules");
  const prior=new Set(a.already_escalated_draft_ids),drafts=[];
  for(const item of r.rows){
    if(!["overdue","overdue_lower_bound"].includes(item.status))continue;
    for(const rule of a.escalation_rules.filter(x=>x.policy_ref===item.policy_ref)){
      const threshold=rule.minimum_overdue_clock_minutes*MINUTE;
      if(item.overdue_clock_lower_bound_ms===null||item.overdue_clock_lower_bound_ms<threshold)continue;
      const key=digest(canonicalText([r.account_ref,item.thread_ref,item.received_at,item.metric,item.policy_ref,rule.escalation_rule_ref]));
      drafts.push({draft_id:key,status:prior.has(key)?"previous_escalation_id_supplied":"draft_ready",
        thread_ref:item.thread_ref,metric:item.metric,policy_ref:item.policy_ref,case_source_ref:item.case_source_ref,
        rule_source_ref:rule.source_ref,due_at:item.due_at,overdue_clock_lower_bound_ms:item.overdue_clock_lower_bound_ms,
        suggested_responsible_ref:rule.responsible_ref??item.responsible_ref});
    }
  }
  const doc={schema:"luch.inbox-sla-escalation.v1",as_of:r.as_of,account_ref:r.account_ref,reviewed_milestones:r.rows.length,
    drafts,assignment_performed:false,notification_sent:false};
  return {...doc,artifact:artifact("luch-sla-escalation.json","application/json",doc)};
}
export const INB1_SLA_HANDLERS={inbox_business_availability_review:availability,inbox_sla_policy_review:sla,inbox_sla_escalation_review:escalation};
