/**
 * LUCH KNOW1 / F430–F431. Portable ordinary task-method cards.
 * The card is descriptive data, not a runnable workflow or a runtime skill.
 * No source values, account records, executable commands or external actions.
 */
import {
  str,id,stamp,sha,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,instant,observed,scope,canonicalText,digest,artifact,suppliedHttps,
  fail,cmp,executeSupplied
} from "./core_getcourse_supplied_data.mjs";

export const ordinaryTaskKind=en("document_outline","meeting_summary","content_review",
  "budget_summary","table_analysis","research_summary","project_status_report");
const ordinaryStep=en("organize_outline","extract_key_points","summarize_records",
  "compare_supplied_metrics","check_totals","prepare_checklist","review_text",
  "format_table","format_report","verify_supplied_evidence");
const acceptance=en("result_present","source_refs_preserved","totals_match",
  "required_fields_present","human_review_recorded","format_valid");
const paramType=en("text","integer","date","boolean","https_reference","account_reference","project_reference");
const parameter=shape({key:id,type:paramType,required:bool});
const sourceRef=str(512);
const sourcePlan=shape({kind:ordinaryStep,parameter_keys:list(id,40),depends_on:list(id,40),acceptance});
const sourceStep=shape({
  step_id:id,position:integer(1,60),plan:sourcePlan,verified:bool,evidence_ref:sourceRef
});
const correction=shape({
  correction_id:id,step_id:id,expected_plan_digest:sha,replacement:sourcePlan,
  approved:bool,verified_result_ref:nullable(sourceRef),observed_at:stamp,source_ref:sourceRef
});
const task=shape({
  task_id:id,account_ref:id,project_ref:id,status:en("confirmed_completed","partial","failed","unknown"),
  verified_at:stamp,result_ref:nullable(sourceRef)
});
const portableStep=shape({
  position:integer(1,60),kind:ordinaryStep,parameter_keys:list(id,40),
  depends_on_positions:list(integer(1,60),40),acceptance
});
const card=shape({
  schema_version:en("luch.ordinary-method-card.v1"),template_id:id,domain:ordinaryTaskKind,
  parameters:list(parameter,60),steps:list(portableStep,60,1)
});
const bindingValue={anyOf:[str(3000),integer(-1_000_000_000_000,1_000_000_000_000),bool]};
const binding=shape({key:id,value:bindingValue});
const defs=[
  {name:"learning_method_card_capture",title:"Capture reusable ordinary task method",
    description:"Derive a non-executable method card from a supplied confirmed ordinary task trace and exact verified user corrections. No source values or source account data enters the portable card.",
    requirements:["F430"],annotations:READ_ONLY,inputSchema:shape({
      as_of:stamp,account_ref:id,project_ref:id,template_id:id,domain:ordinaryTaskKind,task,
      parameters:list(parameter,60),steps:list(sourceStep,60,1),corrections:list(correction,180)
    })},
  {name:"learning_method_card_instantiate",title:"Apply destination parameters to a method card",
    description:"Bind explicit destination account/project and supplied parameters to an exact portable ordinary method card. Produces a manual checklist, never executes any step.",
    requirements:["F431"],annotations:READ_ONLY,inputSchema:shape({
      account_ref:id,project_ref:id,card,expected_card_digest:sha,bindings:list(binding,60)
    })}
];
export const LEARNING_KNOW1_DEFS=defs;
export const LEARNING_KNOW1_SKILL={id:"luch-learning-intelligence",requirements:["F430","F431"],tools:defs.map(x=>x.name)};
export const LEARNING_KNOW1_HINTS=["method card","карточка метода","перенос шаблона"];

