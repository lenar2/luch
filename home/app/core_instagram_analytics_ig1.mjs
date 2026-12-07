/**
 * LUCH IG1 / F288, F291–F297: publication link and aggregate analytics.
 * The existing provider and Core authorization owners supply actual evidence.
 * This module performs local, deterministic transformations only.
 */
import {
  str,pattern,id,stamp,en,integer,nullable,list,shape,READ_ONLY,
  unique,instant,observed,scope,canonicalText,artifact,suppliedHttps,
  executeSupplied,registerSupplied,fail,cmp
} from "./core_getcourse_supplied_data.mjs";

const COUNT=integer(0,1_000_000_000_000);
const measure=nullable(COUNT);
const sourceRef=str(512);
const url=str(2048);
const period=shape({start_at:stamp,end_at:stamp});
const slug=pattern(80,"^[A-Za-z0-9][A-Za-z0-9_-]*$");
const format=en("all","post","reel","story","carousel","other");
const visibility=en("public_aggregate","authorized_own_aggregate");
const cohort=en("same_cohort_verified","independent_aggregates");
const eventKind=en("visit","registration","order","confirmed_payment");

const link=shape({
  link_id:id,account_ref:id,content_id:id,campaign:slug,content_key:slug,
  landing_url:url,source_ref:sourceRef
});
const linkEvent=shape({
  event_id:id,account_ref:id,link_id:id,campaign:slug,content_key:slug,
  kind:eventKind,evidence:en("confirmed","estimated","unknown"),
  observed_at:stamp,source_ref:sourceRef
});
const profileMetric=shape({
  account_ref:id,visibility,basis_id:id,format,window:period,
  followers_start:measure,followers_end:measure,publications:measure,
  views:measure,interactions:measure,source_ref:sourceRef
});
const hashtag=shape({
  observation_id:id,tag:str(100),topic_id:id,basis_id:id,window:period,
  posts:measure,interactions:measure,visibility,source_ref:sourceRef
});
const trend=shape({
  topic_id:id,format,basis_id:id,metric:en("publications","views","interactions","search_volume"),
  baseline_window:period,current_window:period,
  baseline_count:measure,current_count:measure,
  baseline_source_ref:sourceRef,current_source_ref:sourceRef
});
const audienceCountry=shape({country_code:pattern(2,"^[A-Z]{2}$"),count:measure,source_ref:sourceRef});
const funnel=shape({
  account_ref:id,basis_id:id,window:period,cohort,
  reach_unique:measure,engaged_unique:measure,
  engaged_then_followed_unique:measure,engaged_then_messaged_unique:measure,
  source_ref:sourceRef
});
const checkpoint=shape({offset_ms:integer(0,86_400_000),retained_viewers:measure,source_ref:sourceRef});
const reel=shape({
  account_ref:id,media_id:id,window:period,duration_ms:integer(1,86_400_000),
  views:measure,average_watch_ms:nullable(integer(0,1_000_000_000)),
  cohort,initial_viewers:measure,checkpoints:list(checkpoint,120),source_ref:sourceRef
});
const story=shape({
  position:integer(1,100),media_id:id,viewers_unique:measure,
  exits:measure,source_ref:sourceRef
});

