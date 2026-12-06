import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtemp,unlink,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {CRM_QUOTE_NAMES,CRM_QUOTE_DESCRIPTORS,CRM_QUOTE_REQUIREMENTS,CRM_QUOTE_SKILL,
  executeCrmQuote,registerCrmQuotePort} from "../app/core_crm_quote.mjs";

const sha=b=>createHash("sha256").update(b).digest("hex");
const as_of="2026-12-07",expires_on="2026-12-20";
const evidence=source_id=>({source_id,verification:"caller_verified",observed_on:"2026-12-05"});
const validity={from:"2026-12-01",through:"2026-12-31"};
const rounding={currency:"USD",decimal_places:2,mode:"half_up",scope:"per_line"};
const netCost=(unit_amount,currency="USD")=>({unit_amount,currency,basis:"net_excluding_tax"});
const baseItem={item_id:"consulting",name:"Consulting",unit:"hour",features:["advice"],attributes:[{key:"tier",value:"professional"}],
  requires_item_ids:["setup"],quantity_rules:{min:"1",max:"10",step:"0.5"},discountable:true,prices:[
    {price_id:"current",amount:"100",currency:"USD",validity,evidence:evidence("price-100"),tax:{mode:"exclusive",rate:"0.2"},cost:netCost("50")},
    {price_id:"old",amount:"80",currency:"USD",validity:{from:"2026-11-01",through:"2026-11-30"},tax:{mode:"exclusive",rate:"0.2"},cost:netCost("50")}
  ]};
const setupItem={item_id:"setup",name:"Setup",unit:"service",features:["setup"],prices:[
  {price_id:"setup-current",amount:"120",currency:"USD",validity,tax:{mode:"inclusive",rate:"0.2"},cost:netCost("70")}
]};
const lines=[
  {line_id:"line-1",required_features:["advice"],required_attributes:[{key:"tier",value:"professional"}],
    quantity:"2.5",discount:{kind:"fraction",value:"0.1"},authorization_id:"approval-1"},
  {line_id:"line-2",item_id:"setup",quantity:"1"}
];
const policy={policy_id:"discount-policy",evidence:evidence("discount-policy-source"),
  validity:{from:"2026-12-01",through:"2026-12-28"},allowed:true,scope:"all_items",max_fraction:"0.15",
  authority_mode:"approval_above_fraction",approval_above_fraction:"0.05",
  item_limits:[{item_id:"consulting",allowed:true,max_fraction:"0.12"}]};
const margin={policy_id:"margin-policy",evidence:evidence("margin-policy-source"),validity,
  minimum_fraction:"0.30",scope:"both"};
const rules={currency_rounding:[rounding],evidence_max_age_days:30,discount_policy:policy,margin_policy:margin};
const approval={authorization_id:"approval-1",requester_ref:"operator-1",quote_id:"fixture-quote",
  evidence:evidence("approval-source"),validity:{from:"2026-12-01",through:"2026-12-25"},
  scope:"listed_items",item_ids:["consulting"],max_fraction:"0.12"};
const body=[
  "Offer {{quote.id}}", "Date {{quote.as_of}}", "Valid through {{quote.expires_on}}",
  "Seller: {{seller.legal_name}} / {{seller.tax_id}}", "Buyer: {{buyer.legal_name}}",
  "{{quote.lines}}", "Gross total: {{totals.gross}} {{quote.currency}}",
  "Net: {{totals.net}}, tax: {{totals.tax}}", "Delivery: {{custom.delivery}}"
].join("\n");
const template={template_id:"template-1",version:"v1",kind:"commercial_quote",body,expected_sha256:sha(Buffer.from(body)),
  evidence:evidence("template-source"),validity,required_fields:["seller.legal_name","seller.tax_id","buyer.legal_name","quote.lines","totals.gross"]};
const requisites=[
  {role:"seller",record_id:"seller-1",evidence:evidence("seller-source"),fields:[{key:"legal_name",value:"Fixture Seller"},{key:"tax_id",value:"fixture-tax-id"}]},
  {role:"buyer",record_id:"buyer-1",evidence:evidence("buyer-source"),fields:[{key:"legal_name",value:"Fixture Buyer"}]}
];
const input={quote_id:"fixture-quote",as_of,expires_on,currency:"usd",requester_ref:"operator-1",
  catalog:{catalog_id:"cat-1",evidence:evidence("catalog-source"),items:[baseItem,setupItem]},
  lines,rules,authorization_records:[approval],template,requisites,
  quote_fields:[{key:"delivery",value:"As supplied by the owner",evidence:evidence("delivery-source")}]};
