// F371/F372: analyze caller-supplied learning events. No provider reads, grades,
// access/certificate decisions, personal profiling, message sends or writes.
const str=(max=80)=>({type:"string",minLength:1,maxLength:max});
const id={...str(),pattern:"^[A-Za-z0-9_-]+$"};
const date={...str(10),pattern:"^\\d{4}-\\d{2}-\\d{2}$"};
const en=(...v)=>({type:"string",enum:v});
const integer=(min,max)=>({type:"integer",minimum:min,maximum:max});
const array=(items,max,min=0)=>({type:"array",items,minItems:min,maxItems:max});
const shape=(properties,required=Object.keys(properties))=>({type:"object",properties,required,additionalProperties:false});
const coverage=shape({source_id:id,start:date,end_inclusive:date,complete:{type:"boolean"}});
const actions=["lesson_opened","lesson_completed","lesson_reopened","assignment_submitted","assignment_accepted",
  "assignment_returned","program_completed","program_reopened"];
const event=shape({id,date,course_id:id,learner_ref:id,item_id:id,action:en(...actions),actor:en("learner","instructor","system","unknown")});
const learner=shape({learner_ref:id,enrolled_on:date,coverage,events:array(event,200)});
const course=shape({id,revision_id:id,source_id:id,curriculum_complete:{type:"boolean"},
  required_items:array(shape({id,kind:en("lesson","assignment")}),60)});
