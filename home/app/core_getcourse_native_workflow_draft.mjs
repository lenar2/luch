// F191/F192/F365/F366/F367: explicit supplied membership, consent/link,
// native workflow change manifests and task evidence. Never executes a workflow,
// sends a message, links identities, changes membership or calls a provider.
import {str,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,fail,instant,observed,
  scope,unique,canonicalText,artifact,executeSupplied,registerSupplied,cmp} from "./core_getcourse_supplied_data.mjs";

const seen={source_id:id,observed_at:stamp},windowFields={valid_from:stamp,valid_until:nullable(stamp)};
const groupScope={school_id:id,group_id:id},groupKeys=Object.keys(groupScope);
const groupType=en("static_group","static_segment","dynamic_segment");
const groupSnapshot=shape({...groupScope,...seen,state:en("exists","not_present","unknown"),revision_id:nullable(id),
  group_type:groupType,label:nullable(str(160)),members_complete:bool,customer_refs:list(id,2000)});
const membershipIntent=shape({...groupScope,...seen,expected_revision_id:nullable(id),requested_action:en("create","update_membership"),
  state:en("confirmed","withdrawn","unknown"),group_type:groupType,label:str(160),add_customer_refs:list(id,2000),remove_customer_refs:list(id,2000)});
const groupSchema=shape({...groupScope,as_of:stamp,snapshot:nullable(groupSnapshot),intent:membershipIntent});

const mailingScope={school_id:id,campaign_id:id},mailingKeys=Object.keys(mailingScope),purpose=en("course_announcement","school_update","account_service");
const mailingAudience=shape({...mailingScope,...seen,group_id:id,group_revision_id:id,members_complete:bool,expected_member_count:nullable(integer(0,100000))});
const recipientScope={...mailingScope,customer_ref:id};
const recipientConsent=shape({...recipientScope,...seen,...windowFields,purpose,state:en("granted","withdrawn","denied","unknown")});
const suppression=shape({...recipientScope,...seen,state:en("not_suppressed","opted_out","unknown")});
const recipient=shape({...recipientScope,...seen,group_id:id,group_revision_id:id,membership_state:en("member","not_member","unknown"),consent:nullable(recipientConsent),suppression:nullable(suppression)});
const mailingSchema=shape({...mailingScope,as_of:stamp,language:en("ru","en"),purpose,subject:str(240),body:str(12000),
  requested_send_at:stamp,audience:mailingAudience,recipients:list(recipient,1000)});

const linkScope={school_id:id,link_request_id:id,customer_ref:id,channel:en("telegram","instagram"),channel_subject_ref:id},linkKeys=Object.keys(linkScope);
const linkConsent=shape({...linkScope,...seen,...windowFields,purpose:en("link_channel_to_customer"),state:en("granted","withdrawn","denied","unknown")});
const proofFields={...linkScope,...seen,...windowFields,proof_ref:id,state:en("verified_in_supplied_record","denied","unknown")};
const channelProof=shape({...proofFields,proof_kind:en("channel_subject")}),customerProof=shape({...proofFields,proof_kind:en("school_customer")});
const linkState=shape({...linkScope,...seen,state:en("unlinked","linked_to_requested_customer","linked_to_other_customer","unknown")});
const linkSchema=shape({...linkScope,as_of:stamp,consent:nullable(linkConsent),channel_identity_proof:nullable(channelProof),customer_identity_proof:nullable(customerProof),
  current_link:nullable(linkState)});

const funnelScope={school_id:id,funnel_id:id},processScope={school_id:id,process_id:id};
const funnelKinds=["registration","webinar","lesson","offer","order_check","access_check","manual_review","completion"],
  funnelTransitions=["next","registration_confirmed","learning_completed","order_confirmed","access_confirmed","manual_review"];
const processKinds=["manual_task","read_only_check","wait_for_event","review","completion"],
  processTransitions=["next","success","failure","event_observed","manual_review"];
