/**
 * LUCH KNOW1 / F249. Typed local query over a supplied table snapshot.
 * No database connection, SQL text, file access or external requests.
 */
import {
  str,id,stamp,en,integer,bool,list,shape,nullable,READ_ONLY,
  unique,scope,instant,observed,canonicalText,artifact,fail,cmp
} from "./core_getcourse_supplied_data.mjs";

const value={anyOf:[str(3000),integer(-1_000_000_000_000,1_000_000_000_000),bool,{type:"null"}]};
const column=shape({column_id:id,data_type:en("text","integer","date","boolean"),nullable:bool});
const cell=shape({column_id:id,value});
const row=shape({row_id:id,cells:list(cell,60,1),source_ref:str(512)});
const table=shape({
  account_ref:id,dataset_ref:id,revision:id,snapshot_at:stamp,source_ref:str(512),
  completeness:en("complete","partial","unknown"),columns:list(column,60,1),rows:list(row,2000)
});
const filter=shape({column_id:id,op:en("eq","ne","lt","lte","gt","gte","contains","is_null","not_null"),operand:value});
const order=shape({column_id:id,direction:en("asc","desc")});
const agg=shape({alias:id,operation:en("count_rows","count_non_null","sum_integer","min_integer","max_integer","avg_integer"),column_id:nullable(id)});
const base={as_of:stamp,account_ref:id,table,filters:list(filter,40)};
const defs=[
  {name:"research_supplied_table_query",title:"Query a supplied data table",
    description:"Execute typed row filters, projection, ordering and pagination over a supplied same-account snapshot. No SQL, connector or provider action.",
    requirements:["F249"],annotations:READ_ONLY,inputSchema:shape({...base,projection:list(id,60,1),sort:list(order,10),offset:integer(0,2000),limit:integer(1,150)})},
  {name:"research_supplied_table_aggregate",title:"Aggregate a supplied data table",
    description:"Execute typed grouped counts and exact integer aggregates over a supplied same-account snapshot, with evidence coverage. No database or provider action.",
    requirements:["F249"],annotations:READ_ONLY,inputSchema:shape({
      ...base,group_by:list(id,8),aggregates:list(agg,30,1),limit:integer(1,200),offset:integer(0,2000)
    },[...Object.keys(base),"group_by","aggregates","limit"])}
];
export const RESEARCH_KNOW1_DEFS=defs;
export const RESEARCH_KNOW1_SKILL={id:"luch-research-intelligence",requirements:["F249"],tools:defs.map(x=>x.name)};
export const RESEARCH_KNOW1_HINTS=["table query","structured data query","запрос к таблице","агрегация таблицы"];

