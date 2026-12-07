import test from "node:test";
import assert from "node:assert/strict";
import {executeInboxINB1,INB1_NAMES,INB1_REQUIREMENTS} from "../app/core_inbox_intelligence_inb1.mjs";
const as_of="2026-12-06T16:00:00Z",account_ref="support",at="2026-12-05T00:00:00Z";
function run(name,args){const r=executeInboxINB1(name,args);assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_status,"not_configured");assert.equal(r.provider_action,"none");return r.result;}
const calendar={account_ref,calendar_ref:"business",responsible_ref:null,timezone:"UTC",observed_at:at,coverage:"complete",
  coverage_window:{start_at:"2026-12-06T00:00:00Z",end_at:"2026-12-07T00:00:00Z"},source_ref:"calendar",
  intervals:[{start_at:"2026-12-06T09:00:00Z",end_at:"2026-12-06T17:00:00Z",kind:"business",source_ref:"work"},
    {start_at:"2026-12-06T11:00:00Z",end_at:"2026-12-06T13:00:00Z",kind:"on_call",source_ref:"on-call"}],
  holidays:[{start_at:"2026-12-06T10:00:00Z",end_at:"2026-12-06T12:00:00Z",source_ref:"holiday"}]};
test("F309: union business and permitted on-call intervals, subtract holiday without double count",()=>{
  const r=run("inbox_business_availability_review",{as_of,account_ref,calendar,requested_responsible_ref:null,
    query_window:{start_at:"2026-12-06T09:00:00Z",end_at:"2026-12-06T17:00:00Z"},include_on_call:true,allow_on_call_during_holidays:true});
  assert.equal(r.exact_working_ms,7*3600000);assert.equal(r.coverage_exact,true);assert.equal(r.effective_intervals.length,2);
  assert.equal(r.actual_availability_checked,false);
});
const basePolicy={policy_ref:"default",metric:"first_response",priority:1,tariff_ref:null,client_class:null,issue_type:null,target_minutes:360,
  clock:"business",calendar_ref:"business",calendar_scope:"team",include_on_call:false,allow_on_call_during_holidays:false,source_ref:"policy"};
const premium={...basePolicy,policy_ref:"premium",tariff_ref:"premium",target_minutes:180};
const supportCase={account_ref,thread_ref:"thread",received_at:"2026-12-06T09:00:00Z",tariff_ref:"premium",client_class:null,issue_type:null,responsible_ref:"support",
  first_response_at:null,resolved_at:null,first_response_coverage:"complete",resolution_coverage:"unknown",source_ref:"case"};
