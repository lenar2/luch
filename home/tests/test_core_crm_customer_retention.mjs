import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtemp,unlink,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {CRM_CUSTOMER_RETENTION_NAMES,CRM_CUSTOMER_RETENTION_DESCRIPTORS,CRM_CUSTOMER_RETENTION_REQUIREMENTS,
  CRM_CUSTOMER_RETENTION_SKILL,executeCrmCustomerRetention,registerCrmCustomerRetentionPort} from "../app/core_crm_customer_retention.mjs";

const as_of="2026-12-07";
const customer=(customer_id,cohort_on,domains=[])=>({customer_id,cohort_on,cohort_source_id:"cohort-"+customer_id,
  coverage:domains.map(domain=>({source_id:"coverage-"+customer_id+"-"+domain,domain,from:cohort_on,through:as_of,complete:true}))});
const usage=(customer_id,source_id,occurred_on)=>({source_id,customer_id,occurred_on,kind:"lesson"});
const paid=(customer_id,purchase_id,paid_on,product_ids=["base"])=>({source_id:"record-"+purchase_id,customer_id,
  purchase_id,paid_on,observed_on:as_of,state:"paid",payment_source_id:"payment-"+purchase_id,product_ids});
const money=(customer_id,source_id,occurred_on,kind,amount,currency="USD")=>({customer_id,source_id,
  occurred_on,kind,amount,currency,verification:"caller_confirmed"});
const available=(product_id,state="available",observed_on=as_of)=>({product_id,name:"Supplied "+product_id,
  availability:{source_id:"catalog-"+product_id,state,observed_on,verification:"caller_verified"}});
const run=(index,a)=>executeCrmCustomerRetention(CRM_CUSTOMER_RETENTION_NAMES[index],a);
const risk=a=>run(0,a).result,offers=a=>run(1,a).result,cohorts=a=>run(2,a).result;
const resultCustomer=(r,id)=>r.customers.find(c=>c.customer_id===id);
const signal=(r,id,n)=>resultCustomer(r,id).signals.find(s=>s.signal===n);
const evaluation=(r,id,rule)=>resultCustomer(r,id).evaluations.find(e=>e.rule_id===rule);
const sha=b=>createHash("sha256").update(b).digest("hex");
function artifact(r){
  const {artifact:a,delivery}=r.export,bytes=Buffer.from(a.content,"base64");
  assert.equal(bytes.length,a.bytes);assert.equal(sha(bytes),a.sha256);
  assert.equal(delivery.write_performed,false);return {a,bytes,delivery};
}

const riskInput={as_of,customers:[
  customer("A","2026-11-01",["usage","support","renewals"]),
  customer("B","2026-11-01"),
  customer("C","2026-12-06",["usage"]),
  customer("D","2026-11-01",["usage","support","renewals"])],
  usage:[usage("A","use-a","2026-11-25"),usage("A","future-use","2026-12-08"),usage("B","use-b","2026-11-25"),usage("D","use-d",as_of)],
  support:[
    {source_id:"case-a",customer_id:"A",case_id:"a",opened_on:"2026-12-01",observed_on:as_of,state:"open"},
    {source_id:"case-b",customer_id:"B",case_id:"b",opened_on:"2026-12-01",observed_on:"2026-12-02",state:"open"}],
  renewals:[
    {source_id:"renewal-a",customer_id:"A",renewal_id:"a",due_on:"2026-12-03",observed_on:as_of,state:"pending"},
    {source_id:"due-d",customer_id:"D",renewal_id:"d",due_on:"2026-12-10",observed_on:as_of,state:"pending"}],
  rules:{usage:{kinds:["lesson"],inactivity_days:7},support:{lookback_days:30,open_after_days:3},
    renewals:{lookback_days:30,overdue_grace_days:1,due_soon_days:5,flag_failed:true,flag_cancelled:true},
    signal_weights:[{signal:"usage_inactivity",weight:2},{signal:"support_open_duration",weight:3},{signal:"renewal_overdue",weight:4}]}};

