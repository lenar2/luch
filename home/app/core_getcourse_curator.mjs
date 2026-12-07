// F373/F374: supplied school-support queue and editable criterion feedback drafts.
// No provider reads, assignment changes, grading, eligibility decisions or messages.
const str=(max=160)=>({type:"string",minLength:1,maxLength:max});
const id={...str(80),pattern:"^[A-Za-z0-9_-]+$"};
const time={...str(20),pattern:"^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z$"};
const en=(...v)=>({type:"string",enum:v});
const integer=(min,max)=>({type:"integer",minimum:min,maximum:max});
const nullable=x=>({anyOf:[x,{type:"null"}]});
const list=(items,max,min=0)=>({type:"array",items,minItems:min,maxItems:max});
const shape=(properties,required=Object.keys(properties))=>({type:"object",properties,required,additionalProperties:false});
const category=en("feedback","question","access","other");
const task=shape({task_id:id,course_id:id,source_id:id,observed_at:time,created_at:time,
  response_due_at:nullable(time),status:en("open","in_progress","waiting_learner","resolved","cancelled"),
  curator_id:nullable(id),category,estimated_remaining_minutes:nullable(integer(0,10080))});
const curator=shape({curator_id:id,course_id:id,source_id:id,observed_at:time,
  capacity_window_start:time,capacity_window_end:time,capacity_minutes:nullable(integer(0,10080)),
  eligible_categories:list(category,4)});
const queueSchema=shape({course_id:id,as_of:time,planning_window_end:time,queue_source_id:id,
  complete_active_queue:{type:"boolean"},complete_curator_roster:{type:"boolean"},
  tasks:list(task,300),curators:list(curator,100)});
const rubric=shape({revision_id:id,source_id:id,criteria:list(shape({id,label:str(200),expectation:str(1500)}),30,1)});
const observation=shape({id,course_id:id,assignment_id:id,submission_id:id,learner_ref:id,rubric_revision_id:id,
  criterion_id:id,reviewer_source_id:id,kind:en("strength","improvement","clarification"),
  excerpt:str(1500),comment:str(1000),next_step:nullable(str(1000))});
const feedbackSchema=shape({course_id:id,assignment_id:id,submission_id:id,learner_ref:id,
  language:en("ru","en"),submission_text:str(48000),rubric,observations:list(observation,90)});
