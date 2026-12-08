import test from "node:test";
import assert from "node:assert/strict";
import {executeKnowledgeKNOW1,KNOW1_DESCRIPTORS,KNOW1_REQUIREMENTS,KNOW1_SKILLS} from "../app/core_knowledge_intelligence_know1.mjs";
import {digest,canonicalText} from "../app/core_getcourse_supplied_data.mjs";
const as_of="2026-12-07T08:00:00Z",at="2026-12-06T00:00:00Z",account_ref="source-account",project_ref="source-project";
function run(name,args){const r=executeKnowledgeKNOW1(name,args);assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_action,"none");assert.equal(r.provider_status,"not_configured");return r.result;}
function methodArgs(){
  const first={kind:"summarize_records",parameter_keys:["account","topic"],depends_on:[],acceptance:"source_refs_preserved"};
  const old={kind:"format_report",parameter_keys:["project"],depends_on:["step-one"],acceptance:"format_valid"};
  const corrected={...old,kind:"review_text",acceptance:"human_review_recorded"};
  return {as_of,account_ref,project_ref,template_id:"monthly-report",domain:"project_status_report",
    task:{task_id:"private-source-task",account_ref,project_ref,status:"confirmed_completed",verified_at:at,result_ref:"private-result"},
    parameters:[{key:"account",type:"account_reference",required:true},{key:"project",type:"project_reference",required:true},{key:"topic",type:"text",required:true}],
    steps:[{step_id:"step-one",position:1,plan:first,verified:true,evidence_ref:"private-step-one"},{step_id:"step-two",position:2,plan:old,verified:true,evidence_ref:"private-step-two"}],
    corrections:[{correction_id:"c1",step_id:"step-two",expected_plan_digest:digest(canonicalText(old)),replacement:corrected,approved:true,verified_result_ref:"private-corrected-result",observed_at:at,source_ref:"private-correction"}]};
}
const method=()=>run("learning_method_card_capture",methodArgs());
test("F430: capture confirmed method and apply exact verified correction without copying source context",()=>{
  const r=method();
  assert.equal(r.card.steps[1].kind,"review_text");assert.deepEqual(r.card.steps[1].depends_on_positions,[1]);
  assert.equal(r.applied_corrections.length,1);assert.equal(r.card_digest,digest(canonicalText(r.card)));
  assert.equal(r.artifact.sha256,digest(r.artifact.text));
  assert.equal(r.artifact.text.includes("private-"),false);assert.equal(r.artifact.text.includes(account_ref),false);
  assert.equal(r.runtime_skill_created,false);
});
test("F430: unresolved verified corrections do not export a disputed method", () => {
  const args = methodArgs();
  const [first] = args.corrections;
  const conflicting = { ...first, correction_id: "c2", replacement: { ...first.replacement, kind: "format_table" } };
  const corrections = [first, conflicting];
  const result = run("learning_method_card_capture", { ...args, corrections });
  assert.equal(result.status, "correction_conflict_requires_review");
  assert.deepEqual(result.unresolved_correction_step_ids, ["step-two"]);
  assert.equal(result.card, null);
  assert.equal(result.artifact, null);
  const resolved = run("learning_method_card_capture", { ...args, corrections: [
    ...corrections, { ...first, correction_id: "c3", observed_at: "2026-12-06T01:00:00Z" }
  ] });
  assert.equal(resolved.status, "supplied_confirmed_method_captured");
  assert.equal(resolved.card.steps[1].kind, "review_text");
});
test("F431: bind only destination values to exact portable card",()=>{
  const old=method(),dest={account_ref:"dest-account",project_ref:"dest-project"};
  const args={...dest,card:old.card,expected_card_digest:old.card_digest,
    bindings:[{key:"account",value:dest.account_ref},{key:"project",value:dest.project_ref},{key:"topic",value:"December report"}]};
  const r=run("learning_method_card_instantiate",args);
  assert.equal(r.status,"ready_manual_checklist");assert.equal(r.parameters[0].value,dest.account_ref);
  assert.equal(r.execution_performed,false);assert.equal(r.artifact.text.includes(account_ref),false);
  const missing=run("learning_method_card_instantiate",{...args,bindings:args.bindings.slice(0,2)});
  assert.deepEqual(missing.missing_required_parameters,["topic"]);
  const wrong=executeKnowledgeKNOW1("learning_method_card_instantiate",{...args,bindings:[{key:"account",value:account_ref}]});
  assert.equal(wrong.error,"destination_scope_mismatch");
});
test("F431: missing prerequisites propagate through the manual checklist", () => {
  const portable = method().card;
  const card = { ...portable, steps: [...portable.steps,
    { position: 3, kind: "format_report", acceptance: "format_valid", parameter_keys: [], depends_on_positions: [2] }] };
  const dest = { account_ref: "dest-account", project_ref: "dest-project" };
  const bindings = [{ key: "account", value: dest.account_ref }, { key: "project", value: dest.project_ref }];
  const apply = supplied => run("learning_method_card_instantiate", {
    ...dest, card, expected_card_digest: digest(canonicalText(card)), bindings: supplied
  });
  const missing = apply(bindings);
  assert.deepEqual(missing.steps.map(step => step.blocked_by_positions), [[], [1], [2]]);
  assert.deepEqual(missing.steps.map(step => step.missing_required_parameters), [["topic"], [], []]);
  const ready = apply([...bindings, { key: "topic", value: "December report" }]);
  assert.equal(ready.status, "ready_manual_checklist");
  assert.deepEqual(ready.steps.map(step => step.blocked_by_positions), [[], [], []]);
  assert.equal(ready.execution_performed, false);
});
const row=(row_id,group,amount)=>({row_id,source_ref:"row-"+row_id,cells:[{column_id:"group",value:group},{column_id:"amount",value:amount}]});
const table={account_ref,dataset_ref:"report",revision:"r1",snapshot_at:at,source_ref:"supplied-table",completeness:"partial",
  columns:[{column_id:"group",data_type:"text",nullable:false},{column_id:"amount",data_type:"integer",nullable:true}],
  rows:[row("r1","A",10),row("r2","A",30),row("r3","B",-2),row("r4","B",null)]};
