import test from "node:test";
import assert from "node:assert/strict";
import {executeInstagramIG4,IG4_NAMES,IG4_REQUIREMENTS} from "../app/core_instagram_ig4.mjs";
const as_of="2026-12-07T08:00:00Z",account_ref="brand",at="2026-12-06T04:00:00Z";
function run(name,args){const r=executeInstagramIG4(name,{as_of,account_ref,...args});assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_action,"none");assert.equal(r.provider_status,"not_configured");return r.result;}
test("F256: exact next owned Reel only with complete period coverage",()=>{
  const event={account_ref,event_ref:"e",media_ref:"r1",event_kind:"comment",occurred_at:at,source_ref:"incoming"};
  const snapshot={account_ref,observed_at:as_of,coverage_start_at:"2026-12-01T00:00:00Z",coverage:"complete",source_ref:"owned-media",
    media:[{media_ref:"r1",format:"reel",published_at:"2026-12-06T00:00:00Z",ownership:"confirmed_owned",source_ref:"m1"},{media_ref:"r2",format:"reel",published_at:"2026-12-06T02:00:00Z",ownership:"confirmed_owned",source_ref:"m2"}]};
  const rules=[{rule_id:"next",target_mode:"next_owned_media",target_media_ref:null,armed_at:"2026-12-05T00:00:00Z",active_from:"2026-12-05T00:00:00Z",active_until:null,formats:["reel"],event_kinds:["comment"]}];
  const r=run("instagram_owned_media_trigger_review",{event,snapshot,rules});
  assert.deepEqual(r.matched_rule_ids,["next"]);assert.equal(r.rules[0].selected_media_ref,"r1");assert.equal(r.trigger_registered,false);
  const partial=run("instagram_owned_media_trigger_review",{event,snapshot:{...snapshot,coverage:"partial"},rules});
  assert.equal(partial.rules[0].status,"unknown");
});
const incoming={account_ref,event_ref:"event",thread_ref:"thread",channel:"comment",received_at:at,text:"Цена workshop, не запись",source_ref:"supplied-comment"};
test("F257: word, partial and exact text matching with exclusions",()=>{
  const rules=[
    {rule_id:"price",priority:10,include_all:[{value:"цена",mode:"whole_phrase"}],include_any:[],exclude:[]},
    {rule_id:"partial",priority:5,include_all:[],include_any:[{value:"work",mode:"partial_text"}],exclude:[]},
    {rule_id:"blocked",priority:20,include_all:[{value:"запись",mode:"whole_phrase"}],include_any:[],exclude:[{value:"не запись",mode:"whole_phrase"}]}
  ];
  const r=run("instagram_keyword_condition_review",{incoming,rules});
  assert.deepEqual(r.matched_rule_ids,["price","partial"]);assert.equal(r.rules[0].status,"excluded");assert.equal(r.message_sent,false);
});
test("F258: supplied evidenced intent and existing scenario reference, not execution",()=>{
  const evidence=[{evidence_id:"p",intent:"price",evidence_quote:"Цена",basis:"existing_model_candidate",source_ref:"provided-analysis"}];
  const scenarios=[{intent:"price",existing_scenario_ref:"price-info",source_ref:"existing-scenario"}];
  const r=run("instagram_business_intent_review",{incoming,evidence,scenarios});
  assert.equal(r.status,"supplied_model_candidate_only");assert.equal(r.existing_scenario_candidate_ref,"price-info");
  assert.equal(r.scenario_executed,false);assert.equal(r.model_called,false);
});
const common={account_ref,event_ref:"event1",thread_ref:"thread1",occurred_at:at,source_ref:"existing-event-receipt"};
const witness={account_ref,event_ref:common.event_ref,thread_ref:common.thread_ref,authorization:"authorized",observed_at:at,valid_until:null,source_ref:"authorized-read"};
const media=(media_ref,media_kind,ownership="owned")=>({account_ref,media_ref,revision:"r1",media_kind,ownership,excerpt:"Supplied source text",observed_at:at,source_ref:"media-source"});
function ev(event,media_evidence=[],extra={}){
  return run("instagram_inbound_event_context_review",{event,read_witness:witness,media_evidence,campaign_evidence:null,content:[],offers:[],...extra});
}
test("F259: story reply and reaction reuse existing F272 context",()=>{
  const content=[{account_ref,content_id:"s1",revision:"r1",kind:"story",text:"Workshop",published_at:"2026-12-06T00:00:00Z",offer_ids:[],source_ref:"owned-content"}];
  let r=ev({...common,kind:"story_reply",media_ref:"s1",media_revision:"r1",text:"How much?"},[media("s1","story")],{content});
  assert.equal(r.requirement_id,"F259");assert.equal(r.existing_F272_context.exact_content.text,"Workshop");
  r=ev({...common,kind:"story_reaction",media_ref:"s1",media_revision:"r1",reaction_label:"heart"},[media("s1","story")],{content});
  assert.equal(r.existing_F272_context.incoming.text,"heart");assert.equal(r.message_sent,false);
});
test("F260: authorized supplied external story mention only, no retrieval or response",()=>{
  const r=ev({...common,kind:"story_mention",media_ref:"external-story",media_revision:"r1",brand_ref:"brand",mention_ref:"m1",text:null},[media("external-story","story","authorized_external")]);
  assert.equal(r.requirement_id,"F260");assert.equal(r.media_context.ownership,"authorized_external");
  assert.equal(r.existing_F272_context,null);assert.equal(r.external_media_retrieved,false);
});
test("F261: exact owned Live event within supplied live window",()=>{
  const event={...common,kind:"live_comment",media_ref:"live1",media_revision:"r1",comment_ref:"c1",text:"Question",
    live_window:{start_at:"2026-12-06T03:00:00Z",end_at:"2026-12-06T05:00:00Z",source_ref:"live-window"}};
  const r=ev(event,[media("live1","live")]);
  assert.equal(r.requirement_id,"F261");assert.equal(r.status,"supplied_exact_event_context");
  const outside=ev({...event,live_window:{...event.live_window,end_at:"2026-12-06T03:30:00Z"}},[media("live1","live")]);
  assert.equal(outside.reason,"outside_supplied_live_window");
});
test("F262: shared media exact type and supplied authorized context",()=>{
  const r=ev({...common,kind:"share_to_dm",media_ref:"shared",media_revision:"r1",shared_media_kind:"reel",text:"Like this one"},[media("shared","reel","authorized_external")]);
  assert.equal(r.requirement_id,"F262");assert.equal(r.media_context.media_ref,"shared");assert.equal(r.external_media_retrieved,false);
});
test("F264: exact click campaign and regional eligibility witness",()=>{
  const event={...common,kind:"click_to_direct",campaign_ref:"campaign",ad_ref:"ad",click_ref:"click",region_code:"DE",text:"Hello"};
  const campaign={account_ref,event_ref:common.event_ref,campaign_ref:"campaign",ad_ref:"ad",click_ref:"click",region_code:"DE",eligibility:"eligible",existing_funnel_ref:"existing-flow",observed_at:at,valid_until:null,source_ref:"provider-evidence"};
  const r=ev(event,[],{campaign_evidence:campaign});
  assert.equal(r.requirement_id,"F264");assert.equal(r.existing_funnel_candidate_ref,"existing-flow");assert.equal(r.funnel_started,false);
  const unknown=ev(event,[],{campaign_evidence:{...campaign,region_code:"FR"}});
  assert.equal(unknown.status,"campaign_evidence_mismatch");assert.equal(unknown.existing_funnel_candidate_ref,null);
});
test("eight requirement IDs, four shared bounded review operations",()=>{
  assert.equal(IG4_NAMES.length,4);assert.deepEqual(Object.values(IG4_REQUIREMENTS).flat(),["F256","F257","F258","F259","F260","F261","F262","F264"]);
});
const beforeEvent="2026-12-06T03:59:59Z";
test("F259: event read evidence cannot predate the story reply",()=>{
  const event={...common,kind:"story_reply",media_ref:"s1",media_revision:"r1",text:"How much?"};
  const r=ev(event,[media("s1","story")],{read_witness:{...witness,observed_at:beforeEvent}});
  assert.equal(r.status,"not_configured");
  assert.equal(r.reason,"read_witness_before_event");
  assert.equal(r.media_context,undefined);
  assert.equal(ev(event,[media("s1","story")]).status,"supplied_exact_event_context");
});
test("F264: an exact click eligibility receipt must be observed at or after the click",()=>{
  const event={...common,kind:"click_to_direct",campaign_ref:"campaign",ad_ref:"ad",click_ref:"click",region_code:"DE",text:"Hello"};
  const campaign={account_ref,event_ref:common.event_ref,campaign_ref:"campaign",ad_ref:"ad",click_ref:"click",region_code:"DE",eligibility:"eligible",existing_funnel_ref:"existing-flow",observed_at:beforeEvent,valid_until:null,source_ref:"provider-evidence"};
  const r=ev(event,[],{campaign_evidence:campaign});
  assert.equal(r.status,"campaign_evidence_before_event");
  assert.equal(r.region_eligibility,"unknown");
  assert.equal(r.existing_funnel_candidate_ref,null);
  assert.equal(ev(event,[],{campaign_evidence:{...campaign,observed_at:at}}).existing_funnel_candidate_ref,"existing-flow");
});
