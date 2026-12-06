import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtemp,unlink,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {CRM_ALLOCATION_RECONCILIATION_DESCRIPTORS,CRM_ALLOCATION_RECONCILIATION_NAMES,
  CRM_ALLOCATION_RECONCILIATION_REQUIREMENTS,CRM_ALLOCATION_RECONCILIATION_SKILL,
  executeCrmAllocationReconciliation,registerCrmAllocationReconciliationPort} from "../app/core_crm_allocation_reconciliation.mjs";

const as_of="2026-12-07T09:00:00Z",observed_at="2026-12-07T08:55:00Z";
const old="2026-12-07T08:30:00Z",stale="2026-12-06T09:00:00Z";
const manager=(manager_id,active,capacity,skills,state="available",workloadObserved=observed_at)=>({
  manager_id,source_id:"manager-"+manager_id,
  skills:{source_id:"skills-"+manager_id,observed_at,items:skills},
  workload:{source_id:"load-"+manager_id,observed_at:workloadObserved,active_units:active,capacity_units:capacity},
  availability:{source_id:"availability-"+manager_id,observed_at,state,from:"2026-12-07T08:00:00Z",through:"2026-12-07T17:00:00Z"}});
const lead=(lead_id,priority,required_skills=["demo"],requested_units=1)=>({lead_id,priority,required_skills,requested_units,
  source_id:"lead-"+lead_id,observed_at,assignment:{source_id:"assignment-"+lead_id,observed_at,state:"unassigned",manager_id:null}});
const allocationInput={as_of,managers:[
    manager("A",2,4,["demo","onboarding"]),manager("B",1,3,["demo"]),
    manager("C",0,6,["demo","onboarding"],"unavailable"),manager("D",0,8,["demo","onboarding"],"available",stale),
    manager("E",0,8,["other"])],
  leads:[lead("second",10),lead("high",20),lead("third",5,["onboarding"]),
    {...lead("assigned",30),assignment:{source_id:"assigned-evidence",observed_at,state:"assigned",manager_id:"A"}},
    {...lead("unknown",1),assignment:null}],
  rules:{source_id:"allocation-policy",lead_sequence:"priority_desc",ranking:"lowest_projected_utilization",skill_match:"all",
    tie_breaker:"stable_manager_id",max_utilization_basis_points:10000,
    max_age_seconds:{lead:3600,assignment:3600,skills:86400,workload:1800,availability:1800}}};
const ref=(system,namespace,kind,id)=>({system,namespace,kind,id});
const deal=ref("crm","crm-a","deal","42"),deal2=ref("crm","crm-a","deal","43"),
  sameIdOtherScope=ref("crm","crm-b","deal","42"),activity=ref("crm","crm-a","activity","task-1"),
  inboxActivity=ref("inbox","inbox-a","activity","42"),inboxDuplicate=ref("inbox","inbox-a","activity","43"),
  staleActivity=ref("inbox","inbox-a","activity","old"),order=ref("orders","orders-a","order","42"),
  orderEur=ref("orders","orders-a","order","eur"),orderMissingFields=ref("orders","orders-a","order","partial"),
  missingOrder=ref("orders","orders-a","order","missing"),unlinkedOrder=ref("orders","orders-a","order","unlinked");