const annotations={readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const GETCOURSE_CURATOR_DESCRIPTORS=[
  {name:"getcourse_curator_queue_review",title:"Review school curator tasks and response deadlines",
    description:"Calculate supplied course-scoped response deadlines, active/held queue and curator workload against explicit matching capacity windows. Return capacity inputs for an existing allocator; never assign tasks or score curators.",
    inputSchema:queueSchema,annotations},
  {name:"getcourse_assignment_feedback_draft",title:"Prepare criterion-based feedback for curator review",
    description:"Compose editable feedback from supplied rubric, reviewer observations and exact excerpts of one submission. Untouched criteria remain unreviewed. No autonomous grade, certification, or message.",
    inputSchema:feedbackSchema,annotations}
];
export const GETCOURSE_CURATOR_NAMES=GETCOURSE_CURATOR_DESCRIPTORS.map(d=>d.name);
export const GETCOURSE_CURATOR_REQUIREMENTS={getcourse_curator_queue_review:["F373"],getcourse_assignment_feedback_draft:["F374"]};
export const GETCOURSE_CURATOR_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",requirements:["F373","F374"]};
export const GETCOURSE_CURATOR_INTENT_HINTS=["нагрузка кураторов","нагрузку кураторов","очередь задач кураторов","обратная связь по заданию","обратную связь по заданию","curator workload","assignment feedback"];
class InputError extends Error{constructor(code,field){super(code);this.code=code;this.field=field;}}
const fail=(code,field)=>{throw new InputError(code,field);};
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
function validate(s,v,p="$"){
  if(s.anyOf){for(const x of s.anyOf){try{validate(x,v,p);return;}catch(e){if(!(e instanceof InputError))throw e;}}fail("invalid_argument",p);}
  if(s.enum){if(!s.enum.includes(v))fail("invalid_argument",p);return;}
  switch(s.type){
    case "null":if(v!==null)fail("invalid_argument",p);return;
    case "string":if(typeof v!=="string"||!v.trim()||v.length>s.maxLength||/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/u.test(v)||(s.pattern&&!new RegExp(s.pattern,"u").test(v)))fail("invalid_argument",p);return;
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
const MIN=60000;
const iso=t=>new Date(t).toISOString().replace(".000Z","Z");
function instant(value,field){
  const parsed=Date.parse(value);if(value.startsWith("0000")||!Number.isFinite(parsed)||iso(parsed)!==value)fail("invalid_timestamp",field);return parsed;
}
function unique(items,key,p){
  const seen=new Set();for(const x of items){const k=key(x);if(seen.has(k))fail("duplicate_id",p);seen.add(k);}
}
const active=x=>x.status==="open"||x.status==="in_progress";
const cmp=(a,b)=>a<b?-1:a>b?1:0;
const effort=tasks=>({known_minutes:tasks.reduce((n,t)=>n+(t.estimated_remaining_minutes??0),0),
  unknown_estimate_count:tasks.filter(t=>t.estimated_remaining_minutes===null).length});
function queueReview(input){
  const asOf=instant(input.as_of,"as_of"),end=instant(input.planning_window_end,"planning_window_end");
  if(end<=asOf||end-asOf>7*24*60*MIN)fail("invalid_planning_window","planning_window_end");
  unique(input.tasks,t=>t.task_id,"tasks");unique(input.curators,c=>c.curator_id,"curators");
  const taskRows=input.tasks.map(t=>{
    const p="tasks."+t.task_id;
    if(t.course_id!==input.course_id)fail("course_scope_mismatch",p);
    const observed=instant(t.observed_at,p+".observed_at"),created=instant(t.created_at,p+".created_at");
    const due=t.response_due_at===null?null:instant(t.response_due_at,p+".response_due_at");
    if(created>observed||observed>asOf||due!==null&&due<created)fail("invalid_task_times",p);
    let response_state;
    if(!active(t))response_state=t.status==="waiting_learner"?"held_waiting_learner":"closed";
    else if(due===null)response_state="deadline_unknown";
    else if(due<asOf)response_state="overdue";
    else if(due===asOf)response_state="due_now";
    else if(due<=end)response_state="due_in_window";
    else response_state="due_later";
    return {...t,response_state,overdue_minutes:response_state==="overdue"?Math.ceil((asOf-due)/MIN):null,_due:due};
  });
  const activeRows=taskRows.filter(active);
  const curatorRows=input.curators.map(c=>{
    const p="curators."+c.curator_id;
    if(c.course_id!==input.course_id)fail("course_scope_mismatch",p);
    if(instant(c.observed_at,p+".observed_at")>asOf)fail("future_evidence",p);
    const from=instant(c.capacity_window_start,p+".capacity_window_start"),through=instant(c.capacity_window_end,p+".capacity_window_end");
    if(through<=from)fail("invalid_capacity_window",p);
    if(c.capacity_minutes!==null&&c.capacity_minutes>Math.floor((through-from)/MIN))fail("capacity_exceeds_window",p);
    unique(c.eligible_categories,x=>x,p+".eligible_categories");
    const rows=activeRows.filter(t=>t.curator_id===c.curator_id),e=effort(rows);
    const matchingWindow=from===asOf&&through===end;
    const usable=matchingWindow?c.capacity_minutes:null;
    const exact=input.complete_active_queue&&e.unknown_estimate_count===0&&usable!==null;
    return {curator_id:c.curator_id,source_id:c.source_id,active_task_count:rows.length,
      assigned_effort:e,capacity_minutes:usable,capacity_window_matches:matchingWindow,
      known_backlog_over_capacity_minutes:usable===null?null:Math.max(0,e.known_minutes-usable),
      remaining_capacity_if_all_active_backlog_processed:exact?Math.max(0,usable-e.known_minutes):null,
      remaining_capacity_evidence:exact?"supplied_complete_queue_and_exact_capacity_window":"insufficient_evidence",
      eligible_categories:c.eligible_categories,
      overdue_task_ids:rows.filter(t=>t.response_state==="overdue").map(t=>t.task_id).sort(cmp)};
  }).sort((a,b)=>cmp(a.curator_id,b.curator_id));
  const roster=new Set(curatorRows.map(c=>c.curator_id));
  const unassigned=activeRows.filter(t=>t.curator_id===null);
  const offRoster=activeRows.filter(t=>t.curator_id!==null&&!roster.has(t.curator_id));
  const ordered=[...activeRows].sort((a,b)=>(a._due??Infinity)-(b._due??Infinity)||cmp(a.created_at,b.created_at)||cmp(a.task_id,b.task_id));
  const eligibleCurators=curatorRows.filter(c=>c.remaining_capacity_if_all_active_backlog_processed!==null);
  const allocationInputs=unassigned.map(t=>({task_id:t.task_id,source_id:t.source_id,category:t.category,
    required_minutes:t.estimated_remaining_minutes,due_at:t.response_due_at,
    capacity_candidates:t.estimated_remaining_minutes===null?[]:eligibleCurators.filter(c=>c.eligible_categories.includes(t.category)&&c.remaining_capacity_if_all_active_backlog_processed>=t.estimated_remaining_minutes).map(c=>c.curator_id),
    status:t.estimated_remaining_minutes===null?"estimate_needed":!input.complete_active_queue?"queue_coverage_needed":!input.complete_curator_roster?"partial_roster_review":"review_in_existing_allocator"}));
  const rows=ordered.map(({_due,...r})=>r);
  return {course_id:input.course_id,as_of:input.as_of,planning_window_end:input.planning_window_end,
    source_id:input.queue_source_id,complete_active_queue:input.complete_active_queue,complete_curator_roster:input.complete_curator_roster,
    counts:{active:rows.length,held_waiting_learner:taskRows.filter(t=>t.status==="waiting_learner").length,
      closed:taskRows.filter(t=>t.status==="resolved"||t.status==="cancelled").length,overdue:rows.filter(t=>t.response_state==="overdue").length,
      due_now:rows.filter(t=>t.response_state==="due_now").length,deadline_unknown:rows.filter(t=>t.response_state==="deadline_unknown").length,
      unassigned:unassigned.length,owner_not_in_supplied_roster:offRoster.length},
    active_queue:rows,unassigned_effort:effort(unassigned),curator_workload:curatorRows,
    owner_not_in_supplied_roster_task_ids:offRoster.map(t=>t.task_id).sort(cmp),
    allocation_review_inputs:allocationInputs,assignment_status:"not_assigned",
    interpretation:"Observed queue facts only. Remaining capacity is a supplied-window scenario after all active backlog, not a calendar booking. Candidate lists are independent and cannot be summed or treated as assignments; use the existing allocator/curator review for joint distribution. Held tasks are not treated as active response commitments; missing estimates, roster or queue coverage are not zero."};
}
function feedbackDraft(input){
  unique(input.rubric.criteria,c=>c.id,"rubric.criteria");unique(input.observations,o=>o.id,"observations");
  const criteria=new Map(input.rubric.criteria.map(c=>[c.id,c]));
  for(const o of input.observations){
    const p="observations."+o.id;
    if(o.course_id!==input.course_id||o.assignment_id!==input.assignment_id||o.submission_id!==input.submission_id||
      o.learner_ref!==input.learner_ref||o.rubric_revision_id!==input.rubric.revision_id)fail("observation_scope_mismatch",p);
    if(!criteria.has(o.criterion_id))fail("unknown_criterion",p);
    const match=input.submission_text.indexOf(o.excerpt);
    if(match<0)fail("excerpt_not_in_submission",p+".excerpt");
    if(input.submission_text.indexOf(o.excerpt,match+1)>=0)fail("ambiguous_excerpt",p+".excerpt");
  }
  const ru=input.language==="ru";
  const kindLabels=ru?{strength:"Сильная сторона",improvement:"Что можно улучшить",clarification:"Что стоит уточнить"}:
    {strength:"Strength",improvement:"What to improve",clarification:"What to clarify"};
  const rows=input.rubric.criteria.map(c=>{
    const notes=input.observations.filter(o=>o.criterion_id===c.id).map(o=>({id:o.id,reviewer_source_id:o.reviewer_source_id,
      kind:o.kind,excerpt:o.excerpt,excerpt_start_utf16:input.submission_text.indexOf(o.excerpt),
      comment:o.comment,next_step:o.next_step}));
    return {criterion_id:c.id,label:c.label,expectation:c.expectation,status:notes.length?"reviewer_observations_supplied":"not_reviewed",observations:notes};
  });
  const chunks=[ru?"Черновик обратной связи для проверки куратором":"Feedback draft for curator review"];
  for(const row of rows){
    chunks.push("",row.label,ru?"Критерий: "+row.expectation:"Criterion: "+row.expectation);
    if(!row.observations.length){chunks.push(ru?"По этому критерию пока нет проверенных наблюдений.":"No reviewer observation has been supplied for this criterion.");continue;}
    for(const o of row.observations){
      chunks.push(kindLabels[o.kind]+": "+o.comment,ru?"Фрагмент работы: «"+o.excerpt+"»":'Submission excerpt: "'+o.excerpt+'"');
      if(o.next_step)chunks.push((ru?"Следующий шаг: ":"Next step: ")+o.next_step);
    }
  }
  return {course_id:input.course_id,assignment_id:input.assignment_id,submission_id:input.submission_id,learner_ref:input.learner_ref,
    rubric_revision_id:input.rubric.revision_id,rubric_source_id:input.rubric.source_id,criteria:rows,
    reviewed_criteria:rows.filter(r=>r.status==="reviewer_observations_supplied").length,
    total_criteria:rows.length,artifact:{filename:"assignment-feedback.txt",mime_type:"text/plain; charset=utf-8",text:chunks.join("\n")},
    status:"draft_for_curator_review",interpretation:"Exact excerpts and caller-supplied reviewer comments only. No grade, pass/fail, qualification or policy decision. Curator review and any delivery remain separate."};
}
export function executeGetcourseCurator(name,args){
  const d=GETCOURSE_CURATOR_DESCRIPTORS.find(x=>x.name===name);
  if(!d)return {ok:false,error:"unknown_getcourse_curator_tool"};
  try{
    validate(d.inputSchema,args);
    const result=name==="getcourse_curator_queue_review"?queueReview(args):feedbackDraft(args);
    const response={ok:true,evidence:"provided_data_only",provider_action:"none",result};
    if(Buffer.byteLength(JSON.stringify(response),"utf8")>480*1024)return {ok:false,error:"result_too_large"};
    return response;
  }catch(e){if(e instanceof InputError)return {ok:false,error:e.code,field:e.field};throw e;}
}
function zodSchema(z,s){
  if(s.anyOf)return z.union(s.anyOf.map(p=>zodSchema(z,p)));
  if(s.enum)return z.enum(s.enum);
  if(s.type==="null")return z.null();
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const v=zodSchema(z,p);return [k,s.required.includes(k)?v:v.optional()];}))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
  if(s.type==="boolean")return z.boolean();
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);return s.pattern?v.regex(new RegExp(s.pattern,"u")):v;}
  return z.number().int().min(s.minimum).max(s.maximum);
}
export function registerGetcourseCuratorPort(s,{z,jsonText,appToolMeta}){
  for(const d of GETCOURSE_CURATOR_DESCRIPTORS)s.registerTool(d.name,{title:d.title,description:d.description,
    inputSchema:zodSchema(z,d.inputSchema).shape,annotations:d.annotations,_meta:appToolMeta},async args=>{
    const result=executeGetcourseCurator(d.name,args);
    return result.ok?jsonText(result):{isError:true,content:[{type:"text",text:JSON.stringify(result)}]};
  });
}
