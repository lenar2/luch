/**
 * LUCH IG4 / F256–F258. Review a single supplied incoming event against
 * explicit own-media and keyword rules or supplied business-intent evidence.
 * No provider ingestion, executable scenario, automation or outbound action.
 */
import {
  str,id,stamp,en,integer,nullable,list,shape,READ_ONLY,
  unique,scope,instant,observed,artifact,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
const ref=str(512);
const mediaFormat=en("post","carousel","reel");
const eventKind=en("comment","direct_reference");
const mediaEvent=shape({account_ref:id,event_ref:id,media_ref:id,event_kind:eventKind,occurred_at:stamp,source_ref:ref});
const ownedMedia=shape({media_ref:id,format:mediaFormat,published_at:stamp,ownership:en("confirmed_owned","unknown"),source_ref:ref});
const mediaSnapshot=shape({
  account_ref:id,observed_at:stamp,coverage_start_at:stamp,coverage:en("complete","partial","unknown"),
  media:list(ownedMedia,500),source_ref:ref
});
const campaignRule=shape({
  rule_id:id,target_mode:en("exact_media","next_owned_media","any_owned_media"),target_media_ref:nullable(id),
  armed_at:stamp,active_from:stamp,active_until:nullable(stamp),
  formats:list(mediaFormat,3,1),event_kinds:list(eventKind,2,1)
});
const incomingText=shape({
  account_ref:id,event_ref:id,thread_ref:id,channel:en("comment","direct"),received_at:stamp,text:str(6000),source_ref:ref
});
const term=shape({value:str(240),mode:en("exact_text","whole_phrase","partial_text")});
const keywordRule=shape({
  rule_id:id,priority:integer(0,1000),include_all:list(term,30),include_any:list(term,40),exclude:list(term,40)
});
const intentKind=en("price","availability","booking","education","support");
const intentEvidence=shape({
  evidence_id:id,intent:intentKind,evidence_quote:str(2000),
  basis:en("caller_confirmed","existing_model_candidate","unknown"),source_ref:ref
});
const scenario=shape({intent:intentKind,existing_scenario_ref:id,source_ref:ref});
const def=(name,title,description,fid,inputSchema)=>({name,title,description,inputSchema,annotations:READ_ONLY,requirements:[fid]});
export const IG4_RULE_DEFS=[
  def("instagram_owned_media_trigger_review","Review own-media trigger conditions",
    "Review one supplied own-post/Reel event against explicit current/next/any owned-media rules and snapshot coverage. No trigger registration or execution.",
    "F256",shape({as_of:stamp,account_ref:id,event:mediaEvent,snapshot:mediaSnapshot,rules:list(campaignRule,100,1)})),
  def("instagram_keyword_condition_review","Review keyword inclusion and exclusions",
    "Evaluate exact, phrase and partial matching conditions for one supplied incoming interaction, with exclude precedence. No reply or workflow execution.",
    "F257",shape({as_of:stamp,account_ref:id,incoming:incomingText,rules:list(keywordRule,150,1)})),
  def("instagram_business_intent_review","Review supplied business intent",
    "Match evidenced caller or existing-model business-intent candidates to explicitly supplied existing scenario references. Does not infer with a new model or start a scenario.",
    "F258",shape({as_of:stamp,account_ref:id,incoming:incomingText,evidence:list(intentEvidence,50),scenarios:list(scenario,5)}))
];
function mediaReview(a){
  const now=instant(a.as_of,"as_of");
  scope(a.event,a,["account_ref"],"event");scope(a.snapshot,a,["account_ref"],"snapshot");
  const eventTime=observed(a.event.occurred_at,now,"event.occurred_at");
  const snapAt=observed(a.snapshot.observed_at,now,"snapshot.observed_at");
  const beginning=instant(a.snapshot.coverage_start_at,"snapshot.coverage_start_at");
  if(beginning>snapAt)fail("invalid_coverage_window","snapshot");
  unique(a.snapshot.media,x=>x.media_ref,"snapshot.media");unique(a.rules,x=>x.rule_id,"rules");
  const media=a.snapshot.media.map((m,i)=>({...m,_at:observed(m.published_at,snapAt,"snapshot.media["+i+"].published_at")}));
  const subject=media.find(m=>m.media_ref===a.event.media_ref);
  const rows=a.rules.map((r,i)=>{
    const field="rules["+i+"]",armed=instant(r.armed_at,field+".armed_at"),
      start=instant(r.active_from,field+".active_from"),end=r.active_until===null?null:instant(r.active_until,field+".active_until");
    if(end!==null&&end<start)fail("invalid_rule_window",field);
    if(armed>start)fail("rule_armed_after_start",field);
    if((r.target_mode==="exact_media")!==(r.target_media_ref!==null))fail("invalid_rule_target",field);
    unique(r.formats,x=>x,field+".formats");unique(r.event_kinds,x=>x,field+".event_kinds");
    const row=(status,reason,target=null)=>({rule_id:r.rule_id,target_mode:r.target_mode,status,reason,selected_media_ref:target});
    if(eventTime<start||end!==null&&eventTime>end)return row("not_matched","outside_active_window");
    if(!r.event_kinds.includes(a.event.event_kind))return row("not_matched","different_event_kind");
    if(!subject||subject.ownership!=="confirmed_owned")return row("unknown","owned_media_not_established");
    if(subject._at>eventTime)return row("unknown","publication_after_event");
    if(!r.formats.includes(subject.format))return row("not_matched","different_media_format");
    if(r.target_mode==="exact_media")return row(subject.media_ref===r.target_media_ref?"matched":"not_matched",
      subject.media_ref===r.target_media_ref?"exact_owned_target":"different_media_target",r.target_media_ref);
    if(r.target_mode==="any_owned_media")return row("matched","supplied_owned_media",subject.media_ref);
    if(a.snapshot.coverage!=="complete"||beginning>armed||snapAt<eventTime)
      return row("unknown","next_media_coverage_incomplete");
    const candidates=media.filter(m=>m._at>=armed&&m._at<=eventTime&&r.formats.includes(m.format)).sort((x,y)=>x._at-y._at||cmp(x.media_ref,y.media_ref));
    if(!candidates.length)return row("not_matched","no_eligible_next_media");
    const first=candidates[0],ties=candidates.filter(m=>m._at===first._at);
    if(ties.length>1||first.ownership!=="confirmed_owned")return row("unknown","ambiguous_first_publication");
    return row(first.media_ref===subject.media_ref?"matched":"not_matched",
      first.media_ref===subject.media_ref?"exact_next_owned_media":"not_next_owned_media",first.media_ref);
  });
  return {as_of:a.as_of,account_ref:a.account_ref,event:a.event,coverage:a.snapshot.coverage,snapshot_source_ref:a.snapshot.source_ref,
    rules:rows,matched_rule_ids:rows.filter(r=>r.status==="matched").map(r=>r.rule_id),
    trigger_registered:false,scenario_executed:false};
}
const normalizedText=s=>s.normalize("NFKC").toLowerCase().trim().replace(/\s+/gu," ");
const normalizedPhrase=s=>(normalizedText(s).match(/[\p{L}\p{N}\p{M}]+/gu)||[]).join(" ");
function termMatch(term,text,field){
  const value=term.mode==="whole_phrase"?normalizedPhrase(term.value):normalizedText(term.value);
  if(!value)fail("empty_normalized_term",field);
  const t=term.mode==="whole_phrase"?normalizedPhrase(text):normalizedText(text);
  return term.mode==="exact_text"?t===value:term.mode==="whole_phrase"?(" "+t+" ").includes(" "+value+" "):t.includes(value);
}
function keywordReview(a){
  const now=instant(a.as_of,"as_of");scope(a.incoming,a,["account_ref"],"incoming");observed(a.incoming.received_at,now,"incoming.received_at");
  unique(a.rules,x=>x.rule_id,"rules");
  const rows=a.rules.map((r,i)=>{
    if(!r.include_all.length&&!r.include_any.length)fail("rule_requires_positive_term","rules["+i+"]");
    const f="rules["+i+"]";
    const all=r.include_all.map((t,j)=>({term:t,matched:termMatch(t,a.incoming.text,f+".include_all["+j+"]")}));
    const any=r.include_any.map((t,j)=>({term:t,matched:termMatch(t,a.incoming.text,f+".include_any["+j+"]")}));
    const exclude=r.exclude.map((t,j)=>({term:t,matched:termMatch(t,a.incoming.text,f+".exclude["+j+"]")}));
    const blocked=exclude.some(t=>t.matched),positive=all.every(t=>t.matched)&&(!any.length||any.some(t=>t.matched));
    return {rule_id:r.rule_id,priority:r.priority,status:blocked?"excluded":positive?"matched":"not_matched",include_all:all,include_any:any,exclude};
  }).sort((a,b)=>b.priority-a.priority||cmp(a.rule_id,b.rule_id));
  return {as_of:a.as_of,account_ref:a.account_ref,event_ref:a.incoming.event_ref,source_ref:a.incoming.source_ref,
    rules:rows,matched_rule_ids:rows.filter(x=>x.status==="matched").map(x=>x.rule_id),scenario_executed:false,message_sent:false};
}
function intentReview(a){
  const now=instant(a.as_of,"as_of");scope(a.incoming,a,["account_ref"],"incoming");observed(a.incoming.received_at,now,"incoming.received_at");
  unique(a.evidence,x=>x.evidence_id,"evidence");unique(a.scenarios,x=>x.intent,"scenarios");
  const rows=a.evidence.map(e=>({...e,quote_present:a.incoming.text.includes(e.evidence_quote)}));
  const eligible=rows.filter(e=>e.quote_present&&e.basis!=="unknown");
  const kinds=[...new Set(eligible.map(e=>e.intent))];
  const selected=kinds.length===1?kinds[0]:null,route=selected?a.scenarios.find(s=>s.intent===selected):null;
  const status=kinds.length>1?"ambiguous_supplied_intents":!selected?"intent_not_established":!route?"existing_scenario_not_supplied":
    eligible.some(e=>e.basis==="caller_confirmed")?"supplied_confirmed_intent":"supplied_model_candidate_only";
  return {as_of:a.as_of,account_ref:a.account_ref,event_ref:a.incoming.event_ref,source_ref:a.incoming.source_ref,status,
    intent:selected,evidence:rows,existing_scenario_candidate_ref:route?.existing_scenario_ref??null,
    scenario_source_ref:route?.source_ref??null,recommendation_only:true,model_called:false,scenario_executed:false};
}
export const IG4_RULE_HANDLERS={
  instagram_owned_media_trigger_review:mediaReview,instagram_keyword_condition_review:keywordReview,
  instagram_business_intent_review:intentReview
};
