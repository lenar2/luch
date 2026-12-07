import assert from 'node:assert/strict';
import {executeREV2,REV2_SKILL,REV2_DESCRIPTORS} from '../app/core_revenue_policy_rev2.mjs';
const run=(n,a)=>{const r=executeREV2(n,a);assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_action,'none');return r.result;};
const nodes=[{id:'c',kind:'customer',account_ref:'a',source_ref:'receipt'},{id:'o',kind:'order',account_ref:'a',source_ref:'order'},{id:'p',kind:'payment',account_ref:'a',source_ref:'payment'}];
assert.equal(run('revenue_customer_evidence_map',{account_ref:'a',customer_id:'c',nodes,edges:[{id:'e1',from:'c',to:'o',source_ref:'link'},{id:'e2',from:'o',to:'p',source_ref:'link'}]}).nodes.length,3);
assert.equal(run('revenue_business_policy_review',{as_of:'2026-12-07T07:00:00Z',goal_minor:100,confirmed_minor:100,currency:'USD',channels:[{channel:'web',currency:'USD',budget_minor:100,spent_minor:20,min_margin_bps:1000,tone:'friendly',deadline:'2026-12-08T00:00:00Z',allowed_actions:['draft']}]}).channels[0].eligible_actions.length,0);
assert.equal(run('revenue_next_offer_draft',{currency:'USD',need_ids:['n'],min_margin_bps:1000,offers:[{offer_id:'o',title:'Service',currency:'USD',price_minor:100,cost_minor:50,available:true,need_ids:['n'],obligations:['deliver'],source_ref:'catalog'}]}).candidates[0].net_minor,50);
assert.equal(REV2_DESCRIPTORS.length,3);assert.equal(REV2_SKILL.tools.length,3);
console.log('REV2: 3 positive fixtures passed');
