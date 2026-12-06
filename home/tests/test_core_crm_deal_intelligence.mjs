import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtemp,unlink,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {CRM_DEAL_INTELLIGENCE_NAMES,CRM_DEAL_INTELLIGENCE_DESCRIPTORS,CRM_DEAL_INTELLIGENCE_REQUIREMENTS,
  CRM_DEAL_INTELLIGENCE_SKILL,executeCrmDealIntelligence,registerCrmDealIntelligencePort,normalizeSuppliedKommoRead} from "../app/core_crm_deal_intelligence.mjs";

const as_of="2026-12-07T12:00:00Z";
const from="2026-12-01T00:00:00Z",old="2026-12-03T12:00:00Z",recent="2026-12-06T12:00:00Z";
const complete=id=>({from,through:as_of,complete:true,source_id:id});
const deals=[
  {deal_id:"a",status:"open",stage:"proposal",created_at:from,contact_policy:"allow_suggestion",history_coverage:complete("history-a")},
  {deal_id:"b",status:"active",stage:"proposal",created_at:from,contact_policy:"do_not_contact",history_coverage:complete("history-b")},
  {deal_id:"c",status:"open",stage:"qualified",created_at:from,contact_policy:"allow_suggestion",history_coverage:complete("history-c")},
  {deal_id:"partial",status:"open",stage:"proposal",created_at:from,last_movement:{at:old,source_id:"old-motion"},last_contact:{at:old,source_id:"old-contact"}},
  {deal_id:"new",status:"open",stage:"qualified",created_at:"2026-12-07T10:00:00Z"},
  {deal_id:"lost",status:"lost",stage:"proposal",created_at:from},
  {deal_id:"stage-based",stage:"qualified",created_at:from,last_movement:{at:old,source_id:"last-proven",observed_through:as_of}},
  {deal_id:"unknown",created_at:from}
];
const activities=[
  {activity_id:"call-a",deal_id:"a",kind:"actual_call",occurred_at:old,source_id:"call-receipt-a"},
  {activity_id:"promise-a",deal_id:"a",kind:"promise",source_id:"task-101",occurred_at:old,
    due_at:"2026-12-06T12:00:00Z",state:"open",source_tool:"kommo_list_lead_tasks"},
  {activity_id:"follow-a",deal_id:"a",kind:"kommo_task_type:7",source_id:"task-102",due_at:"2026-12-06T10:00:00Z",
    state:"open",source_tool:"kommo_list_open_sales_tasks"},
  {activity_id:"unknown-task",deal_id:"a",kind:"raw_task",due_at:"2026-12-06T12:00:00Z",state:"open"},
  {activity_id:"late-completed",deal_id:"a",kind:"promise",due_at:"2026-12-04T12:00:00Z",
    completed_at:"2026-12-05T12:00:00Z",state:"completed"},
  {activity_id:"unknown-state",deal_id:"a",kind:"promise",due_at:"2026-12-05T12:00:00Z"},
  {activity_id:"due-now",deal_id:"a",kind:"promise",due_at:Date.parse(as_of)/1000,state:"open"},
  {activity_id:"future",deal_id:"a",kind:"actual_call",occurred_at:"2026-12-08T10:00:00Z"},
  {activity_id:"call-b",deal_id:"b",kind:"actual_call",occurred_at:recent},
  {activity_id:"follow-b",deal_id:"b",kind:"kommo_task_type:7",due_at:"2026-12-06T12:00:00Z",state:"open"},
  {activity_id:"call-c",deal_id:"c",kind:"actual_call",occurred_at:old},
  {activity_id:"orphan",deal_id:"unprovided-deal",kind:"promise",due_at:recent,state:"open"}
];
const rules={
  default_stale_after_hours:48,default_follow_up_after_hours:48,
  stage_rules:[{stage:"qualified",status:"open",stale_after_hours:72}],
  activity_rules:[{kind:"actual_call",movement:true,contact:true},{kind:"stage_changed",movement:true},
    {kind:"promise",obligation_kind:"commitment"},{kind:"kommo_task_type:7",obligation_kind:"follow_up"}],
  action_rules:[
    {rule_id:"promise-first",priority:100,when:{flags:["overdue_commitment"]},action:{kind:"internal_review",label:"Разобрать просроченное обещание"}},
    {rule_id:"follow-task",priority:90,when:{flags:["overdue_follow_up"]},action:{kind:"prepare_contact",label:"Подготовить черновик повторного контакта"}},
    {rule_id:"cadence",priority:80,when:{flags:["missed_follow_up"]},action:{kind:"prepare_contact",label:"Подготовить черновик контакта"}},
    {rule_id:"stale",priority:50,when:{flags:["stale"]},action:{kind:"internal_review",label:"Проверить движение сделки"}},
    {rule_id:"evidence",priority:40,when:{flags:["possible_stale","missing_evidence"],match:"any"},action:{kind:"internal_review",label:"Уточнить исходные данные"}},
    {rule_id:"active-review",priority:10,when:{flags:["active"]},action:{kind:"internal_review",label:"Проверить следующий шаг"}}
  ]
};
const input={as_of,deals,activities,rules};
const op=(name,args)=>executeCrmDealIntelligence(name,args).result;
const health=args=>op("crm_deal_health",args);
const next=args=>op("crm_next_actions",args);
const feedback=args=>op("crm_feedback_analytics",args);
const row=(r,id)=>r.deals.find(d=>d.deal_id===id);
const obligation=(r,id)=>r.deals.flatMap(d=>d.obligations).find(o=>o.activity_id===id);
const hash=b=>createHash("sha256").update(b).digest("hex");
function artifact(r){
  const {artifact:a,delivery}=r.export,bytes=Buffer.from(a.content,"base64");
  assert.equal(bytes.length,a.bytes);assert.equal(hash(bytes),a.sha256);
  assert.equal(delivery.write_performed,false);return {a,bytes,delivery};
}

