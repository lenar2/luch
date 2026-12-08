/**
 * LUCH IG4 / F259–F262, F264. Business context review for one supplied
 * event already obtained by the existing authorized R4/Inbox route.
 * No provider listener, fetch, reply, follow-up, funnel start or scheduler.
 */
import {
  str,pattern,id,stamp,en,nullable,list,shape,READ_ONLY,unique,scope,
  instant,observed,canonicalText,fail
} from "./core_getcourse_supplied_data.mjs";
import {executeInstagramIG2,IG2_DESCRIPTORS} from "./core_instagram_context_ig2.mjs";
const ref=str(512),text=str(6000),mediaKind=en("story","post","reel","carousel","live","other");
const core={account_ref:id,event_ref:id,thread_ref:id,occurred_at:stamp,source_ref:ref};
const mediaContext={media_ref:id,media_revision:nullable(id)};
const event={anyOf:[
  shape({...core,kind:en("story_reply"),...mediaContext,text}),
  shape({...core,kind:en("story_reaction"),...mediaContext,reaction_label:str(200)}),
  shape({...core,kind:en("story_mention"),...mediaContext,brand_ref:id,mention_ref:id,text:nullable(text)}),
  shape({...core,kind:en("live_comment"),...mediaContext,comment_ref:id,text,
    live_window:shape({start_at:stamp,end_at:nullable(stamp),source_ref:ref})}),
  shape({...core,kind:en("share_to_dm"),...mediaContext,shared_media_kind:mediaKind,text:nullable(text)}),
  shape({...core,kind:en("click_to_direct"),campaign_ref:id,ad_ref:id,click_ref:id,region_code:pattern(2,"^[A-Z]{2}$"),text:nullable(text)})
]};
const readWitness=shape({
  account_ref:id,event_ref:id,thread_ref:id,authorization:en("authorized","denied","unknown"),
  observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const mediaEvidence=shape({
  account_ref:id,media_ref:id,revision:nullable(id),media_kind:mediaKind,
  ownership:en("owned","authorized_external","unknown"),excerpt:nullable(str(10000)),
  observed_at:stamp,source_ref:ref
});
const campaignEvidence=shape({
  account_ref:id,event_ref:id,campaign_ref:id,ad_ref:id,click_ref:id,region_code:pattern(2,"^[A-Z]{2}$"),
  eligibility:en("eligible","ineligible","unknown"),existing_funnel_ref:nullable(id),
  observed_at:stamp,valid_until:nullable(stamp),source_ref:ref
});
const prior=IG2_DESCRIPTORS.find(d=>d.name==="instagram_incoming_content_context").inputSchema.properties;
export const IG4_CONTEXT_DEFS=[{
  name:"instagram_inbound_event_context_review",title:"Review one supplied Instagram event context",
  description:"Review typed story reply/reaction, brand mention, owned live comment, shared media or click-to-Direct evidence from the existing authorized event route. Reuse existing F272 content context. No event ingestion or outbound action.",
  requirements:["F259","F260","F261","F262","F264"],annotations:READ_ONLY,inputSchema:shape({
    as_of:stamp,account_ref:id,event,read_witness:nullable(readWitness),
    media_evidence:list(mediaEvidence,60),campaign_evidence:nullable(campaignEvidence),
    content:prior.content,offers:prior.offers
  })
}];
const requirements={story_reply:"F259",story_reaction:"F259",story_mention:"F260",live_comment:"F261",share_to_dm:"F262",click_to_direct:"F264"};
function witnessTiming(w,now,field){
  const observedAt=observed(w.observed_at,now,field+".observed_at");
  const until=w.valid_until===null?null:instant(w.valid_until,field+".valid_until");
  if(until!==null&&until<observedAt)fail("invalid_validity",field);
  return {observedAt,isCurrent:until===null||until>=now};
}
function context(a){
  const now=instant(a.as_of,"as_of"),e=a.event,at=observed(e.occurred_at,now,"event.occurred_at");
  scope(e,a,["account_ref"],"event");
  const base={as_of:a.as_of,account_ref:a.account_ref,event:e,requirement_id:requirements[e.kind],
    current_source_ref:a.read_witness?.source_ref??null,
    provider_read_performed:false,message_sent:false,scenario_executed:false};
  if(a.read_witness===null)return {...base,status:"not_configured",reason:"read_witness_not_supplied"};
  const w=a.read_witness;scope(w,e,["account_ref","event_ref","thread_ref"],"read_witness");
  const readTiming=witnessTiming(w,now,"read_witness");
  if(!readTiming.isCurrent||w.authorization!=="authorized")
    return {...base,status:"not_configured",reason:w.authorization==="denied"?"supplied_read_denied":"current_authorized_read_unestablished"};
  if(readTiming.observedAt<at)return {...base,status:"not_configured",reason:"read_witness_before_event"};
  if(e.kind==="click_to_direct"){
    const c=a.campaign_evidence;
    if(c===null)return {...base,status:"not_configured",reason:"campaign_evidence_not_supplied",existing_funnel_candidate_ref:null};
    scope(c,e,["account_ref"],"campaign_evidence");
    const matches=["event_ref","campaign_ref","ad_ref","click_ref","region_code"].every(k=>c[k]===e[k]);
    const campaignTiming=witnessTiming(c,now,"campaign_evidence");
    const coversClick=campaignTiming.observedAt>=at;
    const status=!matches?"campaign_evidence_mismatch":!coversClick?"campaign_evidence_before_event":
      !campaignTiming.isCurrent?"expired_campaign_evidence":
      c.eligibility==="eligible"?"supplied_exact_eligible_campaign":c.eligibility==="ineligible"?"supplied_region_ineligible":"region_eligibility_unknown";
    return {...base,status,campaign_source_ref:c.source_ref,region_eligibility:matches&&coversClick&&campaignTiming.isCurrent?c.eligibility:"unknown",
      existing_funnel_candidate_ref:status==="supplied_exact_eligible_campaign"?c.existing_funnel_ref:null,funnel_started:false};
  }
  unique(a.media_evidence,m=>canonicalText([m.media_ref,m.revision]),"media_evidence");
  for(const [i,m] of a.media_evidence.entries()){
    scope(m,a,["account_ref"],"media_evidence["+i+"]");observed(m.observed_at,now,"media_evidence["+i+"].observed_at");
  }
  const candidates=a.media_evidence.filter(m=>m.media_ref===e.media_ref&&(e.media_revision===null||m.revision===e.media_revision));
  if(candidates.length!==1)return {...base,status:"not_configured",reason:candidates.length?"ambiguous_media_revision":"exact_media_not_supplied"};
  const m=candidates[0],exact=e.media_revision!==null&&m.revision===e.media_revision;
  if(m.ownership==="unknown")return {...base,status:"not_configured",reason:"media_scope_unestablished"};
  const requiredKind=e.kind==="live_comment"?"live":e.kind==="share_to_dm"?e.shared_media_kind:"story";
  if(m.media_kind!==requiredKind)return {...base,status:"not_configured",reason:"media_kind_mismatch"};
  if((e.kind==="story_reply"||e.kind==="story_reaction"||e.kind==="live_comment")&&m.ownership!=="owned")
    return {...base,status:"not_configured",reason:"own_media_not_established"};
  if(e.kind==="live_comment"){
    const start=instant(e.live_window.start_at,"event.live_window.start_at"),end=e.live_window.end_at===null?null:instant(e.live_window.end_at,"event.live_window.end_at");
    if(end!==null&&end<start)fail("invalid_live_window","event.live_window");
    if(at<start||end!==null&&at>end)return {...base,status:"not_configured",reason:"outside_supplied_live_window"};
  }
  const message=e.kind==="story_reaction"?e.reaction_label:e.text;
  let reused=null;
  if(m.ownership==="owned"&&exact&&message!==null){
    const origin=e.kind==="story_reply"||e.kind==="story_reaction"?"story_reply":
      e.kind==="story_mention"?"mention":e.kind==="live_comment"?"comment":"direct";
    const r=executeInstagramIG2("instagram_incoming_content_context",{
      as_of:a.as_of,account_ref:a.account_ref,incoming:{
        event_id:e.event_ref,account_ref:a.account_ref,origin,content_id:e.media_ref,
        content_revision:e.media_revision,received_at:e.occurred_at,text:message,source_ref:e.source_ref
      },content:a.content,offers:a.offers
    });
    reused=r.ok?r.result:{status:"existing_context_unavailable",error:r.error};
  }
  return {...base,status:exact?"supplied_exact_event_context":"supplied_media_revision_unconfirmed",
    media_context:m,content_revision_confirmed_by_supplied_evidence:exact,
    existing_F272_context:reused,external_media_retrieved:false};
}
export const IG4_CONTEXT_HANDLERS={instagram_inbound_event_context_review:context};
