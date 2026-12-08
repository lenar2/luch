import test from "node:test";
import assert from "node:assert/strict";
import {GETCOURSE_GC5_NAMES,GETCOURSE_GC5_REQUIREMENTS,GETCOURSE_GC5_SKILL,executeGetcourseGC5,
  registerGetcourseGC5Port} from "../app/core_getcourse_gc5.mjs";
const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
const args={school_id:"fixture",as_of:"2026-12-07T10:00:00Z",orders:[],payments:[]};
test("one composition registers exact ten names on both isolated gateway seams",async()=>{
  assert.equal(GETCOURSE_GC5_NAMES.length,10);
  assert.equal(new Set(GETCOURSE_GC5_NAMES).size,10);
  assert.deepEqual(GETCOURSE_GC5_SKILL.requirements,["F351","F352","F353","F354","F379"]);
  assert.equal(Object.keys(GETCOURSE_GC5_REQUIREMENTS).length,10);
  for(const port of [9253,9254]){
    const calls=new Map();
    registerGetcourseGC5Port({registerTool:(name,metadata,handler)=>{
      assert.equal(calls.has(name),false);calls.set(name,{metadata,handler});
    }},{z,jsonText:x=>x,appToolMeta:{fixture_port:port}});
    assert.deepEqual([...calls.keys()],GETCOURSE_GC5_NAMES);
    const r=await calls.get("getcourse_unpaid_order_review").handler(args);
    assert.equal(r.ok,true);assert.equal(r.provider_status,"not_configured");
    assert.deepEqual(r.result.rows,[]);
  }
  assert.equal(executeGetcourseGC5("not_a_tool",{}).error,"unknown_getcourse_tool");
});
