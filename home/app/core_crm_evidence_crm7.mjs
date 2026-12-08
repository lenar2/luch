/** CRM7: supplied evidence review only, no CRM/provider mutation. */
import {str,id,stamp,sha,en,integer,bool,nullable,list,shape,READ_ONLY,unique,scope,
  instant,observed,digest,canonicalText,artifact,fail,executeSupplied,registerSupplied,cmp}
  from "./core_getcourse_supplied_data.mjs";
import {includesExactLiteral} from "./core_crm_stage_crm8.mjs";
const ref=str(512),sc={account_ref:id,workspace_ref:id},base={...sc,as_of:stamp};
const witnessed={...sc,observed_at:stamp,source_ref:ref};
const caseRow=shape({...witnessed,case_ref:id,cohort_ref:id,deal_ref:nullable(id),
  link_verified:bool,support_outcome:en("resolved","unresolved","unknown")});
const sale=shape({...witnessed,deal_ref:id,status:en("won","lost","open","unknown")});
const document=shape({...witnessed,document_ref:id,revision_ref:id,sha256:sha});
const signature=shape({...witnessed,document_ref:id,revision_ref:id,document_sha256:sha,receipt_ref:id,
  status:en("sent","viewed","signed","declined","expired","unknown")});
const dealScope={...sc,deal_ref:id},meetBase={...base,deal_ref:id,meeting_ref:id};
const evidence=shape({...witnessed,deal_ref:id,evidence_ref:id,kind:en("history","material","question","decision"),
  text:str(6000),status:en("confirmed","open","unknown")});
const record=shape({...witnessed,deal_ref:id,meeting_ref:id,record_ref:id,record_sha256:sha,
  authorized:bool,segments:list(shape({segment_ref:id,speaker_ref:nullable(id),start_ms:integer(0,86400000),
    end_ms:integer(1,86400000),text:str(10000)}),300,1)});
const commitment=shape({commitment_ref:id,segment_ref:id,quote:str(4000),task_text:str(4000),
  responsible_ref:nullable(id),due_at:nullable(stamp),status:en("explicit","candidate","unknown"),source_ref:ref});
