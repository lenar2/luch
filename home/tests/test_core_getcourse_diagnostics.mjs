import test from "node:test";
import assert from "node:assert/strict";
import {executeGetcourseDiagnostics,GETCOURSE_DIAGNOSTICS_DESCRIPTORS,GETCOURSE_DIAGNOSTICS_REQUIREMENTS,
  GETCOURSE_DIAGNOSTICS_SKILL,registerGetcourseDiagnosticsPort} from "../app/core_getcourse_diagnostics.mjs";
const funnel="getcourse_funnel_diagnostics",mail="getcourse_mailing_diagnostics";
const window={start:"2026-11-02",end_exclusive:"2026-11-09"};
const prev={start:"2026-10-26",end_exclusive:"2026-11-02"};
const stages=members=>["landing","registered","attended","paid"].map((id,i)=>({id,label:id,members:members[i]}));
const f=(members,w=window)=>({source_id:"s1",definition_id:"cohort_v1",window:w,stages:stages(members)});
const m=(overrides={})=>({source_id:"mail_export",campaign_id:"weekly",definition_id:"distinct_v1",window,
  targeted:1000,attempted:900,delivered:800,failed:70,unsubscribed:20,matched_registered:80,matched_purchased:16,
  attribution_method:"explicit_recipient_link",error_groups:[{code:"bounce",recipients:45},{code:"invalid",recipients:25}],...overrides});
test("funnel identifies both count and rate bottlenecks; compares previous equivalent window",()=>{
  const r=executeGetcourseDiagnostics(funnel,{current:f([1000,500,450,90]),baseline:f([800,400,320,40],prev)});
  assert.equal(r.ok,true);assert.equal(r.provider_action,"none");
  assert.deepEqual(r.result.current.largest_observed_count_losses,[{from:"landing",to:"registered",lost_members:500}]);
  assert.deepEqual(r.result.current.largest_observed_rate_losses,[{from:"attended",to:"paid",loss_rate:0.8}]);
  assert.ok(Math.abs(r.result.comparison.overall_conversion_change_pp-4)<1e-10);
});
test("missing stage not zero and no inferred adjacent loss",()=>{
  const r=executeGetcourseDiagnostics(funnel,{current:f([100,null,30,0])}).result.current;
  assert.deepEqual(r.missing_stage_ids,["registered"]);assert.equal(r.transitions[0].lost_members,null);
  assert.equal(r.transitions[1].conversion,null);assert.equal(r.transitions[2].conversion,0);
});
test("zero base stays undefined instead of NaN",()=>{
  const r=executeGetcourseDiagnostics(funnel,{current:f([0,0,0,0])}).result.current;
  assert.equal(r.overall_conversion,null);assert.equal(r.transitions[0].evidence,"zero_base");
  assert.deepEqual(r.largest_observed_rate_losses,[]);
});
test("non-nested and duplicate stages fail; invalid calendar date fails",()=>{
  assert.equal(executeGetcourseDiagnostics(funnel,{current:f([100,null,110,0])}).error,"non_nested_cohort");
  const x=f([100,50,20,10]);x.stages[1].id=x.stages[0].id;
  assert.equal(executeGetcourseDiagnostics(funnel,{current:x}).error,"duplicate_id");
  assert.equal(executeGetcourseDiagnostics(funnel,{current:f([1,1,1,1],{start:"2026-02-30",end_exclusive:"2026-03-10"})}).error,"invalid_date");
});
test("mismatched stage sequence and window do not claim comparison",()=>{
  const b=f([100,50,20,10],prev);b.stages[2].id="webinar";
  assert.equal(executeGetcourseDiagnostics(funnel,{current:f([100,50,20,10]),baseline:b}).result.comparison.reason,"different_stage_sequence");
  assert.equal(executeGetcourseDiagnostics(funnel,{current:f([100,50,20,10]),baseline:f([100,50,20,10])}).result.comparison.comparable,false);
});
test("mailing aggregates delivery and observed conversion without causal claim",()=>{
  const r=executeGetcourseDiagnostics(mail,{current:m(),baseline:m({window:prev,delivered:750,failed:80,matched_purchased:15})});
  assert.equal(r.ok,true);assert.equal(r.result.current.unclassified_attempted,30);
  assert.equal(r.result.current.rates.opt_out_rate,0.025);assert.equal(r.result.current.rates.observed_purchase_rate,0.02);
  assert.equal(r.result.comparison.rate_changes_pp.observed_purchase_rate,0);
  assert.equal(r.result.current.error_groups[0].code,"bounce");
  assert.match(r.result.assumptions[1],/not causal/);
});
test("missing attribution stays null; absent error groups distinguish empty list",()=>{
  const input=m({matched_registered:null,matched_purchased:null,attribution_method:"not_configured"});
  delete input.error_groups;
  const r=executeGetcourseDiagnostics(mail,{current:input,baseline:m({window:prev})}).result;
  assert.equal(r.current.rates.observed_registration_rate,null);
  assert.equal(r.current.error_groups,null);
  assert.equal(r.comparison.rate_changes_pp.observed_registration_rate,null);
  assert.equal(executeGetcourseDiagnostics(mail,{current:{...input,matched_registered:1}}).error,"attribution_not_configured");
});
test("mailing rejects impossible or duplicate counts and unknown fields",()=>{
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({failed:200})}).error,"inconsistent_recipient_counts");
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({attempted:null,delivered:1001})}).error,"inconsistent_recipient_counts");
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({error_groups:[{code:"x",recipients:71}]})}).error,"inconsistent_error_groups");
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({error_groups:[{code:"x",recipients:1},{code:"x",recipients:1}]})}).error,"duplicate_id");
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({email:"no"})}).error,"unknown_argument");
});
test("mailing failure groups cannot exceed remaining recipients even with failed count unknown",()=>{
  const c={targeted:100,attempted:100,delivered:95,failed:null,unsubscribed:null,
    matched_registered:null,matched_purchased:null,error_groups:[{code:"bounce",recipients:90}]};
  assert.equal(executeGetcourseDiagnostics(mail,{current:m(c)}).error,"inconsistent_error_groups");
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({...c,attempted:null})}).error,"inconsistent_error_groups");
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({...c,targeted:null})}).error,"inconsistent_error_groups");
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({...c,error_groups:[{code:"bounce",recipients:5}]})}).ok,true);
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({...c,attempted:null,targeted:null})}).ok,true);
  assert.equal(executeGetcourseDiagnostics(mail,{current:m({...c,delivered:null})}).ok,true);
});
test("descriptor and existing skill scope stay read only; register both handlers",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,null:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  const found=[];registerGetcourseDiagnosticsPort({registerTool:(name,metadata,handler)=>found.push({name,metadata,handler})},{z,jsonText:x=>x,appToolMeta:{}});
  assert.deepEqual(found.map(x=>x.name),GETCOURSE_DIAGNOSTICS_DESCRIPTORS.map(x=>x.name));
  assert.deepEqual(GETCOURSE_DIAGNOSTICS_REQUIREMENTS,{[funnel]:["F368"],[mail]:["F380"]});
  assert.equal(GETCOURSE_DIAGNOSTICS_SKILL.id,"luch-getcourse-sales");
  for(const x of found)assert.equal(x.metadata.annotations.readOnlyHint,true);
  assert.equal((await found[0].handler({current:f([100,50,20,10])})).ok,true);
  assert.equal((await found[1].handler({current:m({failed:900})})).isError,true);
});
