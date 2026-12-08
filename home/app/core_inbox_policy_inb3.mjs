/** F304/F306/F317/F320: review supplied Inbox policy evidence, never apply it. */
import {str,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,unique,scope,
  instant,observed,canonicalText,digest,artifact,fail,cmp,executeSupplied,registerSupplied}
  from "./core_getcourse_supplied_data.mjs";
const ref=str(512),lang=str(40),money=integer(0,1_000_000_000_000);
const workspace={account_ref:id,workspace_ref:id}, base={as_of:stamp,...workspace};
const signal=en("confirmed","not_observed","unknown");
const queue=shape({...workspace,queue_ref:id,skills:list(id,100),
  availability:en("available","unavailable","unknown"),observed_at:stamp,source_ref:ref});
const rule=shape({...workspace,rule_ref:id,queue_ref:id,language:nullable(lang),topic:nullable(id),
  required_skills:list(id,30),priority:integer(0,10000),source_ref:ref});
const routingCase=shape({...workspace,case_ref:id,language:nullable(lang),topic:nullable(id),
  observed_at:stamp,source_ref:ref});
const tiers=["critical","overdue","due_soon","hot_lead","unpaid_order","ordinary"];
const priorityCase=shape({...workspace,case_ref:id,state:en("open","resolved","unknown"),
  critical:signal,hot_lead:signal,unpaid_order:signal,due_at:nullable(stamp),
  expected_benefit_minor:nullable(money),currency:nullable(str(3)),benefit_source_ref:nullable(ref),
  observed_at:stamp,source_ref:ref});
const styleScope=en("personal","business");
const example=shape({...workspace,style_scope:styleScope,example_ref:id,approved:bool,
  language:lang,response_text:str(10000),observed_at:stamp,source_ref:ref});
const correction=shape({...workspace,style_scope:styleScope,correction_ref:id,approved:bool,language:nullable(lang),
  dimension:en("greeting","tone","length","terminology","format","signoff","avoid_phrase"),
  directive:str(500),replaces_ref:nullable(id),observed_at:stamp,source_ref:ref});
const nextCase=shape({...workspace,case_ref:id,state:en("open","resolved","unknown"),
  need:en("order","payment","access","appointment","issue","unknown"),
  object_ref:nullable(id),record_state:en("missing","unverified","pending","failed","resolved","confirmed","unknown"),
  prior_action:en("none","confirmed","unresolved","unknown"),observed_at:stamp,source_ref:ref});
