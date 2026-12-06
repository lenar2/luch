/**
 * LUCH E4 / F339–341: offline commercial quote configuration, arithmetic,
 * supplied-policy checks and editable draft. No CRM/GetCourse/provider I/O,
 * price change, offer/order creation, dispatch, signature or legal execution.
 * The existing Core registrar owns all permissions.
 */
import {createHash} from "node:crypto";

/** @typedef {string|number} DecimalInput */
/** @typedef {{source_id:string,verification?:"caller_verified"|"unverified",observed_on?:string|null}} Evidence */
/** @typedef {{from:string,through:string|null}} Validity */
/** @typedef {{currency:string,decimal_places:number,mode:"half_up"|"half_even"|"down"|"up",scope:"per_line"}} RoundingRule */
/** @typedef {{price_id:string,amount?:DecimalInput|null,currency?:string|null,evidence?:Evidence|null,validity?:Validity|null,tax?:object|null,cost?:object|null}} PriceRecord */
/** @typedef {{line_id:string,item_id?:string|null,price_id?:string|null,quantity?:DecimalInput|null,required_features?:string[],required_attributes?:{key:string,value:string}[],discount?:{kind:"none"|"fraction"|"fixed_line_amount",value?:DecimalInput|null,currency?:string|null}|null,authorization_id?:string|null}} QuoteLine */

const SCHEMA="luch.crm.quote.v1", UNIT=1000000n, SCALE=6, DAY=86400000, FRAME_BYTES=512*1024;
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const object=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
const digest=v=>createHash("sha256").update(v).digest("hex");
const cmp=(a,b)=>a<b?-1:a>b?1:0;
const uniq=xs=>[...new Set(xs)];
const str=(max=160)=>({type:"string",minLength:1,maxLength:max});
const pattern=(max,p)=>({...str(max),pattern:p});
const en=(...values)=>({type:"string",enum:values});
const integer=(min,max)=>({type:"integer",minimum:min,maximum:max});
const array=(items,max,min=0)=>({type:"array",items,minItems:min,maxItems:max});
const shape=(properties,required=Object.keys(properties))=>({type:"object",properties,required,additionalProperties:false});
const nullable=s=>({anyOf:[s,{type:"null"}]});
const bool={type:"boolean"};
const date=pattern(10,"^\\d{4}-\\d{2}-\\d{2}$"),currency=pattern(3,"^[A-Za-z]{3}$");
const amount={anyOf:[pattern(25,"^(?:0|[1-9][0-9]{0,17})(?:\\.[0-9]{1,6})?$"),{type:"number",minimum:0,maximum:Number.MAX_SAFE_INTEGER}]};
const fraction={anyOf:[pattern(8,"^(?:0(?:\\.[0-9]{1,6})?|1(?:\\.0{1,6})?)$"),{type:"number",minimum:0,maximum:1}]};
const evidenceSchema=shape({source_id:str(240),verification:en("caller_verified","unverified"),observed_on:nullable(date)},["source_id"]);
const validitySchema=shape({from:date,through:nullable(date)});
const attrKey=pattern(80,"^[A-Za-z][A-Za-z0-9_-]{0,79}$");
const attribute=shape({key:attrKey,value:str(512)});
const taxSchema=shape({mode:en("exclusive","inclusive","exempt"),rate:nullable(fraction),
  evidence:nullable(evidenceSchema),validity:nullable(validitySchema)},[]);
const costSchema=shape({unit_amount:nullable(amount),currency:nullable(currency),basis:en("net_excluding_tax"),
  evidence:nullable(evidenceSchema),validity:nullable(validitySchema)},[]);
const priceSchema=shape({price_id:str(),amount:nullable(amount),currency:nullable(currency),
  evidence:nullable(evidenceSchema),validity:nullable(validitySchema),tax:nullable(taxSchema),cost:nullable(costSchema)},["price_id"]);
const itemSchema=shape({item_id:str(),name:nullable(str(512)),unit:nullable(str(80)),features:array(str(240),100),
  attributes:array(attribute,80),requires_item_ids:array(str(),60),excludes_item_ids:array(str(),60),
  quantity_rules:shape({min:amount,max:amount,step:amount},[]),discountable:bool,
  evidence:nullable(evidenceSchema),prices:array(priceSchema,40)},["item_id","prices"]);
const catalogSchema=shape({catalog_id:str(),evidence:nullable(evidenceSchema),items:array(itemSchema,400)},["catalog_id","items"]);
const discountSchema=shape({kind:en("none","fraction","fixed_line_amount"),value:nullable(amount),currency:nullable(currency)},["kind"]);
const lineSchema=shape({line_id:str(),item_id:nullable(str()),price_id:nullable(str()),quantity:nullable(amount),
  required_features:array(str(240),100),required_attributes:array(attribute,80),discount:nullable(discountSchema),
  authorization_id:nullable(str())},["line_id"]);
const scope=en("all_items","listed_items");
const roundingSchema=shape({currency,decimal_places:integer(0,6),mode:en("half_up","half_even","down","up"),scope:en("per_line")});
const discountPolicy=shape({policy_id:str(),evidence:nullable(evidenceSchema),validity:nullable(validitySchema),
  allowed:bool,scope,item_ids:array(str(),400),max_fraction:nullable(fraction),
  authority_mode:en("no_separate_approval","approval_required","approval_above_fraction"),
  approval_above_fraction:nullable(fraction),
  item_limits:array(shape({item_id:str(),allowed:bool,max_fraction:nullable(fraction)},["item_id"]),400)},["policy_id"]);
const marginPolicy=shape({policy_id:str(),evidence:nullable(evidenceSchema),validity:nullable(validitySchema),
  minimum_fraction:nullable(fraction),scope:en("each_line","quote_total","both")},["policy_id"]);
const approvalSchema=shape({authorization_id:str(),requester_ref:nullable(str()),quote_id:nullable(str()),
  evidence:nullable(evidenceSchema),validity:nullable(validitySchema),scope,item_ids:array(str(),400),
  max_fraction:nullable(fraction)},["authorization_id"]);
const rulesSchema=shape({currency_rounding:array(roundingSchema,80),evidence_max_age_days:integer(0,36500),
  discount_policy:nullable(discountPolicy),margin_policy:nullable(marginPolicy)},[]);
const fieldSchema=shape({key:attrKey,value:nullable(str(3000)),evidence:nullable(evidenceSchema)},["key"]);
const partySchema=shape({role:en("seller","buyer"),record_id:str(),evidence:nullable(evidenceSchema),
  validity:nullable(validitySchema),fields:array(fieldSchema,100)},["role","record_id","fields"]);
const templateSchema=shape({template_id:str(),version:str(120),kind:en("commercial_quote","estimate"),
  body:nullable(str(20000)),expected_sha256:nullable(pattern(64,"^[0-9a-f]{64}$")),
  evidence:nullable(evidenceSchema),validity:nullable(validitySchema),required_fields:array(pattern(160,"^[A-Za-z][A-Za-z0-9_.-]*$"),100)},
  ["template_id","version","kind"]);
