// F368/F380: deterministic analysis of supplied, aggregate school metrics.
// No provider calls, message sends, audience selection, identity inference or writes.
const str=(max=160)=>({type:"string",minLength:1,maxLength:max});
const id={...str(80),pattern:"^[A-Za-z0-9_-]+$"};
const date={...str(10),pattern:"^\\d{4}-\\d{2}-\\d{2}$"};
const count={type:"integer",minimum:0,maximum:1_000_000_000};
const nullable=x=>({anyOf:[x,{type:"null"}]});
const list=(items,max,min=0)=>({type:"array",items,minItems:min,maxItems:max});
const shape=(properties,required=Object.keys(properties))=>({type:"object",properties,required,additionalProperties:false});
const period=shape({start:date,end_exclusive:date});
const stage=shape({id,label:str(),members:nullable(count)});
const funnel=shape({source_id:id,definition_id:id,window:period,stages:list(stage,50,2)});
const mailing=shape({
  source_id:id,campaign_id:id,window:period,definition_id:id,
  targeted:nullable(count),attempted:nullable(count),delivered:nullable(count),failed:nullable(count),
  unsubscribed:nullable(count),matched_registered:nullable(count),matched_purchased:nullable(count),
  attribution_method:{type:"string",enum:["explicit_recipient_link","not_configured"]},
  error_groups:list(shape({code:id,recipients:count}),100)
},["source_id","campaign_id","window","definition_id","targeted","attempted","delivered","failed",
  "unsubscribed","matched_registered","matched_purchased","attribution_method"]);
