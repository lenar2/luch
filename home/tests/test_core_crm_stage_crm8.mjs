import test from "node:test";
import assert from "node:assert/strict";
import {executeCrmCRM8 as run} from "../app/core_crm_stage_crm8.mjs";
import {digest} from "../app/core_getcourse_supplied_data.mjs";
const t="2026-12-07T10:00:00Z",b={account_ref:"ac",workspace_ref:"ws"},base={...b,as_of:t},w={...b,observed_at:t,source_ref:"supplied"},d={...w,deal_ref:"d",stage_ref:"new",revision_ref:"r",state:"open"};
function get(name,args){let r=run(name,args);assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_status,"not_configured");assert.equal(r.result.external_action_performed,false);return r.result;}
test("F200 supplied stage count and unique observed transition",()=>{
  const c={...w,event_ref:"e",deal_ref:"d",from_stage_ref:"new",to_stage_ref:"proposal",occurred_at:t};
  const x=get("crm_stage_snapshot_report",{...base,period_start:t,period_end:t,deals:[d,{...d,deal_ref:"d2",state:"won"}],changes:[c,{...c,event_ref:"e2"},{...c,event_ref:"e3",deal_ref:"absent"}]});
  assert.equal(x.stage_rows[0].open,1);assert.equal(x.stage_rows[0].won,1);assert.equal(x.changes[0].event_count,2);assert.equal(x.changes[0].unique_deal_count,1);assert.equal(x.unknown_changes.length,1);
});
test("F331 literal fields not invented and conflicts retained",()=>{
  const text="Budget 200 USD; deadline Friday",e={...w,deal_ref:"d",excerpt_ref:"e",text,text_sha256:digest(text)};
  const c={candidate_ref:"b",field:"budget",excerpt_ref:"e",quote:"Budget 200 USD",value_literal:"200 USD",source_ref:"review"};
  const x=get("crm_literal_field_review",{...base,deal_ref:"d",excerpts:[e],candidates:[c,{...c,candidate_ref:"bad",value_literal:"300 USD"}]});
  assert.equal(x.fields[1].proposed_literal,"200 USD");assert.equal(x.fields[1].unmatched.length,1);assert.equal(x.fields[2].status,"unknown");assert.equal(x.crm_written,false);
});
test("F332 confirmed same-revision event preview only",()=>{
  const r={rule_ref:"rule",from_stage_ref:"new",to_stage_ref:"proposal",kind:"proposal_sent",source_ref:"rule"};
  const e={...w,event_ref:"e",deal_ref:"d",kind:"proposal_sent",status:"confirmed",occurred_at:t,record_revision_ref:"r"};
  const args={...base,current:d,expected_revision_ref:"r",rules:[r],events:[e]};
  let x=get("crm_stage_event_review",args);assert.equal(x.proposed_stage_ref,"proposal");assert.equal(x.stage_changed,false);
  assert.equal(get("crm_stage_event_review",{...args,expected_revision_ref:"old"}).proposed_stage_ref,null);
  assert.equal(get("crm_stage_event_review",{...args,events:[{...e,status:"pending"}]}).proposed_stage_ref,null);
});
test("F200 a same-stage observation does not inflate transition totals",()=>{
  const c={...w,event_ref:"transition",deal_ref:"d",from_stage_ref:"new",to_stage_ref:"proposal",occurred_at:t};
  const x=get("crm_stage_snapshot_report",{...base,period_start:t,period_end:t,deals:[d],changes:[c,{...c,event_ref:"reaffirmed",to_stage_ref:"new"}]});
  assert.deepEqual(x.changes.map(row=>[row.from_stage_ref,row.to_stage_ref,row.event_count]),[["new","proposal",1]]);
  assert.deepEqual(x.unknown_changes,[{event_ref:"reaffirmed",reason:"stage_unchanged",source_ref:"supplied"}]);
});
test("F331 literal budgets cannot truncate an excerpt or a quoted amount",()=>{
  const text="Budget 1200 USD; adjustment −200 USD.",e={...w,deal_ref:"d",excerpt_ref:"e",text,text_sha256:digest(text)};
  const c={candidate_ref:"exact",field:"budget",excerpt_ref:"e",quote:"Budget 1200 USD",value_literal:"1200 USD",source_ref:"review"};
  const x=get("crm_literal_field_review",{...base,deal_ref:"d",excerpts:[e],candidates:[c,
    {...c,candidate_ref:"truncated_quote",quote:"200 USD",value_literal:"200 USD"},
    {...c,candidate_ref:"truncated_value",value_literal:"200 USD"},
    {...c,candidate_ref:"lost_sign",quote:"adjustment −200 USD",value_literal:"200 USD"}]});
  assert.equal(x.fields[1].proposed_literal,"1200 USD");
  assert.deepEqual(x.fields[1].unmatched.map(r=>r.candidate_ref),["truncated_quote","truncated_value","lost_sign"]);
});
test("F331: a budget literal cannot omit groups of digits", () => {
  for (const separator of [" ", "\u00a0", "\u202f"]) {
    const amount = ["100", "000"].join(separator);
    const text = " Бюджет " + amount + " рублей на запуск.";
    const excerpt = { ...w, deal_ref: "d", excerpt_ref: "e", text, text_sha256: digest(text) };
    const exact = { candidate_ref: "exact", field: "budget", excerpt_ref: "e", quote: "Бюджет " + amount + " рублей",
      value_literal: amount, source_ref: "review" };
    const result = get("crm_literal_field_review", { ...base, deal_ref: "d", excerpts: [excerpt], candidates: [
      exact,
      { ...exact, candidate_ref: "padded_exact", quote: " " + exact.quote + " " },
      { ...exact, candidate_ref: "padded_prefix", quote: "Бюджет 100" + separator, value_literal: "100" },
      { ...exact, candidate_ref: "padded_suffix", quote: separator + "000 рублей", value_literal: "000" },
      { ...exact, candidate_ref: "short_quote", quote: "Бюджет 100", value_literal: "100" },
      { ...exact, candidate_ref: "short_value", value_literal: "100" },
      { ...exact, candidate_ref: "tail_value", value_literal: "000" }
    ] });
    const budget = result.fields.find(row => row.field === "budget");

    assert.deepEqual(budget.accepted.map(row => row.candidate_ref), ["exact", "padded_exact"]);
    assert.equal(budget.proposed_literal, amount);
    assert.deepEqual(budget.unmatched.map(row => row.candidate_ref),
      ["padded_prefix", "padded_suffix", "short_quote", "short_value", "tail_value"]);
    assert.equal(result.crm_written, false);
  }
});
