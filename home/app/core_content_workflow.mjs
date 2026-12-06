/**
 * LUCH E1 / F278–287. Stateless transformations of caller-supplied content.
 * The existing Core registrar owns identity, permissions and preferences.
 * No provider, network, model, filesystem, publication or account lookup.
 * One implementation for both ports and any authenticated Core client.
 */
import {createHash} from "node:crypto";

/** @typedef {"ru"|"en"} Locale */
/** @typedef {"reel"|"carousel"|"story"|"post"|"other"} ContentFormat */
/** @typedef {{name:string,unit:string,window:string}} MetricKey */
/** @typedef {MetricKey & {value:number}} Metric */
/** @typedef {{id:string,format:ContentFormat,text?:string,topic?:string,rubric?:string,published_at?:string,metrics?:Metric[],creative_pattern?:string}} PublishedContent */
/** @typedef {{id:string,kind:"question"|"objection"|"confirmed_sale",topic:string,product?:string,text:string,source_ref?:string}} Signal */
/** @typedef {{kind:"link"|"registration"|"reply"|"contact"|"support"|"save",label:string,target:string,success_event:string}} NextAction */
/** @typedef {{id:string,date:string,format:ContentFormat,topic:string,product?:string,title:string,hook:string,source_ids:string[],next_action?:NextAction}} PlanItem */
/** @typedef {{id:string,title:string,locale:Locale,timezone:string,items:PlanItem[]}} ContentPlan */
/** @typedef {{id:string,stage:"hook"|"body"|"cta",screen_text:string,narration?:string,visual_direction:string,approved_block_ids:string[],source_ids:string[],estimated_seconds?:number}} DraftSection */
/** @typedef {{id:string,format:ContentFormat,title:string,sections:DraftSection[],next_action?:NextAction}} ContentDraft */
/** @typedef {{id:string,title:string,locale:Locale,source_id:string,drafts:ContentDraft[]}} DraftBundle */

const SCHEMA_VERSION = "luch.content.workflow.v1";
// Match the existing Telegram/R616 512 KiB MCP JSON/SSE response boundary.
const FRAME_BYTES = 512 * 1024;
const DAY = 86400000;
const own = (o,k) => Object.prototype.hasOwnProperty.call(o,k);
const digest = value => createHash("sha256").update(value).digest("hex");
const object = value => value !== null && typeof value === "object" && !Array.isArray(value);
const compareText = (a,b) => a < b ? -1 : a > b ? 1 : 0;
const norm = text => String(text).normalize("NFKC").toLowerCase().trim().replace(/\s+/gu," ");
const words = text => norm(text).match(/[\p{L}\p{N}\p{M}]+/gu)?.join(" ") || "";
const contains = (text, phrase) => Boolean(words(phrase)) && (" "+words(text)+" ").includes(" "+words(phrase)+" ");
const chars = s => [...s].length;
const stableId = (prefix,value) => prefix+"-"+digest(canonicalJSON(value)).slice(0,24);
const string = (max=512) => ({type:"string",minLength:1,maxLength:max});
const text = (max=5000) => string(max);
const integer = (min,max) => ({type:"integer",minimum:min,maximum:max});
const number = (min,max) => ({type:"number",minimum:min,maximum:max});
const enumeration = (...values) => ({type:"string",enum:values});
const array = (items,max=100,min=0) => ({type:"array",items,minItems:min,maxItems:max});
const shape = (properties,required=Object.keys(properties)) => ({type:"object",properties,required,additionalProperties:false});
const boolean = {type:"boolean"};
const id = string(160);
const locale = enumeration("ru","en");
const contentFormat = enumeration("reel","carousel","story","post","other");
const draftFormat = enumeration("reel","carousel","story","post");
const date = {...string(10),pattern:"^\\d{4}-\\d{2}-\\d{2}$"};
const timestamp = string(40);
const metricFields = {name:string(80),unit:string(40),window:string(120)};
const metricKey = shape(metricFields);
const metric = shape({...metricFields,value:number(0,Number.MAX_SAFE_INTEGER)});
const published = shape({id,format:contentFormat,text:text(6000),topic:string(240),
  rubric:id,published_at:timestamp,metrics:array(metric,24),creative_pattern:text(600)},
  ["id","format"]);
const signal = shape({id,kind:enumeration("question","objection","confirmed_sale"),
  topic:string(240),product:string(240),text:text(1800),source_ref:string(512)},
  ["id","kind","topic","text"]);
const action = shape({kind:enumeration("link","registration","reply","contact","support","save"),
  label:string(300),target:string(512),success_event:string(300)});
const brand = shape({name:string(160),locale,voice:array(string(200),24),
  dictionary:array(shape({term:string(160),preferred:string(160),note:string(300)},["term","preferred"]),60),
  examples:array(text(1800),24),forbidden_claims:array(string(300),60),
  editorial_policy:array(text(600),30),
  tone_variants:array(shape({name:string(80),guidance:text(600)}),20)},["name","locale"]);
const rubric = shape({id,label:string(160),keywords:array(string(120),24),target_min:integer(0,200)},
  ["id","label","keywords"]);
const planItem = shape({id,date,format:draftFormat,topic:string(240),product:string(240),
  title:string(512),hook:text(1800),source_ids:array(id,200,1),next_action:action},
  ["id","date","format","topic","title","hook","source_ids"]);
const planDoc = shape({id,title:string(512),locale,timezone:string(128),items:array(planItem,60,1)});
const block = shape({id,text:text(1800),screen_text:text(1800),visual_brief:text(600)},["id","text"]);
const section = shape({id,stage:enumeration("hook","body","cta"),screen_text:text(1800),narration:text(1800),
  visual_direction:text(1000),approved_block_ids:array(id,16),source_ids:array(id,32),
  estimated_seconds:integer(1,3600)},
  ["id","stage","screen_text","visual_direction","approved_block_ids","source_ids"]);