const annotations={readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const GETCOURSE_DIAGNOSTICS_DESCRIPTORS=[
  {name:"getcourse_funnel_diagnostics",title:"Analyze school funnel bottlenecks",
    description:"Analyze supplied nested-cohort stage counts; compare an equivalent previous period, find largest observed losses, mark missing data. No provider access or changes.",
    inputSchema:shape({current:funnel,baseline:funnel},["current"]),annotations},
  {name:"getcourse_mailing_diagnostics",title:"Analyze school mailing outcomes",
    description:"Analyze supplied distinct-recipient reach, delivery, failure, opt-out and explicitly linked registration/purchase counts. No sending, targeting or causal attribution.",
    inputSchema:shape({current:mailing,baseline:mailing},["current"]),annotations}
];
export const GETCOURSE_DIAGNOSTICS_NAMES=GETCOURSE_DIAGNOSTICS_DESCRIPTORS.map(d=>d.name);
export const GETCOURSE_DIAGNOSTICS_REQUIREMENTS={
  getcourse_funnel_diagnostics:["F368"],getcourse_mailing_diagnostics:["F380"]
};
export const GETCOURSE_DIAGNOSTICS_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",requirements:["F368","F380"]};
class InputError extends Error{constructor(code,field){super(code);this.code=code;this.field=field;}}
const fail=(code,field)=>{throw new InputError(code,field);};
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
function validate(s,v,p="$"){
  if(s.anyOf){for(const x of s.anyOf){try{validate(x,v,p);return;}catch(e){if(!(e instanceof InputError))throw e;}}fail("invalid_argument",p);}
  if(s.enum){if(!s.enum.includes(v))fail("invalid_argument",p);return;}
  switch(s.type){
    case "null":if(v!==null)fail("invalid_argument",p);return;
    case "string":if(typeof v!=="string"||!v.trim()||v.length>s.maxLength||/[\u0000-\u001f]/u.test(v)||(s.pattern&&!new RegExp(s.pattern,"u").test(v)))fail("invalid_argument",p);return;
    case "integer":if(!Number.isSafeInteger(v)||v<s.minimum||v>s.maximum)fail("invalid_argument",p);return;
    case "object":
      if(!obj(v))fail("invalid_argument",p);
      for(const k of Object.keys(v))if(!own(s.properties,k))fail("unknown_argument",p);
      for(const k of s.required)if(!own(v,k))fail("missing_argument",p+"."+k);
      for(const k of Object.keys(s.properties))if(own(v,k))validate(s.properties[k],v[k],p+"."+k);
      return;
    case "array":
      if(!Array.isArray(v)||v.length<s.minItems||v.length>s.maxItems)fail("invalid_argument",p);
      v.forEach((x,i)=>validate(s.items,x,p+"["+i+"]"));return;
    default:fail("invalid_schema",p);
  }
}
function day(value,field){
  const parsed=Date.parse(value+"T00:00:00Z");
  if(value.startsWith("0000")||!Number.isFinite(parsed)||new Date(parsed).toISOString().slice(0,10)!==value)fail("invalid_date",field);
  return parsed;
}
function dates(w,p){
  const a=day(w.start,p+".start"),b=day(w.end_exclusive,p+".end_exclusive");
  if(b<=a)fail("invalid_window",p);return {a,b,duration:b-a};
}
function comparable(current,baseline){
  const a=dates(current.window,"current.window");
  if(!baseline)return {comparable:false,reason:"baseline_not_supplied"};
  const b=dates(baseline.window,"baseline.window");
  if(current.definition_id!==baseline.definition_id)return {comparable:false,reason:"different_metric_definition"};
  if(b.b>a.a||a.duration!==b.duration)return {comparable:false,reason:"periods_overlap_or_differ_in_length"};
  return {comparable:true,reason:null};
}
const rate=(n,d)=>n===null||d===null||d===0?null:n/d;
const diff=(a,b)=>a===null||b===null?null:a-b;
function unique(items,key,p){
  const seen=new Set();for(const x of items){const k=key(x);if(seen.has(k))fail("duplicate_id",p);seen.add(k);}
}
function funnelMetrics(f,p){
  dates(f.window,p+".window");
  unique(f.stages,x=>x.id,p+".stages");
  let prev=null;
  for(const s of f.stages){
    if(s.members===null)continue;
    if(prev!==null&&s.members>prev)fail("non_nested_cohort",p+".stages."+s.id);
    prev=s.members;
  }
  const transitions=f.stages.slice(1).map((s,i)=>{
    const from=f.stages[i],conversion=rate(s.members,from.members);
    return {from:from.id,to:s.id,from_members:from.members,to_members:s.members,
      lost_members:diff(from.members,s.members),conversion,
      loss_rate:conversion===null?null:1-conversion,
      evidence:from.members===null||s.members===null?"missing_counts":from.members===0?"zero_base":"observed"};
  });
  const known=transitions.filter(t=>t.loss_rate!==null&&t.lost_members>0);
  const maxRate=known.length?Math.max(...known.map(t=>t.loss_rate)):null;
  const maxCount=known.length?Math.max(...known.map(t=>t.lost_members)):null;
  return {source_id:f.source_id,definition_id:f.definition_id,window:f.window,stages:f.stages,transitions,
    overall_conversion:rate(f.stages.at(-1).members,f.stages[0].members),
    missing_stage_ids:f.stages.filter(s=>s.members===null).map(s=>s.id),
    largest_observed_rate_losses:known.filter(t=>t.loss_rate===maxRate).map(t=>({from:t.from,to:t.to,loss_rate:t.loss_rate})),
    largest_observed_count_losses:known.filter(t=>t.lost_members===maxCount).map(t=>({from:t.from,to:t.to,lost_members:t.lost_members}))};
}
function funnelReport({current,baseline}){
  const c=funnelMetrics(current,"current"),b=baseline?funnelMetrics(baseline,"baseline"):null;
  let comparison=comparable(current,baseline);
  if(comparison.comparable&&JSON.stringify(current.stages.map(s=>s.id))!==JSON.stringify(baseline.stages.map(s=>s.id)))
    comparison={comparable:false,reason:"different_stage_sequence"};
  if(comparison.comparable)comparison={...comparison,
    overall_conversion_change_pp:diff(c.overall_conversion,b.overall_conversion)===null?null:100*diff(c.overall_conversion,b.overall_conversion),
    transitions:c.transitions.map((t,i)=>({from:t.from,to:t.to,
      lost_members_change:diff(t.lost_members,b.transitions[i].lost_members),
      conversion_change_pp:diff(t.conversion,b.transitions[i].conversion)===null?null:100*diff(t.conversion,b.transitions[i].conversion)}))};
  return {current:c,baseline:b,comparison,assumptions:["Counts are distinct members of the same nested cohort supplied by caller.",
    "A lost member is an observed stage difference, not a diagnosed cause. Investigate the listed transitions before changing a funnel."]};
}
function subset(a,b,p){if(a!==null&&b!==null&&a>b)fail("inconsistent_recipient_counts",p);}
function mailingMetrics(m,p){
  dates(m.window,p+".window");
  subset(m.attempted,m.targeted,p+".attempted");
  subset(m.delivered,m.attempted,p+".delivered");
  subset(m.failed,m.attempted,p+".failed");
  subset(m.delivered,m.targeted,p+".delivered");
  subset(m.failed,m.targeted,p+".failed");
  if(m.delivered!==null&&m.failed!==null){
    subset(m.delivered+m.failed,m.attempted,p+".failed");
    subset(m.delivered+m.failed,m.targeted,p+".failed");
  }
  for(const k of ["unsubscribed","matched_registered","matched_purchased"]){
    subset(m[k],m.delivered,p+"."+k);
    subset(m[k],m.attempted,p+"."+k);
    subset(m[k],m.targeted,p+"."+k);
  }
  if(m.attribution_method==="not_configured"&&(m.matched_registered!==null||m.matched_purchased!==null))fail("attribution_not_configured",p+".attribution_method");
  const errors=m.error_groups??null;
  if(errors!==null){
    unique(errors,x=>x.code,p+".error_groups");
    const total=errors.reduce((s,x)=>s+x.recipients,0);
    // Error groups are disjoint subsets of failed, never of delivered.
    // A missing failed count does not make the remaining recipient bound unknown
    // when an upstream cohort and delivered count are both known.
    if([m.failed,m.attempted,m.targeted,diff(m.attempted,m.delivered),diff(m.targeted,m.delivered)]
      .some(n=>n!==null&&total>n))fail("inconsistent_error_groups",p+".error_groups");
  }
  const metrics={reach_rate:rate(m.attempted,m.targeted),delivery_rate:rate(m.delivered,m.attempted),
    failure_rate:rate(m.failed,m.attempted),opt_out_rate:rate(m.unsubscribed,m.delivered),
    observed_registration_rate:rate(m.matched_registered,m.delivered),
    observed_purchase_rate:rate(m.matched_purchased,m.delivered)};
  return {source_id:m.source_id,campaign_id:m.campaign_id,definition_id:m.definition_id,window:m.window,
    attribution_method:m.attribution_method,counts:Object.fromEntries(["targeted","attempted","delivered","failed","unsubscribed","matched_registered","matched_purchased"].map(k=>[k,m[k]])),
    rates:metrics,unclassified_attempted:m.attempted===null||m.delivered===null||m.failed===null?null:m.attempted-m.delivered-m.failed,
    error_groups:errors===null?null:[...errors].sort((a,b)=>b.recipients-a.recipients||a.code.localeCompare(b.code,"en")),
    undefined_rates:Object.keys(metrics).filter(k=>metrics[k]===null)};
}
function mailingReport({current,baseline}){
  const c=mailingMetrics(current,"current"),b=baseline?mailingMetrics(baseline,"baseline"):null;
  let comparison=comparable(current,baseline);
  if(comparison.comparable){
    const rates={};
    for(const k of Object.keys(c.rates)){
      const matched=k.startsWith("observed_");
      const d=matched&&c.attribution_method!==b.attribution_method?null:diff(c.rates[k],b.rates[k]);
      rates[k]=d===null?null:d*100;
    }
    comparison={...comparison,rate_changes_pp:rates};
  }
  return {current:c,baseline:b,comparison,assumptions:["Counts are distinct recipients within the supplied reporting window. Delivered and failed groups are disjoint; error groups are disjoint subsets of failed.",
    "Registration/purchase rates describe explicitly linked observed recipients, not causal uplift or incremental revenue. Missing values are not zero."]};
}
export function executeGetcourseDiagnostics(name,args){
  const d=GETCOURSE_DIAGNOSTICS_DESCRIPTORS.find(x=>x.name===name);
  if(!d)return {ok:false,error:"unknown_getcourse_diagnostics_tool"};
  try{
    validate(d.inputSchema,args);
    const result=name==="getcourse_funnel_diagnostics"?funnelReport(args):mailingReport(args);
    return {ok:true,evidence:"provided_data_only",provider_action:"none",result};
  }catch(e){if(e instanceof InputError)return {ok:false,error:e.code,field:e.field};throw e;}
}
function zodSchema(z,s){
  if(s.anyOf)return z.union(s.anyOf.map(p=>zodSchema(z,p)));
  if(s.enum)return z.enum(s.enum);
  if(s.type==="null")return z.null();
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const v=zodSchema(z,p);return [k,s.required.includes(k)?v:v.optional()];}))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);return s.pattern?v.regex(new RegExp(s.pattern,"u")):v;}
  return z.number().int().min(s.minimum).max(s.maximum);
}
export function registerGetcourseDiagnosticsPort(s,{z,jsonText,appToolMeta}){
  for(const d of GETCOURSE_DIAGNOSTICS_DESCRIPTORS)s.registerTool(d.name,{title:d.title,description:d.description,
    inputSchema:zodSchema(z,d.inputSchema).shape,annotations:d.annotations,_meta:appToolMeta},async args=>{
    const result=executeGetcourseDiagnostics(d.name,args);
    return result.ok?jsonText(result):{isError:true,content:[{type:"text",text:JSON.stringify(result)}]};
  });
}