const offerInput={as_of,customers:[customer("A","2026-11-01",["purchases"]),customer("B","2026-11-01"),
    {...customer("C","2026-11-01",["purchases"]),offer_eligibility:{source_id:"blocked-c",status:"blocked",observed_on:as_of}}],
  purchases:[paid("A","a-1","2026-11-15"),paid("B","b-1","2026-11-15"),paid("C","c-1","2026-11-15")],
  catalog:[available("base"),available("pro"),available("retired","unavailable"),available("stale","available","2026-11-15")],
  rules:{qualifying_purchase_states:["paid"],catalog_max_age_days:14,offer_rules:[
    {rule_id:"repeat",kind:"repeat_purchase",target_product_id:"base",target_policy:"allow_existing",
      min_days_since_last_source_purchase:14,priority:5},
    {rule_id:"upgrade",kind:"upsell",target_product_id:"pro",required_prior_product_ids:["base"],match:"all",
      target_policy:"must_not_have_purchased",priority:10},
    {rule_id:"retired",kind:"upsell",target_product_id:"retired",required_prior_product_ids:["base"],match:"all",
      target_policy:"must_not_have_purchased",priority:1},
    {rule_id:"stale",kind:"upsell",target_product_id:"stale",required_prior_product_ids:["base"],match:"all",
      target_policy:"must_not_have_purchased",priority:1}]}};

const cohortInput={as_of,customers:[
    customer("A","2026-12-01",["usage","purchases","money","costs"]),
    customer("B","2026-12-01",["usage","purchases","money","costs"]),
    customer("C","2026-12-01"),customer("D","2026-12-06"),{customer_id:"unknown-entry"}],
  usage:[usage("A","use-a1","2026-12-02"),usage("A","use-a2","2026-12-05"),usage("C","use-c1","2026-12-02")],
  purchases:[paid("A","a1","2026-12-01"),paid("A","a2","2026-12-04"),paid("B","b1","2026-12-02")],
  money_events:[
    money("A","cash-a","2026-12-01","payment","100"),money("A","refund-a","2026-12-04","refund","20"),
    money("A","cost-a","2026-12-05","direct_cost","30"),
    money("B","cash-b","2026-12-02","payment","40"),money("B","cost-b","2026-12-03","direct_cost","10"),
    money("B","cash-eur","2026-12-02","payment","50","EUR"),money("B","cost-eur","2026-12-03","direct_cost","5","EUR"),
    money("C","partial-c","2026-12-01","payment","200"),money("D","censored-d","2026-12-06","payment","999"),
    money("A","outside-window","2026-12-07","refund","999"),money("A","future-cash","2026-12-08","payment","999")],
  rules:{cohort_window:{from:"2026-12-01",through:as_of},cohort_grain:"month",period_days:3,period_count:2,
    retention_basis:"usage",usage_kinds:["lesson"],qualifying_purchase_states:["paid"],
    ltv_horizon_days:6,ltv_currencies:["usd","EUR"],cost_basis:"recorded_direct_costs",
    population_coverage:{source_id:"population",from:"2026-12-01",through:as_of,complete:true}}};