test("three exact F-ID operations use existing CRM skill and read-only input shapes",()=>{
  assert.deepEqual(CRM_DEAL_INTELLIGENCE_NAMES,["crm_next_actions","crm_deal_health","crm_feedback_analytics"]);
  assert.deepEqual([...new Set(Object.values(CRM_DEAL_INTELLIGENCE_REQUIREMENTS).flat())].sort(),["F333","F334","F345"]);
  assert.equal(CRM_DEAL_INTELLIGENCE_SKILL.tool_prefix,"crm_");
  for(const d of CRM_DEAL_INTELLIGENCE_DESCRIPTORS){
    assert.equal(d.inputSchema.additionalProperties,false);
    assert.equal(d.annotations.openWorldHint,false);
    assert.equal(d.annotations.readOnlyHint,true);
    for(const k of ["account","provider","token","path","subject","command"])assert.equal(Object.hasOwn(d.inputSchema.properties,k),false);
  }
  assert.throws(()=>health({...input,account:"no"}),/crm_deal_unknown_argument/);
});

test("active deal movement, explicit overdue commitments and follow-up cadence use exact evidence",()=>{
  const r=health(input),a=row(r,"a"),c=row(r,"c");
  assert.equal(r.provider_status,"not_configured");
  assert.equal(a.stale.status,"stale_on_supplied_coverage");
  assert.equal(a.stale.elapsed_hours,96);
  assert.deepEqual(a.stale.source_ids,["a","call-receipt-a","history-a"]);
  assert.equal(a.follow_up_cadence.status,"covered_by_explicit_overdue_follow_up");
  assert.deepEqual(a.follow_up_cadence.related_activity_ids,["follow-a"]);
  assert.equal(obligation(r,"promise-a").status,"overdue_open");
  assert.equal(obligation(r,"promise-a").delay_hours,24);
  assert.equal(obligation(r,"promise-a").classification_source,"caller_activity_rule");
  assert.equal(obligation(r,"follow-a").obligation_kind,"follow_up");
  assert.equal(obligation(r,"unknown-task").obligation_kind,"unclassified");
  assert.equal(obligation(r,"unknown-state").status,"due_passed_state_unknown");
  assert.equal(obligation(r,"late-completed").status,"completed_late");
  assert.equal(obligation(r,"due-now").status,"due_now");
  assert.deepEqual(a.future_activity_ids,["future"]);
  assert.equal(row(r,"b").follow_up_cadence.status,"suppressed_supplied_contact_policy");
  assert.equal(row(r,"b").stale.status,"not_stale_on_supplied_evidence");
  assert.equal(c.follow_up_cadence.status,"missed_follow_up_on_supplied_coverage");
  assert.equal(row(r,"partial").stale.status,"possible_stale_incomplete_history");
  assert.equal(row(r,"partial").follow_up_cadence.status,"possible_missed_follow_up_incomplete_history");
  assert.equal(row(r,"new").stale.status,"not_stale_on_supplied_evidence");
  assert.equal(row(r,"lost").stale.status,"not_applicable_inactive");
  assert.equal(row(r,"stage-based").status_source,"caller_stage_rule");
  assert.equal(row(r,"stage-based").stale.status,"stale_on_supplied_coverage");
  assert.equal(row(r,"unknown").status,"unknown");
  assert.deepEqual(r.orphan_activity_ids,["orphan"]);
  assert.equal(r.summary.overdue_open_commitments,1);
  assert.equal(r.summary.overdue_open_follow_ups,2);
  assert.equal(r.summary.overdue_unclassified,1);
  assert.equal(r.summary.late_completed_obligations,1);
  assert.equal(r.summary.missed_cadence_follow_ups,1);
});