const existingNode=shape({stage_id:id,kind:str(100),label:str(200),native_ref:nullable(id)});
const existingEdge=shape({transition_id:id,from_stage_id:id,to_stage_id:id,kind:str(100),native_ref:nullable(id)});
const rename=shape({stage_id:id,label:str(200)});
function graphSchema(s,kinds,transitions){
  const stage=shape({stage_id:id,kind:en(...kinds),label:str(200)}),edge=shape({transition_id:id,from_stage_id:id,to_stage_id:id,kind:en(...transitions)});
  const snapshot=shape({...s,...seen,state:en("exists","not_present","unknown"),revision_id:nullable(id),graph_complete:bool,label:nullable(str(200)),
    stages:list(existingNode,200),transitions:list(existingEdge,500)});
  const nativeCapabilities=shape({...s,...seen,revision_id:nullable(id),allow_create:bool,allow_rename:bool,
    supported_stage_kinds:list(en(...kinds),kinds.length),supported_transition_kinds:list(en(...transitions),transitions.length)});
  const request=shape({...s,...seen,state:en("confirmed","withdrawn","unknown"),expected_revision_id:nullable(id),
    requested_action:en("create","extend"),label:str(200),add_stages:list(stage,100),add_transitions:list(edge,250),rename_stages:list(rename,100)});
  return shape({...s,as_of:stamp,snapshot:nullable(snapshot),capabilities:nullable(nativeCapabilities),request});
}
const processTaskError=shape({...seen,code:id,kind:en("configuration","permission","transient","data","unknown"),detail:str(500)});
const task=shape({...processScope,...seen,revision_id:id,run_id:id,task_id:id,step_id:id,occurred_at:stamp,
  state:en("queued","running","completed","failed","cancelled","unknown"),error:nullable(processTaskError),provider_next_retry_at:nullable(stamp)});
const processTaskSchema=shape({...processScope,as_of:stamp,process_revision_id:id,step_inventory:shape({...processScope,...seen,revision_id:id,step_ids:list(id,200),complete:bool}),
  tasks:list(task,500)});
export const GETCOURSE_NATIVE_DRAFT_DESCRIPTORS=[
  {name:"getcourse_group_membership_draft",title:"Review explicit group or segment membership changes",description:"Reconcile exact supplied current static group/segment membership with an explicit caller selection and draft the requested changes. No inferred segmentation or mutation.",inputSchema:groupSchema,annotations:READ_ONLY},
  {name:"getcourse_mailing_draft_review",title:"Prepare a consent-scoped school mailing draft",description:"Review an authored subject/body, proposed time, exact audience revision and per-recipient current membership, consent and suppression evidence; editable unsent draft only.",inputSchema:mailingSchema,annotations:READ_ONLY},
  {name:"getcourse_channel_customer_link_review",title:"Review a requested channel-to-customer link",description:"Check exact same-request supplied consent, channel and customer verification references, and current link status; never links or verifies identities itself.",inputSchema:linkSchema,annotations:READ_ONLY},
  {name:"getcourse_native_funnel_draft",title:"Draft a native funnel change manifest",description:"Preserve supplied exact architecture and expected revision; review additive stages/transitions and explicit native capability evidence. Editable plan, no native write or execution.",inputSchema:graphSchema(funnelScope,funnelKinds,funnelTransitions),annotations:READ_ONLY},
  {name:"getcourse_native_process_draft",title:"Draft a native process change manifest",description:"Review an explicit additive native business process graph with exact existing revision and supported step types; no second executor or process creation.",inputSchema:graphSchema(processScope,processKinds,processTransitions),annotations:READ_ONLY},
  {name:"getcourse_process_task_error_review",title:"Review supplied native process task errors",description:"Reconcile latest task status snapshots and exact process/step identities, retain conflicting or missing evidence and provider retry schedule; no execution or retry.",inputSchema:processTaskSchema,annotations:READ_ONLY}
];
export const GETCOURSE_NATIVE_DRAFT_NAMES=GETCOURSE_NATIVE_DRAFT_DESCRIPTORS.map(d=>d.name);
export const GETCOURSE_NATIVE_DRAFT_REQUIREMENTS={getcourse_group_membership_draft:["F191"],getcourse_mailing_draft_review:["F192"],
  getcourse_channel_customer_link_review:["F365"],getcourse_native_funnel_draft:["F366"],getcourse_native_process_draft:["F367"],getcourse_process_task_error_review:["F367"]};
