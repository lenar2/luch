/** LUCH INB2 / F310,F311: supplied issue correlation and human-draft merge preview. */
import {
  str,id,stamp,sha,en,nullable,list,shape,READ_ONLY,unique,scope,
  instant,observed,canonicalText,digest,artifact,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
const ref=str(512);
const issueCase=shape({
  account_ref:id,case_ref:id,channel_ref:id,thread_ref:id,issue_ref:nullable(id),
  issue_link_status:en("verified","candidate","unknown"),link_source_ref:nullable(ref),
  state:en("open","resolved","unknown"),source_ref:ref
});
const actionReceipt=shape({
  account_ref:id,receipt_ref:id,case_ref:id,issue_ref:id,action_key:id,
  action_kind:en("answer","order_review","access_review","refund_review","handoff_review"),
  attempt_ref:id,status:en("accepted","confirmed","failed","unknown"),observed_at:stamp,source_ref:ref
});
const section=shape({section_id:id,text:str(6000)});
const revision=shape({
  account_ref:id,thread_ref:id,draft_ref:id,revision_ref:id,common_base_ref:nullable(id),
  author:en("human","assistant","unknown"),observed_at:stamp,sections:list(section,60),source_ref:ref
});
const contextEvent=shape({
  event_ref:id,kind:en("new_incoming_message","responsible_changed","both"),observed_at:stamp,
  new_message_ref:nullable(id),previous_responsible_ref:nullable(id),new_responsible_ref:nullable(id),source_ref:ref
});
export const INB2_CONTINUITY_DEFS=[
  {name:"inbox_repeated_issue_review",title:"Review explicitly linked repeated issues",
    description:"Group exact supplied verified issue links across channel threads and review duplicate action evidence. Does not merge contacts or execute actions.",
    requirements:["F310"],annotations:READ_ONLY,inputSchema:shape({
      as_of:stamp,account_ref:id,cases:list(issueCase,500,1),receipts:list(actionReceipt,1000)
    })},
  {name:"inbox_draft_continuity_preview",title:"Safely preview a merged draft revision",
    description:"Three-way merge supplied base/current/proposed sections, preserve current human changes and context event references, and expose conflicts. Never saves or overwrites a draft.",
    requirements:["F311"],annotations:READ_ONLY,inputSchema:shape({
      as_of:stamp,account_ref:id,thread_ref:id,draft_ref:id,base:revision,current:revision,proposal:revision,
      expected_base_digest:sha,context_event:contextEvent,proposal_context_event_ref:nullable(id)
    })}
];
function issues(a){
  const now=instant(a.as_of,"as_of");unique(a.cases,c=>c.case_ref,"cases");unique(a.receipts,r=>r.receipt_ref,"receipts");
  const cases=new Map(),groups=new Map(),uncertain=[];
  for(const [i,c] of a.cases.entries()){
    scope(c,a,["account_ref"],"cases["+i+"]");cases.set(c.case_ref,c);
    if(c.issue_ref===null||c.issue_link_status!=="verified"||c.link_source_ref===null){
      uncertain.push({case_ref:c.case_ref,thread_ref:c.thread_ref,reason:"verified_issue_link_not_established"});continue;
    }
    if(!groups.has(c.issue_ref))groups.set(c.issue_ref,[]);
    groups.get(c.issue_ref).push(c);
  }
  const actions=new Map(),unmatched=[];
  for(const [i,r] of a.receipts.entries()){
    scope(r,a,["account_ref"],"receipts["+i+"]");observed(r.observed_at,now,"receipts["+i+"].observed_at");
    const c=cases.get(r.case_ref);
    if(!c||c.issue_ref!==r.issue_ref||c.issue_link_status!=="verified"||c.link_source_ref===null){
      unmatched.push({receipt_ref:r.receipt_ref,reason:"receipt_issue_scope_unverified"});continue;
    }
    const k=canonicalText([r.issue_ref,r.action_kind,r.action_key]);
    if(!actions.has(k))actions.set(k,[]);
    actions.get(k).push({...r,channel_ref:c.channel_ref,thread_ref:c.thread_ref});
  }
  const actionRows=[...actions.values()].map(rs=>{
    const attempts=new Map();
    for(const r of rs){
      const key=canonicalText([r.channel_ref,r.thread_ref,r.attempt_ref]);
      if(!attempts.has(key))attempts.set(key,[]);
      attempts.get(key).push(r);
    }
    const states=[...attempts.values()].map(xs=>{
      xs.sort((a,b)=>cmp(a.observed_at,b.observed_at)||cmp(a.receipt_ref,b.receipt_ref));
      const last=xs.at(-1),latest=xs.filter(x=>x.observed_at===last.observed_at);
      const conflict=new Set(latest.map(x=>x.status)).size>1||xs.some(x=>x.status==="confirmed")&&last.status!=="confirmed";
      return {attempt_ref:last.attempt_ref,channel_ref:last.channel_ref,thread_ref:last.thread_ref,
        status:conflict?"conflicting":last.status,receipt_refs:latest.map(x=>x.receipt_ref),source_refs:latest.map(x=>x.source_ref)};
    });
    const confirmed=states.filter(x=>x.status==="confirmed").length;
    const status=states.some(x=>x.status==="conflicting")?"conflicting_receipts":
      confirmed>1?"multiple_confirmed_attempts":confirmed===1&&states.some(x=>["accepted","unknown"].includes(x.status))?"confirmed_with_unresolved_attempt":confirmed===1?"confirmed_existing_action":
      states.some(x=>["accepted","unknown"].includes(x.status))?"existing_action_unresolved":"failed_receipts_only";
    return {issue_ref:rs[0].issue_ref,action_kind:rs[0].action_kind,action_key:rs[0].action_key,status,attempts:states,
      affected_case_refs:[...new Set(rs.map(x=>x.case_ref))],recommendation:status==="confirmed_existing_action"?"do_not_duplicate_confirmed_action":"review_existing_receipts_before_any_repeat"};
  });
  const rows=[...groups].map(([issue_ref,cs])=>{
    const threads=new Set(cs.map(c=>canonicalText([c.channel_ref,c.thread_ref])));
    return {issue_ref,distinct_thread_count:threads.size,repeated_issue:threads.size>1,
      cases:cs.map(c=>({case_ref:c.case_ref,channel_ref:c.channel_ref,thread_ref:c.thread_ref,state:c.state,source_ref:c.source_ref,link_source_ref:c.link_source_ref})),
      action_reviews:actionRows.filter(x=>x.issue_ref===issue_ref)};
  }).sort((a,b)=>b.distinct_thread_count-a.distinct_thread_count||cmp(a.issue_ref,b.issue_ref));
  const doc={schema:"luch.inbox-repeated-issue.v1",as_of:a.as_of,account_ref:a.account_ref,issues:rows,
    uncertain_cases:uncertain,unmatched_receipts:unmatched,identity_merge_performed:false,external_action_performed:false};
  return {...doc,artifact:artifact("luch-repeated-issues.json","application/json",doc)};
}
function mergeDraft(a){
  const now=instant(a.as_of,"as_of");
  for(const [k,r] of [["base",a.base],["current",a.current],["proposal",a.proposal]]){
    scope(r,a,["account_ref","thread_ref","draft_ref"],k);observed(r.observed_at,now,k+".observed_at");
    unique(r.sections,s=>s.section_id,k+".sections");
  }
  const event=a.context_event;
  const eventTime=observed(event.observed_at,now,"context_event.observed_at");
  if((event.kind==="new_incoming_message"||event.kind==="both")&&event.new_message_ref===null)
    fail("missing_new_message_ref","context_event");
  if((event.kind==="responsible_changed"||event.kind==="both")&&event.previous_responsible_ref===event.new_responsible_ref)
    fail("assignee_change_not_evidenced","context_event");
  const actual=digest(canonicalText(a.base.sections)),currentDigest=digest(canonicalText(a.current.sections));
  if(actual!==a.expected_base_digest)fail("base_digest_mismatch","expected_base_digest");
  if(a.current.revision_ref===a.base.revision_ref&&currentDigest!==actual)
    fail("current_base_revision_content_conflict","current.revision_ref");
  const currentHasBase=a.current.common_base_ref===a.base.revision_ref||
    a.current.revision_ref===a.base.revision_ref&&currentDigest===actual;
  if(!currentHasBase||a.proposal.common_base_ref!==a.base.revision_ref)fail("common_base_not_established","current_or_proposal");
  if(a.proposal.revision_ref===a.current.revision_ref||a.proposal.revision_ref===a.base.revision_ref)
    fail("proposal_revision_not_distinct","proposal.revision_ref");
  const maps=[a.base,a.current,a.proposal].map(r=>new Map(r.sections.map(s=>[s.section_id,s.text])));
  const keys=[...new Set([...maps[1].keys(),...maps[2].keys(),...maps[0].keys()])];
  const merged=new Map(),conflicts=[],changes=[];
  for(const k of keys){
    const [b,c,p]=maps.map(m=>m.has(k)?m.get(k):null);
    if(c===p){if(c!==null)merged.set(k,c);continue;}
    if(p===b){if(c!==null)merged.set(k,c);changes.push({section_id:k,kind:"keep_current_edit"});continue;}
    if(c===b){if(p!==null)merged.set(k,p);changes.push({section_id:k,kind:"proposed_nonconflicting_change"});continue;}
    if(c!==null)merged.set(k,c);
    conflicts.push({section_id:k,base_text:b,current_text:c,proposed_text:p,preview_preserves:"current"});
  }
  const currentOrder=a.current.sections.map(x=>x.section_id).filter(k=>merged.has(k));
  const commonCurrent=currentOrder.filter(k=>maps[2].has(k));
  const proposedCommon=a.proposal.sections.map(x=>x.section_id).filter(k=>commonCurrent.includes(k));
  const orderReview=canonicalText(commonCurrent)!==canonicalText(proposedCommon);
  const proposalOrder=a.proposal.sections.map(x=>x.section_id).filter(k=>merged.has(k));
  const currentKeys=new Set(currentOrder);
  const insertions=new Map();
  let pending=[];
  for(const key of proposalOrder){
    if(!currentKeys.has(key))pending.push(key);
    else if(!orderReview&&pending.length){
      insertions.set(key,pending);
      pending=[];
    }
  }
  const previewOrder=[...currentOrder.flatMap(key=>[...(insertions.get(key)??[]),key]),...pending];
  const sections=previewOrder.map(k=>({section_id:k,text:merged.get(k)}));
  const contextReview=a.proposal_context_event_ref!==event.event_ref||
    instant(a.proposal.observed_at,"proposal.observed_at")<eventTime;
  const doc={schema:"luch.inbox-draft-continuity.v1",as_of:a.as_of,account_ref:a.account_ref,thread_ref:a.thread_ref,draft_ref:a.draft_ref,
    base_revision_ref:a.base.revision_ref,expected_current_revision_ref:a.current.revision_ref,expected_current_digest:currentDigest,
    proposal_revision_ref:a.proposal.revision_ref,context_event:a.context_event,
    status:conflicts.length||orderReview?"conflicts_require_review":contextReview?"new_context_requires_review":"clean_preview",
    context_review_needed:contextReview,order_review_needed:orderReview,sections,preview_digest:digest(canonicalText(sections)),
    changes,conflicts,current_draft_overwritten:false,draft_saved:false};
  return {...doc,artifact:artifact("luch-draft-continuity-preview.json","application/json",doc)};
}
export const INB2_CONTINUITY_HANDLERS={inbox_repeated_issue_review:issues,inbox_draft_continuity_preview:mergeDraft};
