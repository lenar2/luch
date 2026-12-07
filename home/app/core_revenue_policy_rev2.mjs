import {id,str,stamp,en,integer,bool,list,shape,READ_ONLY,unique,instant,observed,executeSupplied,registerSupplied,fail} from './core_getcourse_supplied_data.mjs';
const kind=en('customer','content','conversation','deal','order','payment','entitlement');
const node=shape({id,kind,account_ref:id,source_ref:str(512)});
const edge=shape({id,from:id,to:id,source_ref:str(512)});
const money=integer(0,1000000000000);
const channel=shape({channel:id,currency:str(3),budget_minor:money,spent_minor:money,min_margin_bps:integer(0,10000),tone:str(300),deadline:stamp,allowed_actions:list(id,40)});
const offer=shape({offer_id:id,title:str(300),currency:str(3),price_minor:money,cost_minor:money,available:bool,need_ids:list(id,50),obligations:list(str(300),30),source_ref:str(512)});
const def=(name,title,description,fid,inputSchema)=>({name,title,description,inputSchema,annotations:READ_ONLY,fid});
const defs=[
 def('revenue_customer_evidence_map','Customer evidence map','Review explicitly supplied linked identifiers; never infer identity.','F416',shape({account_ref:id,customer_id:id,nodes:list(node,500,1),edges:list(edge,1000)})),
 def('revenue_business_policy_review','Review channel business rules','Evaluate supplied channel budgets, deadlines, goals and allowed actions; advisory only.','F419',shape({as_of:stamp,goal_minor:money,confirmed_minor:money,currency:str(3),channels:list(channel,50,1)})),
 def('revenue_next_offer_draft','Rank relevant offer drafts','Rank supplied available offers by stated needs and net margin; never contact or sell.','F424',shape({currency:str(3),need_ids:list(id,50,1),min_margin_bps:integer(0,10000),offers:list(offer,300,1)}))
];
export const REV2_DESCRIPTORS=defs.map(({fid,...d})=>d);
export const REV2_REQUIREMENTS=Object.fromEntries(defs.map(d=>[d.name,[d.fid]]));
export const REV2_SKILL={id:'luch-revenue-operations',tools:defs.map(d=>d.name),requirements:defs.map(d=>d.fid)};
function map(a){
 unique(a.nodes,x=>x.id,'nodes');unique(a.edges,x=>x.id,'edges');
 const nodes=new Map(a.nodes.map(n=>[n.id,n]));const root=nodes.get(a.customer_id);
 if(!root||root.kind!=='customer'||root.account_ref!==a.account_ref)fail('invalid_customer','customer_id');
 const valid=[],rejected=[];
 for(const e of a.edges){const l=nodes.get(e.from),r=nodes.get(e.to);if(!l||!r||l.account_ref!==a.account_ref||r.account_ref!==a.account_ref||l.id===r.id||(l.kind==='customer'&&l.id!==root.id)||(r.kind==='customer'&&r.id!==root.id)){rejected.push(e.id);continue;}valid.push(e);}
 const reached=new Set([root.id]);let changed=true;while(changed){changed=false;for(const e of valid){if(reached.has(e.from)||reached.has(e.to)){for(const k of [e.from,e.to])if(!reached.has(k)){reached.add(k);changed=true;}}}}
 return {customer_id:root.id,nodes:a.nodes.filter(n=>reached.has(n.id)),links:valid.filter(e=>reached.has(e.from)&&reached.has(e.to)),unlinked_ids:a.nodes.filter(n=>n.account_ref===a.account_ref&&!reached.has(n.id)).map(n=>n.id),rejected_link_ids:rejected,identity_inference:false};
}
function policy(a){const now=instant(a.as_of,'as_of');unique(a.channels,x=>x.channel,'channels');const goal=a.confirmed_minor>=a.goal_minor;return {goal_reached:goal,channels:a.channels.map(c=>{const expired=instant(c.deadline,'deadline')<now,remaining=Math.max(0,c.budget_minor-c.spent_minor),matched=c.currency===a.currency;return {...c,remaining_minor:remaining,decision:goal?'goal_reached':!matched?'currency_mismatch':expired?'deadline_passed':remaining===0?'budget_exhausted':'review',eligible_actions:goal||!matched||expired||remaining===0?[]:c.allowed_actions};}),action:'none'};}
function offers(a){unique(a.offers,x=>x.offer_id,'offers');const needs=new Set(a.need_ids);const rows=a.offers.map(o=>{const matched=[...new Set(o.need_ids.filter(x=>needs.has(x)))];const net=o.price_minor-o.cost_minor;const margin=o.price_minor?Number(BigInt(net)*10000n/BigInt(o.price_minor)):null;return {...o,matched_need_ids:matched,net_minor:net,margin_bps:margin,eligible:o.available&&o.currency===a.currency&&matched.length>0&&margin!==null&&BigInt(net)*10000n>=BigInt(a.min_margin_bps)*BigInt(o.price_minor)};});return {candidates:rows.filter(x=>x.eligible).sort((a,b)=>b.matched_need_ids.length-a.matched_need_ids.length||b.net_minor-a.net_minor||a.offer_id.localeCompare(b.offer_id)),excluded:rows.filter(x=>!x.eligible).map(x=>x.offer_id),action:'none'};}
const handlers={revenue_customer_evidence_map:map,revenue_business_policy_review:policy,revenue_next_offer_draft:offers};
export const executeREV2=(name,args)=>executeSupplied(REV2_DESCRIPTORS,handlers,name,args);
export const registerRevenueREV2Port=(s,deps)=>registerSupplied(REV2_DESCRIPTORS,executeREV2,s,deps);
