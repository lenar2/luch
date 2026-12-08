import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {executeFinancialFIN1 as run,registerFinancialFIN1Port,FINANCIAL_FIN1_NAMES,FINANCIAL_FIN1_REQUIREMENTS,FINANCIAL_FIN1_SKILL} from "../app/core_financial_intelligence_fin1.mjs";
const draft="financial_invoice_draft",recon="financial_invoice_bank_reconciliation",remind="financial_invoice_reminder_draft",budget="financial_cashflow_budget_review",tariff="financial_tariff_savings_compare",change="financial_tariff_change_draft";
const t=(d,h="10:00")=>"2026-12-"+d+"T"+h+":00Z",as_of=t("07"),account={account_ref:"account1"},denom={currency:"USD",minor_unit_exponent:2};
const evidence={observed_at:t("07","09:00"),valid_until:t("08")};
const price=(extra={})=>({fulfillment_minor_units:0,mandatory_fees_minor_units:100,tax_treatment:"added",additional_tax_minor_units:200,discount_minor_units:50,
  reported_total_minor_units:2250,reported_total_complete:true,...extra});
const invoiceScope={...account,invoice_ref:"invoice1"};
const link=(extra={})=>({...invoiceScope,...denom,...evidence,source_id:"link1",expected_revision_ref:null,amount_minor_units:2250,
  route_state:"available_in_supplied_record",payment_state:"not_started",origin:"https://merchant.example",url:"https://merchant.example/pay/opaque",...extra});
const draftArgs=(extra={})=>({...invoiceScope,...denom,as_of,max_evidence_age_minutes:120,language:"ru",invoice_number:"№ 1",expected_revision_ref:null,
  issuer_label:"Автор <script>",recipient_label:"Клиент",issue_date:"2026-12-07",due_date:"2026-12-10",lines:[{description:"Услуга & работа",quantity:2,unit_price_minor_units:1000}],price:price(),payment_link:link(),...extra});
const invoice=(extra={})=>({...invoiceScope,...denom,source_id:"invoice_src",observed_at:as_of,created_at:t("01"),due_at:t("05"),total_minor_units:10000,status:"issued",payment_coverage_complete:true,...extra});
const payment=(payment_ref,amount_minor_units,extra={})=>({...account,...denom,payment_ref,invoice_ref:"invoice1",source_id:"pay_"+payment_ref,occurred_at:t("02"),observed_at:as_of,kind:"receipt",state:"posted",amount_minor_units,related_receipt_ref:null,...extra});
const bank=(bank_entry_ref,payment_ref,amount_minor_units,extra={})=>({...account,...denom,bank_entry_ref,payment_ref,source_id:"bank_"+bank_entry_ref,occurred_at:t("04"),observed_at:as_of,direction:"credit",state:"posted",amount_minor_units,...extra});
const received=payment("p1",8000),returned=payment("r1",2000,{kind:"refund",related_receipt_ref:"p1",occurred_at:t("03")});
const ledger=(extra={})=>({...account,as_of,payments:[received,returned],bank_entries:[bank("b1","p1",8000),bank("b2","r1",2000,{direction:"debit"})],bank_coverage_complete:true,...extra});
const reconArgs=(extra={})=>({...ledger(),invoices:[invoice()],...extra});
const consent=(extra={})=>({...invoiceScope,source_id:"consent1",observed_at:t("06"),purpose:"invoice_balance_reminder",state:"granted",valid_until:t("09"),...extra});
const remindArgs=(extra={})=>({...ledger(),invoice:invoice(),language:"ru",consent:consent(),...extra});
const tx=(entry_ref,direction,amount_minor_units,extra={})=>({...account,...denom,entry_ref,source_id:"tx_"+entry_ref,observed_at:as_of,occurred_at:t("05"),direction,amount_minor_units,state:"posted",classification:"external",category_ref:direction==="out"?"food":null,transfer_ref:null,...extra});
const occurrence=(occurrence_ref,amount_minor_units,extra={})=>({...account,...denom,subscription_ref:"subscription1",occurrence_ref,source_id:"occ_"+occurrence_ref,observed_at:as_of,due_at:t("10"),amount_minor_units,state:"scheduled",...extra});
const budgetArgs=(extra={})=>({...account,as_of,period_start:t("01"),period_end:t("31"),observed_period_coverage_complete:true,transactions:[tx("income","in",10000),tx("spend","out",3000),
  tx("tin","in",5000,{classification:"internal_transfer",transfer_ref:"transfer1"}),tx("tout","out",5000,{classification:"internal_transfer",transfer_ref:"transfer1",category_ref:null}),tx("pending","out",1000,{state:"pending"})],
  budgets:[{...denom,category_ref:"food",limit_minor_units:5000,source_id:"budget1"}],subscription_charges:[occurrence("occ1",2000),occurrence("occ2",null)],...extra});