const progressSchema=shape({as_of:date,course,learners:array(learner,30,1)});
const inactivitySchema=shape({as_of:date,course_id:id,inactive_days:integer(1,365),learners:array(learner,30,1)});
const annotations={readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const GETCOURSE_LEARNING_DESCRIPTORS=[
  {name:"getcourse_learning_progress",title:"Summarize observed course progress",
    description:"Calculate latest supplied evidence for required lessons, assignments and program completion. No grades, eligibility decision, or inferred certificate.",inputSchema:progressSchema,annotations},
  {name:"getcourse_learning_inactivity_review",title:"Review observed learning activity",
    description:"Find learners with no observed activity in a fully covered requested window. Draft generic human support suggestions only; not a prediction, profile or outreach.",inputSchema:inactivitySchema,annotations}
];
export const GETCOURSE_LEARNING_NAMES=GETCOURSE_LEARNING_DESCRIPTORS.map(d=>d.name);
export const GETCOURSE_LEARNING_REQUIREMENTS={getcourse_learning_progress:["F371"],getcourse_learning_inactivity_review:["F372"]};
export const GETCOURSE_LEARNING_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",requirements:["F371","F372"]};
// Append-only hints for the existing shared skill-registry owner; never grant tools.
export const GETCOURSE_LEARNING_INTENT_HINTS=["прогресс ученика","неактивных учеников"];
class InputError extends Error{constructor(code,field){super(code);this.code=code;this.field=field;}}
const fail=(code,field)=>{throw new InputError(code,field);};
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
function validate(s,v,p="$"){
  if(s.enum){if(!s.enum.includes(v))fail("invalid_argument",p);return;}
  switch(s.type){
    case "string":if(typeof v!=="string"||!v.trim()||v.length>s.maxLength||(s.pattern&&!new RegExp(s.pattern,"u").test(v)))fail("invalid_argument",p);return;
    case "integer":if(!Number.isSafeInteger(v)||v<s.minimum||v>s.maximum)fail("invalid_argument",p);return;
    case "boolean":if(typeof v!=="boolean")fail("invalid_argument",p);return;
    case "object":
      if(v===null||typeof v!=="object"||Array.isArray(v))fail("invalid_argument",p);
      for(const k of Object.keys(v))if(!own(s.properties,k))fail("unknown_argument",p);
      for(const k of s.required)if(!own(v,k))fail("missing_argument",p+"."+k);
      for(const k of Object.keys(s.properties))if(own(v,k))validate(s.properties[k],v[k],p+"."+k);
      return;
    case "array":
      if(!Array.isArray(v)||v.length<s.minItems||v.length>s.maxItems)fail("invalid_argument",p);
      v.forEach((x,i)=>validate(s.items,x,p+"["+i+"]"));return;
    default:fail("invalid_schema",p);
  }
}
const DAY=86400000;
function day(value,field){
  const parsed=Date.parse(value+"T00:00:00Z");
  if(value.startsWith("0000")||!Number.isFinite(parsed)||new Date(parsed).toISOString().slice(0,10)!==value)fail("invalid_date",field);
  return parsed;
}
const iso=t=>new Date(t).toISOString().slice(0,10);
function unique(items,key,p){
  const seen=new Set();for(const x of items){const k=key(x);if(seen.has(k))fail("duplicate_id",p);seen.add(k);}
}
const kind=a=>a.startsWith("lesson_")?"lesson":a.startsWith("assignment_")?"assignment":"program";
const activityActions=new Set(["lesson_opened","lesson_completed","assignment_submitted"]);
function normalizeLearner(l,courseId,asOf){
  const p="learners."+l.learner_ref;
  const enrolled=day(l.enrolled_on,p+".enrolled_on"),start=day(l.coverage.start,p+".coverage.start"),end=day(l.coverage.end_inclusive,p+".coverage.end_inclusive");
  if(enrolled>asOf||start>end||end>asOf)fail("invalid_window",p);
  const byId=new Map();
  for(const e of l.events){
    if(e.course_id!==courseId||e.learner_ref!==l.learner_ref)fail("scope_mismatch",p+".events");
    const time=day(e.date,p+".events."+e.id+".date");
    if(time<enrolled||time>asOf)fail("event_outside_enrollment",p+".events."+e.id);
    if(kind(e.action)==="program"&&e.item_id!==courseId)fail("scope_mismatch",p+".events."+e.id);
    const key=JSON.stringify([e.id,e.date,e.course_id,e.learner_ref,e.item_id,e.action,e.actor]);
    if(byId.has(e.id)){
      if(byId.get(e.id).key!==key)fail("conflicting_event_id",p+".events."+e.id);
      continue;
    }
    byId.set(e.id,{key,event:e,time});
  }
  const events=[...byId.values()].map(({event,time})=>({...event,time}));
  const completeFrom=t=>l.coverage.complete&&start<=t&&end>=asOf;
  return {learner_ref:l.learner_ref,enrolled,events,completeFrom,coverage:l.coverage,duplicates:l.events.length-events.length};
}
function learners(input,courseId,asOf){
  unique(input,x=>x.learner_ref,"learners");
  if(input.reduce((n,x)=>n+x.events.length,0)>4000)fail("too_many_events","learners");
  return input.map(l=>normalizeLearner(l,courseId,asOf));
}
function latest(events,complete){
  if(!events.length)return {state:complete?"not_observed":"unknown",date:null,event_ids:[]};
  const t=Math.max(...events.map(e=>e.time)),last=events.filter(e=>e.time===t);
  const actions=new Set(last.map(e=>e.action));
  // Calendar-date precision cannot order two different states on the same day.
  return {state:actions.size===1?[...actions][0]:"ambiguous_same_day",date:iso(t),event_ids:last.map(e=>e.id).sort()};
}
function progressReport({as_of,course,learners:input}){
  const asOf=day(as_of,"as_of");
  unique(course.required_items,x=>x.kind+":"+x.id,"course.required_items");
  const scope=new Set(course.required_items.map(x=>x.kind+":"+x.id));
  const rows=learners(input,course.id,asOf).map(l=>{
    const complete=l.completeFrom(l.enrolled);
    const items=course.required_items.map(i=>{
      const stateEvents=l.events.filter(e=>kind(e.action)===i.kind&&e.item_id===i.id&&e.action!=="lesson_opened");
      const record=latest(stateEvents,complete);
      return {...i,...record,observed_complete:record.state==="lesson_completed"||record.state==="assignment_accepted"};
    });
    const completed=items.filter(i=>i.observed_complete).length;
    const unresolved=items.filter(i=>i.state==="unknown"||i.state==="ambiguous_same_day").length;
    const program=latest(l.events.filter(e=>kind(e.action)==="program"),complete);
    return {learner_ref:l.learner_ref,source_id:l.coverage.source_id,coverage:l.coverage,
      full_enrollment_coverage:complete,required_items:items,observed_complete_items:completed,
      supplied_required_items:items.length,unresolved_items:unresolved,
      observed_completion_fraction:items.length?completed/items.length:null,
      full_curriculum_and_event_coverage:course.curriculum_complete&&complete,
      program_completion_evidence:program,duplicate_events_ignored:l.duplicates,
      non_required_events:l.events.filter(e=>kind(e.action)!=="program"&&!scope.has(kind(e.action)+":"+e.item_id)).length};
  });
  return {course_id:course.id,curriculum_revision_id:course.revision_id,curriculum_source_id:course.source_id,
    as_of,learners:rows,interpretation:"Latest supplied evidence only. A complete item list does not imply program completion, qualification, or eligibility. Missing/partial coverage and same-day conflicts stay explicit."};
}
function inactivityReport({as_of,course_id,inactive_days,learners:input}){
  const asOf=day(as_of,"as_of"),from=asOf-(inactive_days-1)*DAY;
  if(from<day("0001-01-01","as_of"))fail("invalid_window","inactive_days");
  const rows=learners(input,course_id,asOf).map(l=>{
    const activity=l.events.filter(e=>e.actor==="learner"&&activityActions.has(e.action));
    const last=activity.length?Math.max(...activity.map(e=>e.time)):null;
    const recent=activity.filter(e=>e.time>=from).length;
    const ambiguousActivity=l.events.some(e=>e.time>=from&&e.actor==="unknown"&&activityActions.has(e.action));
    let status;
    if(recent)status="activity_observed";
    else if(l.enrolled>from)status="insufficient_enrollment_history";
    else if(!l.completeFrom(from)||ambiguousActivity)status="insufficient_evidence";
    else status="no_activity_observed_in_covered_window";
    return {learner_ref:l.learner_ref,source_id:l.coverage.source_id,coverage:l.coverage,status,
      last_observed_activity_on:last===null?null:iso(last),
      last_observed_activity_event_ids:last===null?[]:activity.filter(e=>e.time===last).map(e=>e.id).sort(),
      covered_requested_window:l.completeFrom(from),recent_observed_activity_events:recent,
      unknown_actor_activity_in_window:ambiguousActivity,
      support_review_suggestion:status==="no_activity_observed_in_covered_window"
        ?"Offer a voluntary check-in and ask whether access, schedule, or materials could be made easier; no contact is made.":null};
  });
  return {course_id,as_of,window:{start:iso(from),end_inclusive:as_of,days:inactive_days},learners:rows,
    counts:Object.fromEntries(["activity_observed","insufficient_enrollment_history","insufficient_evidence","no_activity_observed_in_covered_window"].map(s=>[s,rows.filter(r=>r.status===s).length])),
    interpretation:"Only explicit learner-origin events count as activity. This is observed inactivity, not motivation, dropout probability, or an instruction to contact or penalize anyone."};
}
export function executeGetcourseLearning(name,args){
  const d=GETCOURSE_LEARNING_DESCRIPTORS.find(x=>x.name===name);
  if(!d)return {ok:false,error:"unknown_getcourse_learning_tool"};
  try{
    validate(d.inputSchema,args);
    const result=name==="getcourse_learning_progress"?progressReport(args):inactivityReport(args);
    const response={ok:true,evidence:"provided_data_only",provider_action:"none",result};
    if(Buffer.byteLength(JSON.stringify(response),"utf8")>480*1024)return {ok:false,error:"result_too_large",field:"learners"};
    return response;
  }catch(e){if(e instanceof InputError)return {ok:false,error:e.code,field:e.field};throw e;}
}
function zodSchema(z,s){
  if(s.enum)return z.enum(s.enum);
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const v=zodSchema(z,p);return [k,s.required.includes(k)?v:v.optional()];}))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
  if(s.type==="boolean")return z.boolean();
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);return s.pattern?v.regex(new RegExp(s.pattern,"u")):v;}
  return z.number().int().min(s.minimum).max(s.maximum);
}
export function registerGetcourseLearningPort(s,{z,jsonText,appToolMeta}){
  for(const d of GETCOURSE_LEARNING_DESCRIPTORS)s.registerTool(d.name,{title:d.title,description:d.description,
    inputSchema:zodSchema(z,d.inputSchema).shape,annotations:d.annotations,_meta:appToolMeta},async args=>{
    const result=executeGetcourseLearning(d.name,args);
    return result.ok?jsonText(result):{isError:true,content:[{type:"text",text:JSON.stringify(result)}]};
  });
}