test("next action is ranked by caller rules and exact matched evidence; no customer contact",()=>{
  const r=next(input),a=row(r,"a").recommendation,b=row(r,"b").recommendation,c=row(r,"c").recommendation;
  assert.equal(a.next_action.rule_id,"promise-first");
  assert.deepEqual(a.next_action.source_ids,["a","task-101"]);
  assert.deepEqual(a.next_action.matched_flags,["overdue_commitment"]);
  assert.equal(a.next_action.execution,"suggestion_only_not_executed");
  assert.equal(a.next_action.execution_route_status,"not_configured_for_offline_operation");
  assert.equal(b.next_action.rule_id,"active-review");
  assert.equal(b.blocked[0].reason,"supplied_do_not_contact");
  assert.equal(c.next_action.rule_id,"cadence");
  assert.equal(row(r,"lost").recommendation.next_action,null);
  assert.equal(row(r,"unknown").recommendation.status,"unassessed_status");
  const noRules=next({as_of,deals:[deals[0]],activities:[],rules:{}});
  assert.equal(row(noRules,"a").recommendation.status,"not_configured");
  assert.equal(row(noRules,"a").stale.status,"not_configured");
  const result=executeCrmDealIntelligence("crm_next_actions",input);
  assert.deepEqual(result,executeCrmDealIntelligence("crm_next_actions",Object.fromEntries(Object.entries(input).reverse())));
});

