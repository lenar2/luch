// F355–359: supplied subscription evidence and editable requested-operation drafts.
// No provider requests, renewal charge, method/plan/access change or contact.
import {str,pattern,id,stamp,en,integer,nullable,list,shape,READ_ONLY,fail,instant,observed,
  scope,unique,artifact,executeSupplied,registerSupplied,cmp} from "./core_getcourse_supplied_data.mjs";
const amount=integer(0,1_000_000_000_000);
const denom={currency:pattern(3,"^[A-Z]{3}$"),minor_unit_exponent:integer(0,3)};
const scopeFields={school_id:id,customer_ref:id,subscription_id:id};
const scopeKeys=["school_id","customer_ref","subscription_id"];
const status=en("active","paused","cancelled","expired","unknown");
const renewalMode=en("manual","automatic","off","unknown");
const actions=["manual_renewal","automatic_renewal","update_payment_method","pause","resume","cancel",
  "set_manual_renewal","disable_automatic_renewal","change_plan"];
const subscription=shape({...scopeFields,...denom,product_id:id,plan_id:id,revision_id:id,source_id:id,observed_at:stamp,
  status,renewal_mode:renewalMode,billing_state:en("current","failed","pending","unknown"),
  payment_method_state:en("available","unavailable","unknown"),period_start:nullable(stamp),period_end:nullable(stamp),
  next_renewal_at:nullable(stamp),access_through:nullable(stamp),renewal_amount_minor_units:nullable(amount),
  purchase_refs:list(id,100),access_refs:list(id,100)});
const terms=shape({...scopeFields,product_id:id,plan_id:id,terms_revision_id:id,source_id:id,observed_at:stamp,
  valid_until:nullable(stamp),supported_actions:list(en(...actions),actions.length)});
const intent=shape({...scopeFields,revision_id:id,action:en(...actions),source_id:id,observed_at:stamp,
  state:en("confirmed","withdrawn","unknown")});
const base={...scopeFields,as_of:stamp,subscription,terms:nullable(terms)};
const renewalSchema=shape({...base,requested_mode:en("manual","automatic"),intent:nullable(intent)});
const failure=shape({...scopeFields,attempt_id:id,source_id:id,occurred_at:stamp,observed_at:stamp,
  reason:en("payment_declined","method_expired","method_unavailable","provider_error","unknown"),
  payment_state:en("none_posted_confirmed","posted","pending","unknown"),payment_source_id:id,payment_observed_at:stamp,
  provider_next_retry_at:nullable(stamp)});
const notificationConsent=shape({...scopeFields,purpose:en("renewal_failure_notice"),source_id:id,observed_at:stamp,
  state:en("granted","withdrawn","denied","unknown"),valid_until:nullable(stamp)});
const failedSchema=shape({...base,language:en("ru","en"),failure,notification_consent:nullable(notificationConsent)});
const activityEvidence=shape({...scopeFields,course_id:id,learner_ref:id,link_source_id:id,source_id:id,observed_at:stamp,
  window_start:stamp,window_end:stamp,state:en("activity_observed","no_activity_observed_in_covered_window","insufficient_evidence","insufficient_enrollment_history")});
const historyEvent=shape({...scopeFields,event_id:id,source_id:id,observed_at:stamp,occurred_at:stamp,
  kind:en("purchase_confirmed","renewal_confirmed","renewal_failed","cancellation_requested")});
const continuitySchema=shape({...base,activity_evidence:nullable(activityEvidence),max_activity_age_days:integer(0,365),
  purchase_history:list(historyEvent,250),renewal_due_window_days:integer(0,90)});
const selfAction=en("pause","resume","cancel","set_manual_renewal","disable_automatic_renewal");
const actionEffect=shape({...scopeFields,revision_id:id,action:selfAction,source_id:id,observed_at:stamp,
  effective_at:stamp,resulting_status:status,resulting_renewal_mode:renewalMode,resulting_access_through:nullable(stamp)});
const selfServiceSchema=shape({...base,requested_action:selfAction,intent:nullable(intent),effect:nullable(actionEffect)});
const targetPlan=shape({...scopeFields,...denom,product_id:id,plan_id:id,source_id:id,observed_at:stamp,
  renewal_amount_minor_units:nullable(amount),availability:en("available","unavailable","unknown")});
