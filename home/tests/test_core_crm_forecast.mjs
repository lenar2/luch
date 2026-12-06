import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtemp,unlink,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {CRM_FORECAST_DESCRIPTORS,CRM_FORECAST_NAMES,CRM_FORECAST_REQUIREMENTS,CRM_FORECAST_SKILL,
  executeCrmForecast,registerCrmForecastPort} from "../app/core_crm_forecast.mjs";

const period={start_date:"2026-12-01",end_date:"2026-12-31",as_of:"2026-12-07"};
const input={period,deals:[
  {deal_id:"won-1",stage:"won",status:"won",amount:"1000.10",currency:"USD",close_date:"2026-12-02"},
  {deal_id:"d-1",stage:"proposal",status:"open",amount:"3000.20",currency:"usd",probability:0.6,close_date:"2026-12-15"},
  {deal_id:"d-2",stage:"qualified",amount:"1500.40",currency:"USD",close_date:"2026-12-20"},
  {deal_id:"eur-1",stage:"proposal",status:"open",amount:"2000",currency:"EUR",probability:"0.5",close_date:"2026-12-25"},
  {deal_id:"lost-1",stage:"lost",status:"lost",amount:"90000",currency:"USD",close_date:"2026-12-05"},
  {deal_id:"later-1",stage:"proposal",status:"open",amount:"99999",currency:"USD",probability:1,close_date:"2027-01-03"}
],stage_assumptions:[{stage:"qualified",status:"open",probability:"0.5"},{stage:"proposal",status:"open",probability:"0.4"}],
targets:[{target_id:"usd-target",currency:"USD",amount:"5000"},{target_id:"eur-target",currency:"EUR",amount:"3000"}],
scenarios:[{id:"low",stage_probabilities:[{stage:"proposal",probability:"0.2"},{stage:"qualified",probability:"0.3"}]},
  {id:"high",deal_probabilities:[{deal_id:"d-1",probability:"0.9"},{deal_id:"d-2",probability:"0.8"}]}]};
const op=(name,args)=>executeCrmForecast(name,args).result;
const forecast=args=>op("crm_revenue_forecast",args);
const risk=args=>op("crm_plan_risk",args);
const currency=(r,c)=>r.currencies.find(v=>v.currency===c);
const deal=(r,id)=>r.deals.find(d=>d.deal_id===id);
const sha=b=>createHash("sha256").update(b).digest("hex");
function artifact(r){
  const e=r.export,a=e.artifact,bytes=Buffer.from(a.content,"base64");
  assert.equal(bytes.length,a.bytes);assert.equal(sha(bytes),a.sha256);
  assert.equal(e.delivery.write_performed,false);
  assert.equal(e.delivery.readback_tool,"files_read");return {a,bytes,delivery:e.delivery};
}

test("two typed operations map F335–336 to the existing crm_ skill prefix",()=>{
  assert.deepEqual(CRM_FORECAST_NAMES,["crm_revenue_forecast","crm_plan_risk"]);
  assert.deepEqual([...new Set(Object.values(CRM_FORECAST_REQUIREMENTS).flat())].sort(),["F335","F336"]);
  assert.equal(CRM_FORECAST_SKILL.id,"luch-crm-intelligence");
  for(const d of CRM_FORECAST_DESCRIPTORS){
    assert.equal(d.inputSchema.additionalProperties,false);
    assert.equal(d.annotations.openWorldHint,false);
    assert.equal(d.annotations.readOnlyHint,true);
    for(const k of ["provider","token","account","path","subject","fx_rate","command"])
      assert.equal(Object.hasOwn(d.inputSchema.properties,k),false);
  }
  assert.throws(()=>risk({...input,account:"no"}),/crm_forecast_unknown_argument/);
});