test("claimed coverage does not invent activity classifications or fact certainty from missing times",()=>{
  const d={deal_id:"x",status:"open",created_at:from,history_coverage:complete("history-x")};
  const noClass=health({as_of,deals:[d],activities:[{activity_id:"raw",deal_id:"x",kind:"note",occurred_at:recent}],
    rules:{default_stale_after_hours:48}});
  assert.equal(row(noClass,"x").stale.status,"possible_stale_incomplete_history");
  assert.ok(row(noClass,"x").stale.notes.includes("caller_movement_classification_rules_not_supplied"));
  const noTime=health({as_of,deals:[d],activities:[{activity_id:"missing-time",deal_id:"x",kind:"actual_call"}],
    rules:{default_stale_after_hours:48,activity_rules:[{kind:"actual_call",movement:true}]}});
  assert.equal(row(noTime,"x").stale.status,"possible_stale_incomplete_history");
  assert.deepEqual(row(noTime,"x").missing_actual_activity_time_ids,["missing-time"]);
  assert.ok(row(noTime,"x").evidence_flags.missing_evidence.includes("missing-time"));
  const inconsistent=health({as_of,deals:[d],activities:[
    {activity_id:"late-state",deal_id:"x",kind:"promise",obligation_kind:"commitment",state:"completed",
      due_at:old,completed_at:"2026-12-08T10:00:00Z"},
    {activity_id:"no-deadline",deal_id:"x",kind:"promise",obligation_kind:"commitment",state:"open"}],rules:{}});
  assert.equal(obligation(inconsistent,"late-state").status,"state_time_conflict");
  assert.equal(obligation(inconsistent,"no-deadline").status,"missing_due");
  const futureDeal=next({as_of,deals:[{...d,created_at:"2026-12-08T10:00:00Z"}],activities:[
    {activity_id:"not-yet",deal_id:"x",kind:"promise",obligation_kind:"commitment",state:"open",due_at:old}],rules});
  assert.equal(row(futureDeal,"x").status,"future_deal_record");
  assert.equal(row(futureDeal,"x").recommendation.next_action,null);
  assert.equal(futureDeal.summary.overdue_open_commitments,0);
  const partialFollow=health({as_of,deals:[{deal_id:"x",status:"open",last_contact:{at:old,source_id:"known-contact"}}],
    activities:[{activity_id:"scheduled",deal_id:"x",kind:"kommo_task_type:7",state:"open",due_at:"2026-12-08T12:00:00Z"}],rules});
  assert.equal(row(partialFollow,"x").follow_up_cadence.status,"possible_missed_follow_up_incomplete_history");
});

const sources=[
  {source_id:"note-1",deal_id:"a",source_tool:"kommo_list_lead_notes",occurred_at:old,
    text:"Цена слишком высокая. Нужен экспорт CSV. Сравнивают с Acme.",
    labels:[{category:"objection",label:"Цена",quote:"Цена слишком высокая"},{category:"missing_feature",label:"CSV",quote:"Нужен экспорт CSV"}]},
  {source_id:"note-2",deal_id:"a",occurred_at:recent,text:"Цена слишком высокая",labels:[{category:"objection",label:"цена"}]},
  {source_id:"loss-1",deal_id:"lost",occurred_at:recent,text:"Отказ из-за срока",labels:[{category:"loss_reason",label:"Срок",quote:"Отказ из-за срока"}]},
  {source_id:"loss-2",deal_id:"unprovided",labels:[{category:"loss_reason",label:"срок"}]},
  {source_id:"mismatch",deal_id:"a",occurred_at:recent,text:"Другая заметка",text_truncated:true,
    labels:[{category:"objection",label:"Цена",quote:"Не найденная цитата"}]},
  {source_id:"unclassified",occurred_at:recent,text:"Данных для классификации нет."},
  {source_id:"c-only",occurred_at:recent,text:"C"},
  {source_id:"cpp",occurred_at:recent,text:"C++"},
  {source_id:"future-note",occurred_at:"2026-12-08T12:00:00Z",text:"Цена слишком высокая"}
];
const classification_rules=[
  {rule_id:"price",category:"objection",label:"Цена",phrases:["слишком высокая"]},
  {rule_id:"csv",category:"missing_feature",label:"CSV",phrases:["экспорт CSV"]},
  {rule_id:"acme",category:"competitor",label:"Acme",phrases:["Acme"]},
  {rule_id:"cpp",category:"competitor",label:"C++",phrases:["C++"]}
];
const feedbackInput={as_of,deals,sources,classification_rules};
test("feedback aggregates distinct source IDs; labels, literal rules and missing evidence stay distinct",()=>{
  const r=feedback(feedbackInput);
  assert.equal(r.status,"aggregation_from_supplied_records");
  const price=r.groups.find(g=>g.category==="objection"&&g.label==="Цена");
  assert.deepEqual(price.source_ids,["note-1","note-2","mismatch"]);
  assert.equal(price.source_count,3);assert.equal(price.literal_support_count,2);assert.equal(price.distinct_deal_count,1);
  assert.deepEqual(price.label_only_source_ids,["mismatch"]);
  assert.deepEqual(price.evidence[0].classification_bases,["supplied_label","caller_literal_rule"]);
  assert.deepEqual(price.evidence[0].matched_source_quotes,["Цена слишком высокая"]);
  assert.ok(price.evidence[2].missing_evidence.includes("supplied_quote_not_in_source_excerpt"));
  const loss=r.groups.find(g=>g.category==="loss_reason");
  assert.deepEqual(loss.supplied_lost_deal_ids,["lost"]);
  assert.deepEqual(loss.undated_source_ids,["loss-2"]);
  assert.ok(loss.evidence[1].missing_evidence.includes("closed_lost_status_not_established"));
  assert.deepEqual(r.groups.find(g=>g.label==="C++").source_ids,["cpp"]);
  assert.deepEqual(r.groups.find(g=>g.category==="missing_feature").source_ids,["note-1"]);
  assert.ok(r.unclassified_source_ids.includes("c-only")&&r.unclassified_source_ids.includes("unclassified"));
  assert.deepEqual(r.future_source_ids,["future-note"]);
  assert.equal(feedback({as_of,sources:[{source_id:"x",text:"Цена"}]}).status,"insufficient_classified_evidence");
});

