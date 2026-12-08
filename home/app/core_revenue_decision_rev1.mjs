/**
 * LUCH REV1 / F418, F421, F422, F423, F428, F433.
 * Deterministic economic analysis over supplied evidence only.
 */
import {
  str,pattern,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,instant,observed,executeSupplied,registerSupplied,fail
} from "./core_getcourse_supplied_data.mjs";

const MAX=1_000_000_000_000;
const amount=integer(0,MAX),currency=pattern(3,"^[A-Z]{3}$"),sourceRef=str(512);
const windowSchema=shape({start_at:stamp,end_at:stamp});
const evidence=en("confirmed","estimated","unknown");
const urgency=en("low","normal","high","critical");

const opportunity=shape({
  opportunity_id:id,title:str(300),currency,expected_benefit_minor:amount,execution_cost_minor:amount,
  confidence_bps:integer(0,10000),urgency,deadline:nullable(stamp),evidence_status:evidence,source_ref:sourceRef
});
const content=shape({content_id:id,revision:id,channel:id,published_at:stamp,source_ref:sourceRef});
const outcome=shape({
  outcome_id:id,kind:en("conversation","order","payment"),occurred_at:stamp,status:en("confirmed","estimated","unknown"),
  amount_minor:nullable(amount),currency:nullable(currency),source_ref:sourceRef
});
const attributionLink=shape({
  link_id:id,content_id:id,outcome_id:id,relation:en("explicit_id","model_estimate"),confidence_bps:integer(0,10000),source_ref:sourceRef
});
const lossItem=shape({
  item_id:id,kind:en("unpaid_order","missed_reply","unpaid_payout","unfulfilled_commitment"),title:str(300),
  amount_minor:amount,currency,due_at:stamp,status:en("open","resolved","unknown"),evidence_status:evidence,
  execution_cost_minor:amount,urgency,source_ref:sourceRef
});
const experimentGroup=shape({
  group_id:id,label:str(160),exposures:integer(0,MAX),successes:integer(0,MAX),
  revenue_minor:amount,cost_minor:amount,currency
});
const experimentRule=shape({
  metric:en("conversion_rate","revenue_per_exposure","net_value_per_exposure"),
  direction:en("higher","lower"),min_relative_delta_bps:integer(0,1_000_000),min_exposures:integer(1,MAX)
});
const briefItem=shape({
  item_id:id,kind:en("anomaly","result","opportunity"),title:str(300),evidence_status:evidence,severity:en("info","warning","critical"),
  expected_benefit_minor:amount,execution_cost_minor:amount,currency,next_action:str(500),source_ref:sourceRef
});
const ledgerEntry=shape({
  entry_id:id,kind:en("revenue","saving","cost","time_saved"),occurred_at:stamp,evidence_status:en("confirmed","estimated"),
  amount_minor:nullable(amount),currency:nullable(currency),minutes:nullable(integer(0,MAX)),source_ref:sourceRef
});

const definition=(name,title,description,requirements,inputSchema)=>({name,title,description,inputSchema,annotations:READ_ONLY,requirements});
const DEFINITIONS=[
  definition("revenue_money_opportunity_radar","Rank money opportunities",
    "Rank supplied real opportunities by exact expected benefit, execution cost, confidence and urgency within each currency. Advisory only.",
    ["F418"],shape({as_of:stamp,opportunities:list(opportunity,500,1)})),
  definition("revenue_content_outcome_map","Map content to commercial outcomes",
    "Map supplied content IDs to supplied conversation, order and payment outcomes; keep explicit links separate from modeled estimates.",
    ["F421"],shape({as_of:stamp,content:list(content,500,1),outcomes:list(outcome,2000),links:list(attributionLink,4000)})),
  definition("revenue_lost_money_radar","Rank lost-money items",
    "Rank supplied open unpaid orders, missed replies, unpaid payouts and commitments without collecting, contacting or mutating a provider.",
    ["F422"],shape({as_of:stamp,items:list(lossItem,1000,1)})),
  definition("revenue_experiment_review","Review a controlled experiment",
    "Compare supplied experiment groups using a caller-supplied descriptive decision rule. Does not launch, stop or alter an experiment.",
    ["F423"],shape({as_of:stamp,experiment_id:id,hypothesis:str(1000),window:windowSchema,
      groups:list(experimentGroup,20,2),decision_rule:experimentRule,constraints:list(str(500),50)})),
  definition("revenue_owner_priority_brief","Build a concise owner brief",
    "Prioritize supplied anomalies, confirmed results and opportunities into a bounded owner brief with explicit evidence and next action.",
    ["F428"],shape({as_of:stamp,max_items:integer(1,50),items:list(briefItem,1000,1)})),
  definition("execution_economic_result_ledger","Account for economic results",
    "Aggregate supplied confirmed and estimated revenue, savings, costs and saved time separately; never assigns a hidden monetary value to time.",
    ["F433"],shape({as_of:stamp,entries:list(ledgerEntry,5000,1)}))
];