const transition=shape({...scopeFields,...denom,from_revision_id:id,target_product_id:id,target_plan_id:id,
  source_id:id,observed_at:stamp,valid_until:nullable(stamp),effective_at:stamp,
  preserved_purchase_refs:list(id,100),preserved_access_refs:list(id,100),resulting_access_through:nullable(stamp),
  adjustment_kind:en("none","pay","credit","unknown"),adjustment_minor_units:nullable(amount)});
const transitionSchema=shape({...base,intent:nullable(intent),target_plan:targetPlan,transition_terms:nullable(transition)});
export const GETCOURSE_SUBSCRIPTION_DESCRIPTORS=[
  {name:"getcourse_subscription_renewal_review",title:"Review manual or automatic subscription renewal",
    description:"Review supplied current subscription, exact terms, requested renewal mode and intent; prepare next-step draft without renewal or charge.",inputSchema:renewalSchema,annotations:READ_ONLY},
  {name:"getcourse_failed_renewal_review",title:"Review a failed subscription renewal",
    description:"Review a supplied failed attempt, authoritative payment witness and permitted method-update route; optional consent-scoped notification draft, never sends or retries.",inputSchema:failedSchema,annotations:READ_ONLY},
  {name:"getcourse_subscription_continuity_review",title:"Review evidenced subscription continuity signals",
    description:"Combine explicit renewal, cancellation and scoped learning activity evidence for human review, without churn probability, scoring, profiling or contact.",inputSchema:continuitySchema,annotations:READ_ONLY},
  {name:"getcourse_subscription_self_service_draft",title:"Draft a requested pause, resume or cancellation",
    description:"Check supplied exact revision, current terms and stated subscriber intent, preserve supplied effect/access dates. No actual subscription change.",inputSchema:selfServiceSchema,annotations:READ_ONLY},
  {name:"getcourse_subscription_plan_transition_draft",title:"Review a requested tariff transition",
    description:"Compare exact supplied target plan and provider transition terms, explicit amounts and preservation of existing purchases/access. No upgrade, payment or access change.",inputSchema:transitionSchema,annotations:READ_ONLY}
];
export const GETCOURSE_SUBSCRIPTION_NAMES=GETCOURSE_SUBSCRIPTION_DESCRIPTORS.map(d=>d.name);
export const GETCOURSE_SUBSCRIPTION_REQUIREMENTS={getcourse_subscription_renewal_review:["F355"],getcourse_failed_renewal_review:["F356"],
  getcourse_subscription_continuity_review:["F357"],getcourse_subscription_self_service_draft:["F358"],getcourse_subscription_plan_transition_draft:["F359"]};
export const GETCOURSE_SUBSCRIPTION_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",requirements:["F355","F356","F357","F358","F359"]};
export const GETCOURSE_SUBSCRIPTION_INTENT_HINTS=["продление подписки","неуспешное продление","риск непродления","пауза подписки",
  "отмена подписки","переход между тарифами","failed renewal","plan transition"];
