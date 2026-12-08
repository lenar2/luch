import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {executePersonalPA1 as run,registerPersonalPA1Port,PERSONAL_PA1_NAMES,PERSONAL_PA1_REQUIREMENTS,PERSONAL_PA1_SKILL} from "../app/core_personal_assistant_pa1.mjs";
const purchase="personal_purchase_total_compare",cart="personal_cart_change_draft",checkout="personal_checkout_handoff_review",delivery="personal_order_delivery_review",
  route="personal_route_transport_compare",stay="personal_lodging_stay_compare",local="personal_local_service_compare",book="personal_booking_change_draft",receipt="personal_booking_receipt_review";
const t=(d,h="10:00")=>"2026-12-"+d+"T"+h+":00Z",as_of=t("07"),account={account_ref:"account1"},denom={currency:"USD",minor_unit_exponent:2};
const evidence={observed_at:t("07","09:00"),valid_until:t("08")};
const parts=(extra={})=>({fulfillment_minor_units:0,mandatory_fees_minor_units:0,tax_treatment:"included",additional_tax_minor_units:null,
  discount_minor_units:0,reported_total_minor_units:null,reported_total_complete:false,...extra});
const ps={...account,request_ref:"purchase1"},cs={...account,merchant_ref:"merchant1",cart_ref:"cart1"},os={...account,merchant_ref:"merchant1",order_ref:"order1"};
const item={product_ref:"shoe",variant_ref:"size_5_black",quantity:2};
const fulfillment={mode:"delivery",location_ref:"zone1"};
const quotedItem=(unit_price_minor_units,extra={})=>({...item,merchant_variant_ref:"gid://shopify/ProductVariant/123",match_source_id:"match1",unit_price_minor_units,availability:"available",...extra});
const quote=(quote_ref,unit_price_minor_units,extra={})=>({...ps,...denom,...evidence,source_id:quote_ref+"_source",merchant_ref:"merchant_"+quote_ref,quote_ref,fulfillment,
  availability:"available",items:[quotedItem(unit_price_minor_units)],price:parts(),delivery_window:{earliest_at:t("08"),latest_at:t("10")},condition_summary:null,...extra});
const purchaseArgs=(extra={})=>({...ps,as_of,max_quote_age_minutes:120,requested_items:[item],allowed_fulfillment:[fulfillment],quotes:[
  quote("a",1000,{price:parts({fulfillment_minor_units:500,mandatory_fees_minor_units:100,tax_treatment:"added",additional_tax_minor_units:200,discount_minor_units:50,reported_total_minor_units:2750,reported_total_complete:true})}),
  quote("b",900,{price:parts({fulfillment_minor_units:1300})})],...extra});
const line=(line_ref,variant_ref,quantity)=>({line_ref,variant_ref,quantity});
const currentCart=(extra={})=>({...cs,source_id:"cart_snapshot",observed_at:t("07","09:00"),state:"exists",revision_ref:"rev1",lines_complete:true,
  lines:[line("line1","gid://shopify/ProductVariant/123",1),line("line2","other_variant",2)],...extra});
const cartIntent=(extra={})=>({...cs,source_id:"cart_intent",observed_at:as_of,action:"update",expected_revision_ref:"rev1",state:"confirmed",changes:[
  {kind:"set_quantity",line_ref:"line1",variant_ref:"gid://shopify/ProductVariant/123",quantity:3},{kind:"add_variant",line_ref:null,variant_ref:"new_variant",quantity:2}],...extra});
const capability=(extra={})=>({...cs,...evidence,source_id:"cart_capability",revision_ref:"rev1",route_kind:"shopify_storefront",route_state:"available_in_supplied_record",supports_create:true,supports_update:true,...extra});
const cartArgs=(extra={})=>({...cs,as_of,max_evidence_age_minutes:120,snapshot:currentCart(),intent:cartIntent(),capability:capability(),...extra});
const checkoutIntent=(extra={})=>({...cs,source_id:"checkout_intent",observed_at:as_of,expected_revision_ref:"rev1",state:"confirmed",...extra});
const checkoutWitness=(extra={})=>({...cs,...denom,...evidence,source_id:"checkout_source",cart_revision_ref:"rev1",route_kind:"shopify_storefront",route_state:"available_in_supplied_record",
  checkout_origin:"https://merchant.example",checkout_url:"https://merchant.example/checkout?cart=opaque",payment_state:"not_started",reported_total_minor_units:4000,reported_total_complete:true,...extra});
