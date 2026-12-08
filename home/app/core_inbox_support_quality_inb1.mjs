/** LUCH INB1 / F322,F323. Supplied support satisfaction and knowledge-gap evidence. */
import {
  str,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,scope,instant,observed,canonicalText,artifact,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
const ref=str(512),coverage=en("complete","partial","unknown");
const supportCase=shape({
  account_ref:id,case_ref:id,thread_ref:id,resolution_state:en("resolved","unresolved","unknown"),
  resolved_at:nullable(stamp),survey_ref:nullable(id),survey_delivery:en("delivered","accepted","not_sent","unknown"),source_ref:ref
});
const response=shape({
  response_ref:id,case_ref:id,survey_ref:id,score:nullable(integer(1,5)),issue_resolved:nullable(bool),
  observed_at:stamp,source_ref:ref
});
const gapCase=shape({
  account_ref:id,case_ref:id,thread_ref:id,topic_ref:nullable(id),topic_label:nullable(str(300)),
  question_excerpt:str(3000),resolution_state:en("resolved","unresolved","unknown"),
  knowledge_state:en("missing","insufficient","covered","unknown"),article_ref:nullable(id),
  observed_at:stamp,source_ref:ref
});
export const INB1_QUALITY_DEFS=[
  {name:"inbox_satisfaction_review",title:"Review supplied support satisfaction",
    description:"Calculate exact supplied satisfaction scores and unresolved responses, prepare requested unsent survey drafts and unresolved-case recommendations. No actual survey or reopening.",
    requirements:["F322"],annotations:READ_ONLY,inputSchema:shape({
      as_of:stamp,account_ref:id,case_coverage:coverage,cases:list(supportCase,500,1),responses:list(response,1000),
      satisfied_score_min:integer(1,5),prepare_draft_for_case_refs:list(id,100),
      rating_question:str(500),resolution_question:str(500)
    })},
  {name:"inbox_repeated_knowledge_gap_review",title:"Review repeated unresolved knowledge gaps",
    description:"Group exact supplied unresolved support cases by caller-provided topic and missing/insufficient knowledge observations. Preserves source excerpts; never writes a knowledge base.",
    requirements:["F323"],annotations:READ_ONLY,inputSchema:shape({
      as_of:stamp,account_ref:id,case_coverage:coverage,cases:list(gapCase,1000,1),
      minimum_unresolved_cases:integer(2,1000),sample_limit:integer(1,20)
    })}
];
function ratio(n,d){return d?{numerator:String(n),denominator:String(d)}:null;}
function satisfaction(a){
  const now=instant(a.as_of,"as_of");unique(a.cases,c=>c.case_ref,"cases");unique(a.responses,r=>r.response_ref,"responses");
  unique(a.prepare_draft_for_case_refs,x=>x,"prepare_draft_for_case_refs");
  const byId=new Map(a.cases.map((c,i)=>{
    scope(c,a,["account_ref"],"cases["+i+"]");
    if(c.resolved_at!==null)observed(c.resolved_at,now,"cases["+i+"].resolved_at");
    if(["delivered","accepted"].includes(c.survey_delivery)&&c.survey_ref===null)fail("missing_survey_ref","cases["+i+"]");
    return [c.case_ref,c];
  }));
  const grouped=new Map(),deliveryConflicts=new Map(),unmatched=[];
  for(const [i,r] of a.responses.entries()){
    observed(r.observed_at,now,"responses["+i+"].observed_at");
    const c=byId.get(r.case_ref);
    if(!c||c.survey_ref!==r.survey_ref){unmatched.push({response_ref:r.response_ref,reason:!c?"unknown_case":"survey_ref_mismatch"});continue;}
    // A matched response contradicts a not-sent snapshot, even if its own
    // chronology also requires review. It cannot establish satisfaction or
    // justify another survey draft until that evidence is reconciled.
    if(c.survey_delivery==="not_sent"){
      if(!deliveryConflicts.has(r.case_ref))deliveryConflicts.set(r.case_ref,[]);
      deliveryConflicts.get(r.case_ref).push(r.response_ref);
    }
    if(c.resolved_at!==null&&instant(r.observed_at,"response.observed_at")<instant(c.resolved_at,"case.resolved_at")){
      unmatched.push({response_ref:r.response_ref,reason:"response_before_supplied_resolution"});continue;
    }
    if(!grouped.has(r.case_ref))grouped.set(r.case_ref,[]);
    grouped.get(r.case_ref).push(r);
  }
  const cases=a.cases.map(c=>{
    const rs=(grouped.get(c.case_ref)||[]).slice().sort((x,y)=>cmp(x.observed_at,y.observed_at)||cmp(x.response_ref,y.response_ref));
    const last=rs.at(-1),latest=last?rs.filter(x=>x.observed_at===last.observed_at):[];
    const signatures=new Set(latest.map(x=>canonicalText([x.score,x.issue_resolved])));
    const deliveryConflict=deliveryConflicts.get(c.case_ref);
    const conflict=signatures.size>1||!!deliveryConflict;
    const score=conflict||!last?null:last.score,resolved=conflict||!last?null:last.issue_resolved;
    return {case_ref:c.case_ref,thread_ref:c.thread_ref,resolution_state:c.resolution_state,
      survey_ref:c.survey_ref,survey_delivery:c.survey_delivery,source_ref:c.source_ref,
      response_status:conflict?"conflicting_response":!last?"no_supplied_response":score===null&&resolved===null?"supplied_empty_response":"supplied_response",
      response_refs:deliveryConflict?deliveryConflict.slice().sort(cmp):latest.map(r=>r.response_ref),score,issue_resolved:resolved,
      review_reopen_recommended:resolved===false};
  });
  const scores=cases.filter(x=>x.score!==null),answered=cases.filter(x=>x.response_status==="supplied_response");
  const delivered=cases.filter(x=>x.survey_delivery==="delivered");
  const answeredDelivered=delivered.filter(x=>x.response_status==="supplied_response").length;
  const drafts=a.prepare_draft_for_case_refs.map(k=>{
    const c=byId.get(k);
    const status=!c?"case_not_supplied":c.resolution_state!=="resolved"||c.resolved_at===null?"resolution_not_established":
      deliveryConflicts.has(k)?"survey_delivery_conflicts_with_response":c.survey_delivery!=="not_sent"?"existing_or_unknown_survey_state":"draft_ready";
    return {case_ref:k,status,thread_ref:c?.thread_ref??null,
      questions:status==="draft_ready"?[{kind:"rating_1_to_5",text:a.rating_question},{kind:"resolution_yes_no",text:a.resolution_question}]:[]};
  });
  const doc={schema:"luch.inbox-satisfaction-review.v1",as_of:a.as_of,account_ref:a.account_ref,case_coverage:a.case_coverage,
    cases,unmatched_responses:unmatched,metrics:{supplied_case_count:cases.length,responded_case_count:answered.length,
      scored_case_count:scores.length,mean_score:ratio(scores.reduce((n,x)=>n+x.score,0),scores.length),
      satisfied_ratio:ratio(scores.filter(x=>x.score>=a.satisfied_score_min).length,scores.length),
      supplied_delivered_survey_count:delivered.length,response_among_supplied_delivered:ratio(answeredDelivered,delivered.length),
      explicitly_unresolved_response_count:cases.filter(x=>x.issue_resolved===false).length},
    survey_drafts:drafts,reopen_review_case_refs:cases.filter(x=>x.review_reopen_recommended).map(x=>x.case_ref),
    survey_sent:false,case_reopened:false};
  return {...doc,artifact:artifact("luch-support-satisfaction.json","application/json",doc)};
}
function gaps(a){
  const now=instant(a.as_of,"as_of");unique(a.cases,c=>c.case_ref,"cases");
  const groups=new Map(),uncertain=[];
  for(const [i,c] of a.cases.entries()){
    scope(c,a,["account_ref"],"cases["+i+"]");observed(c.observed_at,now,"cases["+i+"].observed_at");
    if(c.resolution_state!=="unresolved"){
      if(c.resolution_state==="unknown")uncertain.push({case_ref:c.case_ref,reason:"resolution_unknown"});continue;
    }
    if(c.topic_ref===null||c.knowledge_state==="unknown"){
      uncertain.push({case_ref:c.case_ref,reason:c.topic_ref===null?"topic_not_supplied":"knowledge_state_unknown"});continue;
    }
    if(!["missing","insufficient"].includes(c.knowledge_state))continue;
    if(!groups.has(c.topic_ref))groups.set(c.topic_ref,[]);
    groups.get(c.topic_ref).push(c);
  }
  const rows=[...groups].map(([topic_ref,cs])=>({
    topic_ref,topic_labels:[...new Set(cs.map(x=>x.topic_label).filter(Boolean))],
    unresolved_case_count:cs.length,missing_knowledge_count:cs.filter(x=>x.knowledge_state==="missing").length,
    insufficient_knowledge_count:cs.filter(x=>x.knowledge_state==="insufficient").length,
    article_refs:[...new Set(cs.map(x=>x.article_ref).filter(Boolean))],
    case_refs:cs.map(x=>x.case_ref),samples:cs.slice().sort((a,b)=>cmp(b.observed_at,a.observed_at)||cmp(a.case_ref,b.case_ref))
      .slice(0,a.sample_limit).map(x=>({case_ref:x.case_ref,thread_ref:x.thread_ref,question_excerpt:x.question_excerpt,
        knowledge_state:x.knowledge_state,source_ref:x.source_ref,observed_at:x.observed_at})),
    repeated_gap:cs.length>=a.minimum_unresolved_cases,
    recommendation:cs.length>=a.minimum_unresolved_cases?"review_missing_or_insufficient_knowledge":"additional_case_evidence_needed"
  })).sort((a,b)=>b.unresolved_case_count-a.unresolved_case_count||cmp(a.topic_ref,b.topic_ref));
  const doc={schema:"luch.inbox-knowledge-gap-review.v1",as_of:a.as_of,account_ref:a.account_ref,case_coverage:a.case_coverage,
    supplied_case_count:a.cases.length,topics:rows,uncertain_cases:uncertain,
    repeated_topic_refs:rows.filter(x=>x.repeated_gap).map(x=>x.topic_ref),knowledge_base_changed:false};
  return {...doc,artifact:artifact("luch-support-knowledge-gaps.json","application/json",doc)};
}
export const INB1_QUALITY_HANDLERS={inbox_satisfaction_review:satisfaction,inbox_repeated_knowledge_gap_review:gaps};
