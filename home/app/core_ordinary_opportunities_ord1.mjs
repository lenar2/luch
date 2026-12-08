/** LUCH ORD1 / F201–F202: typed selection and fit review over supplied listings. */
import {
  str,pattern,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,scope,instant,observed,suppliedHttps,artifact,canonicalText,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
const ref=str(512),money=integer(0,1_000_000_000_000),currency=pattern(3,"^[A-Z]{3}$");
const listingKind=en("job","tender","contract","other_opportunity");
const workMode=en("remote","onsite","hybrid","unknown");
const listing=shape({
  listing_id:id,provider_ref:id,kind:listingKind,title:str(300),summary:str(6000),
  posted_at:nullable(stamp),deadline:nullable(stamp),work_mode:workMode,
  status:en("open","closed","unknown"),currency:nullable(currency),budget_min_minor:nullable(money),budget_max_minor:nullable(money),
  required_hours:nullable(integer(0,100000)),skill_tags:list(id,60),url:nullable(str(2048)),source_ref:ref
});
const criteria=shape({
  terms:list(str(200),30),match_mode:en("all","any"),kinds:list(listingKind,4),
  work_modes:list(workMode,4),include_unknown_status:bool,
  minimum_budget_minor:nullable(money),currency:nullable(currency),
  posted_not_before:nullable(stamp),deadline_not_before:nullable(stamp),limit:integer(1,100)
});
const requirement=shape({requirement_id:id,description:str(1000),mandatory:bool,source_ref:ref});
const fitEvidence=shape({
  evidence_id:id,requirement_id:id,status:en("meets","does_not_meet","unknown"),source_ref:ref
});
const constraints=shape({
  allowed_work_modes:list(workMode,4),available_start:nullable(stamp),available_hours:nullable(integer(0,100000)),
  minimum_fee_minor:nullable(money),currency:nullable(currency)
});
const def=(name,title,description,fid,inputSchema)=>({name,title,description,inputSchema,annotations:READ_ONLY,requirements:[fid]});
export const ORD1_LEAD_DEFS=[
  def("lead_supplied_opportunity_search","Search supplied opportunity listings",
    "Filter and rank caller-supplied authorized jobs, tenders and commercial listings by explicit criteria. No contact collection, live search, outreach or submission.",
    "F201",shape({as_of:stamp,account_ref:id,snapshot:shape({
      account_ref:id,snapshot_id:id,observed_at:stamp,completeness:en("complete","partial","unknown"),source_ref:ref,listings:list(listing,1000)
    }),criteria})),
  def("lead_opportunity_fit_review","Review fit against supplied requirements",
    "Compare explicit listing requirements with caller-supplied self-fit evidence, availability, work mode and fee constraints. No profiling, contact or proposal submission.",
    "F202",shape({as_of:stamp,account_ref:id,listing,requirements:list(requirement,100),evidence:list(fitEvidence,300),constraints}))
];
export const ORD1_LEAD_SKILL={id:"luch-lead-intelligence",requirements:["F201","F202"],tools:ORD1_LEAD_DEFS.map(d=>d.name)};
export const ORD1_LEAD_HINTS=["listing fit review","сравнение требований заказа","поиск вакансий","tender search"];
function normalize(s){return (s.normalize("NFKC").toLowerCase().match(/[\p{L}\p{N}\p{M}]+/gu)||[]).join(" ");}
const has=(t,p)=>(" "+t+" ").includes(" "+p+" ");
function listingCheck(x,now,field){
  if(x.posted_at!==null)observed(x.posted_at,now,field+".posted_at");
  if(x.deadline!==null){
    const due=instant(x.deadline,field+".deadline");
    if(x.posted_at!==null&&due<instant(x.posted_at,field+".posted_at"))fail("invalid_listing_dates",field);
  }
  if((x.budget_min_minor!==null||x.budget_max_minor!==null)&&x.currency===null)fail("missing_budget_currency",field);
  if(x.budget_min_minor!==null&&x.budget_max_minor!==null&&x.budget_min_minor>x.budget_max_minor)fail("invalid_budget_range",field);
  unique(x.skill_tags,k=>k,field+".skill_tags");
  return {...x,url:x.url===null?null:suppliedHttps(x.url,field+".url")};
}
function budgetReview(x,minimum,code){
  if(minimum===null)return "not_requested";
  if(x.currency!==code)return x.currency===null?"unknown_currency":"different_currency";
  if(x.budget_max_minor!==null&&x.budget_max_minor<minimum)return "below_minimum";
  if(x.budget_min_minor!==null&&x.budget_min_minor>=minimum)return "confirmed_range_compatible";
  if(x.budget_max_minor!==null&&x.budget_max_minor>=minimum)return "possible_within_range";
  return "unknown_budget";
}
function search(a){
  const now=instant(a.as_of,"as_of");scope(a.snapshot,a,["account_ref"],"snapshot");
  const snapshotAt=observed(a.snapshot.observed_at,now,"snapshot.observed_at");
  const c=a.criteria;unique(c.kinds,x=>x,"criteria.kinds");unique(c.work_modes,x=>x,"criteria.work_modes");
  if(c.minimum_budget_minor!==null&&c.currency===null)fail("missing_budget_currency","criteria");
  const terms=[...new Set(c.terms.map(normalize))];if(terms.includes(""))fail("empty_search_term","criteria.terms");
  const posted=c.posted_not_before===null?null:instant(c.posted_not_before,"criteria.posted_not_before");
  const after=c.deadline_not_before===null?null:instant(c.deadline_not_before,"criteria.deadline_not_before");
  const accepted=[],excluded={},distinct=new Map(),conflicts=new Set();let duplicates=0;
  for(const [i,raw] of a.snapshot.listings.entries()){
    const x=listingCheck(raw,now,"snapshot.listings["+i+"]"),key=canonicalIdentity(x),prior=distinct.get(key);
    if(!prior)distinct.set(key,x);else if(canonicalText(prior)===canonicalText(x))duplicates++;
    else conflicts.add(key);
  }
  for(const [key,x] of distinct){
    if(conflicts.has(key)){excluded.conflicting_listing=(excluded.conflicting_listing||0)+1;continue;}
    const hay=normalize([x.title,x.summary,...x.skill_tags].join(" ")),hits=terms.filter(t=>has(hay,t));
    const budget=budgetReview(x,c.minimum_budget_minor,c.currency);
    const due=x.deadline===null?null:instant(x.deadline,"deadline");
    const post=x.posted_at===null?null:instant(x.posted_at,"posted_at");
    const reasons=[];
    if(post!==null&&post>snapshotAt)reasons.push("posted_after_snapshot");
    if(x.status==="closed"||due!==null&&due<=now)reasons.push("closed_or_expired");
    if(x.status==="unknown"&&!c.include_unknown_status)reasons.push("unknown_status");
    if(c.kinds.length&&!c.kinds.includes(x.kind))reasons.push("different_kind");
    if(c.work_modes.length&&!c.work_modes.includes(x.work_mode))reasons.push("different_work_mode");
    if(terms.length&&(c.match_mode==="all"?hits.length!==terms.length:!hits.length))reasons.push("terms_not_matched");
    if(posted!==null&&(post===null||post<posted))reasons.push(post===null?"unknown_posted_at":"posted_too_early");
    if(after!==null&&(due===null||due<after))reasons.push(due===null?"unknown_deadline":"deadline_too_early");
    if(!["not_requested","confirmed_range_compatible","possible_within_range"].includes(budget))reasons.push(budget);
    if(reasons.length){for(const r of reasons)excluded[r]=(excluded[r]||0)+1;continue;}
    accepted.push({...x,matched_terms:hits,budget_status:budget});
  }
  accepted.sort((a,b)=>b.matched_terms.length-a.matched_terms.length||cmp(b.posted_at??"",a.posted_at??"")||cmp(canonicalIdentity(a),canonicalIdentity(b)));
  const doc={schema:"luch.supplied-opportunity-search.v1",account_ref:a.account_ref,as_of:a.as_of,
    snapshot_id:a.snapshot.snapshot_id,snapshot_source_ref:a.snapshot.source_ref,completeness:a.snapshot.completeness,
    supplied_count:a.snapshot.listings.length,distinct_listing_count:distinct.size,duplicate_count:duplicates,
    conflicting_listing_ids:[...conflicts],matched_count:accepted.length,excluded_reason_counts:excluded,
    listings:accepted.slice(0,c.limit),provider_search_performed:false,contact_collected:false};
  return {...doc,artifact:artifact("luch-opportunity-search.json","application/json",doc)};
}
function canonicalIdentity(x){return x.provider_ref+"|"+x.listing_id;}
function fit(a){
  const now=instant(a.as_of,"as_of"),x=listingCheck(a.listing,now,"listing"),c=a.constraints;
  unique(a.requirements,r=>r.requirement_id,"requirements");unique(a.evidence,e=>e.evidence_id,"evidence");
  unique(c.allowed_work_modes,x=>x,"constraints.allowed_work_modes");
  if(c.minimum_fee_minor!==null&&c.currency===null)fail("missing_budget_currency","constraints");
  const known=new Set(a.requirements.map(r=>r.requirement_id));
  const unmapped=a.evidence.filter(e=>!known.has(e.requirement_id)).map(e=>e.evidence_id);
  const results=a.requirements.map(r=>{
    const ev=a.evidence.filter(e=>e.requirement_id===r.requirement_id);
    const decisive=new Set(ev.filter(x=>x.status!=="unknown").map(e=>e.status));
    const status=decisive.size>1?"conflict":decisive.size===1?[...decisive][0]:"unknown";
    return {...r,status,evidence:ev};
  });
  const due=x.deadline===null?null:instant(x.deadline,"listing.deadline"),
    start=c.available_start===null?null:instant(c.available_start,"constraints.available_start");
  const budget=budgetReview(x,c.minimum_fee_minor,c.currency);
  const checks=[
    {kind:"listing_open",status:x.status==="closed"||due!==null&&due<=now?"does_not_meet":x.status==="unknown"?"unknown":"meets"},
    {kind:"work_mode",status:!c.allowed_work_modes.length?"not_requested":x.work_mode==="unknown"?"unknown":c.allowed_work_modes.includes(x.work_mode)?"meets":"does_not_meet"},
    {kind:"start_before_deadline",status:due===null?"not_requested":start===null?"unknown":start<due?"meets":"does_not_meet"},
    {kind:"available_hours",status:x.required_hours===null?"not_requested":c.available_hours===null?"unknown":c.available_hours>=x.required_hours?"meets":"does_not_meet"},
    {kind:"minimum_fee",status:["not_requested","confirmed_range_compatible"].includes(budget)?(budget==="not_requested"?"not_requested":"meets"):budget==="below_minimum"?"does_not_meet":"unknown",detail:budget}
  ];
  const mandatory=results.filter(r=>r.mandatory);
  const bad=checks.some(x=>x.status==="does_not_meet")||mandatory.some(x=>x.status==="does_not_meet");
  const uncertain=checks.some(x=>x.status==="unknown")||mandatory.some(x=>["unknown","conflict"].includes(x.status));
  const doc={schema:"luch.opportunity-fit-review.v1",as_of:a.as_of,account_ref:a.account_ref,listing:x,requirements:results,
    checks,unmapped_evidence_ids:unmapped,mandatory_requirement_count:mandatory.length,
    confirmed_mandatory_count:mandatory.filter(x=>x.status==="meets").length,
    status:bad?"does_not_fit_supplied_criteria":uncertain?"needs_information":"fits_supplied_criteria",
    contact_performed:false,proposal_submitted:false};
  return {...doc,artifact:artifact("luch-opportunity-fit.json","application/json",doc)};
}
export const ORD1_LEAD_HANDLERS={lead_supplied_opportunity_search:search,lead_opportunity_fit_review:fit};