const def=(name,title,description,fid,inputSchema)=>({
  name,title,description,inputSchema,annotations:READ_ONLY,fid
});
const DEFS=[
  def("instagram_publication_link_manifest","Prepare publication campaign links",
    "Build an editable UTM manifest for supplied publication links and reconcile exact supplied aggregate events. No redirect, tracking service, identity inference, or publication.",
    "F288",shape({as_of:stamp,account_ref:id,links:list(link,100,1),events:list(linkEvent,1000)})),
  def("instagram_public_account_comparison","Compare supplied account metrics",
    "Compare public or authorized aggregate professional-account observations only within identical windows, formats and measurement definitions.",
    "F291",shape({as_of:stamp,observations:list(profileMetric,300,1)})),
  def("instagram_hashtag_topic_review","Review hashtag and topic evidence",
    "Rank supplied dated aggregate hashtag observations within the same measurement definition and window; no account or post discovery.",
    "F292",shape({as_of:stamp,observations:list(hashtag,500,1)})),
  def("instagram_trend_evidence_review","Review topic and format trends",
    "Calculate direction and rate of observed change over equal, nonoverlapping periods with explicit source references and unknowns.",
    "F293",shape({as_of:stamp,observations:list(trend,300,1)})),
  def("instagram_audience_aggregate_review","Review aggregate audience and growth",
    "Analyze supplied country-level aggregate audience counts, coverage and follower growth. Does not accept individual records or infer sensitive characteristics.",
    "F294",shape({
      as_of:stamp,account_ref:id,window:period,followers_start:measure,followers_end:measure,
      audience_total:measure,coverage:en("complete","partial","unknown"),
      countries:list(audienceCountry,250),source_ref:sourceRef
    })),
  def("instagram_engagement_funnel_review","Review engagement funnel evidence",
    "Calculate reach to engagement and downstream follower/message rates only from supplied verified nested cohorts; independent metrics remain separate.",
    "F295",shape({as_of:stamp,observations:list(funnel,150,1)})),
  def("instagram_reel_retention_review","Review Reel retention",
    "Analyze supplied retention checkpoints, missing samples, watch-time ratio and observed drop-offs without inventing unavailable insights.",
    "F296",shape({as_of:stamp,reels:list(reel,100,1)})),
  def("instagram_story_sequence_review","Review Story sequence drop-off",
    "Review ordered supplied Story metrics and distinguish verified cohort retention from independent Story totals.",
    "F297",shape({
      as_of:stamp,account_ref:id,series_id:id,window:period,cohort,
      stories:list(story,100,1)
    }))
];
export const IG1_DESCRIPTORS=DEFS.map(({fid,...d})=>d);
export const IG1_REQUIREMENTS=Object.fromEntries(DEFS.map(d=>[d.name,[d.fid]]));
export const IG1_NAMES=DEFS.map(d=>d.name);
export const IG1_SKILL={id:"luch-instagram-intelligence",requirements:DEFS.map(d=>d.fid),tools:IG1_NAMES};
// A74 already contains the instagram_ hint and every F-ID. No registry delta.
export const IG1_EXISTING_TOOL_HINT="instagram_";

function windowOf(w,asOf,field){
  const start=instant(w.start_at,field+".start_at"),end=observed(w.end_at,asOf,field+".end_at");
  if(start>=end)fail("invalid_window",field);
  return {start,end,length:end-start};
}
function frac(n,d){
  if(n===null||d===null||d===0)return null;
  const a=BigInt(n),b=BigInt(d),neg=a<0n;
  const whole=((neg?-a:a)*1_000_000n+b/2n)/b;
  const raw=whole.toString().padStart(7,"0");
  return {numerator:a.toString(),denominator:b.toString(),decimal:(neg&&whole!==0n?"-":"")+raw.slice(0,-6)+"."+raw.slice(-6)};
}
function growth(a,b){return a===null||b===null?null:frac(b-a,a);}
function grouping(values,key){
  const groups=new Map();
  for(const x of values){const k=key(x);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(x);}
  return [...groups.values()];
}
function fractionOrder(a,b,field,idField){
  const x=a[field],y=b[field];
  if(!x||!y)return x?-1:y?1:cmp(a[idField],b[idField]);
  const diff=BigInt(y.numerator)*BigInt(x.denominator)-BigInt(x.numerator)*BigInt(y.denominator);
  return diff>0n?1:diff<0n?-1:cmp(a[idField],b[idField]);
}
function assertNested(child,parent,field){
  if(child!==null&&parent!==null&&child>parent)fail("inconsistent_cohort",field);
}

