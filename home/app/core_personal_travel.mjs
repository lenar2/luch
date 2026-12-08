// F238/F239: exact supplied travel/local quotes, native reservation change
// manifests and booking receipt review. Reuses existing search/booking routes;
// never performs a search, reservation, cancellation, payment or contact.
import {str,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,fail,instant,observed,
  scope,unique,canonicalText,artifact,executeSupplied,registerSupplied,cmp} from "./core_getcourse_supplied_data.mjs";
import {amount,opaque,denom,denomOf,quoteEvidence,availability,maxAge,priceParts,quoteFresh,
  quoteTotal,rankPrices,sumAmounts,multiplyAmount,dateOnly,dateNumber,optionalTime} from "./core_personal_quote.mjs";
const seen={source_id:id,observed_at:stamp},tri=en("yes","no","unknown");
const tripScope={account_ref:id,trip_ref:id},tripKeys=Object.keys(tripScope);
const mode=en("walk","bicycle","car","taxi","bus","train","metro","tram","flight","ferry","other");
const leg=shape({leg_ref:opaque,from_place_ref:opaque,to_place_ref:opaque,mode,service_ref:nullable(opaque),departure_at:stamp,arrival_at:stamp,
  distance_m:nullable(integer(0,100_000_000)),fare_for_party_minor_units:nullable(amount),availability,step_free:tri,source_id:id});
const routeQuote=shape({...tripScope,...denom,...quoteEvidence,route_ref:opaque,traveler_count:integer(1,100),availability,
  legs:list(leg,50,1),reported_transfers:nullable(integer(0,100)),price:priceParts});
const routeSchema=shape({...tripScope,as_of:stamp,max_quote_age_minutes:maxAge,origin_place_ref:opaque,destination_place_ref:opaque,
  traveler_count:integer(1,100),earliest_departure_at:nullable(stamp),latest_arrival_at:nullable(stamp),allowed_modes:list(mode,11,1),
  max_transfers:nullable(integer(0,100)),step_free_required:bool,quotes:list(routeQuote,100)});

const lodgingScope={account_ref:id,stay_ref:id},lodgingKeys=Object.keys(lodgingScope);
const nightlyRate=shape({date:dateOnly,per_room_minor_units:nullable(amount)});
const lodgingQuote=shape({...lodgingScope,...quoteEvidence,...denom,lodging_ref:opaque,offer_ref:opaque,label:str(200),destination_ref:opaque,
  check_in:dateOnly,check_out:dateOnly,rooms:integer(1,50),guests:integer(1,100),availability,
  base_basis:en("entire_stay","nightly_rates"),stay_base_minor_units:nullable(amount),nightly_rates:list(nightlyRate,366),price:priceParts,
  distance_target_ref:nullable(opaque),distance_m:nullable(integer(0,100_000_000)),amenities:list(str(100),40),
  cancellation_state:en("free_cancellation_in_supplied_terms","paid_cancellation_in_supplied_terms","non_refundable_in_supplied_terms","unknown"),
  free_cancellation_until:nullable(stamp),condition_summary:nullable(str(400))});
const lodgingSchema=shape({...lodgingScope,as_of:stamp,max_quote_age_minutes:maxAge,destination_ref:opaque,check_in:dateOnly,check_out:dateOnly,
  rooms:integer(1,50),guests:integer(1,100),distance_target_ref:nullable(opaque),quotes:list(lodgingQuote,100)});

const localScope={account_ref:id,local_request_ref:id},localKeys=Object.keys(localScope);
const localQuote=shape({...localScope,...denom,...quoteEvidence,service_ref:opaque,label:str(200),category_ref:opaque,area_ref:opaque,
  availability,operating_state:en("open","closed","unknown"),slot_start_at:nullable(stamp),slot_end_at:nullable(stamp),party_capacity:nullable(integer(1,100)),
  base_minor_units:nullable(amount),price:priceParts,distance_target_ref:nullable(opaque),distance_m:nullable(integer(0,100_000_000)),
  rating_thousandths:nullable(integer(0,5000)),rating_count:nullable(integer(0,1_000_000_000)),condition_summary:nullable(str(400))});
const localSchema=shape({...localScope,as_of:stamp,max_quote_age_minutes:maxAge,category_ref:opaque,area_ref:opaque,distance_target_ref:nullable(opaque),
  requested_start_at:nullable(stamp),party_size:integer(1,100),must_be_open_now:bool,quotes:list(localQuote,150)});

