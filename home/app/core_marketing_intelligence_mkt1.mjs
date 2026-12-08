/**
 * LUCH MKT1 / F243, F254, F255.
 * Deterministic analysis of caller-supplied evidence. No network, provider,
 * budget, website, schedule or publication mutation occurs in this module.
 */
import {
  str,pattern,id,stamp,sha,en,integer,bool,nullable,list,shape,READ_ONLY,
  owned,unique,instant,observed,artifact,suppliedHttps,executeSupplied,registerSupplied,fail,cmp
} from "./core_getcourse_supplied_data.mjs";

const MAX_COUNT=1_000_000_000_000;
const money=integer(0,MAX_COUNT);
const count=integer(0,MAX_COUNT);
const currency=pattern(3,"^[A-Z]{3}$");
const httpsUrl=pattern(2048,"^https://[^\\s]+$");
const locale=pattern(35,"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$");
const sourceRef=str(512);
const windowSchema=shape({start_at:stamp,end_at:stamp});

const campaign=shape({
  campaign_id:id,name:str(240),currency,window:windowSchema,
  attribution:en("direct","last_click","first_click","linear","provider_reported","unknown"),
  spend_minor:money,impressions:count,clicks:count,conversions:count,attributed_revenue_minor:money,
  data_completeness:en("complete","partial","unknown"),source_ref:sourceRef
});
export const MARKETING_CAMPAIGN_THRESHOLDS=shape({
  min_ctr_bps:integer(0,10000),max_cpa_minor:money,min_roas_milli:integer(0,1_000_000),cpa_currency:nullable(currency)
},["min_ctr_bps","max_cpa_minor","min_roas_milli"]);

const page=shape({
  page_id:id,url:httpsUrl,snapshot_at:stamp,http_status:integer(100,599),
  indexable:bool,robots_allowed:bool,title:nullable(str(300)),description:nullable(str(1000)),
  canonical_url:nullable(httpsUrl),hreflang:list(shape({locale,url:httpsUrl}),100),
  internal_in_links:count,internal_out_links:count,source_ref:sourceRef
});
const keyword=shape({
  keyword_id:id,query:str(300),topic_id:id,country:pattern(2,"^[A-Z]{2}$"),language:locale,
  observed_at:stamp,monthly_volume:count,competition:en("low","medium","high","unknown"),
  current_rank:nullable(integer(1,1000)),landing_page_url:nullable(httpsUrl),source_ref:sourceRef
});

const contentItem=shape({content_id:id,revision:id,sha256:sha,authored_at:stamp,title:str(300)});
const capability=shape({
  capability_ref:id,channel:id,account_ref:id,observed_at:stamp,publish_available:bool,
  valid_until:nullable(stamp),source_ref:sourceRef
});
const consent=shape({
  consent_ref:id,channel:id,account_ref:id,observed_at:stamp,publish_allowed:bool,
  valid_until:nullable(stamp),source_ref:sourceRef
});
const target=shape({
  target_id:id,content_id:id,channel:id,account_ref:id,planned_at:stamp,
  capability_ref:id,consent_ref:id
});
const expectedPublication=shape({
  target_id:id,content_revision:id,content_sha256:sha,channel:id,account_ref:id
});
const receipt=shape({
  target_id:id,content_revision:id,content_sha256:sha,channel:id,account_ref:id,
  provider_receipt_id:nullable(id),status:en("accepted","published","failed"),observed_at:stamp,
  source_ref:sourceRef
});

const definition=(name,title,description,requirements,inputSchema)=>({
  name,title,description,inputSchema,annotations:READ_ONLY,requirements
});

