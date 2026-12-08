/**
 * LUCH IG3 / F298–F299. Instagram-specific evidence adapters to the
 * existing REV1 experiment and MKT1 campaign calculations.
 * No provider query, experiment launch, publication or budget change.
 */
import {
  str,pattern,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,scope,instant,observed,canonicalText,artifact,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
import {executeRevenueREV1} from "./core_revenue_decision_rev1.mjs";
import {executeMarketingMKT1,MARKETING_CAMPAIGN_THRESHOLDS} from "./core_marketing_intelligence_mkt1.mjs";
const count=integer(0,1_000_000_000_000),metric=nullable(count);
const currency=pattern(3,"^[A-Z]{3}$"),ref=str(512);
const window=shape({start_at:stamp,end_at:stamp});
const contentFormat=en("post","reel","story","carousel");
const completeness=en("complete","partial","unknown");
const attribution=en("direct","last_click","first_click","linear","provider_reported","unknown");
const observation=shape({
  cohort_ref:id,basis_id:id,window,exposures:metric,successes:metric,
  revenue_minor:metric,cost_minor:metric,currency,completeness,source_ref:ref
});
const variant=shape({variant_id:id,content_id:id,revision:id,format:contentFormat,factor_value:str(300),observation:nullable(observation)});
const decisionRule=shape({
  metric:en("conversion_rate","revenue_per_exposure","net_value_per_exposure"),
  direction:en("higher","lower"),min_relative_delta_bps:integer(0,1_000_000),min_exposures:integer(1,1_000_000_000_000)
});
const abCapability=shape({
  account_ref:id,native_ab_available:bool,observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const organic=shape({
  account_ref:id,content_id:id,revision:id,basis_id:id,window,
  impressions:metric,clicks:metric,conversions:metric,reported_revenue_minor:metric,
  production_cost_minor:metric,currency,attribution,completeness,source_ref:ref
});
const paid=shape({
  account_ref:id,content_id:id,revision:id,basis_id:id,window,campaign_id:id,name:str(240),
  spend_minor:metric,impressions:metric,clicks:metric,conversions:metric,attributed_revenue_minor:metric,
  currency,attribution,completeness,source_ref:ref
});
const def=(name,title,description,fid,inputSchema)=>({name,title,description,inputSchema,annotations:READ_ONLY,requirements:[fid]});
export const IG3_EXPERIMENT_DEFS=[
  def("instagram_content_experiment_review","Prepare or review content experiment",
    "Prepare an editable experiment plan or validate exact supplied Instagram content revisions, comparable cohort evidence and design, then reuse existing REV1 experiment calculation.",
    "F298",shape({
      as_of:stamp,account_ref:id,experiment_id:id,mode:en("draft_plan","observed_review"),hypothesis:str(1000),
      factor:en("hook","caption","creative","format","timing"),window,basis_id:id,baseline_variant_id:id,
      variants:list(variant,20,2),decision_rule:decisionRule,constraints:list(str(500),30),
      cohort_relation:en("verified_disjoint","overlap_possible","unknown"),partition_source_ref:nullable(ref),
      design:en("controlled_verified","observational","unknown"),design_source_ref:nullable(ref),
      capability:nullable(abCapability)
    })),
  def("instagram_organic_paid_review","Review organic and paid content evidence",
    "Keep exact supplied organic and paid observations separate, reuse MKT1 campaign calculation for compatible complete paid data, and aggregate paid ROAS only with supplied disjoint attribution evidence.",
    "F299",shape({
      as_of:stamp,account_ref:id,content_id:id,revision:id,basis_id:id,window,
      organic:nullable(organic),paid_campaigns:list(paid,100),thresholds:MARKETING_CAMPAIGN_THRESHOLDS,
      paid_attribution_partition:en("verified_disjoint","overlap_possible","unknown"),
      partition_source_ref:nullable(ref)
    }))
];
function checkWindow(w,now,field,past){
  const start=instant(w.start_at,field+".start_at"),end=instant(w.end_at,field+".end_at");
  if(start>=end)fail("invalid_window",field);
  if(past&&end>now)fail("future_evidence",field+".end_at");
  return start;
}
function nativeAvailability(a,now,plannedStart){
  if(!a.capability)return "not_configured";
  const c=a.capability;scope(c,a,["account_ref"],"capability");
  const at=observed(c.observed_at,now,"capability.observed_at");
  if(c.valid_until!==null){
    const expires=instant(c.valid_until,"capability.valid_until");if(expires<at)fail("invalid_validity","capability");
    if(expires<now)return "expired_capability";
    if(c.native_ab_available&&plannedStart!==null&&expires<plannedStart)return "capability_expires_before_start";
  }
  return c.native_ab_available?"supplied_native_available":"supplied_native_unavailable";
}
function experiment(a){
  const now=instant(a.as_of,"as_of"),review=a.mode==="observed_review";
  const start=checkWindow(a.window,now,"window",review);
  unique(a.variants,x=>x.variant_id,"variants");unique(a.variants,x=>canonicalText([x.content_id,x.revision]),"variants.content_revision");
  unique(a.variants,x=>x.factor_value.normalize("NFKC").trim().toLowerCase(),"variants.factor_value");
  if(!a.variants.some(x=>x.variant_id===a.baseline_variant_id))fail("unknown_baseline","baseline_variant_id");
  const native=nativeAvailability(a,now,review?null:start),reasons=[];
  if(!review&&start<now)reasons.push("planned_window_already_started");
  if(review){
    if(a.cohort_relation!=="verified_disjoint"||!a.partition_source_ref)reasons.push("cohort_partition_not_verified");
    if(a.design!=="controlled_verified"||!a.design_source_ref)reasons.push("controlled_design_not_verified");
  }
  if(a.factor!=="format"&&new Set(a.variants.map(x=>x.format)).size>1)reasons.push("different_formats_outside_declared_factor");
  const checked=a.variants.map((v,i)=>{
    const o=v.observation,issues=[];
    if(review){
      if(!o)issues.push("missing_observation");
      else{
        checkWindow(o.window,now,"variants["+i+"].observation.window",true);
        if(canonicalText(o.window)!==canonicalText(a.window))issues.push("different_window");
        if(o.basis_id!==a.basis_id)issues.push("different_metric_basis");
        if(o.completeness!=="complete")issues.push("incomplete_observation");
        if(o.exposures===null)issues.push("missing_exposures");
        if(a.decision_rule.metric==="conversion_rate"&&o.successes===null)issues.push("missing_successes");
        if(a.decision_rule.metric!=="conversion_rate"&&o.revenue_minor===null)issues.push("missing_revenue");
        if(a.decision_rule.metric==="net_value_per_exposure"&&o.cost_minor===null)issues.push("missing_cost");
        if(o.exposures!==null&&o.successes!==null&&o.successes>o.exposures)issues.push("inconsistent_nested_counts");
      }
    }
    return {...v,issues};
  });
  if(review){
    const observed=checked.filter(v=>v.observation);
    if(new Set(observed.map(v=>v.observation.cohort_ref)).size!==observed.length)reasons.push("duplicate_cohort_ref");
    if(new Set(observed.map(v=>v.observation.currency)).size>1)reasons.push("currency_mismatch");
    if(checked.some(v=>v.issues.length))reasons.push("variant_evidence_incomplete_or_incomparable");
  }
  let shared=null;
  if(review&&!reasons.length){
    const ordered=[checked.find(v=>v.variant_id===a.baseline_variant_id),...checked.filter(v=>v.variant_id!==a.baseline_variant_id)];
    // The existing REV1 signature has non-null values for every possible metric.
    // Zero placeholders below are strictly unused fields for the selected metric,
    // never returned as observed amounts; the original supplied nulls are retained.
    const groups=ordered.map(v=>{
      const o=v.observation;
      return {group_id:v.variant_id,label:v.variant_id,exposures:o.exposures,
        successes:o.successes??0,revenue_minor:o.revenue_minor??0,cost_minor:o.cost_minor??0,currency:o.currency};
    });
    const r=executeRevenueREV1("revenue_experiment_review",{as_of:a.as_of,experiment_id:a.experiment_id,
      hypothesis:a.hypothesis,window:a.window,groups,decision_rule:a.decision_rule,constraints:a.constraints});
    if(r.ok)shared=r.result;else reasons.push("existing_experiment_calculation_failed");
  }
  const doc={schema:"luch.instagram.content-experiment.v1",as_of:a.as_of,account_ref:a.account_ref,experiment_id:a.experiment_id,
    mode:a.mode,hypothesis:a.hypothesis,factor:a.factor,window:a.window,basis_id:a.basis_id,baseline_variant_id:a.baseline_variant_id,
    decision_rule:a.decision_rule,constraints:a.constraints,variants:checked,design:a.design,design_source_ref:a.design_source_ref,
    cohort_relation:a.cohort_relation,partition_source_ref:a.partition_source_ref,native_capability_status:native,
    capability_source_ref:a.capability?.source_ref??null,
    status:!review?(reasons.length?"needs_revision":native==="supplied_native_available"?"ready_source_only":"manual_plan_only"):
      shared?"supplied_descriptive_comparison":"not_comparable",
    reasons,existing_REV1_comparison:shared,experiment_launched:false,significance_claimed:false};
  return {...doc,artifact:artifact("instagram-content-experiment.json","application/json",doc)};
}
function exactRatio(n,d){return n===null||d===null||d===0?null:{numerator:String(n),denominator:String(d)};}
function organicPaid(a){
  const now=instant(a.as_of,"as_of");checkWindow(a.window,now,"window",true);
  unique(a.paid_campaigns,x=>x.campaign_id,"paid_campaigns");
  function compatible(x,field){
    scope(x,a,["account_ref","content_id","revision","basis_id"],field);checkWindow(x.window,now,field+".window",true);
    if(canonicalText(x.window)!==canonicalText(a.window))fail("different_window",field+".window");
  }
  if(a.organic)compatible(a.organic,"organic");
  const eligible=[],rows=a.paid_campaigns.map((c,i)=>{
    compatible(c,"paid_campaigns["+i+"]");
    const known=[c.spend_minor,c.impressions,c.clicks,c.conversions,c.attributed_revenue_minor].every(x=>x!==null);
    const nested=known&&c.clicks<=c.impressions&&c.conversions<=c.clicks;
    // The shared MKT1 calculation compares scaled integer products with BigInt.
    const status=!known||c.completeness!=="complete"?"incomplete_metrics":
      c.attribution==="unknown"?"unknown_attribution":!nested?"metric_definition_not_nested":"ready_shared_calculation";
    if(status==="ready_shared_calculation")eligible.push({
      campaign_id:c.campaign_id,name:c.name,currency:c.currency,window:c.window,attribution:c.attribution,
      spend_minor:c.spend_minor,impressions:c.impressions,clicks:c.clicks,conversions:c.conversions,
      attributed_revenue_minor:c.attributed_revenue_minor,data_completeness:c.completeness,source_ref:c.source_ref
    });
    return {observation:c,status,reported_revenue_to_spend:exactRatio(c.attributed_revenue_minor,c.spend_minor),
      attribution_confirmed_by_supplied_basis:c.attribution!=="unknown",existing_MKT1_review:null};
  });
  if(eligible.length){
    const paidCurrencies=new Set(a.paid_campaigns.map(x=>x.currency));
    const thresholds=a.thresholds.cpa_currency===undefined&&paidCurrencies.size>1
      ?{...a.thresholds,cpa_currency:null}
      :a.thresholds;
    const r=executeMarketingMKT1("marketing_campaign_effectiveness_review",{as_of:a.as_of,campaigns:eligible,thresholds});
    const byId=new Map((r.ok?r.result.rows:[]).map(x=>[x.campaign_id,x]));
    for(const x of rows)if(x.status==="ready_shared_calculation"){
      x.existing_MKT1_review=byId.get(x.observation.campaign_id)??null;
      if(!x.existing_MKT1_review)x.status="shared_calculation_unavailable";
    }
  }
  const byCurrency=new Map();
  for(const p of a.paid_campaigns){
    if(!byCurrency.has(p.currency))byCurrency.set(p.currency,[]);
    byCurrency.get(p.currency).push(p);
  }
  const sums=[...byCurrency].sort(([x],[y])=>cmp(x,y)).map(([code,items])=>{
    const complete=items.every(x=>x.spend_minor!==null&&x.attributed_revenue_minor!==null&&x.completeness==="complete"&&x.attribution!=="unknown");
    const disjoint=a.paid_attribution_partition==="verified_disjoint"&&a.partition_source_ref!==null;
    const sameAttribution=new Set(items.map(x=>x.attribution)).size===1;
    const valid=complete&&disjoint&&sameAttribution;
    if(!valid)return {currency:code,campaign_count:items.length,aggregate_status:!complete?"incomplete_evidence":!disjoint?"attribution_overlap_unresolved":"different_attribution_basis",total_spend_minor:null,total_attributed_revenue_minor:null,roas:null};
    const spend=items.reduce((n,x)=>n+BigInt(x.spend_minor),0n),revenue=items.reduce((n,x)=>n+BigInt(x.attributed_revenue_minor),0n);
    return {currency:code,campaign_count:items.length,aggregate_status:"supplied_disjoint_partition",total_spend_minor:spend.toString(),
      total_attributed_revenue_minor:revenue.toString(),roas:spend===0n?null:{numerator:revenue.toString(),denominator:spend.toString()}};
  });
  const doc={schema:"luch.instagram.organic-paid-review.v1",as_of:a.as_of,account_ref:a.account_ref,content_id:a.content_id,revision:a.revision,
    basis_id:a.basis_id,window:a.window,organic:a.organic,organic_status:a.organic?"supplied_observation":"not_supplied",
    paid:rows,paid_currency_summaries:sums,paid_attribution_partition:a.paid_attribution_partition,
    partition_source_ref:a.partition_source_ref,organic_and_paid_unique_totals_combined:false,
    ad_budget_changed:false};
  return {...doc,artifact:artifact("instagram-organic-paid-review.json","application/json",doc)};
}
export const IG3_EXPERIMENT_HANDLERS={instagram_content_experiment_review:experiment,instagram_organic_paid_review:organicPaid};