const bookingScope={account_ref:id,provider_ref:opaque,booking_request_ref:id},bookingKeys=Object.keys(bookingScope);
const action=en("create","change","cancel"),paymentState=en("not_started","posted","pending","unknown"),
  reservationState=en("confirmed","pending","cancelled","expired","unknown");
const bookingIntent=shape({...bookingScope,...seen,action,state:en("confirmed","withdrawn","unknown"),reservation_ref:nullable(opaque),
  expected_revision_ref:nullable(opaque),selected_offer_ref:nullable(opaque),requested_start_at:nullable(stamp),requested_end_at:nullable(stamp),party_size:nullable(integer(1,100))});
const reservation=shape({...bookingScope,...denom,...seen,reservation_ref:opaque,revision_ref:opaque,state:reservationState,
  selected_offer_ref:nullable(opaque),start_at:stamp,end_at:stamp,party_size:integer(1,100),quoted_total_minor_units:nullable(amount),payment_state:paymentState});
const bookingQuote=shape({...bookingScope,...denom,...quoteEvidence,offer_ref:opaque,start_at:stamp,end_at:stamp,party_size:integer(1,100),
  availability,base_minor_units:nullable(amount),price:priceParts});
const bookingTerms=shape({...bookingScope,...denom,...quoteEvidence,action,reservation_ref:nullable(opaque),expected_revision_ref:nullable(opaque),selected_offer_ref:nullable(opaque),
  selected_quote_source_id:nullable(id),
  disposition:en("allowed_in_supplied_terms","manual_review","not_supported","unknown"),explicit_additional_charge_minor_units:nullable(amount),
  explicit_refund_minor_units:nullable(amount),effective_at:nullable(stamp),condition_summary:nullable(str(500))});
const bookingRoute=shape({...bookingScope,...quoteEvidence,action,reservation_ref:nullable(opaque),expected_revision_ref:nullable(opaque),selected_offer_ref:nullable(opaque),
  selected_quote_source_id:nullable(id),
  route_kind:en("official_provider","existing_authorized_booking","unknown"),route_state:en("available_in_supplied_record","not_configured","denied","unknown")});
const bookingSchema=shape({...bookingScope,as_of:stamp,max_evidence_age_minutes:maxAge,intent:bookingIntent,current_reservation:nullable(reservation),
  selected_quote:nullable(bookingQuote),terms:nullable(bookingTerms),route:nullable(bookingRoute)});
const bookingReceipt=shape({...bookingScope,...denom,...seen,action,reservation_ref:opaque,previous_revision_ref:nullable(opaque),current_revision_ref:nullable(opaque),
  state:en("confirmed","changed","cancelled","pending","failed","unknown"),selected_offer_ref:nullable(opaque),start_at:nullable(stamp),end_at:nullable(stamp),
  party_size:nullable(integer(1,100)),quoted_total_minor_units:nullable(amount),payment_state:paymentState});
const receiptSchema=shape({...bookingScope,as_of:stamp,max_evidence_age_minutes:maxAge,intent:bookingIntent,receipt:nullable(bookingReceipt)});

export const PERSONAL_TRAVEL_DESCRIPTORS=[
  {name:"personal_route_transport_compare",title:"Compare routes and transport options",description:"Compare supplied exact door-to-door route legs and party prices, duration, changes, accessibility, service evidence and time windows. No search or reservation.",inputSchema:routeSchema,annotations:READ_ONLY},
  {name:"personal_lodging_stay_compare",title:"Compare accommodation for a complete stay",description:"Compare exact same-date, room and guest quotes, nightly or whole-stay costs, fees, tax, availability, distance and supplied conditions. No booking.",inputSchema:lodgingSchema,annotations:READ_ONLY},
  {name:"personal_local_service_compare",title:"Compare local service options",description:"Compare supplied local service category, area, time, capacity, current status, quote, distance and rating evidence. No external search, contact or reservation.",inputSchema:localSchema,annotations:READ_ONLY},
  {name:"personal_booking_change_draft",title:"Prepare a booking, change or cancellation request",description:"Review exact supplied booking revision, quote, explicit terms, user intent and existing authorized native route; prepare editable draft, never book or cancel.",inputSchema:bookingSchema,annotations:READ_ONLY},
  {name:"personal_booking_receipt_review",title:"Reconcile a supplied booking receipt",description:"Compare actual supplied provider booking/change/cancellation receipt against exact requested account, reservation, revision, date and party. Payment separately; no external action.",inputSchema:receiptSchema,annotations:READ_ONLY}
];
export const PERSONAL_TRAVEL_NAMES=PERSONAL_TRAVEL_DESCRIPTORS.map(d=>d.name);
export const PERSONAL_TRAVEL_REQUIREMENTS={personal_route_transport_compare:["F238"],personal_lodging_stay_compare:["F238"],personal_local_service_compare:["F238"],
  personal_booking_change_draft:["F239"],personal_booking_receipt_review:["F239"]};
