import test from "node:test";
import assert from "node:assert/strict";
import {executeGetcourseCurator,GETCOURSE_CURATOR_DESCRIPTORS,GETCOURSE_CURATOR_REQUIREMENTS,
  GETCOURSE_CURATOR_SKILL,registerGetcourseCuratorPort} from "../app/core_getcourse_curator.mjs";
const queue="getcourse_curator_queue_review",feedback="getcourse_assignment_feedback_draft";
const t=(d,h="10:00")=>"2026-12-"+d+"T"+h+":00Z";
const task=(task_id,extra={})=>({task_id,course_id:"c1",source_id:"queue_export",observed_at:t("07"),created_at:t("01"),
  response_due_at:t("07","11:00"),status:"open",curator_id:"cur1",category:"feedback",estimated_remaining_minutes:30,...extra});
const curator=(curator_id,extra={})=>({curator_id,course_id:"c1",source_id:"capacity_export",observed_at:t("07"),
  capacity_window_start:t("07"),capacity_window_end:t("07","18:00"),capacity_minutes:120,eligible_categories:["feedback","question"],...extra});
const q=(extra={})=>({course_id:"c1",as_of:t("07"),planning_window_end:t("07","18:00"),queue_source_id:"queue_export",
  complete_active_queue:true,complete_curator_roster:true,tasks:[],curators:[curator("cur1"),curator("cur2")],...extra});
const scope={course_id:"c1",assignment_id:"a1",submission_id:"sub1",learner_ref:"ref1",rubric_revision_id:"r1"};
const obs=(id,criterion_id,excerpt,extra={})=>({id,...scope,criterion_id,reviewer_source_id:"review1",
  kind:"strength",excerpt,comment:"Подробно объяснено.",next_step:null,...extra});
const f=(extra={})=>({course_id:scope.course_id,assignment_id:scope.assignment_id,submission_id:scope.submission_id,learner_ref:scope.learner_ref,
  language:"ru",submission_text:"Введение 😀. Первый аргумент. Второй пример.",rubric:{revision_id:"r1",source_id:"rubric1",
    criteria:[{id:"logic",label:"Логика",expectation:"Привести аргумент"},{id:"example",label:"Пример",expectation:"Привести пример"}]},observations:[],...extra});
