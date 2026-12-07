import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {executeGetcourseNativeDraft as run,registerGetcourseNativeDraftPort,
  GETCOURSE_NATIVE_DRAFT_NAMES,GETCOURSE_NATIVE_DRAFT_REQUIREMENTS} from "../app/core_getcourse_native_workflow_draft.mjs";
const group="getcourse_group_membership_draft",mail="getcourse_mailing_draft_review",link="getcourse_channel_customer_link_review",
  funnel="getcourse_native_funnel_draft",process="getcourse_native_process_draft",tasks="getcourse_process_task_error_review";
const t=(d,h="10:00")=>"2026-12-"+d+"T"+h+":00Z",as_of=t("07"),school={school_id:"school1"};
const window={valid_from:t("01"),valid_until:t("30")};
const gs={...school,group_id:"group1"},ms={...school,campaign_id:"campaign1"},ls={...school,link_request_id:"link1",customer_ref:"customer1",channel:"telegram",channel_subject_ref:"subject1"};
const groupSnapshot=(extra={})=>({...gs,source_id:"group_src",observed_at:t("06"),state:"exists",revision_id:"r1",group_type:"static_segment",label:"Cohort",
  members_complete:true,customer_refs:["c1","c2"],...extra});
const groupIntent=(extra={})=>({...gs,source_id:"group_intent",observed_at:as_of,expected_revision_id:"r1",requested_action:"update_membership",state:"confirmed",
  group_type:"static_segment",label:"Cohort",add_customer_refs:["c1","c3"],remove_customer_refs:["c2","c4"],...extra});
const groupArgs=(extra={})=>({...gs,as_of,snapshot:groupSnapshot(),intent:groupIntent(),...extra});
const audience=(extra={})=>({...ms,source_id:"audience1",observed_at:t("05"),group_id:"group1",group_revision_id:"r1",members_complete:true,expected_member_count:2,...extra});
const consent=(customer_ref,extra={})=>({...ms,customer_ref,source_id:"consent_"+customer_ref,observed_at:t("06"),...window,purpose:"course_announcement",state:"granted",...extra});
const suppression=(customer_ref,extra={})=>({...ms,customer_ref,source_id:"suppression_"+customer_ref,observed_at:as_of,state:"not_suppressed",...extra});
const member=(customer_ref,extra={})=>({...ms,customer_ref,source_id:"member_"+customer_ref,observed_at:t("06"),group_id:"group1",group_revision_id:"r1",membership_state:"member",
  consent:consent(customer_ref),suppression:suppression(customer_ref),...extra});
const mailArgs=(extra={})=>({...ms,as_of,language:"en",purpose:"course_announcement",subject:"New lesson",body:"A new lesson is available in your account.",
  requested_send_at:t("08"),audience:audience(),recipients:[member("c1"),member("c2",{suppression:suppression("c2",{state:"opted_out"})})],...extra});
const linkConsent=(extra={})=>({...ls,...window,source_id:"link_consent",observed_at:t("06"),purpose:"link_channel_to_customer",state:"granted",...extra});
const proof=(proof_kind,extra={})=>({...ls,...window,source_id:"proof_"+proof_kind,observed_at:t("06"),proof_ref:"ref_"+proof_kind,proof_kind,state:"verified_in_supplied_record",...extra});
const linkState=(extra={})=>({...ls,source_id:"link_state",observed_at:as_of,state:"unlinked",...extra});
const linkArgs=(extra={})=>({...ls,as_of,consent:linkConsent(),channel_identity_proof:proof("channel_subject"),customer_identity_proof:proof("school_customer"),current_link:linkState(),...extra});
const fs={...school,funnel_id:"funnel1"},ps={...school,process_id:"process1"};
const oldStage=(stage_id,kind,label)=>({stage_id,kind,label,native_ref:"native_"+stage_id});
const stage=(stage_id,kind,label)=>({stage_id,kind,label});
const edge=(transition_id,from_stage_id,to_stage_id,kind)=>({transition_id,from_stage_id,to_stage_id,kind});
const graphSnapshot=(s,extra={})=>({...s,source_id:"graph_src",observed_at:t("06"),state:"exists",revision_id:"r1",graph_complete:true,label:"Existing school",
  stages:[oldStage("a","provider_native_existing","First"),oldStage("b","provider_native_existing2","Second")],
  transitions:[{...edge("ab","a","b","existing_native_condition"),native_ref:"native_ab"}],...extra});
