import test from "node:test";
import assert from "node:assert/strict";
import {executeInstagramIG2,IG2_DESCRIPTORS,IG2_REQUIREMENTS,IG2_NAMES} from "../app/core_instagram_context_ig2.mjs";
import {digest,canonicalText} from "../app/core_getcourse_supplied_data.mjs";
const as_of="2026-12-07T08:00:00Z",account_ref="brand";
const at="2026-12-07T06:00:00Z",earlier="2026-12-06T00:00:00Z";
function run(name,args){const r=executeInstagramIG2(name,{as_of,account_ref,...args});assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_action,"none");assert.equal(r.provider_status,"not_configured");return r.result;}

test("F272: exact incoming source revision and current relevant offer facts",()=>{
  const incoming={event_id:"m1",account_ref,origin:"story_reply",content_id:"s1",content_revision:"r1",received_at:at,text:"How much?",source_ref:"incoming"};
  const content=[{account_ref,content_id:"s1",revision:"r1",kind:"story",text:"Workshop",published_at:earlier,offer_ids:["o1","o2"],source_ref:"story"}];
  const offers=[{account_ref,offer_id:"o1",title:"Workshop",availability:"available",observed_at:earlier,valid_until:null,approved_blocks:[{block_id:"b1",text:"Available on Friday",source_ref:"approved"}],source_ref:"offer"},{account_ref,offer_id:"o2",title:"Old offer",availability:"available",observed_at:earlier,valid_until:at,approved_blocks:[{block_id:"b2",text:"Old offer",source_ref:"approved"}],source_ref:"offer"}];
  const result=run("instagram_incoming_content_context",{incoming,content,offers});
  assert.equal(result.exact_content.revision,"r1");assert.equal(result.relevant_offers[0].approved_blocks[0].text,"Available on Friday");
  assert.equal(result.relevant_offers[1].status,"expired_observation");assert.equal(result.relevant_offers[1].approved_blocks.length,0);
  const missing=run("instagram_incoming_content_context",{incoming:{...incoming,content_revision:null},content,offers});
  assert.equal(missing.exact_content,null);assert.equal(missing.content_status,"not_configured");
});
test("F274: explicit rules, word boundaries and conflicting assessments",()=>{
  const base={account_ref,media_id:"p1",received_at:at,source_ref:"own-comment"};
  const comments=[{...base,comment_id:"c1",text:"Какова цена курса?"},{...base,comment_id:"c2",text:"Цена! Но возврат не получен"},{...base,comment_id:"c3",text:"ценарий"}];
  const rules=[{rule_id:"r1",label:"question",priority:10,phrases_all:[],phrases_any:["цена"],exclude_phrases:[]},{rule_id:"r2",label:"complaint",priority:20,phrases_all:["возврат","не получен"],phrases_any:[],exclude_phrases:[]}];
  const assessments=[{assessment_id:"a1",comment_id:"c2",label:"review",evidence_quote:"возврат",method:"existing_model_candidate",source_ref:"candidate"}];
  const r=run("instagram_comment_classification_review",{comments,rules,assessments});
  assert.equal(r.comments[0].classification,"question");assert.equal(r.comments[1].status,"conflicting_evidence");
  assert.equal(r.comments[2].classification,"unknown");assert.equal(r.moderation_performed,false);
});
test("F275: supplied complaint urgency and due-time review",()=>{
  const x={item_id:"i1",account_ref,comment_id:"c1",received_at:at,label:"complaint",classification_basis:"supplied_human_review",severity:"high",state:"open",evidence_quote:"Order not delivered",source_ref:"incoming"};
  const r=run("instagram_complaint_priority_review",{items:[x,{...x,item_id:"i2",comment_id:"c2",state:"resolved"}],rules:[{severity:"high",review_within_minutes:30,responsible_ref:"existing-support"}]});
  assert.equal(r.queue[0].overdue,true);assert.equal(r.queue[0].proposed_review_due_at,"2026-12-07T06:30:00Z");
  assert.equal(r.queue[0].suggested_responsible_ref,"existing-support");assert.equal(r.assignment_performed,false);assert.equal(r.excluded.length,1);
});
test("F276: exact scoped permission, withdrawal and missing evidence",()=>{
  const use={use_id:"u1",account_ref,asset_id:"m1",use_type:"repost",channel:"instagram",planned_at:"2026-12-08T00:00:00Z"};
  const grant={proof_id:"g1",account_ref,asset_id:"m1",scope_type:"specific_use",use_types:["repost"],channels:["instagram"],decision:"granted",effective_at:earlier,recorded_at:earlier,valid_until:null,source_ref:"supplied-consent"};
  let r=run("instagram_ugc_permission_review",{uses:[use,{...use,use_id:"u2",channel:"other"}],permissions:[grant]});
  assert.equal(r.uses[0].status,"supplied_grant_current");assert.equal(r.uses[1].status,"not_configured");
  r=run("instagram_ugc_permission_review",{uses:[use],permissions:[grant,{...grant,proof_id:"g2",scope_type:"entire_asset",use_types:[],channels:[],decision:"withdrawn",effective_at:at,recorded_at:at}]});
  assert.equal(r.uses[0].status,"supplied_withdrawn");assert.equal(r.publication_performed,false);
});
test("F290: exact editable revision and supplied review provenance",()=>{
  const asset_id="draft1";
  const base={account_ref,asset_id,revision_id:"r1",observed_at:earlier,sections:[{section_id:"intro",text:"Old"}],source_ref:"draft1"};
  const candidate={...base,revision_id:"r2",observed_at:at,sections:[{section_id:"intro",text:"New"},{section_id:"end",text:"End"}]};
  const hash=digest(canonicalText(candidate.sections));
  const comment={comment_id:"c1",account_ref,asset_id,revision_id:"r2",section_id:"intro",text:"Looks good",state:"open",observed_at:at,source_ref:"comment"};
  const review={review_id:"v1",account_ref,asset_id,revision_id:"r2",section_digest:hash,reviewer_ref:"editor",decision:"approved",observed_at:at,source_ref:"review"};
  const r=run("instagram_draft_revision_review",{asset_id,base,candidate,comments:[comment],reviews:[review,{...review,review_id:"v2",reviewer_ref:"other",section_digest:"0".repeat(64)}]});
  assert.deepEqual(r.changes.map(x=>x.kind),["modified","added"]);assert.equal(r.current_reviews[0].decision,"approved");
  assert.equal(r.receipts[1].status,"digest_mismatch");assert.equal(r.open_current_comment_count,1);
  assert.equal(r.artifact.sha256,digest(r.artifact.text));assert.equal(r.approval_gate_added,false);
});
test("five exact descriptors and canonical F-ID bindings",()=>{
  assert.equal(IG2_DESCRIPTORS.length,5);assert.equal(new Set(IG2_NAMES).size,5);
  assert.deepEqual(Object.values(IG2_REQUIREMENTS).flat(),["F272","F274","F275","F276","F290"]);
});