function linkManifest(a){
  const now=instant(a.as_of,"as_of");
  unique(a.links,x=>x.link_id,"links");
  unique(a.links,x=>canonicalText([x.account_ref,x.campaign,x.content_key]),"links.campaign_content");
  unique(a.events,x=>x.event_id,"events");
  const rows=a.links.map((x,i)=>{
    const field="links["+i+"]";
    scope(x,a,["account_ref"],field);
    const landing=new URL(suppliedHttps(x.landing_url,field+".landing_url"));
    const tracked={utm_source:"instagram",utm_medium:"social",utm_campaign:x.campaign,utm_content:x.content_key};
    const conflicts=[];
    for(const [k,v] of Object.entries(tracked)){
      const existing=[...landing.searchParams.entries()].filter(([name])=>name.toLowerCase()===k);
      if(existing.length&&(existing.length!==1||existing[0][0]!==k||existing[0][1]!==v))conflicts.push(k);
    }
    if(!conflicts.length)for(const [k,v] of Object.entries(tracked))if(!landing.searchParams.has(k))landing.searchParams.set(k,v);
    return {
      link_id:x.link_id,account_ref:x.account_ref,content_id:x.content_id,
      campaign:x.campaign,content_key:x.content_key,landing_url:x.landing_url,
      tagged_url:conflicts.length?null:landing.href,conflicts,source_ref:x.source_ref
    };
  });
  const index=new Map(rows.map(x=>[x.link_id,x]));
  const events=a.events.map((e,i)=>{
    scope(e,a,["account_ref"],"events["+i+"]");
    observed(e.observed_at,now,"events["+i+"].observed_at");
    const x=index.get(e.link_id);
    return {...e,status:!x?"missing_link":x.tagged_url===null?"link_conflict":
      e.campaign!==x.campaign||e.content_key!==x.content_key?"tag_mismatch":
      e.evidence==="confirmed"?"matched_supplied_confirmed":"matched_supplied_unconfirmed"};
  });
  const counts=rows.map(x=>{
    const found=events.filter(e=>e.link_id===x.link_id&&e.status==="matched_supplied_confirmed");
    return {link_id:x.link_id,confirmed_supplied_event_counts:Object.fromEntries(["visit","registration","order","confirmed_payment"].map(k=>[k,found.filter(e=>e.kind===k).length]))};
  });
  const doc={schema:"luch.instagram.link-manifest.v1",account_ref:a.account_ref,as_of:a.as_of,links:rows,events,counts};
  return {...doc,artifact:artifact("instagram-publication-links.json","application/json",doc),live_tracking_created:false};
}