const definitions=[
  {name:"inbox_queue_rule_review",title:"Review queue rule fit",
    description:"Match supplied case language/topic to explicit queue rules and observed queue skill/availability. Propose a queue, never route or assign.",
    requirements:["F304"],annotations:READ_ONLY,inputSchema:shape({...base,case:routingCase,rules:list(rule,200),queues:list(queue,200)})},
  {name:"inbox_case_priority_review",title:"Review active case urgency and benefit",
    description:"Rank supplied open cases by explicit urgency tiers, due dates and comparable supplied expected benefit. No queue or case mutation.",
    requirements:["F306"],annotations:READ_ONLY,inputSchema:shape({...base,
      priority_order:list(en(...tiers),6,6),due_soon_minutes:integer(1,10080),comparison_currency:str(3),cases:list(priorityCase,500,1)})},
  {name:"inbox_style_correction_card",title:"Review approved style examples and corrections",
    description:"Create a separate personal or business style evidence card from supplied approved examples and owner corrections. No model learning, memory write or cross-workspace transfer.",
    requirements:["F317"],annotations:READ_ONLY,inputSchema:shape({...base,style_scope:styleScope,language:lang,
      examples:list(example,80),corrections:list(correction,100)})},
  {name:"inbox_case_next_action_review",title:"Recommend a case follow-up step",
    description:"Recommend one read/review/draft step from supplied unresolved case evidence, with prior-action uncertainty preserved. No provider or contact action.",
    requirements:["F320"],annotations:READ_ONLY,inputSchema:shape({...base,case:nextCase})}
];
function checkScope(row,a,now,key,extra=[]){
  scope(row,a,["account_ref","workspace_ref",...extra],key);
  if(row.observed_at!==undefined)observed(row.observed_at,now,key+".observed_at");
}
function output(a,schema,name,data){
  const doc={schema,as_of:a.as_of,account_ref:a.account_ref,workspace_ref:a.workspace_ref,...data,
    external_action_performed:false};
  return {...doc,artifact:artifact(name+".json","application/json",doc)};
}
const fold=x=>x?.normalize("NFKC").trim().toLowerCase();
function route(a){
  const now=instant(a.as_of,"as_of"),c=a.case;
  checkScope(c,a,now,"case");unique(a.rules,r=>r.rule_ref,"rules");unique(a.queues,q=>q.queue_ref,"queues");
  const queues=new Map();
  for(const [i,q] of a.queues.entries()){
    checkScope(q,a,now,"queues["+i+"]");unique(q.skills,s=>s,"queue.skills");queues.set(q.queue_ref,q);
  }
  const reviews=a.rules.map((r,i)=>{
    checkScope(r,a,now,"rules["+i+"]");unique(r.required_skills,s=>s,"rule.required_skills");
    const q=queues.get(r.queue_ref),reasons=[];
    if(r.language!==null&&fold(r.language)!==fold(c.language))reasons.push(c.language===null?"language_unknown":"language_mismatch");
    if(r.topic!==null&&r.topic!==c.topic)reasons.push(c.topic===null?"topic_unknown":"topic_mismatch");
    if(!q)reasons.push("queue_evidence_missing");
    else{
      if(q.availability!=="available")reasons.push("queue_"+q.availability);
      if(r.required_skills.some(s=>!q.skills.includes(s)))reasons.push("required_skill_missing");
    }
    return {rule_ref:r.rule_ref,queue_ref:r.queue_ref,priority:r.priority,
      specificity:Number(r.language!==null)+Number(r.topic!==null)+r.required_skills.length,
      matched:reasons.length===0,reasons,rule_source_ref:r.source_ref,queue_source_ref:q?.source_ref??null};
  });
  const eligible=reviews.filter(x=>x.matched).sort((x,y)=>y.priority-x.priority||y.specificity-x.specificity||cmp(x.rule_ref,y.rule_ref));
  const first=eligible[0],top=first?eligible.filter(x=>x.priority===first.priority&&x.specificity===first.specificity):[];
  const choices=[...new Set(top.map(x=>x.queue_ref))],status=!choices.length?"no_supported_queue":choices.length>1?"queue_choice_unresolved":"queue_recommendation";
  return output(a,"luch.inbox-queue-rule-review.v1","luch-inbox-queue-review",{
    case_ref:c.case_ref,case_source_ref:c.source_ref,status,recommended_queue_ref:choices.length===1?choices[0]:null,
    tied_queue_refs:choices.length>1?choices:[],reviews,routed:false,assigned:false});
}
function priority(a){
  const now=instant(a.as_of,"as_of");unique(a.priority_order,x=>x,"priority_order");unique(a.cases,x=>x.case_ref,"cases");
  if(!/^[A-Z]{3}$/u.test(a.comparison_currency))fail("invalid_currency","comparison_currency");
  const excluded=[],rows=[];
  for(const [i,c] of a.cases.entries()){
    checkScope(c,a,now,"cases["+i+"]");
    if(c.currency!==null&&!/^[A-Z]{3}$/u.test(c.currency))fail("invalid_currency","cases["+i+"].currency");
    if(c.state!=="open"){excluded.push({case_ref:c.case_ref,state:c.state,source_ref:c.source_ref});continue;}
    const due=c.due_at===null?null:instant(c.due_at,"due_at");
    const flags=["ordinary"];
    if(c.critical==="confirmed")flags.push("critical");
    if(c.hot_lead==="confirmed")flags.push("hot_lead");
    if(c.unpaid_order==="confirmed")flags.push("unpaid_order");
    if(due!==null&&due<now)flags.push("overdue");
    else if(due!==null&&due-now<=a.due_soon_minutes*60000)flags.push("due_soon");
    const tier=a.priority_order.find(t=>flags.includes(t));
    const comparable=c.expected_benefit_minor!==null&&c.currency===a.comparison_currency&&c.benefit_source_ref!==null;
    rows.push({case_ref:c.case_ref,tier,observed_flags:flags,priority_index:a.priority_order.indexOf(tier),
      due_at:c.due_at,expected_benefit_minor:comparable?c.expected_benefit_minor:null,
      comparison_currency:a.comparison_currency,benefit_status:comparable?"supplied_comparable_estimate":
        c.expected_benefit_minor===null?"unknown":c.currency!==a.comparison_currency?"different_or_unknown_currency":"missing_estimate_source",
      source_ref:c.source_ref,benefit_source_ref:c.benefit_source_ref,
      unknown_signals:["critical","hot_lead","unpaid_order"].filter(k=>c[k]==="unknown")});
  }
  rows.sort((x,y)=>x.priority_index-y.priority_index||
    cmp(x.due_at??"9999",y.due_at??"9999")||
    (x.expected_benefit_minor!==null&&y.expected_benefit_minor!==null?
      y.expected_benefit_minor-x.expected_benefit_minor:Number(y.expected_benefit_minor!==null)-Number(x.expected_benefit_minor!==null))||
    cmp(x.case_ref,y.case_ref));
  return output(a,"luch.inbox-case-priority-review.v1","luch-inbox-case-priority",{
    policy_order:a.priority_order,rows,excluded,ranking_basis:"explicit_tier_then_deadline_then_comparable_estimate_then_stable_id",
    queue_changed:false});
}
function style(a){
  const now=instant(a.as_of,"as_of");unique(a.examples,e=>e.example_ref,"examples");unique(a.corrections,c=>c.correction_ref,"corrections");
  const examples=[],ignored=[];
  for(const [i,e] of a.examples.entries()){
    checkScope(e,a,now,"examples["+i+"]",["style_scope"]);
    if(!e.approved||fold(e.language)!==fold(a.language)){ignored.push({example_ref:e.example_ref,reason:!e.approved?"not_approved":"language_mismatch"});continue;}
    examples.push({example_ref:e.example_ref,source_ref:e.source_ref,observed_at:e.observed_at,
      response_sha256:digest(e.response_text),words:e.response_text.trim().split(/\s+/u).length,characters:[...e.response_text].length});
  }
  const approved=new Map(),ignoredCorrections=[];
  for(const [i,c] of a.corrections.entries()){
    checkScope(c,a,now,"corrections["+i+"]",["style_scope"]);
    if(c.approved&&(c.language===null||fold(c.language)===fold(a.language)))approved.set(c.correction_ref,c);
    else ignoredCorrections.push({correction_ref:c.correction_ref,reason:!c.approved?"not_approved":"language_mismatch"});
  }
  const superseded=new Set(),unresolved=[];
  for(const c of approved.values())if(c.replaces_ref!==null){
    const old=approved.get(c.replaces_ref);
    if(!old||old.dimension!==c.dimension||old.observed_at>=c.observed_at)unresolved.push({correction_ref:c.correction_ref,reason:"replacement_not_established"});
    else superseded.add(old.correction_ref);
  }
  const dimensions=[...new Set([...approved.values()].map(c=>c.dimension))];
  const rules=dimensions.map(dimension=>{
    const active=[...approved.values()].filter(c=>c.dimension===dimension&&!superseded.has(c.correction_ref));
    return {dimension,status:new Set(active.map(c=>c.directive)).size>1?"review_distinct_active_corrections":"supplied_preference",
      active:active.map(({correction_ref,directive,observed_at,source_ref})=>({correction_ref,directive,observed_at,source_ref}))};
  });
  const words=examples.map(e=>e.words).sort((x,y)=>x-y),mid=Math.floor(words.length/2);
  return output(a,"luch.inbox-style-correction-card.v1","luch-inbox-style-card",{
    style_scope:a.style_scope,language:a.language,status:!examples.length&&!approved.size?"no_approved_evidence":
      unresolved.length||rules.some(r=>r.status==="review_distinct_active_corrections")?"review_needed":"draft_style_card",
    approved_examples:examples,observed_median_words:words.length?(words.length%2?words[mid]:(words[mid-1]+words[mid])/2):null,
    rules,superseded_correction_refs:[...superseded],unresolved,ignored_examples:ignored,
    ignored_corrections:ignoredCorrections,model_trained:false,profile_saved:false});
}
function next(a){
  const now=instant(a.as_of,"as_of"),c=a.case;checkScope(c,a,now,"case");
  let action=null,status="recommendation",reason="";
  if(c.state==="resolved"){status="already_resolved";reason="supplied_resolved_state";}
  else if(c.state!=="open"){status="case_state_unknown";reason="confirm_current_case_state";}
  else if(c.prior_action==="unresolved"||c.prior_action==="unknown"){action="review_prior_action_receipt";reason="avoid_duplicate_effect";}
  else if(c.prior_action==="confirmed"){action="review_confirmed_action_outcome";reason="verify_current_outcome_before_repeat";}
  else if(c.need==="unknown"){action="clarify_case_need";reason="need_not_established";}
  else if(c.need!=="appointment"&&c.object_ref===null){action="request_missing_reference";reason="exact_object_not_established";}
  else if(c.record_state==="resolved"){action="review_case_after_record_resolution";reason="linked_record_resolved_case_open";}
  else if(c.need==="appointment"){action="draft_appointment_options";reason="propose_options_without_booking";}
  else if(c.need==="issue"){action="draft_issue_diagnosis";reason="review_supplied_problem_context";}
  else if(c.record_state==="failed"){action="review_"+c.need+"_failure_evidence";reason="failed_state_supplied";}
  else if(["pending","confirmed"].includes(c.record_state)){action="review_"+c.need+"_current_record";reason="reconcile_current_status";}
  else {action="check_"+c.need+"_record";reason="authorized_read_needed_before_claim";}
  return output(a,"luch.inbox-case-next-action-review.v1","luch-inbox-next-action",{
    case_ref:c.case_ref,need:c.need,object_ref:c.object_ref,status,recommended_step:action,reason,
    source_ref:c.source_ref,provider_status:"not_configured",action_executed:false});
}
const handlers={inbox_queue_rule_review:route,inbox_case_priority_review:priority,
  inbox_style_correction_card:style,inbox_case_next_action_review:next};
export const INB3_DESCRIPTORS=definitions.map(({requirements,...d})=>d);
export const INB3_NAMES=definitions.map(d=>d.name);
export const INB3_REQUIREMENTS=Object.fromEntries(definitions.map(d=>[d.name,d.requirements]));
export const INB3_SKILL={id:"luch-inbox-operator",requirements:definitions.flatMap(d=>d.requirements),tools:INB3_NAMES};
export const INB3_EXISTING_TOOL_HINT="inbox_";
export const executeInboxINB3=(name,args)=>executeSupplied(INB3_DESCRIPTORS,handlers,name,args);
export const registerInboxINB3Port=(s,deps)=>registerSupplied(INB3_DESCRIPTORS,executeInboxINB3,s,deps);