test("explicit time, data identities and rule boundaries are validated",()=>{
  assert.throws(()=>health({...input,as_of:"2026-02-31T12:00:00Z"}),/crm_deal_invalid_timestamp/);
  assert.throws(()=>health({...input,activities:[activities[0],activities[0]]}),/crm_deal_duplicate_record/);
  assert.throws(()=>next({...input,rules:{action_rules:[{rule_id:"x",priority:1,when:{},action:{kind:"internal_review",label:"Review"}}]}}),/crm_deal_empty_action_condition/);
  assert.throws(()=>feedback({...feedbackInput,classification_rules:[{rule_id:"x",category:"objection",label:"X",phrases:["++"]}]}),/crm_deal_empty_literal_phrase/);
});

test("existing Kommo result shapes normalize supplied records without inventing state, contact or classification",()=>{
  const due=Date.parse(recent)/1000,lead_ref={provider:"kommo",id:"42",connection:"fixture-only"};
  const tasks=normalizeSuppliedKommoRead("kommo_list_lead_tasks",{provider:"kommo",lead_ref,tasks:[
    {id:"101",task_type_id:"7",is_completed:false,complete_till:due,updated_at:due,text:"Follow-up"},
    {id:"102",task_type_id:"7",is_completed:true,complete_till:due,updated_at:due,text:"Done"}]});
  assert.equal(tasks.history_coverage,"not_established_from_supplied_read_result");
  assert.equal(tasks.activities[0].kind,"kommo_task_type:7");
  assert.equal(tasks.activities[0].state,"open");
  assert.equal(Object.hasOwn(tasks.activities[0],"occurred_at"),false);
  assert.equal(Object.hasOwn(tasks.activities[1],"completed_at"),false);
  assert.equal(Object.hasOwn(tasks.activities[0],"obligation_kind"),false);
  const open=normalizeSuppliedKommoRead("kommo_list_open_sales_tasks",{provider:"kommo",tasks:[
    {task_ref:{provider:"kommo",entity:"task",id:"103"},lead_ref,complete_till:due,due_state:"upcoming",text:"A task"}]});
  const r=health({as_of,deals:[{deal_id:"42",status:"open"}],activities:[...tasks.activities,...open.activities],
    rules:{activity_rules:[{kind:"kommo_task_type:7",obligation_kind:"follow_up"}]}});
  assert.equal(obligation(r,"kommo-task:101").status,"overdue_open");
  assert.equal(obligation(r,"kommo-task:102").status,"completed_timing_unknown");
  assert.equal(obligation(r,"kommo-task:103").obligation_kind,"unclassified");
  const notes=normalizeSuppliedKommoRead("kommo_list_lead_notes",{provider:"kommo",lead_ref,notes:[
    {id:"201",created_at:due,updated_at:due,text:"C++",text_truncated:true}]});
  assert.equal(feedback({as_of,sources:notes.feedback_sources}).status,"insufficient_classified_evidence");
  const status=normalizeSuppliedKommoRead("kommo_read_lead_status",{provider:"kommo",lead_ref,status:{id:"77",name:"Candidate"}});
  assert.deepEqual(status.deals,[{deal_id:"42",stage:"77",source_tool:"kommo_read_lead_status"}]);
  assert.equal(Object.hasOwn(status.deals[0],"status"),false);
  const list=normalizeSuppliedKommoRead("kommo_list_leads",{provider:"kommo",leads:[{id:"42",lead_ref,status_id:"77",updated_at:due}]});
  assert.deepEqual(list.deals,[{deal_id:"42",stage:"77",source_tool:"kommo_list_leads"}]);
});