const row=(ref,source_id,fields,observed_at=as_of)=>({ref,source_id,observed_at,fields});
const link=(source_id,relation,left,right,observed_at=as_of)=>({source_id,relation,left,right,observed_at});
const value=(value,currency,basis)=>({value,currency,basis});
const dealFields={status:"won",amount:value("100","USD","deal_value"),owner_id:"M-A"};
const dealSelector={system:"crm",kind:"deal"},orderSelector={system:"orders",kind:"order"};
const recInput={as_of,records:[
    row(deal,"old-deal",{status:"draft",amount:value("80","USD","deal_value"),owner_id:"old"},old),
    row(deal,"deal-one",dealFields),row(deal,"deal-copy",dealFields),
    row(deal,"deal-display",{...dealFields,amount:value("100.00","usd","deal_value")},"2026-12-07T16:00:00+07:00"),
    row(deal2,"deal-two",{status:"open",amount:value("120","USD","deal_value")}),
    row(sameIdOtherScope,"other-tenant",{status:"open",amount:value("100","USD","deal_value")}),
    row(activity,"task-record",{status:"complete",occurred_at:"2026-12-07T08:00:00Z"}),
    row(inboxActivity,"inbox-record",{status:"closed",occurred_at:"2026-12-07T15:00:00+07:00"}),
    row(inboxDuplicate,"inbox-possible-copy",{status:"closed",occurred_at:"2026-12-07T08:00:00Z"}),
    row(staleActivity,"stale-inbox",{status:"open"},stale),
    row(order,"order-one",{status:"paid",amount:value("120","USD","order_total")}),
    row(orderEur,"order-eur",{status:"paid",amount:value("100","EUR","order_total")}),
    row(orderMissingFields,"order-partial",{status:"unknown",amount:{value:"100",basis:"order_total"}}),
    row(unlinkedOrder,"order-unlinked",{status:"pending",amount:value("25","USD","order_total")})],
  links:[
    link("link-deal-order","deal_order",deal,order),link("link-repeat","deal_order",order,deal),
    link("link-other-deal","deal_order",deal2,order),link("link-eur","deal_order",deal,orderEur),
    link("link-partial","deal_order",deal,orderMissingFields),link("link-missing","deal_order",deal,missingOrder),
    link("link-task","deal_activity",deal,activity),link("link-inbox","same_record",activity,inboxActivity),
    link("link-inbox-duplicate","same_record",activity,inboxDuplicate),
    link("link-stale","deal_activity",deal,staleActivity),
    link("bad-kind","deal_order",activity,order),link("future-link","deal_order",deal2,unlinkedOrder,"2026-12-08T09:00:00Z")],
  source_snapshots:[{system:"orders",namespace:"orders-a",kind:"order",source_id:"orders-coverage",observed_at:as_of,complete:true}],
  rules:{source_id:"reconciliation-policy",snapshot_selection:"latest_observed",max_record_age_seconds:7200,max_link_age_seconds:3600,
    field_checks:[
      {rule_id:"compare-amount",source_id:"rule-amount",relation:"deal_order",
        left:{...dealSelector,field:"amount"},right:{...orderSelector,field:"amount"},mode:"amount_same_currency",
        left_amount_basis:"deal_value",right_amount_basis:"order_total"},
      {rule_id:"compare-status",source_id:"rule-status",relation:"deal_order",
        left:{...dealSelector,field:"status"},right:{...orderSelector,field:"status"},mode:"mapped_text",
        mappings:{left:[{raw:"won",normalized:"caller-completed"},{raw:"open",normalized:"caller-open"}],
          right:[{raw:"paid",normalized:"caller-completed"},{raw:"pending",normalized:"caller-open"}]}},
      {rule_id:"compare-occurrence",source_id:"rule-time",relation:"same_record",
        left:{system:"crm",kind:"activity",field:"occurred_at"},right:{system:"inbox",kind:"activity",field:"occurred_at"},mode:"instant_exact"}],
    link_expectations:[{rule_id:"one-deal-per-order",source_id:"rule-link",relation:"deal_order",
      from:orderSelector,to:dealSelector,cardinality:"exactly_one"}]}};
const run=(idx,a)=>executeCrmAllocationReconciliation(CRM_ALLOCATION_RECONCILIATION_NAMES[idx],a);
const allocate=a=>run(0,a).result,reconcile=a=>run(1,a).result;
const leadResult=(r,id)=>r.lead_results.find(l=>l.lead_id===id);
const candidate=(r,id,m)=>leadResult(r,id).candidates.find(c=>c.manager_id===m);
const record=(r,ref)=>r.records.find(g=>JSON.stringify(g.ref)===JSON.stringify(ref));
const check=(r,rule,left,right)=>r.comparisons.find(c=>c.rule_id===rule&&JSON.stringify(c.left)===JSON.stringify(left)&&JSON.stringify(c.right)===JSON.stringify(right));
const expectation=(r,ref)=>r.link_expectations.find(e=>JSON.stringify(e.ref)===JSON.stringify(ref));
function artifact(r){
  const {artifact:a,delivery}=r.export,bytes=Buffer.from(a.content,"base64");
  assert.equal(bytes.length,a.bytes);assert.equal(createHash("sha256").update(bytes).digest("hex"),a.sha256);
  assert.equal(delivery.write_performed,false);return {a,bytes,delivery};
}