function typed(c,v,field,allowNull){
  if(v===null){if(!allowNull)fail("null_not_allowed",field);return;}
  switch(c.data_type){
    case "integer":if(!Number.isSafeInteger(v))fail("cell_type_mismatch",field);return;
    case "boolean":if(typeof v!=="boolean")fail("cell_type_mismatch",field);return;
    default:if(typeof v!=="string")fail("cell_type_mismatch",field);
  }
  if(c.data_type==="date"){
    if(!/^\d{4}-\d{2}-\d{2}$/u.test(v))fail("invalid_date",field);
    instant(v+"T00:00:00Z",field);
  }
}
function compare(a,b){
  if(a===b)return 0;
  return a<b?-1:1;
}
function lookup(columns,k,field){
  const c=columns.get(k);if(!c)fail("unknown_column",field);return c;
}
function prepare(a){
  const now=instant(a.as_of,"as_of");
  scope(a.table,a,["account_ref"],"table");observed(a.table.snapshot_at,now,"table.snapshot_at");
  unique(a.table.columns,c=>c.column_id,"table.columns");unique(a.table.rows,r=>r.row_id,"table.rows");
  const columns=new Map(a.table.columns.map(c=>[c.column_id,c]));
  const rows=a.table.rows.map((r,i)=>{
    const f="table.rows["+i+"]";unique(r.cells,c=>c.column_id,f+".cells");
    const cells=new Map();
    for(const c of r.cells){
      const def=lookup(columns,c.column_id,f+".cells");
      typed(def,c.value,f+"."+c.column_id,def.nullable);cells.set(c.column_id,c.value);
    }
    if(cells.size!==columns.size)fail("incomplete_row",f+".cells");
    return {row_id:r.row_id,source_ref:r.source_ref,cells};
  });
  const filters=a.filters.map((f,i)=>{
    const field="filters["+i+"]";
    const c=lookup(columns,f.column_id,field+".column_id");
    if(f.op==="is_null"||f.op==="not_null"){if(f.operand!==null)fail("unexpected_operand",field);return f;}
    typed(c,f.operand,field+".operand",false);
    if(f.op==="contains"&&c.data_type!=="text")fail("invalid_text_filter",field);
    if(["lt","lte","gt","gte"].includes(f.op)&&c.data_type==="boolean")fail("invalid_ordered_filter",field);
    return f;
  });
  function match(c,f){
    if(f.op==="is_null")return c===null;
    if(f.op==="not_null")return c!==null;
    if(c===null)return false;
    const order=compare(c,f.operand);
    switch(f.op){
      case "eq":return order===0;case "ne":return order!==0;case "lt":return order<0;
      case "lte":return order<=0;case "gt":return order>0;case "gte":return order>=0;
      case "contains":return c.includes(f.operand);
    }
    return false;
  }
  return {columns,rows:rows.filter(r=>filters.every(f=>match(r.cells.get(f.column_id),f)))};
}
function metadata(a){
  return {account_ref:a.account_ref,dataset_ref:a.table.dataset_ref,revision:a.table.revision,
    snapshot_at:a.table.snapshot_at,source_ref:a.table.source_ref,completeness:a.table.completeness,
    supplied_row_count:a.table.rows.length,as_of:a.as_of,provider_query_performed:false};
}
function rowQuery(a){
  const {columns,rows}=prepare(a);
  unique(a.projection,k=>k,"projection");unique(a.sort,x=>x.column_id,"sort");
  for(const k of a.projection)lookup(columns,k,"projection");
  for(const s of a.sort)lookup(columns,s.column_id,"sort");
  rows.sort((a1,b1)=>{
    for(const s of a.sort){
      const x=a1.cells.get(s.column_id),y=b1.cells.get(s.column_id);
      if(x===null||y===null){if(x===y)continue;return x===null?1:-1;}
      const v=compare(x,y);if(v)return s.direction==="asc"?v:-v;
    }
    return cmp(a1.row_id,b1.row_id);
  });
  const selected=rows.slice(a.offset,a.offset+a.limit).map(r=>({
    row_id:r.row_id,source_ref:r.source_ref,cells:a.projection.map(k=>({column_id:k,value:r.cells.get(k)}))
  }));
  const doc={schema:"luch.supplied-table-query.v1",...metadata(a),matching_row_count:rows.length,
    offset:a.offset,limit:a.limit,columns:a.projection.map(k=>columns.get(k)),
    rows:selected,next_offset:a.offset+selected.length<rows.length?a.offset+selected.length:null};
  return {...doc,artifact:artifact("luch-table-query.json","application/json",doc)};
}
function aggregateValue(spec,rs){
  if(spec.operation==="count_rows")return {alias:spec.alias,operation:spec.operation,value:rs.length};
  const values=rs.map(r=>r.cells.get(spec.column_id)).filter(x=>x!==null);
  const common={alias:spec.alias,operation:spec.operation,column_id:spec.column_id,non_null_count:values.length};
  if(spec.operation==="count_non_null")return {...common,value:values.length};
  if(!values.length)return {...common,value:null};
  const sum=values.reduce((n,x)=>n+BigInt(x),0n);
  switch(spec.operation){
    case "sum_integer":return {...common,value:sum.toString()};
    case "min_integer":return {...common,value:String(values.reduce((n,x)=>Math.min(n,x),values[0]))};
    case "max_integer":return {...common,value:String(values.reduce((n,x)=>Math.max(n,x),values[0]))};
    case "avg_integer":return {...common,value:{numerator:sum.toString(),denominator:String(values.length)}};
  }
}
function tableAggregate(a){
  const {columns,rows}=prepare(a);
  unique(a.group_by,k=>k,"group_by");unique(a.aggregates,x=>x.alias,"aggregates.alias");
  for(const k of a.group_by)lookup(columns,k,"group_by");
  for(const [i,s] of a.aggregates.entries()){
    const field="aggregates["+i+"]";
    if(a.group_by.includes(s.alias))fail("aggregate_alias_conflict",field+".alias");
    if(s.operation==="count_rows"){if(s.column_id!==null)fail("unexpected_column",field);continue;}
    const c=lookup(columns,s.column_id,field+".column_id");
    if(s.operation!=="count_non_null"&&c.data_type!=="integer")fail("integer_aggregate_required",field);
  }
  const groups=new Map();
  for(const r of rows){
    const key=canonicalText(a.group_by.map(k=>r.cells.get(k)));
    if(!groups.has(key))groups.set(key,{group_values:a.group_by.map(k=>({column_id:k,value:r.cells.get(k)})),rows:[]});
    groups.get(key).rows.push(r);
  }
  // COUNT(*) over an empty ungrouped selection is measured zero, not a missing group.
  if(!a.group_by.length&&!groups.size)groups.set("[]",{group_values:[],rows:[]});
  const offset=a.offset??0;
  const values=[...groups].sort(([a],[b])=>cmp(a,b)).slice(offset,offset+a.limit).map(([,g])=>({
    group_values:g.group_values,matching_row_count:g.rows.length,aggregates:a.aggregates.map(spec=>aggregateValue(spec,g.rows))
  }));
  const doc={schema:"luch.supplied-table-aggregate.v1",...metadata(a),matching_row_count:rows.length,
    group_count:groups.size,returned_group_count:values.length,offset,limit:a.limit,
    next_offset:offset+values.length<groups.size?offset+values.length:null,groups:values};
  return {...doc,artifact:artifact("luch-table-aggregate.json","application/json",doc)};
}
export const RESEARCH_KNOW1_HANDLERS={research_supplied_table_query:rowQuery,research_supplied_table_aggregate:tableAggregate};