export const PERSONAL_TRAVEL_INTENT_HINTS=["маршрут","маршруты","транспорт","отель","гостиница","жильё на поездку","местные услуги","ближайшая услуга",
  "перенести бронь","отменить бронь","подтвердить бронь","изменение бронирования","отмена бронирования","route comparison","transport options","hotel","local services","reservation change","cancel reservation"];

const vals=(x,keys)=>Object.fromEntries(keys.map(k=>[k,x[k]]));
const lodgingKey=x=>canonicalText([x.lodging_ref,x.offer_ref]);
function read(x,input,keys,asOf,field){scope(x,input,keys,field);return observed(x.observed_at,asOf,field+".observed_at");}
function times(start,end,field){const a=optionalTime(start,field+".start"),b=optionalTime(end,field+".end");
  if(a!==null&&b!==null&&b<=a)fail("invalid_time_window",field);return {start:a,end:b};}
const fresh=(seen,asOf,age)=>asOf-Date.parse(seen)<=age*60_000;
const scoreDistance=(rows,key)=>rows.filter(r=>r.eligible_for_comparison&&r.distance_m!==null).sort((a,b)=>a.distance_m-b.distance_m||cmp(key(a),key(b))).map(r=>({option_ref:key(r),distance_m:r.distance_m}));

