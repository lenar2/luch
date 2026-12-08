// F247: portable, editable form definitions and supplied-response analysis.
// No external publication, network access, identity inference or storage.
const text = (max=200) => ({type:"string",minLength:1,maxLength:max});
const id = {...text(80),pattern:"^[A-Za-z0-9_-]+$"};
const array = (items,max=100) => ({type:"array",items,maxItems:max});
const shape = (properties,required=Object.keys(properties)) => ({type:"object",properties,required,additionalProperties:false});
const field = shape({id,label:text(),type:{enum:["text","number","boolean","single","multiple"]},required:{type:"boolean"},options:array(text(),100)},["id","label","type","required"]);
const definition = shape({id,title:text(),version:{type:"integer",minimum:1},fields:array(field)},["id","title","version","fields"]);
const response = shape({id,version:{type:"integer",minimum:1},answers:{type:"object",additionalProperties:true}});
const annotations = {readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false};
export const FORM_INTELLIGENCE_DESCRIPTORS = [
  {name:"form_prepare_definition",title:"Create or revise an editable form",description:"Prepare a portable form draft from supplied fields; does not publish or change external forms.",inputSchema:shape({form:definition,previous:definition},["form"]),annotations},
  {name:"form_analyze_responses",title:"Validate and summarize supplied form responses",description:"Validate supplied responses against the exact form revision and calculate aggregate statistics. No external data collection.",inputSchema:shape({form:definition,responses:array(response,5000)}),annotations}
];
export const FORM_INTELLIGENCE_NAMES = FORM_INTELLIGENCE_DESCRIPTORS.map(x=>x.name);
export const FORM_INTELLIGENCE_REQUIREMENTS = Object.fromEntries(FORM_INTELLIGENCE_NAMES.map(x=>[x,["F247"]]));
export const FORM_INTELLIGENCE_SKILL = {id:"luch-developer-intelligence",requirements:["F247"]};
const own=(o,k)=>Object.hasOwn(o,k);
const record=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const validId=x=>typeof x==="string"&&/^[A-Za-z0-9_-]{1,80}$/.test(x);
const validText=x=>typeof x==="string"&&x.trim().length>0&&x.length<=200;
const types=new Set(["text","number","boolean","single","multiple"]);
function checkForm(f){
  if(!record(f)||!validId(f.id)||!validText(f.title)||!Number.isSafeInteger(f.version)||f.version<1||!Array.isArray(f.fields)||!f.fields.length||f.fields.length>100)throw Error("invalid_form");
  const seen=new Set();
  for(const q of f.fields){
    if(!record(q)||!validId(q.id)||seen.has(q.id)||!validText(q.label)||!types.has(q.type)||typeof q.required!=="boolean")throw Error("invalid_field");
    seen.add(q.id);
    if(q.type==="single"||q.type==="multiple"){
      if(!Array.isArray(q.options)||q.options.length<2||q.options.length>100||q.options.some(x=>!validText(x))||new Set(q.options).size!==q.options.length)throw Error("invalid_options");
    }else if(own(q,"options"))throw Error("unexpected_options");
  }
  return {id:f.id,title:f.title,version:f.version,fields:f.fields.map(q=>({id:q.id,label:q.label,type:q.type,required:q.required,...(q.options?{options:[...q.options]}:{})}))};
}
function answerValid(q,v){
  switch(q.type){
    case "text":return typeof v==="string"&&v.trim().length>0&&v.length<=10000;
    case "number":return typeof v==="number"&&Number.isFinite(v)&&Math.abs(v)<=Number.MAX_SAFE_INTEGER;
    case "boolean":return typeof v==="boolean";
    case "single":return q.options.includes(v);
    case "multiple":return Array.isArray(v)&&v.length>0&&v.length<=q.options.length&&new Set(v).size===v.length&&v.every(x=>q.options.includes(x));
    default:return false;
  }
}
export function prepareForm({form,previous}){
  const f=checkForm(form);
  if(previous!==undefined){
    const p=checkForm(previous);
    if(p.id!==f.id||f.version!==p.version+1)throw Error("revision_mismatch");
  }else if(f.version!==1)throw Error("initial_revision_must_be_one");
  return {ok:true,status:"draft",form:f,external_published:false};
}
export function analyzeForm({form,responses}){
  const f=checkForm(form);
  if(!Array.isArray(responses)||responses.length>5000)throw Error("invalid_responses");
  const seen=new Set(), rejected=[],accepted=[];
  for(let i=0;i<responses.length;i++){
    const r=responses[i],errors=[];
    if(!record(r)||!validId(r.id)||!record(r.answers)) {rejected.push({index:i,errors:["invalid_response"]});continue;}
    if(seen.has(r.id)){rejected.push({index:i,id:r.id,errors:["duplicate_response_id"]});continue;}
    seen.add(r.id);
    if(r.version!==f.version)errors.push("revision_mismatch");
    for(const k of Object.keys(r.answers))if(!f.fields.some(q=>q.id===k))errors.push("unknown_field:"+k);
    for(const q of f.fields){
      if(!own(r.answers,q.id)||r.answers[q.id]===null){if(q.required)errors.push("required:"+q.id);}
      else if(!answerValid(q,r.answers[q.id]))errors.push("invalid:"+q.id);
    }
    if(errors.length)rejected.push({index:i,id:r.id,errors});else accepted.push(r);
  }
  const fields=f.fields.map(q=>{
    const vals=accepted.filter(r=>own(r.answers,q.id)&&r.answers[q.id]!==null).map(r=>r.answers[q.id]);
    const base={id:q.id,type:q.type,answered:vals.length,missing:accepted.length-vals.length};
    if(q.type==="number"){const sum=vals.reduce((s,v)=>s+v,0);return {...base,mean:vals.length?sum/vals.length:null,min:vals.length?Math.min(...vals):null,max:vals.length?Math.max(...vals):null};}
    if(q.type==="boolean")return {...base,counts:{true:vals.filter(x=>x).length,false:vals.filter(x=>!x).length}};
    if(q.type==="single"||q.type==="multiple")return {...base,counts:q.options.map(option=>({option,count:vals.filter(v=>q.type==="single"?v===option:v.includes(option)).length}))};
    return base; // no raw open-ended personal text in aggregate
  });
  return {ok:true,status:"supplied_data_only",form_id:f.id,version:f.version,total:responses.length,accepted:accepted.length,rejected,fields};
}
export async function executeFormIntelligence(name,args){
  try{
    if(!record(args))throw Error("invalid_arguments");
    if(name==="form_prepare_definition")return prepareForm(args);
    if(name==="form_analyze_responses")return analyzeForm(args);
    return {ok:false,error:"unknown_form_tool"};
  }catch(e){return {ok:false,error:e.message};}
}
