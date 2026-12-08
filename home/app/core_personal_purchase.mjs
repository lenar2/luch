// F208–F211: supplied purchase comparisons, cart delta, native checkout link
// and delivery evidence, using the existing authorized merchant/search routes.
// No cart/order mutation, browser request, payment, notification or new provider.
import {str,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,fail,instant,observed,
  scope,unique,canonicalText,artifact,suppliedHttps,executeSupplied,registerSupplied,cmp} from "./core_getcourse_supplied_data.mjs";
import {amount,opaque,denom,denomOf,quoteEvidence,availability,maxAge,priceParts,quoteFresh,
  quoteTotal,rankPrices,sumAmounts,multiplyAmount,sameSet,optionalTime} from "./core_personal_quote.mjs";

const seen={source_id:id,observed_at:stamp};
const purchaseScope={account_ref:id,request_ref:id},purchaseKeys=Object.keys(purchaseScope);
const requestedItem=shape({product_ref:opaque,variant_ref:opaque,quantity:integer(1,1000)});
const quotedItem=shape({product_ref:opaque,variant_ref:opaque,merchant_variant_ref:opaque,match_source_id:id,quantity:integer(1,1000),
  unit_price_minor_units:nullable(amount),availability});
const fulfillment=shape({mode:en("delivery","pickup"),location_ref:opaque});
const eta=shape({earliest_at:nullable(stamp),latest_at:nullable(stamp)});
const purchaseQuote=shape({...purchaseScope,...denom,...quoteEvidence,merchant_ref:opaque,quote_ref:opaque,fulfillment,
  availability,items:list(quotedItem,100,1),price:priceParts,delivery_window:eta,condition_summary:nullable(str(400))});
const purchaseSchema=shape({...purchaseScope,as_of:stamp,max_quote_age_minutes:maxAge,requested_items:list(requestedItem,100,1),
  allowed_fulfillment:list(fulfillment,20,1),quotes:list(purchaseQuote,150)});

// cart_ref and account_ref are non-secret opaque references mapped by the
// existing provider owner; do not pass a credential-bearing provider cart key.
const cartScope={account_ref:id,merchant_ref:opaque,cart_ref:id},cartKeys=Object.keys(cartScope);
const cartLine=shape({line_ref:opaque,variant_ref:opaque,quantity:integer(1,1000)});
const cartSnapshot=shape({...cartScope,...seen,state:en("exists","not_present","unknown"),revision_ref:nullable(opaque),
  lines_complete:bool,lines:list(cartLine,200)});
const change=shape({kind:en("add_variant","set_quantity","remove_line"),line_ref:nullable(opaque),variant_ref:opaque,quantity:nullable(integer(1,1000))});
const cartIntent=shape({...cartScope,...seen,action:en("create","update"),expected_revision_ref:nullable(opaque),
  state:en("confirmed","withdrawn","unknown"),changes:list(change,100,1)});
const merchantRoute=en("shopify_storefront","ucp","existing_authorized_merchant","unknown");
const routeState=en("available_in_supplied_record","not_configured","denied","unknown");
const cartCapability=shape({...cartScope,...quoteEvidence,revision_ref:nullable(opaque),route_kind:merchantRoute,route_state:routeState,
  supports_create:bool,supports_update:bool});
const cartSchema=shape({...cartScope,as_of:stamp,max_evidence_age_minutes:maxAge,snapshot:nullable(cartSnapshot),intent:cartIntent,capability:nullable(cartCapability)});
const checkoutIntent=shape({...cartScope,...seen,expected_revision_ref:opaque,state:en("confirmed","withdrawn","unknown")});
const checkoutWitness=shape({...cartScope,...denom,...quoteEvidence,cart_revision_ref:opaque,route_kind:merchantRoute,route_state:routeState,
  checkout_origin:nullable(str(300)),checkout_url:nullable(str(4096)),payment_state:en("not_started","pending","posted","unknown"),
  reported_total_minor_units:nullable(amount),reported_total_complete:bool});
const checkoutSchema=shape({...cartScope,as_of:stamp,max_evidence_age_minutes:maxAge,snapshot:nullable(cartSnapshot),intent:checkoutIntent,
  checkout:nullable(checkoutWitness)});

