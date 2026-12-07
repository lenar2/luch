/**
 * LUCH IG3 / F266, F267, F271, F277.
 * Provider-independent editable drafts and supplied receipt/settings review.
 * No provider calls, outbound actions, configuration writes or account switch.
 */
import {
  str,pattern,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,scope,instant,observed,artifact,suppliedHttps,canonicalText,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
const ref=str(512);
const actionKind=en("answer_block","open_reference","handoff_reference");
const action=shape({kind:actionKind,target_ref:id,answer_text:nullable(str(4000)),url:nullable(str(2048)),source_ref:ref});
const entry=shape({entry_id:id,label:str(300),action});
const entryCapability=shape({
  account_ref:id,observed_at:stamp,valid_until:nullable(stamp),source_ref:ref,
  starters_available:bool,menu_available:bool,max_starters:integer(0,100),max_menu_items:integer(0,100),
  max_label_chars:integer(1,1000),supported_actions:list(actionKind,3)
});
const replyFormat=en("quick_replies","buttons","cards");
const mediaKind=en("image","video","audio","document");
const card=shape({
  card_id:id,title:str(300),body:str(5000),media_ref:nullable(id),media_kind:nullable(mediaKind),
  actions:list(entry,20)
});
const replyCapability=shape({
  account_ref:id,observed_at:stamp,valid_until:nullable(stamp),source_ref:ref,
  formats:list(replyFormat,3),max_options:integer(0,50),max_cards:integer(0,50),
  max_actions_per_card:integer(0,20),max_label_chars:integer(1,1000),max_title_chars:integer(1,1000),
  max_body_chars:integer(1,20000),supported_actions:list(actionKind,3),supported_media:list(mediaKind,4)
});
const interaction=shape({account_ref:id,thread_ref:id,incoming_ref:id,received_at:stamp,source_ref:ref});
const goalKind=en("booking","resource_link_delivered","qualification_confirmed","handoff_confirmed");
const goal=shape({goal_id:id,kind:goalKind,expected_target_ref:id});
const receipt=shape({
  receipt_id:id,account_ref:id,thread_ref:id,goal_id:id,kind:goalKind,target_ref:id,
  outcome_ref:nullable(id),status:en("confirmed","accepted","failed","unknown"),observed_at:stamp,source_ref:ref
});
const workspaceAccount=shape({
  workspace_ref:id,account_ref:id,brand_ref:id,expected_settings_revision:nullable(id),
  connection_state:en("configured","not_configured","unknown"),observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const brandSettings=shape({
  account_ref:id,brand_ref:id,revision:id,public_name:str(300),
  locale:pattern(35,"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$"),timezone:str(128),
  voice_profile_ref:id,content_policy_refs:list(id,30),observed_at:stamp,source_ref:ref
});
const def=(name,title,description,fid,inputSchema)=>({name,title,description,inputSchema,annotations:READ_ONLY,requirements:[fid]});
export const IG3_SUPPORT_DEFS=[
  def("instagram_conversation_entry_draft","Prepare conversation entry drafts",
    "Build editable starter/menu entries from supplied existing answers, links and capability evidence. Does not configure a profile or create outbound messages.",
    "F266",shape({as_of:stamp,account_ref:id,starters:list(entry,100),menu:list(entry,100),capability:nullable(entryCapability)})),
  def("instagram_interactive_reply_draft","Prepare an interactive reply draft",
    "Prepare buttons, quick replies or media-card drafts for one supplied incoming interaction, using supplied capability limits. No send or media upload.",
    "F267",shape({as_of:stamp,account_ref:id,interaction,format:replyFormat,body:str(5000),options:list(entry,50),cards:list(card,50),capability:nullable(replyCapability)})),
  def("instagram_conversation_goal_review","Review conversation goal receipts",
    "Reconcile supplied goal and outcome receipts for one existing thread, distinguish accepted from confirmed and identify when further review or no further action is warranted.",
    "F271",shape({as_of:stamp,account_ref:id,thread_ref:id,goal_mode:en("all","any"),goals:list(goal,30,1),receipts:list(receipt,300)})),
  def("instagram_brand_workspace_review","Review isolated brand-account settings",
    "Map supplied existing scoped workspace memberships to exact separate brand-setting revisions. No account enrollment, selection or settings mutation.",
    "F277",shape({as_of:stamp,workspace_ref:id,selected_account_ref:nullable(id),accounts:list(workspaceAccount,50,1),settings:list(brandSettings,150)}))
];

function normalizedAction(a,field){
  if(a.kind==="answer_block"){
    if(a.answer_text===null||a.url!==null)fail("invalid_answer_action",field);
    return {...a};
  }
  if(a.kind==="open_reference"){
    if(a.url===null||a.answer_text!==null)fail("invalid_reference_action",field);
    return {...a,url:suppliedHttps(a.url,field+".url")};
  }
  if(a.answer_text!==null||a.url!==null)fail("invalid_handoff_reference",field);
  return {...a};
}
function entries(xs,field){
  unique(xs,x=>x.entry_id,field);
  unique(xs,x=>x.label.normalize("NFKC").trim().toLowerCase(),field+".label");
  return xs.map((x,i)=>({...x,action:normalizedAction(x.action,field+"["+i+"].action")}));
}
function capabilityStatus(c,a,now){
  if(c===null)return "not_configured";
  scope(c,a,["account_ref"],"capability");
  const at=observed(c.observed_at,now,"capability.observed_at");
  if(c.valid_until!==null){
    const expires=instant(c.valid_until,"capability.valid_until");if(expires<at)fail("invalid_validity","capability");
    if(expires<now)return "expired_capability";
  }
  unique(c.supported_actions,x=>x,"capability.supported_actions");
  return "supplied_current_capability";
}
function checkEntries(xs,c,field,issues){
  for(const x of xs){
    if([...x.label].length>c.max_label_chars)issues.push({field,entry_id:x.entry_id,code:"label_exceeds_supplied_limit"});
    if(!c.supported_actions.includes(x.action.kind))issues.push({field,entry_id:x.entry_id,code:"action_not_supported"});
  }
}
function entryDraft(a){
  const now=instant(a.as_of,"as_of");
  const starters=entries(a.starters,"starters"),menu=entries(a.menu,"menu");
  unique([...starters,...menu],x=>x.entry_id,"entry_ids");
  const availability=capabilityStatus(a.capability,a,now),issues=[];
  if(availability==="supplied_current_capability"){
    const c=a.capability;
    if(starters.length&&!c.starters_available)issues.push({field:"starters",code:"unsupported"});
    if(menu.length&&!c.menu_available)issues.push({field:"menu",code:"unsupported"});
    if(starters.length>c.max_starters)issues.push({field:"starters",code:"count_exceeds_supplied_limit"});
    if(menu.length>c.max_menu_items)issues.push({field:"menu",code:"count_exceeds_supplied_limit"});
    checkEntries(starters,c,"starters",issues);checkEntries(menu,c,"menu",issues);
  }
  const status=availability!=="supplied_current_capability"?"not_configured":issues.length?"needs_revision":"ready_source_only";
  const doc={schema:"luch.instagram.conversation-entry-draft.v1",account_ref:a.account_ref,as_of:a.as_of,
    status,capability_status:availability,capability_source_ref:a.capability?.source_ref??null,starters,menu,issues};
  return {...doc,artifact:artifact("instagram-conversation-entries.json","application/json",doc),configured:false};
}
function interactiveDraft(a){
  const now=instant(a.as_of,"as_of");scope(a.interaction,a,["account_ref"],"interaction");
  observed(a.interaction.received_at,now,"interaction.received_at");
  const cardFormat=a.format==="cards";
  if(cardFormat?(!a.cards.length||a.options.length):(!a.options.length||a.cards.length))fail("format_payload_mismatch","format");
  unique(a.cards,c=>c.card_id,"cards");
  const options=entries(a.options,"options");
  const cards=a.cards.map((c,i)=>{
    if((c.media_ref===null)!==(c.media_kind===null))fail("incomplete_media_metadata","cards["+i+"]");
    return {...c,actions:entries(c.actions,"cards["+i+"].actions")};
  });
  const availability=capabilityStatus(a.capability,a,now),issues=[];
  if(availability==="supplied_current_capability"){
    const c=a.capability;unique(c.formats,x=>x,"capability.formats");unique(c.supported_media,x=>x,"capability.supported_media");
    if(!c.formats.includes(a.format))issues.push({field:"format",code:"unsupported"});
    if([...a.body].length>c.max_body_chars)issues.push({field:"body",code:"body_exceeds_supplied_limit"});
    if(options.length>c.max_options)issues.push({field:"options",code:"count_exceeds_supplied_limit"});
    if(cards.length>c.max_cards)issues.push({field:"cards",code:"count_exceeds_supplied_limit"});
    checkEntries(options,c,"options",issues);
    for(const x of cards){
      if([...x.title].length>c.max_title_chars||[...x.body].length>c.max_body_chars)issues.push({field:"cards",card_id:x.card_id,code:"text_exceeds_supplied_limit"});
      if(x.media_kind!==null&&!c.supported_media.includes(x.media_kind))issues.push({field:"cards",card_id:x.card_id,code:"media_not_supported"});
      if(x.actions.length>c.max_actions_per_card)issues.push({field:"cards",card_id:x.card_id,code:"actions_exceed_supplied_limit"});
      checkEntries(x.actions,c,x.card_id,issues);
    }
  }
  const doc={schema:"luch.instagram.interactive-reply-draft.v1",account_ref:a.account_ref,as_of:a.as_of,
    interaction:a.interaction,format:a.format,body:a.body,options,cards,issues,
    status:availability!=="supplied_current_capability"?"not_configured":issues.length?"needs_revision":"ready_source_only",
    capability_status:availability,capability_source_ref:a.capability?.source_ref??null};
  return {...doc,artifact:artifact("instagram-interactive-reply.json","application/json",doc),reply_sent:false,media_uploaded:false};
}
function goalReview(a){
  const now=instant(a.as_of,"as_of");unique(a.goals,x=>x.goal_id,"goals");unique(a.receipts,x=>x.receipt_id,"receipts");
  const goalById=new Map(a.goals.map(x=>[x.goal_id,x]));
  const matches=new Map(),unmatched=[];
  for(const [i,r] of a.receipts.entries()){
    scope(r,a,["account_ref","thread_ref"],"receipts["+i+"]");observed(r.observed_at,now,"receipts["+i+"].observed_at");
    const g=goalById.get(r.goal_id);
    const reason=!g?"unknown_goal":r.kind!==g.kind||r.target_ref!==g.expected_target_ref?"different_goal_target":
      r.status==="confirmed"&&r.outcome_ref===null?"missing_confirmed_outcome_ref":null;
    if(reason){unmatched.push({receipt_id:r.receipt_id,reason});continue;}
    if(!matches.has(r.goal_id))matches.set(r.goal_id,[]);
    matches.get(r.goal_id).push(r);
  }
  const rows=a.goals.map(g=>{
    const rs=(matches.get(g.goal_id)||[]).slice().sort((x,y)=>cmp(x.observed_at,y.observed_at)||cmp(x.receipt_id,y.receipt_id));
    const last=rs.at(-1),latest=last?rs.filter(x=>x.observed_at===last.observed_at):[];
    const statuses=new Set(latest.map(x=>x.status)),confirmedRefs=[...new Set(rs.filter(x=>x.status==="confirmed").map(x=>x.outcome_ref))],previousConfirmed=confirmedRefs.length>0;
    const status=!last?"missing_receipt":confirmedRefs.length>1?"multiple_confirmed_outcomes":statuses.size>1?"conflicting_receipts":
      last.status==="confirmed"?"supplied_confirmed":previousConfirmed?"confirmed_with_later_uncertainty":
      last.status==="accepted"?"accepted_not_confirmed":last.status;
    return {...g,status,previous_confirmed:previousConfirmed,latest_receipt_ids:latest.map(x=>x.receipt_id),
      confirmed_outcome_refs:confirmedRefs};
  });
  const reached=a.goal_mode==="all"?rows.every(x=>x.status==="supplied_confirmed"):rows.some(x=>x.status==="supplied_confirmed");
  return {as_of:a.as_of,account_ref:a.account_ref,thread_ref:a.thread_ref,goal_mode:a.goal_mode,goals:rows,unmatched_receipts:unmatched,
    goal_reached_by_supplied_evidence:reached,
    recommendation:reached?"no_further_goal_action":rows.some(x=>x.previous_confirmed||x.status==="conflicting_receipts"||x.status==="accepted_not_confirmed")?"reconcile_before_repeat":"review_missing_goal_evidence",
    message_sent:false,provider_action_performed:false};
}
function workspaceReview(a){
  const now=instant(a.as_of,"as_of");unique(a.accounts,x=>x.account_ref,"accounts");
  unique(a.settings,x=>canonicalText([x.account_ref,x.brand_ref,x.revision]),"settings");
  const accounts=new Map(a.accounts.map(x=>[x.account_ref,x]));
  for(const [i,s] of a.settings.entries()){
    observed(s.observed_at,now,"settings["+i+"].observed_at");unique(s.content_policy_refs,x=>x,"settings["+i+"].content_policy_refs");
    if(!accounts.has(s.account_ref))fail("settings_outside_workspace","settings["+i+"].account_ref");
    try{new Intl.DateTimeFormat("en",{timeZone:s.timezone});}catch{fail("invalid_timezone","settings["+i+"].timezone");}
  }
  const rows=a.accounts.map((x,i)=>{
    const field="accounts["+i+"]";scope(x,a,["workspace_ref"],field);
    const at=observed(x.observed_at,now,field+".observed_at");
    if(x.valid_until!==null&&instant(x.valid_until,field+".valid_until")<at)fail("invalid_validity",field);
    const current=x.valid_until===null||instant(x.valid_until,field+".valid_until")>=now;
    const own=a.settings.filter(s=>s.account_ref===x.account_ref&&s.brand_ref===x.brand_ref);
    const matched=x.expected_settings_revision===null?null:own.find(s=>s.revision===x.expected_settings_revision);
    const status=!current||x.connection_state!=="configured"?"not_configured":
      x.expected_settings_revision===null?"settings_revision_unknown":!matched?"settings_missing":"supplied_exact_settings";
    return {account_ref:x.account_ref,brand_ref:x.brand_ref,expected_settings_revision:x.expected_settings_revision,
      connection_evidence:x.connection_state,source_ref:x.source_ref,status,
      settings:status==="supplied_exact_settings"?matched:null,available_same_brand_revisions:own.map(s=>s.revision)};
  });
  const selected=a.selected_account_ref===null?null:rows.find(x=>x.account_ref===a.selected_account_ref);
  const doc={schema:"luch.instagram.brand-workspace-review.v1",workspace_ref:a.workspace_ref,as_of:a.as_of,
    accounts:rows,selected_account_ref:a.selected_account_ref,selected_settings:selected?.settings??null,
    selected_status:a.selected_account_ref===null?"not_requested":selected?.status??"account_outside_supplied_workspace"};
  return {...doc,artifact:artifact("instagram-brand-workspace.json","application/json",doc),
    account_switched:false,settings_saved:false};
}
export const IG3_SUPPORT_HANDLERS={
  instagram_conversation_entry_draft:entryDraft,instagram_interactive_reply_draft:interactiveDraft,
  instagram_conversation_goal_review:goalReview,instagram_brand_workspace_review:workspaceReview
};