function routes(input){
  const asOf=instant(input.as_of,"as_of"),earliest=optionalTime(input.earliest_departure_at,"earliest_departure_at"),latest=optionalTime(input.latest_arrival_at,"latest_arrival_at");
  if(earliest!==null&&latest!==null&&latest<=earliest)fail("invalid_requested_route_window","request");
  unique(input.allowed_modes,x=>x,"allowed_modes");unique(input.quotes,x=>x.route_ref,"quotes");const rows=[];
  for(const q of input.quotes){scope(q,input,tripKeys,"quotes");const freshness=quoteFresh(q,asOf,input.max_quote_age_minutes,"quotes");unique(q.legs,x=>x.leg_ref,"quotes.legs");
    const legs=q.legs.map((l,index)=>({...l,index,start:instant(l.departure_at,"legs.departure_at"),end:instant(l.arrival_at,"legs.arrival_at")}));
    const issues=[];let wait=0,rideSeconds=0;
    for(let i=0;i<legs.length;i++){const l=legs[i];if(l.end<l.start)fail("arrival_precedes_departure","legs");rideSeconds+=(l.end-l.start)/1000;
      if(i){const before=legs[i-1];if(before.to_place_ref!==l.from_place_ref)issues.push("disconnected_legs");
        if(l.start<before.end)issues.push("overlapping_legs");else wait+=(l.start-before.end)/1000;}}
    const first=legs[0],last=legs[legs.length-1];
    if(first.from_place_ref!==input.origin_place_ref||last.to_place_ref!==input.destination_place_ref)issues.push("route_endpoint_differs");
    if(q.traveler_count!==input.traveler_count)issues.push("party_size_differs");
    const rides=legs.filter(l=>!["walk","bicycle"].includes(l.mode));
    let knownTransfers=0,unknownTransitions=0;
    for(let i=1;i<rides.length;i++){
      const previous=rides[i-1],next=rides[i];
      if(next.index>previous.index+1||next.mode!==previous.mode)knownTransfers++;
      else if(previous.service_ref===null||next.service_ref===null)unknownTransitions++;
      else if(next.service_ref!==previous.service_ref)knownTransfers++;
    }
    const computedTransfers=unknownTransitions===0?knownTransfers:null;
    const transferConflict=q.reported_transfers!==null&&
      (q.reported_transfers<knownTransfers||q.reported_transfers>knownTransfers+unknownTransitions);
    const transfers=transferConflict?null:q.reported_transfers??computedTransfers;
    const access=legs.some(l=>l.step_free==="no")?"no":legs.every(l=>l.step_free==="yes")?"yes":"unknown";
    const base=sumAmounts(q.legs,l=>l.fare_for_party_minor_units,"route_fares"),price=quoteTotal(base,q.price,"quotes.price");
    let status;
    if(issues.length)status="route_scope_or_continuity_differs";
    else if(first.start<asOf||(earliest!==null&&first.start<earliest)||(latest!==null&&last.end>latest))status="outside_requested_time_window";
    else if(legs.some(l=>!input.allowed_modes.includes(l.mode)))status="mode_not_requested";
    else if(input.step_free_required&&access!=="yes")status="required_accessibility_not_confirmed";
    else if(input.max_transfers!==null&&(transfers===null||transfers>input.max_transfers))status="transfer_constraint_not_confirmed";
    else if(freshness!=="within_supplied_freshness_window")status=freshness;
    else if(q.availability!=="available"||legs.some(l=>l.availability!=="available"))status="availability_not_confirmed";
    else status="comparable_supplied_route";
    rows.push({route_ref:q.route_ref,source_id:q.source_id,observed_at:q.observed_at,valid_until:q.valid_until,...denomOf(q),status,issues,freshness,
      eligible_for_comparison:status==="comparable_supplied_route",departure_at:first.departure_at,arrival_at:last.arrival_at,
      duration_seconds:issues.length?null:(last.end-first.start)/1000,in_leg_seconds:issues.length?null:rideSeconds,connection_wait_seconds:issues.length?null:wait,
      distance_m:legs.some(l=>l.distance_m===null)?null:legs.reduce((n,l)=>n+l.distance_m,0),reported_transfers:q.reported_transfers,computed_transfers:computedTransfers,
      transfer_count:transfers,transfer_evidence_conflict:transferConflict,step_free:access,legs:q.legs,price});
  }
  const timeRanking=rows.filter(r=>r.eligible_for_comparison).sort((a,b)=>a.duration_seconds-b.duration_seconds||cmp(a.departure_at,b.departure_at)||cmp(a.route_ref,b.route_ref))
    .map(r=>({route_ref:r.route_ref,duration_seconds:r.duration_seconds,departure_at:r.departure_at,arrival_at:r.arrival_at}));
  return {...vals(input,tripKeys),rows,time_ranking:timeRanking,price_rankings:rankPrices(rows,r=>r.route_ref),provider_search_performed:false,
    next_route:rows.length?"Refresh the chosen route through its existing authorized source before departure.":"Collect current exact route and transport options through the existing authorized search/browser route.",
    interpretation:"Supplied route evidence only. Duration uses exact UTC leg times; missing prices, accessibility and availability are explicit, not guessed."};
}
function stays(input){
  const asOf=instant(input.as_of,"as_of"),from=dateNumber(input.check_in,"check_in"),to=dateNumber(input.check_out,"check_out"),nights=to-from;
  if(nights<=0||nights>366)fail("invalid_stay_dates","stay");unique(input.quotes,lodgingKey,"quotes");const rows=[];
  for(const q of input.quotes){scope(q,input,lodgingKeys,"quotes");const freshness=quoteFresh(q,asOf,input.max_quote_age_minutes,"quotes");
    const qFrom=dateNumber(q.check_in,"quote.check_in"),qTo=dateNumber(q.check_out,"quote.check_out");if(qTo<=qFrom||qTo-qFrom>366)fail("invalid_stay_dates","quotes");
    unique(q.nightly_rates,x=>x.date,"quotes.nightly_rates");for(const r of q.nightly_rates)if(dateNumber(r.date,"nightly_rates.date")<qFrom||dateNumber(r.date,"nightly_rates.date")>=qTo)fail("nightly_rate_outside_stay","quotes.nightly_rates");
    const nightly=q.nightly_rates.length===qTo-qFrom?sumAmounts(q.nightly_rates,r=>multiplyAmount(r.per_room_minor_units,q.rooms,"nightly_rate"),"nightly_sum"):null;
    const base=q.base_basis==="entire_stay"?q.stay_base_minor_units:nightly;
    const baseConflict=nightly!==null&&q.stay_base_minor_units!==null&&nightly!==q.stay_base_minor_units;
    const price=quoteTotal(base,q.price,"quotes.price");if(baseConflict){price.status="stay_base_and_nightly_rates_differ";price.comparable_total_minor_units=null;}
    const cancelUntil=optionalTime(q.free_cancellation_until,"free_cancellation_until");
    let cancellation=q.cancellation_state;if(cancellation==="free_cancellation_in_supplied_terms"&&cancelUntil!==null&&cancelUntil<asOf)cancellation="supplied_free_cancellation_deadline_elapsed";
    const distance=input.distance_target_ref!==null&&q.distance_target_ref===input.distance_target_ref?q.distance_m:null;
    let status;
    if(q.destination_ref!==input.destination_ref||qFrom!==from||qTo!==to||q.rooms!==input.rooms||q.guests!==input.guests)status="stay_scope_dates_or_party_differs";
    else if(freshness!=="within_supplied_freshness_window")status=freshness;
    else if(q.availability!=="available")status="availability_not_confirmed";
    else status="comparable_supplied_stay";
    rows.push({lodging_ref:q.lodging_ref,offer_ref:q.offer_ref,label:q.label,source_id:q.source_id,observed_at:q.observed_at,valid_until:q.valid_until,...denomOf(q),
      status,freshness,eligible_for_comparison:status==="comparable_supplied_stay",check_in:q.check_in,check_out:q.check_out,nights:qTo-qFrom,rooms:q.rooms,guests:q.guests,
      nightly_room_total_minor_units:nightly,base_basis:q.base_basis,price,distance_m:distance,amenities:q.amenities,cancellation_state:cancellation,
      free_cancellation_until:q.free_cancellation_until,condition_summary:q.condition_summary});
  }
  return {...vals(input,lodgingKeys),nights,rows,price_rankings:rankPrices(rows,lodgingKey,undefined,q=>({lodging_ref:q.lodging_ref,offer_ref:q.offer_ref})),distance_ranking:scoreDistance(rows,lodgingKey),provider_search_performed:false,
    interpretation:"Exact local calendar nights and rooms, supplied actual all-in or complete nightly prices only. No live availability, policy or booking guarantee."};
}
function localServices(input){
  const asOf=instant(input.as_of,"as_of"),requested=optionalTime(input.requested_start_at,"requested_start_at");unique(input.quotes,x=>x.service_ref,"quotes");const rows=[];
  for(const q of input.quotes){scope(q,input,localKeys,"quotes");const freshness=quoteFresh(q,asOf,input.max_quote_age_minutes,"quotes"),slot=times(q.slot_start_at,q.slot_end_at,"quotes.slot");
    const price=quoteTotal(q.base_minor_units,q.price,"quotes.price"),distance=input.distance_target_ref!==null&&q.distance_target_ref===input.distance_target_ref?q.distance_m:null;
    let status;
    if(q.category_ref!==input.category_ref||q.area_ref!==input.area_ref)status="service_category_or_area_differs";
    else if(freshness!=="within_supplied_freshness_window")status=freshness;
    else if(q.availability!=="available")status="availability_not_confirmed";
    else if(input.must_be_open_now&&q.operating_state!=="open")status="open_now_not_confirmed";
    else if(requested===null&&slot.end!==null&&slot.end<=asOf)status="supplied_slot_elapsed";
    else if(requested!==null&&(requested<asOf||slot.start===null||slot.end===null||requested<slot.start||requested>=slot.end))status="requested_slot_not_evidenced";
    else if(input.party_size>1&&(q.party_capacity===null||q.party_capacity<input.party_size))status="party_capacity_not_confirmed";
    else status="comparable_supplied_service";
    rows.push({service_ref:q.service_ref,label:q.label,source_id:q.source_id,observed_at:q.observed_at,valid_until:q.valid_until,...denomOf(q),status,freshness,
      eligible_for_comparison:status==="comparable_supplied_service",operating_state:q.operating_state,slot_start_at:q.slot_start_at,slot_end_at:q.slot_end_at,
      party_capacity:q.party_capacity,distance_m:distance,rating_thousandths:q.rating_thousandths,rating_count:q.rating_count,price,condition_summary:q.condition_summary});
  }
  return {...vals(input,localKeys),rows,price_rankings:rankPrices(rows,x=>x.service_ref),distance_ranking:scoreDistance(rows,x=>x.service_ref),provider_search_performed:false,
    interpretation:"Caller-supplied local service and current status evidence only. Distance targets, opening/slot and price uncertainty stay distinct; no contact or booking."};
}
function checkIntent(r,input,asOf){
  read(r,input,bookingKeys,asOf,"intent");const create=r.action==="create",cancel=r.action==="cancel";
  if(create?(r.reservation_ref!==null||r.expected_revision_ref!==null):(r.reservation_ref===null||r.expected_revision_ref===null))fail("booking_intent_identity_mismatch","intent");
  if(cancel?(r.selected_offer_ref!==null||r.requested_start_at!==null||r.requested_end_at!==null||r.party_size!==null):
    (r.selected_offer_ref===null||r.requested_start_at===null||r.requested_end_at===null||r.party_size===null))fail("booking_intent_selection_mismatch","intent");
  return times(r.requested_start_at,r.requested_end_at,"intent");
}
const matchesAction=(x,r)=>x.action===r.action&&x.reservation_ref===r.reservation_ref&&x.expected_revision_ref===r.expected_revision_ref&&x.selected_offer_ref===r.selected_offer_ref;
function bookingDraft(input){
  const asOf=instant(input.as_of,"as_of"),r=input.intent,current=input.current_reservation,q=input.selected_quote,t=input.terms,route=input.route;
  const want=checkIntent(r,input,asOf),create=r.action==="create",cancel=r.action==="cancel";
  if(current){read(current,input,bookingKeys,asOf,"current_reservation");times(current.start_at,current.end_at,"current_reservation");}
  let qFresh=false,price=null,tFresh=false,routeStatus="not_configured";
  if(q){scope(q,input,bookingKeys,"selected_quote");qFresh=quoteFresh(q,asOf,input.max_evidence_age_minutes,"selected_quote")==="within_supplied_freshness_window";
    times(q.start_at,q.end_at,"selected_quote");price=quoteTotal(q.base_minor_units,q.price,"selected_quote.price");}
  if(t){scope(t,input,bookingKeys,"terms");tFresh=quoteFresh(t,asOf,input.max_evidence_age_minutes,"terms")==="within_supplied_freshness_window";optionalTime(t.effective_at,"terms.effective_at");}
  if(route){
    scope(route,input,bookingKeys,"route");
    const freshness=quoteFresh(route,asOf,input.max_evidence_age_minutes,"route");
    const quoteMatches=cancel?route.selected_quote_source_id===null:q!==null&&route.selected_quote_source_id===q.source_id;
    if(matchesAction(route,r)&&quoteMatches&&freshness==="within_supplied_freshness_window"){
      if(route.route_state==="denied")routeStatus="denied";
      else if(route.route_state==="available_in_supplied_record"&&route.route_kind!=="unknown")routeStatus="existing_route_evidenced";
    }
  }
  let status;
  if(r.state!=="confirmed")status="intent_not_confirmed";
  else if(create&&current!==null)status="existing_reservation_supplied_for_new_booking";
  else if(!create&&(!current||current.reservation_ref!==r.reservation_ref||current.revision_ref!==r.expected_revision_ref||!fresh(current.observed_at,asOf,input.max_evidence_age_minutes)))status="current_reservation_scope_revision_or_freshness_differs";
  else if(cancel&&current.state==="cancelled")status="already_cancelled_in_supplied_record";
  else if(!create&&!cancel&&current.state!=="confirmed")status="current_booking_state_requires_review";
  else if(!cancel&&want.start<asOf)status="requested_booking_time_elapsed";
  else if(!cancel&&(!q||!qFresh||q.offer_ref!==r.selected_offer_ref||q.start_at!==r.requested_start_at||q.end_at!==r.requested_end_at||q.party_size!==r.party_size||q.availability!=="available"))status="exact_current_selected_quote_not_evidenced";
  else if(!t||!tFresh||!matchesAction(t,r)||t.selected_quote_source_id!==(cancel?null:q.source_id))status="current_action_terms_not_evidenced";
  else if(t.disposition!=="allowed_in_supplied_terms")status="action_requires_native_operator_review";
  else if(!cancel&&current&&["pending","unknown"].includes(current.payment_state))status="existing_payment_requires_reconciliation_no_repeat";
  else if(!cancel&&price?.comparable_total_minor_units===null)status="selected_quote_total_unknown";
  else if(!cancel&&q&&(t.currency!==q.currency||t.minor_unit_exponent!==q.minor_unit_exponent))status="quote_and_terms_denomination_differs";
  else if(!create&&current&&(t.currency!==current.currency||t.minor_unit_exponent!==current.minor_unit_exponent))status="current_reservation_and_terms_denomination_differs";
  else status="draft_candidate";
  const draft=status==="draft_candidate"?{...vals(input,bookingKeys),requested_action:r.action,reservation_ref:r.reservation_ref,expected_revision_ref:r.expected_revision_ref,
    selected_offer_ref:r.selected_offer_ref,requested_start_at:r.requested_start_at,requested_end_at:r.requested_end_at,party_size:r.party_size,
    selected_price:price,action_terms:{...denomOf(t),explicit_additional_charge_minor_units:t.explicit_additional_charge_minor_units,
      explicit_refund_minor_units:t.explicit_refund_minor_units,effective_at:t.effective_at,condition_summary:t.condition_summary},
    payment_state:current?.payment_state??"not_started",source_ids:{intent:r.source_id,current:current?.source_id??null,quote:q?.source_id??null,terms:t.source_id,route:route?.source_id??null},
    route_evidence_status:routeStatus,provider_action_status:"not_configured"}:null;
  return {...vals(input,bookingKeys),status,requested_action:r.action,route_evidence_status:routeStatus,current_reservation_state:current?.state??"not_supplied",
    current_payment_state:current?.payment_state??"not_started",selected_price:price,terms_source_id:t?.source_id??null,
    artifact:draft?artifact("booking-request-draft.json","application/json; charset=utf-8",draft):null,reservation_changed:false,
    interpretation:"Exact user-requested native booking draft only. Current terms and provider scope must be verified before an actual action; cancellation review is separate from pending payment. No reservation, cancellation, payment or contact performed."};
}
function receiptReview(input){
  const asOf=instant(input.as_of,"as_of"),r=input.intent,b=input.receipt;checkIntent(r,input,asOf);
  if(b){read(b,input,bookingKeys,asOf,"receipt");times(b.start_at,b.end_at,"receipt");}
  let status;
  if(r.state!=="confirmed")status="intent_not_confirmed";
  else if(!b)status="provider_receipt_not_supplied";
  else if(!fresh(b.observed_at,asOf,input.max_evidence_age_minutes)||Date.parse(b.observed_at)<Date.parse(r.observed_at))status="provider_receipt_stale_or_before_intent";
  else if(b.action!==r.action||b.previous_revision_ref!==r.expected_revision_ref||(r.action!=="create"&&b.reservation_ref!==r.reservation_ref))status="provider_receipt_identity_or_revision_differs";
  else if(["pending","failed","unknown"].includes(b.state))status="supplied_provider_"+b.state;
  else if(b.current_revision_ref===null||b.current_revision_ref===b.previous_revision_ref)status="changed_revision_not_evidenced";
  else if(r.action==="cancel"?b.state!=="cancelled":((r.action==="create"?b.state!=="confirmed":!["confirmed","changed"].includes(b.state))||b.selected_offer_ref!==r.selected_offer_ref||
    b.start_at!==r.requested_start_at||b.end_at!==r.requested_end_at||b.party_size!==r.party_size))status="provider_result_differs_from_request";
  else status="supplied_provider_receipt_matches_request";
  return {...vals(input,bookingKeys),status,requested_action:r.action,reservation_ref:b?.reservation_ref??r.reservation_ref,
    provider_receipt_state:b?.state??"not_supplied",receipt_source_id:b?.source_id??null,current_revision_ref:b?.current_revision_ref??null,
    observed_payment_state:b?.payment_state??"unknown",observed_total:b?{...denomOf(b),quoted_total_minor_units:b.quoted_total_minor_units}:null,
    matches_requested_result:status==="supplied_provider_receipt_matches_request",booking_performed_by_this_operation:false,payment_performed:false,
    interpretation:"A matching supplied receipt is not a new booking or independent provider read. Actual payment, settlement and cancellation refund remain separate."};
}
const handlers={personal_route_transport_compare:routes,personal_lodging_stay_compare:stays,personal_local_service_compare:localServices,
  personal_booking_change_draft:bookingDraft,personal_booking_receipt_review:receiptReview};
export const executePersonalTravel=(name,args)=>executeSupplied(PERSONAL_TRAVEL_DESCRIPTORS,handlers,name,args);
export const registerPersonalTravelPort=(s,deps)=>registerSupplied(PERSONAL_TRAVEL_DESCRIPTORS,executePersonalTravel,s,deps);
