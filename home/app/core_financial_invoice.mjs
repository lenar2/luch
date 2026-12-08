// F240/F241 ordinary supplied invoice/payment/bank evidence. No tax assumption,
// actual invoice issuance, payment-link generation, transfer or contact.
import {str,id,stamp,en,integer,bool,nullable,list,shape,READ_ONLY,fail,instant,observed,
  scope,unique,canonicalText,artifact,suppliedHttps,executeSupplied,registerSupplied,cmp} from "./core_getcourse_supplied_data.mjs";
import {amount,opaque,denom,denomOf,sameDenom,quoteEvidence,maxAge,priceParts,quoteFresh,quoteTotal,sumAmounts,multiplyAmount,dateOnly,dateNumber,optionalTime} from "./core_personal_quote.mjs";
const account={account_ref:id},seen={source_id:id,observed_at:stamp},invoiceScope={...account,invoice_ref:id};
const invoiceLine=shape({description:str(300),quantity:integer(1,10000),unit_price_minor_units:nullable(amount)});
const paymentLink=shape({...invoiceScope,...denom,...quoteEvidence,expected_revision_ref:nullable(opaque),amount_minor_units:amount,
  route_state:en("available_in_supplied_record","not_configured","denied","unknown"),payment_state:en("not_started","posted","pending","unknown"),
  origin:nullable(str(300)),url:nullable(str(4096))});
const invoiceDraftSchema=shape({...invoiceScope,...denom,as_of:stamp,max_evidence_age_minutes:maxAge,language:en("ru","en"),invoice_number:str(100),
  expected_revision_ref:nullable(opaque),issuer_label:str(300),recipient_label:str(300),issue_date:dateOnly,due_date:nullable(dateOnly),
  lines:list(invoiceLine,100,1),price:priceParts,payment_link:nullable(paymentLink)});
const invoice=shape({...invoiceScope,...denom,...seen,created_at:stamp,due_at:nullable(stamp),total_minor_units:nullable(amount),
  status:en("issued","draft","void","unknown"),payment_coverage_complete:bool});
const payment=shape({...account,...denom,...seen,payment_ref:id,invoice_ref:nullable(id),occurred_at:stamp,
  kind:en("receipt","refund"),state:en("posted","pending","failed","unknown"),amount_minor_units:amount,related_receipt_ref:nullable(id)});
const bankEntry=shape({...account,...denom,...seen,bank_entry_ref:id,payment_ref:nullable(id),occurred_at:stamp,direction:en("credit","debit"),
  state:en("posted","pending","unknown"),amount_minor_units:amount});