const DEFINITIONS=[
  definition("marketing_campaign_effectiveness_review","Review campaign effectiveness",
    "Calculate exact evidence-backed campaign ratios and threshold recommendations. Supply cpa_currency for a monetary comparison across mixed campaign currencies, or null to leave the CPA threshold unevaluated. Never changes budget or a campaign.",
    ["F243"],shape({as_of:stamp,campaigns:list(campaign,200,1),thresholds:MARKETING_CAMPAIGN_THRESHOLDS})),
  definition("marketing_seo_page_audit","Audit supplied SEO page evidence",
    "Review supplied page snapshots for indexability, status, title, description, canonical, hreflang and internal-link evidence. No crawl or website mutation.",
    ["F254"],shape({as_of:stamp,pages:list(page,500,1)})),
  definition("marketing_keyword_evidence_review","Review supplied keyword evidence",
    "Aggregate supplied dated keyword observations by explicit topic, country and language; keep unknown rank and landing coverage explicit.",
    ["F254"],shape({as_of:stamp,keywords:list(keyword,1000,1)})),
  definition("marketing_multichannel_publication_manifest","Prepare a cross-channel publication manifest",
    "Map already-authored immutable content to supplied channel capability and consent witnesses. Produces an editable manifest only; never schedules or publishes.",
    ["F255"],shape({as_of:stamp,content:list(contentItem,100,1),capabilities:list(capability,200),consents:list(consent,200),targets:list(target,500,1)})),
  definition("marketing_multichannel_receipt_review","Reconcile publication receipts",
    "Compare supplied provider receipts with an expected immutable publication manifest. Does not query a provider or retry publication.",
    ["F255"],shape({as_of:stamp,expected:list(expectedPublication,500,1),receipts:list(receipt,1000)}))
];

export const MARKETING_MKT1_DESCRIPTORS=DEFINITIONS.map(({requirements,...descriptor})=>descriptor);
export const MARKETING_MKT1_REQUIREMENTS=Object.fromEntries(DEFINITIONS.map(d=>[d.name,d.requirements]));
export const MARKETING_MKT1_NAMES=MARKETING_MKT1_DESCRIPTORS.map(d=>d.name);
export const MARKETING_MKT1_SKILL={
  id:"luch-marketing-intelligence",tools:MARKETING_MKT1_NAMES,
  requirements:["F243","F254","F255"]
};
// Only phrases missing from the existing profile; broad campaign/SEO triggers already exist.
export const MARKETING_MKT1_INTENT_HINTS=["keyword research","multichannel publishing","публикация в нескольких каналах"];

function decimalRatio(numerator,denominator,places=4){
  if(denominator===0)return null;
  const scale=10n**BigInt(places);
  const q=(BigInt(numerator)*scale+BigInt(denominator)/2n)/BigInt(denominator);
  const raw=q.toString().padStart(places+1,"0");
  return raw.slice(0,-places)+"."+raw.slice(-places);
}
function ratio(numerator,denominator,places=4){
  return {numerator:String(numerator),denominator:String(denominator),decimal:decimalRatio(numerator,denominator,places)};
}
function validWindow(value,field){
  const start=instant(value.start_at,field+".start_at"),end=instant(value.end_at,field+".end_at");
  if(start>=end)fail("invalid_window",field);
  return {start,end};
}
function nonFuture(value,asOf,field){return observed(value,asOf,field);}

