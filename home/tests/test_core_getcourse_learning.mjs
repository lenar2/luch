import test from "node:test";
import assert from "node:assert/strict";
import {executeGetcourseLearning,GETCOURSE_LEARNING_DESCRIPTORS,GETCOURSE_LEARNING_REQUIREMENTS,
  GETCOURSE_LEARNING_SKILL,registerGetcourseLearningPort} from "../app/core_getcourse_learning.mjs";
const progress="getcourse_learning_progress", inactivity="getcourse_learning_inactivity_review";
const as_of="2026-12-07";
const course={id:"course_1",revision_id:"r1",source_id:"curriculum_export",curriculum_complete:true,
  required_items:[{id:"l1",kind:"lesson"},{id:"l2",kind:"lesson"},{id:"a1",kind:"assignment"}]};
const learner=(events=[],overrides={})=>({learner_ref:"s1",enrolled_on:"2026-11-01",
  coverage:{source_id:"event_export",start:"2026-11-01",end_inclusive:as_of,complete:true},events,...overrides});
const ev=(id,date,action,item_id,actor="learner",learner_ref="s1")=>({id,date,action,item_id,actor,learner_ref,course_id:course.id});
const p=(learners,extra={})=>executeGetcourseLearning(progress,{as_of,course,learners,...extra});
const i=(learners,extra={})=>executeGetcourseLearning(inactivity,{as_of,course_id:course.id,inactive_days:7,learners,...extra});
test("latest supplied lesson/assignment evidence, no inferred program completion",()=>{
  const l=learner([ev("e1","2026-11-30","lesson_completed","l1"),
    ev("e2","2026-12-01","lesson_opened","l1"),ev("e3","2026-12-02","lesson_completed","l2"),
    ev("e4","2026-12-03","assignment_submitted","a1"),ev("e5","2026-12-04","assignment_accepted","a1","instructor")]);
  const r=p([l]);assert.equal(r.ok,true);assert.equal(r.provider_action,"none");
  const row=r.result.learners[0];assert.equal(row.observed_complete_items,3);
  assert.equal(row.observed_completion_fraction,1);assert.equal(row.required_items[0].state,"lesson_completed");
  assert.equal(row.program_completion_evidence.state,"not_observed");assert.equal(row.full_curriculum_and_event_coverage,true);
});
test("reopened and returned items do not remain complete; program is explicit",()=>{
  const r=p([learner([ev("1","2026-11-05","lesson_completed","l1"),
    ev("2","2026-11-06","lesson_reopened","l1","system"),ev("3","2026-11-06","assignment_accepted","a1","instructor"),
    ev("4","2026-11-07","assignment_returned","a1","instructor"),ev("5","2026-11-08","program_completed",course.id,"system"),
    ev("6","2026-11-09","program_reopened",course.id,"system")])]).result.learners[0];
  assert.equal(r.observed_complete_items,0);assert.equal(r.required_items[0].state,"lesson_reopened");
  assert.equal(r.required_items[2].state,"assignment_returned");assert.equal(r.program_completion_evidence.state,"program_reopened");
});
test("same-day conflict cannot be ordered; partial source does not prove absence",()=>{
  const r=p([learner([ev("1","2026-11-05","lesson_completed","l1"),ev("2","2026-11-05","lesson_reopened","l1","system")],
    {coverage:{source_id:"partial",start:"2026-11-01",end_inclusive:"2026-11-30",complete:false}})]).result.learners[0];
  assert.equal(r.required_items[0].state,"ambiguous_same_day");assert.equal(r.required_items[1].state,"unknown");
  assert.equal(r.unresolved_items,3);assert.equal(r.full_enrollment_coverage,false);
});
test("exact duplicate ignored, conflicting duplicate rejected; cross-reference rejected",()=>{
  const a=ev("same","2026-11-05","lesson_completed","l1");
  assert.equal(p([learner([a,{...a}])]).result.learners[0].duplicate_events_ignored,1);
  assert.equal(p([learner([a,{...a,action:"lesson_reopened"}])]).error,"conflicting_event_id");
  assert.equal(p([learner([{...a,learner_ref:"other"}])]).error,"scope_mismatch");
  assert.equal(p([learner([{...a,course_id:"other"}])]).error,"scope_mismatch");
  assert.equal(p([learner([{...a,date:"2026-12-08"}])]).error,"event_outside_enrollment");
});
test("empty or incomplete curriculum stays explicit, unrelated items not counted",()=>{
  const r=p([learner([ev("x","2026-11-05","lesson_completed","optional")])],
    {course:{...course,curriculum_complete:false,required_items:[]}}).result.learners[0];
  assert.equal(r.observed_completion_fraction,null);assert.equal(r.non_required_events,1);
  assert.equal(r.full_curriculum_and_event_coverage,false);
});
test("absence is reviewable only with complete window; boundary activity counts",()=>{
  const l=learner([ev("old","2026-11-30","lesson_opened","l1"),ev("system","2026-12-03","lesson_completed","l2","system")]);
  const r=i([l]).result;
  assert.equal(r.window.start,"2026-12-01");assert.equal(r.learners[0].status,"no_activity_observed_in_covered_window");
  assert.equal(r.learners[0].last_observed_activity_on,"2026-11-30");
  assert.match(r.learners[0].support_review_suggestion,/voluntary/);
  const a=i([learner([ev("boundary","2026-12-01","lesson_opened","l1")])]).result.learners[0];
  assert.equal(a.status,"activity_observed");assert.equal(a.support_review_suggestion,null);
});
test("recent enrollment, incomplete history and unknown actor stay separate",()=>{
  assert.equal(i([learner([],{enrolled_on:"2026-12-03"})]).result.learners[0].status,"insufficient_enrollment_history");
  assert.equal(i([learner([],{coverage:{source_id:"x",start:"2026-12-02",end_inclusive:as_of,complete:true}})]).result.learners[0].status,"insufficient_evidence");
  assert.equal(i([learner([ev("u","2026-12-03","lesson_opened","l1","unknown")])]).result.learners[0].status,"insufficient_evidence");
  assert.equal(i([learner([ev("a","2026-12-03","assignment_accepted","a1","instructor")])]).result.learners[0].status,"no_activity_observed_in_covered_window");
});
test("reject invalid dates, future coverage, duplicate learners and undeclared personal fields",()=>{
  assert.equal(i([learner([])],{as_of:"2026-02-30"}).error,"invalid_date");
  assert.equal(i([learner([],{coverage:{source_id:"x",start:"2026-11-01",end_inclusive:"2026-12-08",complete:true}})]).error,"invalid_window");
  assert.equal(i([learner(),learner()]).error,"duplicate_id");
  assert.equal(i([learner([],{email:"x"})]).error,"unknown_argument");
});
test("typed registration and handler fixture",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,boolean:chain,enum:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  const found=[];registerGetcourseLearningPort({registerTool:(name,metadata,handler)=>found.push({name,metadata,handler})},{z,jsonText:x=>x,appToolMeta:{}});
  assert.deepEqual(found.map(x=>x.name),GETCOURSE_LEARNING_DESCRIPTORS.map(x=>x.name));
  assert.deepEqual(GETCOURSE_LEARNING_REQUIREMENTS,{[progress]:["F371"],[inactivity]:["F372"]});
  assert.equal(GETCOURSE_LEARNING_SKILL.id,"luch-getcourse-sales");
  assert.equal((await found[0].handler({as_of,course,learners:[learner()]})).ok,true);
  assert.equal((await found[1].handler({as_of,course_id:course.id,inactive_days:0,learners:[learner()]})).isError,true);
  assert.ok(found.every(x=>x.metadata.annotations.readOnlyHint));
});
