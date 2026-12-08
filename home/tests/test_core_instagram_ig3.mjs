import test from "node:test";
import assert from "node:assert/strict";
import {executeInstagramIG3,IG3_DESCRIPTORS,IG3_NAMES,IG3_REQUIREMENTS} from "../app/core_instagram_ig3.mjs";
import {digest} from "../app/core_getcourse_supplied_data.mjs";
const as_of="2026-12-07T08:00:00Z",at="2026-12-06T00:00:00Z",account_ref="brand-account";
const window={start_at:"2026-12-01T00:00:00Z",end_at:"2026-12-06T00:00:00Z"};
function run(name,args){const r=executeInstagramIG3(name,{as_of,...args});assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_action,"none");assert.equal(r.provider_status,"not_configured");return r.result;}
const entry={entry_id:"e1",label:"View workshop",action:{kind:"open_reference",target_ref:"approved-link",answer_text:null,url:"https://example.com/workshop",source_ref:"approved"}};
const commonCapability={account_ref,observed_at:at,valid_until:null,source_ref:"supplied-capability",supported_actions:["open_reference"]};
test("F266: editable starter/menu draft using exact supplied capability",()=>{
  const capability={...commonCapability,starters_available:true,menu_available:false,max_starters:4,max_menu_items:0,max_label_chars:100};
  const r=run("instagram_conversation_entry_draft",{account_ref,starters:[entry],menu:[],capability});
  assert.equal(r.status,"ready_source_only");assert.equal(r.configured,false);
  assert.equal(r.artifact.sha256,digest(r.artifact.text));
  const missing=run("instagram_conversation_entry_draft",{account_ref,starters:[entry],menu:[],capability:null});
  assert.equal(missing.status,"not_configured");assert.equal(missing.starters[0].entry_id,"e1");
});
test("F267: interactive card from one incoming interaction and native capability",()=>{
  const interaction={account_ref,thread_ref:"thread",incoming_ref:"message",received_at:at,source_ref:"incoming"};
  const capability={...commonCapability,formats:["cards"],max_options:4,max_cards:4,max_actions_per_card:3,max_label_chars:50,max_title_chars:100,max_body_chars:2000,supported_media:["image"]};
  const card={card_id:"c1",title:"Workshop",body:"Details",media_ref:"asset",media_kind:"image",actions:[entry]};
  const r=run("instagram_interactive_reply_draft",{account_ref,interaction,format:"cards",body:"Here are the options",options:[],cards:[card],capability});
  assert.equal(r.status,"ready_source_only");assert.equal(r.cards[0].media_ref,"asset");assert.equal(r.reply_sent,false);
  const unsupported=run("instagram_interactive_reply_draft",{account_ref,interaction,format:"cards",body:"Details",options:[],cards:[{...card,media_kind:"video"}],capability});
  assert.equal(unsupported.status,"needs_revision");assert.equal(unsupported.issues[0].code,"media_not_supported");
});
test("F271: accepted goal is not confirmed, exact confirmation ends review",()=>{
  const args={account_ref,thread_ref:"thread",goal_mode:"all",goals:[{goal_id:"g",kind:"booking",expected_target_ref:"booking-request"}]};
  const receipt={receipt_id:"r1",account_ref,thread_ref:"thread",goal_id:"g",kind:"booking",target_ref:"booking-request",outcome_ref:null,status:"accepted",observed_at:at,source_ref:"receipt"};
  let r=run("instagram_conversation_goal_review",{...args,receipts:[receipt]});
  assert.equal(r.goal_reached_by_supplied_evidence,false);assert.equal(r.recommendation,"reconcile_before_repeat");
  r=run("instagram_conversation_goal_review",{...args,receipts:[receipt,{...receipt,receipt_id:"r2",outcome_ref:"booking1",status:"confirmed",observed_at:"2026-12-06T01:00:00Z"}]});
  assert.equal(r.goal_reached_by_supplied_evidence,true);assert.equal(r.recommendation,"no_further_goal_action");
});
test("F277: exact per-account settings, no cross-brand fallback",()=>{
  const workspace_ref="w";
  const member=(account_ref,brand_ref)=>({workspace_ref,account_ref,brand_ref,expected_settings_revision:"r1",connection_state:"configured",observed_at:at,valid_until:null,source_ref:"membership"});
  const settings=(account_ref,brand_ref,public_name)=>({account_ref,brand_ref,revision:"r1",public_name,locale:"en",timezone:"UTC",voice_profile_ref:"voice",content_policy_refs:["policy"],observed_at:at,source_ref:"settings"});
  const r=run("instagram_brand_workspace_review",{workspace_ref,selected_account_ref:"a2",accounts:[member("a1","b1"),member("a2","b2")],
    settings:[settings("a1","b1","Brand One"),settings("a2","b2","Brand Two")]});
  assert.equal(r.selected_settings.public_name,"Brand Two");assert.equal(r.accounts[0].settings.brand_ref,"b1");assert.equal(r.account_switched,false);
  const missing=run("instagram_brand_workspace_review",{workspace_ref,selected_account_ref:"a2",accounts:[member("a1","b1"),member("a2","b2")],settings:[settings("a1","b1","Brand One")]});
  assert.equal(missing.selected_status,"settings_missing");assert.equal(missing.selected_settings,null);
});
test("F298: controlled supplied content variants reuse exact REV1 comparison",()=>{
  const obs=(cohort_ref,successes)=>({cohort_ref,basis_id:"reach",window,exposures:1000,successes,revenue_minor:null,cost_minor:null,currency:"USD",completeness:"complete",source_ref:"experiment-observation"});
  const a={account_ref,experiment_id:"experiment",mode:"observed_review",hypothesis:"Compare hooks",factor:"hook",window,basis_id:"reach",baseline_variant_id:"v1",
    variants:[{variant_id:"v1",content_id:"p1",revision:"r1",format:"reel",factor_value:"Old hook",observation:obs("c1",100)},
      {variant_id:"v2",content_id:"p2",revision:"r1",format:"reel",factor_value:"New hook",observation:obs("c2",130)}],
    decision_rule:{metric:"conversion_rate",direction:"higher",min_relative_delta_bps:1000,min_exposures:500},constraints:["same measurement"],
    cohort_relation:"verified_disjoint",partition_source_ref:"partition",design:"controlled_verified",design_source_ref:"design",capability:null};
  const r=run("instagram_content_experiment_review",a);
  assert.equal(r.status,"supplied_descriptive_comparison");assert.deepEqual(r.existing_REV1_comparison.decision_candidates,["v2"]);
  assert.equal(r.variants[0].observation.revenue_minor,null);assert.equal(r.experiment_launched,false);
  const incomplete=run("instagram_content_experiment_review",{...a,cohort_relation:"unknown"});
  assert.equal(incomplete.status,"not_comparable");assert.equal(incomplete.existing_REV1_comparison,null);
});
test("F299: separate organic/paid evidence and reuse MKT1 with disjoint aggregate",()=>{
  const common={account_ref,content_id:"p1",revision:"r1",basis_id:"basis",window,currency:"USD",attribution:"last_click",completeness:"complete",source_ref:"supplied-insight"};
  const organic={...common,impressions:1000,clicks:100,conversions:10,reported_revenue_minor:6000,production_cost_minor:null};
  const paid={...common,campaign_id:"c1",name:"Campaign",spend_minor:1000,impressions:1000,clicks:100,conversions:10,attributed_revenue_minor:4000};
  const args={account_ref,content_id:"p1",revision:"r1",basis_id:"basis",window,organic,paid_campaigns:[paid,{...paid,campaign_id:"c2",spend_minor:2000,attributed_revenue_minor:5000}],
    thresholds:{min_ctr_bps:300,max_cpa_minor:500,min_roas_milli:2000},paid_attribution_partition:"verified_disjoint",partition_source_ref:"partition"};
  const r=run("instagram_organic_paid_review",args);
  assert.equal(r.organic.impressions,1000);assert.equal(r.paid[0].existing_MKT1_review.ratios.ctr_bps.decimal,"1000.0000");
  assert.deepEqual(r.paid_currency_summaries[0].roas,{numerator:"9000",denominator:"3000"});
  assert.equal(r.organic_and_paid_unique_totals_combined,false);
  const overlap=run("instagram_organic_paid_review",{...args,paid_attribution_partition:"unknown"});
  assert.equal(overlap.paid_currency_summaries[0].roas,null);
});
test("six exact typed source requirements",()=>{
  assert.equal(IG3_DESCRIPTORS.length,6);assert.equal(new Set(IG3_NAMES).size,6);
  assert.deepEqual(Object.values(IG3_REQUIREMENTS).flat(),["F266","F267","F271","F277","F298","F299"]);
});
test("F299 delegates valid large products to exact shared campaign arithmetic",()=>{
  const paid={account_ref,content_id:"p1",revision:"r1",basis_id:"basis",window,currency:"USD",attribution:"direct",completeness:"complete",source_ref:"supplied-insight",
    campaign_id:"c1",name:"Campaign",spend_minor:100,impressions:999999999999,clicks:999899999999,conversions:1,attributed_revenue_minor:100};
  const args={account_ref,content_id:"p1",revision:"r1",basis_id:"basis",window,organic:null,paid_campaigns:[paid],
    thresholds:{min_ctr_bps:9999,max_cpa_minor:100,min_roas_milli:1000},paid_attribution_partition:"verified_disjoint",partition_source_ref:"partition"};
  const r=run("instagram_organic_paid_review",args);
  assert.equal(r.paid[0].status,"ready_shared_calculation");
  assert.equal(r.paid[0].existing_MKT1_review.evaluations[0].status,"below");
  assert.equal(r.paid[0].existing_MKT1_review.ratios.ctr_bps.numerator,"9998999999990000");
  const incomplete=run("instagram_organic_paid_review",{...args,paid_campaigns:[{...paid,clicks:null}]});
  assert.equal(incomplete.paid[0].status,"incomplete_metrics");
  assert.equal(incomplete.paid[0].existing_MKT1_review,null);
});
test("F299 forwards an explicit CPA currency for mixed paid sources",()=>{
  const paid={account_ref,content_id:"p1",revision:"r1",basis_id:"basis",window,currency:"USD",attribution:"direct",completeness:"complete",source_ref:"usd-insight",
    campaign_id:"c1",name:"USD Campaign",spend_minor:1000,impressions:1000,clicks:100,conversions:10,attributed_revenue_minor:4000};
  const eur={...paid,campaign_id:"c2",name:"EUR Campaign",currency:"EUR",source_ref:"eur-insight"};
  const args={account_ref,content_id:"p1",revision:"r1",basis_id:"basis",window,organic:null,paid_campaigns:[paid,eur],
    thresholds:{min_ctr_bps:300,max_cpa_minor:50,min_roas_milli:2000},paid_attribution_partition:"unknown",partition_source_ref:null};
  const r=run("instagram_organic_paid_review",{...args,thresholds:{...args.thresholds,cpa_currency:"USD"}});
  const cpa=row=>row.existing_MKT1_review.evaluations.find(x=>x.metric==="cpa_minor");
  assert.equal(cpa(r.paid[0]).status,"above");
  assert.equal(cpa(r.paid[1]).reason,"cpa_currency_mismatch");
  assert.equal(r.paid[1].existing_MKT1_review.ratios.cpa_minor.decimal,"100.00");
});
test("F299 filtering a partial foreign-currency campaign does not infer a CPA currency",()=>{
  const paid={account_ref,content_id:"p1",revision:"r1",basis_id:"basis",window,currency:"USD",attribution:"direct",completeness:"complete",source_ref:"usd-insight",
    campaign_id:"c1",name:"USD Campaign",spend_minor:1000,impressions:1000,clicks:100,conversions:10,attributed_revenue_minor:4000};
  const partial={...paid,campaign_id:"c2",currency:"EUR",completeness:"partial",source_ref:"eur-insight"};
  const args={account_ref,content_id:"p1",revision:"r1",basis_id:"basis",window,organic:null,paid_campaigns:[paid,partial],
    thresholds:{min_ctr_bps:300,max_cpa_minor:50,min_roas_milli:2000},paid_attribution_partition:"unknown",partition_source_ref:null};
  const r=run("instagram_organic_paid_review",args);
  const review=r.paid[0].existing_MKT1_review;
  assert.equal(review.evaluations.find(x=>x.metric==="cpa_minor").reason,"cpa_currency_not_supplied");
  assert.ok(review.recommendations.every(x=>x.metric!=="cpa_minor"));
  assert.equal(review.ratios.roas_milli.decimal,"4000.000");
  assert.equal(r.paid[1].status,"incomplete_metrics");
  const single=run("instagram_organic_paid_review",{...args,paid_campaigns:[paid]});
  assert.equal(single.paid[0].existing_MKT1_review.evaluations.find(x=>x.metric==="cpa_minor").status,"above");
});
test("F298 draft requires future start and native evidence that covers it",()=>{
  const future={start_at:"2026-12-08T00:00:00Z",end_at:"2026-12-09T00:00:00Z"};
  const capability={account_ref,observed_at:at,valid_until:future.start_at,native_ab_available:true,source_ref:"capability"};
  const args={account_ref,experiment_id:"plan",mode:"draft_plan",hypothesis:"Compare hooks",factor:"hook",window:future,basis_id:"reach",baseline_variant_id:"v1",
    variants:[{variant_id:"v1",content_id:"p1",revision:"r1",format:"reel",factor_value:"First hook",observation:null},{variant_id:"v2",content_id:"p2",revision:"r1",format:"reel",factor_value:"Second hook",observation:null}],
    decision_rule:{metric:"conversion_rate",direction:"higher",min_relative_delta_bps:1000,min_exposures:500},constraints:[],cohort_relation:"unknown",partition_source_ref:null,design:"unknown",design_source_ref:null,capability};
  const elapsed=run("instagram_content_experiment_review",{...args,window});
  assert.equal(elapsed.status,"needs_revision");assert.ok(elapsed.reasons.includes("planned_window_already_started"));
  const expiring=run("instagram_content_experiment_review",{...args,capability:{...capability,valid_until:as_of}});
  assert.equal(expiring.status,"manual_plan_only");assert.equal(expiring.native_capability_status,"capability_expires_before_start");
  const ready=run("instagram_content_experiment_review",args);
  assert.equal(ready.status,"ready_source_only");assert.equal(ready.experiment_launched,false);
});