test("three exact F-IDs, the existing CRM skill and read-only input",()=>{
  assert.deepEqual(CRM_CUSTOMER_RETENTION_NAMES,["crm_customer_retention_risk","crm_repeat_purchase_suggestions","crm_cohort_retention_ltv"]);
  assert.deepEqual(Object.values(CRM_CUSTOMER_RETENTION_REQUIREMENTS).flat(),["F346","F347","F348"]);
  assert.equal(CRM_CUSTOMER_RETENTION_SKILL.tool_prefix,"crm_");
  for(const d of CRM_CUSTOMER_RETENTION_DESCRIPTORS){
    assert.equal(d.inputSchema.additionalProperties,false);assert.equal(d.annotations.readOnlyHint,true);
    assert.equal(d.annotations.openWorldHint,false);
    for(const k of ["provider","account","path","token","command","send","contact","purchase","fx_rate","churn_probability"])
      assert.equal(Object.hasOwn(d.inputSchema.properties,k),false);
  }
  assert.throws(()=>risk({...riskInput,account:"no"}),/crm_retention_unknown_argument/);
});
test("observed risk separates dated signals from partial and too-short history",()=>{
  const r=risk(riskInput);
  assert.equal(r.provider_status,"not_configured");
  const a=resultCustomer(r,"A"),b=resultCustomer(r,"B");
  assert.deepEqual(a.observed_signal_ids,["usage_inactivity","support_open_duration","renewal_overdue"]);
  assert.equal(a.score.observed_score,9);assert.equal(a.score.basis,"caller_weighted_signal_score_not_probability");
  assert.equal(a.score.complete,true);
  assert.ok(signal(r,"A","usage_inactivity").source_ids.includes("use-a"));
  assert.ok(signal(r,"A","support_open_duration").source_ids.includes("case-a"));
  assert.ok(signal(r,"A","renewal_overdue").source_ids.includes("renewal-a"));
  assert.deepEqual(r.future_dated_source_ids.usage,["future-use"]);
  assert.equal(b.score.observed_score,0);assert.equal(b.score.complete,false);
  assert.equal(signal(r,"B","usage_inactivity").status,"possible_signal");
  assert.equal(signal(r,"B","support_open_duration").status,"possible_signal");
  assert.equal(signal(r,"C","usage_inactivity").status,"not_yet_observable");
  assert.equal(signal(r,"D","usage_inactivity").status,"not_observed");
  assert.equal(signal(r,"D","renewal_due_soon").status,"observed_signal");
  assert.equal(resultCustomer(r,"D").observed_signal_ids.length,0);
});
test("omitted domain, unobserved state and invalid completion remain missing",()=>{
  const base={as_of,customers:[riskInput.customers[0]],rules:riskInput.rules};
  assert.equal(signal(risk(base),"A","usage_inactivity").status,"not_configured");
  assert.equal(signal(risk({...base,usage:[]}),"A","usage_inactivity").status,"observed_signal");
  const unresolved=risk({...base,renewals:[{source_id:"incomplete-renewal",customer_id:"A",renewal_id:"r",due_on:"2026-12-01",state:"renewed",observed_on:as_of}]});
  assert.equal(signal(unresolved,"A","renewal_overdue").status,"unknown");
  assert.ok(signal(unresolved,"A","renewal_overdue").source_ids.includes("incomplete-renewal"));
});
test("actual prior purchase and supplied current availability support only eligible suggestions",()=>{
  const r=offers(offerInput);
  assert.equal(r.suggestion_count,2);
  assert.deepEqual(resultCustomer(r,"A").suggestions.map(x=>x.rule_id),["upgrade","repeat"]);
  const up=evaluation(r,"A","upgrade");
  assert.equal(up.availability.independently_verified,false);
  assert.deepEqual(up.source_purchase_ids,["a-1"]);
  for(const id of ["payment-a-1","record-a-1","catalog-pro","coverage-A-purchases"])
    assert.ok(up.source_ids.includes(id));
  assert.equal(up.execution,"suggestion_only_not_contacted_or_purchased");
  assert.equal(evaluation(r,"B","upgrade").status,"insufficient_evidence");
  assert.equal(evaluation(r,"B","repeat").status,"insufficient_evidence");
  assert.equal(evaluation(r,"A","retired").status,"not_eligible_on_supplied_rules");
  assert.equal(evaluation(r,"A","stale").status,"insufficient_evidence");
  assert.equal(evaluation(r,"C","upgrade").status,"not_eligible_on_supplied_rules");
});
test("missing mapping, payment evidence and unavailable input never prove eligibility",()=>{
  const missing=structuredClone(offerInput);
  missing.purchases.push(paid("A","unmapped","2026-11-16",[]));
  assert.equal(evaluation(offers(missing),"A","upgrade").status,"insufficient_evidence");
  delete missing.purchases[0].payment_source_id;
  assert.equal(evaluation(offers(missing),"A","repeat").status,"insufficient_evidence");
  const {catalog,...withoutCatalog}=offerInput;
  assert.equal(offers(withoutCatalog).status,"not_configured");
});
test("historical age-aligned cohort with complete/partial evidence and right-censoring",()=>{
  const r=cohorts(cohortInput),c=r.cohorts[0],p=c.buckets[0].retention,q=c.buckets[1].retention;
  assert.equal(r.status,"historical_cohort_analysis_only");
  assert.equal(r.cohort_population_status,"supplied_sample_only");
  assert.deepEqual(r.missing_cohort_evidence_customer_ids,["unknown-entry"]);
  assert.equal(c.cohort_key,"2026-12");
  assert.deepEqual(p.complete_case_customer_ids,["A","B"]);
  assert.deepEqual(p.positive_complete_customer_ids,["A"]);
  assert.deepEqual(p.positive_partial_customer_ids,["C"]);
  assert.deepEqual(p.right_censored_customer_ids,["D"]);
  assert.deepEqual(p.complete_case_rate,{numerator:1,denominator:2,fraction_display_truncated:"0.5"});
  assert.equal(p.supplied_mature_population_bounds.lower.numerator,2);
  assert.equal(p.supplied_mature_population_bounds.upper.numerator,2);
  assert.deepEqual(q.unknown_mature_customer_ids,["C"]);
  assert.equal(q.supplied_mature_population_bounds.lower.numerator,1);
  assert.equal(q.supplied_mature_population_bounds.upper.numerator,2);
  const repeat=c.buckets[1].cumulative_repeat_purchase;
  assert.deepEqual(repeat.positive_complete_customer_ids,["A"]);
  assert.equal(repeat.complete_case_rate.fraction_display_truncated,"0.5");
  assert.ok(repeat.customer_windows.find(w=>w.customer_id==="A").source_ids.includes("payment-a2"));
});
test("fixed-horizon cash LTV, direct contribution and mixed currencies stay separate",()=>{
  const r=cohorts(cohortInput),l=r.cohorts[0].historical_ltv;
  assert.equal(r.future_ltv_projected,false);assert.equal(l.future_ltv_projected,false);
  assert.deepEqual(l.financial_complete_customer_ids,["A","B"]);
  assert.deepEqual(l.cost_and_financial_complete_customer_ids,["A","B"]);
  assert.equal(l.right_censored_customers[0].customer_id,"D");
  const u=l.currencies.find(c=>c.currency==="USD"),e=l.currencies.find(c=>c.currency==="EUR");
  assert.equal(u.known_net_on_matured_records,"320");
  assert.equal(u.complete_case_net_revenue_total,"120");
  assert.equal(u.observed_net_ltv_per_complete_customer.amount_display_truncated,"60");
  assert.equal(u.observed_direct_contribution_ltv_per_complete_customer.amount_display_truncated,"40");
  assert.equal(e.observed_net_ltv_per_complete_customer.amount_display_truncated,"25");
  assert.equal(e.observed_direct_contribution_ltv_per_complete_customer.amount_display_truncated,"22.5");
  const a=l.customer_windows.find(c=>c.customer_id==="A");
  assert.ok(a.money_source_ids.includes("refund-a"));
  assert.ok(!a.money_source_ids.includes("outside-window"));
  assert.ok(!a.money_source_ids.includes("future-cash"));
  assert.deepEqual(r.future_dated_source_ids.money_events,["future-cash"]);
});
test("unknown amounts/costs, contradictory link and empty incomplete money are not zero",()=>{
  const input=structuredClone(cohortInput);
  input.money_events.push({...money("A","missing-a","2026-12-05","payment",null),purchase_id:"b1"});
  input.money_events.push(money("B","missing-cost","2026-12-05","direct_cost",null));
  const r=cohorts(input),l=r.cohorts[0].historical_ltv;
  assert.deepEqual(r.conflicting_purchase_customer_link_source_ids,["missing-a"]);
  assert.deepEqual(l.financial_complete_customer_ids,["B"]);
  assert.deepEqual(l.cost_and_financial_complete_customer_ids,[]);
  assert.equal(l.currencies[0].observed_direct_contribution_ltv_per_complete_customer,null);
  assert.ok(l.customer_windows.find(c=>c.customer_id==="A").unknown_money_source_ids.includes("missing-a"));
  const onlyPartial={...cohortInput,customers:[cohortInput.customers[2]],money_events:[]};
  assert.equal(cohorts(onlyPartial).cohorts[0].historical_ltv.currencies[0].known_net_on_matured_records,null);
  const netOnly={...cohortInput,rules:{...cohortInput.rules,cost_basis:"net_revenue_only"}};
  assert.equal(cohorts(netOnly).cohorts[0].historical_ltv.currencies[0].observed_direct_contribution_ltv_per_complete_customer,null);
});
test("explicit dates and unique identities prevent fabricated or double counted records",()=>{
  assert.throws(()=>risk({...riskInput,as_of:"2026-02-30"}),/crm_retention_invalid_date/);
  assert.throws(()=>offers({...offerInput,purchases:[offerInput.purchases[0],offerInput.purchases[0]]}),/crm_retention_duplicate_record/);
  assert.throws(()=>cohorts({...cohortInput,rules:{...cohortInput.rules,ltv_currencies:["usd","USD"]}}),/crm_retention_duplicate_record/);
});
test("editable JSON and CSV preserve source records and reproducible results",()=>{
  const r=run(2,{...cohortInput,export_format:"json"}),document=JSON.parse(artifact(r.result).bytes.toString());
  assert.deepEqual(document.input,cohortInput);
  assert.equal(document.input_sha256,r.input_sha256);
  assert.equal(run(2,document.input).input_sha256,r.input_sha256);
  assert.deepEqual(run(2,document.input).result,document.result);
  document.input.money_events[0].amount="110";
  assert.equal(cohorts(document.input).cohorts[0].historical_ltv.currencies[0].observed_net_ltv_per_complete_customer.amount_display_truncated,"65");
  const csv=artifact(cohorts({...cohortInput,export_format:"csv"})).bytes.toString();
  for(const token of ["input_money_events","retention_customer_window","ltv_summary","refund-a","coverage-A-money"])
    assert.ok(csv.includes(token),token);
  assert.equal(artifact(offers({...offerInput,export_format:"json"})).delivery.tool,"files_write");
});