const isoOrNull=(value,p)=>value===null?null:instant(value,p);
const sameDenom=(a,b)=>a.currency===b.currency&&a.minor_unit_exponent===b.minor_unit_exponent;
const denomOf=x=>({currency:x.currency,minor_unit_exponent:x.minor_unit_exponent});
function validity(e,asOf,p){
  const at=observed(e.observed_at,asOf,p+".observed_at"),
    until=e.valid_until===null?null:instant(e.valid_until,p+".valid_until");
  if(until!==null&&until<at)fail("invalid_validity_window",p);
  return until===null||until>=asOf;
}
function context(input){
  const asOf=instant(input.as_of,"as_of"),s=input.subscription;
  scope(s,input,scopeKeys,"subscription");observed(s.observed_at,asOf,"subscription.observed_at");
  const start=isoOrNull(s.period_start,"subscription.period_start"),end=isoOrNull(s.period_end,"subscription.period_end");
  if(start!==null&&end!==null&&end<=start)fail("invalid_billing_period","subscription");
  const next=isoOrNull(s.next_renewal_at,"subscription.next_renewal_at");
  isoOrNull(s.access_through,"subscription.access_through");
  unique(s.purchase_refs,x=>x,"subscription.purchase_refs");unique(s.access_refs,x=>x,"subscription.access_refs");
  let usableTerms=false;
  if(input.terms){
    scope(input.terms,input,scopeKeys,"terms");
    if(input.terms.product_id!==s.product_id||input.terms.plan_id!==s.plan_id)fail("terms_plan_mismatch","terms");
    unique(input.terms.supported_actions,x=>x,"terms.supported_actions");
    usableTerms=validity(input.terms,asOf,"terms");
  }
  const base={school_id:input.school_id,customer_ref:input.customer_ref,subscription_id:input.subscription_id,
    subscription_source_id:s.source_id,expected_revision_id:s.revision_id,terms_source_id:input.terms?.source_id??null,
    terms_revision_id:input.terms?.terms_revision_id??null,terms_current_in_supplied_evidence:usableTerms,
    current_status:s.status,current_renewal_mode:s.renewal_mode,current_billing_state:s.billing_state,
    current_access_through:s.access_through,...denomOf(s)};
  return {asOf,s,next,usableTerms,base,supports:action=>usableTerms&&input.terms.supported_actions.includes(action)};
}
function intentState(i,input,asOf,action){
  if(!i)return "intent_not_supplied";
  scope(i,input,scopeKeys,"intent");observed(i.observed_at,asOf,"intent.observed_at");
  if(i.revision_id!==input.subscription.revision_id||i.action!==action)fail("intent_scope_or_revision_mismatch","intent");
  return i.state==="confirmed"?"supplied_intent_confirmed":i.state==="withdrawn"?"intent_withdrawn":"intent_unknown";
}
function renewalReview(input){
  const c=context(input),s=c.s,action=input.requested_mode==="manual"?"manual_renewal":"automatic_renewal";
  const intent=intentState(input.intent,input,c.asOf,action);
  let state;
  if(s.billing_state==="pending"||s.billing_state==="unknown")state="payment_state_needs_reconciliation";
  else if(s.billing_state==="failed")state="failed_renewal_review_needed";
  else if(input.requested_mode==="automatic"&&s.renewal_mode==="automatic"&&s.status==="active")state="automatic_renewal_already_configured_in_supplied_record";
  else if(!c.usableTerms)state="terms_not_configured_or_stale";
  else if(!c.supports(action))state="requested_mode_not_supported_by_supplied_terms";
  else if(intent!=="supplied_intent_confirmed")state=intent;
  else if(s.status!=="active"&&(s.status!=="expired"||input.requested_mode==="automatic"))state="subscription_state_needs_review";
  else if(s.renewal_amount_minor_units===null||s.next_renewal_at===null)state="renewal_amount_or_date_unknown";
  else if(input.requested_mode==="automatic"&&s.payment_method_state!=="available")state="payment_method_needs_review";
  else state="draft_candidate";
  return {...c.base,requested_mode:input.requested_mode,requested_action:action,status:state,intent_state:intent,
    renewal_amount_minor_units:s.renewal_amount_minor_units,next_renewal_at:s.next_renewal_at,
    payment_method_state:s.payment_method_state,renewal_performed:false,
    candidate:state==="draft_candidate"?{action,expected_revision_id:s.revision_id,terms_revision_id:input.terms.terms_revision_id,
      intent_source_id:input.intent.source_id,provider_action_status:"not_configured"}:null,
    interpretation:"Only supplied state and terms. Existing authorized provider must verify current revision, payment and actual subscriber intent; no automatic renewal change or charge performed."};
}
function failedRenewal(input){
  const c=context(input),f=input.failure,consent=input.notification_consent;
  scope(f,input,scopeKeys,"failure");
  const when=instant(f.occurred_at,"failure.occurred_at"),fAt=observed(f.observed_at,c.asOf,"failure.observed_at"),
    pAt=observed(f.payment_observed_at,c.asOf,"failure.payment_observed_at");
  if(when>fAt)fail("failure_after_observation","failure");
  const retry=isoOrNull(f.provider_next_retry_at,"failure.provider_next_retry_at");
  if(retry!==null&&retry<when)fail("retry_precedes_failure","failure.provider_next_retry_at");
  let consentValid=false;
  if(consent){scope(consent,input,scopeKeys,"notification_consent");
    consentValid=validity(consent,c.asOf,"notification_consent")&&consent.state==="granted";}
  let state;
  if(f.payment_state==="posted")state="posted_payment_review";
  else if(f.payment_state!=="none_posted_confirmed"||pAt<fAt||c.s.billing_state==="pending"||c.s.billing_state==="unknown")state="payment_outcome_unknown_or_in_flight";
  else if(c.s.billing_state!=="failed")state="current_billing_state_differs_from_failure";
  else if(retry!==null&&retry>=c.asOf)state="existing_provider_retry_scheduled_review";
  else state="failure_evidence_review";
  const next=[];
  if(state==="payment_outcome_unknown_or_in_flight"||state==="posted_payment_review")next.push("Reconcile the existing provider payment receipt first; do not initiate another charge.");
  else if(state==="existing_provider_retry_scheduled_review")next.push("Review the existing provider retry schedule instead of starting another attempt.");
  else if(state==="failure_evidence_review"){
    if(["payment_declined","method_expired","method_unavailable"].includes(f.reason))
      next.push(c.supports("update_payment_method")?"Review the provider's existing self-service payment-method update route.":"Verify whether the current provider permits method updates.");
    else next.push("Review the exact supplied provider failure receipt and current subscription state.");
  }
  const ru=input.language==="ru";
  const draft=consentValid&&state==="failure_evidence_review"?
    (ru?"Не удалось подтвердить продление вашей подписки. При желании проверьте состояние подписки и доступные способы оплаты в личном кабинете. Если платёж уже произведён, не повторяйте его.":
    "Your subscription renewal could not be confirmed. If helpful, review the subscription and available payment methods in your account. If payment has already posted, do not repeat it."):null;
  return {...c.base,status:state,attempt_id:f.attempt_id,failure_source_id:f.source_id,payment_source_id:f.payment_source_id,
    failure_reason:f.reason,payment_state:f.payment_state,provider_next_retry_at:f.provider_next_retry_at,next_checks:next,
    method_update_supported_in_supplied_terms:c.supports("update_payment_method"),
    notification_draft:draft===null?null:{text:draft,consent_source_id:consent.source_id,requires_fresh_scope_and_consent:true},
    retry_performed:false,method_changed:false,notification_sent:false,
    interpretation:"A supplied failed attempt is not proof of no payment. No provider retry, account change or contact was made."};
}
function continuityReview(input){
  const c=context(input),a=input.activity_evidence,events=[];
  unique(input.purchase_history,e=>e.event_id,"purchase_history");
  for(const e of input.purchase_history){
    scope(e,input,scopeKeys,"purchase_history."+e.event_id);
    const t=instant(e.occurred_at,"purchase_history."+e.event_id+".occurred_at"),seen=observed(e.observed_at,c.asOf,"purchase_history."+e.event_id+".observed_at");
    if(t>seen)fail("event_after_observation","purchase_history."+e.event_id);
    events.push({...e,t});
  }
  const signals=[];
  if(c.s.billing_state==="failed")signals.push({kind:"billing_failure_observed",source_id:c.s.source_id});
  if(c.s.billing_state==="pending"||c.s.billing_state==="unknown")signals.push({kind:"billing_outcome_unresolved",source_id:c.s.source_id});
  if(c.s.status==="cancelled"||c.s.renewal_mode==="off")signals.push({kind:"cancellation_or_no_renewal_observed",source_id:c.s.source_id});
  const latest=Math.max(-Infinity,...events.filter(e=>e.kind!=="purchase_confirmed").map(e=>e.t));
  const latestEvents=events.filter(e=>e.t===latest&&e.kind!=="purchase_confirmed");
  const kinds=new Set(latestEvents.map(e=>e.kind));
  if(kinds.size>1)signals.push({kind:"conflicting_same_time_renewal_history",source_ids:latestEvents.map(e=>e.source_id)});
  else if(kinds.has("renewal_failed")||kinds.has("cancellation_requested"))
    signals.push({kind:kinds.has("renewal_failed")?"latest_renewal_failure_observed":"latest_cancellation_request_observed",source_ids:latestEvents.map(e=>e.source_id)});
  if(c.next!==null&&c.next>=c.asOf&&c.next-c.asOf<=input.renewal_due_window_days*86400000)
    signals.push({kind:"renewal_due_in_supplied_window",source_id:c.s.source_id,next_renewal_at:c.s.next_renewal_at});
  if(c.next!==null&&c.next<c.asOf)signals.push({kind:"renewal_date_elapsed_needs_current_status",source_id:c.s.source_id});
  let activityState="not_supplied";
  if(a){
    scope(a,input,scopeKeys,"activity_evidence");
    const seen=observed(a.observed_at,c.asOf,"activity_evidence.observed_at"),
      start=instant(a.window_start,"activity_evidence.window_start"),end=instant(a.window_end,"activity_evidence.window_end");
    if(end<start||end>seen)fail("invalid_activity_window","activity_evidence");
    activityState=c.asOf-end>input.max_activity_age_days*86400000?"stale_activity_evidence":a.state;
    if(activityState==="no_activity_observed_in_covered_window")signals.push({kind:"no_activity_observed_in_supplied_covered_window",
      source_id:a.source_id,link_source_id:a.link_source_id,course_id:a.course_id,window_end:a.window_end});
  }
  return {...c.base,activity_evidence_state:activityState,history_source_ids:[...new Set(events.map(e=>e.source_id))].sort(cmp),
    signals,review_status:signals.length?"evidenced_signals_for_human_review":"no_specific_signal_in_supplied_data",
    interpretation:"Pass through existing GC2-style observed learning state only with supplied customer/learner link evidence. No churn probability, customer ranking, causal inference, outreach, or automated renewal decision."};
}
function selfService(input){
  const c=context(input),s=c.s,action=input.requested_action,i=intentState(input.intent,input,c.asOf,action),e=input.effect;
  if(e){
    scope(e,input,scopeKeys,"effect");observed(e.observed_at,c.asOf,"effect.observed_at");
    if(e.revision_id!==s.revision_id||e.action!==action)fail("effect_scope_or_revision_mismatch","effect");
    instant(e.effective_at,"effect.effective_at");isoOrNull(e.resulting_access_through,"effect.resulting_access_through");
    const wrong=(action==="pause"&&e.resulting_status!=="paused")||(action==="resume"&&e.resulting_status!=="active")||
      (action==="cancel"&&e.resulting_status!=="cancelled")||(action==="set_manual_renewal"&&e.resulting_renewal_mode!=="manual")||
      (action==="disable_automatic_renewal"&&e.resulting_renewal_mode!=="off");
    if(wrong)fail("requested_action_effect_mismatch","effect");
  }
  let state;
  if(i!=="supplied_intent_confirmed")state=i;
  else if(!c.usableTerms)state="terms_not_configured_or_stale";
  else if(!c.supports(action))state="action_not_supported_by_supplied_terms";
  else if((action==="pause"&&s.status==="paused")||(action==="cancel"&&s.status==="cancelled")||(action==="resume"&&s.status==="active")||
    (action==="set_manual_renewal"&&s.renewal_mode==="manual")||(action==="disable_automatic_renewal"&&s.renewal_mode==="off"))state="requested_state_already_observed";
  else if(!e)state="effect_not_supplied";
  else if(Date.parse(e.effective_at)<c.asOf)state="effective_date_elapsed_review";
  else if(input.terms.valid_until!==null&&Date.parse(input.terms.valid_until)<Date.parse(e.effective_at))state="terms_expire_before_effect";
  else state="draft_candidate";
  const plan=state==="draft_candidate"?{school_id:input.school_id,customer_ref:input.customer_ref,subscription_id:input.subscription_id,
    expected_revision_id:s.revision_id,terms_revision_id:input.terms.terms_revision_id,action,intent_source_id:input.intent.source_id,
    supplied_effect:{...e},provider_action_status:"not_configured"}:null;
  return {...c.base,requested_action:action,intent_state:i,status:state,
    supplied_effect:e,artifact:plan?artifact("subscription-change-draft.json","application/json; charset=utf-8",plan):null,
    change_performed:false,interpretation:"The subscriber's requested cancellation or pause is not delayed by a payment retry here; existing provider applies its actual policy and returns a real effect/access receipt. No subscription state changed."};
}
function planTransition(input){
  const c=context(input),s=c.s,t=input.target_plan,e=input.transition_terms,action="change_plan",i=intentState(input.intent,input,c.asOf,action);
  scope(t,input,scopeKeys,"target_plan");observed(t.observed_at,c.asOf,"target_plan.observed_at");
  let eValid=false,missingPurchases=[],missingAccess=[];
  if(e){
    scope(e,input,scopeKeys,"transition_terms");eValid=validity(e,c.asOf,"transition_terms");
    if(e.from_revision_id!==s.revision_id||e.target_product_id!==t.product_id||e.target_plan_id!==t.plan_id||!sameDenom(e,t))fail("transition_target_or_revision_mismatch","transition_terms");
    instant(e.effective_at,"transition_terms.effective_at");isoOrNull(e.resulting_access_through,"transition_terms.resulting_access_through");
    unique(e.preserved_purchase_refs,x=>x,"transition_terms.preserved_purchase_refs");unique(e.preserved_access_refs,x=>x,"transition_terms.preserved_access_refs");
    if((e.adjustment_kind==="unknown"&&e.adjustment_minor_units!==null)||(e.adjustment_kind==="none"&&e.adjustment_minor_units!==0)||
      (["pay","credit"].includes(e.adjustment_kind)&&(e.adjustment_minor_units===null||e.adjustment_minor_units===0)))fail("invalid_explicit_adjustment","transition_terms");
    missingPurchases=s.purchase_refs.filter(r=>!e.preserved_purchase_refs.includes(r));
    missingAccess=s.access_refs.filter(r=>!e.preserved_access_refs.includes(r));
  }
  let state;
  if(i!=="supplied_intent_confirmed")state=i;
  else if(s.product_id===t.product_id&&s.plan_id===t.plan_id)state="target_plan_already_observed";
  else if(!c.usableTerms||!c.supports(action))state="transition_not_configured_in_current_terms";
  else if(t.availability!=="available")state="target_availability_not_confirmed";
  else if(!e||!eValid)state="transition_terms_missing_or_stale";
  else if(s.billing_state==="pending"||s.billing_state==="unknown")state="payment_state_needs_reconciliation";
  else if(missingPurchases.length||missingAccess.length)state="preservation_not_evidenced";
  else if(s.access_through!==null&&e.resulting_access_through===null)state="access_end_not_evidenced";
  else if(s.access_through!==null&&Date.parse(e.resulting_access_through)<Date.parse(s.access_through))state="access_end_change_requires_review";
  else if(e.adjustment_kind==="unknown"||t.renewal_amount_minor_units===null)state="adjustment_or_target_amount_unknown";
  else if(Date.parse(e.effective_at)<c.asOf)state="effective_date_elapsed_review";
  else if([input.terms.valid_until,e.valid_until].some(until=>until!==null&&Date.parse(until)<Date.parse(e.effective_at)))state="terms_expire_before_effect";
  else state="draft_candidate";
  const plan=state==="draft_candidate"?{school_id:input.school_id,customer_ref:input.customer_ref,subscription_id:input.subscription_id,
    expected_revision_id:s.revision_id,terms_revision_id:input.terms.terms_revision_id,intent_source_id:input.intent.source_id,
    target_plan:t,supplied_transition_terms:e,provider_action_status:"not_configured"}:null;
  return {...c.base,status:state,intent_state:i,target_product_id:t.product_id,target_plan_id:t.plan_id,target_source_id:t.source_id,
    target_denomination:denomOf(t),current_renewal_amount_minor_units:s.renewal_amount_minor_units,target_renewal_amount_minor_units:t.renewal_amount_minor_units,
    same_denomination:sameDenom(s,t),renewal_price_difference_minor_units:sameDenom(s,t)&&s.renewal_amount_minor_units!==null&&t.renewal_amount_minor_units!==null?t.renewal_amount_minor_units-s.renewal_amount_minor_units:null,
    missing_preserved_purchase_refs:missingPurchases,missing_preserved_access_refs:missingAccess,
    supplied_transition_terms:e,artifact:plan?artifact("subscription-plan-transition-draft.json","application/json; charset=utf-8",plan):null,
    transition_performed:false,interpretation:"Price difference is not a proration or charge. Only supplied explicit transition adjustment/entitlement evidence is considered; no actual plan/payment/access change."};
}
const handlers={getcourse_subscription_renewal_review:renewalReview,getcourse_failed_renewal_review:failedRenewal,
  getcourse_subscription_continuity_review:continuityReview,getcourse_subscription_self_service_draft:selfService,
  getcourse_subscription_plan_transition_draft:planTransition};
export const executeGetcourseSubscription=(name,args)=>executeSupplied(GETCOURSE_SUBSCRIPTION_DESCRIPTORS,handlers,name,args);
export const registerGetcourseSubscriptionPort=(s,deps)=>registerSupplied(GETCOURSE_SUBSCRIPTION_DESCRIPTORS,executeGetcourseSubscription,s,deps);
