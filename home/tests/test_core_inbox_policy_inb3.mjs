import test from "node:test";
import assert from "node:assert/strict";
import {executeInboxINB3 as run,INB3_NAMES,INB3_REQUIREMENTS} from "../app/core_inbox_policy_inb3.mjs";
const t="2026-12-07T10:00:00Z",b={account_ref:"ac",workspace_ref:"brand"},base={...b,as_of:t};
const observed={...b,observed_at:t,source_ref:"supplied-record"};
function get(name,args){
  const r=run(name,args);
  assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_action,"none");
  assert.equal(r.provider_status,"not_configured");assert.equal(r.result.external_action_performed,false);
  return r.result;
}
test("F304 exact language/skill/available rule fit; no route",()=>{
  const c={...observed,case_ref:"case1",language:"ru",topic:"access"};
  const rules=[{...b,rule_ref:"a",queue_ref:"q1",language:"RU",topic:"access",required_skills:["access"],priority:20,source_ref:"rule-a"},
    {...b,rule_ref:"b",queue_ref:"q2",language:"ru",topic:"access",required_skills:["access"],priority:50,source_ref:"rule-b"}];
  const qs=[{...observed,queue_ref:"q1",skills:["access"],availability:"available"},{...observed,queue_ref:"q2",skills:["sales"],availability:"available"}];
  const x=get("inbox_queue_rule_review",{...base,case:c,rules,queues:qs});
  assert.equal(x.recommended_queue_ref,"q1");assert.equal(x.routed,false);
  assert.deepEqual(x.reviews[1].reasons,["required_skill_missing"]);
});
test("F306 actual critical and due evidence; compare only same currency",()=>{
  const a={...observed,case_ref:"a",state:"open",critical:"not_observed",hot_lead:"confirmed",unpaid_order:"unknown",
    due_at:null,expected_benefit_minor:1000,currency:"USD",benefit_source_ref:"estimate"};
  const x=get("inbox_case_priority_review",{...base,priority_order:["critical","overdue","due_soon","hot_lead","unpaid_order","ordinary"],
    due_soon_minutes:30,comparison_currency:"USD",cases:[a,{...a,case_ref:"b",critical:"confirmed",currency:"EUR"},
      {...a,case_ref:"c",expected_benefit_minor:3000},{...a,case_ref:"closed",state:"resolved"}]});
  assert.deepEqual(x.rows.map(r=>r.case_ref),["b","c","a"]);
  assert.equal(x.rows[0].expected_benefit_minor,null);assert.equal(x.excluded[0].case_ref,"closed");assert.equal(x.queue_changed,false);
});
test("F317 approved style correction supersedes exact prior same scope; no raw text or learning",()=>{
  const e={...observed,style_scope:"business",example_ref:"e",approved:true,language:"ru",response_text:"Здравствуйте! Вот результат."};
  const c={...observed,style_scope:"business",correction_ref:"old",approved:true,language:"ru",dimension:"tone",directive:"Подробно",replaces_ref:null,observed_at:"2026-12-06T10:00:00Z"};
  const x=get("inbox_style_correction_card",{...base,style_scope:"business",language:"ru",examples:[e],
    corrections:[c,{...c,correction_ref:"new",directive:"Кратко",replaces_ref:"old",observed_at:t}]});
  assert.equal(x.observed_median_words,3);assert.equal(x.rules[0].active[0].directive,"Кратко");
  assert.deepEqual(x.superseded_correction_refs,["old"]);assert.equal(x.model_trained,false);
  assert.ok(!JSON.stringify(x).includes(e.response_text));
  assert.equal(run("inbox_style_correction_card",{...base,style_scope:"personal",language:"ru",examples:[e],corrections:[]}).error,"scope_mismatch");
});
test("F320 next action grounded in supplied missing record; unresolved previous attempt takes priority",()=>{
  const c={...observed,case_ref:"c",state:"open",need:"payment",object_ref:"order1",record_state:"unverified",prior_action:"none"};
  const x=get("inbox_case_next_action_review",{...base,case:c});
  assert.equal(x.recommended_step,"check_payment_record");assert.equal(x.action_executed,false);
  assert.equal(get("inbox_case_next_action_review",{...base,case:{...c,prior_action:"unresolved"}}).recommended_step,"review_prior_action_receipt");
});
test("four exact typed names and requirement coverage",()=>{
  assert.equal(INB3_NAMES.length,4);assert.deepEqual(Object.values(INB3_REQUIREMENTS).flat(),["F304","F306","F317","F320"]);
});
test("F320 a resolved payment record does not close an open support case",()=>{
  const c={...observed,case_ref:"c",state:"open",need:"payment",object_ref:"order1",record_state:"resolved",prior_action:"none"};
  const review=overrides=>get("inbox_case_next_action_review",{...base,case:{...c,...overrides}});
  assert.equal(review().status,"recommendation");
  assert.equal(review().recommended_step,"review_case_after_record_resolution");
  assert.equal(review({prior_action:"unresolved"}).recommended_step,"review_prior_action_receipt");
  assert.equal(review({state:"unknown"}).status,"case_state_unknown");
  assert.equal(review({state:"resolved"}).status,"already_resolved");
});