const review={as_of,account_ref,policies:[basePolicy,premium],calendars:[calendar],cases:[supportCase]};
test("F305: specific tariff SLA and actual business deadline; missing completion evidence distinct",()=>{
  const r=run("inbox_sla_policy_review",review);
  assert.equal(r.rows[0].policy_ref,"premium");assert.equal(r.rows[0].due_at,"2026-12-06T14:00:00Z");
  assert.equal(r.rows[0].status,"overdue");assert.equal(r.rows[0].exact_overdue_clock_ms,2*3600000);
  const missing=run("inbox_sla_policy_review",{...review,cases:[{...supportCase,first_response_coverage:"partial"}]});
  assert.equal(missing.rows[0].status,"completion_evidence_missing");
});
test("F307: overdue recommendation only, stable draft key",()=>{
  const args={review,escalation_rules:[{escalation_rule_ref:"rule",policy_ref:"premium",minimum_overdue_clock_minutes:60,responsible_ref:"manager",source_ref:"escalation-policy"}],already_escalated_draft_ids:[]};
  const r=run("inbox_sla_escalation_review",args);
  assert.equal(r.drafts[0].suggested_responsible_ref,"manager");assert.equal(r.drafts[0].status,"draft_ready");assert.equal(r.notification_sent,false);
  const again=run("inbox_sla_escalation_review",{...args,already_escalated_draft_ids:[r.drafts[0].draft_id]});
  assert.equal(again.drafts[0].status,"previous_escalation_id_supplied");
});
test("F322: supplied satisfaction rate and explicit unresolved case review",()=>{
  const c={account_ref,case_ref:"c1",thread_ref:"t1",resolution_state:"resolved",resolved_at:"2026-12-06T10:00:00Z",
    survey_ref:"survey",survey_delivery:"delivered",source_ref:"case"};
  const r=run("inbox_satisfaction_review",{as_of,account_ref,case_coverage:"complete",cases:[c,{...c,case_ref:"c2",thread_ref:"t2",survey_ref:null,survey_delivery:"not_sent"}],
    responses:[{response_ref:"r1",case_ref:"c1",survey_ref:"survey",score:2,issue_resolved:false,observed_at:"2026-12-06T12:00:00Z",source_ref:"survey-response"}],
    satisfied_score_min:4,prepare_draft_for_case_refs:["c2"],rating_question:"How satisfied are you?",resolution_question:"Was the issue resolved?"});
  assert.deepEqual(r.metrics.satisfied_ratio,{numerator:"0",denominator:"1"});assert.deepEqual(r.reopen_review_case_refs,["c1"]);
  assert.equal(r.survey_drafts[0].status,"draft_ready");assert.equal(r.case_reopened,false);assert.equal(r.survey_sent,false);
});
test("F323: repeat topic only from distinct unresolved supplied cases",()=>{
  const c={account_ref,case_ref:"c1",thread_ref:"t1",topic_ref:"access",topic_label:"Access",question_excerpt:"Where is access?",
    resolution_state:"unresolved",knowledge_state:"missing",article_ref:null,observed_at:"2026-12-06T12:00:00Z",source_ref:"case-evidence"};
  const r=run("inbox_repeated_knowledge_gap_review",{as_of,account_ref,case_coverage:"partial",
    cases:[c,{...c,case_ref:"c2",thread_ref:"t2",knowledge_state:"insufficient",article_ref:"article1"},{...c,case_ref:"c3",thread_ref:"t3",topic_ref:null,topic_label:null}],
    minimum_unresolved_cases:2,sample_limit:2});
  assert.deepEqual(r.repeated_topic_refs,["access"]);assert.equal(r.topics[0].unresolved_case_count,2);assert.equal(r.uncertain_cases.length,1);
  assert.equal(r.knowledge_base_changed,false);
});
test("F322: exact response contradicts not_sent; no score or duplicate survey draft",()=>{
  const c={account_ref,case_ref:"c1",thread_ref:"t1",resolution_state:"resolved",resolved_at:"2026-12-06T10:00:00Z",
    survey_ref:"survey",survey_delivery:"not_sent",source_ref:"case"};
  const response={response_ref:"r1",case_ref:"c1",survey_ref:"survey",score:5,issue_resolved:true,observed_at:"2026-12-06T12:00:00Z",source_ref:"survey-response"};
  const args={as_of,account_ref,case_coverage:"complete",cases:[c],responses:[response],satisfied_score_min:4,
    prepare_draft_for_case_refs:["c1"],rating_question:"Rate the service",resolution_question:"Was it resolved?"};
  const r=run("inbox_satisfaction_review",args);
  assert.equal(r.cases[0].response_status,"conflicting_response");assert.equal(r.cases[0].score,null);
  assert.deepEqual(r.cases[0].response_refs,["r1"]);assert.equal(r.metrics.responded_case_count,0);
  assert.equal(r.metrics.scored_case_count,0);assert.equal(r.metrics.satisfied_ratio,null);
  assert.equal(r.survey_drafts[0].status,"survey_delivery_conflicts_with_response");
  assert.deepEqual(r.survey_drafts[0].questions,[]);assert.equal(r.survey_sent,false);
  const earlier=run("inbox_satisfaction_review",{...args,responses:[{...response,observed_at:"2026-12-06T09:00:00Z"}]});
  assert.equal(earlier.unmatched_responses[0].reason,"response_before_supplied_resolution");
  assert.equal(earlier.survey_drafts[0].status,"survey_delivery_conflicts_with_response");
  const clean=run("inbox_satisfaction_review",{...args,responses:[{...response,survey_ref:"different"}]});
  assert.equal(clean.survey_drafts[0].status,"draft_ready");assert.equal(clean.metrics.scored_case_count,0);
});
test("five canonical F-IDs and exact shared names",()=>{
  assert.equal(INB1_NAMES.length,5);assert.equal(new Set(INB1_NAMES).size,5);
  assert.deepEqual(Object.values(INB1_REQUIREMENTS).flat(),["F309","F305","F307","F322","F323"]);
});