function assertKeys(parameters,keys,field){
  unique(keys,k=>k,field);
  for(const key of keys)if(!parameters.has(key))fail("unknown_parameter",field);
}
function validateSourcePlan(plan,params,positions,position,field){
  assertKeys(params,plan.parameter_keys,field+".parameter_keys");
  unique(plan.depends_on,k=>k,field+".depends_on");
  for(const dep of plan.depends_on)if(!positions.has(dep)||positions.get(dep)>=position)fail("invalid_predecessor",field+".depends_on");
}
function capture(a){
  const now=instant(a.as_of,"as_of");
  scope(a.task,a,["account_ref","project_ref"],"task");
  observed(a.task.verified_at,now,"task.verified_at");
  unique(a.parameters,p=>p.key,"parameters");unique(a.steps,s=>s.step_id,"steps");unique(a.steps,s=>s.position,"steps.position");
  unique(a.corrections,c=>c.correction_id,"corrections");
  const params=new Set(a.parameters.map(p=>p.key));
  const ordered=a.steps.slice().sort((x,y)=>x.position-y.position);
  const positions=new Map(ordered.map(s=>[s.step_id,s.position]));
  for(const [i,s] of ordered.entries()){
    if(s.position!==i+1)fail("noncontiguous_positions","steps.position");
    validateSourcePlan(s.plan,params,positions,s.position,"steps["+i+"].plan");
  }
  for(const [i,c] of a.corrections.entries()){
    observed(c.observed_at,now,"corrections["+i+"].observed_at");
    if(positions.has(c.step_id))validateSourcePlan(c.replacement,params,positions,positions.get(c.step_id),"corrections["+i+"].replacement");
  }
  const unverified=ordered.filter(s=>!s.verified).map(s=>s.step_id);
  if(a.task.status!=="confirmed_completed"||a.task.result_ref===null||unverified.length)
    return {status:"insufficient_success_evidence",task_id:a.task.task_id,unverified_step_ids:unverified,
      card:null,artifact:null,runtime_skill_created:false,execution_performed:false};
  const plans=new Map(ordered.map(s=>[s.step_id,s.plan]));
  const applied=[],notApplied=[],unresolvedConflicts=new Set();
  const eligible=a.corrections.filter(c=>c.approved&&c.verified_result_ref!==null);
  const competitors=new Map();
  for(const c of eligible){
    const key=canonicalText([c.step_id,c.expected_plan_digest,c.observed_at]);
    if(!competitors.has(key))competitors.set(key,new Set());
    competitors.get(key).add(digest(canonicalText(c.replacement)));
  }
  for(const c of a.corrections.slice().sort((x,y)=>cmp(x.observed_at,y.observed_at)||cmp(x.correction_id,y.correction_id))){
    const old=plans.get(c.step_id),replacementDigest=digest(canonicalText(c.replacement));
    const oldDigest=old?digest(canonicalText(old)):null;
    const key=canonicalText([c.step_id,c.expected_plan_digest,c.observed_at]);
    const conflicts=competitors.get(key)?.size>1;
    const reason=!old?"unknown_step":!c.approved?"not_approved":!c.verified_result_ref?"not_verified":
      conflicts?"conflicting_same_revision":
      oldDigest!==c.expected_plan_digest?(oldDigest===replacementDigest?"already_applied":"stale_revision"):null;
    if(reason){
      if(reason==="conflicting_same_revision"&&oldDigest===c.expected_plan_digest)unresolvedConflicts.add(c.step_id);
      notApplied.push({correction_id:c.correction_id,reason});
      continue;
    }
    plans.set(c.step_id,c.replacement);
    unresolvedConflicts.delete(c.step_id);
    applied.push({correction_id:c.correction_id,step_id:c.step_id,corrected_plan_digest:replacementDigest,
      verified_result_ref:c.verified_result_ref,source_ref:c.source_ref});
  }
  const sourceEvidence={task_id:a.task.task_id,result_ref:a.task.result_ref,verified_at:a.task.verified_at,
    step_evidence:ordered.map(s=>({step_id:s.step_id,evidence_ref:s.evidence_ref}))};
  if(unresolvedConflicts.size)return {
    status:"correction_conflict_requires_review",card:null,artifact:null,source_evidence:sourceEvidence,
    unresolved_correction_step_ids:ordered.filter(s=>unresolvedConflicts.has(s.step_id)).map(s=>s.step_id),
    applied_corrections:applied,unapplied_corrections:notApplied,runtime_skill_created:false,execution_performed:false
  };
  const portable={
    schema_version:"luch.ordinary-method-card.v1",template_id:a.template_id,domain:a.domain,
    parameters:a.parameters.map(p=>({...p})),
    steps:ordered.map(s=>{
      const p=plans.get(s.step_id);
      return {position:s.position,kind:p.kind,parameter_keys:p.parameter_keys.slice(),
        depends_on_positions:p.depends_on.map(x=>positions.get(x)),acceptance:p.acceptance};
    })
  };
  const cardDigest=digest(canonicalText(portable));
  return {status:"supplied_confirmed_method_captured",card:portable,card_digest:cardDigest,
    artifact:artifact("luch-method-card.json","application/json",portable),
    source_evidence:sourceEvidence,
    applied_corrections:applied,unapplied_corrections:notApplied,
    runtime_skill_created:false,execution_performed:false};
}