function campaignReview(args){
  const asOf=instant(args.as_of,"as_of");
  unique(args.campaigns,x=>x.campaign_id,"campaigns");
  const currencies=new Set(args.campaigns.map(c=>c.currency));
  const cpaCurrency=args.thresholds.cpa_currency===undefined
    ?currencies.size===1?args.campaigns[0].currency:null
    :args.thresholds.cpa_currency;
  const rows=args.campaigns.map((c,i)=>{
    const w=validWindow(c.window,`campaigns[${i}].window`);
    if(w.end>asOf)fail("future_evidence",`campaigns[${i}].window.end_at`);
    if(c.clicks>c.impressions)fail("impossible_metric",`campaigns[${i}].clicks`);
    if(c.conversions>c.clicks)fail("impossible_metric",`campaigns[${i}].conversions`);
    const ctrNumerator=BigInt(c.clicks)*10000n,roasNumerator=BigInt(c.attributed_revenue_minor)*1000n;
    const ctr=ratio(ctrNumerator,c.impressions),cpa=ratio(c.spend_minor,c.conversions,2);
    const roas=ratio(roasNumerator,c.spend_minor,3);
    const evaluations=[];
    evaluations.push({metric:"ctr_bps",status:c.impressions===0?"unknown":ctrNumerator>=BigInt(args.thresholds.min_ctr_bps)*BigInt(c.impressions)?"meets":"below",threshold:String(args.thresholds.min_ctr_bps)});
    const cpaReason=cpaCurrency===null?"cpa_currency_not_supplied":c.currency!==cpaCurrency?"cpa_currency_mismatch":
      c.conversions===0?"no_conversions":null;
    evaluations.push({metric:"cpa_minor",
      status:cpaReason!==null?"unknown":BigInt(c.spend_minor)<=BigInt(args.thresholds.max_cpa_minor)*BigInt(c.conversions)?"meets":"above",
      threshold:String(args.thresholds.max_cpa_minor),threshold_currency:cpaCurrency,reason:cpaReason});
    evaluations.push({metric:"roas_milli",status:c.spend_minor===0?"unknown":roasNumerator>=BigInt(args.thresholds.min_roas_milli)*BigInt(c.spend_minor)?"meets":"below",threshold:String(args.thresholds.min_roas_milli)});
    const actions=evaluations.filter(x=>x.status==="below"||x.status==="above").map(x=>({kind:"recommendation",metric:x.metric,text:`Review ${x.metric} against supplied threshold before any budget decision.`}));
    return {campaign_id:c.campaign_id,name:c.name,currency:c.currency,window:c.window,attribution:c.attribution,
      observations:{spend_minor:c.spend_minor,impressions:c.impressions,clicks:c.clicks,conversions:c.conversions,attributed_revenue_minor:c.attributed_revenue_minor},
      ratios:{ctr_bps:ctr,cpa_minor:cpa,roas_milli:roas},data_completeness:c.data_completeness,evaluations,recommendations:actions,source_ref:c.source_ref};
  });
  const caveats=[];
  if(rows.some(x=>x.data_completeness!=="complete"))caveats.push("partial_or_unknown_data");
  if(rows.some(x=>x.attribution==="unknown"))caveats.push("unknown_attribution");
  return {as_of:args.as_of,rows,caveats,automatic_budget_change:false};
}

function seoPageAudit(args){
  const asOf=instant(args.as_of,"as_of");
  unique(args.pages,x=>x.page_id,"pages");
  const titleGroups=new Map();
  for(const p of args.pages)if(p.title){const k=p.title.normalize("NFKC").trim().toLowerCase();titleGroups.set(k,[...(titleGroups.get(k)||[]),p.page_id]);}
  const duplicateTitles=new Set([...titleGroups.values()].filter(x=>x.length>1).flat());
  const rows=args.pages.map((p,i)=>{
    nonFuture(p.snapshot_at,asOf,`pages[${i}].snapshot_at`);
    unique(p.hreflang,x=>x.locale.toLowerCase(),`pages[${i}].hreflang`);
    const pageUrl=suppliedHttps(p.url,`pages[${i}].url`);
    const canonicalUrl=suppliedHttps(p.canonical_url,`pages[${i}].canonical_url`);
    p.hreflang.forEach((h,j)=>suppliedHttps(h.url,`pages[${i}].hreflang[${j}].url`));
    const issues=[];
    if(p.http_status<200||p.http_status>=300)issues.push({code:"non_success_status",severity:"error"});
    if(!p.indexable||!p.robots_allowed)issues.push({code:"not_indexable",severity:"error"});
    if(!p.title)issues.push({code:"missing_title",severity:"error"});
    else if([...p.title].length>65)issues.push({code:"long_title",severity:"warning"});
    if(duplicateTitles.has(p.page_id))issues.push({code:"duplicate_title",severity:"warning"});
    if(!p.description)issues.push({code:"missing_description",severity:"warning"});
    if(!p.canonical_url)issues.push({code:"missing_canonical",severity:"warning"});
    else if(canonicalUrl!==pageUrl)issues.push({code:"canonical_differs",severity:"info"});
    if(p.internal_in_links===0)issues.push({code:"orphan_page_evidence",severity:"warning"});
    return {page_id:p.page_id,url:p.url,snapshot_at:p.snapshot_at,issues,source_ref:p.source_ref};
  });
  const counts=rows.flatMap(x=>x.issues).reduce((a,x)=>(a[x.severity]=(a[x.severity]||0)+1,a),{error:0,warning:0,info:0});
  return {as_of:args.as_of,pages:rows,issue_counts:counts,authorized_fix_applied:false};
}