test("dated exact weighted forecast, distinct currencies, supplied stage fallback and explicit scenarios",()=>{
  const r=forecast(input),usd=currency(r,"USD"),eur=currency(r,"EUR");
  assert.deepEqual(r.period,period);
  assert.equal(r.provider_status,"not_configured");assert.equal(r.currency_policy,"currency_buckets_only_no_fx_no_cross_currency_total");
  assert.deepEqual(r.currencies.map(c=>c.currency),["EUR","USD"]);
  assert.equal(usd.booked_amount,"1000.1");
  assert.equal(usd.eligible_open_amount,"4500.6");
  assert.equal(usd.weighted_total,"3550.42");
  assert.deepEqual(usd.range,{basis:"booked_only_vs_all_eligible_open_close_not_probability_estimates",
    known_floor:"1000.1",known_ceiling:"5500.7",complete:true,ceiling:"5500.7"});
  assert.equal(usd.structural_complete,true);
  assert.equal(deal(r,"d-1").probability_source,"deal");
  assert.equal(deal(r,"d-2").probability_source,"stage_assumption");
  assert.equal(deal(r,"d-2").weighted_contribution,"750.2");
  assert.equal(deal(r,"lost-1").disposition,"closed_lost");
  assert.equal(deal(r,"later-1").disposition,"outside_period");
  assert.deepEqual(usd.scenarios.map(v=>[v.id,v.weighted_total]),[["low","2050.26"],["high","4900.6"]]);
  assert.equal(usd.configured_scenario_range.min,"2050.26");
  assert.equal(usd.configured_scenario_range.max,"4900.6");
  assert.equal(eur.weighted_total,"1000");
  assert.equal(eur.range.known_ceiling,"2000");
  assert.equal(usd.by_stage.find(s=>s.stage==="qualified").known_weighted_total,"750.2");
  assert.equal(Object.hasOwn(r,"total"),false);
  const result=executeCrmForecast("crm_revenue_forecast",input);
  assert.deepEqual(result,executeCrmForecast("crm_revenue_forecast",Object.fromEntries(Object.entries(input).reverse())));
});

test("target gaps and material source deal dependencies are conditional and currency-specific",()=>{
  const r=risk(input),usd=currency(r,"USD").risk,eur=currency(r,"EUR").risk;
  assert.equal(usd.status,"at_risk_weighted_gap");
  assert.equal(usd.gap_at_booked,"3999.9");
  assert.equal(usd.gap_at_weighted,"1449.58");
  assert.equal(usd.gap_if_all_eligible_close,"0");
  assert.deepEqual(usd.material_deals.map(d=>d.deal_id),["d-1","d-2"]);
  assert.ok(usd.material_deals.every(d=>d.required_on_complete_supplied_pipeline));
  assert.equal(usd.material_deals[0].gap_if_deal_misses_at_known_ceiling,"2499.5");
  assert.equal(usd.scenario_gaps[0].gap_at_weighted,"2949.74");
  assert.equal(eur.status,"shortfall_even_if_all_eligible_close");
  assert.equal(eur.gap_if_all_eligible_close,"1000");
  const onTrack=currency(risk({...input,targets:[{target_id:"x",currency:"USD",amount:"3000"}]}),"USD").risk;
  assert.equal(onTrack.status,"weighted_on_track_not_guaranteed");
  assert.ok(onTrack.material_deals.some(d=>d.weighted_critical===true));
  assert.equal(currency(risk({...input,targets:[]}),"USD").risk.status,"not_configured");
});

test("missing probability is unknown, not zero; scenario assumption may explicitly fill it",()=>{
  const deals=[{deal_id:"unknown-p",stage:"open",status:"open",amount:"1000",currency:"USD",close_date:"2026-12-10"},
    {deal_id:"zero-p",status:"open",amount:"200",currency:"USD",probability:0,close_date:"2026-12-10"}];
  const r=risk({period,deals,targets:[{target_id:"t",currency:"USD",amount:"900"}],
    scenarios:[{id:"provided",deal_probabilities:[{deal_id:"unknown-p",probability:"0.75"}]}]});
  const c=currency(r,"USD");
  assert.equal(c.structural_complete,true);assert.equal(c.weighted_complete,false);
  assert.equal(c.weighted_total,null);assert.equal(c.known_weighted_total,"0");
  assert.equal(c.range.ceiling,"1200");
  assert.equal(c.probability_uncertainty.ceiling_if_unknown_probabilities_all_close,"1000");
  assert.deepEqual(c.missing_probability_deal_ids,["unknown-p"]);
  assert.equal(deal(r,"unknown-p").probability_used,null);
  assert.equal(deal(r,"zero-p").weighted_contribution,"0");
  assert.equal(c.risk.status,"missing_probability_risk");
  assert.equal(c.risk.gap_at_weighted,null);
  assert.equal(c.scenarios[0].weighted_total,"750");
  assert.equal(c.configured_scenario_range.complete,true);
});