const ts={...account,request_ref:"tariff1",service_ref:"internet"};
const months=["2026-12","2027-01","2027-02"];
const plan=(provider_ref,plan_ref,costs,fee,extra={})=>({...ts,...denom,...evidence,source_id:"quote_"+plan_ref,provider_ref,plan_ref,revision_ref:"rev1",availability:"available",
  requirements_coverage:"complete",covered_requirement_refs:["speed","data"],monthly_costs:costs.map((recurring_all_in_minor_units,i)=>({month:months[i],recurring_all_in_minor_units})),one_time_total_minor_units:fee,condition_summary:null,...extra});
const tariffArgs=(extra={})=>({...ts,as_of,max_quote_age_minutes:120,start_month:months[0],horizon_months:3,required_requirement_refs:["speed","data"],
  current_plan:plan("provider1","current",[3000,3000,3000],0),alternatives:[plan("provider2","alt",[1000,1500,2000],2000)],...extra});
const current=(extra={})=>({...ts,...denom,source_id:"current_src",observed_at:t("07","09:00"),provider_ref:"provider1",plan_ref:"current",revision_ref:"rev1",state:"active",current_monthly_minor_units:3000,payment_state:"current",...extra});
const intent=(extra={})=>({...ts,source_id:"intent1",observed_at:as_of,action:"switch_plan",state:"confirmed",provider_ref:"provider1",plan_ref:"current",expected_revision_ref:"rev1",
  target_provider_ref:"provider2",target_plan_ref:"alt",target_quote_source_id:"quote_alt",desired_monthly_minor_units:2000,...extra});
const terms=(extra={})=>({...ts,...denom,...evidence,source_id:"terms1",action:"switch_plan",provider_ref:"provider1",plan_ref:"current",expected_revision_ref:"rev1",
  target_provider_ref:"provider2",target_plan_ref:"alt",target_quote_source_id:"quote_alt",disposition:"allowed_in_supplied_terms",one_time_change_fee_minor_units:2000,effective_at:t("08"),condition_summary:"Supplied change terms",...extra});
const changeArgs=(extra={})=>({...ts,as_of,max_evidence_age_minutes:120,language:"en",current:current(),intent:intent(),terms:terms(),...extra});
function artifactCheck(a){assert.equal(a.bytes,Buffer.byteLength(a.text));assert.equal(a.sha256,createHash("sha256").update(a.text).digest("hex"));return a.text;}