const op=(name,args)=>executeCrmQuote(name,args).result;
const calculate=args=>op("crm_quote_calculate",args);
const policyCheck=args=>op("crm_quote_policy_check",args);
const draft=args=>op("crm_quote_draft",args);
const line=(r,id)=>r.lines.find(l=>l.line_id===id);
const total=(r,c="USD")=>r.currency_totals.find(t=>t.currency===c);
function artifact(r){
  const {artifact:a,delivery}=r.export,bytes=Buffer.from(a.content,"base64");
  assert.equal(bytes.length,a.bytes);assert.equal(sha(bytes),a.sha256);
  assert.equal(delivery.write_performed,false);return {a,bytes,delivery};
}

test("three exact F-ID operations use the existing CRM skill and read-only input",()=>{
  assert.deepEqual(CRM_QUOTE_NAMES,["crm_quote_calculate","crm_quote_policy_check","crm_quote_draft"]);
  assert.deepEqual([...new Set(Object.values(CRM_QUOTE_REQUIREMENTS).flat())].sort(),["F339","F340","F341"]);
  assert.equal(CRM_QUOTE_SKILL.tool_prefix,"crm_");
  for(const d of CRM_QUOTE_DESCRIPTORS){
    assert.equal(d.inputSchema.additionalProperties,false);assert.equal(d.annotations.openWorldHint,false);
    assert.equal(d.annotations.readOnlyHint,true);
    for(const k of ["provider","account","path","token","command","signature","send","fx_rate"])
      assert.equal(Object.hasOwn(d.inputSchema.properties,k),false);
  }
  assert.throws(()=>calculate({...input,account:"no"}),/crm_quote_unknown_argument/);
});

test("verified-supplied catalog configuration and exact mixed-tax line arithmetic",()=>{
  const r=calculate(input),a=line(r,"line-1"),b=line(r,"line-2"),t=total(r);
  assert.equal(r.provider_status,"not_configured");assert.equal(r.single_currency_price_ready,true);
  assert.equal(r.quote_currency,"USD");assert.equal(a.item_id,"consulting");assert.equal(a.price_id,"current");
  assert.equal(a.configuration_basis,"unique_exact_supplied_configuration_match");
  assert.equal(a.price_selection_basis,"unique_current_caller_verified_price");
  assert.deepEqual([a.list_basis_amount,a.discount_amount,a.calculated_net,a.calculated_tax,a.calculated_gross],["250.00","25.00","225.00","45.00","270.00"]);
  assert.deepEqual([b.calculated_net,b.calculated_tax,b.calculated_gross],["100.00","20.00","120.00"]);
  assert.equal(a.price_source.source_id,"price-100");assert.equal(a.price_source.independent_verification,false);
  assert.deepEqual([t.quoted_net_on_verified_supplied_records,t.quoted_tax_on_verified_supplied_records,t.quoted_gross_on_verified_supplied_records],["325.00","65.00","390.00"]);
  assert.equal(t.known_calculated_net_direct_cost,"195.00");
  assert.equal(t.margin_check.margin_fraction.fraction_display_truncated,"0.400000");
  assert.equal(r.policy_status,"matches_supplied_rules_not_live_authority");
  assert.equal(r.expiry.maximum_known_expires_on,"2026-12-25");
  assert.equal(r.expiry.status,"within_supplied_validity");
  const result=executeCrmQuote("crm_quote_calculate",input);
  assert.deepEqual(result,executeCrmQuote("crm_quote_calculate",Object.fromEntries(Object.entries(input).reverse())));
});

test("configuration dependencies, quantity and ambiguous records never choose arbitrarily",()=>{
  const missing=calculate({...input,lines:[lines[0]]});
  assert.ok(line(missing,"line-1").issues.some(i=>i.code==="required_catalog_item_missing:setup"));
  assert.equal(missing.single_currency_price_ready,false);
  const badQty=calculate({...input,lines:[{...lines[0],quantity:"2.3"},lines[1]]});
  assert.ok(line(badQty,"line-1").issues.some(i=>i.code==="quantity_not_multiple_of_catalog_step"));
  const ambiguous=calculate({...input,catalog:{...input.catalog,items:[...input.catalog.items,{...baseItem,item_id:"another"}]}});
  assert.equal(line(ambiguous,"line-1").item_id,null);
  assert.deepEqual(line(ambiguous,"line-1").candidate_item_ids,["another","consulting"]);
  const samePrice=calculate({...input,catalog:{...input.catalog,items:[{...baseItem,prices:[baseItem.prices[0],{...baseItem.prices[0],price_id:"second"}]},setupItem]}});
  assert.equal(line(samePrice,"line-1").price_id,null);
  assert.ok(line(samePrice,"line-1").issues.some(i=>i.code==="ambiguous_price_selection"));
});