const draft = shape({id,format:draftFormat,title:string(512),sections:array(section,18,1),next_action:action},
  ["id","format","title","sections"]);
const draftDoc = shape({id,title:string(512),locale,source_id:id,drafts:array(draft,4,1)});
const media = shape({id,type:enumeration("image","video"),mime:string(120),
  width:integer(1,1000000),height:integer(1,1000000),bytes:integer(0,Number.MAX_SAFE_INTEGER),
  duration_ms:integer(0,Number.MAX_SAFE_INTEGER),visual_description:text(2000),alt_text:text(2000)},
  ["id","type"]);
const mediaPolicy = shape({type:enumeration("image","video"),available:boolean,
  mime_types:array(string(120),40,1),min_width:integer(1,1000000),max_width:integer(1,1000000),
  min_height:integer(1,1000000),max_height:integer(1,1000000),
  min_aspect:number(0.000001,1000000),max_aspect:number(0.000001,1000000),
  max_bytes:integer(1,Number.MAX_SAFE_INTEGER),min_duration_ms:integer(0,Number.MAX_SAFE_INTEGER),
  max_duration_ms:integer(1,Number.MAX_SAFE_INTEGER)},["type"]);
const policy = shape({source_ref:string(512),format:draftFormat,available:boolean,min_items:integer(1,40),
  max_items:integer(1,40),media:array(mediaPolicy,2),
  max_caption_chars:integer(1,100000),max_hashtags:integer(0,500),
  max_alt_chars:integer(1,10000),requires_alt_text:boolean},["source_ref","format","media"]);

const definition = (name,title,description,requirements,inputSchema) => ({
  name,title,description,inputSchema,
  annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false},
  requirements
});
const DEFINITIONS = [
  definition("instagram_content_brand","Content brand voice",
    "Build an editable brand voice from supplied rules and examples; check actual draft text for literal forbidden claims and preferred wording. No provider access.",
    ["F278"],shape({brand,candidate_texts:array(shape({id,text:text(6000)}),40)},["brand"])),
  definition("instagram_content_audit","Audit content rubrics",
    "Classify supplied content by explicit rubric or supplied keywords, summarize themes/formats/coverage gaps, and aggregate comparable supplied metrics.",
    ["F279"],shape({content:array(published,200),rubrics:array(rubric,40),
      desired_topics:array(string(240),60),desired_formats:array(contentFormat,5)},["content","rubrics"])),
  definition("instagram_content_plan","Build an editable content calendar",
    "Rank supplied questions, objections and source-referenced sales; generate dated editable drafts, recommending cadence from comparable historical observations, or explicitly labeled fallback.",
    ["F280","F281"],shape({locale,title:string(512),timezone:string(128),start_date:date,
      count:integer(1,60),signals:array(signal,200),published:array(published,200),
      formats:array(draftFormat,4,1),goal_metric:metricKey,metric_direction:enumeration("higher","lower"),
      preferred_interval_days:integer(1,365),next_action:action},
      ["locale","timezone","start_date","count","signals"])),
  definition("instagram_content_draft","Draft Reels, carousels, Stories and adaptations",
    "Create editable scripts/storyboards from an approved source and a supplied question, with exact source-block references, explicit CTA and comparable past creative observations. Drafts only.",
    ["F282","F283","F284","F285"],shape({locale,source:shape({id,title:string(512),blocks:array(block,16,1)}),
      formats:array(draftFormat,4,1),question:shape({id,text:text(1800)}),next_action:action,
      past_content:array(published,200),goal_metric:metricKey,metric_direction:enumeration("higher","lower"),
      brand,tone:string(80)},["locale","source","formats"])),
  definition("instagram_content_preflight","Prepare metadata and check media",
    "Prepare captions/tags/alt text from provided material and validate supplied media metadata against supplied format rules. Missing policy/capability or measurements remain explicit; does not inspect bytes or publish.",
    ["F286","F287"],shape({format:draftFormat,media:array(media,40,1),caption:text(10000),
      approved_caption_blocks:array(text(1800),16),hashtags:array(string(120),100),
      next_action:action,rules:policy,brand},["format","media"])),
  definition("instagram_content_export","Export content documents",
    "Produce real editable JSON/CSV/Markdown or all-day calendar ICS bytes with SHA-256. Return data for the existing files_write/files_read route; no write, upload, publish or invented link.",
    ["F278","F279","F280","F281","F282","F283","F284","F285","F286","F287"],
    shape({kind:enumeration("plan","drafts","report"),format:enumeration("json","csv","markdown","ics"),
      document:{type:"object",properties:{},required:[],additionalProperties:true},exported_at:timestamp},
      ["kind","format","document"]))
];
/** The owner adds these descriptors/names to its existing catalog, not a new allowlist. */
export const CONTENT_DESCRIPTORS = DEFINITIONS.map(({requirements,...descriptor})=>descriptor);
export const CONTENT_NAMES = CONTENT_DESCRIPTORS.map(d=>d.name);
export const CONTENT_REQUIREMENTS = Object.fromEntries(DEFINITIONS.map(d=>[d.name,d.requirements]));
// Existing router.py interprets instagram_ as a prefix and owns F278–287.
export const CONTENT_SKILL_BINDINGS = {
  "luch-instagram-intelligence":{requirements:["F278","F279","F280","F281","F282","F283","F284","F285","F286","F287"],
    tool_prefix:"instagram_",triggers:["контент-план","календарь публикаций","content calendar","content plan"]},
  "luch-content-intelligence":{tool_prefix:"instagram_content_",triggers:["storyboard","editorial calendar","рубрики","раскадровка"]}
};