export const REVENUE_REV1_DESCRIPTORS=DEFINITIONS.map(({requirements,...d})=>d);
export const REVENUE_REV1_REQUIREMENTS=Object.fromEntries(DEFINITIONS.map(d=>[d.name,d.requirements]));
export const REVENUE_REV1_NAMES=REVENUE_REV1_DESCRIPTORS.map(d=>d.name);
export const REVENUE_REV1_SKILLS=[
  {id:"luch-revenue-operations",tools:REVENUE_REV1_NAMES.slice(0,5),requirements:["F418","F421","F422","F423","F428"]},
  {id:"luch-execution-intelligence",tools:["execution_economic_result_ledger"],requirements:["F433"]}
];
export const REVENUE_REV1_INTENT_HINTS={
  "luch-revenue-operations":["money opportunity radar","owner priority brief"],
  "luch-execution-intelligence":["economic result ledger","учёт экономического результата"]
};

const urgencyRank={low:0,normal:1,high:2,critical:3};
const evidenceRank={unknown:0,estimated:1,confirmed:2};
function exactRatio(numerator, denominator) {
  const ratio = { numerator: String(numerator), denominator: String(denominator), decimal: null };
  if (denominator === 0) return ratio;

  const divisor = BigInt(denominator);
  const scaled = (BigInt(Math.abs(numerator)) * 1_000_000n + divisor / 2n) / divisor;
  const digits = scaled.toString().padStart(7, "0");
  const sign = numerator < 0 ? "-" : "";
  ratio.decimal = sign + digits.slice(0, -6) + "." + digits.slice(-6);
  return ratio;
}
function validWindow(w,asOf,field){
  const start=instant(w.start_at,field+".start_at"),end=instant(w.end_at,field+".end_at");
  if(start>=end)fail("invalid_window",field);if(end>asOf)fail("future_evidence",field+".end_at");return {start,end};
}
function exactExpectedNet(x){return BigInt(x.expected_benefit_minor)*BigInt(x.confidence_bps)-BigInt(x.execution_cost_minor)*10000n;}
const cmpBig=(a,b)=>a>b?-1:a<b?1:0;

function moneyRadar(args){
  const asOf=instant(args.as_of,"as_of");unique(args.opportunities,x=>x.opportunity_id,"opportunities");
  const byCurrency=new Map();
  args.opportunities.forEach((x,i)=>{
    const deadlineOverdue=x.deadline!==null&&instant(x.deadline,`opportunities[${i}].deadline`)<asOf;
    const numerator=exactExpectedNet(x),row={...x,deadline_overdue:deadlineOverdue,expected_net:{numerator:numerator.toString(),denominator:"10000"},automatic_action:false,_score:numerator};
    const list=byCurrency.get(x.currency)||[];list.push(row);byCurrency.set(x.currency,list);
  });
  const groups=[...byCurrency].sort(([a],[b])=>a.localeCompare(b)).map(([code,rows])=>({currency:code,items:rows.sort((a,b)=>cmpBig(a._score,b._score)||evidenceRank[b.evidence_status]-evidenceRank[a.evidence_status]||urgencyRank[b.urgency]-urgencyRank[a.urgency]||a.opportunity_id.localeCompare(b.opportunity_id)).map((x,rank)=>{const {_score,...r}=x;return {rank:rank+1,...r};})}));
  return {as_of:args.as_of,currency_groups:groups,cross_currency_ranking:false};
}

