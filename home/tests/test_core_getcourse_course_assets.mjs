import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {executeGetcourseCourseAssets as run,GETCOURSE_COURSE_ASSETS_DESCRIPTORS,GETCOURSE_COURSE_ASSETS_REQUIREMENTS,
  registerGetcourseCourseAssetsPort} from "../app/core_getcourse_course_assets.mjs";
const names=Object.fromEntries(GETCOURSE_COURSE_ASSETS_DESCRIPTORS.map(d=>[d.name,d.name]));
const edit="getcourse_lesson_content_draft",view="getcourse_lesson_view_review",cert="getcourse_certificate_record_review",
  qa="getcourse_lesson_question_evidence",inbox="getcourse_school_comment_inbox_review";
const t=(d,h="10:00")=>"2026-12-"+d+"T"+h+":00Z";
const sha=x=>createHash("sha256").update(x,"utf8").digest("hex");
const scope={school_id:"school1",course_id:"course1"},lesson={...scope,lesson_id:"lesson1"},learner={...scope,learner_ref:"ref1"};
const m=(id,extra={})=>({id,kind:"text",label:"Текст",text:"Привет 😀",artifact_ref:null,url:null,sha256:null,...extra});
const draft=(extra={})=>({...lesson,as_of:t("07"),expected_revision_id:"r1",
  current:{...lesson,revision_id:"r1",source_id:"lesson_export",observed_at:t("06"),title:"Урок",
    materials:[m("text"),m("video",{kind:"video",label:"Видео",text:null,artifact_ref:"file1",sha256:"a".repeat(64)}),
      m("link",{kind:"link",label:"Ссылка",text:null,url:"https://example.com",sha256:null})]},
  desired_title:null,changes:[],...extra});
const v=(extra={})=>({...lesson,learner_ref:"ref1",as_of:t("07"),
  expected:{...lesson,revision_id:"r1",source_id:"provider_saved",observed_at:t("06"),materials:[{id:"text",kind:"text",sha256:sha("old")} ]},
  observed_view:{...lesson,learner_ref:"ref1",revision_id:"r1",source_id:"view_receipt",observed_at:t("07"),actor:"learner",
    access:"allowed",coverage:"complete",materials:[{id:"text",visibility:"visible",sha256:sha("old")}]},...extra});
const req=(requirement_id,extra={})=>({requirement_id,kind:"lesson",reference_id:"l1",...extra});
const evidence=(requirement_id,extra={})=>({...learner,requirements_version:"r1",reference_id:"l1",kind:"lesson",
  requirement_id,source_id:"completion1",observed_at:t("06"),state:"met",...extra});
const certArgs=(extra={})=>({...learner,as_of:t("07"),requirements_version:"r1",requirements_source_id:"req_source",
  requirements:[req("q1"),req("q2",{kind:"manual_approval",reference_id:"approval1"})],completion_evidence:[evidence("q1")],
  requested_certificate_id:null,requested_sha256:null,issued_record:null,...extra});
const issued=(extra={})=>({...learner,requirements_version:"r1",certificate_id:"cert1",issuer_ref:"issuer1",issued_at:t("05"),
  source_id:"issuer_export",observed_at:t("06"),status:"issued",sha256:sha("certificate bytes"),...extra});
const lessonSource=(lesson_id,extra={})=>({...learner,lesson_id,revision_id:"r1",source_id:"read1",title:"Урок "+lesson_id,
  access:"allowed",access_observed_at:t("07","09:00"),access_valid_until:null,
  fragments:[{fragment_id:"part1",location:"Раздел 2",text:"Срок сдачи задания — пятница. Подготовьте текст."}],...extra});
const question=(extra={})=>({...learner,as_of:t("07"),max_access_age_seconds:7200,language:"ru",
  question:"Какой срок сдачи задания?",max_evidence:3,lessons:[lessonSource("l1")],...extra});
const comment=(comment_id,extra={})=>({...scope,lesson_id:"lesson1",surface:"lesson",comment_id,source_id:"csource",
  observed_at:t("07"),created_at:t("01"),parent_comment_id:null,status:"open",text_excerpt:"Вопрос",...extra});
const link=(comment_id,extra={})=>({...scope,comment_id,source_id:"link1",observed_at:t("07"),inbox_thread_ref:"thread1",status:"confirmed",...extra});
const thread=(extra={})=>({...scope,thread_ref:"thread1",source_id:"inbox1",observed_at:t("07"),status:"open",...extra});
const commentArgs=(extra={})=>({...scope,as_of:t("07"),source_id:"getcourse_export",coverage:"complete",
  comments:[comment("c1")],inbox_links:[link("c1")],inbox_threads:[thread()],...extra});
