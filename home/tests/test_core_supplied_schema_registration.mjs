import test from "node:test";
import assert from "node:assert/strict";
import {shape,str,integer,READ_ONLY,executeSupplied,registerSupplied}
  from "../app/core_getcourse_supplied_data.mjs";

// A dependency-free contract double, not the actual MCP SDK. It distinguishes
// a complete strict object schema from its raw field map.
const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,
  object:fields=>({...chain(),shape:fields,strict(){return {...this,strictObject:true};}})};
const descriptor={name:"supplied_registration_fixture",title:"Fixture",description:"Supplied data fixture",
  annotations:READ_ONLY,inputSchema:shape({amount:integer(0,1000),detail:shape({label:str(40)})})};
function fixture(){
  const registrations=new Map(),meta={fixture:true};
  let domainCalls=0;
  const execute=(name,args)=>executeSupplied([descriptor],{
    [descriptor.name]:a=>{domainCalls++;return {amount:a.amount,label:a.detail.label};}
  },name,args);
  registerSupplied([descriptor],execute,{
    registerTool:(name,metadata,handler)=>registrations.set(name,{metadata,handler})
  },{z,jsonText:x=>x,appToolMeta:meta});
  return {...registrations.get(descriptor.name),meta,count:()=>domainCalls};
}

test("shared registrar preserves full declared strict root and nested schemas",()=>{
  const {metadata,meta}=fixture();
  assert.equal(metadata.inputSchema.strictObject,true,
    "the SDK must receive the complete strict object, not its raw shape");
  assert.equal(metadata.inputSchema.shape.detail.strictObject,true);
  assert.equal(metadata.annotations,READ_ONLY);
  assert.equal(metadata._meta,meta);
});
test("existing callback preserves the typed success result and provider evidence status",async()=>{
  const f=fixture(),r=await f.handler({amount:200,detail:{label:"fixture"}});
  assert.equal(r.ok,true);
  assert.deepEqual(r.result,{amount:200,label:"fixture"});
  assert.equal(r.provider_status,"not_configured");
  assert.equal(r.provider_action,"none");
  assert.equal(f.count(),1);
});
test("direct callback still rejects arguments outside its existing input contract before calculation",async()=>{
  const f=fixture();
  const r=await f.handler({amount:200,detail:{label:"fixture"},extra_note:"typo"});
  assert.equal(r.isError,true);
  assert.equal(JSON.parse(r.content[0].text).error,"unknown_argument");
  assert.equal(f.count(),0);
});
