import assert from "node:assert/strict";
import test from "node:test";
import {REVENUE_REV1_DESCRIPTORS,REVENUE_REV1_NAMES,REVENUE_REV1_SKILLS,executeRevenueREV1} from "../app/core_revenue_decision_rev1.mjs";
const as_of="2026-12-07T07:00:00Z";
const run=(name,args)=>{const r=executeRevenueREV1(name,args);assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_action,"none");return r.result;};
assert.equal(REVENUE_REV1_DESCRIPTORS.length,6);assert.equal(new Set(REVENUE_REV1_NAMES).size,6);assert.equal(REVENUE_REV1_SKILLS.length,2);

const radar=run("revenue_money_opportunity_radar",{as_of,opportunities:[{opportunity_id:"o1",title:"Recover invoice",currency:"USD",expected_benefit_minor:10000,execution_cost_minor:1000,confidence_bps:8000,urgency:"high",deadline:null,evidence_status:"confirmed",source_ref:"invoice-ledger"}]});
assert.equal(radar.currency_groups[0].items[0].expected_net.numerator,"70000000");assert.equal(radar.cross_currency_ranking,false);

const map=run("revenue_content_outcome_map",{as_of,content:[{content_id:"c1",revision:"r1",channel:"telegram",published_at:"2026-12-01T00:00:00Z",source_ref:"content-log"}],outcomes:[{outcome_id:"p1",kind:"payment",occurred_at:"2026-12-02T00:00:00Z",status:"confirmed",amount_minor:25000,currency:"USD",source_ref:"payment-log"}],links:[{link_id:"l1",content_id:"c1",outcome_id:"p1",relation:"explicit_id",confidence_bps:10000,source_ref:"utm-order-link"}]});
assert.equal(map.totals_by_currency.USD.observed_confirmed_revenue_minor,25000);assert.equal(map.identity_inference_performed,false);

const lost=run("revenue_lost_money_radar",{as_of,items:[{item_id:"x1",kind:"unpaid_order",title:"Order",amount_minor:5000,currency:"USD",due_at:"2026-12-01T00:00:00Z",status:"open",evidence_status:"confirmed",execution_cost_minor:200,urgency:"critical",source_ref:"order-ledger"}]});
assert.equal(lost.currency_groups[0].items[0].overdue,true);assert.equal(lost.external_action,"none");

const experiment=run("revenue_experiment_review",{as_of,experiment_id:"e1",hypothesis:"Variant improves conversion",window:{start_at:"2026-12-01T00:00:00Z",end_at:"2026-12-06T00:00:00Z"},groups:[{group_id:"base",label:"Base",exposures:1000,successes:100,revenue_minor:10000,cost_minor:1000,currency:"USD"},{group_id:"new",label:"New",exposures:1000,successes:130,revenue_minor:14000,cost_minor:1200,currency:"USD"}],decision_rule:{metric:"conversion_rate",direction:"higher",min_relative_delta_bps:1000,min_exposures:500},constraints:["same traffic source"]});
assert.deepEqual(experiment.decision_candidates,["new"]);assert.equal(experiment.statistical_significance_claimed,false);

const brief=run("revenue_owner_priority_brief",{as_of,max_items:1,items:[{item_id:"b1",kind:"result",title:"Payment recovered",evidence_status:"confirmed",severity:"info",expected_benefit_minor:8000,execution_cost_minor:500,currency:"USD",next_action:"Record receipt",source_ref:"receipt"},{item_id:"b2",kind:"opportunity",title:"Possible lead",evidence_status:"estimated",severity:"critical",expected_benefit_minor:20000,execution_cost_minor:1000,currency:"USD",next_action:"Review evidence",source_ref:"lead"}]});
assert.equal(brief.items[0].item_id,"b1");assert.equal(brief.omitted_count,1);assert.equal(brief.actions_executed,0);