test("discount policy and approval are exact supplied checks, not authority grants",()=>{
  const r=policyCheck(input),a=line(r,"line-1");
  assert.equal(a.discount_check.status,"matches_supplied_discount_rules_not_live_authority");
  assert.equal(a.discount_check.approval_required_on_supplied_rule,true);
  assert.equal(a.discount_check.approval.status,"supplied_approval_record_matches_not_live_authority");
  const missing=policyCheck({...input,authorization_records:[]});
  assert.equal(line(missing,"line-1").discount_check.status,"incomplete_supplied_discount_evidence");
  const wrong=policyCheck({...input,requester_ref:"another-operator"});
  assert.equal(line(wrong,"line-1").discount_check.status,"rejected_by_supplied_discount_rule");
  const high=policyCheck({...input,lines:[{...lines[0],discount:{kind:"fraction",value:"0.20"}},lines[1]]});
  assert.ok(line(high,"line-1").discount_check.issues.some(i=>i.code==="discount_exceeds_supplied_policy_maximum"));
  assert.equal(high.policy_status,"rejected_by_supplied_rules");
  const fixed=calculate({...input,lines:[{...lines[0],discount:{kind:"fixed_line_amount",value:"25.00",currency:"USD"}},lines[1]]});
  assert.equal(line(fixed,"line-1").calculated_gross,"270.00");
  const wrongCurrency=calculate({...input,lines:[{...lines[0],discount:{kind:"fixed_line_amount",value:"25",currency:"EUR"}},lines[1]]});
  assert.ok(line(wrongCurrency,"line-1").issues.some(i=>i.code==="fixed_discount_currency_mismatch"));
  const noPolicy=policyCheck({...input,rules:{...rules,discount_policy:null}});
  assert.equal(line(noPolicy,"line-1").discount_check.status,"incomplete_supplied_discount_evidence");
});

test("minimum direct net-cost margin uses exact ratios, unknown cost is not zero",()=>{
  const r=policyCheck(input),a=line(r,"line-1"),b=line(r,"line-2");
  assert.equal(a.margin_check.status,"meets_supplied_minimum_margin");
  assert.equal(b.margin_check.margin_fraction.fraction_display_truncated,"0.300000");
  const expensive={...setupItem,prices:[{...setupItem.prices[0],cost:netCost("90")}]};
  const low=policyCheck({...input,catalog:{...input.catalog,items:[baseItem,expensive]}});
  assert.equal(line(low,"line-2").margin_check.status,"rejected_by_supplied_margin_rule");
  assert.equal(low.policy_status,"rejected_by_supplied_rules");
  const unknown=policyCheck({...input,catalog:{...input.catalog,items:[{...setupItem,prices:[{...setupItem.prices[0],cost:null}]}]},lines:[lines[1]]});
  assert.equal(line(unknown,"line-2").calculated_net_direct_cost,null);
  assert.equal(total(unknown).known_calculated_net_direct_cost,null);
  assert.equal(line(unknown,"line-2").margin_check.status,"incomplete_supplied_margin_evidence");
  const unallocated=policyCheck({...input,lines:[{line_id:"bad",item_id:"absent",quantity:1}],
    rules:{...rules,margin_policy:{...margin,scope:"quote_total"}}});
  assert.equal(unallocated.policy_status,"incomplete_supplied_policy_evidence");
});