test("exact two requirements, strict supplied-record schemas and existing CRM skill",()=>{
  assert.deepEqual(CRM_ALLOCATION_RECONCILIATION_NAMES,["crm_lead_allocation_recommendations","crm_cross_source_reconciliation"]);
  assert.deepEqual(Object.values(CRM_ALLOCATION_RECONCILIATION_REQUIREMENTS).flat(),["F349","F350"]);
  assert.equal(CRM_ALLOCATION_RECONCILIATION_SKILL.tool_prefix,"crm_");
  for(const d of CRM_ALLOCATION_RECONCILIATION_DESCRIPTORS){
    assert.equal(d.inputSchema.additionalProperties,false);assert.equal(d.annotations.readOnlyHint,true);
    assert.equal(d.annotations.openWorldHint,false);
    for(const k of ["provider","account","path","token","command","send","assign","merge","delete","customer_profile"])
      assert.equal(Object.hasOwn(d.inputSchema.properties,k),false);
  }
  assert.throws(()=>allocate({...allocationInput,account:"no"}),/crm_allocation_reconciliation_unknown_argument/);
  assert.throws(()=>allocate({...allocationInput,leads:[{...lead("x",1),customer_profile:{}}]}),/crm_allocation_reconciliation_unknown_argument/);
});
test("caller-ordered recommendations simulate capacity instead of double-booking",()=>{
  const r=allocate(allocationInput);
  assert.equal(r.provider_status,"not_configured");assert.equal(r.assignment_performed,false);
  assert.deepEqual(r.recommendations.map(x=>[x.lead_id,x.manager_id]),[["high","B"],["second","A"],["third","A"]]);
  assert.equal(leadResult(r,"assigned").status,"existing_assignment_preserved");
  assert.equal(leadResult(r,"unknown").status,"insufficient_evidence");
  assert.equal(candidate(r,"second","B").prior_draft_units,1);
  assert.equal(candidate(r,"second","B").projected_units,3);
  assert.equal(candidate(r,"third","A").projected_units,4);
  assert.equal(candidate(r,"third","B").status,"ineligible_on_supplied_rules");
  assert.equal(candidate(r,"high","C").status,"ineligible_on_supplied_rules");
  assert.equal(candidate(r,"high","D").status,"insufficient_evidence");
  assert.ok(r.recommendations[0].source_ids.includes("load-B"));
  assert.ok(r.recommendations[0].source_ids.includes("availability-B"));
  assert.ok(r.recommendations[0].source_ids.includes("allocation-policy"));
  assert.deepEqual(r.draft_added_units_by_manager.map(m=>[m.manager_id,m.draft_added_units]),[["A",2],["B",1],["C",0],["D",0],["E",0]]);
  assert.equal(allocationInput.managers[0].workload.active_units,2);
});
test("explicit utilization ceilings, missing manager evidence and tie handling",()=>{
  const r=allocate({...allocationInput,rules:{...allocationInput.rules,max_utilization_basis_points:7500}});
  assert.equal(leadResult(r,"third").status,"insufficient_evidence");
  assert.ok(candidate(r,"third","A").issues.some(i=>i.code==="projected_workload_exceeds_caller_capacity"));
  const only={...allocationInput,leads:[lead("tie",1)],managers:[manager("B",0,2,["demo"]),manager("A",0,2,["demo"])]};
  assert.equal(allocate(only).recommendations[0].manager_id,"A");
  const review=allocate({...only,rules:{...only.rules,tie_breaker:"review_required"}});
  assert.equal(review.recommendations.length,0);assert.deepEqual(leadResult(review,"tie").tied_manager_ids,["A","B"]);
  const absent=allocate({...only,leads:[{...lead("missing",1),allowed_manager_ids:["not-supplied"]}]});
  assert.equal(leadResult(absent,"missing").status,"insufficient_evidence");
  assert.deepEqual(leadResult(absent,"missing").allowed_manager_records_not_supplied,["not-supplied"]);
});
test("stale or absent availability, missing skill rule and absent input remain unestablished",()=>{
  const only={...allocationInput,leads:[lead("one",1)],managers:[manager("A",0,2,["demo"])]};
  only.managers[0].availability.through=as_of;
  assert.equal(candidate(allocate(only),"one","A").status,"insufficient_evidence");
  const incomplete={...only,leads:[{...lead("one",1),required_skills:[]}]};
  delete incomplete.leads[0].required_skills;
  assert.equal(leadResult(allocate(incomplete),"one").status,"insufficient_evidence");
  assert.equal(allocate({as_of,rules:{}}).status,"not_configured");
  assert.throws(()=>allocate({...only,as_of:"2026-02-30T09:00:00Z"}),/crm_allocation_reconciliation_invalid_timestamp/);
  assert.throws(()=>allocate({...only,leads:[lead("same",1),lead("same",2)]}),/crm_allocation_reconciliation_duplicate_record/);
});
test("qualified native identities, duplicates and versions are not merged or guessed",()=>{
  const r=reconcile(recInput),d=record(r,deal);
  assert.equal(r.mutation_performed,false);assert.equal(r.merge_performed,false);assert.equal(r.delete_performed,false);
  assert.equal(d.supplied_row_count,4);
  assert.deepEqual(d.selected_source_ids,["deal-one","deal-copy","deal-display"]);
  assert.deepEqual(d.historical_current_window_source_ids,["old-deal"]);
  assert.equal(d.exact_duplicate_payload_groups[0].row_count,2);
  assert.equal(d.latest_field_conflicts.length,0);
  assert.ok(r.unlinked_records.some(x=>x.ref.namespace==="crm-b"&&x.ref.id==="42"));
  assert.equal(r.summary.repeated_native_key_row_count,3);
  const cluster=r.identity_clusters.find(x=>x.members.some(m=>m.id==="task-1"));
  assert.equal(cluster.status,"possible_duplicate_native_ids_or_conflicting_identity_links");
  assert.equal(cluster.automatic_merge_performed,false);
  assert.equal(cluster.multiple_native_ids_in_same_scope[0].length,2);
  assert.ok(cluster.source_ids.includes("link-inbox-duplicate"));
});
test("explicit amount, mapped status and instant comparisons preserve source evidence",()=>{
  const r=reconcile(recInput),a=check(r,"compare-amount",deal,order);
  assert.equal(a.status,"conflict");
  assert.deepEqual(a.left_evidence.value,{amount:"100",currency:"USD",basis:"deal_value"});
  assert.deepEqual(a.right_evidence.value,{amount:"120",currency:"USD",basis:"order_total"});
  for(const id of ["deal-one","deal-copy","order-one","link-deal-order","rule-amount"])assert.ok(a.source_ids.includes(id));
  assert.equal(check(r,"compare-amount",deal2,order).status,"matched_on_supplied_rule");
  assert.equal(check(r,"compare-status",deal,order).status,"matched_on_supplied_rule");
  assert.equal(check(r,"compare-occurrence",activity,inboxActivity).status,"matched_on_supplied_rule");
  assert.equal(check(r,"compare-amount",deal,orderEur).reason,"mixed_currency_no_fx");
  assert.equal(check(r,"compare-amount",deal,orderEur).status,"not_comparable");
  assert.equal(check(r,"compare-amount",deal,orderMissingFields).status,"insufficient_evidence");
  assert.equal(check(r,"compare-status",deal,orderMissingFields).status,"insufficient_evidence");
});
test("explicit link evidence, missing targets and caller cardinality remain separate",()=>{
  const r=reconcile(recInput);
  const repeated=r.links.find(l=>l.current_link_source_ids.includes("link-deal-order"));
  assert.equal(repeated.repeated_link_row_count,1);
  assert.equal(expectation(r,order).status,"ambiguous_link_cardinality");
  assert.equal(expectation(r,unlinkedOrder).status,"required_link_evidence_missing");
  const broken=r.links.find(l=>l.source_ids.includes("link-missing"));
  assert.equal(broken.status,"linked_record_not_supplied");
  assert.equal(broken.unresolved_references[0].status,"absent_from_caller_asserted_complete_supplied_snapshot");
  assert.deepEqual(broken.unresolved_references[0].source_ids,["orders-coverage"]);
  assert.equal(r.links.find(l=>l.source_ids.includes("link-stale")).status,"linked_current_record_evidence_missing");
  assert.equal(r.links.find(l=>l.source_ids.includes("bad-kind")).link_conflict,"relation_kind_mismatch");
  assert.equal(r.links.find(l=>l.source_ids.includes("future-link")).status,"current_link_evidence_missing");
  const {links,...noLinks}=recInput,missing=reconcile(noLinks);
  assert.equal(missing.comparisons.length,0);
  assert.equal(expectation(missing,order).status,"link_records_not_supplied");
  assert.equal(reconcile({as_of,rules:{}}).status,"not_configured");
});
test("same-time contradictory rows and absent amounts do not become selected values",()=>{
  const a=structuredClone(recInput);
  a.records.push(row(deal,"contradiction",{...dealFields,amount:value("105","USD","deal_value")}));
  const r=reconcile(a);
  assert.equal(record(r,deal).status,"conflicting_latest_supplied_rows");
  assert.equal(check(r,"compare-amount",deal,order).reason,"conflicting_current_source_evidence");
  const b=structuredClone(recInput);
  b.records.push(row(deal,"partial",{...dealFields,amount:{value:"100",basis:"deal_value"}}));
  const partial=reconcile(b);
  assert.equal(record(partial,deal).latest_field_conflicts.length,0);
  assert.deepEqual(record(partial,deal).latest_partially_missing_fields,["amount"]);
  assert.equal(check(partial,"compare-amount",deal,order).status,"insufficient_evidence");
  const wrong=structuredClone(recInput);wrong.records.find(x=>x.source_id==="order-one").fields.amount.basis="confirmed_paid";
  assert.equal(check(reconcile(wrong),"compare-amount",deal,order).status,"not_comparable");
});
test("editable JSON and CSV keep inputs, refs, comparisons and draft recommendations",()=>{
  for(const [idx,input] of [allocationInput,recInput].entries()){
    const r=run(idx,{...input,export_format:"json"}),document=JSON.parse(artifact(r.result).bytes.toString());
    assert.deepEqual(document.input,input);assert.equal(document.input_sha256,r.input_sha256);
    assert.equal(run(idx,document.input).input_sha256,r.input_sha256);
    assert.deepEqual(run(idx,document.input).result,document.result);
    const csv=artifact(run(idx,{...input,export_format:"csv"}).result).bytes.toString();
    assert.ok(csv.includes(idx===0?"allocation_candidate":"result_comparisons"));
    assert.ok(csv.includes(idx===0?"load-B":"link-deal-order"));
  }
  const changed=structuredClone(allocationInput);changed.managers[1].workload.active_units=3;
  assert.equal(allocate(changed).recommendations[0].manager_id,"A");
});
function zFixture(){
  const n=(type,extra={})=>{
    const r={type,...extra};for(const k of ["min","max","regex","strict","optional","int"])r[k]=(...args)=>{r[k+"_value"]=args.length?args[0]:true;return r;};return r;
  };
  return {object:shape=>n("object",{shape}),array:item=>n("array",{item}),string:()=>n("string"),number:()=>n("number"),
    boolean:()=>n("boolean"),enum:values=>n("enum",{values}),union:choices=>n("union",{choices}),null:()=>n("null")};
}
test("one registrar through both current admission-wrapper fixtures",async()=>{
  const z=process.env.LUCH_ZOD_REFERENCE?(await import(pathToFileURL(process.env.LUCH_ZOD_REFERENCE))).z:zFixture();
  const jsonText=value=>({content:[{type:"text",text:JSON.stringify(value)}]});
  for(const port of [9253,9254]){
    const handlers=new Map(),disabled=new Set(CRM_ALLOCATION_RECONCILIATION_NAMES);
    const s={registerTool(name,options,handler){handlers.set(name,{options,handler:args=>
      disabled.has(name)?Promise.resolve({isError:true,content:[{type:"text",text:"existing_not_authorized"}]}):handler(args)});}};
    registerCrmAllocationReconciliationPort(s,{z,jsonText,appToolMeta:{fixture:true}});
    assert.deepEqual([...handlers.keys()],CRM_ALLOCATION_RECONCILIATION_NAMES);
    for(const [i,input] of [allocationInput,recInput].entries()){
      const {handler}=handlers.get(CRM_ALLOCATION_RECONCILIATION_NAMES[i]);
      assert.equal((await handler(input)).isError,true);
      disabled.delete(CRM_ALLOCATION_RECONCILIATION_NAMES[i]);
      const r=await handler(input);assert.equal(r.isError,undefined,String(port));
      assert.deepEqual(JSON.parse(r.content[0].text),run(i,input));
      assert.equal((await handler({...input,token:"no"})).isError,true);
    }
  }
});
test("unchanged common file provider local create/readback with exact export bytes",{skip:!process.env.LUCH_FILES_PROVIDER_REFERENCE},async()=>{
  const files=await import(pathToFileURL(process.env.LUCH_FILES_PROVIDER_REFERENCE));
  const {a,delivery}=artifact(reconcile({...recInput,export_format:"csv"}));
  const dir=await mkdtemp(join(tmpdir(),"luch-e6-fixture-")),path=join(dir,a.file_name);
  try{
    const written=await files.executeFiles("files_write",{...delivery.arguments,path,content:a.content});
    assert.equal(written.result.sha256,a.sha256);
    const read=await files.executeFiles("files_read",{operation:"read",path,encoding:"base64"});
    assert.equal(read.result.data,a.content);assert.equal(read.result.sha256,a.sha256);assert.equal(read.result.truncated,false);
  }finally{await unlink(path).catch(()=>{});await rmdir(dir);}
});