const orderScope={account_ref:id,merchant_ref:opaque,order_ref:id},orderKeys=Object.keys(orderScope);
const orderState=en("ordered","processing","shipped","delivered","cancelled","unknown");
const shipmentState=en("label_created","in_transit","out_for_delivery","delivered","exception","returned","cancelled","unknown");
const shipment=shape({shipment_ref:opaque,carrier_ref:nullable(opaque),delivery_window:eta});
const orderSnapshot=shape({...orderScope,...seen,state:orderState,shipments_complete:bool,shipments:list(shipment,100)});
const trackingEvent=shape({...orderScope,...seen,shipment_ref:opaque,event_ref:opaque,occurred_at:stamp,state:shipmentState,
  source_kind:en("carrier","merchant","connected_mail","provided"),location:nullable(str(250)),detail:nullable(str(400))});
const trackingSchema=shape({...orderScope,as_of:stamp,max_evidence_age_minutes:maxAge,order:orderSnapshot,events:list(trackingEvent,600)});

export const PERSONAL_PURCHASE_DESCRIPTORS=[
  {name:"personal_purchase_total_compare",title:"Compare complete purchase prices",description:"Compare supplied exact product variant, quantity and fulfillment quotes, compute shipping, tax and mandatory fees in minor units; preserve missing and stale evidence and currency groups. No search or purchase.",inputSchema:purchaseSchema,annotations:READ_ONLY},
  {name:"personal_cart_change_draft",title:"Prepare an exact cart change",description:"Reconcile supplied cart revision and explicit line/variant changes; preserve unrelated lines and existing authorized merchant route evidence. No cart creation or mutation.",inputSchema:cartSchema,annotations:READ_ONLY},
  {name:"personal_checkout_handoff_review",title:"Review the seller's native checkout handoff",description:"Check a supplied official seller checkout link, exact account/cart revision, route, time and payment state. Return a candidate for user-only merchant checkout; never navigate or pay.",inputSchema:checkoutSchema,annotations:READ_ONLY},
  {name:"personal_order_delivery_review",title:"Review order and parcel tracking evidence",description:"Reconcile supplied merchant order and authorized carrier/email tracking receipts, latest exact parcel events, ETA exceptions and conflicts; no provider request or contact.",inputSchema:trackingSchema,annotations:READ_ONLY}
];
export const PERSONAL_PURCHASE_NAMES=PERSONAL_PURCHASE_DESCRIPTORS.map(d=>d.name);
export const PERSONAL_PURCHASE_REQUIREMENTS={personal_purchase_total_compare:["F208"],personal_cart_change_draft:["F209"],
  personal_checkout_handoff_review:["F210"],personal_order_delivery_review:["F211"]};
export const PERSONAL_PURCHASE_INTENT_HINTS=["сравни итоговую цену","стоимость с доставкой","корзина","корзину",
  "перейти к оплате","отследи заказ","отследить заказ","статус доставки","доставка заказа",
  "total purchase cost","cart","merchant checkout","order tracking","track my order"];

const vals=(x,keys)=>Object.fromEntries(keys.map(k=>[k,x[k]]));
const keyItem=x=>canonicalText([x.product_ref,x.variant_ref]);
const keyItemQty=x=>canonicalText([x.product_ref,x.variant_ref,x.quantity]);
const keyFulfill=x=>canonicalText([x.mode,x.location_ref]);
const keyQuote=x=>canonicalText([x.merchant_ref,x.quote_ref]);
function read(x,input,keys,asOf,field){scope(x,input,keys,field);return observed(x.observed_at,asOf,field+".observed_at");}
function timeWindow(x,field){const a=optionalTime(x.earliest_at,field+".earliest_at"),b=optionalTime(x.latest_at,field+".latest_at");
  if(a!==null&&b!==null&&b<a)fail("invalid_delivery_window",field);return {start:a,end:b};}