const ledger=run("execution_economic_result_ledger",{as_of,entries:[{entry_id:"r1",kind:"revenue",occurred_at:"2026-12-06T00:00:00Z",evidence_status:"confirmed",amount_minor:10000,currency:"USD",minutes:null,source_ref:"bank-entry"},{entry_id:"c1",kind:"cost",occurred_at:"2026-12-06T00:00:00Z",evidence_status:"confirmed",amount_minor:2000,currency:"USD",minutes:null,source_ref:"provider-invoice"},{entry_id:"t1",kind:"time_saved",occurred_at:"2026-12-06T00:00:00Z",evidence_status:"estimated",amount_minor:null,currency:null,minutes:45,source_ref:"benchmark"}]});
assert.equal(ledger.by_currency.USD.confirmed.net_minor,8000);assert.equal(ledger.time_saved.estimated_minutes,45);assert.equal(ledger.time_monetized,false);
test("F421: an exact payment is counted once across explicit and modeled attribution",()=>{
const overlap=run("revenue_content_outcome_map",{as_of,content:[{content_id:"c1",revision:"r1",channel:"telegram",published_at:"2026-12-01T00:00:00Z",source_ref:"content-log"},{content_id:"c2",revision:"r1",channel:"instagram",published_at:"2026-12-01T00:00:00Z",source_ref:"content-log2"}],outcomes:[{outcome_id:"p1",kind:"payment",occurred_at:"2026-12-02T00:00:00Z",status:"confirmed",amount_minor:25000,currency:"USD",source_ref:"payment-log"},{outcome_id:"p2",kind:"payment",occurred_at:"2026-12-03T00:00:00Z",status:"confirmed",amount_minor:10000,currency:"USD",source_ref:"payment-log2"}],links:[{link_id:"l1",content_id:"c1",outcome_id:"p1",relation:"explicit_id",confidence_bps:10000,source_ref:"utm-order-link"},{link_id:"l2",content_id:"c2",outcome_id:"p1",relation:"model_estimate",confidence_bps:5000,source_ref:"estimate"},{link_id:"l3",content_id:"c2",outcome_id:"p2",relation:"model_estimate",confidence_bps:5000,source_ref:"estimate2"}]});
assert.equal(overlap.links.length,3);assert.equal(overlap.totals_by_currency.USD.observed_confirmed_revenue_minor,25000);assert.equal(overlap.totals_by_currency.USD.modeled_confirmed_revenue_minor,10000);assert.deepEqual(overlap.modeled_overlap_outcome_ids,["p1"]);
});
test("F423: experiment metrics use exact signed decimal rounding", () => {
  const group = { label: "Group", successes: 0, currency: "USD" };
  const review = run("revenue_experiment_review", {
    as_of,
    experiment_id: "exact-metrics",
    hypothesis: "Variant improves net value",
    window: { start_at: "2026-12-01T00:00:00Z", end_at: "2026-12-06T00:00:00Z" },
    groups: [
      { ...group, group_id: "base", exposures: 640, revenue_minor: 3, cost_minor: 0 },
      { ...group, group_id: "loss", exposures: 640, revenue_minor: 0, cost_minor: 3 },
      { ...group, group_id: "high", exposures: 5, revenue_minor: 333333333333, cost_minor: 0 },
      { ...group, group_id: "empty", exposures: 0, revenue_minor: 0, cost_minor: 0 }
    ],
    decision_rule: { metric: "net_value_per_exposure", direction: "higher", min_relative_delta_bps: 1000, min_exposures: 1 },
    constraints: []
  });
  assert.deepEqual(review.groups.map(row => row.metric), [
    { numerator: "3", denominator: "640", decimal: "0.004688" },
    { numerator: "-3", denominator: "640", decimal: "-0.004688" },
    { numerator: "333333333333", denominator: "5", decimal: "66666666666.600000" },
    { numerator: "0", denominator: "0", decimal: null }
  ]);
  assert.deepEqual(review.decision_candidates, ["high"]);
});
test("F428: evidence and severity first, monetary order only within currency",()=>{
const baseBrief={kind:"opportunity",title:"Compare",evidence_status:"confirmed",severity:"warning",execution_cost_minor:0,next_action:"Review",source_ref:"supplied"};
const mixed=run("revenue_owner_priority_brief",{as_of,max_items:4,items:[{...baseBrief,item_id:"rub",currency:"RUB",expected_benefit_minor:1},{...baseBrief,item_id:"usd-low",currency:"USD",expected_benefit_minor:10},{...baseBrief,item_id:"usd-high",currency:"USD",expected_benefit_minor:100},{...baseBrief,item_id:"eur-critical",currency:"EUR",severity:"critical",expected_benefit_minor:1}]});
assert.deepEqual(mixed.items.map(x=>x.item_id),["eur-critical","rub","usd-high","usd-low"]);assert.equal(mixed.cross_currency_value_comparison,false);
});
console.log("REV1 positive fixtures: 6 passed");