test("F249: local typed selection, projection, ordering, pagination",()=>{
  const r=run("research_supplied_table_query",{as_of,account_ref,table,filters:[{column_id:"amount",op:"gte",operand:0}],projection:["amount"],sort:[{column_id:"amount",direction:"desc"}],offset:0,limit:1});
  assert.equal(r.matching_row_count,2);assert.equal(r.rows[0].row_id,"r2");assert.equal(r.rows[0].cells[0].value,30);
  assert.equal(r.next_offset,1);assert.equal(r.completeness,"partial");assert.equal(r.provider_query_performed,false);
});
test("F249: grouped exact aggregate, null and empty count distinctions",()=>{
  const aggregates=[{alias:"rows",operation:"count_rows",column_id:null},{alias:"present",operation:"count_non_null",column_id:"amount"},
    {alias:"total",operation:"sum_integer",column_id:"amount"},{alias:"mean",operation:"avg_integer",column_id:"amount"}];
  const args={as_of,account_ref,table,filters:[],group_by:["group"],aggregates,limit:20};
  const r=run("research_supplied_table_aggregate",args);
  assert.equal(r.groups[0].aggregates[2].value,"40");
  assert.deepEqual(r.groups[0].aggregates[3].value,{numerator:"40",denominator:"2"});
  assert.equal(r.groups[1].aggregates[1].value,1);assert.equal(r.groups[1].aggregates[2].value,"-2");
  const empty=run("research_supplied_table_aggregate",{...args,group_by:[],filters:[{column_id:"amount",op:"gt",operand:1000}]});
  assert.equal(empty.groups[0].aggregates[0].value,0);assert.equal(empty.groups[0].aggregates[2].value,null);
});
test("F249: grouped aggregates can continue beyond the first 200 groups", () => {
  const many = { ...table, rows: Array.from({ length: 203 }, (_, i) => row("r" + i, String(i).padStart(3, "0"), i)) };
  const args = { as_of, account_ref, table: many, filters: [], group_by: ["group"],
    aggregates: [{ alias: "rows", operation: "count_rows", column_id: null }], limit: 200 };
  const first = run("research_supplied_table_aggregate", args);
  assert.equal(first.group_count, 203);
  assert.equal(first.returned_group_count, 200);
  assert.equal(first.next_offset, 200);
  const more = run("research_supplied_table_aggregate", { ...args, offset: first.next_offset });
  assert.deepEqual(more.groups.map(group => group.group_values[0].value), ["200", "201", "202"]);
  assert.equal(more.group_count, first.group_count);
  assert.equal(more.next_offset, null);
});
test("F434: compare same task including failed attempts in measured cost",()=>{
  const task_digest="a".repeat(64),contract_revision="review1",measurement_basis_id="full-outcome";
  const common={account_ref,task_digest,contract_revision,measurement_basis_id,observed_at:at,
    outcome:"completed",result_verified:true,quality_bps:9000,elapsed_ms:1000,elapsed_coverage:"complete",currency:"USD",cost_coverage:"complete",source_ref:"supplied-trial"};
  const q=(trial_id,candidate_ref,cost_minor,more={})=>({...common,trial_id,candidate_ref,cost_minor,...more});
  const r=run("execution_same_task_benchmark",{as_of,account_ref,task_kind:"project_status_report",task_digest,
    contract_revision,measurement_basis_id,window:{start_at:"2026-12-05T00:00:00Z",end_at:"2026-12-07T00:00:00Z"},
    currency:"USD",candidate_refs:["A","B"],policy:{minimum_trials:2,minimum_quality_bps:8000,minimum_verified_success_rate_bps:5000,preferred_metric:"cost_per_verified_success"},
    observations:[q("a1","A",60),q("a2","A",40,{outcome:"failed",result_verified:false,quality_bps:null,elapsed_ms:3000}),
      q("b1","B",60),q("b2","B",60),q("x","A",1,{task_digest:"b".repeat(64)})]});
  assert.equal(r.recommended_candidate_ref,"B");
  assert.deepEqual(r.candidates[0].cost_per_verified_success,{numerator:"100",denominator:"1"});
  assert.deepEqual(r.candidates[1].cost_per_verified_success,{numerator:"120",denominator:"2"});
  assert.equal(r.candidates[0].observed_elapsed_p95_ms,3000);assert.equal(r.excluded_observations[0].reason,"different_task");
  assert.equal(r.route_changed,false);assert.equal(r.significance_claimed,false);
});
test("five descriptors cover four canonical F-IDs in existing profiles",()=>{
  assert.equal(KNOW1_DESCRIPTORS.length,5);assert.equal(new Set(KNOW1_DESCRIPTORS.map(x=>x.name)).size,5);
  assert.deepEqual([...new Set(Object.values(KNOW1_REQUIREMENTS).flat())].sort(),["F249","F430","F431","F434"]);
  assert.equal(KNOW1_SKILLS.length,3);
});
