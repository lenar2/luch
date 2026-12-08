import test from "node:test";
import assert from "node:assert/strict";
import {executeInboxINB2,INB2_NAMES,INB2_REQUIREMENTS} from "../app/core_inbox_intelligence_inb2.mjs";
import {canonicalText,digest} from "../app/core_getcourse_supplied_data.mjs";
const as_of="2026-12-07T08:00:00Z",account_ref="support",at="2026-12-06T00:00:00Z";
function run(name,args){const r=executeInboxINB2(name,{as_of,account_ref,...args});assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_status,"not_configured");assert.equal(r.provider_action,"none");return r.result;}
test("F310: exact same-issue evidence across channels and no duplicate confirmed action",()=>{
  const c={account_ref,case_ref:"c1",channel_ref:"email",thread_ref:"t1",issue_ref:"issue",issue_link_status:"verified",link_source_ref:"proof",state:"open",source_ref:"case"};
  const cases=[c,{...c,case_ref:"c2",channel_ref:"chat",thread_ref:"t2"},{...c,case_ref:"c3",channel_ref:"other",thread_ref:"t3",issue_link_status:"candidate"}];
  const r=run("inbox_repeated_issue_review",{cases,receipts:[{account_ref,receipt_ref:"r1",case_ref:"c1",issue_ref:"issue",action_key:"answer1",action_kind:"answer",
    attempt_ref:"a1",status:"confirmed",observed_at:at,source_ref:"receipt"}]});
  assert.equal(r.issues[0].distinct_thread_count,2);assert.equal(r.uncertain_cases.length,1);
  assert.equal(r.issues[0].action_reviews[0].recommendation,"do_not_duplicate_confirmed_action");assert.equal(r.identity_merge_performed,false);
});
test("F310: one thread's failure cannot resolve a different thread's attempt", () => {
  const first = { account_ref, case_ref: "c1", channel_ref: "email", thread_ref: "t1", issue_ref: "issue",
    issue_link_status: "verified", link_source_ref: "proof", state: "open", source_ref: "case" };
  const second = { ...first, case_ref: "c2", channel_ref: "chat", thread_ref: "t2" };
  const accepted = { account_ref, receipt_ref: "r1", case_ref: "c1", issue_ref: "issue", action_key: "answer1",
    action_kind: "answer", attempt_ref: "local1", status: "accepted", observed_at: at, source_ref: "receipt" };
  const failed = { ...accepted, receipt_ref: "r2", case_ref: "c2", status: "failed", observed_at: "2026-12-06T00:01:00Z" };
  const status = (cases, receipts) => run("inbox_repeated_issue_review", { cases, receipts }).issues[0].action_reviews[0];
  const review = status([first, second], [accepted, failed]);
  assert.equal(review.status, "existing_action_unresolved");
  assert.deepEqual(review.attempts.map(({ channel_ref, thread_ref, status }) => [channel_ref, thread_ref, status]),
    [["email", "t1", "accepted"], ["chat", "t2", "failed"]]);
  assert.equal(status([first, { ...first, case_ref: "c2" }], [accepted, failed]).status, "failed_receipts_only");
});
test("F311: three-way merge preserves human changes and flags new context",()=>{
  const thread_ref="thread",draft_ref="draft";
  const seed={account_ref,thread_ref,draft_ref,observed_at:at,source_ref:"draft-source"};
  const base={...seed,revision_ref:"r1",common_base_ref:null,author:"human",sections:[{section_id:"intro",text:"Original"},{section_id:"detail",text:"Old detail"}]};
  const current={...seed,revision_ref:"r2",common_base_ref:"r1",author:"human",sections:[{section_id:"intro",text:"Human edit"},{section_id:"detail",text:"Old detail"}]};
  const proposal={...seed,revision_ref:"r3",common_base_ref:"r1",author:"assistant",sections:[{section_id:"intro",text:"Assistant edit"},{section_id:"detail",text:"New detail"},{section_id:"end",text:"Closing"}]};
  const r=run("inbox_draft_continuity_preview",{thread_ref,draft_ref,base,current,proposal,expected_base_digest:digest(canonicalText(base.sections)),
    context_event:{event_ref:"new",kind:"new_incoming_message",observed_at:"2026-12-06T01:00:00Z",new_message_ref:"m2",previous_responsible_ref:null,new_responsible_ref:null,source_ref:"event"},proposal_context_event_ref:null});
  assert.equal(r.sections[0].text,"Human edit");assert.equal(r.sections[1].text,"New detail");assert.equal(r.sections[2].text,"Closing");
  assert.equal(r.conflicts.length,1);assert.equal(r.context_review_needed,true);assert.equal(r.draft_saved,false);
});
test("F316: only current verified same-thread/account fact slots rendered",()=>{
  const thread_ref="thread",snippet={account_ref,thread_ref:null,snippet_ref:"s1",revision:"r1",body:"Hello {{name}}, the amount is {{amount}}.",
    slots:[{slot_id:"name",type:"text",scope:"thread",required:true},{slot_id:"amount",type:"integer",scope:"account",required:true}],
    approved:true,observed_at:at,valid_until:null,source_ref:"approved-snippet"};
  const name={account_ref,thread_ref,fact_ref:"f1",slot_id:"name",scope:"thread",value:"Client",verification:"verified",observed_at:at,valid_until:null,source_ref:"fact"};
  const amount={...name,thread_ref:null,fact_ref:"f2",slot_id:"amount",scope:"account",value:50};
  const r=run("inbox_verified_snippet_draft",{thread_ref,snippet,expected_revision:"r1",facts:[name,amount]});
  assert.equal(r.draft_text,"Hello Client, the amount is 50.");assert.equal(r.status,"draft_ready");assert.equal(r.message_sent,false);
  const conflict=run("inbox_verified_snippet_draft",{thread_ref,snippet,expected_revision:"r1",facts:[name,amount,{...amount,fact_ref:"f3",value:60}]});
  assert.equal(conflict.status,"unresolved_placeholders");assert.match(conflict.draft_text,/\{\{amount\}\}/);
});
test("F311: immutable base revision cannot be reused with changed current or proposed contents",()=>{
  const thread_ref="thread",draft_ref="draft",seed={account_ref,thread_ref,draft_ref,observed_at:at,source_ref:"draft-source"};
  const base={...seed,revision_ref:"r1",common_base_ref:null,author:"human",sections:[{section_id:"intro",text:"Original"}]};
  const current={...base,revision_ref:"r2",common_base_ref:"r1"};
  const proposal={...seed,revision_ref:"r3",common_base_ref:"r1",author:"assistant",sections:[{section_id:"intro",text:"Proposed"}]};
  const args={as_of,account_ref,thread_ref,draft_ref,base,current,proposal,expected_base_digest:digest(canonicalText(base.sections)),
    context_event:{event_ref:"new",kind:"new_incoming_message",observed_at:at,new_message_ref:"m2",previous_responsible_ref:null,new_responsible_ref:null,source_ref:"event"},proposal_context_event_ref:"new"};
  const badCurrent=executeInboxINB2("inbox_draft_continuity_preview",{...args,current:{...current,revision_ref:"r1",sections:[{section_id:"intro",text:"Contradictory"}]}});
  assert.equal(badCurrent.ok,false);assert.equal(badCurrent.error,"current_base_revision_content_conflict");
  const badProposal=executeInboxINB2("inbox_draft_continuity_preview",{...args,proposal:{...proposal,revision_ref:"r1"}});
  assert.equal(badProposal.ok,false);assert.equal(badProposal.error,"proposal_revision_not_distinct");
  const valid=run("inbox_draft_continuity_preview",{...args,current:base});
  assert.equal(valid.status,"clean_preview");assert.equal(valid.sections[0].text,"Proposed");assert.equal(valid.draft_saved,false);
});
test("F311: proposal insertion stays before its next unchanged anchor", () => {
  const thread_ref = "thread", draft_ref = "draft";
  const seed = { account_ref, thread_ref, draft_ref, observed_at: at, source_ref: "draft" };
  const opening = { section_id: "opening", text: "Hello" }, closing = { section_id: "closing", text: "Regards" };
  const base = { ...seed, revision_ref: "r1", common_base_ref: null, author: "human", sections: [opening, closing] };
  const current = { ...base, revision_ref: "r2", common_base_ref: "r1", sections: [{ ...opening, text: "Hello Alex" }, closing] };
  const main = { section_id: "main", text: "The issue is resolved." };
  const proposal = { ...base, revision_ref: "r3", common_base_ref: "r1", author: "assistant", sections: [opening, main, closing] };
  const args = { thread_ref, draft_ref, base, current, proposal, expected_base_digest: digest(canonicalText(base.sections)),
    context_event: { event_ref: "new", kind: "new_incoming_message", observed_at: at, new_message_ref: "m2",
      previous_responsible_ref: null, new_responsible_ref: null, source_ref: "event" }, proposal_context_event_ref: "new" };
  const review = run("inbox_draft_continuity_preview", args);
  assert.equal(review.status, "clean_preview");
  assert.deepEqual(review.sections, [current.sections[0], main, closing]);
  assert.equal(review.draft_saved, false);
  const reordered = run("inbox_draft_continuity_preview", { ...args, proposal: { ...proposal, sections: [closing, main, opening] } });
  assert.equal(reordered.status, "conflicts_require_review");
  assert.deepEqual(reordered.sections, [...current.sections, main]);
});
test("F311: a claimed reassignment requires different previous and new assignees", () => {
  const thread_ref = "thread", draft_ref = "draft";
  const base = { account_ref, thread_ref, draft_ref, revision_ref: "base", common_base_ref: null, author: "human",
    observed_at: at, sections: [{ section_id: "body", text: "Existing draft" }], source_ref: "draft" };
  const proposal = { ...base, revision_ref: "proposal", common_base_ref: "base", author: "assistant" };
  const event = { event_ref: "change", kind: "responsible_changed", observed_at: at, new_message_ref: null,
    previous_responsible_ref: "alice", new_responsible_ref: "bob", source_ref: "event" };
  const args = { as_of, account_ref, thread_ref, draft_ref, base, current: base, proposal,
    expected_base_digest: digest(canonicalText(base.sections)), proposal_context_event_ref: event.event_ref };
  for (const context_event of [
    { ...event, new_responsible_ref: "alice" },
    { ...event, kind: "both", new_message_ref: "m1", previous_responsible_ref: null, new_responsible_ref: null }
  ]) {
    const r = executeInboxINB2("inbox_draft_continuity_preview", { ...args, context_event });
    assert.equal(r.ok, false);
    assert.equal(r.error, "assignee_change_not_evidenced");
  }
  for (const context_event of [event, { ...event, previous_responsible_ref: null }, { ...event, new_responsible_ref: null },
    { ...event, kind: "both", new_message_ref: "m1" }]) {
    const r = run("inbox_draft_continuity_preview", { ...args, context_event });
    assert.equal(r.status, "clean_preview");
    assert.deepEqual(r.sections, base.sections);
    assert.equal(r.draft_saved, false);
  }
});
test("F316: an approved snippet cannot omit a declared required slot", () => {
  const thread_ref = "thread";
  const slot = { slot_id: "amount", type: "integer", scope: "account", required: true };
  const snippet = { account_ref, thread_ref: null, snippet_ref: "refund", revision: "r1", body: "Refund review.",
    slots: [slot], approved: true, observed_at: at, valid_until: null, source_ref: "snippet" };
  const fact = { account_ref, thread_ref: null, fact_ref: "f1", slot_id: "amount", scope: "account",
    value: 50, verification: "verified", observed_at: at, valid_until: null, source_ref: "fact" };
  const args = { as_of, account_ref, thread_ref, snippet, expected_revision: "r1", facts: [fact] };
  const r = executeInboxINB2("inbox_verified_snippet_draft", args);
  assert.equal(r.ok, false);
  assert.equal(r.error, "required_slot_missing_from_body");
  const optional = run("inbox_verified_snippet_draft", { ...args, snippet: { ...snippet, slots: [{ ...slot, required: false }] } });
  assert.equal(optional.draft_text, "Refund review.");
  assert.equal(optional.status, "draft_ready");
  const complete = run("inbox_verified_snippet_draft", { ...args, snippet: { ...snippet, body: "Refund review for {{amount}}." } });
  assert.equal(complete.draft_text, "Refund review for 50.");
  assert.equal(complete.message_sent, false);
});
test("F316: validate the value type only for slots used in the draft", () => {
  const operation = "inbox_verified_snippet_draft", thread_ref = "thread";
  const slot = { slot_id: "amount", type: "integer", scope: "account", required: false };
  const snippet = { account_ref, thread_ref: null, snippet_ref: "refund", revision: "r1", body: "Refund review.",
    slots: [slot], approved: true, observed_at: at, valid_until: null, source_ref: "snippet" };
  const fact = { account_ref, thread_ref: null, fact_ref: "f1", slot_id: "amount", scope: "account",
    value: "unknown amount", verification: "verified", observed_at: at, valid_until: null, source_ref: "fact" };
  const args = { as_of, account_ref, thread_ref, snippet, expected_revision: "r1", facts: [fact] };

  const unused = run(operation, args);
  assert.equal(unused.status, "draft_ready");
  assert.equal(unused.draft_text, snippet.body);
  assert.deepEqual(unused.slots, []);
  assert.deepEqual(unused.ignored_facts, [{ fact_ref: "f1", reason: "slot_not_used_in_body" }]);
  assert.equal(unused.message_sent, false);

  const referenced = { ...args, snippet: { ...snippet, body: "Refund review for {{amount}}." } };
  assert.equal(executeInboxINB2(operation, referenced).error, "fact_type_mismatch");
  const valid = run(operation, { ...referenced, facts: [{ ...fact, value: 50 }] });
  assert.equal(valid.draft_text, "Refund review for 50.");
  assert.equal(valid.message_sent, false);
  assert.equal(executeInboxINB2(operation, { ...args, facts: [{ ...fact, account_ref: "other" }] }).error, "scope_mismatch");
});
test("F321: exact eligible missed-call channel and prior receipt reconciliation",()=>{
  const purpose_ref="reply-missed-call",followup_ref="f1";
  const call={account_ref,event_ref:"event",call_ref:"call",contact_ref:"contact",provider_ref:"phone",status:"missed",observed_at:at,source_ref:"call-evidence"};
  const channel={account_ref,contact_ref:"contact",purpose_ref,channel_ref:"chat",kind:"chat",available:true,authorization:"granted",
    observed_at:at,valid_until:null,source_ref:"channel-evidence"};
  const args={purpose_ref,followup_ref,call,channels:[channel],channel_priority:["chat"],prior_receipts:[],message_draft:"Hello, how can I help?"};
  const r=run("inbox_missed_call_followup_review",args);
  assert.equal(r.status,"draft_ready");assert.equal(r.selected_channel_ref,"chat");assert.equal(r.contact_performed,false);
  const pending=run("inbox_missed_call_followup_review",{...args,prior_receipts:[{account_ref,event_ref:"event",contact_ref:"contact",purpose_ref,followup_ref,channel_ref:"chat",
    receipt_ref:"r1",attempt_ref:"a1",status:"accepted",observed_at:at,source_ref:"prior"}]});
  assert.equal(pending.status,"existing_followup_unresolved");assert.equal(pending.draft_text,null);
});
test("F321: later failure resolves only its exact attempt and channel", () => {
  const purpose_ref = "reply-missed-call", followup_ref = "f1";
  const call = { account_ref, event_ref: "event", call_ref: "call", contact_ref: "contact", provider_ref: "phone", status: "missed", observed_at: at, source_ref: "call" };
  const accepted = { account_ref, event_ref: "event", contact_ref: "contact", purpose_ref, followup_ref, channel_ref: "chat",
    receipt_ref: "accepted", attempt_ref: "a1", status: "accepted", observed_at: at, source_ref: "first" };
  const failed = { ...accepted, receipt_ref: "failed", status: "failed", observed_at: "2026-12-06T00:01:00Z", source_ref: "second" };
  const review = prior_receipts => run("inbox_missed_call_followup_review", {
    purpose_ref, followup_ref, call, channels: [], channel_priority: [], prior_receipts, message_draft: "How can I help?"
  });
  const outcome = review([failed, accepted]);
  assert.equal(outcome.status, "existing_failed_attempt_review");
  assert.equal(outcome.draft_text, null);
  assert.equal(review([accepted, { ...failed, attempt_ref: "a2" }]).status, "existing_followup_unresolved");
  assert.equal(review([accepted, { ...failed, channel_ref: "email" }]).status, "existing_followup_unresolved");
  assert.equal(review([failed, { ...accepted, observed_at: failed.observed_at }]).status, "existing_followup_unresolved");
  const sent = review([{ ...accepted, status: "sent" }, failed]);
  assert.equal(sent.status, "existing_followup_effect_supplied");
  assert.equal(sent.contact_performed, false);
});
test("four exact typed source requirements",()=>{
  assert.equal(INB2_NAMES.length,4);assert.deepEqual(Object.values(INB2_REQUIREMENTS).flat(),["F310","F311","F316","F321"]);
});