function comparePurchases(input){
  const asOf=instant(input.as_of,"as_of");unique(input.requested_items,keyItem,"requested_items");unique(input.allowed_fulfillment,keyFulfill,"allowed_fulfillment");
  unique(input.quotes,keyQuote,"quotes");const wanted=input.requested_items.map(keyItemQty),fulfill=new Set(input.allowed_fulfillment.map(keyFulfill));
  const rows=[];
  for(const q of input.quotes){
    scope(q,input,purchaseKeys,"quotes");const freshness=quoteFresh(q,asOf,input.max_quote_age_minutes,"quotes");
    unique(q.items,keyItem,"quotes.items");unique(q.items,x=>x.merchant_variant_ref,"quotes.items.merchant_variant_ref");
    timeWindow(q.delivery_window,"quotes.delivery_window");
    const sameItems=sameSet(q.items.map(keyItemQty),wanted),sameFulfillment=fulfill.has(keyFulfill(q.fulfillment));
    const subtotal=sumAmounts(q.items,x=>multiplyAmount(x.unit_price_minor_units,x.quantity,"quotes.line_total"),"quotes.subtotal");
    const price=quoteTotal(subtotal,q.price,"quotes.price");
    let status;
    if(!sameItems)status="product_variant_or_quantity_differs";
    else if(!sameFulfillment)status="fulfillment_not_requested";
    else if(freshness!=="within_supplied_freshness_window")status=freshness;
    else if(q.availability!=="available"||q.items.some(x=>x.availability!=="available"))status="availability_not_confirmed";
    else if(price.comparable_total_minor_units===null)status=price.status;
    else status="comparable_supplied_quote";
    rows.push({merchant_ref:q.merchant_ref,quote_ref:q.quote_ref,source_id:q.source_id,observed_at:q.observed_at,valid_until:q.valid_until,...denomOf(q),
      fulfillment:q.fulfillment,delivery_window:q.delivery_window,condition_summary:q.condition_summary,freshness,status,eligible_for_comparison:status==="comparable_supplied_quote",
      items:q.items,price});
  }
  return {...vals(input,purchaseKeys),quote_count:rows.length,rows,price_rankings:rankPrices(rows,keyQuote,undefined,q=>({merchant_ref:q.merchant_ref,quote_ref:q.quote_ref})),provider_search_performed:false,
    next_route:rows.length?"Use the existing authorized source to refresh the selected quote before checkout.":"Collect exact current product/variant/quantity and fulfillment quotes through the existing authorized search/browser route.",
    interpretation:"Compares only caller-supplied exact product mapping and quote evidence. Unknown shipping, tax, availability or foreign currency is never treated as zero or a live price."};
}
function validateCart(s,input,asOf){
  if(!s)return;
  read(s,input,cartKeys,asOf,"snapshot");unique(s.lines,x=>x.line_ref,"snapshot.lines");
  if(s.state==="exists"&&s.revision_ref===null)fail("cart_revision_missing","snapshot");
  if(s.state==="not_present"&&(s.revision_ref!==null||s.lines.length))fail("inconsistent_absent_cart","snapshot");
}
const recent=(observedAt,asOf,age)=>asOf-Date.parse(observedAt)<=age*60_000;
function cartDraft(input){
  const asOf=instant(input.as_of,"as_of"),s=input.snapshot,r=input.intent,c=input.capability;validateCart(s,input,asOf);read(r,input,cartKeys,asOf,"intent");
  const create=r.action==="create",issues=[];
  if(create&&r.expected_revision_ref!==null)fail("invalid_create_revision","intent");
  for(const x of r.changes){
    if(x.kind==="add_variant"?(x.line_ref!==null||x.quantity===null):x.kind==="set_quantity"?(x.line_ref===null||x.quantity===null):(x.line_ref===null||x.quantity!==null))fail("change_shape_mismatch","intent.changes");
  }
  unique(r.changes,x=>x.line_ref===null?canonicalText(["new",x.variant_ref]):canonicalText(["line",x.line_ref]),"intent.changes");
  let route="not_configured";
  if(c){
    scope(c,input,cartKeys,"capability");
    const freshness=quoteFresh(c,asOf,input.max_evidence_age_minutes,"capability");
    const currentSnapshot=s&&s.state===(create?"not_present":"exists")&&s.revision_ref===r.expected_revision_ref&&
      recent(s.observed_at,asOf,input.max_evidence_age_minutes);
    if(currentSnapshot&&c.revision_ref===s.revision_ref&&c.observed_at>=s.observed_at&&freshness==="within_supplied_freshness_window"){
      if(c.route_state==="denied")route="denied";
      else if(c.route_state==="available_in_supplied_record"&&c.route_kind!=="unknown"&&
        (create?c.supports_create:c.supports_update))route="existing_route_evidenced";
    }
  }
  let status,proposed=null,delta=[];
  if(r.state!=="confirmed")status="intent_not_confirmed";
  else if(!s||s.state==="unknown")status="current_cart_state_not_supplied";
  else if(!recent(s.observed_at,asOf,input.max_evidence_age_minutes))status="cart_snapshot_stale";
  else if((create?s.state!=="not_present":s.state!=="exists")||s.revision_ref!==r.expected_revision_ref)status="cart_state_or_revision_differs";
  else if(!create&&!s.lines_complete)status="cart_lines_incomplete";
  else{
    const lines=new Map(s.lines.map(x=>[x.line_ref,{...x}])),newLines=[];
    for(const x of r.changes){
      if(x.kind==="add_variant"){
        if([...lines.values(),...newLines].some(l=>l.variant_ref===x.variant_ref)){issues.push({kind:"variant_already_in_cart_use_exact_line",variant_ref:x.variant_ref});continue;}
        newLines.push({line_ref:null,variant_ref:x.variant_ref,quantity:x.quantity});delta.push(x);
      }else{
        const l=lines.get(x.line_ref);
        if(!l||l.variant_ref!==x.variant_ref){issues.push({kind:"cart_line_or_variant_differs",line_ref:x.line_ref});continue;}
        if(x.kind==="remove_line"){lines.delete(x.line_ref);delta.push(x);}
        else if(l.quantity!==x.quantity){l.quantity=x.quantity;delta.push(x);}
      }
    }
    if(issues.length){status="cart_change_conflicts";delta=[];}
    else{proposed=[...lines.values(),...newLines];status=delta.length?"draft_candidate":"no_cart_delta";}
  }
  const manifest=status==="draft_candidate"?{...vals(input,cartKeys),action:r.action,expected_revision_ref:r.expected_revision_ref,
    delta,preserve_existing_line_refs:s.lines.filter(l=>!delta.some(d=>d.line_ref===l.line_ref)).map(l=>l.line_ref),
    proposed_lines:proposed,source_ids:{snapshot:s.source_id,intent:r.source_id,capability:c?.source_id??null},
    route_evidence_status:route,provider_action_status:"not_configured"}:null;
  return {...vals(input,cartKeys),status,route_evidence_status:route,issues,current_revision_ref:s?.revision_ref??null,delta,proposed_lines:proposed,
    artifact:manifest?artifact("cart-change-draft.json","application/json; charset=utf-8",manifest):null,cart_changed:false,
    interpretation:"Proposed exact non-secret cart delta only. Existing authorized provider must verify current cart/rights and actual line identity; no cart call or payment."};
}
function originOf(raw){
  const href=suppliedHttps(raw,"checkout_origin"),url=new URL(href);
  if(url.pathname!=="/"||url.search||url.hash)fail("invalid_checkout_origin","checkout_origin");return url.origin;
}
function checkoutReview(input){
  const asOf=instant(input.as_of,"as_of"),s=input.snapshot,r=input.intent,w=input.checkout;validateCart(s,input,asOf);read(r,input,cartKeys,asOf,"intent");
  let freshness="not_supplied",link=null;
  if(w){scope(w,input,cartKeys,"checkout");freshness=quoteFresh(w,asOf,input.max_evidence_age_minutes,"checkout");
    if(w.reported_total_complete&&w.reported_total_minor_units===null)fail("complete_total_without_amount","checkout");
    if(w.checkout_url!==null&&w.checkout_origin!==null){const href=suppliedHttps(w.checkout_url,"checkout_url");
      if(new URL(href).origin!==originOf(w.checkout_origin))fail("checkout_origin_mismatch","checkout_url");link=href;}
  }
  let status;
  if(r.state!=="confirmed")status="intent_not_confirmed";
  else if(!s||s.state!=="exists"||!s.lines_complete||!s.lines.length)status="current_nonempty_cart_not_evidenced";
  else if(s.revision_ref!==r.expected_revision_ref)status="cart_revision_differs";
  else if(!recent(s.observed_at,asOf,input.max_evidence_age_minutes))status="cart_snapshot_stale";
  else if(!w)status="checkout_not_configured";
  else if(w.cart_revision_ref!==s.revision_ref||Date.parse(w.observed_at)<Date.parse(s.observed_at))status="checkout_witness_scope_or_freshness_differs";
  else if(w.payment_state!=="not_started")status="existing_payment_state_requires_review_no_repeat";
  else if(w.route_state!=="available_in_supplied_record"||w.route_kind==="unknown")status=w.route_state==="denied"?"checkout_route_denied":"checkout_not_configured";
  else if(freshness!=="within_supplied_freshness_window")status="checkout_link_"+freshness;
  else if(link===null)status="official_checkout_link_not_supplied";
  else status="supplied_native_checkout_handoff_candidate";
  return {...vals(input,cartKeys),status,cart_revision_ref:s?.revision_ref??null,checkout_source_id:w?.source_id??null,route_kind:w?.route_kind??null,
    checkout_url:status==="supplied_native_checkout_handoff_candidate"?link:null,
    quoted_total:w?{...denomOf(w),reported_total_minor_units:w.reported_total_minor_units,all_in_total_evidenced:w.reported_total_complete}:null,
    payment_state:w?.payment_state??"unknown",user_pays_merchant:true,checkout_opened:false,payment_performed:false,
    interpretation:"Supplied seller checkout URL, not a verified navigation or payment. The user reviews final amount and pays the merchant in its own checkout. Never use a denied route or repeat an unresolved payment."};
}
function deliveryReview(input){
  const asOf=instant(input.as_of,"as_of"),order=input.order;read(order,input,orderKeys,asOf,"order");unique(order.shipments,x=>x.shipment_ref,"order.shipments");
  const inventoryFresh=recent(order.observed_at,asOf,input.max_evidence_age_minutes);
  const byShipment=new Map(order.shipments.map(s=>[s.shipment_ref,s])),groups=new Map(),unmapped=[];
  for(const e of input.events){const seenAt=read(e,input,orderKeys,asOf,"events"),eventAt=instant(e.occurred_at,"events.occurred_at");
    if(eventAt>seenAt)fail("event_after_observation","events");
    if(!groups.has(e.event_ref))groups.set(e.event_ref,[]);groups.get(e.event_ref).push(e);}
  const accepted=[],conflicts=[];
  for(const [event_ref,rs] of groups){
    const identities=new Set(rs.map(x=>canonicalText([x.shipment_ref,x.occurred_at]))),states=new Set(rs.map(x=>canonicalText([x.state,x.location])));
    if(identities.size!==1||states.size!==1){conflicts.push({event_ref,shipment_refs:[...new Set(rs.map(x=>x.shipment_ref))],source_ids:[...new Set(rs.map(x=>x.source_id))]});continue;}
    const latest=rs.slice().sort((a,b)=>cmp(b.observed_at,a.observed_at)||cmp(a.source_id,b.source_id))[0];
    const row={...latest,source_ids:[...new Set(rs.map(x=>x.source_id))].sort(cmp)};
    if(!byShipment.has(row.shipment_ref))unmapped.push({event_ref,shipment_ref:row.shipment_ref,source_ids:row.source_ids});else accepted.push(row);
  }
  const rows=[];
  for(const s of order.shipments){const window=timeWindow(s.delivery_window,"order.shipments.delivery_window"),events=accepted.filter(e=>e.shipment_ref===s.shipment_ref)
      .sort((a,b)=>cmp(a.occurred_at,b.occurred_at)||cmp(a.event_ref,b.event_ref));
    const newest=events.length?events[events.length-1].occurred_at:null,last=events.filter(e=>e.occurred_at===newest),sameTime=new Set(last.map(e=>e.state));
    // A pre-delivery scan after a delivered event is not evidence that the
    // parcel was never delivered. A cancellation scan likewise cannot erase
    // that delivery fact. A genuine returned/exception event remains
    // visible; conflicting chronology needs a current carrier reconciliation.
    const previousDelivered=events.filter(e=>e.state==="delivered"&&e.occurred_at<newest).at(-1);
    const transitionConflict=previousDelivered&&sameTime.size===1&&["label_created","in_transit","out_for_delivery","cancelled","unknown"].includes(last[0].state)?
      {reason:"post_delivery_state_requires_reconciliation",delivered_event_ref:previousDelivered.event_ref,
        delivered_event_at:previousDelivered.occurred_at,later_event_refs:last.map(e=>e.event_ref),later_state:last[0].state}:null;
    const conflict=conflicts.some(c=>c.shipment_refs.includes(s.shipment_ref))||sameTime.size>1||transitionConflict!==null;
    const mostRecentSeen=last.length?Math.max(...last.map(e=>Date.parse(e.observed_at))):null;
    const freshness=mostRecentSeen===null?"not_supplied":asOf-mostRecentSeen>input.max_evidence_age_minutes*60_000?"stale":"within_supplied_freshness_window";
    const current=conflict||freshness!=="within_supplied_freshness_window"||!last.length?"unknown":last[0].state;
    const etaElapsed=window.end!==null&&asOf>window.end&&current!=="delivered";
    rows.push({shipment_ref:s.shipment_ref,carrier_ref:s.carrier_ref,delivery_window:s.delivery_window,timeline:events,
      last_event_at:newest,latest_observed_state:!conflict&&sameTime.size===1?last[0].state:null,current_state:current,freshness,
      status:conflict?"conflicting_tracking_evidence":freshness==="stale"?"tracking_evidence_stale":!last.length?"tracking_not_supplied":current,transition_conflict:transitionConflict,
      eta_elapsed_without_current_delivered_evidence:etaElapsed,
      next_review:conflict?"Reconcile exact carrier event receipts.":etaElapsed?"Refresh existing carrier/merchant tracking before concluding delay or contacting support.":null});
  }
  // An old inventory or contradictory references outside it cannot prove that
  // the currently complete set of shipments has been delivered.
  const completeDelivered=inventoryFresh&&order.shipments_complete&&rows.length>0&&rows.every(r=>r.current_state==="delivered")&&!unmapped.length&&!conflicts.length;
  const overall=completeDelivered&&order.state==="cancelled"?"merchant_and_tracking_state_conflict":completeDelivered?"all_supplied_shipments_observed_delivered":order.state==="cancelled"?"merchant_order_cancelled_in_supplied_record":
    order.state==="delivered"?"merchant_reports_delivered_tracking_not_reconciled":rows.some(r=>r.current_state==="exception")?"observed_shipping_exception":
      rows.some(r=>r.eta_elapsed_without_current_delivered_evidence)?"eta_elapsed_requires_fresh_tracking":"delivery_state_not_fully_reconciled";
  return {...vals(input,orderKeys),overall_status:overall,merchant_order_state:order.state,order_source_id:order.source_id,shipments_complete:order.shipments_complete,
    order_inventory_freshness:inventoryFresh?"within_supplied_freshness_window":"stale",
    shipments:rows,conflicting_event_refs:conflicts,events_for_unmapped_shipments:unmapped,provider_read_performed:false,notification_sent:false,
    interpretation:"Existing authorized merchant/carrier/email tracking evidence only. Merchant status and parcel receipts are separate; an elapsed estimate is not proof of actual delay. No delivery, contact or notification performed."};
}
const handlers={personal_purchase_total_compare:comparePurchases,personal_cart_change_draft:cartDraft,personal_checkout_handoff_review:checkoutReview,personal_order_delivery_review:deliveryReview};
export const executePersonalPurchase=(name,args)=>executeSupplied(PERSONAL_PURCHASE_DESCRIPTORS,handlers,name,args);
export const registerPersonalPurchasePort=(s,deps)=>registerSupplied(PERSONAL_PURCHASE_DESCRIPTORS,executePersonalPurchase,s,deps);