test("tax and rounding are explicit; missing tax is not invented zero, mixed currencies stay separate",()=>{
  const noTax={...setupItem,prices:[{...setupItem.prices[0],tax:{mode:"exclusive"}}]};
  const missing=calculate({...input,catalog:{...input.catalog,items:[noTax]},lines:[lines[1]]});
  assert.equal(line(missing,"line-2").calculated_net,"120.00");
  assert.equal(line(missing,"line-2").calculated_tax,null);
  assert.equal(total(missing).known_calculated_tax,null);
  assert.equal(total(missing).complete_calculated_gross,null);
  const roundedItem={...setupItem,prices:[{...setupItem.prices[0],amount:"1.005",tax:{mode:"exempt"},cost:netCost("0")}]};
  const rounded={...input,catalog:{...input.catalog,items:[roundedItem]},lines:[lines[1]],rules:{...rules,currency_rounding:[{...rounding,mode:"half_even"}]}};
  assert.equal(line(calculate(rounded),"line-2").calculated_gross,"1.00");
  assert.equal(line(calculate({...rounded,rules:{...rules,currency_rounding:[rounding]}}),"line-2").calculated_gross,"1.01");
  const noRound=calculate({...rounded,rules:{...rules,currency_rounding:[]}});
  assert.equal(line(noRound,"line-2").calculated_gross,null);
  assert.ok(line(noRound,"line-2").list_basis_exact);
  const euro={...setupItem,prices:[{...setupItem.prices[0],currency:"EUR",cost:netCost("70","EUR")}]};
  const mixed=calculate({...input,currency:null,catalog:{...input.catalog,items:[baseItem,euro]},
    rules:{...rules,currency_rounding:[rounding,{...rounding,currency:"EUR"}]}});
  assert.deepEqual(mixed.selected_currency_codes,["EUR","USD"]);
  assert.equal(mixed.single_currency_price_ready,false);
  assert.equal(total(mixed,"USD").known_calculated_gross,"270.00");
  assert.equal(total(mixed,"EUR").known_calculated_gross,"120.00");
  assert.equal(Object.hasOwn(mixed,"total"),false);
});

test("expiry and evidence conflicts remain conditional instead of current quote totals",()=>{
  const expired=calculate({...input,lines:[{...lines[0],price_id:"old"},lines[1]]});
  assert.equal(line(expired,"line-1").price_source.validity_status,"expired");
  assert.equal(line(expired,"line-1").price_ready_on_supplied_records,false);
  assert.equal(total(expired).quoted_gross_on_verified_supplied_records,null);
  const long=draft({...input,expires_on:"2026-12-27"});
  assert.equal(long.expiry.status,"conflicting_expiry");
  assert.equal(long.draft.status,"draft_has_conflicting_supplied_evidence");
  const noExpiry=draft({...input,expires_on:null});
  assert.equal(noExpiry.expiry.status,"expiry_evidence_incomplete");
  assert.equal(noExpiry.draft.status,"incomplete_draft");
  const futureEvidence={...baseItem,prices:[{...baseItem.prices[0],evidence:{...evidence("future"),observed_on:"2026-12-08"}}]};
  const unknown=calculate({...input,catalog:{...input.catalog,items:[futureEvidence,setupItem]}});
  assert.equal(line(unknown,"line-1").price_ready_on_supplied_records,false);
  assert.ok(line(unknown,"line-1").issues.some(i=>i.code==="price_observation_after_as_of"));
});

test("verified supplied template/requisite values render exact draft, missing evidence is explicit",()=>{
  const r=draft(input),d=r.draft;
  assert.equal(d.status,"complete_draft_on_supplied_records_not_dispatched");
  assert.equal(d.draft_only,true);assert.equal(d.dispatch_performed,false);
  assert.equal(d.signature_performed,false);assert.equal(d.legal_execution_performed,false);
  assert.equal(d.template.integrity_status,"matches_supplied_exact_sha256");
  assert.equal(d.template.body_sha256,sha(Buffer.from(body)));
  assert.ok(d.rendered_body.includes("Seller: Fixture Seller / fixture-tax-id"));
  assert.ok(d.rendered_body.includes("Buyer: Fixture Buyer"));
  assert.ok(d.rendered_body.includes("Gross total: 390.00 USD"));
  assert.deepEqual(d.unresolved_placeholders,[]);
  const unverified=draft({...input,requisites:[requisites[0],{...requisites[1],evidence:{source_id:"buyer-unverified",verification:"unverified",observed_on:as_of}}]});
  assert.equal(unverified.draft.status,"incomplete_draft");
  assert.ok(unverified.draft.rendered_body.includes("{{buyer.legal_name}}"));
  const wrongHash=draft({...input,template:{...template,expected_sha256:"0".repeat(64)}});
  assert.equal(wrongHash.draft.rendered_body,null);
  assert.equal(wrongHash.draft.status,"draft_has_conflicting_supplied_evidence");
  assert.equal(draft({...input,template:null}).draft.rendered_body,null);
  const badDiscount=draft({...input,requester_ref:"wrong"});
  assert.equal(badDiscount.draft.status,"draft_has_conflicting_supplied_evidence");
});