const defs=[
  {name:"crm_support_sales_cohort_review",title:"Compare supplied support and sales cohorts",
    description:"Aggregate supplied support outcomes and explicitly linked deal outcomes, separate unknown links and denominators; no causal claim.",
    requirements:["F235"],annotations:READ_ONLY,inputSchema:shape({...base,cases:list(caseRow,1000,1),sales:list(sale,1000)})},
  {name:"crm_signature_receipt_review",title:"Review exact document signature receipts",
    description:"Review supplied receipts against exact document version and digest; no signature, provider status fetch or legal validity assertion.",
    requirements:["F342"],annotations:READ_ONLY,inputSchema:shape({...base,document,receipts:list(signature,200)})},
  {name:"crm_meeting_evidence_brief",title:"Prepare an evidence-linked meeting brief",
    description:"Organize supplied deal history, materials, decisions and open questions for one meeting with source references. No scheduling or contact.",
    requirements:["F343"],annotations:READ_ONLY,inputSchema:shape({...meetBase,evidence:list(evidence,200)})},
  {name:"crm_meeting_commitment_review",title:"Review quoted meeting commitments",
    description:"Check supplied candidate commitments against an authorized original timed record and exact literal quote; no transcription, task write or outbound.",
    requirements:["F344"],annotations:READ_ONLY,inputSchema:shape({...meetBase,record,commitments:list(commitment,200)})}
];
function check(a,x,key,ks=Object.keys(sc)){scope(x,a,ks,key);observed(x.observed_at,instant(a.as_of,"as_of"),key+".observed_at");}
function out(a,kind,data){
  const doc={schema:"luch."+kind+".v1",...scoped(a),...data,external_action_performed:false};
  return {...doc,artifact:artifact(kind+".json","application/json",doc)};
}
const scoped=a=>({account_ref:a.account_ref,workspace_ref:a.workspace_ref,as_of:a.as_of});
function cohorts(a){
  unique(a.cases,x=>x.case_ref,"cases");unique(a.sales,x=>x.deal_ref,"sales");
  const sales=new Map(),groups=new Map(),dealCohorts=new Map();
  for(const s of a.sales){check(a,s,"sales");sales.set(s.deal_ref,s);}
  for(const c of a.cases){
    check(a,c,"cases");if(!groups.has(c.cohort_ref))groups.set(c.cohort_ref,[]);groups.get(c.cohort_ref).push(c);
    if(c.link_verified&&c.deal_ref!==null){if(!dealCohorts.has(c.deal_ref))dealCohorts.set(c.deal_ref,new Set());dealCohorts.get(c.deal_ref).add(c.cohort_ref);}
  }
  const cohorts=[...groups].map(([cohort_ref,cs])=>{
    const linked=new Map(),not_linked=[];let resolved=0,unresolved=0;
    for(const c of cs){
      if(c.support_outcome==="resolved")resolved++;if(c.support_outcome==="unresolved")unresolved++;
      const s=sales.get(c.deal_ref);
      if(!c.link_verified||!s||dealCohorts.get(c.deal_ref)?.size!==1){
        not_linked.push({case_ref:c.case_ref,source_ref:c.source_ref,reason:!c.link_verified?"unverified_link":!s?"missing_deal":"cross_cohort_deal"});continue;
      }
      if(!linked.has(s.deal_ref))linked.set(s.deal_ref,{...s,case_refs:[]});linked.get(s.deal_ref).case_refs.push(c.case_ref);
    }
    const ds=[...linked.values()],won=ds.filter(x=>x.status==="won").length,lost=ds.filter(x=>x.status==="lost").length;
    return {cohort_ref,case_count:cs.length,resolved,unresolved,unknown_support:cs.length-resolved-unresolved,
      unique_linked_deals:ds.length,won,lost,open_or_unknown:ds.length-won-lost,closed_deal_win_rate:won+lost?won/(won+lost):null,
      closed_deal_denominator:won+lost,linked_deals:ds,unlinked_cases:not_linked,
      review_suggestions:[...(not_linked.length?["review_missing_or_ambiguous_case_deal_links"]:[]),...(unresolved?["review_unresolved_support_cohort"]:[])]};
  });
  return out(a,"crm-support-sales-cohort",{cohorts,causal_effect_established:false});
}
function sig(a){
  const d=a.document;check(a,d,"document");unique(a.receipts,r=>r.receipt_ref,"receipts");
  const matching=[],unmatched=[];
  for(const r of a.receipts){check(a,r,"receipts");
    if(r.document_ref!==d.document_ref||r.revision_ref!==d.revision_ref||r.document_sha256!==d.sha256)
      unmatched.push({receipt_ref:r.receipt_ref,reason:"different_document_or_version",source_ref:r.source_ref});
    else matching.push(r);
  }
  matching.sort((x,y)=>cmp(x.observed_at,y.observed_at)||cmp(x.receipt_ref,y.receipt_ref));
  const terminal=new Set(matching.filter(x=>["signed","declined","expired"].includes(x.status)).map(x=>x.status));
  const latest=matching.at(-1),sameTime=latest?new Set(matching.filter(x=>x.observed_at===latest.observed_at).map(x=>x.status)):new Set();
  const conflict=sameTime.size>1||terminal.size>1||terminal.size===1&&latest&&!terminal.has(latest.status);
  return out(a,"crm-signature-receipt",{document:d,matching_receipts:matching,unmatched_receipts:unmatched,
    status:conflict?"conflicting_supplied_receipts":latest?"supplied_"+latest.status:"unknown",
    provider_verified:false,legal_validity_verified:false,signature_performed:false});
}
function brief(a){
  unique(a.evidence,e=>e.evidence_ref,"evidence");
  for(const e of a.evidence)check(a,e,"evidence",Object.keys(dealScope));
  const history=a.evidence.filter(e=>e.kind==="history").sort((x,y)=>cmp(x.observed_at,y.observed_at));
  const sections={history,materials:a.evidence.filter(x=>x.kind==="material"),decisions:a.evidence.filter(x=>x.kind==="decision"&&x.status==="confirmed"),
    open_questions:a.evidence.filter(x=>x.kind==="question"||x.kind==="decision"&&x.status!=="confirmed")};
  return out(a,"crm-meeting-brief",{deal_ref:a.deal_ref,meeting_ref:a.meeting_ref,sections,history_complete:false,meeting_scheduled:false});
}
function commitments(a){
  const r=a.record;check(a,r,"record",[...Object.keys(dealScope),"meeting_ref"]);
  if(!r.authorized)return out(a,"crm-meeting-commitments",{status:"not_configured",reviewed:[],tasks_created:false});
  if(digest(canonicalText(r.segments))!==r.record_sha256)fail("record_digest_mismatch","record");
  unique(r.segments,s=>s.segment_ref,"segments");unique(a.commitments,c=>c.commitment_ref,"commitments");
  const segments=new Map();for(const s of r.segments){if(s.start_ms>=s.end_ms)fail("invalid_segment","segments");segments.set(s.segment_ref,s);}
  const reviewed=a.commitments.map(c=>{
    const s=segments.get(c.segment_ref),literal=!!s&&includesExactLiteral(s.text,c.quote);
    if(c.due_at!==null)instant(c.due_at,"due_at");
    return {...c,status:literal&&c.status==="explicit"?"explicit_supplied_literal_evidence":literal?"candidate_requires_review":"quote_not_matched",
      segment_source:literal?{record_ref:r.record_ref,segment_ref:s.segment_ref,start_ms:s.start_ms,end_ms:s.end_ms,speaker_ref:s.speaker_ref,source_ref:r.source_ref}:null};
  });
  return out(a,"crm-meeting-commitments",{deal_ref:a.deal_ref,meeting_ref:a.meeting_ref,record_ref:r.record_ref,reviewed,
    interpretation_verified:false,tasks_created:false,transcription_performed:false});
}
const handlers={crm_support_sales_cohort_review:cohorts,crm_signature_receipt_review:sig,crm_meeting_evidence_brief:brief,crm_meeting_commitment_review:commitments};
export const CRM7_DESCRIPTORS=defs.map(({requirements,...d})=>d);
export const CRM7_NAMES=defs.map(d=>d.name);
export const CRM7_REQUIREMENTS=Object.fromEntries(defs.map(d=>[d.name,d.requirements]));
export const CRM7_SKILL={id:"luch-crm-intelligence",requirements:defs.flatMap(d=>d.requirements),tools:CRM7_NAMES};
export const executeCrmCRM7=(name,args)=>executeSupplied(CRM7_DESCRIPTORS,handlers,name,args);
export const registerCrmCRM7Port=(s,deps)=>registerSupplied(CRM7_DESCRIPTORS,executeCrmCRM7,s,deps);