function profileCompare(a){
  const now=instant(a.as_of,"as_of");
  const key=x=>canonicalText([x.window,x.format,x.basis_id]);
  unique(a.observations,x=>canonicalText([key(x),x.account_ref]),"observations");
  const rows=a.observations.map((x,i)=>{
    windowOf(x.window,now,"observations["+i+"].window");
    return {...x,followers_growth: growth(x.followers_start,x.followers_end),
      views_per_publication:frac(x.views,x.publications),
      interactions_per_publication:frac(x.interactions,x.publications)};
  });
  return {as_of:a.as_of,groups:grouping(rows,key).map(items=>({
    window:items[0].window,format:items[0].format,basis_id:items[0].basis_id,
    observations:items,
    views_per_publication_rank:items.filter(x=>x.views_per_publication).sort((a,b)=>fractionOrder(a,b,"views_per_publication","account_ref")).map(x=>x.account_ref),
    interactions_per_publication_rank:items.filter(x=>x.interactions_per_publication).sort((a,b)=>fractionOrder(a,b,"interactions_per_publication","account_ref")).map(x=>x.account_ref)
  })),unobserved_metrics_estimated:false};
}
function hashtagReview(a){
  const now=instant(a.as_of,"as_of");
  unique(a.observations,x=>x.observation_id,"observations");
  const rows=a.observations.map((x,i)=>{
    windowOf(x.window,now,"observations["+i+"].window");
    const tag=x.tag.normalize("NFKC").trim().replace(/^#/u,"").toLowerCase();
    if(!/^[\p{L}\p{N}_]+$/u.test(tag))fail("invalid_hashtag","observations["+i+"].tag");
    return {...x,normalized_tag:tag,interactions_per_post:frac(x.interactions,x.posts)};
  });
  const key=x=>canonicalText([x.topic_id,x.basis_id,x.window]);
  unique(rows,x=>canonicalText([key(x),x.normalized_tag]),"observations.tag");
  return {as_of:a.as_of,topics:grouping(rows,key).map(items=>({
    topic_id:items[0].topic_id,basis_id:items[0].basis_id,window:items[0].window,
    tags:items.sort((a,b)=>a.posts===null?(b.posts===null?cmp(a.normalized_tag,b.normalized_tag):1):b.posts===null?-1:b.posts-a.posts||cmp(a.normalized_tag,b.normalized_tag))
  })),unique_market_size_from_overlapping_tags:false};
}
function trendReview(a){
  const now=instant(a.as_of,"as_of");
  const key=x=>canonicalText([x.metric,x.format,x.basis_id,x.baseline_window,x.current_window]);
  unique(a.observations,x=>canonicalText([key(x),x.topic_id]),"observations");
  const rows=a.observations.map((x,i)=>{
    const left=windowOf(x.baseline_window,now,"observations["+i+"].baseline_window");
    const right=windowOf(x.current_window,now,"observations["+i+"].current_window");
    const reason=left.end>right.start?"overlapping_or_reversed_periods":
      left.length!==right.length?"different_period_length":
      x.baseline_count===null||x.current_count===null?"missing_observation":null;
    const delta=reason?null:x.current_count-x.baseline_count;
    return {...x,comparable:reason===null,reason,delta,
      relative_change:reason?null:growth(x.baseline_count,x.current_count),
      direction:delta===null?"unknown":delta>0?"rising":delta<0?"falling":"stable"};
  });
  return {as_of:a.as_of,groups:grouping(rows,key).map(items=>({
    metric:items[0].metric,format:items[0].format,basis_id:items[0].basis_id,
    baseline_window:items[0].baseline_window,current_window:items[0].current_window,
    observations:items,rising_topics:items.filter(x=>x.direction==="rising").sort((a,b)=>b.delta-a.delta||cmp(a.topic_id,b.topic_id)).map(x=>x.topic_id)
  })),forecast_claimed:false};
}

function audienceReview(a){
  const now=instant(a.as_of,"as_of");
  windowOf(a.window,now,"window");
  unique(a.countries,x=>x.country_code,"countries");
  const known=a.countries.filter(x=>x.count!==null);
  const sum=known.reduce((n,x)=>n+x.count,0);
  if(a.audience_total!==null&&sum>a.audience_total)fail("aggregate_exceeds_total","countries");
  const verified=a.coverage==="complete"&&a.audience_total!==null&&known.length===a.countries.length&&sum===a.audience_total;
  return {as_of:a.as_of,account_ref:a.account_ref,window:a.window,source_ref:a.source_ref,
    followers_start:a.followers_start,followers_end:a.followers_end,
    follower_delta:a.followers_start===null||a.followers_end===null?null:a.followers_end-a.followers_start,
    follower_growth:growth(a.followers_start,a.followers_end),
    audience_total:a.audience_total,reported_coverage:a.coverage,coverage_verified:verified,
    reported_country_count:sum,unallocated_count:a.audience_total===null?null:a.audience_total-sum,
    countries:a.countries.map(x=>({...x,share_of_observed_total:frac(x.count,a.audience_total)})),
    individual_profiles_created:false};
}
function funnelReview(a){
  const now=instant(a.as_of,"as_of");
  unique(a.observations,x=>canonicalText([x.account_ref,x.basis_id,x.window]),"observations");
  const rows=a.observations.map((x,i)=>{
    const p="observations["+i+"]";windowOf(x.window,now,p+".window");
    const same=x.cohort==="same_cohort_verified";
    if(same){
      assertNested(x.engaged_unique,x.reach_unique,p+".engaged_unique");
      assertNested(x.engaged_then_followed_unique,x.engaged_unique,p+".engaged_then_followed_unique");
      assertNested(x.engaged_then_messaged_unique,x.engaged_unique,p+".engaged_then_messaged_unique");
      assertNested(x.engaged_then_followed_unique,x.reach_unique,p+".engaged_then_followed_unique");
      assertNested(x.engaged_then_messaged_unique,x.reach_unique,p+".engaged_then_messaged_unique");
    }
    return {...x,conversion_rates:same?{
      reach_to_engagement:frac(x.engaged_unique,x.reach_unique),
      engagement_to_follow:frac(x.engaged_then_followed_unique,x.engaged_unique),
      engagement_to_message:frac(x.engaged_then_messaged_unique,x.engaged_unique)
    }:null,unlinked_aggregate_counts:!same};
  });
  return {as_of:a.as_of,observations:rows,causal_attribution_claimed:false};
}

/** Drop-off calculation for a verified ordered cohort. A gap does not become an invented sample. */
function cohortDrops(points,first,enabled,position,field,origin=null){
  if(!enabled)return {points:points.map(p=>({...p,retention_from_start:null})),drops:[],largest_observed_drop:null};
  // The explicitly supplied initial Reel cohort is a measured baseline even
  // when the checkpoint array omits zero or has an unknown zero sample. It
  // does not become an invented checkpoint, and a real zero is not doubled.
  let prev=origin!==null&&first!==null&&(!points.length||position(points[0])!==origin||points[0].viewers===null)
    ?{n:first,pos:origin,index:-1}:null;const drops=[];
  const output=points.map((p,i)=>{
    const n=p.viewers;
    assertNested(n,first,field+"["+i+"].viewers");
    if(n!==null){
      if(prev){
        assertNested(n,prev.n,field+"["+i+"].viewers");
        drops.push({from:prev.pos,to:position(p),lost:prev.n-n,
          loss_rate:frac(prev.n-n,prev.n),spans_missing_samples:i-prev.index>1});
      }
      prev={n,pos:position(p),index:i};
    }
    return {...p,retention_from_start:frac(n,first)};
  });
  const largest=drops.filter(x=>x.lost>0).sort((a,b)=>b.lost-a.lost||a.from-b.from)[0]||null;
  return {points:output,drops,largest_observed_drop:largest};
}
function reelReview(a){
  const now=instant(a.as_of,"as_of");
  unique(a.reels,x=>canonicalText([x.account_ref,x.media_id,x.window]),"reels");
  return {as_of:a.as_of,reels:a.reels.map((x,i)=>{
    const p="reels["+i+"]";windowOf(x.window,now,p+".window");
    unique(x.checkpoints,c=>c.offset_ms,p+".checkpoints");
    const points=x.checkpoints.slice().sort((a,b)=>a.offset_ms-b.offset_ms).map(c=>{
      if(c.offset_ms>x.duration_ms)fail("offset_out_of_duration",p+".checkpoints");
      if(x.cohort==="same_cohort_verified"&&c.offset_ms===0&&c.retained_viewers!==null&&x.initial_viewers!==null&&c.retained_viewers!==x.initial_viewers)
        fail("initial_checkpoint_mismatch",p+".checkpoints");
      return {...c,viewers:c.retained_viewers};
    });
    const details=cohortDrops(points,x.initial_viewers,x.cohort==="same_cohort_verified",p=>p.offset_ms,p+".checkpoints",0);
    return {account_ref:x.account_ref,media_id:x.media_id,window:x.window,source_ref:x.source_ref,
      duration_ms:x.duration_ms,views:x.views,average_watch_ms:x.average_watch_ms,
      average_watch_to_duration:frac(x.average_watch_ms,x.duration_ms),cohort:x.cohort,initial_viewers:x.initial_viewers,...details,
      missing_checkpoint_count:points.filter(p=>p.viewers===null).length,missing_metrics_estimated:false};
  })};
}
function storyReview(a){
  const now=instant(a.as_of,"as_of");windowOf(a.window,now,"window");
  unique(a.stories,x=>x.position,"stories.position");unique(a.stories,x=>x.media_id,"stories.media_id");
  const points=a.stories.slice().sort((a,b)=>a.position-b.position).map((s,i)=>{
    if(s.position!==i+1)fail("noncontiguous_story_positions","stories.position");
    return {...s,viewers:s.viewers_unique};
  });
  const verified=a.cohort==="same_cohort_verified";
  const details=cohortDrops(points,points[0].viewers,verified,p=>p.position,"stories");
  const independent_changes=!verified?points.slice(1).map((p,i)=>({
    from:points[i].position,to:p.position,
    difference:p.viewers===null||points[i].viewers===null?null:p.viewers-points[i].viewers
  })):[];
  return {as_of:a.as_of,account_ref:a.account_ref,series_id:a.series_id,window:a.window,cohort:a.cohort,
    ...details,independent_changes,missing_samples:points.filter(p=>p.viewers===null).length};
}

const HANDLERS={
  instagram_publication_link_manifest:linkManifest,
  instagram_public_account_comparison:profileCompare,
  instagram_hashtag_topic_review:hashtagReview,
  instagram_trend_evidence_review:trendReview,
  instagram_audience_aggregate_review:audienceReview,
  instagram_engagement_funnel_review:funnelReview,
  instagram_reel_retention_review:reelReview,
  instagram_story_sequence_review:storyReview
};
export const executeInstagramIG1=(name,args)=>executeSupplied(IG1_DESCRIPTORS,HANDLERS,name,args);
export const registerInstagramIG1Port=(s,deps)=>registerSupplied(IG1_DESCRIPTORS,executeInstagramIG1,s,deps);
