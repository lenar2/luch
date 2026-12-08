// Shared, local-only typed utilities for the supplied-data GetCourse package.
// The existing Core registrar owns real visibility, grants and provider admission.
import {createHash} from "node:crypto";
export const str=(max=160)=>({type:"string",minLength:1,maxLength:max});
export const pattern=(max,p)=>({...str(max),pattern:p});
export const id=pattern(80,"^[A-Za-z0-9_-]+$");
export const stamp=pattern(20,"^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z$");
export const sha=pattern(64,"^[0-9a-f]{64}$");
export const en=(...v)=>({type:"string",enum:v});
export const integer=(min,max)=>({type:"integer",minimum:min,maximum:max});
export const bool={type:"boolean"};
export const nullable=s=>({anyOf:[s,{type:"null"}]});
export const list=(items,max,min=0)=>({type:"array",items,minItems:min,maxItems:max});
export const shape=(properties,required=Object.keys(properties))=>({type:"object",properties,required,additionalProperties:false});
export const READ_ONLY={readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const owned=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
export const cmp=(a,b)=>a<b?-1:a>b?1:0;
export const MINUTE=60000;
export const FRAME=480*1024;
export class SuppliedInputError extends Error{
  constructor(code,field){super(code);this.code=code;this.field=field;}
}
export const fail=(code,field)=>{throw new SuppliedInputError(code,field);};
export function checked(s,v,p="$"){
  if(s.anyOf){
    for(const x of s.anyOf){try{checked(x,v,p);return;}catch(e){if(!(e instanceof SuppliedInputError))throw e;}}
    fail("invalid_argument",p);
  }
  if(s.enum){if(!s.enum.includes(v))fail("invalid_argument",p);return;}
  switch(s.type){
    case "null":if(v!==null)fail("invalid_argument",p);return;
    case "string":
      if(typeof v!=="string"||!v.trim()||v.length>s.maxLength||/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/u.test(v)||
        (s.pattern&&!new RegExp(s.pattern,"u").test(v)))fail("invalid_argument",p);return;
    case "integer":if(!Number.isSafeInteger(v)||v<s.minimum||v>s.maximum)fail("invalid_argument",p);return;
    case "boolean":if(typeof v!=="boolean")fail("invalid_argument",p);return;
    case "object":
      if(v===null||typeof v!=="object"||Array.isArray(v))fail("invalid_argument",p);
      for(const k of Object.keys(v))if(!owned(s.properties,k))fail("unknown_argument",p);
      for(const k of s.required)if(!owned(v,k))fail("missing_argument",p+"."+k);
      for(const k of Object.keys(s.properties))if(owned(v,k))checked(s.properties[k],v[k],p+"."+k);
      return;
    case "array":
      if(!Array.isArray(v)||v.length<s.minItems||v.length>s.maxItems)fail("invalid_argument",p);
      v.forEach((x,i)=>checked(s.items,x,p+"["+i+"]"));return;
    default:fail("invalid_schema",p);
  }
}
export const iso=t=>new Date(t).toISOString().replace(".000Z","Z");
export function instant(v,p){
  const parsed=Date.parse(v);
  if(v.startsWith("0000")||!Number.isFinite(parsed)||iso(parsed)!==v)fail("invalid_timestamp",p);
  return parsed;
}
export function observed(v,asOf,p){
  const t=instant(v,p);if(t>asOf)fail("future_evidence",p);return t;
}
export function scope(record,expected,keys,p){
  if(keys.some(k=>record[k]!==expected[k]))fail("scope_mismatch",p);
}
export function unique(items,key,p){
  const seen=new Set();for(const x of items){const k=key(x);if(seen.has(k))fail("duplicate_id",p);seen.add(k);}
}
export function canonical(v){
  if(Array.isArray(v))return v.map(canonical);
  if(v!==null&&typeof v==="object")return Object.fromEntries(Object.keys(v).sort(cmp).map(k=>[k,canonical(v[k])]));
  return v;
}
export const canonicalText=v=>JSON.stringify(canonical(v));
export const digest=v=>createHash("sha256").update(v,"utf8").digest("hex");
export function artifact(filename,mime_type,value){
  const text=typeof value==="string"?value:JSON.stringify(value,null,2)+"\n";
  return {filename,mime_type,text,bytes:Buffer.byteLength(text,"utf8"),sha256:digest(text)};
}
export function suppliedHttps(value,field){
  if(value===null)return null;
  if(!/^https:\/\//u.test(value)||/[\s\\]/u.test(value))fail("invalid_https_url",field);
  let url;try{url=new URL(value);}catch{fail("invalid_https_url",field);}
  if(url.protocol!=="https:"||!url.hostname||url.username||url.password)fail("invalid_https_url",field);
  // This is caller-supplied link metadata only, never a request.
  return url.href;
}
export function executeSupplied(descriptors,handlers,name,args){
  const d=descriptors.find(x=>x.name===name);
  if(!d)return {ok:false,error:"unknown_getcourse_tool"};
  try{
    checked(d.inputSchema,args);
    if(Buffer.byteLength(JSON.stringify(args),"utf8")>FRAME)return {ok:false,error:"input_too_large"};
    const data=handlers[name](args);
    const result={ok:true,evidence:"provided_data_only",provider_action:"none",provider_status:"not_configured",result:data};
    if(Buffer.byteLength(JSON.stringify(result),"utf8")>FRAME)return {ok:false,error:"result_too_large"};
    return result;
  }catch(e){if(e instanceof SuppliedInputError)return {ok:false,error:e.code,field:e.field};throw e;}
}
function zodSchema(z,s){
  if(s.anyOf)return z.union(s.anyOf.map(p=>zodSchema(z,p)));
  if(s.enum)return z.enum(s.enum);
  if(s.type==="null")return z.null();
  if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>{
    const v=zodSchema(z,p);return [k,s.required.includes(k)?v:v.optional()];}))).strict();
  if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
  if(s.type==="boolean")return z.boolean();
  if(s.type==="string"){let v=z.string().min(s.minLength).max(s.maxLength);return s.pattern?v.regex(new RegExp(s.pattern,"u")):v;}
  return z.number().int().min(s.minimum).max(s.maximum);
}
export function registerSupplied(descriptors,execute,s,{z,jsonText,appToolMeta}){
  for(const d of descriptors)s.registerTool(d.name,{title:d.title,description:d.description,
    // Keep the strict root object. A raw field map lets the SDK reconstruct
    // a default object and discard unknown arguments before domain validation.
    inputSchema:zodSchema(z,d.inputSchema),annotations:d.annotations,_meta:appToolMeta},async args=>{
    const r=execute(d.name,args);
    return r.ok?jsonText(r):{isError:true,content:[{type:"text",text:JSON.stringify(r)}]};
  });
}