test("F240 editable invoice HTML includes exact amount, escaped text and supplied scoped link",()=>{
  const r=run(draft,draftArgs()).result;assert.equal(r.price.computed_total_minor_units,2250);assert.equal(r.status,"draft_with_supplied_total");
  const html=artifactCheck(r.artifact);assert.ok(html.includes("22.50 USD"));assert.ok(html.includes("&lt;script&gt;"));assert.ok(!html.includes("<script>"));
  assert.equal(r.payment_link_status,"supplied_payment_link_candidate");assert.equal(r.invoice_issued,false);assert.equal(r.payment_link_created,false);
});
test("F240 no mismatched amount, pending payment, or different origin handoff",()=>{
  assert.equal(run(draft,draftArgs({payment_link:link({amount_minor_units:2249})})).result.payment_link_status,"link_invoice_revision_or_amount_differs");
  assert.equal(run(draft,draftArgs({payment_link:link({payment_state:"pending"})})).result.payment_link,null);
  assert.equal(run(draft,draftArgs({payment_link:link({url:"https://other.example/pay"})})).error,"payment_link_origin_mismatch");
});
test("F241 exact receipts, refund and linked bank settlement, independently of invoice balance",()=>{
  const r=run(recon,reconArgs()).result.rows[0];assert.equal(r.reconciled_posted_net_minor_units,6000);assert.equal(r.outstanding_minor_units,4000);
  assert.equal(r.observed_matched_bank_net_minor_units,6000);assert.equal(r.bank_status,"complete_supplied_links");
});
test("F241 a void or draft invoice still reconciles posted cash but has no payable balance", () => {
  for (const status of ["void", "draft", "unknown"]) {
    const r = run(recon, reconArgs({ invoices: [invoice({ status })] })).result.rows[0];
    assert.equal(r.invoice_status, status);
    assert.equal(r.reconciled_posted_net_minor_units, 6000);
    assert.equal(r.observed_matched_bank_net_minor_units, 6000);
    assert.equal(r.outstanding_minor_units, null);
    assert.equal(r.provider_status, "issued_invoice_not_evidenced");
  }
  assert.equal(run(recon, reconArgs()).result.rows[0].outstanding_minor_units, 4000);
});
test("F241 pending, conflicting and duplicate refund/receipt evidence, no guessed bank match",()=>{
  const p=run(recon,reconArgs({payments:[received,returned,payment("p2",4000,{state:"pending"})]})).result.rows[0];assert.equal(p.outstanding_minor_units,null);assert.equal(p.provider_status,"pending_or_unknown_payment");
  const x=run(recon,reconArgs({payments:[received,{...received,source_id:"other",state:"failed"},returned]})).result.rows[0];assert.equal(x.provider_status,"conflicting_payment_evidence");
  const b=run(recon,reconArgs({bank_entries:[bank("b1","p1",8000),bank("b2","p1",1)]})).result.rows[0];assert.equal(b.bank_status,"partial_or_unresolved_bank_links");assert.equal(b.observed_matched_bank_net_minor_units,0);
  assert.equal(run(recon,reconArgs({payments:[payment("p1",1000,{account_ref:"other"})]})).error,"scope_mismatch");
});
test("F240 overdue consent-scoped reminder draft only, never asks repeated payment",()=>{
  const r=run(remind,remindArgs()).result;assert.equal(r.status,"draft_candidate");assert.ok(artifactCheck(r.artifact).includes("40.00 USD"));assert.equal(r.notification_sent,false);
  assert.equal(run(remind,remindArgs({consent:consent({state:"withdrawn"})})).result.artifact,null);
  assert.equal(run(remind,remindArgs({payments:[received,payment("pending",2000,{state:"pending"})]})).result.status,"payment_reconciliation_needed");
});
test("F240–241 later non-posted observation cannot erase a supplied prior posted payment or draft a reminder",()=>{
  const posted=payment("full",10000,{observed_at:t("06"),source_id:"posted"});
  for(const state of ["failed","pending","unknown"]){
    const records=[posted,{...posted,state,observed_at:as_of,source_id:"later"}];
    const x=run(recon,reconArgs({payments:records,bank_entries:[]})).result.rows[0];
    assert.equal(x.provider_status,"conflicting_payment_evidence");
    assert.equal(x.outstanding_minor_units,null);
    assert.equal(x.conflicts[0].reason,"posted_state_regression_requires_review");
    assert.equal(run(remind,remindArgs({payments:records,bank_entries:[]})).result.artifact,null);
  }
});
test("F241 bank posted-state regression is distinct from valid pending-to-posted settlement",()=>{
  const p=payment("full",10000),prior=bank("bank_full","full",10000,{observed_at:t("06"),source_id:"posted"});
  const review=run(recon,reconArgs({payments:[p],bank_entries:[prior,{...prior,state:"unknown",observed_at:as_of,source_id:"later"}]})).result;
  const conflict=review.rows[0];
  assert.ok(review.unmatched_bank_entries.every(x=>x.conflict_reason==="posted_state_regression_requires_review"));
  assert.equal(conflict.bank_status,"partial_or_unresolved_bank_links");
  assert.equal(conflict.observed_matched_bank_net_minor_units,0);
  const good=run(recon,reconArgs({payments:[p,{...p,state:"pending",observed_at:t("06"),source_id:"earlier"}],
    bank_entries:[{...prior,state:"pending"},{...prior,observed_at:as_of,source_id:"final"}]})).result.rows[0];
  assert.equal(good.outstanding_minor_units,0);assert.equal(good.bank_status,"complete_supplied_links");
});
test("F242 later unknown observation of a posted expense cannot inflate remaining budget or report complete cashflow",()=>{
  const spend=tx("spend","out",3000,{observed_at:t("06"),source_id:"posted"});
  const result=run(budget,budgetArgs({transactions:[spend,{...spend,state:"unknown",observed_at:as_of,source_id:"later"}]})).result;
  assert.equal(result.groups[0].coverage_complete_for_observed_external_cashflow,false);
  assert.equal(result.groups[0].budgets[0].remaining_minor_units,null);
  assert.equal(result.conflicting_entries[0].reason,"posted_state_regression_requires_review");
  const onlyConflict=run(budget,budgetArgs({transactions:[spend,{...spend,state:"unknown",observed_at:as_of,source_id:"later"}],budgets:[],subscription_charges:[]})).result;
  assert.equal(onlyConflict.groups.length,1);assert.equal(onlyConflict.groups[0].coverage_complete_for_observed_external_cashflow,false);
});
test("F242 actual cashflow excludes paired internal transfers, pending and planned subscription charges",()=>{
  const r=run(budget,budgetArgs()).result,g=r.groups[0];assert.equal(g.observed_external_in_minor_units,10000);assert.equal(g.observed_external_out_minor_units,3000);assert.equal(g.observed_external_net_minor_units,7000);
  assert.equal(g.budgets[0].remaining_minor_units,2000);assert.equal(r.paired_internal_transfers.length,1);assert.equal(g.known_future_subscription_charges_minor_units,2000);assert.equal(g.future_subscription_amount_unknown,true);
});
test("F242 an unknown posting affects only the matching denomination and period", () => {
  const unknown = tx("unknown_posting", "out", 1000, {state: "unknown"});
  const args = budgetArgs({transactions: [tx("confirmed", "out", 1500), unknown]});
  const result = run(budget, args).result;
  assert.equal(result.groups[0].observed_external_out_minor_units, 1500);
  assert.equal(result.groups[0].coverage_complete_for_observed_external_cashflow, false);
  assert.equal(result.groups[0].budgets[0].remaining_minor_units, null);
  assert.deepEqual(result.pending_or_unknown_entry_refs, ["unknown_posting"]);
  assert.deepEqual(result.conflicting_entries, []);
  for (const other of [{...unknown, state: "pending"}, {...unknown, currency: "EUR"},
    {...unknown, occurred_at: "2026-11-30T10:00:00Z"}]) {
    const usd = run(budget, {...args, transactions: [args.transactions[0], other]}).result.groups.find(row => row.currency === "USD");
    assert.equal(usd.coverage_complete_for_observed_external_cashflow, true);
    assert.equal(usd.budgets[0].remaining_minor_units, 3500);
  }
});
test("F242 partial coverage, unclassified entry and unmatched transfer prevent exact budget balance",()=>{
  const r=run(budget,budgetArgs({transactions:[tx("unknown","out",1000,{classification:"unknown"}),tx("t1","out",5000,{classification:"internal_transfer",transfer_ref:"x"})]})).result;
  assert.equal(r.groups[0].coverage_complete_for_observed_external_cashflow,false);assert.equal(r.groups[0].budgets[0].remaining_minor_units,null);assert.equal(r.unresolved_internal_transfers.length,1);
});
test("F242 outside-period conflicts and unresolved EUR transfers do not suppress a complete USD budget", () => {
  const past = tx("past", "out", 100, { occurred_at: "2026-11-30T10:00:00Z" });
  const eurTransfer = tx("eur_transfer", "out", 500, { currency: "EUR", classification: "internal_transfer", transfer_ref: "eur_pair" });
  const result = run(budget, budgetArgs({ transactions: [tx("usd", "out", 3000), eurTransfer,
    past, { ...past, source_id: "past_other", amount_minor_units: 200 }] })).result;
  const byCurrency = Object.fromEntries(result.groups.map(row => [row.currency, row]));
  assert.equal(byCurrency.USD.coverage_complete_for_observed_external_cashflow, true);
  assert.equal(byCurrency.USD.budgets[0].remaining_minor_units, 2000);
  assert.equal(byCurrency.EUR.coverage_complete_for_observed_external_cashflow, false);
  assert.deepEqual(result.conflicting_entries.map(row => row.entry_ref), ["past"]);
  assert.deepEqual(result.unresolved_internal_transfers.map(row => row.transfer_ref), ["eur_pair"]);
});
test("F253 full horizon exact monthly costs, one-time costs and sustained break-even",()=>{
  const r=run(tariff,tariffArgs()).result;assert.equal(r.current_plan.horizon_total_minor_units,9000);assert.equal(r.alternatives[0].horizon_total_minor_units,6500);
  assert.equal(r.alternatives[0].horizon_savings_minor_units,2500);assert.equal(r.alternatives[0].sustained_break_even_month,"2026-12");assert.equal(r.provider_search_performed,false);
});
test("F253 missing months, coverage and currency cannot claim savings",()=>{
  const r=run(tariff,tariffArgs({alternatives:[plan("a","short",[1000],0),plan("b","missing",[1000,1000,1000],0,{covered_requirement_refs:["speed"]}),plan("c","eu",[1000,1000,1000],0,{currency:"EUR"})]})).result;
  assert.equal(r.alternatives[0].status,"full_horizon_cost_unknown");assert.equal(r.alternatives[1].status,"service_requirements_not_evidenced");assert.equal(r.alternatives[2].horizon_savings_minor_units,null);assert.equal(r.savings_ranking.length,0);
});
test("F253 exact switch draft, cancellation inquiry despite pending payment, no contact or change",()=>{
  const r=run(change,changeArgs()).result;assert.equal(r.status,"draft_candidate");const a=JSON.parse(artifactCheck(r.artifact));assert.equal(a.target_quote_source_id,"quote_alt");assert.equal(a.supplied_change_fee_minor_units,2000);assert.equal(r.plan_changed,false);
  const cancel=run(change,changeArgs({current:current({payment_state:"pending"}),intent:intent({action:"cancel_subscription",target_provider_ref:null,target_plan_ref:null,target_quote_source_id:null}),terms:null})).result;
  assert.equal(cancel.status,"terms_inquiry_draft_candidate");assert.equal(cancel.contact_performed,false);
  assert.equal(run(change,changeArgs({current:current({payment_state:"pending"})})).result.status,"current_payment_state_requires_reconciliation");
});
test("F253 a cancellation terms inquiry requests information in both supported languages", () => {
  const selection = { action: "cancel_subscription", target_provider_ref: null, target_plan_ref: null, target_quote_source_id: null };
  const query = { intent: intent(selection), terms: null };
  for (const [language, wording] of [["ru", /сообщить условия отмены подписки/], ["en", /provide the subscription cancellation terms/]]) {
    const result = run(change, changeArgs({ ...query, language })).result;
    const proposal = JSON.parse(artifactCheck(result.artifact));
    assert.equal(result.status, "terms_inquiry_draft_candidate");
    assert.match(proposal.message, wording);
    assert.equal(proposal.draft_kind, "terms_inquiry");
    assert.equal(proposal.provider_action_status, "not_configured");
    assert.equal(result.plan_changed, false);
  }
  const exact = run(change, changeArgs({ ...query, language: "ru", terms: terms(selection) })).result;
  const draft = JSON.parse(artifactCheck(exact.artifact));
  assert.equal(exact.status, "draft_candidate");
  assert.match(draft.message, /Прошу отменить подписку/);
  assert.equal(draft.draft_kind, "change_request");
});
test("one existing financial profile, six exact positive source handlers at both isolated fixtures",async()=>{
  const chain=()=>({min:chain,max:chain,int:chain,regex:chain,optional:chain});const z={string:chain,number:chain,null:chain,boolean:chain,enum:chain,union:chain,array:chain,object:shape=>({...chain(),shape,strict(){return this;}})};
  assert.equal(FINANCIAL_FIN1_NAMES.length,6);assert.equal(new Set(FINANCIAL_FIN1_NAMES).size,6);assert.equal(Object.keys(FINANCIAL_FIN1_REQUIREMENTS).length,6);assert.deepEqual(FINANCIAL_FIN1_SKILL.requirements,["F240","F241","F242","F253"]);
  for(const port of [9253,9254]){const m=new Map();registerFinancialFIN1Port({registerTool:(n,metadata,handler)=>m.set(n,{metadata,handler})},{z,jsonText:x=>x,appToolMeta:{fixture_port:port}});
    assert.deepEqual([...m.keys()],FINANCIAL_FIN1_NAMES);for(const [n,args] of [[draft,draftArgs()],[recon,reconArgs()],[remind,remindArgs()],[budget,budgetArgs()],[tariff,tariffArgs()],[change,changeArgs()]]){
      assert.equal(m.get(n).metadata.annotations.readOnlyHint,true);const r=await m.get(n).handler(args);assert.equal(r.ok,true);assert.equal(r.provider_status,"not_configured");assert.equal(r.provider_action,"none");}}
});
