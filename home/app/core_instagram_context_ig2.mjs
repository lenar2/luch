/**
 * LUCH IG2 / F272, F274–F276, F290.
 * Supplied content/interaction/permission/revision evidence only.
 * Does not send, moderate, assign, publish or change account authority.
 */
import {
  str,id,stamp,sha,en,integer,nullable,list,shape,READ_ONLY,unique,
  instant,observed,scope,canonicalText,digest,artifact,iso,cmp,
  executeSupplied,registerSupplied,fail
} from "./core_getcourse_supplied_data.mjs";

const ref=str(512);
const phrase=str(240);
const category=en("question","product_interest","review","complaint","spam");
const severity=en("critical","high","normal","unknown");
const useType=en("repost","edit","promotional","editorial");
const incoming=shape({
  event_id:id,account_ref:id,origin:en("comment","direct","story_reply","mention"),
  content_id:nullable(id),content_revision:nullable(id),received_at:stamp,
  text:str(6000),source_ref:ref
});
const ownedContent=shape({
  account_ref:id,content_id:id,revision:id,kind:en("post","reel","story","carousel","other"),
  text:str(10000),published_at:stamp,offer_ids:list(id,40),source_ref:ref
});
const approvedBlock=shape({block_id:id,text:str(3000),source_ref:ref});
const offer=shape({
  account_ref:id,offer_id:id,title:str(300),availability:en("available","unavailable","unknown"),
  observed_at:stamp,valid_until:nullable(stamp),
  approved_blocks:list(approvedBlock,12),source_ref:ref
});
const comment=shape({
  comment_id:id,account_ref:id,media_id:id,text:str(6000),received_at:stamp,source_ref:ref
});
const rule=shape({
  rule_id:id,label:category,priority:integer(0,1000),
  phrases_all:list(phrase,20),phrases_any:list(phrase,40),exclude_phrases:list(phrase,20)
});
const assessment=shape({
  assessment_id:id,comment_id:id,label:category,evidence_quote:str(2000),
  method:en("caller_review","existing_model_candidate"),source_ref:ref
});
const escalationItem=shape({
  item_id:id,account_ref:id,comment_id:id,received_at:stamp,
  label:en("question","product_interest","review","complaint","spam","unknown"),
  classification_basis:en("supplied_rule_match","supplied_human_review","supplied_model_candidate","unknown"),
  severity,state:en("open","resolved","unknown"),evidence_quote:str(2000),source_ref:ref
});
const escalationRule=shape({
  severity,review_within_minutes:integer(1,10080),responsible_ref:nullable(id)
});
const mediaUse=shape({
  use_id:id,account_ref:id,asset_id:id,use_type:useType,channel:id,planned_at:stamp
});
const permission=shape({
  proof_id:id,account_ref:id,asset_id:id,scope_type:en("entire_asset","specific_use"),
  use_types:list(useType,4),channels:list(id,30),
  decision:en("granted","denied","withdrawn"),effective_at:stamp,
  recorded_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const section=shape({section_id:id,text:str(6000)});
const revision=shape({
  account_ref:id,asset_id:id,revision_id:id,observed_at:stamp,
  sections:list(section,50,1),source_ref:ref
});
const revisionComment=shape({
  comment_id:id,account_ref:id,asset_id:id,revision_id:id,section_id:nullable(id),
  text:str(2000),state:en("open","resolved","unknown"),observed_at:stamp,source_ref:ref
});
const review=shape({
  review_id:id,account_ref:id,asset_id:id,revision_id:id,section_digest:sha,
  reviewer_ref:id,decision:en("approved","changes_requested","commented"),
  observed_at:stamp,source_ref:ref
});
const def=(name,title,description,fid,inputSchema)=>({name,title,description,inputSchema,annotations:READ_ONLY,fid});
const DEFS=[
  def("instagram_incoming_content_context","Assemble incoming content context",
    "Build an evidence brief for one exact incoming interaction, its supplied content revision and relevant available offers. Never sends a reply.",
    "F272",shape({as_of:stamp,account_ref:id,incoming,content:list(ownedContent,60),offers:list(offer,100)})),
  def("instagram_comment_classification_review","Review classifications of supplied comments",
    "Classify supplied comments using explicit literal rules and evidenced supplied assessments; show conflicts and unknowns. No moderation or message action.",
    "F274",shape({as_of:stamp,account_ref:id,comments:list(comment,150,1),rules:list(rule,100),assessments:list(assessment,300)})),
  def("instagram_complaint_priority_review","Review complaint priority",
    "Prepare a priority review queue from supplied own-account complaint evidence and caller-defined severity/SLA/responsible rules. No actual assignment or contact.",
    "F275",shape({as_of:stamp,account_ref:id,items:list(escalationItem,300,1),rules:list(escalationRule,4)})),
  def("instagram_ugc_permission_review","Review supplied media-use permissions",
    "Reconcile exact supplied asset, channel, use, timing and grant/denial/withdrawal evidence. Does not request permission or publish media.",
    "F276",shape({as_of:stamp,account_ref:id,uses:list(mediaUse,200,1),permissions:list(permission,500)})),
  def("instagram_draft_revision_review","Review editable draft revisions",
    "Compare exact supplied draft revisions, comments and review receipts; output editable review bytes. Does not impose an approval gate or change the source draft.",
    "F290",shape({as_of:stamp,account_ref:id,asset_id:id,base:revision,candidate:revision,comments:list(revisionComment,250),reviews:list(review,200)}))
];
export const IG2_DESCRIPTORS=DEFS.map(({fid,...d})=>d);
export const IG2_NAMES=DEFS.map(d=>d.name);
export const IG2_REQUIREMENTS=Object.fromEntries(DEFS.map(d=>[d.name,[d.fid]]));
export const IG2_SKILL={id:"luch-instagram-intelligence",requirements:DEFS.map(d=>d.fid),tools:IG2_NAMES};
export const IG2_EXISTING_TOOL_HINT="instagram_";

function contextReview(a){
  const now=instant(a.as_of,"as_of");
  scope(a.incoming,a,["account_ref"],"incoming");
  const received=observed(a.incoming.received_at,now,"incoming.received_at");
  unique(a.content,x=>canonicalText([x.content_id,x.revision]),"content");
  unique(a.offers,x=>x.offer_id,"offers");
  for(const [i,c] of a.content.entries()){
    scope(c,a,["account_ref"],"content["+i+"]");observed(c.published_at,now,"content["+i+"].published_at");
    unique(c.offer_ids,x=>x,"content["+i+"].offer_ids");
  }
  for(const [i,o] of a.offers.entries()){
    scope(o,a,["account_ref"],"offers["+i+"]");const at=observed(o.observed_at,now,"offers["+i+"].observed_at");
    if(o.valid_until!==null&&instant(o.valid_until,"offers["+i+"].valid_until")<at)fail("invalid_validity","offers["+i+"]");
    unique(o.approved_blocks,b=>b.block_id,"offers["+i+"].approved_blocks");
  }
  const e=a.incoming;
  const candidates=a.content.filter(c=>c.content_id===e.content_id);
  const selected=e.content_revision===null?null:candidates.find(c=>c.revision===e.content_revision);
  const missing=[];
  if(!e.content_id)missing.push("source_content_not_supplied");
  else if(!candidates.length)missing.push("source_content_not_found");
  else if(!e.content_revision)missing.push("exact_revision_not_supplied");
  else if(!selected)missing.push("source_revision_not_found");
  else if(instant(selected.published_at,"selected.published_at")>received)missing.push("source_content_after_interaction");
  const exact=missing.length===0?selected:null;
  const offersById=new Map(a.offers.map(o=>[o.offer_id,o]));
  const references=(exact?.offer_ids??[]).map(offerId=>{
    const o=offersById.get(offerId);
    if(!o)return {offer_id:offerId,status:"not_supplied",approved_blocks:[]};
    const current=o.valid_until===null||instant(o.valid_until,"valid_until")>=now;
    const status=!current?"expired_observation":o.availability;
    return {offer_id:offerId,title:o.title,observed_at:o.observed_at,valid_until:o.valid_until,
      source_ref:o.source_ref,status,approved_blocks:status==="available"?o.approved_blocks:[]};
  });
  return {as_of:a.as_of,account_ref:a.account_ref,incoming:e,
    exact_content:exact,matching_revision_refs:candidates.map(c=>c.revision),
    content_status:exact?"exact_supplied_match":"not_configured",missing,
    relevant_offers:references,reply_sent:false};
}

function normalized(s){
  return (s.normalize("NFKC").toLowerCase().match(/[\p{L}\p{N}\p{M}]+/gu)||[]).join(" ");
}
function phraseSet(values,field){
  const n=values.map(normalized);
  if(n.some(x=>!x))fail("empty_normalized_phrase",field);
  return [...new Set(n)];
}
const hasPhrase=(text,phrase)=>(" "+text+" ").includes(" "+phrase+" ");
function classificationReview(a){
  const now=instant(a.as_of,"as_of");
  unique(a.comments,x=>x.comment_id,"comments");unique(a.rules,x=>x.rule_id,"rules");
  unique(a.assessments,x=>x.assessment_id,"assessments");
  const rules=a.rules.map((r,i)=>{
    const p="rules["+i+"]",all=phraseSet(r.phrases_all,p+".phrases_all"),any=phraseSet(r.phrases_any,p+".phrases_any"),exclude=phraseSet(r.exclude_phrases,p+".exclude_phrases");
    if(!all.length&&!any.length)fail("rule_requires_positive_phrase",p);
    return {...r,all,any,exclude};
  });
  const known=new Set(a.comments.map(c=>c.comment_id));
  const unmatched_assessment_ids=a.assessments.filter(x=>!known.has(x.comment_id)).map(x=>x.assessment_id);
  const rows=a.comments.map((c,i)=>{
    scope(c,a,["account_ref"],"comments["+i+"]");
    observed(c.received_at,now,"comments["+i+"].received_at");
    const t=normalized(c.text);
    const matches=rules.filter(r=>r.all.every(p=>hasPhrase(t,p))&&(!r.any.length||r.any.some(p=>hasPhrase(t,p)))&&!r.exclude.some(p=>hasPhrase(t,p)))
      .sort((a,b)=>b.priority-a.priority||cmp(a.rule_id,b.rule_id));
    const top=matches.filter(r=>r.priority===matches[0]?.priority);
    const supplied=a.assessments.filter(x=>x.comment_id===c.comment_id).map(x=>({...x,quote_present:c.text.includes(x.evidence_quote)}));
    const reviewed=supplied.filter(x=>x.quote_present);
    const labels=[...new Set([...top.map(x=>x.label),...reviewed.map(x=>x.label)])];
    return {...c,classification:labels.length===1?labels[0]:"unknown",
      status:labels.length>1?"conflicting_evidence":!labels.length?"unclassified":
        top.length&&reviewed.length?"matched_rules_and_supplied_assessment":top.length?"matched_rule":"supplied_assessment_only",
      top_rule_ids:top.map(r=>r.rule_id),all_matching_rule_ids:matches.map(r=>r.rule_id),
      assessments:supplied,semantic_provider_called:false};
  });
  return {as_of:a.as_of,account_ref:a.account_ref,comments:rows,unmatched_assessment_ids,moderation_performed:false};
}

const priority={critical:3,high:2,normal:1,unknown:0};
function complaintReview(a){
  const now=instant(a.as_of,"as_of");unique(a.items,x=>x.item_id,"items");unique(a.rules,x=>x.severity,"rules");
  const bySeverity=new Map(a.rules.map(r=>[r.severity,r]));
  const queue=[],excluded=[];
  for(const [i,x] of a.items.entries()){
    scope(x,a,["account_ref"],"items["+i+"]");
    const received=observed(x.received_at,now,"items["+i+"].received_at");
    if(x.state==="resolved"||(x.label!=="complaint"&&x.severity!=="critical")){
      excluded.push({item_id:x.item_id,reason:x.state==="resolved"?"resolved":"not_a_supplied_complaint_or_critical_signal"});continue;
    }
    const r=bySeverity.get(x.severity),due=r?received+r.review_within_minutes*60000:null;
    const dueAt=due===null?null:iso(due);
    queue.push({...x,suggested_responsible_ref:r?.responsible_ref??null,
      proposed_review_due_at:dueAt,overdue:due===null?null:due<now,
      recommendation:x.label!=="complaint"||x.classification_basis==="unknown"?"review_unconfirmed_critical_signal":"review_supplied_complaint"});
  }
  queue.sort((a,b)=>priority[b.severity]-priority[a.severity]||Number(b.overdue===true)-Number(a.overdue===true)||
    cmp(a.proposed_review_due_at??"~",b.proposed_review_due_at??"~")||cmp(a.item_id,b.item_id));
  return {as_of:a.as_of,account_ref:a.account_ref,queue,excluded,assignment_performed:false,contact_performed:false};
}

function permissionReview(a){
  const now=instant(a.as_of,"as_of");
  unique(a.uses,x=>x.use_id,"uses");unique(a.permissions,x=>x.proof_id,"permissions");
  const permissions=a.permissions.map((p,i)=>{
    const f="permissions["+i+"]";scope(p,a,["account_ref"],f);
    const recorded=observed(p.recorded_at,now,f+".recorded_at"),effective=instant(p.effective_at,f+".effective_at");
    const expires=p.valid_until===null?null:instant(p.valid_until,f+".valid_until");
    if(expires!==null&&expires<effective)fail("invalid_validity",f);
    if(p.scope_type==="specific_use"&&(!p.use_types.length||!p.channels.length))fail("missing_permission_scope",f);
    unique(p.use_types,x=>x,f+".use_types");unique(p.channels,x=>x,f+".channels");
    return {...p,_recorded:recorded,_effective:effective,_expires:expires};
  });
  const rows=a.uses.map((u,i)=>{
    scope(u,a,["account_ref"],"uses["+i+"]");const t=instant(u.planned_at,"uses["+i+"].planned_at");
    const selected=permissions.filter(p=>p.asset_id===u.asset_id&&p._effective<=t&&
      (p.scope_type==="entire_asset"||(p.use_types.includes(u.use_type)&&p.channels.includes(u.channel))))
      .sort((a,b)=>b._effective-a._effective||b._recorded-a._recorded||cmp(a.proof_id,b.proof_id));
    const latest=selected[0];
    if(!latest)return {...u,status:"not_configured",proof_ids:[],source_refs:[]};
    const ties=selected.filter(p=>p._effective===latest._effective&&p._recorded===latest._recorded);
    const decisions=new Set(ties.map(p=>p.decision));
    let status;
    if(decisions.size!==1)status="conflicting_evidence";
    else if(latest.decision==="withdrawn")status="supplied_withdrawn";
    else if(latest.decision==="denied")status="supplied_denied";
    else if(ties.some(p=>p._expires!==null&&p._expires<t))status="supplied_grant_expired";
    else status="supplied_grant_current";
    return {...u,status,proof_ids:ties.map(p=>p.proof_id),source_refs:ties.map(p=>p.source_ref)};
  });
  return {as_of:a.as_of,account_ref:a.account_ref,uses:rows,permission_requested:false,publication_performed:false};
}

function revisionReview(a){
  const now=instant(a.as_of,"as_of");const {base,candidate}=a;
  for(const [key,r] of [["base",base],["candidate",candidate]]){
    scope(r,a,["account_ref","asset_id"],key);observed(r.observed_at,now,key+".observed_at");
    unique(r.sections,s=>s.section_id,key+".sections");
  }
  if(base.revision_id===candidate.revision_id)fail("same_revision","candidate.revision_id");
  if(instant(candidate.observed_at,"candidate.observed_at")<instant(base.observed_at,"base.observed_at"))fail("revision_time_reversed","candidate");
  unique(a.comments,x=>x.comment_id,"comments");unique(a.reviews,x=>x.review_id,"reviews");
  const baseDigest=digest(canonicalText(base.sections)),candidateDigest=digest(canonicalText(candidate.sections));
  const origin=new Map(base.sections.map((x,i)=>[x.section_id,{...x,position:i+1}]));
  const current=new Map(candidate.sections.map((x,i)=>[x.section_id,{...x,position:i+1}]));
  const changes=[];
  for(const [key,v] of current){
    const old=origin.get(key);
    if(!old)changes.push({section_id:key,kind:"added",new_position:v.position});
    else if(old.text!==v.text||old.position!==v.position)changes.push({section_id:key,kind:old.text!==v.text?"modified":"moved",old_position:old.position,new_position:v.position});
  }
  for(const [key,v] of origin)if(!current.has(key))changes.push({section_id:key,kind:"removed",old_position:v.position});
  const comments=a.comments.map((c,i)=>{
    scope(c,a,["account_ref","asset_id"],"comments["+i+"]");observed(c.observed_at,now,"comments["+i+"].observed_at");
    const m=c.revision_id===candidate.revision_id?current:c.revision_id===base.revision_id?origin:null;
    const status=!m?"unrelated_revision":c.section_id!==null&&!m.has(c.section_id)?"missing_section":
      c.revision_id===candidate.revision_id?"current_revision":"base_revision";
    return {...c,revision_match:status};
  });
  const receipts=a.reviews.map((r,i)=>{
    scope(r,a,["account_ref","asset_id"],"reviews["+i+"]");observed(r.observed_at,now,"reviews["+i+"].observed_at");
    const expected=r.revision_id===candidate.revision_id?candidateDigest:r.revision_id===base.revision_id?baseDigest:null;
    return {...r,status:expected===null?"unrelated_revision":expected!==r.section_digest?"digest_mismatch":
      r.revision_id===candidate.revision_id?"matched_supplied_current_review":"matched_supplied_base_review"};
  });
  const reviewByReviewer=new Map();
  for(const r of receipts.filter(x=>x.status==="matched_supplied_current_review")){
    const old=reviewByReviewer.get(r.reviewer_ref);
    if(!old||r.observed_at>old[0].observed_at)reviewByReviewer.set(r.reviewer_ref,[r]);
    else if(r.observed_at===old[0].observed_at)old.push(r);
  }
  const currentReviews=[...reviewByReviewer].map(([reviewer_ref,rs])=>{
    const decisions=[...new Set(rs.map(r=>r.decision))];
    return {reviewer_ref,decision:decisions.length===1?decisions[0]:"conflict",review_ids:rs.map(r=>r.review_id)};
  });
  const doc={schema:"luch.instagram.draft-review.v1",account_ref:a.account_ref,asset_id:a.asset_id,
    as_of:a.as_of,base_revision_id:base.revision_id,base_digest:baseDigest,candidate_digest:candidateDigest,
    candidate,changes,comments,current_reviews:currentReviews,receipts};
  return {...doc,artifact:artifact("instagram-draft-review.json","application/json",doc),
    open_current_comment_count:comments.filter(c=>c.revision_match==="current_revision"&&c.state==="open").length,
    approval_gate_added:false,draft_mutated:false};
}

const HANDLERS={
  instagram_incoming_content_context:contextReview,
  instagram_comment_classification_review:classificationReview,
  instagram_complaint_priority_review:complaintReview,
  instagram_ugc_permission_review:permissionReview,
  instagram_draft_revision_review:revisionReview
};
export const executeInstagramIG2=(name,args)=>executeSupplied(IG2_DESCRIPTORS,HANDLERS,name,args);
export const registerInstagramIG2Port=(s,deps)=>registerSupplied(IG2_DESCRIPTORS,executeInstagramIG2,s,deps);