export const GETCOURSE_NATIVE_DRAFT_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",requirements:["F191","F192","F365","F366","F367"]};
export const GETCOURSE_NATIVE_DRAFT_INTENT_HINTS=["группа учеников","группу учеников","сегмент школы","рассылка школы","рассылку школы",
  "связать подписчика с клиентом","привязка клиента к подписчику","нативная воронка школы","настройка процесса школы",
  "ошибки процесса школы","school group membership","school mailing draft","channel customer link","native course funnel","native course process","process task errors"];

const values=(input,keys)=>Object.fromEntries(keys.map(k=>[k,input[k]]));
function read(x,input,keys,asOf,p){scope(x,input,keys,p);return observed(x.observed_at,asOf,p+".observed_at");}
function validWindow(x,at,p){const from=instant(x.valid_from,p+".valid_from"),until=x.valid_until===null?null:instant(x.valid_until,p+".valid_until");
  if(until!==null&&until<from)fail("invalid_validity_window",p);return from<=at&&(until===null||at<=until);}

function groupDraft(input){
  const asOf=instant(input.as_of,"as_of"),s=input.snapshot,r=input.intent;
  read(r,input,groupKeys,asOf,"intent");unique(r.add_customer_refs,x=>x,"intent.add_customer_refs");unique(r.remove_customer_refs,x=>x,"intent.remove_customer_refs");
  if(r.add_customer_refs.some(x=>r.remove_customer_refs.includes(x)))fail("contradictory_membership_request","intent");
  const create=r.requested_action==="create";
  if(create&&(r.expected_revision_id!==null||r.remove_customer_refs.length))fail("invalid_new_group_intent","intent");
  if(s){read(s,input,groupKeys,asOf,"snapshot");unique(s.customer_refs,x=>x,"snapshot.customer_refs");
    if((s.state==="exists"&&s.revision_id===null)||(s.state==="not_present"&&(s.revision_id!==null||s.customer_refs.length)))fail("inconsistent_group_snapshot","snapshot");}
  let status,adds=[],removes=[],unchanged=[];
  if(r.state!=="confirmed")status="intent_not_confirmed";
  else if(r.group_type==="dynamic_segment")status="dynamic_segment_native_rule_review_required";
  else if(!s||s.state==="unknown")status="current_group_state_not_supplied";
  else if(create?s.state!=="not_present":s.state!=="exists")status="requested_group_state_differs";
  else if(s.revision_id!==r.expected_revision_id||(!create&&s.group_type!==r.group_type))status="group_revision_or_type_differs";
  else if(!create&&!s.members_complete)status="membership_coverage_incomplete";
  else{
    const members=new Set(s.customer_refs);adds=r.add_customer_refs.filter(x=>!members.has(x)).sort(cmp);removes=r.remove_customer_refs.filter(x=>members.has(x)).sort(cmp);
    unchanged=[...r.add_customer_refs.filter(x=>members.has(x)),...r.remove_customer_refs.filter(x=>!members.has(x))].sort(cmp);
    status=create||adds.length||removes.length?"draft_candidate":"no_membership_delta";
  }
  const draft=status==="draft_candidate"?{...values(input,groupKeys),action:r.requested_action,group_type:r.group_type,create_label:create?r.label:null,preserve_existing_label:!create,
    expected_revision_id:r.expected_revision_id,snapshot_source_id:s.source_id,intent_source_id:r.source_id,add_customer_refs:adds,remove_customer_refs:removes,
    provider_action_status:"not_configured"}:null;
  return {...values(input,groupKeys),status,requested_action:r.requested_action,group_type:r.group_type,current_revision_id:s?.revision_id??null,
    explicit_add_customer_refs:adds,explicit_remove_customer_refs:removes,unchanged_requested_refs:unchanged,
    artifact:draft?artifact("group-membership-draft.json","application/json; charset=utf-8",draft):null,membership_changed:false,
    interpretation:"Only exact user-selected opaque customer references, no inferred audience attributes or dynamic rule evaluation. Existing native provider verifies actual membership and authority."};
}
function mailingDraft(input){
  const asOf=instant(input.as_of,"as_of"),send=instant(input.requested_send_at,"requested_send_at"),a=input.audience;
  read(a,input,mailingKeys,asOf,"audience");unique(input.recipients,x=>x.customer_ref,"recipients");
  const rows=[];let currentMembers=0;
  for(const r of input.recipients){
    const at=read(r,input,mailingKeys,asOf,"recipients"),c=r.consent,s=r.suppression,keys=[...mailingKeys,"customer_ref"];
    let cCurrent=false,sCurrent=false;
    if(c){const seen=read(c,r,keys,asOf,"consent");cCurrent=c.purpose===input.purpose&&validWindow(c,asOf,"consent")&&validWindow(c,send,"consent")&&seen<=asOf;}
    if(s){const seen=read(s,r,keys,asOf,"suppression");sCurrent=seen>=Math.max(at,Date.parse(c?.observed_at??r.observed_at));}
    const memberMatches=r.group_id===a.group_id&&r.group_revision_id===a.group_revision_id&&at>=Date.parse(a.observed_at)&&r.membership_state==="member";
    if(memberMatches)currentMembers++;
    let status;
    if(send<=asOf)status="requested_time_elapsed";
    else if(!memberMatches)status="audience_membership_scope_or_revision_differs";
    else if(s?.state==="opted_out")status="opted_out";
    else if(!c||!cCurrent||c.state!=="granted")status="current_purpose_consent_not_evidenced";
    else if(!s||!sCurrent||s.state!=="not_suppressed")status="current_suppression_state_not_evidenced";
    else status="draft_recipient_candidate";
    rows.push({customer_ref:r.customer_ref,status,membership_source_id:r.source_id,consent_source_id:c?.source_id??null,suppression_source_id:s?.source_id??null});
  }
  const accepted=rows.filter(x=>x.status==="draft_recipient_candidate"),coverage=a.members_complete&&a.expected_member_count!==null&&currentMembers===a.expected_member_count&&currentMembers===rows.length;
  const status=send<=asOf?"requested_time_elapsed":!accepted.length?"no_evidenced_recipient_candidates":coverage?"supplied_audience_draft_ready":"partial_supplied_audience_draft_ready";
  const draft={...values(input,mailingKeys),language:input.language,purpose:input.purpose,subject:input.subject,body:input.body,requested_send_at:input.requested_send_at,
    group_id:a.group_id,group_revision_id:a.group_revision_id,audience_source_id:a.source_id,recipient_candidates:accepted,
    fresh_consent_and_suppression_required_at_send:true,provider_action_status:"not_configured"};
  return {...values(input,mailingKeys),status,audience_coverage_complete:coverage,expected_member_count:a.expected_member_count,current_members_evidenced:currentMembers,recipients:rows,recipient_candidate_count:accepted.length,
    artifact:accepted.length?artifact("school-mailing-draft.json","application/json; charset=utf-8",draft):null,
    send_scheduled:false,messages_sent:0,interpretation:"Authored content, opaque explicit group members and supplied purpose-specific consent only. Not a mailing or scheduled delivery; current native provider must verify at actual use."};
}
function linkReview(input){
  const asOf=instant(input.as_of,"as_of"),c=input.consent,channel=input.channel_identity_proof,customer=input.customer_identity_proof,l=input.current_link;
  for(const [name,r] of [["consent",c],["channel_identity_proof",channel],["customer_identity_proof",customer],["current_link",l]])if(r){read(r,input,linkKeys,asOf,name);if(name!=="current_link")validWindow(r,asOf,name);}
  let status;
  if(!c||c.state!=="granted"||!validWindow(c,asOf,"consent"))status="current_linking_consent_not_evidenced";
  else if(!channel||channel.state!=="verified_in_supplied_record"||!validWindow(channel,asOf,"channel_identity_proof"))status="current_channel_identity_proof_not_evidenced";
  else if(!customer||customer.state!=="verified_in_supplied_record"||!validWindow(customer,asOf,"customer_identity_proof"))status="current_customer_identity_proof_not_evidenced";
  else if(!l||l.state==="unknown"||Date.parse(l.observed_at)<Math.max(...[c,channel,customer].map(x=>Date.parse(x.observed_at))))status="current_link_state_not_evidenced";
  else if(l.state==="linked_to_other_customer")status="existing_link_conflict_requires_owner_review";
  else if(l.state==="linked_to_requested_customer")status="already_linked_in_supplied_record";
  else status="link_review_candidate";
  const refs={consent_source_id:c?.source_id??null,channel_proof_ref:channel?.proof_ref??null,customer_proof_ref:customer?.proof_ref??null,link_state_source_id:l?.source_id??null};
  const candidate=status==="link_review_candidate"?{...values(input,linkKeys),...refs,provider_action_status:"not_configured",needs_fresh_provider_verification:true}:null;
  return {...values(input,linkKeys),status,...refs,candidate,link_performed:false,
    interpretation:"Only supplied same-request identity verification references and consent. Not actual verification, identity inference, credentials, or account linking; no other customer's identity is returned."};
}

