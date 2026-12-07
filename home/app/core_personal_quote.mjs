// Shared source-only personal quote helpers. Reuses the exact existing typed
// supplied-data runtime; no provider request, payment, FX rate or account change.
import {str,pattern,id,stamp,en,integer,bool,nullable,list,shape,fail,instant,observed,cmp} from "./core_getcourse_supplied_data.mjs";
export const MAX_AMOUNT=1_000_000_000_000;
export const amount=integer(0,MAX_AMOUNT),opaque=str(256),denom={currency:pattern(3,"^[A-Z]{3}$"),minor_unit_exponent:integer(0,3)};
export const quoteEvidence={source_id:id,observed_at:stamp,valid_until:nullable(stamp)};
export const availability=en("available","unavailable","unknown");
export const maxAge=integer(0,10080);
export const priceParts=shape({fulfillment_minor_units:nullable(amount),mandatory_fees_minor_units:nullable(amount),
  tax_treatment:en("included","added","unknown"),additional_tax_minor_units:nullable(amount),discount_minor_units:nullable(amount),
  reported_total_minor_units:nullable(amount),reported_total_complete:bool});
export const denomOf=x=>({currency:x.currency,minor_unit_exponent:x.minor_unit_exponent});
export const sameDenom=(a,b)=>a.currency===b.currency&&a.minor_unit_exponent===b.minor_unit_exponent;
export const sameList=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
export const sameSet=(a,b)=>sameList([...a].sort(cmp),[...b].sort(cmp));
export function exactAmount(n,field){
  if(n<0n||n>BigInt(MAX_AMOUNT))fail("amount_out_of_range",field);
  return Number(n);
}
export function sumAmounts(rows,value,field){
  const amounts=rows.map(value);if(amounts.some(x=>x===null))return null;
  return exactAmount(amounts.reduce((n,x)=>n+BigInt(x),0n),field);
}
export function multiplyAmount(amount,quantity,field){return amount===null?null:exactAmount(BigInt(amount)*BigInt(quantity),field);}
export function quoteFresh(q,asOf,maxAgeMinutes,field){
  const time=observed(q.observed_at,asOf,field+".observed_at");
  const until=q.valid_until===null?null:instant(q.valid_until,field+".valid_until");
  if(until!==null&&until<asOf)return "expired";
  if(asOf-time>maxAgeMinutes*60_000)return "stale";
  return "within_supplied_freshness_window";
}
export function quoteTotal(base,parts,field){
  if(parts.reported_total_complete&&parts.reported_total_minor_units===null)fail("complete_total_without_amount",field);
  if(parts.tax_treatment==="included"&&parts.additional_tax_minor_units!==null&&parts.additional_tax_minor_units!==0)fail("included_tax_cannot_be_added",field);
  const tax=parts.tax_treatment==="included"?0:parts.tax_treatment==="added"?parts.additional_tax_minor_units:null;
  const missing=[];
  for(const [name,value] of [["base",base],["fulfillment",parts.fulfillment_minor_units],["mandatory_fees",parts.mandatory_fees_minor_units],["additional_tax",tax],["discount",parts.discount_minor_units]])if(value===null)missing.push(name);
  let computed=null,status,comparable=null;
  if(!missing.length){
    const gross=BigInt(base)+BigInt(parts.fulfillment_minor_units)+BigInt(parts.mandatory_fees_minor_units)+BigInt(tax);
    if(BigInt(parts.discount_minor_units)>gross)status="discount_exceeds_supplied_gross";
    else{
      computed=exactAmount(gross-BigInt(parts.discount_minor_units),field+".total");
      if(parts.reported_total_complete&&parts.reported_total_minor_units!==computed)status="complete_reported_total_differs";
      else {status=parts.reported_total_complete?"computed_matches_supplied_complete_total":"calculated_from_complete_supplied_parts";comparable=computed;}
    }
  }else if(parts.reported_total_complete){
    // Unknown nonnegative charges cannot reduce a known lower bound when the
    // supplied discount is known. Do not rank an arithmetically impossible total.
    const min=parts.discount_minor_units===null?null:[base,parts.fulfillment_minor_units,parts.mandatory_fees_minor_units,tax]
      .filter(x=>x!==null).reduce((n,x)=>n+BigInt(x),0n)-BigInt(parts.discount_minor_units);
    if(min!==null&&BigInt(parts.reported_total_minor_units)<min)status="complete_reported_total_below_known_minimum";
    else {status="supplied_complete_reported_total_only";comparable=parts.reported_total_minor_units;}
  }
  else status="all_in_total_unknown";
  return {status,base_minor_units:base,computed_total_minor_units:computed,reported_total_minor_units:parts.reported_total_minor_units,
    reported_total_complete:parts.reported_total_complete,comparable_total_minor_units:comparable,missing_components:missing,
    fulfillment_minor_units:parts.fulfillment_minor_units,mandatory_fees_minor_units:parts.mandatory_fees_minor_units,
    tax_treatment:parts.tax_treatment,additional_tax_minor_units:tax,discount_minor_units:parts.discount_minor_units};
}
// Currency + exponent are inseparable. Never compare cross-denomination prices.
export function rankPrices(rows,idFor,eligible=x=>x.eligible_for_comparison,refs=()=>({})){
  const groups=new Map();for(const r of rows){
    if(!eligible(r)||r.price?.comparable_total_minor_units===null||r.price?.comparable_total_minor_units===undefined)continue;
    const key=r.currency+":"+r.minor_unit_exponent;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(r);
  }
  return [...groups.values()].map(items=>{
    const ranked=items.slice().sort((a,b)=>a.price.comparable_total_minor_units-b.price.comparable_total_minor_units||cmp(idFor(a),idFor(b)));
    const min=ranked[0].price.comparable_total_minor_units;
    return {...denomOf(ranked[0]),ranked_options:ranked.map(x=>({option_ref:idFor(x),...refs(x),total_minor_units:x.price.comparable_total_minor_units,
      difference_from_lowest_minor_units:x.price.comparable_total_minor_units-min}))};
  }).sort((a,b)=>cmp(a.currency,b.currency)||a.minor_unit_exponent-b.minor_unit_exponent);
}
export const dateOnly=pattern(10,"^\\d{4}-\\d{2}-\\d{2}$");
export function dateNumber(v,field){return Math.floor(instant(v+"T00:00:00Z",field)/86_400_000);}
export function optionalTime(value,p){return value===null?null:instant(value,p);}