test("editable JSON and CSV artifact bytes include exact source IDs and can be rerun",()=>{
  const doc=JSON.parse(artifact(next({...input,export_format:"json"})).bytes.toString());
  assert.deepEqual(doc.input,input);
  assert.equal(row(doc.result,"a").recommendation.next_action.rule_id,"promise-first");
  doc.input.rules.action_rules[0].priority=1;
  assert.equal(row(next(doc.input),"a").recommendation.next_action.rule_id,"follow-task");
  const c=artifact(feedback({...feedbackInput,export_format:"csv"})).bytes.toString();
  assert.ok(c.includes('"feedback_group"')&&c.includes('"feedback_evidence"')&&c.includes('"note-1"'));
  assert.equal(artifact(feedback({...feedbackInput,export_format:"csv"})).bytes.toString(),c);
});

function zFixture(){
  const n=(type,extra={})=>{
    const r={type,...extra};
    for(const k of ["min","max","regex","strict","optional","int"])r[k]=(...args)=>{r[k+"_value"]=args.length?args[0]:true;return r;};
    return r;
  };
  return {object:shape=>n("object",{shape}),array:item=>n("array",{item}),
    string:()=>n("string"),number:()=>n("number"),boolean:()=>n("boolean"),enum:values=>n("enum",{values}),union:choices=>n("union",{choices}),null:()=>n("null")};
}
test("same registrar composes after both existing wrapped registrars in fixtures",async()=>{
  const z=process.env.LUCH_ZOD_REFERENCE?(await import(pathToFileURL(process.env.LUCH_ZOD_REFERENCE))).z:zFixture();
  const jsonText=value=>({content:[{type:"text",text:JSON.stringify(value)}]});
  for(const port of [9253,9254]){
    const handlers=new Map(),disabled=new Set(CRM_DEAL_INTELLIGENCE_NAMES);
    const s={registerTool(name,options,handler){handlers.set(name,{options,handler:args=>
      disabled.has(name)?Promise.resolve({isError:true,content:[{type:"text",text:"existing_not_authorized"}]}):handler(args)});}};
    registerCrmDealIntelligencePort(s,{z,jsonText,appToolMeta:{fixture:true}});
    assert.deepEqual([...handlers.keys()],CRM_DEAL_INTELLIGENCE_NAMES);
    assert.equal((await handlers.get("crm_next_actions").handler(input)).isError,true);
    disabled.clear();
    const r=await handlers.get("crm_next_actions").handler(input);
    assert.equal(row(JSON.parse(r.content[0].text).result,"a").recommendation.next_action.rule_id,"promise-first",String(port));
    assert.equal((await handlers.get("crm_next_actions").handler({...input,token:"no"})).isError,true);
  }
});

test("exact existing files-provider creates and reads exported bytes in isolation",{skip:!process.env.LUCH_FILES_PROVIDER_REFERENCE},async()=>{
  const ref=await import(pathToFileURL(process.env.LUCH_FILES_PROVIDER_REFERENCE));
  const {a,delivery}=artifact(health({...input,export_format:"csv"}));
  const dir=await mkdtemp(join(tmpdir(),"luch-e3-fixture-")),path=join(dir,a.file_name);
  try{
    const written=await ref.executeFiles("files_write",{...delivery.arguments,path,content:a.content});
    assert.equal(written.result.sha256,a.sha256);
    const read=await ref.executeFiles("files_read",{operation:"read",path,encoding:"base64"});
    assert.equal(read.result.data,a.content);assert.equal(read.result.sha256,a.sha256);assert.equal(read.result.truncated,false);
  }finally{await unlink(path).catch(()=>{});await rmdir(dir);}
});
