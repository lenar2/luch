import test from "node:test";
import assert from "node:assert/strict";
import {GETCOURSE_GC5_8_DESCRIPTORS,GETCOURSE_GC5_8_NAMES,GETCOURSE_GC5_8_REQUIREMENTS,
  GETCOURSE_GC5_8_SKILL,GETCOURSE_GC5_8_INTENT_HINTS,executeGetcourseGC5_8,registerGetcourseGC5_8Port} from "../app/core_getcourse_gc5_gc8.mjs";
import {GETCOURSE_COURSE_ASSETS_SKILL} from "../app/core_getcourse_course_assets.mjs";
const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
test("GC5–GC8 registers 26 operations while preserving the two existing ownership scopes",async()=>{
  assert.equal(GETCOURSE_GC5_8_NAMES.length,26);assert.equal(new Set(GETCOURSE_GC5_8_NAMES).size,26);
  assert.equal(Object.keys(GETCOURSE_GC5_8_REQUIREMENTS).length,26);
  assert.deepEqual(GETCOURSE_GC5_8_SKILL.requirements,["F191","F192",...Array.from({length:17},(_,i)=>"F"+(351+i)),"F379"]);
  assert.equal(GETCOURSE_COURSE_ASSETS_SKILL.id,"luch-school-curator");
  assert.deepEqual(GETCOURSE_COURSE_ASSETS_SKILL.requirements,["F375","F376","F377","F378"]);
  const assigned=[...GETCOURSE_GC5_8_SKILL.requirements,...GETCOURSE_COURSE_ASSETS_SKILL.requirements];
  assert.equal(new Set(assigned).size,assigned.length);
  assert.deepEqual(assigned.sort(),[...new Set(Object.values(GETCOURSE_GC5_8_REQUIREMENTS).flat())].sort());
  assert.equal(GETCOURSE_GC5_8_SKILL.id,"luch-getcourse-sales");
  assert.ok(GETCOURSE_GC5_8_DESCRIPTORS.every(d=>d.name.startsWith("getcourse_")&&d.annotations.readOnlyHint));
  assert.equal(new Set(GETCOURSE_GC5_8_INTENT_HINTS).size,GETCOURSE_GC5_8_INTENT_HINTS.length);
  for(const port of [9253,9254]){
    const calls=new Map();registerGetcourseGC5_8Port({registerTool:(name,metadata,handler)=>{assert.equal(calls.has(name),false);calls.set(name,handler);}},{z,jsonText:x=>x,appToolMeta:{fixture_port:port}});
    assert.deepEqual([...calls.keys()],GETCOURSE_GC5_8_NAMES);
    const r=await calls.get("getcourse_unpaid_order_review")({school_id:"fixture",as_of:"2026-12-07T10:00:00Z",orders:[],payments:[]});
    assert.equal(r.ok,true);assert.equal(r.provider_status,"not_configured");
    assert.deepEqual(executeGetcourseGC5_8("getcourse_unknown",{}),{ok:false,error:"unknown_getcourse_tool"});
  }
});