const ledgerFields={...account,as_of:stamp,payments:list(payment,600),bank_entries:list(bankEntry,600),bank_coverage_complete:bool};
const reconcileSchema=shape({...ledgerFields,invoices:list(invoice,150)});
const reminderConsent=shape({...invoiceScope,...seen,purpose:en("invoice_balance_reminder"),state:en("granted","withdrawn","denied","unknown"),valid_until:nullable(stamp)});
const reminderSchema=shape({...ledgerFields,invoice,language:en("ru","en"),consent:nullable(reminderConsent)});
export const FINANCIAL_INVOICE_DESCRIPTORS=[
  {name:"financial_invoice_draft",title:"Create an editable invoice draft",description:"Calculate supplied line amounts, explicit tax/discount and complete total; prepare printable HTML draft, optionally review a supplied scoped merchant payment link. No official issuance or link creation.",inputSchema:invoiceDraftSchema,annotations:READ_ONLY},
  {name:"financial_invoice_bank_reconciliation",title:"Reconcile invoices, payments and bank receipts",description:"Reconcile exact supplied invoice/payment/bank IDs and explicit links, posted receipts/refunds, pending outcomes, conflicts and one-to-one bank settlement. No bank/provider read or payment.",inputSchema:reconcileSchema,annotations:READ_ONLY},
  {name:"financial_invoice_reminder_draft",title:"Draft a confirmed outstanding invoice reminder",description:"Reuse exact invoice/payment reconciliation, provided due date and purpose-specific current consent for an editable unsent reminder. No send, charge or retry.",inputSchema:reminderSchema,annotations:READ_ONLY}
];
export const FINANCIAL_INVOICE_NAMES=FINANCIAL_INVOICE_DESCRIPTORS.map(d=>d.name);
export const FINANCIAL_INVOICE_REQUIREMENTS={financial_invoice_draft:["F240"],financial_invoice_bank_reconciliation:["F241"],financial_invoice_reminder_draft:["F240"]};
export const FINANCIAL_INVOICE_INTENT_HINTS=["выстави счёт","выставить счет","счёт на оплату","платёжная ссылка","платежная ссылка","напоминание об оплате","сверка выписки","банковская выписка","invoice draft","payment link","invoice reminder","bank reconciliation"];
const esc=x=>String(x).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
function money(n,d){if(n===null)return null;const p=d.minor_unit_exponent,s=String(n).padStart(p+1,"0");return (p?s.slice(0,-p)+"."+s.slice(-p):s)+" "+d.currency;}
function read(x,input,keys,asOf,p){scope(x,input,keys,p);return observed(x.observed_at,asOf,p+".observed_at");}
function invoiceDraft(input){
  const asOf=instant(input.as_of,"as_of"),issued=dateNumber(input.issue_date,"issue_date");
  if(input.due_date!==null&&dateNumber(input.due_date,"due_date")<issued)fail("due_date_precedes_issue","due_date");
  const rows=input.lines.map(x=>({...x,line_total_minor_units:multiplyAmount(x.unit_price_minor_units,x.quantity,"invoice_line_total")}));
  const subtotal=sumAmounts(rows,x=>x.line_total_minor_units,"invoice_subtotal"),price=quoteTotal(subtotal,input.price,"price");
  let linkStatus="not_configured",link=null;const l=input.payment_link;
  if(l){scope(l,input,Object.keys(invoiceScope),"payment_link");const f=quoteFresh(l,asOf,input.max_evidence_age_minutes,"payment_link");
    let href=null;if(l.origin!==null&&l.url!==null){href=suppliedHttps(l.url,"payment_link.url");const origin=new URL(suppliedHttps(l.origin,"payment_link.origin"));
      if(origin.pathname!=="/"||origin.search||origin.hash||new URL(href).origin!==origin.origin)fail("payment_link_origin_mismatch","payment_link");}
    if(l.payment_state!=="not_started")linkStatus="existing_payment_state_requires_review_no_repeat";
    else if(l.route_state!=="available_in_supplied_record"||f!=="within_supplied_freshness_window")linkStatus=l.route_state==="denied"?"denied":f!=="within_supplied_freshness_window"?f:"not_configured";
    else if(l.expected_revision_ref!==input.expected_revision_ref||!sameDenom(l,input)||price.comparable_total_minor_units===null||l.amount_minor_units!==price.comparable_total_minor_units)linkStatus="link_invoice_revision_or_amount_differs";
    else if(href){linkStatus="supplied_payment_link_candidate";link=href;}}
  const ru=input.language==="ru",label=ru?{title:"Черновик счёта",from:"Поставщик",to:"Получатель",item:"Наименование",qty:"Количество",unit:"Цена",total:"Сумма",all:"Итого",unknown:"Не подтверждено",notice:"Черновик по предоставленным данным. Не является подтверждением выставления или оплаты."}:
    {title:"Invoice draft",from:"Issuer",to:"Recipient",item:"Description",qty:"Quantity",unit:"Unit price",total:"Amount",all:"Total",unknown:"Not confirmed",notice:"Draft from supplied data. Not proof of issue or payment."};
  const fmt=n=>esc(money(n,input)??label.unknown);
  const breakdown=[[ru?"Подытог":"Subtotal",subtotal],[ru?"Доставка / услуги":"Fulfillment",price.fulfillment_minor_units],[ru?"Дополнительные сборы":"Mandatory fees",price.mandatory_fees_minor_units],
    [ru?"Дополнительный налог":"Additional tax",price.additional_tax_minor_units],[ru?"Скидка":"Discount",price.discount_minor_units]];
  const html=`<!doctype html><html lang="${input.language}"><meta charset="utf-8"><title>${label.title}</title><style>body{font-family:Arial,sans-serif;max-width:900px;margin:40px auto;padding:24px;color:#17202a}table{border-collapse:collapse;width:100%}td,th{padding:10px;border:1px solid #ccc;text-align:left}h2{text-align:right}</style><h1>${label.title} ${esc(input.invoice_number)}</h1><p>${esc(input.issue_date)}${input.due_date?' — '+esc(input.due_date):''}</p><p>${label.from}: ${esc(input.issuer_label)}</p><p>${label.to}: ${esc(input.recipient_label)}</p><table><thead><tr><th>${label.item}</th><th>${label.qty}</th><th>${label.unit}</th><th>${label.total}</th></tr></thead><tbody>${rows.map(x=>`<tr><td>${esc(x.description)}</td><td>${x.quantity}</td><td>${fmt(x.unit_price_minor_units)}</td><td>${fmt(x.line_total_minor_units)}</td></tr>`).join("")}</tbody></table><table>${breakdown.map(([name,value])=>`<tr><td>${name}</td><td>${fmt(value)}</td></tr>`).join("")}</table><h2>${label.all}: ${fmt(price.comparable_total_minor_units)}</h2><p>${label.notice}</p></html>`;
  return {account_ref:input.account_ref,invoice_ref:input.invoice_ref,status:price.comparable_total_minor_units===null?"draft_total_incomplete":"draft_with_supplied_total",...denomOf(input),rows,price,
    artifact:artifact("invoice-draft.html","text/html; charset=utf-8",html),payment_link_status:linkStatus,payment_link:link,invoice_issued:false,payment_link_created:false,payment_performed:false};
}
// Only exact immutable entry identity plus latest observed status, no fuzzy matching.
function dedup(items,key,identity,input,asOf,p){
  const groups=new Map();for(const x of items){const at=read(x,input,["account_ref"],asOf,p),when=instant(x.occurred_at,p+".occurred_at");if(when>at)fail("event_after_observation",p);
    if(!groups.has(x[key]))groups.set(x[key],[]);groups.get(x[key]).push(x);}
  const rows=[],conflicts=[];for(const [ref,rs] of groups){const identities=new Set(rs.map(x=>canonicalText(identity.map(k=>x[k]))));
    const time=Math.max(...rs.map(x=>Date.parse(x.observed_at))),newest=rs.filter(x=>Date.parse(x.observed_at)===time),states=new Set(newest.map(x=>x.state));
    const regression=rs.some(x=>x.state==="posted")&&!states.has("posted");
    if(identities.size!==1||states.size!==1||regression){conflicts.push({ref,records:rs,
      reason:identities.size!==1||states.size!==1?"entry_identity_or_latest_state_conflict":"posted_state_regression_requires_review"});continue;}
    rows.push({...newest[0],source_ids:[...new Set(newest.map(x=>x.source_id))].sort(cmp)});}
  return {rows,conflicts};
}
function reconciliation(input){
  const asOf=instant(input.as_of,"as_of");unique(input.invoices,x=>x.invoice_ref,"invoices");const invs=new Map();
  for(const x of input.invoices){const at=read(x,input,["account_ref"],asOf,"invoices"),created=instant(x.created_at,"invoices.created_at");if(created>at)fail("invoice_after_observation","invoices");
    const due=optionalTime(x.due_at,"invoices.due_at");if(due!==null&&due<created)fail("due_precedes_invoice","invoices");invs.set(x.invoice_ref,x);}
  const p=dedup(input.payments,"payment_ref",["invoice_ref","kind","related_receipt_ref","amount_minor_units","currency","minor_unit_exponent","occurred_at"],input,asOf,"payments");
  const b=dedup(input.bank_entries,"bank_entry_ref",["payment_ref","direction","amount_minor_units","currency","minor_unit_exponent","occurred_at"],input,asOf,"bank_entries");
  const problems=[],valid=[];
  for(const x of p.rows){const i=invs.get(x.invoice_ref);if(!i){problems.push({payment_ref:x.payment_ref,invoice_ref:x.invoice_ref,reason:"invoice_not_supplied"});continue;}
    if(!sameDenom(x,i)||x.occurred_at<i.created_at||x.kind==="receipt"&&x.related_receipt_ref!==null){problems.push({payment_ref:x.payment_ref,invoice_ref:x.invoice_ref,reason:"payment_scope_or_denomination_differs"});continue;}valid.push(x);}
  const charges=new Map(valid.filter(x=>x.kind==="receipt"&&x.state==="posted").map(x=>[x.payment_ref,x])),refundGroups=new Map();
  for(const x of valid.filter(x=>x.kind==="refund"&&x.state==="posted")){const c=charges.get(x.related_receipt_ref);
    if(!c||c.invoice_ref!==x.invoice_ref||x.occurred_at<c.occurred_at){problems.push({payment_ref:x.payment_ref,invoice_ref:x.invoice_ref,reason:"refund_without_exact_prior_receipt"});continue;}
    if(!refundGroups.has(c.payment_ref))refundGroups.set(c.payment_ref,[]);refundGroups.get(c.payment_ref).push(x);}
  const refunds=[];for(const [ref,rs] of refundGroups){if(rs.reduce((n,x)=>n+x.amount_minor_units,0)>charges.get(ref).amount_minor_units){for(const x of rs)problems.push({payment_ref:x.payment_ref,invoice_ref:x.invoice_ref,reason:"refund_total_exceeds_receipt"});}else refunds.push(...rs);}
  const posted=[...charges.values(),...refunds],postedByRef=new Map(posted.map(x=>[x.payment_ref,x]));
  const bankMatches=new Map(),unmatchedBank=[];
  for(const x of b.rows){const pay=postedByRef.get(x.payment_ref);const same=pay&&x.state==="posted"&&sameDenom(x,pay)&&x.amount_minor_units===pay.amount_minor_units&&x.direction===(pay.kind==="receipt"?"credit":"debit")&&x.occurred_at>=pay.occurred_at;
    if(!same){unmatchedBank.push({bank_entry_ref:x.bank_entry_ref,payment_ref:x.payment_ref,reason:"no_exact_posted_payment_match"});continue;}
    if(!bankMatches.has(pay.payment_ref))bankMatches.set(pay.payment_ref,[]);bankMatches.get(pay.payment_ref).push(x);}
  for(const c of b.conflicts)for(const x of c.records)unmatchedBank.push({bank_entry_ref:x.bank_entry_ref,payment_ref:x.payment_ref,reason:"conflicting_bank_receipt",conflict_reason:c.reason,source_id:x.source_id});
  const bankConflictRefs=new Set([...b.conflicts.flatMap(x=>x.records.map(r=>r.payment_ref)),...unmatchedBank.map(x=>x.payment_ref)]);
  const rows=[];for(const i of input.invoices){const current=posted.filter(x=>x.invoice_ref===i.invoice_ref),pending=valid.filter(x=>x.invoice_ref===i.invoice_ref&&["pending","unknown"].includes(x.state));
    const errors=problems.filter(x=>x.invoice_ref===i.invoice_ref);for(const c of p.conflicts.filter(c=>c.records.some(x=>x.invoice_ref===i.invoice_ref)))errors.push({payment_ref:c.ref,reason:c.reason,source_ids:[...new Set(c.records.map(x=>x.source_id))].sort(cmp)});
    const net=current.reduce((n,x)=>n+(x.kind==="receipt"?x.amount_minor_units:-x.amount_minor_units),0),reconciled=i.payment_coverage_complete&&!errors.length?net:null;
    const issued=i.status==="issued";
    const outstanding=issued&&reconciled!==null&&!pending.length&&i.total_minor_units!==null?Math.max(0,i.total_minor_units-reconciled):null;
    const settled=[],unmatched=[];for(const x of current){const ms=bankMatches.get(x.payment_ref)||[];if(ms.length===1&&!bankConflictRefs.has(x.payment_ref))settled.push({payment_ref:x.payment_ref,bank_entry_ref:ms[0].bank_entry_ref,source_ids:ms[0].source_ids,signed_minor_units:x.kind==="receipt"?x.amount_minor_units:-x.amount_minor_units});
      else unmatched.push({payment_ref:x.payment_ref,reason:ms.length>1?"multiple_bank_matches_require_review":"no_unique_exact_bank_match"});}
    const providerStatus=errors.length?"conflicting_payment_evidence":!issued?"issued_invoice_not_evidenced":!i.payment_coverage_complete||i.total_minor_units===null?"incomplete_payment_evidence":pending.length?"pending_or_unknown_payment":outstanding>0?"outstanding_in_supplied_ledger":"settled_in_supplied_ledger";
    rows.push({invoice_ref:i.invoice_ref,invoice_status:i.status,invoice_source_id:i.source_id,...denomOf(i),total_minor_units:i.total_minor_units,due_at:i.due_at,
      provider_status:providerStatus,observed_posted_net_minor_units:net,reconciled_posted_net_minor_units:reconciled,outstanding_minor_units:outstanding,
      pending_payment_refs:pending.map(x=>x.payment_ref),conflicts:errors,bank_matches:settled,unmatched_posted_payments:unmatched,
      observed_matched_bank_net_minor_units:settled.reduce((n,x)=>n+x.signed_minor_units,0),bank_status:input.bank_coverage_complete&&!errors.length&&!pending.length&&i.payment_coverage_complete&&!unmatched.length?"complete_supplied_links":"partial_or_unresolved_bank_links"});}
  return {account_ref:input.account_ref,rows,unmapped_payments:problems.filter(x=>!invs.has(x.invoice_ref)),unmatched_bank_entries:unmatchedBank,
    bank_coverage_complete:input.bank_coverage_complete,provider_read_performed:false,financial_action_performed:false,
    interpretation:"Provider payment state and actual bank cash movement are separate. One-to-one explicit links only; aggregate, unallocated, pending or conflicting entries require existing source evidence."};
}
function reminder(input){
  const asOf=instant(input.as_of,"as_of"),i=input.invoice,c=input.consent,r=reconciliation({...input,invoices:[i]}).rows[0];
  let consent=false;if(c){read(c,{...input,invoice_ref:i.invoice_ref},Object.keys(invoiceScope),asOf,"consent");const until=optionalTime(c.valid_until,"consent.valid_until");consent=c.state==="granted"&&(until===null||until>=asOf);}
  const due=optionalTime(i.due_at,"invoice.due_at");let status;
  if(i.status!=="issued")status="issued_invoice_not_evidenced";
  else if(r.outstanding_minor_units===null)status="payment_reconciliation_needed";
  else if(r.outstanding_minor_units===0)status="no_outstanding_amount_in_supplied_ledger";
  else if(due===null||due>=asOf)status="overdue_date_not_evidenced";
  else if(!consent)status="current_reminder_consent_not_evidenced";
  else status="draft_candidate";
  const msg=status==="draft_candidate"?(input.language==="ru"?`По предоставленным данным по счету ${i.invoice_ref} остаётся ${money(r.outstanding_minor_units,i)}. Если вы уже оплатили, не повторяйте платёж; пожалуйста, проверьте его состояние.`:
    `The supplied records show ${money(r.outstanding_minor_units,i)} outstanding on invoice ${i.invoice_ref}. If you have already paid, please check its status rather than repeating payment.`):null;
  return {account_ref:input.account_ref,invoice_ref:i.invoice_ref,status,settlement:r,consent_source_id:c?.source_id??null,
    artifact:msg?artifact("invoice-reminder-draft.txt","text/plain; charset=utf-8",msg):null,notification_sent:false,payment_performed:false};
}
const handlers={financial_invoice_draft:invoiceDraft,financial_invoice_bank_reconciliation:reconciliation,financial_invoice_reminder_draft:reminder};
export const executeFinancialInvoice=(name,args)=>executeSupplied(FINANCIAL_INVOICE_DESCRIPTORS,handlers,name,args);
export const registerFinancialInvoicePort=(s,deps)=>registerSupplied(FINANCIAL_INVOICE_DESCRIPTORS,executeFinancialInvoice,s,deps);
