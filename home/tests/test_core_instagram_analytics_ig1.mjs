import assert from "node:assert/strict";
import test from "node:test";
import {createHash} from "node:crypto";
import {executeInstagramIG1,IG1_DESCRIPTORS,IG1_NAMES,IG1_REQUIREMENTS,IG1_SKILL} from "../app/core_instagram_analytics_ig1.mjs";

const as_of="2026-12-07T08:00:00Z";
const window={start_at:"2026-12-02T00:00:00Z",end_at:"2026-12-06T00:00:00Z"};
const prior={start_at:"2026-11-28T00:00:00Z",end_at:"2026-12-02T00:00:00Z"};
function run(name,args){
  const r=executeInstagramIG1(name,{as_of,...args});
  assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_action,"none");
  assert.equal(r.provider_status,"not_configured");return r.result;
}
test("F288: exact tagged publication link, confirmed event and editable bytes",()=>{
  const base={link_id:"l1",account_ref:"brand",content_id:"p1",campaign:"launch",content_key:"reel1",landing_url:"https://example.com/offer?lang=en#details",source_ref:"approved-landing"};
  const event={event_id:"e1",account_ref:"brand",link_id:"l1",campaign:"launch",content_key:"reel1",kind:"confirmed_payment",evidence:"confirmed",observed_at:"2026-12-06T00:00:00Z",source_ref:"supplied-order-link"};
  const r=run("instagram_publication_link_manifest",{account_ref:"brand",links:[base],events:[event,{...event,event_id:"e2",evidence:"estimated"},{...event,event_id:"e3",campaign:"other"}]});
  const u=new URL(r.links[0].tagged_url);
  assert.equal(u.searchParams.get("lang"),"en");assert.equal(u.searchParams.get("utm_campaign"),"launch");
  assert.equal(u.hash,"#details");assert.equal(r.events[2].status,"tag_mismatch");
  assert.equal(r.counts[0].confirmed_supplied_event_counts.confirmed_payment,1);
  assert.equal(r.artifact.sha256,createHash("sha256").update(r.artifact.text).digest("hex"));
  const bad=run("instagram_publication_link_manifest",{account_ref:"brand",links:[{...base,landing_url:"https://example.com/?utm_campaign=another"}],events:[]});
  assert.equal(bad.links[0].tagged_url,null);assert.deepEqual(bad.links[0].conflicts,["utm_campaign"]);
});
test("F291: ranks only identical windows and measurement definitions",()=>{
  const record={account_ref:"brand",visibility:"public_aggregate",basis_id:"public-counters",format:"reel",window,followers_start:100,followers_end:110,publications:2,views:300,interactions:60,source_ref:"public-export"};
  const r=run("instagram_public_account_comparison",{observations:[record,{...record,account_ref:"peer",publications:3,views:600,interactions:null},{...record,account_ref:"other",basis_id:"different",views:10000}]});
  assert.equal(r.groups.length,2);
  assert.deepEqual(r.groups[0].views_per_publication_rank,["peer","brand"]);
  assert.deepEqual(r.groups[0].interactions_per_publication_rank,["brand"]);
  assert.equal(r.groups[0].observations[0].followers_growth.decimal,"0.100000");
});
test("F292: normalized hashtag evidence with missing counts not set to zero",()=>{
  const h={observation_id:"h1",tag:"#Travel",topic_id:"holiday",basis_id:"public-tags",window,posts:100,interactions:400,visibility:"public_aggregate",source_ref:"supplied-tag"};
  const r=run("instagram_hashtag_topic_review",{observations:[h,{...h,observation_id:"h2",tag:"#отдых",posts:null,interactions:null}]});
  assert.equal(r.topics[0].tags[0].normalized_tag,"travel");assert.equal(r.topics[0].tags[0].interactions_per_post.decimal,"4.000000");
  assert.equal(r.topics[0].tags[1].interactions_per_post,null);assert.equal(r.unique_market_size_from_overlapping_tags,false);
});
test("F293: exact trend change and period comparability",()=>{
  const q={topic_id:"travel",format:"reel",basis_id:"views",metric:"views",baseline_window:prior,current_window:window,baseline_count:100,current_count:150,baseline_source_ref:"baseline",current_source_ref:"current"};
  const r=run("instagram_trend_evidence_review",{observations:[q,{...q,topic_id:"missing",current_count:null},{...q,topic_id:"overlap",baseline_window:window}]});
  assert.deepEqual(r.groups[0].rising_topics,["travel"]);assert.equal(r.groups[0].observations[0].relative_change.decimal,"0.500000");
  assert.equal(r.groups[0].observations[1].direction,"unknown");assert.equal(r.groups[1].observations[0].reason,"overlapping_or_reversed_periods");
});
test("F294: actual aggregate coverage and observed follower growth",()=>{
  const r=run("instagram_audience_aggregate_review",{account_ref:"brand",window,followers_start:1000,followers_end:1100,audience_total:100,coverage:"partial",countries:[{country_code:"US",count:40,source_ref:"aggregate"},{country_code:"DE",count:30,source_ref:"aggregate"}],source_ref:"authorized-export"});
  assert.equal(r.reported_country_count,70);assert.equal(r.unallocated_count,30);
  assert.equal(r.coverage_verified,false);assert.equal(r.countries[0].share_of_observed_total.decimal,"0.400000");
});
test("F295: nested conversion cohort and independent aggregate distinction",()=>{
  const f={account_ref:"brand",basis_id:"cohort",window,cohort:"same_cohort_verified",reach_unique:1000,engaged_unique:200,engaged_then_followed_unique:30,engaged_then_messaged_unique:null,source_ref:"linked-cohort"};
  const r=run("instagram_engagement_funnel_review",{observations:[f,{...f,basis_id:"aggregate",cohort:"independent_aggregates"}]});
  assert.equal(r.observations[0].conversion_rates.reach_to_engagement.decimal,"0.200000");
  assert.equal(r.observations[0].conversion_rates.engagement_to_follow.decimal,"0.150000");
  assert.equal(r.observations[0].conversion_rates.engagement_to_message,null);
  assert.equal(r.observations[1].conversion_rates,null);
  assert.equal(executeInstagramIG1("instagram_engagement_funnel_review",{as_of,observations:[{...f,engaged_unique:2000}]}).error,"inconsistent_cohort");
});
test("F296: measured Reel retention, missing sample and watch ratio",()=>{
  const r=run("instagram_reel_retention_review",{reels:[{
    account_ref:"brand",media_id:"r1",window,duration_ms:30000,views:200,average_watch_ms:18000,
    cohort:"same_cohort_verified",initial_viewers:100,source_ref:"reel-export",checkpoints:[
      {offset_ms:0,retained_viewers:100,source_ref:"p0"},{offset_ms:10000,retained_viewers:null,source_ref:"missing"},{offset_ms:20000,retained_viewers:60,source_ref:"p20"},{offset_ms:30000,retained_viewers:50,source_ref:"p30"}]
  }]});
  assert.equal(r.reels[0].average_watch_to_duration.decimal,"0.600000");
  assert.equal(r.reels[0].largest_observed_drop.lost,40);
  assert.equal(r.reels[0].largest_observed_drop.spans_missing_samples,true);
  assert.equal(r.reels[0].points[1].retention_from_start,null);
});
test("F297: Story order, largest drop and unrelated totals",()=>{
  const stories=[{position:1,media_id:"s1",viewers_unique:100,exits:5,source_ref:"s1"},{position:2,media_id:"s2",viewers_unique:90,exits:4,source_ref:"s2"},{position:3,media_id:"s3",viewers_unique:60,exits:null,source_ref:"s3"}];
  const base={account_ref:"brand",series_id:"series",window,stories};
  const r=run("instagram_story_sequence_review",{...base,cohort:"same_cohort_verified"});
  assert.equal(r.largest_observed_drop.from,2);assert.equal(r.largest_observed_drop.lost,30);
  assert.equal(r.points[2].retention_from_start.decimal,"0.600000");
  const independent=run("instagram_story_sequence_review",{...base,cohort:"independent_aggregates"});
  assert.equal(independent.largest_observed_drop,null);assert.equal(independent.independent_changes[0].difference,-10);
});
test("F296: verified initial cohort counts the drop before first measured positive offset",()=>{
  const base={account_ref:"brand",media_id:"r2",window,duration_ms:30000,views:200,average_watch_ms:18000,
    cohort:"same_cohort_verified",initial_viewers:100,source_ref:"reel-export",checkpoints:[
      {offset_ms:1000,retained_viewers:30,source_ref:"p1"},{offset_ms:2000,retained_viewers:20,source_ref:"p2"}]};
  const r=run("instagram_reel_retention_review",{reels:[base]}).reels[0];
  assert.equal(r.points.length,2);assert.equal(r.largest_observed_drop.from,0);assert.equal(r.largest_observed_drop.to,1000);
  assert.equal(r.largest_observed_drop.lost,70);assert.equal(r.largest_observed_drop.loss_rate.decimal,"0.700000");
  const independent=run("instagram_reel_retention_review",{reels:[{...base,cohort:"independent_aggregates"}]}).reels[0];
  assert.equal(independent.largest_observed_drop,null);assert.equal(independent.drops.length,0);
});
test("F296: missing zero checkpoint is preserved, separate supplied origin still used",()=>{
  const base={account_ref:"brand",media_id:"r3",window,duration_ms:10000,views:100,average_watch_ms:null,
    cohort:"same_cohort_verified",initial_viewers:100,source_ref:"origin-evidence",checkpoints:[
      {offset_ms:0,retained_viewers:null,source_ref:"unknown-sample"},{offset_ms:1000,retained_viewers:60,source_ref:"p1"}]};
  const r=run("instagram_reel_retention_review",{reels:[base]}).reels[0];
  assert.equal(r.points[0].viewers,null);assert.equal(r.missing_checkpoint_count,1);assert.equal(r.largest_observed_drop.lost,40);
  const explicit=run("instagram_reel_retention_review",{reels:[{...base,checkpoints:[{...base.checkpoints[0],retained_viewers:100},base.checkpoints[1]]}]}).reels[0];
  assert.equal(explicit.drops.length,1);assert.equal(explicit.largest_observed_drop.lost,40);
});
test("Eight exact source descriptors and canonical F-IDs",()=>{
  assert.equal(IG1_DESCRIPTORS.length,8);assert.equal(new Set(IG1_NAMES).size,8);
  assert.deepEqual(IG1_NAMES,IG1_SKILL.tools);
  assert.deepEqual(Object.values(IG1_REQUIREMENTS).flat(),["F288","F291","F292","F293","F294","F295","F296","F297"]);
});