function zFixture(){
  const n=(type,extra={})=>{
    const r={type,...extra};for(const k of ["min","max","regex","strict","optional","int"])r[k]=(...args)=>{r[k+"_value"]=args.length?args[0]:true;return r;};return r;
  };
  return {object:shape=>n("object",{shape}),array:item=>n("array",{item}),
    string:()=>n("string"),number:()=>n("number"),boolean:()=>n("boolean"),enum:values=>n("enum",{values}),
    union:choices=>n("union",{choices}),null:()=>n("null")};
}
test("same registrar in both existing admission-wrapper fixtures",async()=>{
  const z=process.env.LUCH_ZOD_REFERENCE?(await import(pathToFileURL(process.env.LUCH_ZOD_REFERENCE))).z:zFixture();
  const jsonText=value=>({content:[{type:"text",text:JSON.stringify(value)}]});
  for(const port of [9253,9254]){
    const handlers=new Map(),disabled=new Set(CRM_CUSTOMER_RETENTION_NAMES);
    const s={registerTool(name,options,handler){handlers.set(name,{options,handler:args=>
      disabled.has(name)?Promise.resolve({isError:true,content:[{type:"text",text:"existing_not_authorized"}]}):handler(args)});}};
    registerCrmCustomerRetentionPort(s,{z,jsonText,appToolMeta:{fixture:true}});
    assert.deepEqual([...handlers.keys()],CRM_CUSTOMER_RETENTION_NAMES);
    for(const [i,input] of [riskInput,offerInput,cohortInput].entries()){
      const {handler}=handlers.get(CRM_CUSTOMER_RETENTION_NAMES[i]);
      assert.equal((await handler(input)).isError,true);
      disabled.delete(CRM_CUSTOMER_RETENTION_NAMES[i]);
      const r=await handler(input);
      assert.equal(r.isError,undefined,String(port));
      assert.deepEqual(JSON.parse(r.content[0].text),run(i,input));
      assert.equal((await handler({...input,token:"no"})).isError,true);
    }
  }
});
test("unchanged common file provider local create/readback with exact export bytes",{skip:!process.env.LUCH_FILES_PROVIDER_REFERENCE},async()=>{
  const ref=await import(pathToFileURL(process.env.LUCH_FILES_PROVIDER_REFERENCE));
  const {a,delivery}=artifact(cohorts({...cohortInput,export_format:"csv"}));
  const dir=await mkdtemp(join(tmpdir(),"luch-e5-fixture-")),path=join(dir,a.file_name);
  try{
    const written=await ref.executeFiles("files_write",{...delivery.arguments,path,content:a.content});
    assert.equal(written.result.sha256,a.sha256);
    const read=await ref.executeFiles("files_read",{operation:"read",path,encoding:"base64"});
    assert.equal(read.result.data,a.content);assert.equal(read.result.sha256,a.sha256);assert.equal(read.result.truncated,false);
  }finally{await unlink(path).catch(()=>{});await rmdir(dir);}
});