function validatePortable(c){
  unique(c.parameters,x=>x.key,"card.parameters");unique(c.steps,x=>x.position,"card.steps.position");
  const keys=new Set(c.parameters.map(p=>p.key));
  for(const [i,s] of c.steps.entries()){
    if(s.position!==i+1)fail("noncontiguous_positions","card.steps.position");
    assertKeys(keys,s.parameter_keys,"card.steps["+i+"].parameter_keys");
    unique(s.depends_on_positions,x=>x,"card.steps["+i+"].depends_on_positions");
    if(s.depends_on_positions.some(x=>x>=s.position))fail("invalid_predecessor","card.steps["+i+"].depends_on_positions");
  }
}
function validateBinding(p,v,a,field){
  switch(p.type){
    case "integer":if(!Number.isSafeInteger(v))fail("binding_type_mismatch",field);return v;
    case "boolean":if(typeof v!=="boolean")fail("binding_type_mismatch",field);return v;
    default:if(typeof v!=="string")fail("binding_type_mismatch",field);
  }
  if(p.type==="account_reference"&&v!==a.account_ref)fail("destination_scope_mismatch",field);
  if(p.type==="project_reference"&&v!==a.project_ref)fail("destination_scope_mismatch",field);
  if(p.type==="https_reference")return suppliedHttps(v,field);
  if(p.type==="date"){
    if(!/^\d{4}-\d{2}-\d{2}$/u.test(v))fail("invalid_date",field);
    instant(v+"T00:00:00Z",field);
  }
  return v;
}
function instantiate(a){
  validatePortable(a.card);
  const actual=digest(canonicalText(a.card));
  if(actual!==a.expected_card_digest)fail("card_digest_mismatch","expected_card_digest");
  unique(a.bindings,b=>b.key,"bindings");
  const params=new Map(a.card.parameters.map(p=>[p.key,p])),values=new Map();
  for(const [i,b] of a.bindings.entries()){
    const p=params.get(b.key);if(!p)fail("unknown_parameter","bindings["+i+"].key");
    values.set(b.key,validateBinding(p,b.value,a,"bindings["+i+"].value"));
  }
  const missing=a.card.parameters.filter(p=>p.required&&!values.has(p.key)).map(p=>p.key);
  const blockedPositions=new Set();
  const steps=a.card.steps.map(s=>{
    const missingParameters=s.parameter_keys.filter(k=>missing.includes(k));
    const blockedBy=s.depends_on_positions.filter(position=>blockedPositions.has(position));
    if(missingParameters.length||blockedBy.length)blockedPositions.add(s.position);
    return {...s,missing_required_parameters:missingParameters,blocked_by_positions:blockedBy};
  });
  const doc={
    schema:"luch.ordinary-method-instance.v1",template_id:a.card.template_id,card_digest:actual,
    account_ref:a.account_ref,project_ref:a.project_ref,domain:a.card.domain,
    status:missing.length?"missing_parameters":"ready_manual_checklist",
    parameters:a.card.parameters.map(p=>({...p,value:values.has(p.key)?values.get(p.key):null})),
    steps,
    missing_required_parameters:missing
  };
  return {...doc,artifact:artifact("luch-method-instance.json","application/json",doc),
    runtime_skill_created:false,execution_performed:false};
}
export const LEARNING_KNOW1_HANDLERS={learning_method_card_capture:capture,learning_method_card_instantiate:instantiate};