test("F375 draft preserves exact unchanged metadata and emits editable manifest bytes",()=>{
  const input=draft({desired_title:"Новый урок",changes:[{op:"replace",material_id:"text",material:m("text",{text:"Новый текст"})},
    {op:"add",material_id:"pdf",material:m("pdf",{kind:"file",label:"PDF",text:null,artifact_ref:"f2"})}]});
  const snapshot=structuredClone(input.current);
  const out=run(edit,input);assert.equal(out.ok,true);assert.equal(out.provider_status,"not_configured");
  const a=out.result.artifact,content=JSON.parse(a.text);
  assert.equal(a.sha256,sha(a.text));assert.equal(a.bytes,Buffer.byteLength(a.text));
  assert.equal(content.expected_revision_id,"r1");assert.equal(content.title,"Новый урок");
  assert.deepEqual(content.materials[1],snapshot.materials[1]);assert.deepEqual(content.materials[2],snapshot.materials[2]);
  assert.equal(content.materials[0].sha256,sha("Новый текст"));
  assert.equal(out.result.operations[0].previous_sha256,sha("Привет 😀"));
  assert.deepEqual(input.current,snapshot);assert.deepEqual(out.result.unchanged_material_ids,["video","link"]);
});
test("F375 edit rejects stale revision, broken scope, invalid material and duplicate operations",()=>{
  assert.equal(run(edit,draft({expected_revision_id:"old"})).error,"revision_mismatch");
  const a=draft();a.current.course_id="other";assert.equal(run(edit,a).error,"scope_mismatch");
  assert.equal(run(edit,draft({changes:[{op:"add",material_id:"text",material:m("text")}]})).error,"material_precondition_mismatch");
  assert.equal(run(edit,draft({changes:[{op:"replace",material_id:"text",material:m("text",{sha256:"0".repeat(64)})}]})).error,"material_digest_mismatch");
  assert.equal(run(edit,draft({changes:[{op:"add",material_id:"bad",material:m("bad",{kind:"link",text:null,url:"javascript:alert(1)"})}]})).error,"invalid_https_url");
  assert.equal(run(edit,draft({changes:[{op:"remove",material_id:"text",material:null},{op:"remove",material_id:"text",material:null}]})).error,"duplicate_id");
});
test("F375 supplied learner view distinguishes real actor, digest and coverage",()=>{
  assert.equal(run(view,v()).result.status,"supplied_view_and_digest_match");
  const x=v();x.observed_view.actor="admin_preview";assert.equal(run(view,x).result.status,"learner_view_not_evidenced");
  const y=v();y.observed_view.materials[0].sha256=null;assert.equal(run(view,y).result.status,"supplied_visibility_match_digest_unverified");
  y.observed_view.materials[0].sha256=sha("changed");assert.equal(run(view,y).result.status,"supplied_view_mismatch");
  const z=v();z.observed_view.coverage="partial";z.observed_view.materials=[];assert.equal(run(view,z).result.status,"partial_view_evidence");
  z.observed_view.coverage="complete";assert.equal(run(view,z).result.status,"supplied_view_mismatch");
  const k=v();k.observed_view.access="denied";assert.equal(run(view,k).result.status,"access_denied_observed");
  const foreign=v();foreign.observed_view.learner_ref="other";assert.equal(run(view,foreign).error,"scope_mismatch");
});
test("F376 reviews exact requirement evidence but never determines eligibility or issuance",()=>{
  const r=run(cert,certArgs());assert.equal(r.ok,true);
  assert.deepEqual(r.result.requirements_review.map(x=>x.review_state),["met","evidence_missing"]);
  assert.equal(r.result.decision_status,"human_review_required");assert.equal(r.result.issuance_performed,false);
  const x=certArgs({completion_evidence:[evidence("q1"),evidence("q1",{source_id:"other",state:"not_met"})]});
  assert.equal(run(cert,x).result.requirements_review[0].review_state,"conflicting_latest_evidence");
  assert.equal(run(cert,certArgs({completion_evidence:[evidence("q1",{reference_id:"foreign"})]})).error,"requirement_reference_mismatch");
});
test("F376 supplied issued record comparison and revocation are distinct from verification",()=>{
  const a=certArgs({requested_certificate_id:"cert1",requested_sha256:sha("certificate bytes"),issued_record:issued()});
  assert.equal(run(cert,a).result.issued_record_review.status,"supplied_issued_record_and_digest_match");
  assert.equal(run(cert,{...a,issued_record:issued({status:"revoked"})}).result.issued_record_review.status,"revoked_in_supplied_record");
  assert.equal(run(cert,{...a,requested_sha256:"0".repeat(64)}).result.issued_record_review.status,"certificate_digest_mismatch");
  assert.equal(run(cert,{...a,issued_record:issued({learner_ref:"other"})}).error,"scope_mismatch");
});
test("F377 extracts exact lesson evidence with citations and excludes denied, unknown and stale text",()=>{
  const denied=lessonSource("denied",{access:"denied",title:"secret denied",fragments:[{fragment_id:"secret",location:"private",text:"Срок сдачи задания — SECRET DENIED"}]});
  const stale=lessonSource("stale",{access_observed_at:t("05"),fragments:[{fragment_id:"s1",location:"x",text:"Срок сдачи задания — SECRET STALE"}]});
  const unknown=lessonSource("unknown",{access:"unknown",fragments:[{fragment_id:"s1",location:"x",text:"Срок сдачи задания — SECRET UNKNOWN"}]});
  const a=question({lessons:[lessonSource("l1"),denied,stale,unknown]});
  const r=run(qa,a);assert.equal(r.ok,true);assert.equal(r.result.status,"matching_evidence_found");
  assert.deepEqual(r.result.excluded_lesson_counts,{denied:1,unknown:1,stale_or_expired:1});
  assert.equal(r.result.evidence[0].citation_id,"S1");
  const e=r.result.evidence[0];assert.equal(a.lessons[0].fragments[0].text.slice(e.start_utf16,e.end_utf16),e.excerpt);
  assert.match(r.result.answer_draft,/пятница/);assert.ok(!JSON.stringify(r).includes("SECRET"));
});
test("F377 no-source/no-match/expired evidence and duplicate lesson revision are explicit",()=>{
  assert.equal(run(qa,question({question:"astronomy galaxy"})).result.status,"no_matching_evidence");
  assert.equal(run(qa,question({lessons:[lessonSource("l1",{access:"denied"})]})).result.status,"no_accessible_evidence");
  assert.equal(run(qa,question({lessons:[lessonSource("l1",{access_valid_until:t("07","09:30")})]})).result.status,"no_accessible_evidence");
  assert.equal(run(qa,question({lessons:[lessonSource("l1"),lessonSource("l1",{revision_id:"r2",access:"denied"})]})).error,"duplicate_id");
  assert.equal(run(qa,question({lessons:[lessonSource("l1",{learner_ref:"other"})]})).error,"scope_mismatch");
});
test("F378 exact comment/inbox reconciliation, held status, duplicates and unresolved thread",()=>{
  const r=run(inbox,commentArgs({comments:[comment("c1"),comment("c1",{source_id:"other"}),comment("c2",{parent_comment_id:"c1",status:"awaiting_learner"})],
    inbox_links:[link("c1"),link("c2",{inbox_thread_ref:"missing"})]})).result;
  assert.deepEqual(r.counts,{open:1,awaiting_learner:1,resolved:0,unknown:0});
  assert.deepEqual(r.records[0].source_ids,["csource","other"]);assert.equal(r.records[0].thread_ref,"thread1");
  assert.equal(r.records[1].parent_status,"parent_observed");assert.equal(r.records[1].inbox_status,"linked_thread_not_observed");
  assert.equal(r.records[1].thread_ref,null);
});
test("F378 conflicting evidence and identity scopes do not produce a new queue",()=>{
  const a=commentArgs({comments:[comment("c1"),comment("c1",{source_id:"other",status:"resolved"})]});
  const r=run(inbox,a).result;assert.equal(r.records.length,0);assert.equal(r.conflicts.comments[0].id,"c1");
  const b=commentArgs({inbox_links:[link("c1"),link("c1",{source_id:"other",inbox_thread_ref:"two"})]});
  assert.equal(run(inbox,b).result.records[0].inbox_status,"conflicting_link_evidence");
  assert.equal(run(inbox,commentArgs({comments:[comment("c1"),comment("c1",{lesson_id:"other"})]})).error,"comment_identity_conflict");
  const c=commentArgs({comments:[comment("c1",{parent_comment_id:"c2"}),comment("c2",{parent_comment_id:"c1"})]});
  assert.ok(run(inbox,c).result.records.every(x=>x.parent_status==="parent_cycle"));
});
test("existing registration seam exposes five typed operations, four F-IDs",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  const found=[];registerGetcourseCourseAssetsPort({registerTool:(name,metadata,handler)=>found.push({name,metadata,handler})},{z,jsonText:x=>x,appToolMeta:{}});
  assert.equal(found.length,5);assert.equal(new Set(Object.values(GETCOURSE_COURSE_ASSETS_REQUIREMENTS).flat()).size,4);
  assert.ok(found.every(x=>x.metadata.annotations.readOnlyHint));
  assert.equal((await found[0].handler(draft())).ok,true);
  assert.equal((await found[0].handler(draft({expected_revision_id:"wrong"}))).isError,true);
});
