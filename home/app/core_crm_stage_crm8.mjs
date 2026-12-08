/** CRM8: supplied snapshot, literal field evidence and stage-event review. */
import {str,id,stamp,sha,en,nullable,list,shape,READ_ONLY,unique,scope,instant,observed,
  digest,artifact,fail,executeSupplied,registerSupplied,cmp} from "./core_getcourse_supplied_data.mjs";
const ref=str(512),sc={account_ref:id,workspace_ref:id},base={...sc,as_of:stamp},w={...sc,observed_at:stamp,source_ref:ref};
const deal=shape({...w,deal_ref:id,stage_ref:id,revision_ref:id,state:en("open","won","lost","unknown")});
const change=shape({...w,event_ref:id,deal_ref:id,from_stage_ref:id,to_stage_ref:id,occurred_at:stamp});
const excerpt=shape({...w,deal_ref:id,excerpt_ref:id,text:str(10000),text_sha256:sha});
const candidate=shape({candidate_ref:id,field:en("need","budget","deadline"),excerpt_ref:id,quote:str(4000),value_literal:str(1000),source_ref:ref});
const eventKind=en("meeting_confirmed","proposal_sent","payment_confirmed");
const event=shape({...w,event_ref:id,deal_ref:id,kind:eventKind,status:en("confirmed","pending","failed","unknown"),occurred_at:stamp,record_revision_ref:id});
const rule=shape({rule_ref:id,from_stage_ref:id,to_stage_ref:id,kind:eventKind,source_ref:ref});
const defs=[
  {name:"crm_stage_snapshot_report",title:"Report supplied deal stages and observed changes",
    description:"Aggregate supplied current deal snapshots and observed dated stage transitions with exact IDs. No forecast or provider read.",
    requirements:["F200"],annotations:READ_ONLY,inputSchema:shape({...base,period_start:stamp,period_end:stamp,deals:list(deal,1000),changes:list(change,2000)})},
  {name:"crm_literal_field_review",title:"Review literal CRM field evidence",
    description:"Review candidate need, budget or deadline literal values against exact supplied same-deal excerpts; preserve conflicts and unknowns. No CRM update.",
    requirements:["F331"],annotations:READ_ONLY,inputSchema:shape({...base,deal_ref:id,excerpts:list(excerpt,100),candidates:list(candidate,200)})},
  {name:"crm_stage_event_review",title:"Review stage transition evidence",
    description:"Review one explicit rule against current supplied deal revision and matching confirmed event evidence; produce a preview only, no stage change.",
    requirements:["F332"],annotations:READ_ONLY,inputSchema:shape({...base,current:deal,expected_revision_ref:id,rules:list(rule,100),events:list(event,200)})}
];
function check(a,x,key,ks=Object.keys(sc)){scope(x,a,ks,key);observed(x.observed_at,instant(a.as_of,"as_of"),key+".observed_at");}
function out(a,kind,data){const doc={schema:"luch."+kind+".v1",account_ref:a.account_ref,workspace_ref:a.workspace_ref,as_of:a.as_of,...data,external_action_performed:false};
  return {...doc,artifact:artifact(kind+".json","application/json",doc)};}