const checkoutArgs=(extra={})=>({...cs,as_of,max_evidence_age_minutes:120,snapshot:currentCart(),intent:checkoutIntent(),checkout:checkoutWitness(),...extra});
const shipment=(shipment_ref,extra={})=>({shipment_ref,carrier_ref:"carrier1",delivery_window:{earliest_at:t("05"),latest_at:t("06")},...extra});
const order=(extra={})=>({...os,source_id:"order_src",observed_at:as_of,state:"shipped",shipments_complete:true,shipments:[shipment("s1"),shipment("s2")],...extra});
const ev=(event_ref,shipment_ref,state,occurred_at,extra={})=>({...os,source_id:"event_"+event_ref,observed_at:as_of,shipment_ref,event_ref,occurred_at,state,
  source_kind:"carrier",location:null,detail:null,...extra});
const deliveryArgs=(extra={})=>({...os,as_of,max_evidence_age_minutes:120,order:order(),events:[ev("e1","s1","in_transit",t("04")),ev("e2","s1","delivered",t("05")),ev("e3","s2","in_transit",t("05"))],...extra});

const rs={...account,trip_ref:"trip1"},ss={...account,stay_ref:"stay1"},ls={...account,local_request_ref:"local1"},bs={...account,provider_ref:"booking_provider",booking_request_ref:"booking_request1"};
const leg=(leg_ref,from_place_ref,to_place_ref,mode,departure_at,arrival_at,extra={})=>({leg_ref,from_place_ref,to_place_ref,mode,service_ref:mode==="walk"?null:"service_"+leg_ref,
  departure_at,arrival_at,distance_m:1000,fare_for_party_minor_units:mode==="walk"?0:1000,availability:"available",step_free:"yes",source_id:"leg_"+leg_ref,...extra});
const routeQuote=(route_ref,extra={})=>({...rs,...denom,...evidence,source_id:"route_"+route_ref,route_ref,traveler_count:2,availability:"available",legs:[
  leg("l1","origin","station","walk",t("08","09:00"),t("08","09:30")),leg("l2","station","destination","train",t("08","09:45"),t("08","10:45"))],
  reported_transfers:0,price:parts(),...extra});
const routeArgs=(extra={})=>({...rs,as_of,max_quote_age_minutes:120,origin_place_ref:"origin",destination_place_ref:"destination",traveler_count:2,
  earliest_departure_at:t("08","08:00"),latest_arrival_at:t("08","12:00"),allowed_modes:["walk","train"],max_transfers:0,step_free_required:true,quotes:[routeQuote("r1")],...extra});
const stayQuote=(offer_ref,extra={})=>({...ss,...denom,...evidence,source_id:"stay_"+offer_ref,lodging_ref:"hotel1",offer_ref,label:"Hotel",destination_ref:"city1",check_in:"2026-12-10",check_out:"2026-12-12",rooms:2,guests:3,
  availability:"available",base_basis:"nightly_rates",stay_base_minor_units:22000,nightly_rates:[{date:"2026-12-10",per_room_minor_units:5000},{date:"2026-12-11",per_room_minor_units:6000}],
  price:parts({mandatory_fees_minor_units:1000,discount_minor_units:500,reported_total_minor_units:22500,reported_total_complete:true}),distance_target_ref:"center",distance_m:500,
  amenities:["breakfast"],cancellation_state:"free_cancellation_in_supplied_terms",free_cancellation_until:t("09"),condition_summary:"Supplied conditions",...extra});
const stayArgs=(extra={})=>({...ss,as_of,max_quote_age_minutes:120,destination_ref:"city1",check_in:"2026-12-10",check_out:"2026-12-12",rooms:2,guests:3,distance_target_ref:"center",quotes:[stayQuote("s1")],...extra});
const service=(service_ref,extra={})=>({...ls,...denom,...evidence,source_id:"local_"+service_ref,service_ref,label:"Local service",category_ref:"restaurant",area_ref:"city1",availability:"available",operating_state:"open",
  slot_start_at:t("07","11:00"),slot_end_at:t("07","13:00"),party_capacity:4,base_minor_units:2000,price:parts(),distance_target_ref:"center",distance_m:300,
  rating_thousandths:4500,rating_count:123,condition_summary:null,...extra});
