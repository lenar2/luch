import test from "node:test";
import assert from "node:assert/strict";
import {prepareForm,analyzeForm,executeFormIntelligence,FORM_INTELLIGENCE_NAMES} from "../app/core_form_intelligence.mjs";
const form={id:"feedback",title:"Feedback",version:1,fields:[
  {id:"score",label:"Score",type:"number",required:true},
  {id:"choice",label:"Choice",type:"single",required:false,options:["yes","no"]},
  {id:"topics",label:"Topics",type:"multiple",required:false,options:["A","B"]},
  {id:"note",label:"Note",type:"text",required:false}
]};
test("create editable draft without external publication",()=>assert.deepEqual(prepareForm({form}),{ok:true,status:"draft",form,external_published:false}));
test("versioned edit requires same ID and exact next revision",()=>{
  assert.equal(prepareForm({form:{...form,version:2},previous:form}).form.version,2);
  assert.throws(()=>prepareForm({form:{...form,version:3},previous:form}),/revision/);
});
test("aggregate valid values and reject duplicates, missing and stale",()=>{
  const r=analyzeForm({form,responses:[
    {id:"a",version:1,answers:{score:2,choice:"yes",topics:["A","B"],note:"private"}},
    {id:"b",version:1,answers:{score:4,choice:"no",topics:["B"]}},
    {id:"a",version:1,answers:{score:99}},
    {id:"c",version:1,answers:{}},
    {id:"d",version:2,answers:{score:5}}
  ]});
  assert.equal(r.accepted,2);assert.equal(r.rejected.length,3);
  assert.equal(r.fields[0].mean,3);assert.equal(r.fields[2].counts[1].count,2);
  assert.equal(r.fields[3].answered,1);assert.ok(!JSON.stringify(r).includes("private"));
});
test("invalid options and duplicated field IDs rejected",()=>{
  assert.throws(()=>prepareForm({form:{...form,fields:[form.fields[0],form.fields[0]]}}),/invalid_field/);
  assert.throws(()=>prepareForm({form:{...form,fields:[{...form.fields[1],options:["yes","yes"]}]}}),/invalid_options/);
});
test("dispatch typed tools and rejects unknown tool",async()=>{
  assert.equal(FORM_INTELLIGENCE_NAMES.length,2);
  assert.equal((await executeFormIntelligence("form_prepare_definition",{form})).ok,true);
  assert.equal((await executeFormIntelligence("unknown",{})).ok,false);
});