function snapshot(a){
  const start=instant(a.period_start,"period_start"),end=instant(a.period_end,"period_end"),now=instant(a.as_of,"as_of");
  if(start>end||end>now)fail("invalid_report_period","period_end");
  unique(a.deals,d=>d.deal_ref,"deals");unique(a.changes,c=>c.event_ref,"changes");
  const stageMap=new Map(),deals=new Map(),unknownChanges=[],groups=new Map();
  for(const d of a.deals){check(a,d,"deals");deals.set(d.deal_ref,d);
    if(!stageMap.has(d.stage_ref))stageMap.set(d.stage_ref,{stage_ref:d.stage_ref,open:0,won:0,lost:0,unknown:0,deal_refs:[]});
    const row=stageMap.get(d.stage_ref);row[d.state]++;row.deal_refs.push(d.deal_ref);
  }
  for(const e of a.changes){check(a,e,"changes");const time=observed(e.occurred_at,instant(e.observed_at,"observed_at"),"occurred_at");
    if(time<start||time>end)continue;
    if(!deals.has(e.deal_ref)){unknownChanges.push({event_ref:e.event_ref,reason:"deal_snapshot_not_supplied",source_ref:e.source_ref});continue;}
    if(e.from_stage_ref===e.to_stage_ref){unknownChanges.push({event_ref:e.event_ref,reason:"stage_unchanged",source_ref:e.source_ref});continue;}
    const key=JSON.stringify([e.from_stage_ref,e.to_stage_ref]);if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(e);
  }
  return out(a,"crm-stage-snapshot",{period_start:a.period_start,period_end:a.period_end,stage_rows:[...stageMap.values()],
    changes:[...groups.values()].map(g=>({from_stage_ref:g[0].from_stage_ref,to_stage_ref:g[0].to_stage_ref,event_count:g.length,
      unique_deal_count:new Set(g.map(e=>e.deal_ref)).size,events:g})),unknown_changes:unknownChanges,
    snapshot_sources:a.deals.map(({deal_ref,revision_ref,source_ref})=>({deal_ref,revision_ref,source_ref})),coverage_complete:false});
}
const literalSegmenter=new Intl.Segmenter(undefined,{granularity:"word"});
export function includesExactLiteral(text,literal){
  const core=literal.trim();
  if(!core)return false;
  const segments=literalSegmenter.segment(text),startsWithNumber=/^\p{N}/u.test(core);
  const leading=literal.length-literal.trimStart().length;
  for(let offset=text.indexOf(literal);offset!==-1;offset=text.indexOf(literal,offset+1)){
    const start=offset+leading,end=start+core.length;
    if(segments.containing(start)?.index!==start)continue;
    if(end<text.length&&segments.containing(end)?.index!==end)continue;
    if(startsWithNumber&&/[+\-−]/u.test(text[start-1]??""))continue;
    // A grouping space may create a segment boundary inside one amount.
    if (/^\p{Nd}{3}(?!\p{Nd})/u.test(text.slice(start)) && /\p{Nd}[ \u00a0\u202f]$/u.test(text.slice(0,start))) continue;
    if (/\p{Nd}$/u.test(core) && /^[ \u00a0\u202f]\p{Nd}{3}(?!\p{Nd})/u.test(text.slice(end))) continue;
    return true;
  }
  return false;
}
function fields(a){
  unique(a.excerpts,e=>e.excerpt_ref,"excerpts");unique(a.candidates,c=>c.candidate_ref,"candidates");
  const xs=new Map();
  for(const e of a.excerpts){check(a,e,"excerpts",[...Object.keys(sc),"deal_ref"]);if(digest(e.text)!==e.text_sha256)fail("excerpt_digest_mismatch","excerpts");xs.set(e.excerpt_ref,e);}
  const rows=["need","budget","deadline"].map(field=>{
    const accepted=[],unmatched=[];
    for(const c of a.candidates.filter(c=>c.field===field)){
      const e=xs.get(c.excerpt_ref);
      if(e&&includesExactLiteral(e.text,c.quote)&&includesExactLiteral(c.quote,c.value_literal))
        accepted.push({...c,excerpt_source_ref:e.source_ref});
      else unmatched.push({candidate_ref:c.candidate_ref,reason:!e?"excerpt_missing":"literal_evidence_missing"});
    }
    const values=[...new Set(accepted.map(c=>c.value_literal))];
    return {field,status:values.length>1?"conflicting_literals":values.length===1?"literal_supplied":"unknown",
      proposed_literal:values.length===1?values[0]:null,accepted,unmatched};
  });
  return out(a,"crm-literal-field",{deal_ref:a.deal_ref,fields:rows,semantic_interpretation_verified:false,crm_written:false});
}
function stage(a){
  const d=a.current;check(a,d,"current");unique(a.rules,r=>r.rule_ref,"rules");unique(a.events,e=>e.event_ref,"events");
  const matched=[],excluded=[];
  for(const e of a.events){check(a,e,"events");observed(e.occurred_at,instant(e.observed_at,"observed_at"),"occurred_at");
    if(e.deal_ref!==d.deal_ref||e.record_revision_ref!==d.revision_ref||e.status!=="confirmed"){
      excluded.push({event_ref:e.event_ref,reason:e.deal_ref!==d.deal_ref?"different_deal":e.record_revision_ref!==d.revision_ref?"different_revision":"unconfirmed_event",source_ref:e.source_ref});continue;}
    for(const r of a.rules)if(r.from_stage_ref===d.stage_ref&&r.kind===e.kind&&r.to_stage_ref!==d.stage_ref)
      matched.push({rule_ref:r.rule_ref,from_stage_ref:r.from_stage_ref,to_stage_ref:r.to_stage_ref,event_ref:e.event_ref,event_source_ref:e.source_ref,rule_source_ref:r.source_ref});
  }
  const destinations=[...new Set(matched.map(m=>m.to_stage_ref))];
  const status=d.revision_ref!==a.expected_revision_ref?"current_revision_mismatch":d.state!=="open"?"deal_not_open":
    destinations.length>1?"conflicting_transitions":destinations.length===1?"supplied_transition_evidence":"no_confirmed_transition_evidence";
  return out(a,"crm-stage-event",{deal_ref:d.deal_ref,current_revision_ref:d.revision_ref,status,
    proposed_stage_ref:status==="supplied_transition_evidence"?destinations[0]:null,matched,excluded,stage_changed:false,provider_verified:false});
}
const handlers={crm_stage_snapshot_report:snapshot,crm_literal_field_review:fields,crm_stage_event_review:stage};
export const CRM8_DESCRIPTORS=defs.map(({requirements,...d})=>d);
export const CRM8_NAMES=defs.map(d=>d.name);
export const CRM8_REQUIREMENTS=Object.fromEntries(defs.map(d=>[d.name,d.requirements]));
export const CRM8_SKILL={id:"luch-crm-intelligence",requirements:defs.flatMap(d=>d.requirements),tools:CRM8_NAMES};
export const executeCrmCRM8=(name,args)=>executeSupplied(CRM8_DESCRIPTORS,handlers,name,args);
export const registerCrmCRM8Port=(s,deps)=>registerSupplied(CRM8_DESCRIPTORS,executeCrmCRM8,s,deps);
