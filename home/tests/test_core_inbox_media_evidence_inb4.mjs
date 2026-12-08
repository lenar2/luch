import test from "node:test";
import assert from "node:assert/strict";
import {executeInboxINB4 as run} from "../app/core_inbox_media_evidence_inb4.mjs";
import {digest} from "../app/core_getcourse_supplied_data.mjs";
const t="2026-12-07T10:00:00Z",b={account_ref:"ac",workspace_ref:"ws",case_ref:"case",thread_ref:"thread"};
const base={...b,as_of:t},w={...b,observed_at:t,source_ref:"supplied-original"};
function get(name,args){let r=run(name,args);assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_status,"not_configured");assert.equal(r.result.provider_action_performed,false);return r.result;}
test("F312 preserve original pair, flag missing glossary term",()=>{
  const text="Продукт Луч",o={...w,message_ref:"m",language:"ru",text,text_sha256:digest(text)};
  const tr={...w,message_ref:"m",revision_ref:"t1",original_sha256:o.text_sha256,source_language:"ru",target_language:"en",text:"The product Ray"};
  const a={...base,direction:"incoming",original:o,translation:tr,glossary:[{term_ref:"g",source_term:"Луч",target_term:"LUCH",source_ref:"owner-glossary"}]};
  let x=get("inbox_translation_pair_review",a);assert.equal(x.original.text,text);assert.equal(x.status,"glossary_review_needed");assert.equal(x.translation_created,false);
  assert.equal(get("inbox_translation_pair_review",{...a,translation:{...tr,text:"Product LUCH"}}).status,"paired_supplied_text");
  assert.equal(run("inbox_translation_pair_review",{...a,original:{...o,text:"different"}}).error,"original_revision_mismatch");
});
test("F313 corrected segment keeps original and timing",()=>{
  let audio={...w,attachment_ref:"a",sha256:"a".repeat(64),duration_ms:2000};
  let transcript={...w,attachment_ref:"a",audio_sha256:audio.sha256,revision_ref:"r1",language:"ru",segments:[{segment_ref:"s",start_ms:0,end_ms:1000,text:"старое"}]};
  let x=get("inbox_transcript_revision_review",{...base,audio,transcript,expected_revision_ref:"r1",corrections:[{segment_ref:"s",corrected_text:"новое",correction_ref:"c",source_ref:"human-correction"}]});
  assert.equal(x.corrected_segments[0].text,"новое");assert.equal(x.corrected_segments[0].end_ms,1000);assert.equal(x.original_transcript.segments[0].text,"старое");assert.equal(x.original_changed,false);
});
test("F312 verifies complete glossary terms and recognizes punctuation boundaries",()=>{
  const text="Продукт «Луч», а не лучник.";
  const original={...w,message_ref:"m",language:"ru",text,text_sha256:digest(text)};
  const translation={...w,message_ref:"m",revision_ref:"t1",original_sha256:original.text_sha256,source_language:"ru",target_language:"en",text:"A new LUCHIK product, an archer."};
  const args={...base,direction:"incoming",original,translation,glossary:[
    {term_ref:"brand",source_term:"Луч",target_term:"LUCH",source_ref:"owner-glossary"},
    {term_ref:"fragment",source_term:"лучни",target_term:"archer",source_ref:"owner-glossary"}
  ]};
  let review=get("inbox_translation_pair_review",args);
  assert.deepEqual(review.glossary_review.map(x=>x.status),["review_missing_literal_target","not_present_in_original"]);
  assert.equal(review.status,"glossary_review_needed");
  review=get("inbox_translation_pair_review",{...args,translation:{...translation,text:"A new ＬＵＣＨ-product."}});
  assert.equal(review.status,"paired_supplied_text");
});
test("F314 verified subject-scoped extraction and conflicting facts",()=>{
  const a={...w,attachment_ref:"a",sha256:"b".repeat(64),kind:"invoice"},other={...a,attachment_ref:"b",kind:"receipt"};
  const f={...w,attachment_ref:"a",attachment_sha256:a.sha256,fact_ref:"f",subject_ref:"invoice1",field:"total",value:"120",location_ref:"page1-line8",verification:"verified"};
  let x=get("inbox_attachment_context_review",{...base,attachments:[a,other],facts:[f,{...f,fact_ref:"f2",value:"130"},{...f,fact_ref:"bad",attachment_sha256:"d".repeat(64)}]});
  assert.equal(x.fields[0].status,"conflicting_supplied_values");assert.equal(x.fields[0].value,null);assert.equal(x.ignored_facts[0].reason,"attachment_digest_mismatch");assert.deepEqual(x.attachments_without_verified_facts,["b"]);assert.equal(x.ocr_performed,false);
});