function keywordReview(args){
  const asOf=instant(args.as_of,"as_of");
  unique(args.keywords,x=>x.keyword_id,"keywords");
  const groups=new Map(),observations=new Map();
  args.keywords.forEach((k,i)=>{
    nonFuture(k.observed_at,asOf,`keywords[${i}].observed_at`);
    const landing=suppliedHttps(k.landing_page_url,`keywords[${i}].landing_page_url`);
    const scope=[k.topic_id,k.country,k.language];
    const key=JSON.stringify([...scope,k.query]);
    if(!observations.has(key))observations.set(key,[]);
    observations.get(key).push({...k,landing});
  });
  const conflicts=[],superseded=[];
  for(const rows of observations.values()){
    rows.sort((a,b)=>b.observed_at.localeCompare(a.observed_at)||a.keyword_id.localeCompare(b.keyword_id));
    const k=rows[0],latest=rows.filter(row=>row.observed_at===k.observed_at);
    const key=JSON.stringify([k.topic_id,k.country,k.language]);
    const g=groups.get(key)||{topic_id:k.topic_id,country:k.country,language:k.language,keyword_count:0,monthly_volume:0,ranked_count:0,landing_coverage_count:0,keyword_ids:[],monthly_volume_complete:true};
    groups.set(key,g);
    const measurement=row=>JSON.stringify([row.monthly_volume,row.competition,row.current_rank,row.landing]);
    if(latest.some(row=>measurement(row)!==measurement(k))){
      conflicts.push({topic_id:k.topic_id,country:k.country,language:k.language,query:k.query,observed_at:k.observed_at,keyword_ids:latest.map(row=>row.keyword_id),source_refs:latest.map(row=>row.source_ref)});
      superseded.push(...rows.slice(latest.length).map(row=>row.keyword_id));
      g.monthly_volume_complete=false;
      continue;
    }
    superseded.push(...rows.slice(1).map(row=>row.keyword_id));
    g.keyword_count++;
    g.monthly_volume+=k.monthly_volume;
    g.ranked_count+=k.current_rank===null?0:1;
    g.landing_coverage_count+=k.landing===null?0:1;
    g.keyword_ids.push(k.keyword_id);
  }
  const topics=[...groups.values()].sort((a,b)=>a.topic_id.localeCompare(b.topic_id)||a.country.localeCompare(b.country)||a.language.localeCompare(b.language));
  return {as_of:args.as_of,topics,keyword_conflicts:conflicts,superseded_keyword_ids:superseded.sort(),recommendations:topics.filter(x=>x.landing_coverage_count<x.keyword_count).map(x=>({topic_id:x.topic_id,country:x.country,language:x.language,kind:"review_missing_landing_mapping"})),provider_lookup_performed:false};
}