const capabilities=(s,kind,extra={})=>({...s,source_id:"native_capability",observed_at:t("06"),revision_id:"r1",allow_create:true,allow_rename:true,
  supported_stage_kinds:kind==="funnel"?["registration","lesson","manual_review","completion"]:["manual_task","read_only_check","review","completion"],
  supported_transition_kinds:["next","manual_review"],...extra});
const graphRequest=(s,kind,extra={})=>({...s,source_id:"graph_request",observed_at:as_of,state:"confirmed",expected_revision_id:"r1",requested_action:"extend",label:"Existing school",
  add_stages:[stage("c",kind==="funnel"?"lesson":"manual_task","New stage")],add_transitions:[edge("bc","b","c","next")],rename_stages:[{stage_id:"a",label:"First revised"}],...extra});
const graphArgs=(s,kind,extra={})=>({...s,as_of,snapshot:graphSnapshot(s),capabilities:capabilities(s,kind),request:graphRequest(s,kind),...extra});
const inventory=(extra={})=>({...ps,source_id:"step_inventory",observed_at:t("06"),revision_id:"r1",step_ids:["s1","s2"],complete:true,...extra});
const err=(extra={})=>({source_id:"error_src",observed_at:t("06"),code:"CONFIG_MISSING",kind:"configuration",detail:"A supplied configuration detail is absent.",...extra});
const task=(task_id,extra={})=>({...ps,source_id:"task_"+task_id,observed_at:as_of,revision_id:"r1",run_id:"run1",task_id,step_id:"s1",occurred_at:t("05"),
  state:"failed",error:err(),provider_next_retry_at:null,...extra});
const taskArgs=(extra={})=>({...ps,as_of,process_revision_id:"r1",step_inventory:inventory(),tasks:[task("t1"),task("t2",{state:"completed",error:null})],...extra});
function artifactCheck(a){assert.equal(a.bytes,Buffer.byteLength(a.text));assert.equal(a.sha256,createHash("sha256").update(a.text).digest("hex"));return JSON.parse(a.text);}