function reaches(edges,from,to){
  const graph=new Map();for(const e of edges){if(!graph.has(e.from_stage_id))graph.set(e.from_stage_id,[]);graph.get(e.from_stage_id).push(e.to_stage_id);}
  const stack=[from],seen=new Set();while(stack.length){const v=stack.pop();if(v===to)return true;if(seen.has(v))continue;seen.add(v);stack.push(...(graph.get(v)||[]));}return false;
}
function graphDraft(input,keys,kind){
  const asOf=instant(input.as_of,"as_of"),s=input.snapshot,c=input.capabilities,r=input.request,create=r.requested_action==="create";
  read(r,input,keys,asOf,"request");unique(r.add_stages,x=>x.stage_id,"request.add_stages");unique(r.add_transitions,x=>x.transition_id,"request.add_transitions");unique(r.rename_stages,x=>x.stage_id,"request.rename_stages");
  if(create&&(r.expected_revision_id!==null||r.rename_stages.length))fail("invalid_create_request","request");
  if(s){read(s,input,keys,asOf,"snapshot");unique(s.stages,x=>x.stage_id,"snapshot.stages");unique(s.transitions,x=>x.transition_id,"snapshot.transitions");
    if((s.state==="exists"&&s.revision_id===null)||(s.state==="not_present"&&(s.revision_id!==null||s.stages.length||s.transitions.length)))fail("inconsistent_native_snapshot","snapshot");}
  if(c){read(c,input,keys,asOf,"capabilities");unique(c.supported_stage_kinds,x=>x,"capabilities.supported_stage_kinds");unique(c.supported_transition_kinds,x=>x,"capabilities.supported_transition_kinds");}
  let status,issues=[];
  if(r.state!=="confirmed")status="request_not_confirmed";
  else if(!s||s.state==="unknown"||!s.graph_complete)status="current_architecture_not_evidenced";
  else if((create?s.state!=="not_present":s.state!=="exists")||r.expected_revision_id!==s.revision_id)status="native_state_or_revision_differs";
  else if(!c||c.revision_id!==s.revision_id)status="native_capabilities_not_evidenced";
  else if(create&&!c.allow_create)status="native_creation_not_evidenced";
  else{
    const oldIds=new Set(s.stages.map(x=>x.stage_id)),allIds=new Set(oldIds),transIds=new Set(s.transitions.map(x=>x.transition_id)),edges=s.transitions.slice();
    for(const e of edges)if(!oldIds.has(e.from_stage_id)||!oldIds.has(e.to_stage_id))issues.push({kind:"existing_architecture_dangling_transition",id:e.transition_id});
    for(const x of r.add_stages){if(allIds.has(x.stage_id))issues.push({kind:"stage_id_conflict",id:x.stage_id});else allIds.add(x.stage_id);
      if(!c.supported_stage_kinds.includes(x.kind))issues.push({kind:"stage_kind_not_supported",id:x.stage_id});}
    for(const x of r.rename_stages)if(!oldIds.has(x.stage_id)||!c.allow_rename)issues.push({kind:"rename_target_or_native_support_missing",id:x.stage_id});
    const triples=new Set(edges.map(e=>canonicalText([e.from_stage_id,e.to_stage_id,e.kind])));
    for(const e of r.add_transitions){const key=canonicalText([e.from_stage_id,e.to_stage_id,e.kind]);
      if(transIds.has(e.transition_id)||triples.has(key)){issues.push({kind:"transition_conflict",id:e.transition_id});continue;}
      if(!allIds.has(e.from_stage_id)||!allIds.has(e.to_stage_id)){issues.push({kind:"transition_endpoint_not_supplied",id:e.transition_id});continue;}
      if(!c.supported_transition_kinds.includes(e.kind))issues.push({kind:"transition_kind_not_supported",id:e.transition_id});
      if(reaches(edges,e.to_stage_id,e.from_stage_id))issues.push({kind:"new_cycle_requires_review",id:e.transition_id});
      transIds.add(e.transition_id);triples.add(key);edges.push(e);
    }
    if(create&&!r.add_stages.length)issues.push({kind:"new_graph_needs_stages",id:null});
    status=issues.length?"native_manifest_conflicts_or_missing_support":!r.add_stages.length&&!r.add_transitions.length&&!r.rename_stages.length?"no_graph_delta":"draft_candidate";
  }
  const manifest=status==="draft_candidate"?{...values(input,keys),kind,requested_action:r.requested_action,expected_revision_id:r.expected_revision_id,
    create_label:create?r.label:null,existing_stage_ids_to_preserve:s.stages.map(x=>x.stage_id),existing_transition_ids_to_preserve:s.transitions.map(x=>x.transition_id),
    add_stages:r.add_stages,add_transitions:r.add_transitions,rename_stages:r.rename_stages,preserve_other_native_configuration:true,
    source_ids:{snapshot:s.source_id,capabilities:c.source_id,request:r.source_id},provider_action_status:"not_configured"}:null;
  return {...values(input,keys),kind,status,expected_revision_id:r.expected_revision_id,current_revision_id:s?.revision_id??null,issues,
    artifact:manifest?artifact("native-"+kind+"-manifest.json","application/json; charset=utf-8",manifest):null,
    native_graph_changed:false,workflow_executed:false,interpretation:"Additive change manifest, not a native API payload or second workflow engine. Existing nodes and opaque configuration must be preserved; no invocation or action carried out."};
}
function taskErrors(input){
  const asOf=instant(input.as_of,"as_of"),inv=input.step_inventory,keys=Object.keys(processScope);read(inv,input,keys,asOf,"step_inventory");
  if(inv.revision_id!==input.process_revision_id)fail("step_inventory_revision_mismatch","step_inventory");unique(inv.step_ids,x=>x,"step_inventory.step_ids");
  const groups=new Map();
  for(const r of input.tasks){const t=read(r,input,keys,asOf,"tasks"),when=instant(r.occurred_at,"tasks.occurred_at");
    if(when>t)fail("task_after_observation","tasks");
    if(r.error){const seen=observed(r.error.observed_at,asOf,"tasks.error.observed_at");if(seen>t||seen<when)fail("invalid_task_error_time","tasks.error");}
    if(r.provider_next_retry_at!==null&&instant(r.provider_next_retry_at,"tasks.provider_next_retry_at")<when)fail("invalid_task_retry_time","tasks");
    if(!groups.has(r.task_id))groups.set(r.task_id,[]);groups.get(r.task_id).push(r);
  }
  const rows=[];
  for(const [task_id,records] of groups){
    const identity=new Set(records.map(r=>canonicalText([r.revision_id,r.run_id,r.step_id]))),latest=Math.max(...records.map(r=>Date.parse(r.observed_at)));
    const recent=records.filter(r=>Date.parse(r.observed_at)===latest),states=new Set(recent.map(r=>canonicalText([r.state,r.error?.code??null,r.error?.kind??null,r.error?.detail??null,r.provider_next_retry_at])));
    const source_ids=[...new Set(recent.map(r=>r.source_id))].sort(cmp);
    if(identity.size!==1||states.size!==1){rows.push({task_id,status:"conflicting_task_evidence",source_ids});continue;}
    const r=recent[0];let status,review=null;
    if(r.revision_id!==input.process_revision_id)status="other_process_revision";
    else if(!inv.step_ids.includes(r.step_id))status=inv.complete?"unmapped_step":"step_inventory_incomplete";
    else if(r.state!=="failed")status=r.state;
    else if(r.provider_next_retry_at!==null&&Date.parse(r.provider_next_retry_at)>=asOf){status="failed_with_existing_provider_retry";review="Review the existing provider retry; do not start a duplicate.";}
    else if(!r.error){status="failed_error_evidence_missing";review="Obtain the exact existing task error receipt.";}
    else{status="failed_with_supplied_error";review=r.error.kind==="permission"?"Ask the existing owner to review the recorded permission denial; do not bypass it.":
      r.error.kind==="configuration"?"Compare the current native step configuration with its exact error.":"Review the exact supplied provider error and current task state before any authorized action.";}
    rows.push({task_id,status,run_id:r.run_id,step_id:r.step_id,revision_id:r.revision_id,source_ids,error:r.error,
      error_source_ids:[...new Set(recent.filter(x=>x.error).map(x=>x.error.source_id))].sort(cmp),provider_next_retry_at:r.provider_next_retry_at,next_review:review});
  }
  rows.sort((a,b)=>cmp(a.task_id,b.task_id));const counts={};for(const r of rows)counts[r.status]=(counts[r.status]??0)+1;
  return {...values(input,keys),process_revision_id:input.process_revision_id,step_inventory_source_id:inv.source_id,task_count:rows.length,counts,rows,
    task_executed:false,retry_performed:false,interpretation:"Reconciles supplied native task receipts only. Unknown, conflicting and permission-denied task evidence remains visible; no automatic execution or retry."};
}
const handlers={getcourse_group_membership_draft:groupDraft,getcourse_mailing_draft_review:mailingDraft,getcourse_channel_customer_link_review:linkReview,
  getcourse_native_funnel_draft:x=>graphDraft(x,Object.keys(funnelScope),"funnel"),getcourse_native_process_draft:x=>graphDraft(x,Object.keys(processScope),"process"),
  getcourse_process_task_error_review:taskErrors};
export const executeGetcourseNativeDraft=(name,args)=>executeSupplied(GETCOURSE_NATIVE_DRAFT_DESCRIPTORS,handlers,name,args);
export const registerGetcourseNativeDraftPort=(s,deps)=>registerSupplied(GETCOURSE_NATIVE_DRAFT_DESCRIPTORS,executeGetcourseNativeDraft,s,deps);
