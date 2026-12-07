/** LUCH ORD1 / F206: compare supplied ordinary resource snapshots; draft notification only. */
import {
  str,id,stamp,sha,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,scope,instant,observed,canonicalText,digest,artifact,fail,cmp
} from "./core_getcourse_supplied_data.mjs";
const scalar={anyOf:[str(2000),integer(-1_000_000_000_000,1_000_000_000_000),bool,{type:"null"}]};
const field=shape({field_id:id,type:en("text","integer","boolean","timestamp"),value:scalar,unit:nullable(str(80))});
const item=shape({item_ref:id,fields:list(field,60),source_ref:str(512)});
const resourceKind=en("prices","order_statuses","opportunity_listings","calendar_events","inventory","business_metrics");
const snapshot=shape({
  account_ref:id,scope_ref:id,resource_kind:resourceKind,snapshot_id:id,observed_at:stamp,
  coverage:en("complete","partial","unknown"),items:list(item,1000),source_ref:str(512)
});
const rule=shape({
  rule_id:id,item_ref:nullable(id),field_id:nullable(id),
  kind:en("item_added","item_removed","any_field_change","increase_at_least","decrease_at_least","changed_to"),
  threshold:nullable(integer(0,2_000_000_000_000)),target_value:scalar,target_unit:nullable(str(80))
});
export const ORD1_MONITOR_DEFS=[{
  name:"automation_supplied_snapshot_monitor",title:"Review changes in supplied resource snapshots",
  description:"Compare exact same-scope ordinary snapshots, distinguish confirmed additions/removals from incomplete coverage, and build a deduplicated editable notification draft. No polling, schedule, subscription or send.",
  requirements:["F206"],annotations:READ_ONLY,inputSchema:shape({
    as_of:stamp,account_ref:id,scope_ref:id,resource_kind:resourceKind,baseline:snapshot,current:snapshot,
    rules:list(rule,100,1),already_notified_draft_ids:list(sha,1000)
  })
}];
export const ORD1_MONITOR_SKILL={id:"luch-automation-architect",requirements:["F206"],tools:[ORD1_MONITOR_DEFS[0].name]};
export const ORD1_MONITOR_HINTS=["price changes","изменения цен","сравнение снимков"];
function validateField(f,field){
  if(f.value===null)return;
  if(f.type==="integer"&&!Number.isSafeInteger(f.value))fail("value_type_mismatch",field);
  if(f.type==="boolean"&&typeof f.value!=="boolean")fail("value_type_mismatch",field);
  if((f.type==="text"||f.type==="timestamp")&&typeof f.value!=="string")fail("value_type_mismatch",field);
  if(f.type==="timestamp")instant(f.value,field);
}
function snapshotMap(s,a,now,label){
  scope(s,a,["account_ref","scope_ref","resource_kind"],label);observed(s.observed_at,now,label+".observed_at");
  unique(s.items,x=>x.item_ref,label+".items");
  return new Map(s.items.map((x,i)=>{
    unique(x.fields,f=>f.field_id,label+".items["+i+"].fields");
    for(const f of x.fields)validateField(f,label+".items["+i+"]."+f.field_id);
    return [x.item_ref,{...x,byField:new Map(x.fields.map(f=>[f.field_id,f]))}];
  }));
}
function ruleCheck(r,field){
  const itemRule=["item_added","item_removed"].includes(r.kind);
  if(itemRule){
    if(r.field_id!==null||r.threshold!==null||r.target_value!==null||r.target_unit!==null)fail("invalid_item_rule",field);
  }else if(r.field_id===null)fail("missing_field_rule",field);
  if(["increase_at_least","decrease_at_least"].includes(r.kind)){
    if(r.threshold===null||r.threshold===0||r.target_value!==null)fail("invalid_numeric_rule",field);
  }else if(r.threshold!==null)fail("unexpected_threshold",field);
  if(r.kind==="changed_to"&&r.target_value===null)fail("missing_target",field);
  if(r.kind!=="changed_to"&&r.target_value!==null)fail("unexpected_target",field);
}
function matches(r,c){
  if(r.item_ref!==null&&r.item_ref!==c.item_ref)return false;
  if(r.kind==="item_added"||r.kind==="item_removed")return c.kind===r.kind;
  if(c.kind!=="field_changed"||r.field_id!==c.field_id)return false;
  if(r.target_unit!==null&&r.target_unit!==c.unit)return false;
  switch(r.kind){
    case "any_field_change":return true;
    case "increase_at_least":return c.delta!==null&&c.delta>=r.threshold;
    case "decrease_at_least":return c.delta!==null&&-c.delta>=r.threshold;
    case "changed_to":return c.current_value===r.target_value;
  }
  return false;
}
function review(a){
  const now=instant(a.as_of,"as_of");
  const old=snapshotMap(a.baseline,a,now,"baseline"),cur=snapshotMap(a.current,a,now,"current");
  if(a.baseline.snapshot_id===a.current.snapshot_id)fail("same_snapshot","current.snapshot_id");
  if(instant(a.current.observed_at,"current.observed_at")<=instant(a.baseline.observed_at,"baseline.observed_at"))fail("snapshot_order","current.observed_at");
  unique(a.rules,x=>x.rule_id,"rules");for(const [i,r] of a.rules.entries())ruleCheck(r,"rules["+i+"]");
  const changes=[],uncertain=[];
  for(const key of [...new Set([...old.keys(),...cur.keys()])].sort(cmp)){
    const b=old.get(key),n=cur.get(key);
    if(!b){const record={item_ref:key,kind:"item_added",source_ref:n.source_ref};
      if(a.baseline.coverage==="complete")changes.push(record);else uncertain.push({...record,kind:"new_observation_in_partial_baseline"});continue;}
    if(!n){const record={item_ref:key,kind:"item_removed",source_ref:b.source_ref};
      if(a.current.coverage==="complete")changes.push(record);else uncertain.push({...record,kind:"absence_in_partial_current"});continue;}
    for(const k of [...new Set([...b.byField.keys(),...n.byField.keys()])].sort(cmp)){
      const x=b.byField.get(k),y=n.byField.get(k);
      const record={item_ref:key,field_id:k,baseline_source_ref:b.source_ref,current_source_ref:n.source_ref};
      if(!x||!y){uncertain.push({...record,kind:"missing_field_observation"});continue;}
      if(x.type!==y.type||x.unit!==y.unit){uncertain.push({...record,kind:"field_definition_changed"});continue;}
      if(x.value===y.value)continue;
      if(x.value===null||y.value===null){uncertain.push({...record,kind:x.value===null?"value_became_known":"value_became_unknown",baseline_value:x.value,current_value:y.value});continue;}
      changes.push({...record,kind:"field_changed",type:x.type,unit:x.unit,baseline_value:x.value,current_value:y.value,
        delta:x.type==="integer"?y.value-x.value:null});
    }
  }
  const reviewed=changes.map(c=>({...c,matched_rule_ids:a.rules.filter(r=>matches(r,c)).map(r=>r.rule_id).sort(cmp)}));
  const relevant=reviewed.filter(c=>c.matched_rule_ids.length);
  const idValue=relevant.length?digest(canonicalText([a.account_ref,a.scope_ref,a.baseline.snapshot_id,a.current.snapshot_id,relevant])):null;
  const prior=new Set(a.already_notified_draft_ids);
  const draft=idValue===null?null:{draft_id:idValue,status:prior.has(idValue)?"previous_notification_id_supplied":"draft_ready",
    resource_kind:a.resource_kind,scope_ref:a.scope_ref,change_count:relevant.length,changes:relevant};
  const doc={schema:"luch.ordinary-snapshot-monitor.v1",as_of:a.as_of,account_ref:a.account_ref,scope_ref:a.scope_ref,resource_kind:a.resource_kind,
    baseline_snapshot_id:a.baseline.snapshot_id,current_snapshot_id:a.current.snapshot_id,baseline_coverage:a.baseline.coverage,current_coverage:a.current.coverage,
    baseline_source_ref:a.baseline.source_ref,current_source_ref:a.current.source_ref,changes:reviewed,uncertain_observations:uncertain,
    notification_draft:draft,polling_performed:false,schedule_created:false,notification_sent:false};
  return {...doc,artifact:artifact("luch-snapshot-monitor.json","application/json",doc)};
}
export const ORD1_MONITOR_HANDLERS={automation_supplied_snapshot_monitor:review};
