import assert from "node:assert/strict";
import test from "node:test";
import {MARKETING_MKT1_DESCRIPTORS,MARKETING_MKT1_NAMES,MARKETING_MKT1_SKILL,executeMarketingMKT1} from "../app/core_marketing_intelligence_mkt1.mjs";

const as_of="2026-12-07T07:00:00Z";
const run=(name,args)=>{const r=executeMarketingMKT1(name,args);assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_action,"none");assert.equal(r.provider_status,"not_configured");return r.result;};

assert.equal(MARKETING_MKT1_DESCRIPTORS.length,5);
assert.deepEqual(MARKETING_MKT1_SKILL.requirements,["F243","F254","F255"]);
assert.deepEqual(MARKETING_MKT1_SKILL.tools,MARKETING_MKT1_NAMES);

const campaign=run("marketing_campaign_effectiveness_review",{as_of,campaigns:[{
  campaign_id:"c1",name:"Launch",currency:"USD",window:{start_at:"2026-12-01T00:00:00Z",end_at:"2026-12-06T00:00:00Z"},
  attribution:"direct",spend_minor:10000,impressions:10000,clicks:500,conversions:25,attributed_revenue_minor:40000,data_completeness:"complete",source_ref:"ads-export-1"
}],thresholds:{min_ctr_bps:300,max_cpa_minor:500,min_roas_milli:3000}});
assert.equal(campaign.rows[0].ratios.ctr_bps.decimal,"500.0000");
assert.equal(campaign.rows[0].recommendations.length,0);

test("F243: a CPA threshold only applies to campaigns in its currency",()=>{
  const c={campaign_id:"usd",name:"Launch",currency:"USD",window:{start_at:"2026-12-01T00:00:00Z",end_at:"2026-12-06T00:00:00Z"},
    attribution:"direct",spend_minor:10000,impressions:10000,clicks:500,conversions:10,
    attributed_revenue_minor:40000,data_completeness:"complete",source_ref:"ads-export"};
  const campaigns=[c,{...c,campaign_id:"eur",currency:"EUR"}], thresholds={min_ctr_bps:300,max_cpa_minor:500,min_roas_milli:3000};
  const report=t=>run("marketing_campaign_effectiveness_review",{as_of,campaigns,thresholds:t});
  const cpa=row=>row.evaluations.find(e=>e.metric==="cpa_minor");
  assert.deepEqual(report(thresholds).rows.map(r=>cpa(r).status),["unknown","unknown"]);
  const result=report({...thresholds,cpa_currency:"USD"});
  assert.deepEqual(result.rows.map(r=>cpa(r).status),["above","unknown"]);
  assert.equal(cpa(result.rows[1]).reason,"cpa_currency_mismatch");
  assert.equal(result.rows[1].ratios.cpa_minor.decimal,"1000.00");
  assert.equal(result.rows[1].recommendations.some(x=>x.metric==="cpa_minor"),false);
});

const seo=run("marketing_seo_page_audit",{as_of,pages:[{
  page_id:"p1",url:"https://example.com/",snapshot_at:"2026-12-06T01:00:00Z",http_status:200,indexable:true,robots_allowed:true,
  title:"Home",description:"A useful page",canonical_url:"https://example.com/",hreflang:[],internal_in_links:3,internal_out_links:2,source_ref:"browser-snapshot-1"
}]});
assert.equal(seo.issue_counts.error,0);assert.equal(seo.authorized_fix_applied,false);

const keywords=run("marketing_keyword_evidence_review",{as_of,keywords:[{
  keyword_id:"k1",query:"ai assistant",topic_id:"assistant",country:"US",language:"en-US",observed_at:"2026-12-06T00:00:00Z",monthly_volume:1200,competition:"medium",current_rank:null,landing_page_url:null,source_ref:"search-console-export"
}]});
assert.equal(keywords.topics[0].monthly_volume,1200);assert.equal(keywords.recommendations.length,1);

const content={content_id:"post1",revision:"r1",sha256:"a".repeat(64),authored_at:"2026-12-06T00:00:00Z",title:"Launch"};
const manifest=run("marketing_multichannel_publication_manifest",{as_of,content:[content],capabilities:[{
  capability_ref:"cap1",channel:"linkedin",account_ref:"acct1",observed_at:"2026-12-06T00:00:00Z",publish_available:true,valid_until:null,source_ref:"provider-capability"
}],consents:[{consent_ref:"con1",channel:"linkedin",account_ref:"acct1",observed_at:"2026-12-06T00:00:00Z",publish_allowed:true,valid_until:null,source_ref:"user-consent"}],targets:[{
  target_id:"t1",content_id:"post1",channel:"linkedin",account_ref:"acct1",planned_at:"2026-12-08T10:00:00Z",capability_ref:"cap1",consent_ref:"con1"
}]});
assert.equal(manifest.targets[0].status,"ready_source_only");assert.equal(manifest.provider_action,"none");assert.equal(manifest.artifact.sha256.length,64);

const receipts=run("marketing_multichannel_receipt_review",{as_of,expected:[{target_id:"t1",content_revision:"r1",content_sha256:"a".repeat(64),channel:"linkedin",account_ref:"acct1"}],receipts:[{
  target_id:"t1",content_revision:"r1",content_sha256:"a".repeat(64),channel:"linkedin",account_ref:"acct1",provider_receipt_id:"receipt1",status:"published",observed_at:"2026-12-07T06:00:00Z",source_ref:"provider-receipt"
}]});
assert.equal(receipts.targets[0].state,"published");assert.equal(receipts.retry_performed,false);

console.log("MKT1 positive fixtures: 5 passed");