test("unknown currency/amount/date and overdue open records do not become booked or known upper bounds",()=>{
  const deals=[
    {deal_id:"no-date",status:"open",amount:"1000",currency:"USD",probability:"0.5"},
    {deal_id:"no-amount",status:"open",currency:"USD",probability:0.6,close_date:"2026-12-10"},
    {deal_id:"no-currency",status:"open",amount:"1000",probability:0.7,close_date:"2026-12-12"},
    {deal_id:"overdue",status:"open",amount:"1000",currency:"USD",probability:"0.5",close_date:"2026-12-03"},
    {deal_id:"future-won",status:"won",amount:"500",currency:"EUR",close_date:"2026-12-10"},
    {deal_id:"qualified",stage:"qualified",amount:"100",currency:"EUR",probability:0.5,close_date:"2026-12-10"}
  ];
  const args={period,deals,targets:[{target_id:"usd",currency:"USD",amount:800},{target_id:"eur",currency:"EUR",amount:300}]};
  const r=risk(args),usd=currency(r,"USD"),eur=currency(r,"EUR");
  assert.equal(usd.weighted_total,null);assert.equal(usd.range.ceiling,null);
  assert.equal(usd.risk.status,"incomplete_data_risk");assert.equal(usd.risk.gap_at_weighted,null);
  assert.deepEqual(r.unallocated_deal_ids,["no-currency"]);
  assert.equal(usd.risk.gap_if_all_eligible_close,null);
  assert.ok(eur.unresolved_deal_ids.includes("no-currency"));
  assert.equal(eur.booked_amount,"0");assert.equal(eur.known_weighted_total,"50");
  assert.equal(deal(r,"qualified").status,"unclassified");
  assert.equal(deal(r,"future-won").disposition,"unresolved");
  assert.equal(deal(r,"overdue").disposition,"overdue_excluded");
  assert.equal(deal(r,"no-date").weighted_contribution,null);
  assert.ok(usd.risk.data_dependencies.some(d=>d.deal_id==="no-amount"));
  const included=risk({...args,overdue_policy:"include_as_supplied"});
  assert.equal(deal(included,"overdue").weighted_contribution,"500");
  assert.equal(included.assumptions.overdue_policy,"include_as_supplied");
  const closed=forecast({period:{...period,as_of:"2027-01-01"},deals:[deals[3]]});
  assert.equal(deal(closed,"overdue").disposition,"period_closed_open");
  assert.equal(currency(closed,"USD").eligible_open_amount,"0");
});

test("bounds validate source identities, probability precision, dates and target currency",()=>{
  assert.throws(()=>forecast({...input,period:{...period,start_date:"2026-02-31"}}),/crm_forecast_invalid_date/);
  assert.throws(()=>forecast({...input,deals:[input.deals[0],input.deals[0]]}),/crm_forecast_duplicate_record/);
  assert.throws(()=>risk({...input,targets:[{target_id:"1",currency:"USD",amount:1},{target_id:"2",currency:"usd",amount:2}]}),/crm_forecast_duplicate_record/);
  assert.throws(()=>forecast({...input,deals:[{...input.deals[1],probability:70}]}),/crm_forecast_invalid_argument/);
  assert.throws(()=>forecast({...input,scenarios:[],deals:[{...input.deals[1],amount:0.0000001}]}),/crm_forecast_decimal_precision/);
  assert.throws(()=>forecast({...input,scenarios:[{id:"low",deal_probabilities:[{deal_id:"unknown",probability:0.5}]}]}),/crm_forecast_unknown_scenario_deal/);
  const big=forecast({period,deals:[{deal_id:"precise",status:"open",amount:"123456789012345678.123456",probability:"0.000001",currency:"USD",close_date:"2026-12-10"}]});
  assert.equal(currency(big,"USD").weighted_total,"123456789012.345678123456");
  assert.equal(risk({period,deals:[]}).target_status,"not_configured");
});