function witnessValid(w,plannedAt){
  if(w.valid_until===null)return true;
  return instant(w.valid_until,"valid_until")>=plannedAt;
}
function publicationManifest(args){
  const asOf=instant(args.as_of,"as_of");
  unique(args.content,x=>x.content_id,"content");unique(args.capabilities,x=>x.capability_ref,"capabilities");
  unique(args.consents,x=>x.consent_ref,"consents");unique(args.targets,x=>x.target_id,"targets");
  const content=new Map(args.content.map((x,i)=>(nonFuture(x.authored_at,asOf,`content[${i}].authored_at`),[x.content_id,x])));
  const capabilities=new Map(args.capabilities.map((x,i)=>(nonFuture(x.observed_at,asOf,`capabilities[${i}].observed_at`),[x.capability_ref,x])));
  const consents=new Map(args.consents.map((x,i)=>(nonFuture(x.observed_at,asOf,`consents[${i}].observed_at`),[x.consent_ref,x])));
  const rows=args.targets.map((t,i)=>{
    const planned=instant(t.planned_at,`targets[${i}].planned_at`),c=content.get(t.content_id),cap=capabilities.get(t.capability_ref),con=consents.get(t.consent_ref);
    const reasons=[];
    if(planned<asOf)reasons.push("planned_at_passed");
    if(!c)reasons.push("content_not_supplied");
    if(!cap)reasons.push("capability_not_configured");
    else if(cap.channel!==t.channel||cap.account_ref!==t.account_ref)reasons.push("capability_scope_mismatch");
    else if(!cap.publish_available||!witnessValid(cap,planned))reasons.push("capability_not_available");
    if(!con)reasons.push("consent_not_supplied");
    else if(con.channel!==t.channel||con.account_ref!==t.account_ref)reasons.push("consent_scope_mismatch");
    else if(!con.publish_allowed||!witnessValid(con,planned))reasons.push("consent_not_current");
    return {...t,content_revision:c?.revision||null,content_sha256:c?.sha256||null,status:reasons.length?"not_configured":"ready_source_only",reasons};
  });
  const doc={schema:"luch.marketing.publication-manifest.v1",as_of:args.as_of,targets:rows,provider_action:"none"};
  return {...doc,artifact:artifact("luch-publication-manifest.json","application/json",doc)};
}

function receiptReview(args){
  const asOf=instant(args.as_of,"as_of");
  unique(args.expected,x=>x.target_id,"expected");
  const byTarget=new Map();
  args.receipts.forEach((r,i)=>{const at=nonFuture(r.observed_at,asOf,`receipts[${i}].observed_at`);const list=byTarget.get(r.target_id)||[];list.push({...r,_at:at});byTarget.set(r.target_id,list);});
  const rows=args.expected.map(e=>{
    const all=(byTarget.get(e.target_id)||[]).sort((a,b)=>a._at-b._at||cmp(a.source_ref,b.source_ref)),latest=all.at(-1);
    if(!latest)return {...e,state:"missing_receipt",provider_receipt_id:null,observed_at:null};
    const matches=r=>r.content_revision===e.content_revision&&r.content_sha256===e.content_sha256&&r.channel===e.channel&&r.account_ref===e.account_ref;
    const simultaneous=all.filter(r=>r._at===latest._at);
    const signature=r=>JSON.stringify([r.content_revision,r.content_sha256,r.channel,r.account_ref,r.provider_receipt_id,r.status]);
    const conflicting=simultaneous.some(r=>signature(r)!==signature(latest))||
      (matches(latest)&&latest.provider_receipt_id!==null&&latest.status!=="published"&&all.some(r=>matches(r)&&r.provider_receipt_id===latest.provider_receipt_id&&r.status==="published"&&r._at<latest._at));
    if(conflicting)return {...e,state:"receipt_status_conflict",provider_receipt_id:null,observed_at:latest.observed_at};
    const state=!matches(latest)?"receipt_scope_mismatch":
      latest.status==="published"&&latest.provider_receipt_id===null?"receipt_identity_not_supplied":latest.status;
    return {...e,state,provider_receipt_id:latest.provider_receipt_id,observed_at:latest.observed_at,source_ref:latest.source_ref};
  });
  const unexpected=[...byTarget.keys()].filter(k=>!args.expected.some(e=>e.target_id===k));
  return {as_of:args.as_of,targets:rows,unexpected_target_ids:unexpected,retry_performed:false};
}

const HANDLERS={
  marketing_campaign_effectiveness_review:campaignReview,
  marketing_seo_page_audit:seoPageAudit,
  marketing_keyword_evidence_review:keywordReview,
  marketing_multichannel_publication_manifest:publicationManifest,
  marketing_multichannel_receipt_review:receiptReview
};

export const executeMarketingMKT1=(name,args)=>executeSupplied(MARKETING_MKT1_DESCRIPTORS,HANDLERS,name,args);
export const registerMarketingMKT1Port=(s,deps)=>registerSupplied(MARKETING_MKT1_DESCRIPTORS,executeMarketingMKT1,s,deps);