class ContentError extends Error {
  constructor(code,field) { super(code); this.code=code; this.field=field; }
}
function fail(code,field) { throw new ContentError("content_"+code,field); }
function checked(schema,value,field="$") {
  if (schema.enum && !schema.enum.includes(value)) fail("invalid_argument",field);
  switch (schema.type) {
    case "object":
      if (!object(value)) fail("invalid_argument",field);
      for (const k of schema.required || []) if (!own(value,k)) fail("missing_argument",field+"."+k);
      for (const k of Object.keys(schema.properties || {})) if (own(value,k)) checked(schema.properties[k],value[k],field+"."+k);
      if (schema.additionalProperties===false && Object.keys(value).some(k=>!own(schema.properties,k)))
        fail("unknown_argument",field);
      break;
    case "array":
      if (!Array.isArray(value) || value.length<(schema.minItems??0) || value.length>(schema.maxItems??Infinity)) fail("invalid_argument",field);
      value.forEach((v,i)=>checked(schema.items,v,field+"["+i+"]")); break;
    case "string":
      if (typeof value!=="string" || !value.trim() || /[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/u.test(value) || value.length<(schema.minLength??0) ||
          value.length>(schema.maxLength??Infinity) || (schema.pattern && !new RegExp(schema.pattern,"u").test(value)))
        fail("invalid_argument",field);
      break;
    case "number": case "integer":
      if (typeof value!=="number" || !Number.isFinite(value) || (schema.type==="integer"&&!Number.isSafeInteger(value)) ||
          value<(schema.minimum??-Infinity) || value>(schema.maximum??Infinity)) fail("invalid_argument",field);
      break;
    case "boolean": if(typeof value!=="boolean")fail("invalid_argument",field); break;
    default: fail("invalid_schema",field);
  }
}
function canonical(value,depth=0) {
  if(depth>32) fail("input_depth","$");
  if(value===null||typeof value==="string"||typeof value==="boolean"||Number.isFinite(value)) return value;
  if(Array.isArray(value)) return value.map(v=>canonical(v,depth+1));
  if(object(value)&&(Object.getPrototypeOf(value)===Object.prototype||Object.getPrototypeOf(value)===null))
    return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k],depth+1)]));
  fail("invalid_json","$");
}
function canonicalJSON(value) { return JSON.stringify(canonical(value)); }
function unique(items,key,field) {
  const seen=new Set();
  for(const item of items) {const k=key(item); if(seen.has(k))fail("duplicate_record",field); seen.add(k);}
}
function dateNumber(value,field="date") {
  if(!/^\d{4}-\d{2}-\d{2}$/.test(value)||value.startsWith("0000")) fail("invalid_date",field);
  const t=Date.parse(value+"T00:00:00.000Z");
  if(!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==value)fail("invalid_date",field);
  return t/DAY;
}
function dateString(day) {
  const d=new Date(day*DAY);
  if(!Number.isFinite(d.getTime()) || d.getUTCFullYear()<1 || d.getUTCFullYear()>9999)fail("invalid_date","date");
  return d.toISOString().slice(0,10);
}
function instant(value,field="published_at") {
  if(typeof value!=="string"||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?(?:Z|[+-]\d{2}:\d{2})$/.test(value))fail("invalid_timestamp",field);
  dateNumber(value.slice(0,10),field);
  if(+value.slice(11,13)>23||+value.slice(14,16)>59||+value.slice(17,19)>59)fail("invalid_timestamp",field);
  const t=Date.parse(value);
  if(!Number.isFinite(t))fail("invalid_timestamp",field);
  return t;
}
function calendarZone(zone) {
  try {return new Intl.DateTimeFormat("en-US",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit"});}
  catch {fail("invalid_timezone","timezone");}
}
function localDay(t,formatter) {
  const parts=Object.fromEntries(formatter.formatToParts(t).map(p=>[p.type,p.value]));
  return dateNumber(parts.year.padStart(4,"0")+"-"+parts.month+"-"+parts.day,"published_at");
}
function median(values) {
  const s=[...values].sort((a,b)=>a-b),mid=Math.floor(s.length/2);
  return s.length%2?s[mid]:(s[mid-1]+s[mid])/2;
}
const t = (lang,ru,en) => lang==="ru"?ru:en;
const metricIdentity = m => canonicalJSON([m.name,m.unit,m.window]);
function validateHistory(items) {
  unique(items,x=>x.id,"content.id");
  for(const item of items) {
    if(item.published_at) instant(item.published_at);
    unique(item.metrics||[],metricIdentity,"content.metrics");
  }
}
function getMetric(item,key) {return key&&(item.metrics||[]).find(m=>metricIdentity(m)===metricIdentity(key));}
function actionCheck(value) {
  if(!value) return;
  if(value.kind==="link"||value.kind==="registration") {
    let url; try {url=new URL(value.target);} catch {fail("invalid_action_target","next_action.target");}
    if(url.protocol!=="https:"||!url.hostname||url.username||url.password)fail("invalid_action_target","next_action.target");
  }
}
function actionEvidence(value) {
  return value?{target:value.target,success_event:value.success_event,verification:"specified_not_executed"}:{verification:"not_configured"};
}

function brandProfile(b) {
  unique(b.dictionary||[],x=>norm(x.term),"brand.dictionary.term");
  unique(b.tone_variants||[],x=>norm(x.name),"brand.tone_variants.name");
  return {name:b.name,locale:b.locale,voice:b.voice||[],dictionary:b.dictionary||[],
    examples:b.examples||[],forbidden_claims:b.forbidden_claims||[],editorial_policy:b.editorial_policy||[],
    tone_variants:b.tone_variants||[]};
}
function brandCheck(profile,rows) {
  return rows.map(({id,text})=>({id,
    forbidden_matches:profile.forbidden_claims.filter(phrase=>contains(text,phrase)),
    wording_suggestions:profile.dictionary.filter(rule=>contains(text,rule.term)&&norm(rule.term)!==norm(rule.preferred)),
    review:"literal_checks_only"}));
}
function makeBrand(a) {
  const profile=brandProfile(a.brand),rows=a.candidate_texts||[];
  unique(rows,x=>x.id,"candidate_texts.id");
  return {profile,checks:brandCheck(profile,rows),editorial_review:"qualitative_rules_not_automatically_certified"};
}

function auditContent(a) {
  validateHistory(a.content); unique(a.rubrics,x=>x.id,"rubrics.id");
  const buckets=new Map(a.rubrics.map(r=>[r.id,{id:r.id,label:r.label,target_min:r.target_min??1,source_ids:[]}]));
  const formats=new Map(),topics=new Map(),groups=new Map(),classification=[];
  let noText=0,noTopic=0,noMetrics=0;
  for(const item of a.content) {
    if(!item.text)noText++;
    if(!item.topic)noTopic++;
    if(!(item.metrics||[]).length)noMetrics++;
    let candidates=[],method="unclassified";
    if(item.rubric) {if(buckets.has(item.rubric)){candidates=[item.rubric];method="supplied_rubric";}else method="unknown_supplied_rubric";}
    else {
      const source=[item.topic,item.text].filter(Boolean).join(" ");
      const hits=a.rubrics.map(r=>({id:r.id,n:new Set(r.keywords.filter(k=>contains(source,k)).map(words)).size})).filter(x=>x.n>0);
      if(hits.length) {
        const top=Math.max(...hits.map(x=>x.n));
        candidates=hits.filter(x=>x.n===top).map(x=>x.id).sort();
        method=candidates.length===1?"keyword_match":"ambiguous_keywords";
      }
    }
    const assigned=candidates.length===1?candidates[0]:null;
    if(assigned)buckets.get(assigned).source_ids.push(item.id);
    classification.push({id:item.id,rubric:assigned,method,candidates});
    const f=formats.get(item.format)||[];
    f.push(item.id); formats.set(item.format,f);
    if(item.topic){const k=norm(item.topic),row=topics.get(k)||{topic:item.topic,source_ids:[]};row.source_ids.push(item.id);topics.set(k,row);}
    for(const m of item.metrics||[]) {
      const k=canonicalJSON([item.format,m.name,m.unit,m.window]);
      const g=groups.get(k)||{format:item.format,name:m.name,unit:m.unit,window:m.window,values:[],source_ids:[]};
      g.values.push(m.value);g.source_ids.push(item.id);groups.set(k,g);
    }
  }
  const coverage=[...buckets.values()].map(r=>({...r,count:r.source_ids.length,gap:Math.max(0,r.target_min-r.source_ids.length)}));
  return {inspected_count:a.content.length,classification,rubrics:coverage,
    topics:[...topics.values()].map(r=>({...r,count:r.source_ids.length})),
    formats:[...formats].map(([format,ids])=>({format,count:ids.length,source_ids:ids})),
    missing_topics:(a.desired_topics||[]).filter(topic=>!topics.has(norm(topic))),
    missing_formats:(a.desired_formats||[]).filter(f=>!formats.has(f)),
    metric_groups:[...groups.values()].map(({values,...g})=>({...g,sample_count:values.length,
      mean:values.reduce((sum,v)=>sum+v/values.length,0),min:Math.min(...values),max:Math.max(...values)})),
    missing_data:{text:noText,topic:noTopic,metrics:noMetrics},
    classification_note:"Explicit labels or deterministic keyword matches, not inferred semantic facts."};
}

function cadence(history,formats,zone,key,direction,preferred) {
  const formatter=calendarZone(zone);
  const publishedRows=history.filter(p=>p.published_at&&formats.includes(p.format))
    .map(p=>({p,at:instant(p.published_at)})).sort((a,b)=>a.at-b.at||compareText(a.p.id,b.p.id));
  const gaps=[];
  for(let i=1;i<publishedRows.length;i++){
    const prev=publishedRows[i-1],row=publishedRows[i],days=localDay(row.at,formatter)-localDay(prev.at,formatter);
    if(days>0) gaps.push({days,id:row.p.id,previous_id:prev.p.id,format:row.p.format,metric:getMetric(row.p,key)});
  }
  const cohorts=formats.map(format=>({format,rows:gaps.filter(g=>g.format===format&&g.metric)}))
    .filter(c=>c.rows.length>=3&&new Set(c.rows.map(g=>g.days)).size>=2&&new Set(c.rows.map(g=>g.metric.value)).size>=2)
    .sort((a,b)=>b.rows.length-a.rows.length||compareText(a.format,b.format));
  const observed=gaps.length?Math.max(1,Math.round(median(gaps.map(g=>g.days)))):null;
  let recommendation=observed, basis=observed===null?"no_interval_statistics":"observed_publication_interval",comparison=null;
  if(cohorts.length) {
    const c=cohorts[0],sorted=[...c.rows].sort((a,b)=>(direction==="lower"?1:-1)*(a.metric.value-b.metric.value)||compareText(a.id,b.id));
    const strong=sorted.slice(0,Math.ceil(sorted.length/2));
    recommendation=Math.max(1,Math.round(median(strong.map(g=>g.days))));
    basis="higher_performing_observed_intervals";
    comparison={format:c.format,metric:key,direction:direction||"higher",sample_count:sorted.length,
      observations:sorted.map(g=>({id:g.id,previous_id:g.previous_id,interval_days:g.days,value:g.metric.value})),
      selected_ids:strong.map(g=>g.id),interpretation:"historical_association_not_causal"};
  }
  return {recommended_interval_days:recommendation,observed_median_days:observed,
    recommendation_basis:basis,observed_gap_count:gaps.length,observed_source_ids:gaps.map(g=>g.id),
    observed_intervals:gaps.map(g=>({id:g.id,previous_id:g.previous_id,format:g.format,interval_days:g.days})),comparison,
    used_interval_days:preferred??recommendation??3,
    used_basis:preferred!==undefined?"caller_preference":recommendation!==null?basis:"editorial_default_no_statistics"};
}
function makePlan(a) {
  unique(a.signals,s=>s.id,"signals.id");validateHistory(a.published||[]);actionCheck(a.next_action);
  const formats=a.formats||["reel","carousel","story"];unique(formats,x=>x,"formats");
  const first=dateNumber(a.start_date,"start_date");
  const timing=cadence(a.published||[],formats,a.timezone,a.goal_metric,a.metric_direction,a.preferred_interval_days);
  const groups=new Map(),unverified=[],duplicateSales=[],saleRefs=new Set();
  for(const s of a.signals) {
    // A caller-supplied order reference is not independently verified revenue.
    if(s.kind==="confirmed_sale"){
      if(!s.source_ref){unverified.push(s.id);continue;}
      if(saleRefs.has(s.source_ref)){duplicateSales.push(s.id);continue;}
      saleRefs.add(s.source_ref);
    }
    const key=canonicalJSON([norm(s.topic),norm(s.product||"")]);
    const g=groups.get(key)||{topic:s.topic,...(s.product?{product:s.product}:{}),questions:0,objections:0,supplied_confirmed_sales:0,source_ids:[],source_refs:[],signals:[]};
    g[s.kind==="question"?"questions":s.kind==="objection"?"objections":"supplied_confirmed_sales"]++;
    g.source_ids.push(s.id);if(s.source_ref)g.source_refs.push(s.source_ref);g.signals.push(s);groups.set(key,g);
  }
  const ranked=[...groups.values()].sort((a,b)=>b.source_ids.length-a.source_ids.length||
    b.supplied_confirmed_sales-a.supplied_confirmed_sales||compareText(norm(a.topic),norm(b.topic))||compareText(norm(a.product||""),norm(b.product||"")));
  const themes=ranked.map(({signals,...g})=>({...g,repeat_count:g.source_ids.length,source_refs:[...new Set(g.source_refs)]}));
  if(!ranked.length)return {status:"insufficient_supplied_signals",plan:null,themes,cadence:timing,unverified_sale_ids:unverified,duplicate_sale_ids:duplicateSales};
  const pid=stableId("plan",a);
  /** @type {ContentPlan} */
  const plan={id:pid,title:a.title||t(a.locale,"Контент-календарь","Content calendar"),locale:a.locale,timezone:a.timezone,
    items:Array.from({length:a.count},(_,i)=>{
      const g=ranked[i%ranked.length],rotation=Math.floor(i/ranked.length);
      const hooks=g.signals.filter(s=>s.kind!=="confirmed_sale");
      const hook=hooks.length?hooks[rotation%hooks.length].text:g.topic;
      const format=formats[i%formats.length];
      return {id:stableId("item",[pid,i]),date:dateString(first+i*timing.used_interval_days),format,
        topic:g.topic,...(g.product?{product:g.product}:{}),title:g.topic,hook,
        source_ids:g.source_ids,...(a.next_action?{next_action:a.next_action}:{})};
    })};
  return {status:"draft_plan",plan,themes,cadence:timing,unverified_sale_ids:unverified,duplicate_sale_ids:duplicateSales,
    sales_basis:"caller_supplied_confirmation_with_source_ref_not_attribution",next_action:actionEvidence(a.next_action)};
}

function estimateSeconds(s) {return Math.max(2,Math.ceil((s.match(/\S+/gu)||[]).length*60/150));}
function draftContent(a) {
  unique(a.source.blocks,b=>b.id,"source.blocks.id");unique(a.formats,f=>f,"formats");
  validateHistory(a.past_content||[]);actionCheck(a.next_action);
  const lang=a.locale,voice=a.brand?brandProfile(a.brand):null;
  const tone=a.tone&&voice?.tone_variants.find(v=>norm(v.name)===norm(a.tone));
  const bundleId=stableId("drafts",a),checks=[];
  const drafts=a.formats.map(format=>{
    const candidates=(a.past_content||[]).filter(p=>p.format===format)
      .map(p=>({p,m:getMetric(p,a.goal_metric)})).filter(r=>r.m)
      .sort((x,y)=>(a.metric_direction==="lower"?1:-1)*(x.m.value-y.m.value)||compareText(x.p.id,y.p.id));
    const best=candidates[0];
    const ref=best?{id:best.p.id,metric:best.m,creative_pattern:best.p.creative_pattern??null,
      sample_count:candidates.length,interpretation:"observed_not_causal"}:null;
    const draftId=stableId("draft",[bundleId,format]);
    const visual=(stage)=>format==="reel"?t(lang,stage==="hook"?"Первый кадр: вопрос крупным планом.":stage==="cta"?"Финальный кадр: действие.":"Кадр: иллюстрация к исходному фрагменту; добавить субтитры.","Shot: "+(stage==="hook"?"open on the supplied question.":stage==="cta"?"show the next action.":"illustrate this source passage; include subtitles.")):
      format==="carousel"?t(lang,"Слайд: один смысл; проверить читаемость.","Slide: one idea; check legibility."):
      format==="story"?t(lang,"Кадр Stories: один смысл, читаемый текст.","Story frame: one idea, readable text."):
      t(lang,"Текстовый блок; сохранить авторскую формулировку.","Copy block; keep the author's wording.");
    const sections=[];
    const add=(stage,copy,blocks=[],sources=[],brief=null)=>{
      let direction=visual(stage);
      if(stage==="hook"&&ref?.creative_pattern)direction+=" "+t(lang,"Наблюдавшийся приём: ","Observed pattern: ")+ref.creative_pattern;
      if(brief?.visual_brief)direction+=" "+t(lang,"Предоставленный визуальный материал: ","Supplied visual brief: ")+brief.visual_brief;
      // The exact approved blocks are never paraphrased/truncated.
      const r={id:stableId("part",[draftId,sections.length]),stage,screen_text:format==="reel"&&brief?.screen_text?brief.screen_text:copy,
        visual_direction:direction,approved_block_ids:blocks,source_ids:sources};
      if(format==="reel"){r.narration=copy;r.estimated_seconds=estimateSeconds(copy);}
      sections.push(r);
    };
    add("hook",a.question?.text||a.source.title,[],[a.question?.id||a.source.id]);
    for(const b of a.source.blocks)add("body",b.text,[b.id],[a.source.id],b);
    if(a.next_action)add("cta",a.next_action.label,[],[]);
    /** @type {ContentDraft} */
    const doc={id:draftId,format,title:a.source.title,sections,...(a.next_action?{next_action:a.next_action}:{})};
    checks.push({draft_id:draftId,creative_reference:ref,comparison_status:ref?"provided_observations":"not_configured",
      next_action:actionEvidence(a.next_action),missing:a.next_action?[]:["next_action"],
      brand_checks:voice?brandCheck(voice,sections.map(s=>({id:s.id,text:s.narration&&s.narration!==s.screen_text?s.screen_text+"\n"+s.narration:s.screen_text}))):null,
      tone_guidance:tone?tone.guidance:null,tone_status:a.tone&&!tone?"not_configured":tone?"supplied_guidance":"not_requested",
      approved_block_ids:sections.flatMap(s=>s.approved_block_ids),
      long_screen_text_ids:sections.filter(s=>chars(s.screen_text)>180&&format!=="post").map(s=>s.id),
      estimated_duration_seconds:format==="reel"?sections.reduce((n,s)=>n+s.estimated_seconds,0):null});
    return doc;
  });
  /** @type {DraftBundle} */
  const bundle={id:bundleId,title:a.source.title,locale:lang,source_id:a.source.id,drafts};
  return {status:"editable_drafts",bundle,checks,adaptation:"verbatim_approved_blocks",
    duration_basis:"reading_estimate_150_words_per_minute_not_media_duration"};
}

function check(name,status,actual=null,expected=null) {return {name,status,actual,expected};}
function scalarCheck(name,v,min,max) {
  if(min===undefined&&max===undefined)return check(name,"not_configured",v??null);
  if(v===undefined||v===null)return check(name,"unknown",null,{min:min??null,max:max??null});
  return check(name,(min!==undefined&&v<min)||(max!==undefined&&v>max)?"fail":"pass",v,{min:min??null,max:max??null});
}
function availableCheck(name,v) {return check(name,v===undefined?"not_configured":v?"pass":"fail",v??null,true);}
function rangeOrder(min,max,field) {if(min!==undefined&&max!==undefined&&min>max)fail("invalid_range",field);}
function preflight(a) {
  unique(a.media,m=>m.id,"media.id");actionCheck(a.next_action);
  const rules=a.rules;
  if(rules&&rules.format!==a.format)fail("format_policy_mismatch","rules.format");
  if(rules) {
    rangeOrder(rules.min_items,rules.max_items,"rules.items");unique(rules.media,r=>r.type,"rules.media.type");
    for(const r of rules.media)for(const [min,max] of [["min_width","max_width"],["min_height","max_height"],["min_aspect","max_aspect"],["min_duration_ms","max_duration_ms"]])rangeOrder(r[min],r[max],"rules.media."+min);
  }
  const checks=[availableCheck("format_available",rules?.available),scalarCheck("item_count",a.media.length,rules?.min_items,rules?.max_items)];
  const perMedia=a.media.map(m=>{
    const r=rules?.media.find(x=>x.type===m.type);
    const ratio=m.width&&m.height?m.width/m.height:null;
    const mime=m.mime?.toLowerCase();
    const mediaChecks=[availableCheck("media_type_available",r?.available),
      check("mime_type",!mime?"unknown":!mime.startsWith(m.type+"/")?"fail":!r?.mime_types?"not_configured":
        r.mime_types.some(v=>v.toLowerCase()===mime)?"pass":"fail",mime??null,r?.mime_types??null),
      check("dimensions",m.width&&m.height?"pass":"unknown",m.width&&m.height?{width:m.width,height:m.height}:null),
      scalarCheck("width",m.width,r?.min_width,r?.max_width),
      scalarCheck("height",m.height,r?.min_height,r?.max_height),
      scalarCheck("aspect_ratio",ratio,r?.min_aspect,r?.max_aspect),
      m.bytes===0?check("file_bytes","fail",0):scalarCheck("file_bytes",m.bytes,undefined,r?.max_bytes)];
    if(m.type==="video")mediaChecks.push(m.duration_ms===0?check("duration_ms","fail",0):scalarCheck("duration_ms",m.duration_ms,r?.min_duration_ms,r?.max_duration_ms));
    const alt=m.alt_text||m.visual_description||null;
    const altSource=m.alt_text?"supplied":m.visual_description?"provided_visual_description":"missing";
    return {id:m.id,type:m.type,aspect_ratio:ratio,checks:mediaChecks,
      alt_text:alt,alt_text_source:altSource,
      alt_check:!alt?check("alt_text",rules?.requires_alt_text===true?"fail":"unknown"):
        scalarCheck("alt_text_chars",chars(alt),undefined,rules?.max_alt_chars)};
  });
  const explicit=a.caption??(a.approved_caption_blocks||[]).join("\n\n");
  const caption=[explicit,...(!a.caption&&a.next_action?[a.next_action.label,a.next_action.kind==="link"||a.next_action.kind==="registration"?a.next_action.target:""]:[])].filter(Boolean).join("\n\n");
  const seen=new Set(),tags=[],invalid=[];
  for(const source of a.hashtags||[]){
    const tag=source.trim().replace(/^#/u,"").replace(/\s+/gu,"_");
    if(!/^[\p{L}\p{N}\p{M}_]+$/u.test(tag)){invalid.push(source);continue;}
    const key=norm(tag); if(!seen.has(key)){seen.add(key);tags.push("#"+tag);}
  }
  const metadataChecks=[check("caption",caption?"pass":"unknown",caption?chars(caption):null),
    scalarCheck("caption_chars",chars(caption),undefined,rules?.max_caption_chars),
    scalarCheck("hashtag_count",tags.length,undefined,rules?.max_hashtags),
    check("hashtag_syntax",invalid.length?"fail":"pass",invalid.length,0),
    ...perMedia.map(m=>({...m.alt_check,media_id:m.id}))];
  const states=[...checks,...perMedia.flatMap(m=>m.checks),...metadataChecks].map(c=>c.status);
  return {status:states.includes("fail")?"needs_correction":states.includes("not_configured")?"not_configured":states.includes("unknown")?"incomplete_metadata":"pass_on_supplied_metadata",
    provider_status:rules?"provided_policy_not_live_verified":"not_configured",policy_source:rules?.source_ref??null,
    media_bytes_inspected:false,format:a.format,checks,media:perMedia,metadata:{caption,hashtags:tags,
      invalid_hashtag_inputs:invalid,alt_text:perMedia.map(m=>({id:m.id,text:m.alt_text,source:m.alt_text_source})),
      next_action:a.next_action??null,checks:metadataChecks},
    brand_checks:a.brand&&caption?brandCheck(brandProfile(a.brand),[{id:"caption",text:caption}]):null,
    next_action:actionEvidence(a.next_action)};
}

function validatePlan(doc) {
  checked(planDoc,doc,"document");calendarZone(doc.timezone);
  unique(doc.items,i=>i.id,"document.items.id");
  for(const item of doc.items){dateNumber(item.date);unique(item.source_ids,i=>i,"document.items.source_ids");actionCheck(item.next_action);}
}
function validateDraft(doc) {
  checked(draftDoc,doc,"document");unique(doc.drafts,d=>d.id,"document.drafts.id");
  for(const d of doc.drafts){unique(d.sections,s=>s.id,"document.sections.id");actionCheck(d.next_action);}
}
function csvCell(value) {
  let s=String(value??"");
  // Editable spreadsheet export must not execute text as a formula.
  if(/^\s*[=+\-@]/u.test(s)||/^[\t\r\n]/u.test(s))s="'"+s;
  return '"'+s.replace(/"/gu,'""')+'"';
}
function planCSV(doc) {
  const headers=["id","date","timezone","format","topic","product","title","hook","source_ids","next_action","target","success_event"];
  return [headers,...doc.items.map(i=>[i.id,i.date,doc.timezone,i.format,i.topic,i.product,i.title,i.hook,
    JSON.stringify(i.source_ids),i.next_action?.label,i.next_action?.target,i.next_action?.success_event])]
    .map(row=>row.map(csvCell).join(",")).join("\r\n")+"\r\n";
}
function icsText(s) {return s.replace(/\\/gu,"\\\\").replace(/\r\n|\r|\n/gu,"\\n").replace(/;/gu,"\\;").replace(/,/gu,"\\,");}
function foldICS(line) {
  const out=[];let current="",length=0;
  for(const c of line){const bytes=Buffer.byteLength(c);if(length+bytes>75){out.push(current);current=" ";length=1;}current+=c;length+=bytes;}
  out.push(current);return out.join("\r\n");
}
function planICS(doc,exportedAt) {
  if(!exportedAt)fail("missing_argument","exported_at");
  const stamp=new Date(instant(exportedAt,"exported_at")).toISOString().replace(/[-:]/gu,"").replace(/\.\d{3}Z$/u,"Z");
  const lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//LUCH//Content Calendar//EN","CALSCALE:GREGORIAN","X-WR-CALNAME:"+icsText(doc.title)];
  for(const item of doc.items) {
    const details=[item.format,item.hook,"Sources: "+item.source_ids.join(", "), ...(item.next_action?[item.next_action.label,item.next_action.target,item.next_action.success_event]:[])].join("\n");
    lines.push("BEGIN:VEVENT","UID:"+stableId("event",[doc.id,item.id])+"@luch","DTSTAMP:"+stamp,
      "DTSTART;VALUE=DATE:"+item.date.replace(/-/gu,""),"DTEND;VALUE=DATE:"+dateString(dateNumber(item.date)+1).replace(/-/gu,""),
      "SUMMARY:"+icsText(item.title),"DESCRIPTION:"+icsText(details),"STATUS:TENTATIVE","TRANSP:TRANSPARENT","END:VEVENT");
  }
  return [...lines,"END:VCALENDAR"].map(foldICS).join("\r\n")+"\r\n";
}
// Escape markup in user-provided strings; plain copy remains editable.
function md(s) {return String(s??"").replace(/\\/gu,"\\\\").replace(/([*_\[\]<>#`~|!])/gu,"\\$1");}
function asMarkdown(kind,doc) {
  if(kind==="plan")return ["# "+md(doc.title),"",md(doc.timezone),"",...doc.items.flatMap(i=>[
    "## "+i.date+" — "+md(i.title)+" ("+i.format+")","",md(i.hook),"",
    "Sources: "+i.source_ids.map(md).join(", "),...(i.next_action?["","Next action: "+md(i.next_action.label),
      "Target: "+md(i.next_action.target),"Success event: "+md(i.next_action.success_event)]:[]),""])].join("\n");
  if(kind==="drafts")return ["# "+md(doc.title),"",...doc.drafts.flatMap(d=>[
    "## "+d.format+" — "+md(d.title),"",...d.sections.flatMap((s,i)=>["### "+(i+1)+". "+s.stage,"",
      md(s.screen_text),"",md(s.visual_direction),...(s.narration?["","Narration: "+md(s.narration)]:[]),
      ...(s.estimated_seconds?["Estimated seconds: "+s.estimated_seconds]:[]),
      ...(s.approved_block_ids.length?["Approved blocks: "+s.approved_block_ids.map(md).join(", ")]:[]),""]),
    ...(d.next_action?["Next action: "+md(d.next_action.label),"Target: "+md(d.next_action.target),
      "Success event: "+md(d.next_action.success_event),""]:[])])].join("\n");
  const reportSchema=shape({title:string(512),sections:array(shape({heading:string(512),body:text(12000)}),60,1)});
  checked(reportSchema,doc,"document");
  return ["# "+md(doc.title),"",...doc.sections.flatMap(s=>["## "+md(s.heading),"",md(s.body),""])].join("\n");
}
function exportContent(a) {
  if(a.kind==="plan")validatePlan(a.document);
  if(a.kind==="drafts")validateDraft(a.document);
  if((a.format==="csv"||a.format==="ics")&&a.kind!=="plan")fail("format_kind_mismatch","format");
  let value,extension,mime;
  if(a.format==="json"){value=JSON.stringify(canonical(a.document),null,2)+"\n";extension="json";mime="application/json";}
  else if(a.format==="csv"){value=planCSV(a.document);extension="csv";mime="text/csv";}
  else if(a.format==="ics"){value=planICS(a.document,a.exported_at);extension="ics";mime="text/calendar";}
  else {value=asMarkdown(a.kind,a.document);extension="md";mime="text/markdown";}
  const bytes=Buffer.from(value,"utf8"),sha=digest(bytes);
  return {artifact:{file_name:"content-"+a.kind+"-"+sha.slice(0,12)+"."+extension,
    media_type:mime,encoding:"base64",bytes:bytes.length,sha256:sha,content:bytes.toString("base64")},
    delivery:{tool:"files_write",arguments:{operation:"create",encoding:"base64"},
      content_from:"artifact.content",destination:"caller_selected_authorized_path",
      readback_tool:"files_read",expected_sha256:sha,write_performed:false},status:"export_bytes_prepared"};
}

const RUN=[makeBrand,auditContent,makePlan,draftContent,preflight,exportContent];
const OPERATIONS=new Map(DEFINITIONS.map((d,i)=>[d.name,{d,run:RUN[i]}]));
export function executeContent(name,args) {
  const entry=OPERATIONS.get(name);if(!entry)fail("unknown_operation","operation");
  const serialized=canonicalJSON(args);
  if(Buffer.byteLength(serialized)>FRAME_BYTES-1024)fail("input_too_large","$");
  checked(entry.d.inputSchema,args);
  const response={schema:SCHEMA_VERSION,operation:name,requirement_ids:entry.d.requirements,
    input_sha256:digest(serialized),evidence:"provided_data_only",result:entry.run(args)};
  const wire={jsonrpc:"2.0",id:Number.MAX_SAFE_INTEGER,result:{content:[{type:"text",text:JSON.stringify(response)}]}};
  if(Buffer.byteLength(JSON.stringify(wire))+1024>FRAME_BYTES)fail("result_too_large","$");
  return response;
}
// Derive the existing MCP SDK Zod shape from the same authoritative schema.
// The core's wrapped registrar still performs all its usual admission checks.
function zodSchema(z,s) {
  if(s.enum)return z.enum(s.enum);
  let v;
  if(s.type==="object") {
    v=z.object(Object.fromEntries(Object.entries(s.properties||{}).map(([k,p])=>{
      const member=zodSchema(z,p);return [k,(s.required||[]).includes(k)?member:member.optional()];
    })));
    return s.additionalProperties===false?v.strict():v.passthrough();
  }
  if(s.type==="array"){v=z.array(zodSchema(z,s.items));if(s.minItems!==undefined)v=v.min(s.minItems);if(s.maxItems!==undefined)v=v.max(s.maxItems);return v;}
  if(s.type==="boolean")return z.boolean();
  if(s.type==="string"){v=z.string();if(s.minLength!==undefined)v=v.min(s.minLength);if(s.maxLength!==undefined)v=v.max(s.maxLength);if(s.pattern)v=v.regex(new RegExp(s.pattern,"u"));return v;}
  v=z.number();if(s.type==="integer")v=v.int();
  if(s.minimum!==undefined)v=v.min(s.minimum);if(s.maximum!==undefined)v=v.max(s.maximum);
  return v;
}
export function registerContentPort(s,{z,jsonText,appToolMeta}) {
  for(const d of CONTENT_DESCRIPTORS) {
    s.registerTool(d.name,{title:d.title,description:d.description,inputSchema:zodSchema(z,d.inputSchema).shape,
      annotations:d.annotations,_meta:appToolMeta},async args=>{
      try{return jsonText(executeContent(d.name,args));}
      catch(error){
        const result=error instanceof ContentError?{ok:false,error:error.code,field:error.field}:{ok:false,error:"content_failed"};
        return {isError:true,content:[{type:"text",text:JSON.stringify(result)}]};
      }
    });
  }
}
