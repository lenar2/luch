import test from 'node:test';
import assert from 'node:assert/strict';
import {executeMarketingMKT1 as mkt} from '../app/core_marketing_intelligence_mkt1.mjs';
import {executeREV2 as rev} from '../app/core_revenue_policy_rev2.mjs';

const as_of='2026-12-07T07:00:00Z';
const observed_at='2026-12-06T00:00:00Z';
const sha='a'.repeat(64);
const campaign={campaign_id:'c1',name:'Campaign',currency:'USD',window:{start_at:'2026-12-01T00:00:00Z',end_at:observed_at},attribution:'direct',spend_minor:100,impressions:999999999999,clicks:999899999999,conversions:1,attributed_revenue_minor:100,data_completeness:'complete',source_ref:'export'};
const thresholds={min_ctr_bps:9999,max_cpa_minor:100,min_roas_milli:1000};
test('F243: exact comparison does not round a below-threshold CTR up to equality',()=>{
  const r=mkt('marketing_campaign_effectiveness_review',{as_of,campaigns:[campaign],thresholds});
  assert.equal(r.ok,true); assert.equal(r.result.rows[0].evaluations[0].status,'below');
  assert.equal(r.result.rows[0].ratios.ctr_bps.numerator,'9998999999990000');
  assert.equal(r.result.rows[0].evaluations[1].status,'meets'); assert.equal(r.result.rows[0].evaluations[2].status,'meets');
});
const page={page_id:'p1',url:'https://example.com/',snapshot_at:observed_at,http_status:200,indexable:true,robots_allowed:true,title:'Home',description:'Page',canonical_url:'https://example.com/',hreflang:[],internal_in_links:1,internal_out_links:2,source_ref:'snapshot'};
test('F254: malformed canonical and page URLs yield structured input errors',()=>{
  for(const p of [{...page,canonical_url:'https://['},{...page,url:'https://[',canonical_url:null}]){
    const r=mkt('marketing_seo_page_audit',{as_of,pages:[p]}); assert.equal(r.ok,false); assert.equal(r.error,'invalid_https_url');
  }
});
test('F254: valid page and canonical with same normalized URL preserve comparison',()=>{
  const r=mkt('marketing_seo_page_audit',{as_of,pages:[{...page,canonical_url:'https://EXAMPLE.com'}]});
  assert.equal(r.ok,true); assert.equal(r.result.pages[0].issues.some(i=>i.code==='canonical_differs'),false);
});
const content={content_id:'c',revision:'r',sha256:sha,authored_at:observed_at,title:'Content'};
test("F254: differently cased versions of one locale cannot map to different alternates", () => {
  const first = { locale: "en-US", url: "https://example.com/us" };
  const second = { locale: "EN-us", url: "https://example.com/gb" };
  const audit = hreflang => mkt("marketing_seo_page_audit", { as_of, pages: [{ ...page, hreflang }] });
  assert.equal(audit([first, { ...second, locale: "en-GB" }]).ok, true);
  assert.equal(audit([first, second]).ok, false);
});
test('F254: repeated monthly observations contribute only their current exact query value',()=>{
  const row={keyword_id:'old',query:'ai assistant',topic_id:'assistant',country:'US',language:'en-US',observed_at,monthly_volume:700,competition:'medium',current_rank:null,landing_page_url:null,source_ref:'prior-export'};
  const current={...row,keyword_id:'current',observed_at:as_of,monthly_volume:900,current_rank:4,source_ref:'latest-export'};
  const conflicting={...current,keyword_id:'conflict-a',query:'ai tools',monthly_volume:1000};
  const r=mkt('marketing_keyword_evidence_review',{as_of,keywords:[current,row,{...current,keyword_id:'copy'},conflicting,{...conflicting,keyword_id:'conflict-b',monthly_volume:2000},{...current,keyword_id:'gb',country:'GB',monthly_volume:100}]});
  assert.equal(r.ok,true);const us=r.result.topics.find(x=>x.country==='US');
  assert.equal(us.monthly_volume,900);assert.equal(us.keyword_count,1);assert.equal(us.ranked_count,1);assert.deepEqual(us.keyword_ids,['copy']);
  assert.deepEqual(r.result.keyword_conflicts[0].keyword_ids,['conflict-a','conflict-b']);
  assert.deepEqual(r.result.superseded_keyword_ids,['current','old']);
  assert.equal(r.result.topics.find(x=>x.country==='GB').monthly_volume,100);
});
const capability={capability_ref:'cap',channel:'web',account_ref:'acct',observed_at,publish_available:true,valid_until:null,source_ref:'capability'};
const consent={consent_ref:'con',channel:'web',account_ref:'acct',observed_at,publish_allowed:true,valid_until:null,source_ref:'consent'};
const target={target_id:'t',content_id:'c',channel:'web',account_ref:'acct',planned_at:'2026-12-05T00:00:00Z',capability_ref:'cap',consent_ref:'con'};
test('F255: elapsed publication date cannot be a ready current plan',()=>{
  const r=mkt('marketing_multichannel_publication_manifest',{as_of,content:[content],capabilities:[capability],consents:[consent],targets:[target]});
  assert.equal(r.ok,true); assert.equal(r.result.targets[0].status,'not_configured'); assert.ok(r.result.targets[0].reasons.includes('planned_at_passed'));
});
const expected={target_id:'t',content_revision:'r',content_sha256:sha,channel:'web',account_ref:'acct'};
const receipt={...expected,provider_receipt_id:'p1',status:'published',observed_at,source_ref:'first'};
const review=receipts=>mkt('marketing_multichannel_receipt_review',{as_of,expected:[expected],receipts});
test('F255: same receipt published then accepted is conflicting, not a new successful state',()=>{
  const r=review([receipt,{...receipt,status:'accepted',observed_at:'2026-12-06T01:00:00Z',source_ref:'second'}]);
  assert.equal(r.ok,true);assert.equal(r.result.targets[0].state,'receipt_status_conflict');assert.equal(r.result.retry_performed,false);
});
test('F255: simultaneous contradictory observations are independent of input order',()=>{
  const other={...receipt,provider_receipt_id:'p2',status:'failed',source_ref:'different'};
  for(const rs of [[receipt,other],[other,receipt]])assert.equal(review(rs).result.targets[0].state,'receipt_status_conflict');
});
test("F255: a publication claim needs a concrete receipt identity", () => {
  const unbound = review([{ ...receipt, provider_receipt_id: null }]);
  assert.equal(unbound.ok, true);
  assert.equal(unbound.result.targets[0].state, "receipt_identity_not_supplied");
  assert.equal(unbound.result.retry_performed, false);
  assert.equal(review([{ ...receipt, provider_receipt_id: null, status: "accepted" }]).result.targets[0].state, "accepted");
});
test("F255: mirrored observations collapse and same-receipt contradictions stay visible", () => {
  const copy = { ...receipt, source_ref: "mirror" };
  const conflict = { ...copy, status: "failed" };
  for (const order of [[receipt, copy], [copy, receipt]]) {
    const r = review(order);
    assert.equal(r.ok, true);
    assert.equal(r.result.targets[0].state, "published");
    assert.equal(r.result.targets[0].source_ref, "mirror");
  }
  for (const order of [[receipt, conflict], [conflict, receipt]]) {
    const r = review(order);
    assert.equal(r.ok, true);
    assert.equal(r.result.targets[0].state, "receipt_status_conflict");
  }
});
test('F255: ordinary accepted then published receipt remains published',()=>{
  const r=review([{...receipt,status:'accepted'},{...receipt,observed_at:'2026-12-06T01:00:00Z',source_ref:'final'}]);
  assert.equal(r.result.targets[0].state,'published');
});
test('F424: negative margin cannot round to a qualifying zero margin',()=>{
  const base={offer_id:'loss',title:'Service',currency:'USD',price_minor:999999999999,cost_minor:1000000000000,available:true,need_ids:['n'],obligations:['deliver'],source_ref:'catalog'};
  const r=rev('revenue_next_offer_draft',{currency:'USD',need_ids:['n'],min_margin_bps:0,offers:[base,{...base,offer_id:'break-even',cost_minor:base.price_minor}]});
  assert.equal(r.ok,true);assert.deepEqual(r.result.candidates.map(x=>x.offer_id),['break-even']);assert.deepEqual(r.result.excluded,['loss']);
});