test("JSON and CSV exports are real editable file bytes with period, source records and SHA",()=>{
  const r=risk({...input,export_format:"json"}),{bytes}=artifact(r),doc=JSON.parse(bytes.toString());
  assert.deepEqual(doc.input,input);
  assert.equal(doc.operation,"crm_plan_risk");
  assert.equal(currency(doc.result,"USD").risk.gap_at_weighted,"1449.58");
  doc.input.deals[1].amount="4000.2"; // editable input -> same calculator
  assert.equal(currency(risk(doc.input),"USD").weighted_total,"4150.42");
  const csv=artifact(risk({...input,export_format:"csv"})).bytes.toString();
  assert.ok(csv.includes('"period","2026-12-01","2026-12-31","2026-12-07"'));
  assert.ok(csv.includes('"deal"')&&csv.includes('"d-1"')&&csv.includes('"currency_summary"'));
  assert.ok(csv.includes('"1449.58"')&&csv.includes('"scenario_deal_assumption"'));
  assert.equal(artifact(risk({...input,export_format:"csv"})).bytes.toString(),csv);
});

// Same existing SDK raw-shape contract; use real injected z if supplied,
// otherwise an explicit local schema-construction fixture, not a live gateway.
function zFixture(){
  const n=(type,extra={})=>{
    const r={type,...extra};
    for(const k of ["min","max","regex","strict","optional"])
      r[k]=(...args)=>{r[k+"_value"]=args.length?args[0]:true;return r;};
    return r;
  };
  return {object:shape=>n("object",{shape}),array:item=>n("array",{item}),
    string:()=>n("string"),number:()=>n("number"),enum:values=>n("enum",{values}),
    union:choices=>n("union",{choices}),null:()=>n("null")};
}
test("same registrar composes through existing wrapped fixtures for 9253 and 9254",async()=>{
  const z=process.env.LUCH_ZOD_REFERENCE?(await import(pathToFileURL(process.env.LUCH_ZOD_REFERENCE))).z:zFixture();
  const jsonText=value=>({content:[{type:"text",text:JSON.stringify(value)}]});
  for(const port of [9253,9254]){
    const handlers=new Map(),disabled=new Set(CRM_FORECAST_NAMES);
    const s={registerTool(name,options,handler){handlers.set(name,{options,handler:args=>
      disabled.has(name)?Promise.resolve({isError:true,content:[{type:"text",text:"existing_not_authorized"}]}):handler(args)});}};
    registerCrmForecastPort(s,{z,jsonText,appToolMeta:{fixture:true}});
    assert.deepEqual([...handlers.keys()],CRM_FORECAST_NAMES);
    assert.ok(handlers.get("crm_plan_risk").options.inputSchema.period);
    assert.equal((await handlers.get("crm_plan_risk").handler(input)).isError,true);
    disabled.clear(); // only the fixture owner supplies its existing grant
    const reply=await handlers.get("crm_plan_risk").handler(input);
    assert.equal(currency(JSON.parse(reply.content[0].text).result,"USD").risk.gap_at_weighted,"1449.58",String(port));
    assert.equal((await handlers.get("crm_plan_risk").handler({...input,token:"no"})).isError,true);
  }
});

test("existing exact files-provider creates and reads the exported bytes locally",{
  skip:!process.env.LUCH_FILES_PROVIDER_REFERENCE
},async()=>{
  const ref=await import(pathToFileURL(process.env.LUCH_FILES_PROVIDER_REFERENCE));
  const {a,delivery}=artifact(risk({...input,export_format:"csv"}));
  const dir=await mkdtemp(join(tmpdir(),"luch-e2-fixture-")),path=join(dir,a.file_name);
  try{
    const written=await ref.executeFiles("files_write",{...delivery.arguments,path,content:a.content});
    assert.equal(written.result.sha256,a.sha256);
    const read=await ref.executeFiles("files_read",{operation:"read",path,encoding:"base64"});
    assert.equal(read.result.data,a.content);assert.equal(read.result.sha256,a.sha256);
    assert.equal(read.result.truncated,false);
  }finally{await unlink(path).catch(()=>{});await rmdir(dir);}
});