function contentOutcomeMap(args){
  const asOf=instant(args.as_of,"as_of");unique(args.content,x=>x.content_id,"content");unique(args.outcomes,x=>x.outcome_id,"outcomes");unique(args.links,x=>x.link_id,"links");
  const contents=new Map(args.content.map((x,i)=>(observed(x.published_at,asOf,`content[${i}].published_at`),[x.content_id,x])));
  const outcomes=new Map(args.outcomes.map((x,i)=>{
    observed(x.occurred_at,asOf,`outcomes[${i}].occurred_at`);
    if(x.kind==="payment"&&(x.amount_minor===null||x.currency===null))fail("missing_payment_amount",`outcomes[${i}]`);
    if(x.kind!=="payment"&&(x.amount_minor!==null||x.currency!==null))fail("unexpected_amount",`outcomes[${i}]`);
    return [x.outcome_id,x];
  }));
  const rows=args.links.map((l,i)=>{
    const c=contents.get(l.content_id),o=outcomes.get(l.outcome_id);if(!c)fail("unknown_content",`links[${i}].content_id`);if(!o)fail("unknown_outcome",`links[${i}].outcome_id`);
    if(instant(o.occurred_at,"outcome.occurred_at")<instant(c.published_at,"content.published_at"))fail("outcome_before_content",`links[${i}]`);
    return {...l,outcome_kind:o.kind,outcome_status:o.status,amount_minor:o.amount_minor,currency:o.currency,observed_relation:l.relation==="explicit_id"};
  });
  // Count each confirmed payment once. Keep modeled links for inspection,
  // but do not add their amount again if an explicit link already exists.
  const paymentBuckets=new Map();
  for(const row of rows)if(row.outcome_kind==="payment"&&row.outcome_status==="confirmed"){
    const bucket=row.relation==="explicit_id"?"observed":"modeled",key=bucket+"|"+row.outcome_id;
    const prior=paymentBuckets.get(key);paymentBuckets.set(key,prior?{...prior,link_count:prior.link_count+1}:{...row,bucket,link_count:1});
  }
  const totals={},ambiguous=[],modeledOverlap=[];
  for(const row of paymentBuckets.values()){
    totals[row.currency]??={observed_confirmed_revenue_minor:0,modeled_confirmed_revenue_minor:0};
    if(row.bucket==="modeled"&&paymentBuckets.has("observed|"+row.outcome_id))modeledOverlap.push(row.outcome_id);
    else totals[row.currency][row.bucket+"_confirmed_revenue_minor"]+=row.amount_minor;
    if(row.link_count>1)ambiguous.push({outcome_id:row.outcome_id,relation:row.relation,link_count:row.link_count});
  }
  return {as_of:args.as_of,links:rows,totals_by_currency:totals,ambiguous_multi_links:ambiguous,modeled_overlap_outcome_ids:modeledOverlap.sort(),identity_inference_performed:false};
}

function lostMoneyRadar(args){
  const asOf=instant(args.as_of,"as_of");unique(args.items,x=>x.item_id,"items");
  const groups=new Map();
  args.items.forEach((x,i)=>{
    const due=instant(x.due_at,`items[${i}].due_at`);if(x.status!=="open")return;
    const net=BigInt(x.amount_minor)-BigInt(x.execution_cost_minor),row={...x,overdue:due<asOf,net_value_minor:net.toString(),automatic_action:false,_net:net};
    const list=groups.get(x.currency)||[];list.push(row);groups.set(x.currency,list);
  });
  return {as_of:args.as_of,currency_groups:[...groups].sort(([a],[b])=>a.localeCompare(b)).map(([code,items])=>({currency:code,items:items.sort((a,b)=>Number(b.overdue)-Number(a.overdue)||evidenceRank[b.evidence_status]-evidenceRank[a.evidence_status]||urgencyRank[b.urgency]-urgencyRank[a.urgency]||cmpBig(a._net,b._net)).map((x,rank)=>{const {_net,...r}=x;return {rank:rank+1,...r};})})),external_action:"none"};
}

