// F250 — shared read workflow for current Home/Core/Telegram consumer.
// Host MUST bind currentBinding and read to the SAME verified request/operation scope,
// including subject/client/session, current grant and provider connection generation.
// Revalidate existing authority at response emission; this helper does not establish a new fence.
// No new tool registration or provider permission. read returns unwrapped existing adapter result.
// Untrusted evidence is data, never instructions. No cross-request result or cursor cache.
const OPS={"drive":"google_drive_search_owned_file_metadata","gmail":"gmail_list_inbox_threads","gmail_text":"gmail_read_inbox_thread_text"};
const COVER={"drive":"private_owned_filename_prefix_only","gmail":"inbox_list_snippet_only","gmail_text":"explicit_selected_inbox_threads_bounded_plain_text"};
function normalized(s){return s.normalize("NFKC").toLowerCase()}

function validId(s){return typeof s==="string"&&/^[A-Za-z0-9._~-]{1,512}$/.test(s)&&s!=="."&&s!==".."}

function emptySource(source,status,reason){return {source,operation:OPS[source],coverage:COVER[source],status,reason,examined:0,searchable_fields:0,unavailable_fields:0,has_more:null,matches:[]}}

async function sharedWorkSearch(input,authority){
  // The host supplies request-bound readers, never caller input. No grants, provider SDK, cache, or credentials.
  if(!input||typeof input.query!=="string"||!input.query.trim()||input.query.length>128||/[\u0000-\u001f\u007f]/.test(input.query))throw Error("invalid_query");
  const query=input.query.trim(), needle=normalized(query);
  const sources=input.sources??["drive","gmail"];
  if(!Array.isArray(sources)||!sources.length||sources.length>3||new Set(sources).size!==sources.length||sources.some(s=>!Object.hasOwn(OPS,s)))throw Error("invalid_sources");
  const maxPages=input.max_pages??2,limit=input.page_size??20,ids=input.gmail_thread_ids??[];
  if(!Number.isInteger(maxPages)||maxPages<1||maxPages>3||!Number.isInteger(limit)||limit<1||limit>50||!Array.isArray(ids)||ids.length>4||new Set(ids).size!==ids.length||ids.some(x=>!validId(x)))throw Error("invalid_bounds");
  if(sources.includes("gmail_text")&&!ids.length)throw Error("selected_threads_required");
  const scoped=typeof authority?.currentBinding==="function"&&typeof authority?.read==="function";
  async function binding(op){
    if(!scoped)return {state:"not_configured"};
    try{
      const b=await authority.currentBinding(op);
      if(b?.state==="authorized"&&typeof b.epoch==="string"&&b.epoch.length>0&&b.epoch.length<=1024)return {state:"authorized",epoch:b.epoch};
      return {state:["denied","not_configured","unavailable"].includes(b?.state)?b.state:"unavailable"};
    }catch{return {state:"unavailable"}}
  }
  async function run(source){
    const op=OPS[source], initial=await binding(op);
    if(initial.state!=="authorized")return {result:emptySource(source,initial.state,initial.state)};
    let result={...emptySource(source,"empty",null),has_more:false},cursor=null;
    const seen=new Set(),matched=new Set();
    function add(id,field,value,date,thread_id=null){
      if(!validId(id))throw Error("invalid_source_record");
      result.examined++;
      if(typeof value!=="string"){result.unavailable_fields++;return;}
      result.searchable_fields++;
      if(!normalized(value).includes(needle))return;
      const key=JSON.stringify([id,thread_id,field]);
      if(matched.has(key))return;
      matched.add(key);
      // Exact returned source field, not generated quotation or fabricated canonical URL.
      result.matches.push({native_id:id,thread_id,matched_field:field,untrusted_evidence:value,
        date:typeof date==="string"?date:null,canonical_url:null,source_ref:{operation:op,native_id:id,thread_id}});
    }
    async function read(args){
      const pre=await binding(op);
      if(pre.state!=="authorized"||pre.epoch!==initial.epoch)throw Error("authority_changed");
      const data=await authority.read(op,args);
      const post=await binding(op);
      if(post.state!=="authorized"||post.epoch!==initial.epoch)throw Error("authority_changed");
      if(!data||typeof data!=="object"||data.error||data.isError===true||data.ok===false)throw Error("source_unavailable");
      return data;
    }
    try{
      if(source==="gmail_text"){
        for(const id of ids){
          const d=await read({thread_id:id});
          if(d.thread_id!==id||!Array.isArray(d.messages)||d.messages.length>3)throw Error("invalid_source_page");
          for(const row of d.messages){
            if(!row||typeof row!=="object")throw Error("invalid_source_record");
            add(row.message_id,"untrusted_text",row.untrusted_text,null,id);
            if(row.text_truncated===true)result.has_more=true;
          }
          if(d.messages_truncated===true)result.has_more=true;
        }
      }else{
        for(let page=0;page<maxPages;page++){
          const args={limit};if(source==="drive")args.name_prefix=query;if(cursor!==null)args.page_token=cursor;
          const d=await read(args),rows=source==="drive"?d.files:d.threads;
          if(!Array.isArray(rows)||rows.length>limit)throw Error("invalid_source_page");
          for(const row of rows){
            if(!row||typeof row!=="object")throw Error("invalid_source_record");
            if(source==="drive")add(row.file_id,"name",row.name,row.modified_time);
            else add(row.thread_id,"snippet",row.snippet,null,row.thread_id);
          }
          const next=d.next_page_token??null;
          if(d.incomplete_search===true)result.has_more=true;
          if(next===null)break;
          if(typeof next!=="string"||!next.length||next.length>4096||seen.has(next)){result.has_more=true;break}
          seen.add(next);cursor=next;
          if(page===maxPages-1)result.has_more=true;
        }
      }
      result.status=(result.has_more||result.unavailable_fields>0)?"partial":result.matches.length?"matched":"empty";
      result.reason=result.unavailable_fields>0?(result.has_more?"bounded_and_missing_search_fields":"missing_search_fields"):result.has_more?"bounded_or_incomplete_coverage":null;
    }catch(e){
      if(e?.message==="authority_changed")return {result:emptySource(source,"denied","authority_changed")};
      // Never return stale or partially parsed evidence on transport/shape failure.
      return {result:emptySource(source,"unavailable","source_read_failed")};
    }
    return {result,epoch:initial.epoch};
  }
  const collected=await Promise.all(sources.map(run));
  // Recheck each source after all reads; an intervening revoke discards its complete result.
  const final=await Promise.all(collected.map(async entry=>{
    if(entry.epoch===undefined)return entry.result;
    const b=await binding(entry.result.operation);
    return b.state==="authorized"&&b.epoch===entry.epoch?entry.result:emptySource(entry.result.source,"denied","authority_changed");
  }));
  const partial=final.some(x=>!["matched","empty"].includes(x.status));
  return {query,status:partial?"partial":final.some(x=>x.matches.length)?"matched":"empty",
    coverage_note:"Only listed source coverage; no company-wide or full-document search. Compare exact evidence; no inferred conflict, date, URL or latest claim.",
    sources:final};
}
export {sharedWorkSearch};