const localArgs=(extra={})=>({...ls,as_of,max_quote_age_minutes:120,category_ref:"restaurant",area_ref:"city1",distance_target_ref:"center",requested_start_at:t("07","12:00"),party_size:2,must_be_open_now:true,quotes:[service("l1")],...extra});
const bookIntent=(extra={})=>({...bs,source_id:"booking_intent",observed_at:as_of,action:"change",state:"confirmed",reservation_ref:"reservation1",expected_revision_ref:"rev1",selected_offer_ref:"offer2",
  requested_start_at:t("10"),requested_end_at:t("12"),party_size:2,...extra});
const booking=(extra={})=>({...bs,...denom,source_id:"booking_snapshot",observed_at:t("07","09:00"),reservation_ref:"reservation1",revision_ref:"rev1",state:"confirmed",selected_offer_ref:"offer1",
  start_at:t("09"),end_at:t("11"),party_size:2,quoted_total_minor_units:8000,payment_state:"posted",...extra});
const target=(extra={})=>({...bs,...denom,...evidence,source_id:"quote_source",offer_ref:"offer2",start_at:t("10"),end_at:t("12"),party_size:2,availability:"available",base_minor_units:8500,price:parts(),...extra});
const terms=(extra={})=>({...bs,...denom,...evidence,source_id:"terms_source",action:"change",reservation_ref:"reservation1",expected_revision_ref:"rev1",selected_offer_ref:"offer2",selected_quote_source_id:"quote_source",
  disposition:"allowed_in_supplied_terms",explicit_additional_charge_minor_units:500,explicit_refund_minor_units:0,effective_at:t("07","10:05"),condition_summary:"Supplied change policy",...extra});
const bookingRoute=(extra={})=>({...bs,...evidence,source_id:"route_source",action:"change",reservation_ref:"reservation1",expected_revision_ref:"rev1",selected_offer_ref:"offer2",selected_quote_source_id:"quote_source",
  route_kind:"official_provider",route_state:"available_in_supplied_record",...extra});
const bookingArgs=(extra={})=>({...bs,as_of,max_evidence_age_minutes:120,intent:bookIntent(),current_reservation:booking(),selected_quote:target(),terms:terms(),route:bookingRoute(),...extra});
const receiptValue=(extra={})=>({...bs,...denom,source_id:"receipt_source",observed_at:as_of,action:"change",reservation_ref:"reservation1",previous_revision_ref:"rev1",current_revision_ref:"rev2",state:"changed",selected_offer_ref:"offer2",
  start_at:t("10"),end_at:t("12"),party_size:2,quoted_total_minor_units:8500,payment_state:"pending",...extra});
const receiptArgs=(extra={})=>({...bs,as_of,max_evidence_age_minutes:120,intent:bookIntent(),receipt:receiptValue(),...extra});
function artifactCheck(a){assert.equal(a.bytes,Buffer.byteLength(a.text));assert.equal(a.sha256,createHash("sha256").update(a.text).digest("hex"));return JSON.parse(a.text);}

