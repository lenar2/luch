import test from "node:test";
import assert from "node:assert/strict";
import {executeCrmCRM7 as run} from "../app/core_crm_evidence_crm7.mjs";
import {digest,canonicalText} from "../app/core_getcourse_supplied_data.mjs";
const t="2026-12-07T10:00:00Z",b={account_ref:"ac",workspace_ref:"ws"},base={...b,as_of:t},w={...b,observed_at:t,source_ref:"supplied"},meet={...base,deal_ref:"deal",meeting_ref:"m"};
function get(name,args){let r=run(name,args);assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_status,"not_configured");assert.equal(r.result.external_action_performed,false);return r.result;}
test("F235 distinct deal denominator, no invented conversion",()=>{
  const c={...w,case_ref:"c",cohort_ref:"co",deal_ref:"d",link_verified:true,support_outcome:"resolved"};
  const x=get("crm_support_sales_cohort_review",{...base,cases:[c,{...c,case_ref:"c2"},{...c,case_ref:"c3",deal_ref:"missing"}],sales:[{...w,deal_ref:"d",status:"won"}]});
  assert.equal(x.cohorts[0].case_count,3);assert.equal(x.cohorts[0].closed_deal_denominator,1);assert.equal(x.cohorts[0].unlinked_cases.length,1);assert.equal(x.causal_effect_established,false);
});
test("F342 actual supplied exact version receipt only",()=>{
  const d={...w,document_ref:"doc",revision_ref:"r",sha256:"a".repeat(64)};
  const r={...w,document_ref:"doc",revision_ref:"r",document_sha256:d.sha256,receipt_ref:"s",status:"signed"};
  const x=get("crm_signature_receipt_review",{...base,document:d,receipts:[r,{...r,receipt_ref:"other",revision_ref:"old"}]});
  assert.equal(x.status,"supplied_signed");assert.equal(x.unmatched_receipts.length,1);assert.equal(x.signature_performed,false);assert.equal(x.legal_validity_verified,false);
});
test("F343 brief keeps open questions and exact source",()=>{
  const e={...w,deal_ref:"deal",evidence_ref:"one",kind:"question",text:"Confirm delivery date",status:"open"};
  const x=get("crm_meeting_evidence_brief",{...meet,evidence:[e]});
  assert.equal(x.sections.open_questions[0].source_ref,"supplied");assert.equal(x.meeting_scheduled,false);
  assert.equal(run("crm_meeting_evidence_brief",{...meet,evidence:[{...e,deal_ref:"another"}]}).error,"scope_mismatch");
});
test("F344 quote evidence with original timing; unmatched excluded",()=>{
  const segments=[{segment_ref:"s",speaker_ref:"p",start_ms:0,end_ms:1000,text:"I will send the draft."}];
  const record={...w,deal_ref:"deal",meeting_ref:"m",record_ref:"r",record_sha256:digest(canonicalText(segments)),authorized:true,segments};
  const c={commitment_ref:"a",segment_ref:"s",quote:"send the draft",task_text:"Send draft",responsible_ref:"p",due_at:null,status:"explicit",source_ref:"human-note"};
  const x=get("crm_meeting_commitment_review",{...meet,record,commitments:[c,{...c,commitment_ref:"b",quote:"not there"}]});
  assert.equal(x.reviewed[0].status,"explicit_supplied_literal_evidence");assert.equal(x.reviewed[0].segment_source.end_ms,1000);assert.equal(x.reviewed[1].status,"quote_not_matched");assert.equal(x.tasks_created,false);
});
test("F344: only a complete quoted span supports the commitment", () => {
  const segments = [{ segment_ref: "s", speaker_ref: "p", start_ms: 100, end_ms: 700, text: "Оплачу 500 рублей." }];
  const record = { ...w, deal_ref: "deal", meeting_ref: "m", record_ref: "r", record_sha256: digest(canonicalText(segments)),
    authorized: true, segments };
  const exact = { commitment_ref: "exact", segment_ref: "s", quote: "Оплачу 500", task_text: "Оплатить 500 рублей",
    responsible_ref: "p", due_at: null, status: "explicit", source_ref: "human-note" };
  const commitments = [
    exact,
    { ...exact, commitment_ref: "short_amount", quote: "Оплачу 50", task_text: "Оплатить 50 рублей" },
    { ...exact, commitment_ref: "partial_word", quote: "плачу 500" }
  ];
  const result = get("crm_meeting_commitment_review", { ...meet, record, commitments });

  assert.equal(result.reviewed[0].status, "explicit_supplied_literal_evidence");
  assert.deepEqual(result.reviewed[0].segment_source, { record_ref: "r", segment_ref: "s", start_ms: 100,
    end_ms: 700, speaker_ref: "p", source_ref: record.source_ref });
  for (const reviewed of result.reviewed.slice(1)) {
    assert.equal(reviewed.status, "quote_not_matched", reviewed.commitment_ref);
    assert.equal(reviewed.segment_source, null);
  }
  assert.equal(result.tasks_created, false);
});
test("F344: only a complete grouped amount supports a commitment", () => {
  for (const separator of [" ", "\u00a0", "\u202f"]) {
    const amount = ["100", "000", "000"].join(separator);
    const segments = [{ segment_ref: "s", speaker_ref: "p", start_ms: 100, end_ms: 700, text: " Оплачу " + amount + " рублей." }];
    const record = { ...w, deal_ref: "deal", meeting_ref: "m", record_ref: "r", record_sha256: digest(canonicalText(segments)),
      authorized: true, segments };
    const exact = { commitment_ref: "exact", segment_ref: "s", quote: "Оплачу " + amount, task_text: "Оплатить " + amount,
      responsible_ref: "p", due_at: null, status: "explicit", source_ref: "human-note" };
    const commitments = [
      exact,
      { ...exact, commitment_ref: "padded_exact", quote: " " + exact.quote + " " },
      { ...exact, commitment_ref: "padded_prefix", quote: "Оплачу 100" + separator },
      { ...exact, commitment_ref: "padded_suffix", quote: separator + ["000", "000"].join(separator) + " рублей" },
      { ...exact, commitment_ref: "prefix", quote: "Оплачу 100" },
      { ...exact, commitment_ref: "suffix", quote: ["000", "000"].join(separator) + " рублей" }
    ];
    const result = get("crm_meeting_commitment_review", { ...meet, record, commitments });

    assert.equal(result.reviewed[0].status, "explicit_supplied_literal_evidence");
    assert.equal(result.reviewed[0].segment_source.start_ms, 100);
    assert.equal(result.reviewed[1].status, "explicit_supplied_literal_evidence");
    assert.deepEqual(result.reviewed[1].segment_source, result.reviewed[0].segment_source);
    for (const reviewed of result.reviewed.slice(2)) {
      assert.equal(reviewed.status, "quote_not_matched", reviewed.commitment_ref);
      assert.equal(reviewed.segment_source, null);
    }
    assert.equal(result.tasks_created, false);
  }
});