const inputSchema=shape({quote_id:str(),as_of:date,expires_on:nullable(date),currency:nullable(currency),requester_ref:nullable(str()),
  catalog:catalogSchema,lines:array(lineSchema,200,1),rules:rulesSchema,authorization_records:array(approvalSchema,200),
  template:nullable(templateSchema),requisites:array(partySchema,2),quote_fields:array(fieldSchema,100),
  export_format:en("json","csv","markdown")},["quote_id","as_of","catalog","lines","rules"]);
const annotations={readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const CRM_QUOTE_DESCRIPTORS=[
  {name:"crm_quote_calculate",title:"Configure and calculate a supplied-catalog quote",
    description:"Exact supplied item/attribute/feature and price selection, currency, inclusive/exclusive/exempt tax, explicit per-line rounding and expiry. No inferred price, FX or product substitution.",
    inputSchema,annotations},
  {name:"crm_quote_policy_check",title:"Check supplied discount and minimum-margin rules",
    description:"Check requested line discount against supplied policy, scope/limits and matching approval record, and direct net-cost margin against caller threshold. No live authority or price change claimed.",
    inputSchema,annotations},
  {name:"crm_quote_draft",title:"Prepare an editable commercial quote draft",
    description:"Use supplied price calculation, caller policy and specified quote/estimate template with verified-supplied requisite fields. Unresolved data stays explicit. Export JSON/CSV/Markdown; never dispatch, sign or execute.",
    inputSchema,annotations}
];
export const CRM_QUOTE_NAMES=CRM_QUOTE_DESCRIPTORS.map(d=>d.name);
export const CRM_QUOTE_REQUIREMENTS={crm_quote_calculate:["F339"],crm_quote_draft:["F340"],crm_quote_policy_check:["F341"]};
export const CRM_QUOTE_SKILL={id:"luch-crm-intelligence",tool_prefix:"crm_",requirements:["F339","F340","F341"]};

class QuoteError extends Error{constructor(code,field){super(code);this.code=code;this.field=field;}}
function fail(code,field){throw new QuoteError("crm_quote_"+code,field);}
function checked(s,v,field="$"){
  if(s.anyOf){for(const x of s.anyOf){try{checked(x,v,field);return;}catch(e){if(!(e instanceof QuoteError))throw e;}}fail("invalid_argument",field);}
  if(s.enum&&!s.enum.includes(v))fail("invalid_argument",field);
  switch(s.type){
    case "null":if(v!==null)fail("invalid_argument",field);break;
    case "object":
      if(!object(v))fail("invalid_argument",field);
      for(const k of s.required)if(!own(v,k))fail("missing_argument",field+"."+k);
      if(Object.keys(v).some(k=>!own(s.properties,k)))fail("unknown_argument",field);
      for(const k of Object.keys(s.properties))if(own(v,k))checked(s.properties[k],v[k],field+"."+k);break;
    case "array":
      if(!Array.isArray(v)||v.length<s.minItems||v.length>s.maxItems)fail("invalid_argument",field);
      v.forEach((x,i)=>checked(s.items,x,field+"["+i+"]"));break;
    case "string":
      if(typeof v!=="string"||!v.trim()||v.length>s.maxLength||/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/u.test(v)||
        (s.pattern&&!new RegExp(s.pattern,"u").test(v)))fail("invalid_argument",field);break;
    case "integer":case "number":
      if(typeof v!=="number"||!Number.isFinite(v)||(s.type==="integer"&&!Number.isSafeInteger(v))||v<s.minimum||v>s.maximum)
        fail("invalid_argument",field);break;
    case "boolean":if(typeof v!=="boolean")fail("invalid_argument",field);break;
    default:fail("invalid_schema",field);
  }
}
function canonical(v,depth=0){
  if(depth>32)fail("input_depth","$");
  if(v===null||typeof v==="string"||typeof v==="boolean"||Number.isFinite(v))return v;
  if(Array.isArray(v))return v.map(x=>canonical(x,depth+1));
  if(object(v)&&(Object.getPrototypeOf(v)===Object.prototype||Object.getPrototypeOf(v)===null))
    return Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k],depth+1)]));
  fail("invalid_json","$");
}
const json=v=>JSON.stringify(canonical(v));
function unique(items,key,field){
  const seen=new Set();for(const x of items){const k=key(x);if(seen.has(k))fail("duplicate_record",field);seen.add(k);}
}
function day(v,field){
  if(v==null)return null;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(v)||v.startsWith("0000"))fail("invalid_date",field);
  const n=Date.parse(v+"T00:00:00Z");
  if(!Number.isFinite(n)||new Date(n).toISOString().slice(0,10)!==v)fail("invalid_date",field);
  return n/DAY;
}
function fixed(v,field,isFraction=false){
  if(v==null)return null;const s=typeof v==="number"?String(v):v;
  if(!/^(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,6})?$/.test(s))fail("decimal_precision",field);
  const [whole,f=""]=s.split("."),n=BigInt(whole)*UNIT+BigInt(f.padEnd(SCALE,"0"));
  if(isFraction&&n>UNIT)fail("invalid_fraction",field);return n;
}
function fmt(n,places){
  if(n==null)return null;
  const neg=n<0n,s=(neg?-n:n).toString().padStart(places+1,"0");
  return (neg?"-":"")+(places?s.slice(0,-places)+"."+s.slice(-places):s);
}
const fmtFixed=n=>fmt(n,SCALE);
const code=v=>v==null?null:v.toUpperCase();
const Rat=(n,d=UNIT)=>({n,d});
const compareRat=(a,b)=>cmp(a.n*b.d,b.n*a.d);
const product=(a,b)=>Rat(a.n*b.n,a.d*b.d);
const sum=xs=>xs.reduce((a,b)=>a+b,0n);
function roundRatio(n,d,mode){
  const q=n/d,r=n%d;if(r===0n||mode==="down")return q;
  if(mode==="up")return q+1n;
  if(r*2n>d||(r*2n===d&&(mode==="half_up"||mode==="half_even"&&q%2n===1n)))return q+1n;
  return q;
}
const minor=(r,rule)=>roundRatio(r.n*10n**BigInt(rule.decimal_places),r.d,rule.mode);
const exact=r=>r?{numerator:r.n.toString(),denominator:r.d.toString()}:null;
function ratioReport(r){
  if(!r)return null;
  const abs=r.n<0n?-r.n:r.n,n=abs*UNIT/r.d;
  return {exact:exact(r),fraction_display_truncated:fmt(r.n<0n?-n:n,SCALE)};
}
const mark=(issues,code,status="unknown")=>issues.push({code,status});
const addSourceIssues=(issues,record,prefix)=>record.issues.forEach(i=>mark(issues,prefix+"_"+i.code,i.status));
const failed=issues=>issues.some(x=>x.status==="fail");
function sourceCheck(ev,validity,ctx,needsValidity=false){
  const issues=[];
  if(!ev){mark(issues,"source_evidence_missing");}
  else {
    if(ev.verification!=="caller_verified")mark(issues,"caller_verification_not_supplied");
    const observed=day(ev.observed_on,"evidence.observed_on");
    if(observed===null)mark(issues,"observation_date_missing");
    else if(observed>ctx.today)mark(issues,"observation_after_as_of","fail");
    else if(ctx.maxAge!==undefined&&ctx.today-observed>ctx.maxAge)mark(issues,"source_older_than_caller_rule","fail");
  }
  let validityStatus="not_supplied";
  if(validity){
    const from=day(validity.from,"validity.from"),through=day(validity.through,"validity.through");
    if(through!==null&&through<from){validityStatus="invalid";mark(issues,"invalid_validity_interval","fail");}
    else if(from>ctx.today){validityStatus="future";mark(issues,"not_yet_valid","fail");}
    else if(through!==null&&through<ctx.today){validityStatus="expired";mark(issues,"expired","fail");}
    else validityStatus=through===null?"caller_open_ended":"within_supplied_interval";
  }else if(needsValidity)mark(issues,"validity_not_supplied");
  return {status:issues.length?"source_evidence_incomplete_or_conflicting":"caller_verified_supplied_record",
    source_id:ev?.source_id??null,observed_on:ev?.observed_on??null,verification:ev?.verification??null,
    independent_verification:false,validity:validity??null,validity_status:validityStatus,issues};
}
function prepare(a){
  const today=day(a.as_of,"as_of"),rules=a.rules;
  day(a.expires_on,"expires_on");
  unique(a.catalog.items,i=>i.item_id,"catalog.items.item_id");unique(a.lines,l=>l.line_id,"lines.line_id");
  for(const i of a.catalog.items){
    unique(i.prices,p=>p.price_id,"catalog.prices.price_id");unique(i.attributes||[],v=>v.key,"catalog.attributes.key");
    unique(i.features||[],v=>v,"catalog.features");unique(i.requires_item_ids||[],v=>v,"catalog.requires_item_ids");
    unique(i.excludes_item_ids||[],v=>v,"catalog.excludes_item_ids");
  }
  for(const l of a.lines){unique(l.required_attributes||[],v=>v.key,"lines.required_attributes.key");unique(l.required_features||[],v=>v,"lines.required_features");}
  unique(rules.currency_rounding||[],r=>code(r.currency),"rules.currency_rounding.currency");
  unique(rules.discount_policy?.item_limits||[],r=>r.item_id,"rules.discount_policy.item_limits");
  unique(a.authorization_records||[],r=>r.authorization_id,"authorization_records.authorization_id");
  unique(a.requisites||[],r=>r.role,"requisites.role");unique(a.quote_fields||[],f=>f.key,"quote_fields.key");
  for(const p of a.requisites||[])unique(p.fields,f=>f.key,"requisites.fields.key");
  unique(a.template?.required_fields||[],k=>k,"template.required_fields");
  const ctx={a,today,maxAge:rules.evidence_max_age_days,quoteCurrency:code(a.currency),items:new Map(a.catalog.items.map(i=>[i.item_id,i])),
    rounds:new Map((rules.currency_rounding||[]).map(r=>[code(r.currency),{...r,currency:code(r.currency)}])),
    approvals:new Map((a.authorization_records||[]).map(r=>[r.authorization_id,r])),
    discountPolicy:rules.discount_policy??null,marginPolicy:rules.margin_policy??null};
  ctx.discountSource=ctx.discountPolicy?sourceCheck(ctx.discountPolicy.evidence,ctx.discountPolicy.validity,ctx,true):null;
  ctx.marginSource=ctx.marginPolicy?sourceCheck(ctx.marginPolicy.evidence,ctx.marginPolicy.validity,ctx,false):null;
  return ctx;
}
function fit(item,line){
  const missing=[],conflicts=[];
  for(const f of line.required_features||[]){
    if(!item.features)missing.push("feature_not_evidenced:"+f);
    else if(!item.features.includes(f))conflicts.push("feature_mismatch:"+f);
  }
  const attrs=new Map((item.attributes||[]).map(a=>[a.key,a.value]));
  for(const a of line.required_attributes||[]){
    if(!attrs.has(a.key))missing.push("attribute_not_evidenced:"+a.key);
    else if(attrs.get(a.key)!==a.value)conflicts.push("attribute_mismatch:"+a.key);
  }
  return {missing,conflicts};
}
function chooseItem(line,ctx,issues){
  if(line.item_id!=null){
    const item=ctx.items.get(line.item_id);
    if(!item){mark(issues,"selected_item_not_in_supplied_catalog","fail");return {item:null,candidates:[]};}
    const f=fit(item,line);for(const x of f.missing)mark(issues,x);for(const x of f.conflicts)mark(issues,x,"fail");
    return {item,candidates:[item.item_id],basis:"explicit_item_id"};
  }
  if(!(line.required_features||[]).length&&!(line.required_attributes||[]).length){
    mark(issues,"item_or_explicit_configuration_requirement_missing");return {item:null,candidates:[]};
  }
  const fits=[...ctx.items.values()].map(item=>({item,...fit(item,line)}));
  const candidates=fits.filter(f=>!f.conflicts.length&&!f.missing.length).map(f=>f.item);
  const verified=candidates.filter(i=>sourceCheck(i.evidence??ctx.a.catalog.evidence,null,ctx).issues.length===0);
  const best=verified.length?verified:candidates;
  if(best.length===1)return {item:best[0],candidates:candidates.map(i=>i.item_id).sort(),basis:"unique_exact_supplied_configuration_match"};
  mark(issues,best.length?"ambiguous_supplied_configuration":"no_evidenced_configuration_match");
  return {item:null,candidates:(best.length?best:fits.filter(f=>!f.conflicts.length).map(f=>f.item)).map(i=>i.item_id).sort()};
}
function priceState(p,item,ctx){
  const ev=p.evidence??item.evidence??ctx.a.catalog.evidence??null;
  return {p,currency:code(p.currency),amount:fixed(p.amount,"price.amount"),source:sourceCheck(ev,p.validity,ctx,true),ev};
}
function choosePrice(line,item,ctx,issues){
  const all=item.prices.map(p=>priceState(p,item,ctx));
  if(line.price_id!=null){
    const selected=all.find(p=>p.p.price_id===line.price_id);
    if(!selected)mark(issues,"selected_price_not_in_item_catalog","fail");
    return {selected:selected??null,candidates:all.map(p=>p.p.price_id),basis:"explicit_price_id"};
  }
  const comparable=ctx.quoteCurrency?all.filter(p=>p.currency===ctx.quoteCurrency):all;
  const current=comparable.filter(p=>["within_supplied_interval","caller_open_ended"].includes(p.source.validity_status));
  const verified=current.filter(p=>!p.source.issues.length&&p.amount!==null&&p.currency!==null);
  const best=verified.length?verified:current.length?current:comparable;
  if(best.length===1)return {selected:best[0],candidates:best.map(p=>p.p.price_id),basis:verified.length?"unique_current_caller_verified_price":"unique_supplied_price_provisional"};
  mark(issues,best.length?"ambiguous_price_selection":"no_supplied_price_for_requested_currency");
  return {selected:null,candidates:best.map(p=>p.p.price_id).sort()};
}
function quantityCheck(quantity,item,issues){
  if(quantity===null){mark(issues,"quantity_missing");return false;}
  if(quantity<=0n){mark(issues,"quantity_not_positive","fail");return false;}
  const r=item.quantity_rules||{},min=fixed(r.min,"quantity_rules.min"),max=fixed(r.max,"quantity_rules.max"),step=fixed(r.step,"quantity_rules.step");
  if(min!==null&&max!==null&&min>max)mark(issues,"inconsistent_catalog_quantity_limits","fail");
  if(min!==null&&quantity<min)mark(issues,"quantity_below_catalog_minimum","fail");
  if(max!==null&&quantity>max)mark(issues,"quantity_above_catalog_maximum","fail");
  if(step!==null){
    if(step<=0n)mark(issues,"invalid_catalog_quantity_step","fail");
    else if(quantity%step!==0n)mark(issues,"quantity_not_multiple_of_catalog_step","fail");
  }
  return true;
}
function requestedDiscount(line,base,curr,issues){
  const d=line.discount??{kind:"none"},v=fixed(d.value,"discount.value");
  if(d.kind==="none"){
    if(v!==null&&v!==0n){mark(issues,"nonzero_value_with_no_discount","fail");return {valid:false,requested:true,amount:null,ratio:null};}
    return {valid:true,requested:false,amount:Rat(0n),ratio:Rat(0n)};
  }
  if(v===null){mark(issues,"requested_discount_value_missing");return {valid:false,requested:true,amount:null,ratio:null};}
  if(d.kind==="fraction"){
    if(v>UNIT){mark(issues,"discount_fraction_above_one","fail");return {valid:false,requested:true,amount:null,ratio:null};}
    return {valid:true,requested:v>0n,amount:product(base,Rat(v)),ratio:Rat(v)};
  }
  if(d.currency==null){mark(issues,"fixed_discount_currency_missing");return {valid:false,requested:v>0n,amount:null,ratio:null};}
  if(code(d.currency)!==curr){mark(issues,"fixed_discount_currency_mismatch","fail");return {valid:false,requested:v>0n,amount:null,ratio:null};}
  const disc=Rat(v);
  if(compareRat(disc,base)>0){mark(issues,"discount_exceeds_list_amount","fail");return {valid:false,requested:v>0n,amount:disc,ratio:null};}
  return {valid:true,requested:v>0n,amount:disc,ratio:base.n===0n?Rat(0n):Rat(disc.n*base.d,disc.d*base.n)};
}
function makeLine(input,ctx){
  const issues=[],costIssues=[],r={input,issues,costIssues,item:null,price:null,currency:null,rounding:null,qty:fixed(input.quantity,"lines.quantity"),
    list:null,discount:null,basis:null,net:null,tax:null,gross:null,cost:null,priceSource:null,itemSource:null,taxSource:null,costSource:null,
    requestDisc:{valid:false,requested:input.discount!=null&&input.discount.kind!=="none",ratio:null,amount:null}};
  const selection=chooseItem(input,ctx,issues);r.selection=selection;
  const item=r.item=selection.item;if(!item)return r;
  r.itemSource=sourceCheck(item.evidence??ctx.a.catalog.evidence,null,ctx);addSourceIssues(issues,r.itemSource,"catalog_item");
  if(!item.name)mark(issues,"catalog_item_name_missing");if(!item.unit)mark(issues,"catalog_item_unit_missing");
  const quantityUsable=quantityCheck(r.qty,item,issues);
  const psel=choosePrice(input,item,ctx,issues);r.priceSelection=psel;
  if(!psel.selected)return r;
  const {p,amount:unitPrice,currency:curr,source,ev}=psel.selected;
  r.price=p;r.unitPrice=unitPrice;r.currency=curr;r.priceSource=source;addSourceIssues(issues,source,"price");
  if(unitPrice===null)mark(issues,"supplied_price_amount_missing");
  if(curr===null)mark(issues,"supplied_price_currency_missing");
  if(ctx.quoteCurrency&&curr&&ctx.quoteCurrency!==curr)mark(issues,"quote_currency_mismatch_no_fx","fail");
  const rounding=r.rounding=ctx.rounds.get(curr)??null;
  if(!rounding)mark(issues,"caller_currency_rounding_not_configured");
  if(!quantityUsable||unitPrice===null||curr===null)return r;
  const base=r.baseExact=Rat(unitPrice*r.qty,UNIT*UNIT);
  const disc=r.requestDisc=requestedDiscount(input,base,curr,issues);
  if(rounding){
    r.list=minor(base,rounding);
    if(disc.valid){r.discount=minor(disc.amount,rounding);r.basis=r.list-r.discount;}
  }
  const t=p.tax;
  if(!t?.mode)mark(issues,"tax_basis_not_supplied");
  else {
    r.taxSource=sourceCheck(t.evidence??ev,t.validity??p.validity,ctx,true);addSourceIssues(issues,r.taxSource,"tax");
    const rate=fixed(t.rate,"price.tax.rate",true);r.taxMode=t.mode;r.taxRate=rate;
    if(t.mode==="exempt"){
      if(rate!==null&&rate!==0n)mark(issues,"nonzero_tax_rate_for_supplied_exempt_basis","fail");
      else if(r.basis!==null){r.net=r.basis;r.tax=0n;r.gross=r.basis;}
    }else if(rate===null){
      mark(issues,"tax_rate_missing");
      if(t.mode==="exclusive")r.net=r.basis;else r.gross=r.basis;
    }else if(r.basis!==null){
      if(t.mode==="exclusive"){r.net=r.basis;r.tax=roundRatio(r.net*rate,UNIT,rounding.mode);r.gross=r.net+r.tax;}
      else {r.gross=r.basis;r.net=roundRatio(r.gross*UNIT,UNIT+rate,rounding.mode);r.tax=r.gross-r.net;}
    }
  }
  const c=p.cost;
  if(!c)mark(costIssues,"net_cost_record_missing");
  else {
    r.costSource=sourceCheck(c.evidence??ev,c.validity??p.validity,ctx,true);addSourceIssues(costIssues,r.costSource,"cost");
    const n=fixed(c.unit_amount,"price.cost.unit_amount"),cc=code(c.currency);
    if(c.basis!=="net_excluding_tax")mark(costIssues,"explicit_net_cost_basis_missing");
    if(n===null)mark(costIssues,"unit_net_cost_missing");
    if(cc===null)mark(costIssues,"cost_currency_missing");
    else if(cc!==curr)mark(costIssues,"cost_currency_mismatch_no_fx","fail");
    if(n!==null&&cc===curr&&c.basis==="net_excluding_tax"&&rounding)r.cost=minor(Rat(n*r.qty,UNIT*UNIT),rounding);
  }
  return r;
}
function configurationDependencies(rows){
  const selected=new Set(rows.filter(r=>r.item).map(r=>r.item.item_id));
  for(const r of rows)if(r.item){
    for(const id of r.item.requires_item_ids||[])if(!selected.has(id))mark(r.issues,"required_catalog_item_missing:"+id,"fail");
    for(const id of r.item.excludes_item_ids||[])if(selected.has(id))mark(r.issues,"incompatible_catalog_item_selected:"+id,"fail");
  }
}
function checkScope(policy,item,issues,prefix){
  if(policy.scope==="all_items")return;
  if(policy.scope!=="listed_items"){mark(issues,prefix+"_scope_not_supplied");return;}
  if(!Array.isArray(policy.item_ids)){mark(issues,prefix+"_item_ids_missing");return;}
  if(!policy.item_ids.includes(item))mark(issues,prefix+"_item_not_in_supplied_scope","fail");
}
function approvalCheck(input,r,ctx){
  const issues=[],a=ctx.approvals.get(input.authorization_id);
  if(!a){mark(issues,"matching_supplied_approval_record_missing");return {status:"approval_evidence_incomplete",
    issues,source:null,authorization_id:input.authorization_id??null};}
  const source=sourceCheck(a.evidence,a.validity,ctx,true);addSourceIssues(issues,source,"approval");
  if(!ctx.a.requester_ref||!a.requester_ref)mark(issues,"approval_requester_match_evidence_missing");
  else if(ctx.a.requester_ref!==a.requester_ref)mark(issues,"approval_requester_mismatch","fail");
  if(a.quote_id!=null&&a.quote_id!==ctx.a.quote_id)mark(issues,"approval_quote_mismatch","fail");
  checkScope(a,r.item?.item_id,issues,"approval");
  const max=fixed(a.max_fraction,"approval.max_fraction",true);
  if(max===null)mark(issues,"approval_max_fraction_missing");
  else if(!r.requestDisc.ratio)mark(issues,"effective_discount_fraction_unknown");
  else if(compareRat(r.requestDisc.ratio,Rat(max))>0)mark(issues,"discount_above_supplied_approval_limit","fail");
  return {issues,source,authorization_id:a.authorization_id,requester_ref:a.requester_ref??null,
    status:failed(issues)?"conflicts_with_supplied_approval":issues.length?"approval_evidence_incomplete":"supplied_approval_record_matches_not_live_authority"};
}
function discountCheck(r,ctx){
  const disc=r.requestDisc,issues=[];
  if(!disc.requested)return {status:"not_applicable_no_requested_discount",issues,approval:null,policy_source:null,effective_fraction:ratioReport(disc.ratio)};
  if(!disc.valid)mark(issues,"requested_discount_arithmetic_not_established");
  const p=ctx.discountPolicy;if(!p){
    mark(issues,"discount_policy_not_configured");return {status:"incomplete_supplied_discount_evidence",issues,approval:null,policy_source:null,effective_fraction:ratioReport(disc.ratio)};
  }
  addSourceIssues(issues,ctx.discountSource,"discount_policy");
  if(p.allowed===false)mark(issues,"discount_disallowed_by_supplied_policy","fail");
  else if(p.allowed!==true)mark(issues,"discount_applicability_not_supplied");
  if(r.item?.discountable===false)mark(issues,"catalog_item_disallows_discount","fail");
  if(!r.item)mark(issues,"selected_catalog_item_not_established");else checkScope(p,r.item.item_id,issues,"discount_policy");
  const max=fixed(p.max_fraction,"discount_policy.max_fraction",true);
  if(max===null)mark(issues,"discount_max_fraction_missing");
  else if(disc.ratio&&compareRat(disc.ratio,Rat(max))>0)mark(issues,"discount_exceeds_supplied_policy_maximum","fail");
  const limit=p.item_limits?.find(l=>l.item_id===r.item?.item_id);
  if(limit){
    if(limit.allowed===false)mark(issues,"item_discount_disallowed_by_supplied_policy","fail");
    const n=fixed(limit.max_fraction,"discount_policy.item_limits.max_fraction",true);
    if(n!==null&&disc.ratio&&compareRat(disc.ratio,Rat(n))>0)mark(issues,"discount_exceeds_supplied_item_limit","fail");
  }
  let needsApproval=null;
  if(p.authority_mode==="no_separate_approval")needsApproval=false;
  else if(p.authority_mode==="approval_required")needsApproval=true;
  else if(p.authority_mode==="approval_above_fraction"){
    const threshold=fixed(p.approval_above_fraction,"discount_policy.approval_above_fraction",true);
    if(threshold===null||!disc.ratio)mark(issues,"approval_threshold_or_discount_fraction_missing");
    else needsApproval=compareRat(disc.ratio,Rat(threshold))>0;
  }else mark(issues,"caller_discount_authority_rule_missing");
  const approval=needsApproval?approvalCheck(r.input,r,ctx):null;
  if(approval)issues.push(...approval.issues);
  return {status:failed(issues)?"rejected_by_supplied_discount_rule":issues.length?"incomplete_supplied_discount_evidence":"matches_supplied_discount_rules_not_live_authority",
    policy_id:p.policy_id,policy_source:ctx.discountSource,approval_required_on_supplied_rule:needsApproval,approval,
    effective_fraction:ratioReport(disc.ratio),issues};
}
function marginCheck(net,cost,measurementIssues,rule,ctx,scopeKind){
  const profit=net!==null&&cost!==null?net-cost:null,ratio=profit!==null&&net>0n?Rat(profit,net):null;
  const common={basis:"caller_supplied_direct_net_cost_divided_against_discounted_net_revenue_excluding_tax",
    margin_fraction:ratioReport(ratio),policy_id:rule?.policy_id??null,policy_source:ctx.marginSource,
    minimum_fraction:rule?fmtFixed(fixed(rule.minimum_fraction,"margin_policy.minimum_fraction",true)):null};
  if(!rule)return {...common,status:"minimum_margin_policy_not_configured",issues:[{code:"minimum_margin_policy_not_configured",status:"unknown"}]};
  if(rule.scope&&rule.scope!=="both"&&rule.scope!==scopeKind)return {...common,status:"informational_not_required_by_supplied_scope",issues:[]};
  const issues=[...measurementIssues];addSourceIssues(issues,ctx.marginSource,"margin_policy");
  if(!rule.scope)mark(issues,"margin_policy_scope_missing");
  const target=fixed(rule.minimum_fraction,"margin_policy.minimum_fraction",true);
  if(target===null)mark(issues,"minimum_margin_fraction_missing");
  if(net===null||cost===null)mark(issues,"net_revenue_or_cost_missing");
  else if(net<=0n)mark(issues,"margin_undefined_zero_net_revenue");
  if(ratio&&target!==null&&compareRat(ratio,Rat(target))<0)mark(issues,"margin_below_supplied_minimum","fail");
  return {...common,status:failed(issues)?"rejected_by_supplied_margin_rule":issues.length?"incomplete_supplied_margin_evidence":"meets_supplied_minimum_margin",issues};
}
function describeLine(r,ctx){
  const round=r.rounding,f=n=>round?fmt(n,round.decimal_places):null;
  const complete=r.net!==null&&r.tax!==null&&r.gross!==null,priceReady=complete&&!r.issues.length;
  return {line_id:r.input.line_id,item_id:r.item?.item_id??null,item_name:r.item?.name??null,unit:r.item?.unit??null,
    configuration_basis:r.selection?.basis??null,candidate_item_ids:r.selection?.candidates??[],
    price_id:r.price?.price_id??null,price_selection_basis:r.priceSelection?.basis??null,candidate_price_ids:r.priceSelection?.candidates??[],
    quantity:fmtFixed(r.qty),currency:r.currency,unit_catalog_price:fmtFixed(r.unitPrice),rounding_rule:r.rounding,
    price_source:r.priceSource,catalog_source:r.itemSource,tax_source:r.taxSource,cost_source:r.costSource,
    tax_basis:r.taxMode??null,tax_rate:fmtFixed(r.taxRate),list_basis_exact:exact(r.baseExact),
    list_basis_amount:f(r.list),discount_amount:f(r.discount),discounted_price_basis_amount:f(r.basis),
    calculated_net:f(r.net),calculated_tax:f(r.tax),calculated_gross:f(r.gross),calculated_net_direct_cost:f(r.cost),
    calculated_direct_profit:f(r.net!==null&&r.cost!==null?r.net-r.cost:null),
    price_status:failed(r.issues)?"conflicting_supplied_price_or_configuration":priceReady?"calculated_on_caller_verified_supplied_records":complete?"conditional_calculation_incomplete_evidence":"incomplete_calculation",
    price_ready_on_supplied_records:priceReady,issues:r.issues,cost_issues:r.costIssues,
    discount_check:r.discountCheck,margin_check:r.marginCheck};
}
function currencyTotals(rows,ctx){
  const groups=new Map();
  for(const r of rows)if(r.currency){const items=groups.get(r.currency)||[];items.push(r);groups.set(r.currency,items);}
  const unallocated=rows.filter(r=>!r.currency);
  return [...groups].sort(([a],[b])=>cmp(a,b)).map(([currency,rs])=>{
    const round=ctx.rounds.get(currency),complete=!!round&&rs.every(r=>r.net!==null&&r.tax!==null&&r.gross!==null);
    const sums=k=>{const values=rs.filter(r=>r[k]!==null).map(r=>r[k]);return round&&values.length?sum(values):null;};
    const net=sums("net"),tax=sums("tax"),gross=sums("gross"),cost=sums("cost"),f=n=>round?fmt(n,round.decimal_places):null;
    const priceReady=complete&&unallocated.length===0&&rs.every(r=>!r.issues.length);
    const costComplete=complete&&unallocated.length===0&&rs.every(r=>r.cost!==null);
    const measurementIssues=[];
    if(!priceReady)mark(measurementIssues,"quote_currency_price_data_incomplete");
    if(!costComplete||rs.some(r=>r.costIssues.length))mark(measurementIssues,"quote_currency_net_cost_evidence_incomplete");
    const margin=marginCheck(complete?net:null,costComplete?cost:null,measurementIssues,ctx.marginPolicy,ctx,"quote_total");
    return {currency,source_line_ids:rs.map(r=>r.input.line_id),unallocated_line_ids:unallocated.map(r=>r.input.line_id),
      known_calculated_net:f(net),known_calculated_tax:f(tax),known_calculated_gross:f(gross),
      known_net_line_ids:rs.filter(r=>r.net!==null).map(r=>r.input.line_id),
      known_tax_line_ids:rs.filter(r=>r.tax!==null).map(r=>r.input.line_id),
      known_gross_line_ids:rs.filter(r=>r.gross!==null).map(r=>r.input.line_id),
      complete_calculated_net:complete&&unallocated.length===0?f(net):null,complete_calculated_tax:complete&&unallocated.length===0?f(tax):null,
      complete_calculated_gross:complete&&unallocated.length===0?f(gross):null,
      quoted_net_on_verified_supplied_records:priceReady?f(net):null,quoted_tax_on_verified_supplied_records:priceReady?f(tax):null,
      quoted_gross_on_verified_supplied_records:priceReady?f(gross):null,price_ready_on_supplied_records:priceReady,
      known_calculated_net_direct_cost:f(cost),margin_check:margin};
  });
}
function expiryCheck(rows,ctx,extraSources=[]){
  const refs=[];
  for(const r of rows)for(const [kind,s] of [["price",r.priceSource],["tax",r.taxSource],["cost",ctx.marginPolicy?r.costSource:null],
    ["discount_policy",r.discountCheck?.policy_source],["approval",r.discountCheck?.approval?.source]]){
    // A cost validity constrains a margin-checked quote, not an unrelated source.
    if(s?.validity?.through!=null)refs.push({kind,line_id:r.input.line_id,source_id:s.source_id,through:s.validity.through});
  }
  if(ctx.marginSource?.validity?.through!=null)refs.push({kind:"margin_policy",source_id:ctx.marginSource.source_id,through:ctx.marginSource.validity.through});
  for(const [kind,s] of extraSources)if(s?.validity?.through!=null)refs.push({kind,source_id:s.source_id,through:s.validity.through});
  const max=refs.map(r=>r.through).sort()[0]??null,requested=ctx.a.expires_on??null,issues=[];
  if(requested===null)mark(issues,"quote_expiry_not_supplied");
  else {
    if(requested<ctx.a.as_of)mark(issues,"quote_expiry_before_as_of","fail");
    if(max&&requested>max)mark(issues,"quote_expiry_exceeds_supplied_source_validity","fail");
  }
  if(rows.some(r=>!r.priceSource||!["within_supplied_interval","caller_open_ended"].includes(r.priceSource.validity_status)))
    mark(issues,"complete_current_price_validity_not_established");
  if(rows.some(r=>r.price&&!r.taxSource||r.taxSource&&!["within_supplied_interval","caller_open_ended"].includes(r.taxSource.validity_status)))
    mark(issues,"complete_tax_validity_not_established");
  if(rows.some(r=>r.requestDisc.requested&&(!r.discountCheck?.policy_source||
    !["within_supplied_interval","caller_open_ended"].includes(r.discountCheck.policy_source.validity_status)||
    r.discountCheck.approval_required_on_supplied_rule===true&&(!r.discountCheck.approval?.source||
      !["within_supplied_interval","caller_open_ended"].includes(r.discountCheck.approval.source.validity_status)))))
    mark(issues,"complete_discount_or_approval_validity_not_established");
  return {status:failed(issues)?"conflicting_expiry":issues.length?"expiry_evidence_incomplete":"within_supplied_validity",
    requested_expires_on:requested,maximum_known_expires_on:max,finite_source_validity_bounds:refs,issues};
}
function policyStatus(rows,totals,ctx){
  const checks=[...rows.flatMap(r=>[r.discountCheck,r.marginCheck]),...totals.map(t=>t.margin_check)];
  if(checks.some(c=>c.status.startsWith("rejected_")))return "rejected_by_supplied_rules";
  if(checks.some(c=>c.issues.length)||ctx.marginPolicy&&["quote_total","both"].includes(ctx.marginPolicy.scope)&&!totals.length)
    return "incomplete_supplied_policy_evidence";
  return "matches_supplied_rules_not_live_authority";
}