test("source identities, decimal precision and date bounds reject invalid supplied records",()=>{
  assert.throws(()=>calculate({...input,as_of:"2026-02-31"}),/crm_quote_invalid_date/);
  assert.throws(()=>calculate({...input,lines:[lines[0],lines[0]]}),/crm_quote_duplicate_record/);
  assert.throws(()=>calculate({...input,lines:[{...lines[0],quantity:0.0000001},lines[1]]}),/crm_quote_decimal_precision/);
});

test("editable JSON/CSV/Markdown draft bytes preserve sources and calculated amounts",()=>{
  const r=draft({...input,export_format:"json"}),document=JSON.parse(artifact(r).bytes.toString());
  assert.deepEqual(document.input,input);
  assert.equal(document.result.draft.status,"complete_draft_on_supplied_records_not_dispatched");
  document.input.lines[0].quantity="3";
  assert.equal(total(draft(document.input)).quoted_gross_on_verified_supplied_records,"444.00");
  const csv=artifact(draft({...input,export_format:"csv"})).bytes.toString();
  assert.ok(csv.includes('"input_catalog_item"')&&csv.includes('"calculated_line"')&&csv.includes('"price-100"'));
  const md=artifact(draft({...input,export_format:"markdown"})).bytes.toString();
  assert.ok(md.startsWith("# DRAFT — not dispatched or signed")&&md.includes("Gross total: 390.00 USD"));
  assert.equal(artifact(draft({...input,export_format:"markdown"})).bytes.toString(),md);
});

function zFixture(){
  const n=(type,extra={})=>{
    const r={type,...extra};for(const k of ["min","max","regex","strict","optional","int"])r[k]=(...args)=>{r[k+"_value"]=args.length?args[0]:true;return r;};return r;
  };
  return {object:shape=>n("object",{shape}),array:item=>n("array",{item}),
    string:()=>n("string"),number:()=>n("number"),boolean:()=>n("boolean"),enum:values=>n("enum",{values}),
    union:choices=>n("union",{choices}),null:()=>n("null")};
}
test("one registrar composes after the existing wrapped registrar in both port fixtures",async()=>{
  const z=process.env.LUCH_ZOD_REFERENCE?(await import(pathToFileURL(process.env.LUCH_ZOD_REFERENCE))).z:zFixture();
  const jsonText=value=>({content:[{type:"text",text:JSON.stringify(value)}]});
  for(const port of [9253,9254]){
    const handlers=new Map(),disabled=new Set(CRM_QUOTE_NAMES);
    const s={registerTool(name,options,handler){handlers.set(name,{options,handler:args=>
      disabled.has(name)?Promise.resolve({isError:true,content:[{type:"text",text:"existing_not_authorized"}]}):handler(args)});}};
    registerCrmQuotePort(s,{z,jsonText,appToolMeta:{fixture:true}});
    assert.deepEqual([...handlers.keys()],CRM_QUOTE_NAMES);
    assert.equal((await handlers.get("crm_quote_draft").handler(input)).isError,true);
    disabled.clear();
    const r=await handlers.get("crm_quote_draft").handler(input);
    assert.equal(total(JSON.parse(r.content[0].text).result).quoted_gross_on_verified_supplied_records,"390.00",String(port));
    assert.equal((await handlers.get("crm_quote_draft").handler({...input,token:"no"})).isError,true);
  }
});

test("existing exact files-provider creates and reads the draft bytes locally",{skip:!process.env.LUCH_FILES_PROVIDER_REFERENCE},async()=>{
  const ref=await import(pathToFileURL(process.env.LUCH_FILES_PROVIDER_REFERENCE));
  const {a,delivery}=artifact(draft({...input,export_format:"markdown"}));
  const dir=await mkdtemp(join(tmpdir(),"luch-e4-fixture-")),path=join(dir,a.file_name);
  try{
    const written=await ref.executeFiles("files_write",{...delivery.arguments,path,content:a.content});
    assert.equal(written.result.sha256,a.sha256);
    const read=await ref.executeFiles("files_read",{operation:"read",path,encoding:"base64"});
    assert.equal(read.result.data,a.content);assert.equal(read.result.sha256,a.sha256);assert.equal(read.result.truncated,false);
  }finally{await unlink(path).catch(()=>{});await rmdir(dir);}
});