test("F191 same-revision explicit membership delta and unchanged refs, no inferred segmentation",()=>{
  const r=run(group,groupArgs()).result;assert.equal(r.status,"draft_candidate");assert.deepEqual(r.explicit_add_customer_refs,["c3"]);assert.deepEqual(r.explicit_remove_customer_refs,["c2"]);
  assert.deepEqual(r.unchanged_requested_refs,["c1","c4"]);assert.equal(r.membership_changed,false);
  const a=artifactCheck(r.artifact);assert.equal(a.expected_revision_id,"r1");assert.equal(a.preserve_existing_label,true);
  assert.equal(run(group,groupArgs({snapshot:groupSnapshot({members_complete:false})})).result.status,"membership_coverage_incomplete");
  assert.equal(run(group,groupArgs({intent:groupIntent({group_type:"dynamic_segment"})})).result.status,"dynamic_segment_native_rule_review_required");
  assert.equal(run(group,groupArgs({intent:groupIntent({add_customer_refs:["c2"]})})).error,"contradictory_membership_request");
});
test("F191 explicit absent group creation candidate and foreign/revision evidence",()=>{
  const r=run(group,groupArgs({snapshot:groupSnapshot({state:"not_present",revision_id:null,customer_refs:[],label:null,members_complete:false}),
    intent:groupIntent({requested_action:"create",expected_revision_id:null,remove_customer_refs:[]})})).result;
  assert.equal(r.status,"draft_candidate");assert.equal(artifactCheck(r.artifact).create_label,"Cohort");
  assert.equal(run(group,groupArgs({snapshot:groupSnapshot({revision_id:"other"})})).result.status,"group_revision_or_type_differs");
  assert.equal(run(group,groupArgs({snapshot:groupSnapshot({school_id:"other"})})).error,"scope_mismatch");
});
test("F192 exact audience, opt-out and consent-scoped authored draft only",()=>{
  const r=run(mail,mailArgs()).result;assert.equal(r.status,"supplied_audience_draft_ready");assert.equal(r.audience_coverage_complete,true);
  assert.equal(r.recipient_candidate_count,1);assert.equal(r.recipients[1].status,"opted_out");const a=artifactCheck(r.artifact);
  assert.deepEqual(a.recipient_candidates.map(x=>x.customer_ref),["c1"]);assert.equal(a.fresh_consent_and_suppression_required_at_send,true);
  assert.equal(r.send_scheduled,false);assert.equal(r.messages_sent,0);
});
test("F192 current consent at proposed date, exact membership and coverage unknown",()=>{
  const r=run(mail,mailArgs({audience:audience({expected_member_count:3}),recipients:[member("c1"),member("c2",{consent:consent("c2",{valid_until:t("07")})})]})).result;
  assert.equal(r.status,"partial_supplied_audience_draft_ready");assert.equal(r.recipients[1].status,"current_purpose_consent_not_evidenced");
  assert.equal(run(mail,mailArgs({requested_send_at:t("06")})).result.status,"requested_time_elapsed");
  assert.equal(run(mail,mailArgs({recipients:[member("c1",{membership_state:"unknown"})]})).result.recipient_candidate_count,0);
  assert.equal(run(mail,mailArgs({recipients:[member("c1",{consent:consent("another")})]})).error,"scope_mismatch");
});
test("F365 exact current consent, two distinct proof sides and unlinked receipt",()=>{
  const r=run(link,linkArgs()).result;assert.equal(r.status,"link_review_candidate");assert.equal(r.link_performed,false);
  assert.equal(r.candidate.customer_proof_ref,"ref_school_customer");assert.equal(r.candidate.needs_fresh_provider_verification,true);
  assert.equal(run(link,linkArgs({consent:linkConsent({state:"withdrawn"})})).result.status,"current_linking_consent_not_evidenced");
  assert.equal(run(link,linkArgs({channel_identity_proof:proof("channel_subject",{valid_until:t("06")}),as_of})).result.status,"current_channel_identity_proof_not_evidenced");
  assert.equal(run(link,linkArgs({customer_identity_proof:proof("channel_subject")})).ok,false);
  assert.equal(run(link,linkArgs({customer_identity_proof:proof("school_customer",{link_request_id:"other"})})).error,"scope_mismatch");
  assert.equal(run(link,linkArgs({current_link:linkState({state:"linked_to_other_customer"})})).result.status,"existing_link_conflict_requires_owner_review");
  assert.equal(run(link,linkArgs({current_link:linkState({state:"linked_to_requested_customer"})})).result.status,"already_linked_in_supplied_record");
});
test("F366 additive funnel manifest preserves every existing node/edge and opaque settings",()=>{
  const r=run(funnel,graphArgs(fs,"funnel")).result;assert.equal(r.status,"draft_candidate");assert.equal(r.native_graph_changed,false);
  const a=artifactCheck(r.artifact);assert.deepEqual(a.existing_stage_ids_to_preserve,["a","b"]);assert.deepEqual(a.existing_transition_ids_to_preserve,["ab"]);
  assert.equal(a.preserve_other_native_configuration,true);assert.equal(a.add_stages[0].kind,"lesson");assert.equal(a.rename_stages[0].stage_id,"a");
});
test("F366 exact native capabilities, conflicting graph, unsupported kind and new cycle cannot yield an apply manifest",()=>{
  const r=run(funnel,graphArgs(fs,"funnel",{request:graphRequest(fs,"funnel",{add_transitions:[edge("ba","b","a","next")]})})).result;
  assert.equal(r.status,"native_manifest_conflicts_or_missing_support");assert.equal(r.issues[0].kind,"new_cycle_requires_review");assert.equal(r.artifact,null);
  assert.equal(run(funnel,graphArgs(fs,"funnel",{capabilities:null})).result.status,"native_capabilities_not_evidenced");
  assert.equal(run(funnel,graphArgs(fs,"funnel",{snapshot:graphSnapshot(fs,{graph_complete:false})})).result.status,"current_architecture_not_evidenced");
  assert.equal(run(funnel,graphArgs(fs,"funnel",{request:graphRequest(fs,"funnel",{add_stages:[stage("c","offer","Not supported")]})})).result.issues[0].kind,"stage_kind_not_supported");
});
test("F367 process uses the same additive manifest, explicit new native graph absence witness",()=>{
  const r=run(process,graphArgs(ps,"process")).result;assert.equal(r.status,"draft_candidate");assert.equal(artifactCheck(r.artifact).kind,"process");
  const n=run(process,graphArgs(ps,"process",{snapshot:graphSnapshot(ps,{state:"not_present",revision_id:null,stages:[],transitions:[],label:null}),
    capabilities:capabilities(ps,"process",{revision_id:null}),request:graphRequest(ps,"process",{requested_action:"create",expected_revision_id:null,add_transitions:[],rename_stages:[]})})).result;
  assert.equal(n.status,"draft_candidate");assert.equal(artifactCheck(n.artifact).requested_action,"create");assert.equal(n.workflow_executed,false);
});
test("F367 exact task snapshots deduplicate, latest error retained, existing retry separate",()=>{
  const a=task("t1"),b=task("t2",{provider_next_retry_at:t("08")}),c=task("t3",{state:"completed",error:null});
  const r=run(tasks,taskArgs({tasks:[a,{...a,source_id:"same_t1"},b,c]})).result;
  assert.equal(r.task_count,3);assert.equal(r.counts.failed_with_supplied_error,1);assert.equal(r.counts.failed_with_existing_provider_retry,1);
  assert.deepEqual(r.rows[0].source_ids,["same_t1","task_t1"]);assert.equal(r.rows[0].error.code,"CONFIG_MISSING");assert.equal(r.retry_performed,false);
  assert.equal(r.rows[1].status,"failed_with_existing_provider_retry");
});
test("F367 conflicting latest task status, unknown steps, mismatch revisions and denial explicitly handled",()=>{
  const a=task("t1"),r=run(tasks,taskArgs({tasks:[a,{...a,state:"completed",error:null},task("t2",{step_id:"unknown"}),task("t3",{revision_id:"old"}),task("t4",{error:err({kind:"permission"})})]})).result;
  assert.deepEqual(r.rows.map(x=>x.status),["conflicting_task_evidence","unmapped_step","other_process_revision","failed_with_supplied_error"]);
  assert.ok(r.rows[3].next_review.includes("do not bypass"));assert.equal(run(tasks,taskArgs({tasks:[task("t1",{school_id:"other"})]})).error,"scope_mismatch");
});
test("six exact typed handlers registered and positive on both isolated registrar fixtures",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  assert.deepEqual([...new Set(Object.values(GETCOURSE_NATIVE_DRAFT_REQUIREMENTS).flat())],["F191","F192","F365","F366","F367"]);
  for(const port of [9253,9254]){
    const m=new Map();registerGetcourseNativeDraftPort({registerTool:(name,metadata,handler)=>m.set(name,{metadata,handler})},{z,jsonText:x=>x,appToolMeta:{fixture_port:port}});
    assert.deepEqual([...m.keys()],GETCOURSE_NATIVE_DRAFT_NAMES);
    for(const [name,args] of [[group,groupArgs()],[mail,mailArgs()],[link,linkArgs()],[funnel,graphArgs(fs,"funnel")],[process,graphArgs(ps,"process")],[tasks,taskArgs()]]){
      assert.equal(m.get(name).metadata.annotations.readOnlyHint,true);const r=await m.get(name).handler(args);
      assert.equal(r.ok,true);assert.equal(r.provider_status,"not_configured");assert.equal(r.provider_action,"none");
    }
  }
});