function suppliedFields(input,ctx){
  const values=new Map(),reports=[],sources=[];
  for(const role of ["seller","buyer"]){
    const party=input.requisites?.find(p=>p.role===role);
    if(!party){reports.push({role,record_id:null,status:"not_configured",fields:[]});continue;}
    const partySource=sourceCheck(party.evidence,party.validity,ctx);sources.push([role+"_requisites",partySource]);
    const fields=party.fields.map(f=>{
      const source=sourceCheck(f.evidence??party.evidence,party.validity,ctx);sources.push([role+"."+f.key,source]);
      const usable=f.value!=null&&!source.issues.length&&!partySource.issues.length;
      if(usable)values.set(role+"."+f.key,f.value);
      return {key:f.key,value:f.value??null,source,usable_on_supplied_evidence:usable};
    });
    reports.push({role,record_id:party.record_id,source:partySource,
      status:partySource.issues.length||!fields.length||fields.some(f=>!f.usable_on_supplied_evidence)?"incomplete_supplied_requisites":"caller_verified_supplied_requisites",
      fields});
  }
  const custom=(input.quote_fields||[]).map(f=>{
    const source=sourceCheck(f.evidence,null,ctx),usable=f.value!=null&&!source.issues.length;
    if(usable)values.set("custom."+f.key,f.value);
    return {key:f.key,value:f.value??null,source,usable_on_supplied_evidence:usable};
  });
  return {values,reports,sources,custom};
}
const mdCell=s=>String(s??"").replace(/\r\n|\r|\n/gu," ").replace(/\|/gu,"\\|");
function lineTable(lines){
  return ["| Item | Quantity | Unit | Currency | Net | Tax | Gross | Price evidence |",
    "|---|---:|---|---|---:|---:|---:|---|",...lines.map(l=>"| "+[l.item_name??l.item_id??l.line_id,l.quantity??"unknown",
      l.unit??"unknown",l.currency??"unknown",l.calculated_net??"unknown",l.calculated_tax??"unknown",l.calculated_gross??"unknown",
      l.price_ready_on_supplied_records?"caller-verified supplied record":"conditional / incomplete"].map(mdCell).join(" | ")+" |")].join("\n");
}
function prepareDraft(input,ctx,rows,view){
  const issues=[],fields=suppliedFields(input,ctx),t=input.template??null;
  const templateSource=t?sourceCheck(t.evidence,t.validity,ctx):null;
  if(t)addSourceIssues(issues,templateSource,"template");else mark(issues,"quote_template_not_configured");
  const extra=[...fields.sources,...(templateSource?[["template",templateSource]]:[])];
  const expiry=expiryCheck(rows,ctx,extra);issues.push(...expiry.issues);
  if(fields.reports.some(p=>p.status!=="caller_verified_supplied_requisites"))mark(issues,"seller_or_buyer_requisites_incomplete");
  const body=t?.body??null,actualSha=body===null?null:digest(Buffer.from(body,"utf8"));
  const hashStatus=body===null?"template_body_missing":t.expected_sha256==null?"computed_hash_no_expected_pin":
    t.expected_sha256===actualSha?"matches_supplied_exact_sha256":"supplied_template_sha256_mismatch";
  if(body===null)mark(issues,"template_body_missing");
  if(hashStatus==="supplied_template_sha256_mismatch")mark(issues,"template_sha256_mismatch","fail");
  const values=fields.values;
  values.set("quote.id",input.quote_id);values.set("quote.as_of",input.as_of);
  if(input.expires_on!=null)values.set("quote.expires_on",input.expires_on);
  if(view.quote_currency)values.set("quote.currency",view.quote_currency);
  values.set("quote.lines",lineTable(view.lines));
  const single=view.currency_totals.length===1?view.currency_totals[0]:null;
  if(single?.quoted_gross_on_verified_supplied_records!=null&&view.single_currency_price_ready){
    values.set("totals.net",single.quoted_net_on_verified_supplied_records);
    values.set("totals.tax",single.quoted_tax_on_verified_supplied_records);
    values.set("totals.gross",single.quoted_gross_on_verified_supplied_records);
  }
  const referenced=new Set(),unresolved=new Set();let rendered=null;
  if(body!==null&&hashStatus!=="supplied_template_sha256_mismatch"){
    const unusedBraces=body.replace(/\{\{\s*([^{}]+?)\s*\}\}/gu,"");
    if(unusedBraces.includes("{{")||unusedBraces.includes("}}"))mark(issues,"malformed_template_placeholder","fail");
    rendered=body.replace(/\{\{\s*([^{}]+?)\s*\}\}/gu,(token,key)=>{
      referenced.add(key);if(!values.has(key)){unresolved.add(key);return token;}return values.get(key);
    });
    for(const key of t.required_fields||[]){
      if(!referenced.has(key))mark(issues,"template_required_placeholder_not_in_body:"+key,"fail");
      if(!values.has(key))unresolved.add(key);
    }
    if(!referenced.has("quote.lines"))mark(issues,"template_does_not_reference_line_items");
    if(!referenced.has("totals.gross"))mark(issues,"template_does_not_reference_gross_total");
  }
  for(const key of unresolved)mark(issues,"unresolved_template_field:"+key);
  if(!view.single_currency_price_ready)mark(issues,"verified_single_currency_quote_total_not_established",
    view.lines.some(l=>l.price_status==="conflicting_supplied_price_or_configuration")?"fail":"unknown");
  if(view.policy_status!=="matches_supplied_rules_not_live_authority")mark(issues,"supplied_discount_or_margin_checks_not_complete",
    view.policy_status==="rejected_by_supplied_rules"?"fail":"unknown");
  return {status:failed(issues)?"draft_has_conflicting_supplied_evidence":issues.length?"incomplete_draft":"complete_draft_on_supplied_records_not_dispatched",
    draft_only:true,dispatch_performed:false,signature_performed:false,legal_execution_performed:false,
    template:t?{template_id:t.template_id,version:t.version,kind:t.kind,source:templateSource,body_sha256:actualSha,
      expected_sha256:t.expected_sha256??null,integrity_status:hashStatus}:null,
    requisites:fields.reports,custom_fields:fields.custom,expiry:expiry,
    referenced_placeholders:[...referenced],unresolved_placeholders:[...unresolved],rendered_body:rendered,issues};
}
function project(input,withDraft){
  const ctx=prepare(input),rows=input.lines.map(l=>makeLine(l,ctx));
  configurationDependencies(rows);
  for(const r of rows){
    r.discountCheck=discountCheck(r,ctx);
    r.marginCheck=marginCheck(r.net,r.cost,[...r.costIssues,...(r.issues.length?[{code:"price_configuration_or_tax_evidence_incomplete",status:"unknown"}]:[])],ctx.marginPolicy,ctx,"each_line");
  }
  const lines=rows.map(r=>describeLine(r,ctx)),totals=currencyTotals(rows,ctx);
  const actualCurrency=totals.length===1?totals[0].currency:null;
  const quoteCurrency=ctx.quoteCurrency??actualCurrency;
  const single=totals.length===1&&(!ctx.quoteCurrency||ctx.quoteCurrency===actualCurrency)&&totals[0].price_ready_on_supplied_records===true&&rows.every(r=>r.currency===actualCurrency);
  const expiry=expiryCheck(rows,ctx);
  const view={status:single?"calculation_from_caller_verified_supplied_records":"incomplete_or_conditional_calculation",
    provider_status:"not_configured",provider_status_scope:"offline_module_does_not_read_or_verify_live_provider",
    quote_id:input.quote_id,as_of:input.as_of,quote_currency:quoteCurrency,source_catalog_id:input.catalog.catalog_id,
    currency_policy:"separate_currency_buckets_no_fx_no_cross_currency_total",single_currency_price_ready:single,
    selected_currency_codes:totals.map(t=>t.currency),unallocated_line_ids:rows.filter(r=>!r.currency).map(r=>r.input.line_id),
    assumptions:{price_and_authority:"caller_verified_supplied_evidence_only_not_independent_or_live_authority",
      date_basis:"inclusive_explicit_as_of_and_supplied_validity",rounding_basis:"caller_currency_rule_per_line_round_list_and_discount_then_difference_exclusive_tax_on_net_or_inclusive_net_from_gross",
      cost_basis:"direct_net_cost_only_no_marketplace_fee_or_price_corridor_model",margin_basis:"discounted_net_revenue_excluding_tax",
      quantity_step_basis:"multiple_of_explicit_step_from_zero",no_fx:true,caller_rules:input.rules},
    expiry,policy_status:policyStatus(rows,totals,ctx),lines,currency_totals:totals};
  if(withDraft)view.draft=prepareDraft(input,ctx,rows,view);
  return view;
}
function csvCell(v){
  let s=String(v??"");if(/^\s*[=+\-@]/u.test(s)||/^[\t\r\n]/u.test(s))s="'"+s;
  return '"'+s.replace(/"/gu,'""')+'"';
}
function csv(input,data){
  const columns=["record_type","quote_id","line_id","item_id","price_id","currency","quantity","unit_catalog_price","list_basis_amount","discount_amount",
    "calculated_net","calculated_tax","calculated_gross","price_status","discount_status","margin_status","source_id","status","data_json"];
  const rows=[],add=(record_type,row={},payload=row)=>rows.push({record_type,...row,data_json:json(payload)});
  add("configuration",{quote_id:input.quote_id},{quote_id:input.quote_id,as_of:input.as_of,expires_on:input.expires_on??null,currency:input.currency??null,
    requester_ref:input.requester_ref??null,catalog_id:input.catalog.catalog_id,catalog_evidence:input.catalog.evidence??null,rules:input.rules});
  for(const item of input.catalog.items)add("input_catalog_item",item);
  for(const l of input.lines)add("input_line",l);
  for(const a of input.authorization_records||[])add("input_approval",{},a);
  for(const p of input.requisites||[])add("input_requisites",{},p);
  for(const f of input.quote_fields||[])add("input_quote_field",{},f);
  if(input.template)add("input_template",{},input.template);
  for(const l of data.lines)add("calculated_line",{...l,source_id:l.price_source?.source_id,
    discount_status:l.discount_check.status,margin_status:l.margin_check.status},l);
  for(const t of data.currency_totals)add("currency_summary",{currency:t.currency,
    calculated_net:t.complete_calculated_net,calculated_tax:t.complete_calculated_tax,calculated_gross:t.complete_calculated_gross,
    margin_status:t.margin_check.status},t);
  if(data.draft)add("draft",{status:data.draft.status},data.draft);
  return [columns,...rows.map(r=>columns.map(k=>r[k]))].map(row=>row.map(csvCell).join(",")).join("\r\n")+"\r\n";
}
function markdown(data){
  const lines=["# DRAFT — not dispatched or signed","", "Quote: "+mdCell(data.quote_id),
    "As of: "+data.as_of,"Expires: "+(data.expiry.requested_expires_on??"not supplied"),
    "Calculation: "+data.status,"Supplied-policy check: "+data.policy_status,"",
    "## Supplied-data calculation (conditional where evidence is incomplete)","",lineTable(data.lines),""];
  for(const t of data.currency_totals)lines.push("- "+t.currency+": "+(t.quoted_gross_on_verified_supplied_records??t.known_calculated_gross??"unknown")+
    (t.price_ready_on_supplied_records?" (on supplied verified records)":" (conditional known amount)"));
  if(data.draft){
    lines.push("","Draft status: "+data.draft.status,"","## Supplied template draft","");
    if(data.draft.rendered_body!==null)lines.push(data.draft.rendered_body);else lines.push("No verified template body rendered.");
    if(data.draft.issues.length)lines.push("","Unresolved evidence: "+data.draft.issues.map(i=>i.code).join("; "));
  }
  return lines.join("\n")+"\n";
}
function exported(name,input,hash,data,format){
  const raw=format==="json"?JSON.stringify(canonical({schema:SCHEMA,operation:name,input_sha256:hash,input,result:data}),null,2)+"\n":
    format==="csv"?csv(input,data):markdown(data);
  const bytes=Buffer.from(raw,"utf8"),sha=digest(bytes),ext=format==="markdown"?"md":format;
  return {artifact:{file_name:"crm-quote-draft-"+sha.slice(0,12)+"."+ext,
    media_type:format==="json"?"application/json":format==="csv"?"text/csv":"text/markdown",
    encoding:"base64",bytes:bytes.length,sha256:sha,content:bytes.toString("base64")},
    delivery:{tool:"files_write",arguments:{operation:"create",encoding:"base64"},content_from:"artifact.content",
      destination:"caller_selected_authorized_path",readback_tool:"files_read",expected_sha256:sha,write_performed:false},
    status:"export_bytes_prepared"};
}
export function executeCrmQuote(name,args){
  if(!CRM_QUOTE_NAMES.includes(name))fail("unknown_operation","operation");
  if(Buffer.byteLength(json(args))>FRAME_BYTES-1024)fail("input_too_large","$");
  checked(inputSchema,args);
  const {export_format,...input}=args,hash=digest(json(input));
  const data=project(input,name==="crm_quote_draft");
  const result=export_format?{...data,export:exported(name,input,hash,data,export_format)}:data;
  const response={schema:SCHEMA,operation:name,requirement_ids:CRM_QUOTE_REQUIREMENTS[name],input_sha256:hash,evidence:"provided_data_only",result};
  const wire={jsonrpc:"2.0",id:Number.MAX_SAFE_INTEGER,result:{content:[{type:"text",text:JSON.stringify(response)}]}};
  if(Buffer.byteLength(JSON.stringify(wire))+1024>FRAME_BYTES)fail("result_too_large","$");
  return response;
}
function zodSchema(z,s){
  if(s.anyOf)return z.union(s.anyOf.map(p=>zodSchema(z,p)));
  if(s.enum)return z.enum(s.enum);
  if(s.type==="null")return z.null();
  if(s.type==="boolean")return z.boolean();
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const member=zodSchema(z,p);return [k,s.required.includes(k)?member:member.optional()];
  }))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);if(s.pattern)v=v.regex(new RegExp(s.pattern,"u"));return v;}
  let v=z.number();if(s.type==="integer")v=v.int();return v.min(s.minimum).max(s.maximum);
}
export function registerCrmQuotePort(s,{z,jsonText,appToolMeta}){
  for(const d of CRM_QUOTE_DESCRIPTORS)s.registerTool(d.name,{title:d.title,description:d.description,
    inputSchema:zodSchema(z,d.inputSchema).shape,annotations:d.annotations,_meta:appToolMeta},async args=>{
    try{return jsonText(executeCrmQuote(d.name,args));}
    catch(error){const data=error instanceof QuoteError?{ok:false,error:error.code,field:error.field}:{ok:false,error:"crm_quote_failed"};
      return {isError:true,content:[{type:"text",text:JSON.stringify(data)}]};}
  });
}