test("F208 same product variant, quantity and fulfillment: all-in ranking differs from sticker price",()=>{
  const r=run(purchase,purchaseArgs()).result;assert.equal(r.rows[0].price.computed_total_minor_units,2750);assert.equal(r.rows[1].price.computed_total_minor_units,3100);
  assert.equal(r.price_rankings[0].ranked_options[0].quote_ref,"a");assert.equal(r.price_rankings[0].ranked_options[1].difference_from_lowest_minor_units,350);assert.equal(r.provider_search_performed,false);
});
test("F208 unknown fees, complete provider total, impossible total, wrong variant, expired and other currency",()=>{
  const r=run(purchase,purchaseArgs({quotes:[quote("unknown",1000,{price:parts({fulfillment_minor_units:null})}),quote("all_in",1000,{price:parts({fulfillment_minor_units:null,reported_total_minor_units:2500,reported_total_complete:true})}),
    quote("impossible",1000,{price:parts({fulfillment_minor_units:null,reported_total_minor_units:1000,reported_total_complete:true})}),quote("wrong",1000,{items:[quotedItem(1000,{variant_ref:"different"})]}),
    quote("expired",1000,{valid_until:t("06")}),quote("euro",1000,{currency:"EUR"})]})).result;
  assert.deepEqual(r.rows.map(x=>x.status),["all_in_total_unknown","comparable_supplied_quote","complete_reported_total_below_known_minimum","product_variant_or_quantity_differs","expired","comparable_supplied_quote"]);
  assert.equal(r.price_rankings.length,2);assert.equal(r.rows[1].price.comparable_total_minor_units,2500);
  assert.equal(run(purchase,purchaseArgs({quotes:[quote("x",1000,{account_ref:"another"})]})).error,"scope_mismatch");
});
test("F209 exact cart delta preserves other lines, accepts native variant IDs and creates editable bytes",()=>{
  const r=run(cart,cartArgs()).result;assert.equal(r.status,"draft_candidate");assert.equal(r.route_evidence_status,"existing_route_evidenced");assert.equal(r.cart_changed,false);
  const a=artifactCheck(r.artifact);assert.deepEqual(a.preserve_existing_line_refs,["line2"]);assert.equal(a.proposed_lines[0].quantity,3);assert.equal(a.proposed_lines[2].line_ref,null);
  assert.equal(a.provider_action_status,"not_configured");assert.equal(run(cart,cartArgs({capability:null})).result.route_evidence_status,"not_configured");
});
test("F209 exact absences, revisions and line identity; no guessed cart mutation",()=>{
  const c=run(cart,cartArgs({snapshot:currentCart({state:"not_present",revision_ref:null,lines:[],lines_complete:false}),intent:cartIntent({action:"create",expected_revision_ref:null,changes:[{kind:"add_variant",line_ref:null,variant_ref:"new_variant",quantity:1}]}),capability:capability({revision_ref:null})})).result;
  assert.equal(c.status,"draft_candidate");assert.equal(c.proposed_lines.length,1);
  assert.equal(run(cart,cartArgs({snapshot:currentCart({revision_ref:"rev2"})})).result.status,"cart_state_or_revision_differs");
  assert.equal(run(cart,cartArgs({intent:cartIntent({changes:[{kind:"remove_line",line_ref:"line1",variant_ref:"wrong",quantity:null}]})})).result.status,"cart_change_conflicts");
  assert.equal(run(cart,cartArgs({snapshot:currentCart({lines_complete:false})})).result.status,"cart_lines_incomplete");
});
test("F209 cart route evidence belongs to the actual revision and current snapshot", () => {
  const review = options => run(cart, cartArgs(options)).result;
  assert.equal(review({ capability: capability({ route_state: "denied" }) }).route_evidence_status, "denied");
  assert.equal(review({ capability: capability({ route_state: "denied", revision_ref: "old" }) }).route_evidence_status, "not_configured");
  assert.equal(review({ snapshot: currentCart({ observed_at: t("07", "09:30") }) }).route_evidence_status, "not_configured");
  assert.equal(review({ snapshot: currentCart({ revision_ref: "rev2" }) }).route_evidence_status, "not_configured");
  const matching = review({ snapshot: currentCart({ observed_at: t("07", "09:30") }),
    capability: capability({ observed_at: t("07", "09:30") }) });
  assert.equal(matching.route_evidence_status, "existing_route_evidenced");
  assert.equal(matching.cart_changed, false);
});
test("F210 supplied native checkout for exact cart, user-only checkout and no payment",()=>{
  const r=run(checkout,checkoutArgs()).result;assert.equal(r.status,"supplied_native_checkout_handoff_candidate");assert.equal(r.checkout_url,"https://merchant.example/checkout?cart=opaque");
  assert.equal(r.user_pays_merchant,true);assert.equal(r.checkout_opened,false);assert.equal(r.payment_performed,false);
  const noTotal=run(checkout,checkoutArgs({checkout:checkoutWitness({reported_total_minor_units:null,reported_total_complete:false})})).result;
  assert.equal(noTotal.status,"supplied_native_checkout_handoff_candidate");assert.equal(noTotal.quoted_total.all_in_total_evidenced,false);
});
test("F210 no repeated unpaid/unknown result, mismatched origin, denied route or expired witness",()=>{
  for(const state of ["pending","posted","unknown"]){const r=run(checkout,checkoutArgs({checkout:checkoutWitness({payment_state:state})})).result;assert.equal(r.status,"existing_payment_state_requires_review_no_repeat");assert.equal(r.checkout_url,null);}
  assert.equal(run(checkout,checkoutArgs({checkout:checkoutWitness({checkout_url:"https://other.example/checkout"})})).error,"checkout_origin_mismatch");
  assert.equal(run(checkout,checkoutArgs({checkout:checkoutWitness({route_state:"denied"})})).result.status,"checkout_route_denied");
  assert.equal(run(checkout,checkoutArgs({checkout:checkoutWitness({cart_revision_ref:"old"})})).result.status,"checkout_witness_scope_or_freshness_differs");
  assert.equal(run(checkout,checkoutArgs({checkout:checkoutWitness({valid_until:t("06")})})).result.status,"checkout_link_expired");
});
test("F211 multi-parcel current tracking and distinct elapsed estimate",()=>{
  const d=deliveryArgs(),r=run(delivery,{...d,events:[...d.events,{...d.events[0],source_id:"same_event"}]}).result;
  assert.equal(r.shipments[0].timeline.length,2);assert.equal(r.shipments[0].current_state,"delivered");assert.equal(r.shipments[1].current_state,"in_transit");
  assert.equal(r.overall_status,"eta_elapsed_requires_fresh_tracking");assert.equal(r.shipments[1].eta_elapsed_without_current_delivered_evidence,true);
  assert.equal(r.provider_read_performed,false);
});
test("F211 conflicts, missing or stale tracking cannot invent a delivered state",()=>{
  const one=ev("e1","s1","delivered",t("05")),r=run(delivery,deliveryArgs({order:order({state:"delivered"}),events:[one,{...one,state:"in_transit"}]})).result;
  assert.equal(r.shipments[0].status,"conflicting_tracking_evidence");assert.equal(r.overall_status,"merchant_reports_delivered_tracking_not_reconciled");
  assert.equal(run(delivery,deliveryArgs({events:[ev("e1","s1","delivered",t("05"),{observed_at:t("06")})]})).result.shipments[0].current_state,"unknown");
  const c=run(delivery,deliveryArgs({order:order({state:"cancelled",shipments:[shipment("s1")]}),events:[one]})).result;
  assert.equal(c.overall_status,"merchant_and_tracking_state_conflict");
});
test("F211 all-delivered requires a fresh complete parcel inventory and no unresolved outside parcel evidence",()=>{
  const delivered=ev("e1","s1","delivered",t("05"));
  const base=deliveryArgs({order:order({shipments:[shipment("s1")]}),events:[delivered]});
  const ok=run(delivery,base).result;
  assert.equal(ok.overall_status,"all_supplied_shipments_observed_delivered");
  const x=ev("outside","s2","in_transit",t("05"));
  const outside=run(delivery,{...base,events:[delivered,x,{...x,shipment_ref:"s3",source_id:"other"}]}).result;
  assert.equal(outside.shipments[0].current_state,"delivered");
  assert.equal(outside.conflicting_event_refs.length,1);
  assert.notEqual(outside.overall_status,"all_supplied_shipments_observed_delivered");
  const unmapped=run(delivery,{...base,events:[delivered,x]}).result;
  assert.equal(unmapped.events_for_unmapped_shipments.length,1);
  assert.notEqual(unmapped.overall_status,"all_supplied_shipments_observed_delivered");
});
test("F211 fresh delivered parcel observation cannot make an old order inventory complete now",()=>{
  const r=run(delivery,deliveryArgs({order:order({observed_at:t("04"),shipments:[shipment("s1")]}),events:[ev("e1","s1","delivered",t("05"))]})).result;
  assert.equal(r.shipments[0].current_state,"delivered");
  assert.equal(r.order_inventory_freshness,"stale");
  assert.notEqual(r.overall_status,"all_supplied_shipments_observed_delivered");
});
test("F211 a later pre-delivery scan contradicting delivery needs reconciliation; explicit return remains distinct",()=>{
  const first=ev("e1","s1","delivered",t("05"));
  const base=deliveryArgs({order:order({shipments:[shipment("s1")]}),events:[]});
  for(const state of ["label_created","in_transit","out_for_delivery","unknown"]){
    const r=run(delivery,{...base,events:[first,ev("e2","s1",state,t("06"))]}).result.shipments[0];
    assert.equal(r.current_state,"unknown");
    assert.equal(r.status,"conflicting_tracking_evidence");
    assert.equal(r.transition_conflict.reason,"post_delivery_state_requires_reconciliation");
    assert.equal(r.transition_conflict.delivered_event_ref,"e1");
  }
  const returned=run(delivery,{...base,events:[first,ev("e2","s1","returned",t("06"))]}).result.shipments[0];
  assert.equal(returned.current_state,"returned");assert.equal(returned.transition_conflict,null);
});
test("F211 cancellation of the same delivered parcel needs carrier reconciliation", () => {
  const result = run(delivery, deliveryArgs({
    order: order({ shipments: [shipment("s1")] }),
    events: [ev("e1", "s1", "delivered", t("05")), ev("e2", "s1", "cancelled", t("06"))]
  })).result;
  assert.equal(result.shipments[0].status, "conflicting_tracking_evidence");
  assert.equal(result.shipments[0].transition_conflict.delivered_event_ref, "e1");
  assert.equal(result.shipments[0].current_state, "unknown");
  assert.equal(result.notification_sent, false);
});
test("F238 exact route legs, party fares and waiting time",()=>{
  const r=run(route,routeArgs()).result,option=r.rows[0];assert.equal(option.status,"comparable_supplied_route");assert.equal(option.duration_seconds,6300);assert.equal(option.connection_wait_seconds,900);
  assert.equal(option.price.computed_total_minor_units,1000);assert.equal(r.time_ranking[0].route_ref,"r1");assert.equal(r.price_rankings[0].ranked_options[0].total_minor_units,1000);
});
test("F238 disconnected or unavailable accessible route separated; unknown price still time comparison",()=>{
  const a=routeQuote("a"),wrong={...a,route_ref:"wrong",source_id:"wrong",legs:[a.legs[0],{...a.legs[1],from_place_ref:"other"}]},unknown={...a,route_ref:"unknown",source_id:"unknown",legs:[a.legs[0],{...a.legs[1],fare_for_party_minor_units:null}]},
    inaccessible={...a,route_ref:"access",source_id:"access",legs:[a.legs[0],{...a.legs[1],step_free:"unknown"}]};
  const r=run(route,routeArgs({quotes:[wrong,unknown,inaccessible]})).result;assert.deepEqual(r.rows.map(x=>x.status),["route_scope_or_continuity_differs","comparable_supplied_route","required_accessibility_not_confirmed"]);
  assert.deepEqual(r.time_ranking.map(x=>x.route_ref),["unknown"]);assert.equal(r.price_rankings.length,0);
});
test("F238 walking between two rides counts as a transfer even on the same service", () => {
  const first = leg("l1", "origin", "east", "train", t("08", "09:00"), t("08", "09:30"), { service_ref: "line1" });
  const walk = leg("l2", "east", "west", "walk", t("08", "09:30"), t("08", "09:45"));
  const last = leg("l3", "west", "destination", "train", t("08", "09:50"), t("08", "10:30"), { service_ref: "line1" });
  const transfer = routeQuote("transfer", { legs: [first, walk, last], reported_transfers: null });
  const through = routeQuote("through", { legs: [first, { ...last, from_place_ref: "east", departure_at: first.arrival_at }] });
  const review = run(route, routeArgs({ quotes: [transfer, through] })).result;
  assert.equal(review.rows[0].computed_transfers, 1);
  assert.equal(review.rows[0].status, "transfer_constraint_not_confirmed");
  assert.deepEqual(review.time_ranking.map(row => row.route_ref), ["through"]);
  const allowed = run(route, routeArgs({ quotes: [transfer], max_transfers: 1 })).result;
  assert.equal(allowed.rows[0].status, "comparable_supplied_route");
});
test("F238 missing service IDs only hide transfers that depend on the IDs", () => {
  const first = leg("l1", "origin", "station", "train", t("08", "09:00"), t("08", "09:30"), {service_ref: null});
  const second = leg("l2", "station", "destination", "train", t("08", "09:30"), t("08", "10:00"), {service_ref: null});
  const walk = {...second, mode: "walk", fare_for_party_minor_units: 0};
  const direct = routeQuote("direct", {legs: [first, walk], reported_transfers: null});
  const differentModes = routeQuote("different_modes", {legs: [first, {...second, mode: "bus"}], reported_transfers: null});
  const unknown = routeQuote("unknown", {legs: [first, second], reported_transfers: null});
  const conflict = routeQuote("conflict", {legs: direct.legs, reported_transfers: 1});
  const bus = leg("l3", "junction", "destination", "bus", t("08", "10:00"), t("08", "11:00"), {service_ref: null});
  const partial = routeQuote("partial", {legs: [first, {...second, to_place_ref: "junction"}, bus], reported_transfers: 0});
  const result = run(route, routeArgs({quotes: [direct, differentModes, unknown, conflict, partial], allowed_modes: ["walk", "train", "bus"]})).result;
  assert.deepEqual(result.rows.map(row => row.computed_transfers), [0, 1, null, 0, null]);
  assert.deepEqual(result.time_ranking.map(row => row.route_ref), ["direct"]);
  assert.equal(result.rows[3].transfer_evidence_conflict, true);
  assert.equal(result.rows[4].transfer_evidence_conflict, true);
  assert.equal(result.rows[4].transfer_count, null);
});
test("F238 accommodation exact nights, rooms, full price and distance",()=>{
  const r=run(stay,stayArgs()).result;assert.equal(r.nights,2);assert.equal(r.rows[0].nightly_room_total_minor_units,22000);
  assert.equal(r.rows[0].price.computed_total_minor_units,22500);assert.equal(r.price_rankings[0].ranked_options[0].offer_ref,"s1");assert.equal(r.distance_ranking[0].distance_m,500);
});
test("F238 lodging mismatched dates, nightly uncertainty, currency and cancellation deadline",()=>{
  const r=run(stay,stayArgs({quotes:[stayQuote("a",{guests:2}),stayQuote("b",{nightly_rates:[{date:"2026-12-10",per_room_minor_units:5000}],stay_base_minor_units:null,price:parts({mandatory_fees_minor_units:null})}),stayQuote("c",{free_cancellation_until:t("06"),distance_target_ref:"other",currency:"EUR"})]})).result;
  assert.equal(r.rows[0].status,"stay_scope_dates_or_party_differs");assert.equal(r.rows[1].price.comparable_total_minor_units,null);assert.equal(r.rows[2].cancellation_state,"supplied_free_cancellation_deadline_elapsed");assert.equal(r.rows[2].distance_m,null);
  assert.equal(r.price_rankings[0].currency,"EUR");assert.equal(run(stay,stayArgs({check_in:"2026-02-31"})).ok,false);
});
test("F238 local service opening, time, capacity, distance and current source",()=>{
  const r=run(local,localArgs({quotes:[service("a"),service("b",{operating_state:"closed"}),service("c",{party_capacity:1}),service("d",{slot_start_at:t("07","12:30")})]})).result;
  assert.deepEqual(r.rows.map(x=>x.status),["comparable_supplied_service","open_now_not_confirmed","party_capacity_not_confirmed","requested_slot_not_evidenced"]);
  assert.equal(r.distance_ranking[0].option_ref,"a");assert.equal(r.rows[0].rating_count,123);assert.equal(r.provider_search_performed,false);
});
test("F238 elapsed service slots never rank as current when no exact start is requested",()=>{
  const r=run(local,localArgs({requested_start_at:null,quotes:[
    service("elapsed",{slot_start_at:t("07","08:00"),slot_end_at:t("07","09:30"),base_minor_units:1,distance_m:1}),
    service("boundary",{slot_start_at:t("07","09:00"),slot_end_at:as_of,base_minor_units:2,distance_m:2}),
    service("open-ended",{slot_start_at:null,slot_end_at:null}),service("future")]})).result;
  assert.deepEqual(r.rows.map(x=>x.status),["supplied_slot_elapsed","supplied_slot_elapsed","comparable_supplied_service","comparable_supplied_service"]);
  assert.deepEqual(r.price_rankings[0].ranked_options.map(x=>x.option_ref),["future","open-ended"]);
  assert.deepEqual(r.distance_ranking.map(x=>x.option_ref),["future","open-ended"]);
  assert.equal(r.provider_search_performed,false);
  const live=run(local,localArgs({requested_start_at:null,quotes:[service("active",{slot_start_at:t("07","09:30"),slot_end_at:t("07","10:30")})]})).result;
  assert.equal(live.rows[0].status,"comparable_supplied_service");
});
test("F239 exact booking change draft, provider terms bound to the selected quote, no actual action",()=>{
  const r=run(book,bookingArgs()).result;assert.equal(r.status,"draft_candidate");assert.equal(r.route_evidence_status,"existing_route_evidenced");assert.equal(r.reservation_changed,false);
  const a=artifactCheck(r.artifact);assert.equal(a.expected_revision_ref,"rev1");assert.equal(a.action_terms.explicit_additional_charge_minor_units,500);assert.equal(a.selected_price.comparable_total_minor_units,8500);
  assert.equal(run(book,bookingArgs({terms:terms({selected_quote_source_id:"different"})})).result.status,"current_action_terms_not_evidenced");
  assert.equal(run(book,bookingArgs({current_reservation:booking({payment_state:"pending"})})).result.status,"existing_payment_requires_reconciliation_no_repeat");
});
test("F239 create + cancellation draft still available with pending money, no provider mutation",()=>{
  const x={action:"create",reservation_ref:null,expected_revision_ref:null};
  const create=run(book,bookingArgs({intent:bookIntent(x),current_reservation:null,terms:terms(x),route:bookingRoute(x)})).result;
  assert.equal(create.status,"draft_candidate");assert.equal(artifactCheck(create.artifact).requested_action,"create");
  const c={action:"cancel",selected_offer_ref:null,selected_quote_source_id:null};
  const cancel=run(book,bookingArgs({intent:bookIntent({action:"cancel",selected_offer_ref:null,requested_start_at:null,requested_end_at:null,party_size:null}),current_reservation:booking({payment_state:"pending"}),selected_quote:null,
    terms:terms(c),route:bookingRoute(c)})).result;
  assert.equal(cancel.status,"draft_candidate");assert.equal(artifactCheck(cancel.artifact).payment_state,"pending");assert.equal(cancel.reservation_changed,false);
});
test("F239 route denials must match the current action and quote", () => {
  const exact = bookingRoute({ route_state: "denied" });
  const review = (routeEvidence, selected_quote = target()) =>
    run(book, bookingArgs({ route: routeEvidence, selected_quote })).result;
  assert.equal(review(exact).route_evidence_status, "denied");
  for (const unrelated of [{ expected_revision_ref: "old" }, { selected_quote_source_id: "other" },
    { valid_until: t("07", "09:30") }]) {
    assert.equal(review({ ...exact, ...unrelated }).route_evidence_status, "not_configured");
  }
  const missingQuote = review(bookingRoute({ selected_quote_source_id: null }), null);
  assert.equal(missingQuote.route_evidence_status, "not_configured");
  assert.equal(missingQuote.reservation_changed, false);
});
test("F239 supplied provider receipt matches exact revision and target, payment independent",()=>{
  const r=run(receipt,receiptArgs()).result;assert.equal(r.status,"supplied_provider_receipt_matches_request");assert.equal(r.matches_requested_result,true);assert.equal(r.observed_payment_state,"pending");assert.equal(r.booking_performed_by_this_operation,false);
  assert.equal(run(receipt,receiptArgs({receipt:receiptValue({current_revision_ref:"rev1"})})).result.status,"changed_revision_not_evidenced");
  assert.equal(run(receipt,receiptArgs({receipt:receiptValue({party_size:3})})).result.status,"provider_result_differs_from_request");
  assert.equal(run(receipt,receiptArgs({receipt:receiptValue({account_ref:"another"})})).error,"scope_mismatch");
});
test("one existing skill, nine exact source handlers on both isolated registrar fixtures",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});
  const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  assert.equal(PERSONAL_PA1_NAMES.length,9);assert.equal(new Set(PERSONAL_PA1_NAMES).size,9);assert.equal(Object.keys(PERSONAL_PA1_REQUIREMENTS).length,9);
  assert.deepEqual(PERSONAL_PA1_SKILL.requirements,["F208","F209","F210","F211","F238","F239"]);
  for(const port of [9253,9254]){
    const m=new Map();registerPersonalPA1Port({registerTool:(name,metadata,handler)=>{assert.equal(m.has(name),false);m.set(name,{metadata,handler});}},{z,jsonText:x=>x,appToolMeta:{fixture_port:port}});
    assert.deepEqual([...m.keys()],PERSONAL_PA1_NAMES);
    for(const [name,args] of [[purchase,purchaseArgs()],[cart,cartArgs()],[checkout,checkoutArgs()],[delivery,deliveryArgs()],[route,routeArgs()],[stay,stayArgs()],[local,localArgs()],[book,bookingArgs()],[receipt,receiptArgs()]]){
      assert.equal(m.get(name).metadata.annotations.readOnlyHint,true);const r=await m.get(name).handler(args);assert.equal(r.ok,true);assert.equal(r.provider_status,"not_configured");assert.equal(r.provider_action,"none");
    }
  }
});