const run=(name,args)=>executeGetcourseCurator(name,args);
test("queue separates overdue/now/window/unknown, held and closed",()=>{
  const r=run(queue,q({tasks:[task("later",{response_due_at:t("08")}),task("over",{response_due_at:t("06")}),
    task("now",{response_due_at:t("07")}),task("window"),task("unknown",{response_due_at:null}),
    task("held",{status:"waiting_learner",response_due_at:t("06")}),task("done",{status:"resolved"})]}));
  assert.equal(r.ok,true);assert.equal(r.provider_action,"none");
  assert.deepEqual(r.result.active_queue.map(x=>[x.task_id,x.response_state]),
    [["over","overdue"],["now","due_now"],["window","due_in_window"],["later","due_later"],["unknown","deadline_unknown"]]);
  assert.equal(r.result.active_queue[0].overdue_minutes,1440);
  assert.equal(r.result.counts.held_waiting_learner,1);assert.equal(r.result.counts.closed,1);
  assert.equal(r.result.curator_workload[0].known_backlog_over_capacity_minutes,30);
});
test("workload and category candidates are remaining-capacity inputs, not assignments",()=>{
  const r=run(queue,q({tasks:[task("owned",{estimated_remaining_minutes:100}),
    task("unassigned",{curator_id:null,estimated_remaining_minutes:40}),task("access",{curator_id:null,category:"access"}),
    task("off",{curator_id:"outside"})]})).result;
  assert.equal(r.curator_workload[0].remaining_capacity_if_all_active_backlog_processed,20);
  assert.equal(r.curator_workload[1].remaining_capacity_if_all_active_backlog_processed,120);
  assert.deepEqual(r.allocation_review_inputs[0].capacity_candidates,["cur2"]);
  assert.deepEqual(r.allocation_review_inputs[1].capacity_candidates,[]);
  assert.deepEqual(r.owner_not_in_supplied_roster_task_ids,["off"]);
  assert.equal(r.assignment_status,"not_assigned");
});
test("unknown effort, incomplete queue and unmatched window never create zero-load certainty",()=>{
  const r=run(queue,q({tasks:[task("unknown",{estimated_remaining_minutes:null}),task("un",{curator_id:null})],
    curators:[curator("cur1"),curator("cur2",{capacity_window_end:t("08")})]})).result;
  assert.equal(r.curator_workload[0].remaining_capacity_if_all_active_backlog_processed,null);
  assert.equal(r.curator_workload[1].capacity_minutes,null);assert.deepEqual(r.allocation_review_inputs[0].capacity_candidates,[]);
  const partial=run(queue,q({complete_active_queue:false,tasks:[task("un",{curator_id:null})]})).result;
  assert.equal(partial.curator_workload[0].remaining_capacity_if_all_active_backlog_processed,null);
  assert.equal(partial.allocation_review_inputs[0].status,"queue_coverage_needed");
  const noRoster=run(queue,q({complete_curator_roster:false,curators:[],tasks:[task("un",{curator_id:null})]})).result;
  assert.equal(noRoster.allocation_review_inputs[0].status,"partial_roster_review");
});
test("invalid scope, observations, duplicate IDs and physically impossible capacity rejected",()=>{
  assert.equal(run(queue,q({tasks:[task("x",{course_id:"other"})]})).error,"course_scope_mismatch");
  assert.equal(run(queue,q({tasks:[task("x",{observed_at:t("08")})]})).error,"invalid_task_times");
  assert.equal(run(queue,q({tasks:[task("x"),task("x")]})).error,"duplicate_id");
  assert.equal(run(queue,q({curators:[curator("cur1",{capacity_minutes:481})]})).error,"capacity_exceeds_window");
  assert.equal(run(queue,q({curators:[curator("cur1",{course_id:"other"})]})).error,"course_scope_mismatch");
  assert.equal(run(queue,q({planning_window_end:t("06")})).error,"invalid_planning_window");
});
test("actual editable criterion feedback preserves exact reviewer evidence and next step",()=>{
  const r=run(feedback,f({observations:[obs("o1","logic","Первый аргумент."),obs("o2","example","Второй пример.",
    {kind:"improvement",comment:"Добавьте связь с тезисом.",next_step:"Объясните, почему пример подтверждает тезис."})]}));
  assert.equal(r.ok,true);assert.equal(r.provider_action,"none");assert.equal(r.result.status,"draft_for_curator_review");
  assert.equal(r.result.reviewed_criteria,2);assert.equal(r.result.criteria[0].observations[0].excerpt_start_utf16,
    f().submission_text.indexOf("Первый аргумент."));
  assert.match(r.result.artifact.text,/Следующий шаг: Объясните/);
  assert.equal(r.result.artifact.mime_type,"text/plain; charset=utf-8");
  assert.ok(!r.result.artifact.text.includes("Введение 😀"));
});
test("missing criterion remains not reviewed; English output and no invented grade",()=>{
  const r=run(feedback,f({language:"en",observations:[obs("o1","logic","Первый аргумент.")]})).result;
  assert.equal(r.reviewed_criteria,1);assert.equal(r.criteria[1].status,"not_reviewed");
  assert.match(r.artifact.text,/No reviewer observation/);
  assert.equal("grade" in r,false);
});
test("foreign submission, rubric revision, unknown criterion and unsupported evidence rejected",()=>{
  assert.equal(run(feedback,f({observations:[obs("x","logic","Первый аргумент.",{submission_id:"other"})]})).error,"observation_scope_mismatch");
  assert.equal(run(feedback,f({observations:[obs("x","logic","Первый аргумент.",{rubric_revision_id:"old"})]})).error,"observation_scope_mismatch");
  assert.equal(run(feedback,f({observations:[obs("x","missing","Первый аргумент.")]})).error,"unknown_criterion");
  assert.equal(run(feedback,f({observations:[obs("x","logic","Invented")]})).error,"excerpt_not_in_submission");
  assert.equal(run(feedback,f({submission_text:"repeat repeat",observations:[obs("x","logic","repeat")]})).error,"ambiguous_excerpt");
  assert.equal(run(feedback,f({observations:[obs("x","logic","Первый аргумент."),obs("x","logic","Первый аргумент.")]})).error,"duplicate_id");
});
test("typed registration and handler fixture",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  const found=[];registerGetcourseCuratorPort({registerTool:(name,metadata,handler)=>found.push({name,metadata,handler})},{z,jsonText:x=>x,appToolMeta:{}});
  assert.deepEqual(found.map(x=>x.name),GETCOURSE_CURATOR_DESCRIPTORS.map(x=>x.name));
  assert.deepEqual(GETCOURSE_CURATOR_REQUIREMENTS,{[queue]:["F373"],[feedback]:["F374"]});
  assert.equal(GETCOURSE_CURATOR_SKILL.id,"luch-getcourse-sales");
  assert.ok(found.every(x=>x.metadata.annotations.readOnlyHint));
  assert.equal((await found[0].handler(q())).ok,true);
  assert.equal((await found[1].handler(f({grade:100}))).isError,true);
});