function metricParts(group,metric){
  if(metric==="conversion_rate")return [group.successes,group.exposures];
  if(metric==="revenue_per_exposure")return [group.revenue_minor,group.exposures];
  return [group.revenue_minor-group.cost_minor,group.exposures];
}
function experimentReview(args){
  const asOf=instant(args.as_of,"as_of");validWindow(args.window,asOf,"window");unique(args.groups,x=>x.group_id,"groups");
  const currencies=new Set(args.groups.map(x=>x.currency));if(currencies.size!==1)fail("currency_mismatch","groups");
  for(const [i,g] of args.groups.entries())if(g.successes>g.exposures)fail("impossible_metric",`groups[${i}].successes`);
  const base=args.groups[0],bp=metricParts(base,args.decision_rule.metric),rows=args.groups.map((g,index)=>{
    const p=metricParts(g,args.decision_rule.metric),enough=g.exposures>=args.decision_rule.min_exposures&&base.exposures>=args.decision_rule.min_exposures;
    let relative=null,ruleMet=false;
    if(index>0&&enough&&bp[0]!==0&&p[1]!==0&&bp[1]!==0){
      const deltaNum=BigInt(p[0])*BigInt(bp[1])-BigInt(bp[0])*BigInt(p[1]);
      const relativeNum=deltaNum*10000n,relativeDen=BigInt(Math.abs(bp[0]))*BigInt(p[1]);
      relative={numerator:relativeNum.toString(),denominator:relativeDen.toString()};
      const threshold=BigInt(args.decision_rule.min_relative_delta_bps)*relativeDen;
      ruleMet=args.decision_rule.direction==="higher"?relativeNum>=threshold:relativeNum<=-threshold;
    }
    return {group_id:g.group_id,label:g.label,metric:exactRatio(p[0],p[1]),enough_exposure:enough,relative_to_baseline_bps:relative,rule_met:index===0?null:ruleMet};
  });
  return {as_of:args.as_of,experiment_id:args.experiment_id,hypothesis:args.hypothesis,currency:args.groups[0].currency,baseline_group_id:base.group_id,groups:rows,constraints:args.constraints,decision_candidates:rows.filter(x=>x.rule_met===true).map(x=>x.group_id),statistical_significance_claimed:false,experiment_action:"none"};
}

function ownerBrief(args){
  instant(args.as_of,"as_of");unique(args.items,x=>x.item_id,"items");
  const rows=args.items.map(x=>({...x,net_value_minor:String(BigInt(x.expected_benefit_minor)-BigInt(x.execution_cost_minor)),_net:BigInt(x.expected_benefit_minor)-BigInt(x.execution_cost_minor)}));
  // Evidence and severity are comparable across currencies; raw monetary
  // amounts are not. Currency code is a deterministic non-value grouping.
  rows.sort((a,b)=>evidenceRank[b.evidence_status]-evidenceRank[a.evidence_status]||({info:0,warning:1,critical:2}[b.severity]-{info:0,warning:1,critical:2}[a.severity])||a.currency.localeCompare(b.currency)||cmpBig(a._net,b._net)||a.item_id.localeCompare(b.item_id));
  return {as_of:args.as_of,items:rows.slice(0,args.max_items).map(x=>{const {_net,...r}=x;return r;}),omitted_count:Math.max(0,rows.length-args.max_items),cross_currency_value_comparison:false,actions_executed:0};
}

function economicLedger(args){
  const asOf=instant(args.as_of,"as_of");unique(args.entries,x=>x.entry_id,"entries");const money={},time={confirmed_minutes:0,estimated_minutes:0};
  args.entries.forEach((x,i)=>{
    observed(x.occurred_at,asOf,`entries[${i}].occurred_at`);
    if(x.kind==="time_saved"){
      if(x.minutes===null||x.amount_minor!==null||x.currency!==null)fail("invalid_time_entry",`entries[${i}]`);
      time[x.evidence_status+"_minutes"]+=x.minutes;return;
    }
    if(x.amount_minor===null||x.currency===null||x.minutes!==null)fail("invalid_money_entry",`entries[${i}]`);
    money[x.currency]??={confirmed:{revenue_minor:0,saving_minor:0,cost_minor:0,net_minor:0},estimated:{revenue_minor:0,saving_minor:0,cost_minor:0,net_minor:0}};
    const b=money[x.currency][x.evidence_status],key=x.kind+"_minor";b[key]+=x.amount_minor;b.net_minor+=(x.kind==="cost"?-1:1)*x.amount_minor;
  });
  return {as_of:args.as_of,by_currency:money,time_saved:time,time_monetized:false};
}

const HANDLERS={
  revenue_money_opportunity_radar:moneyRadar,
  revenue_content_outcome_map:contentOutcomeMap,
  revenue_lost_money_radar:lostMoneyRadar,
  revenue_experiment_review:experimentReview,
  revenue_owner_priority_brief:ownerBrief,
  execution_economic_result_ledger:economicLedger
};
export const executeRevenueREV1=(name,args)=>executeSupplied(REVENUE_REV1_DESCRIPTORS,HANDLERS,name,args);
export const registerRevenueREV1Port=(s,deps)=>registerSupplied(REVENUE_REV1_DESCRIPTORS,executeRevenueREV1,s,deps);

