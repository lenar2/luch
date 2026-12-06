import {sharedWorkSearch} from "../app/core_f250_shared_work_search.mjs";
const OPS={"drive":"google_drive_search_owned_file_metadata","gmail":"gmail_list_inbox_threads","gmail_text":"gmail_read_inbox_thread_text"};
async function fixtureTests(fn){
  const assert=(x,msg)=>{if(!x)throw Error(msg)};
  const calls=[],scope={drive:"a",gmail:"b",gmail_text:"c"};
  const reverse=Object.fromEntries(Object.entries(OPS).map(([k,v])=>[v,k]));
  const authority={currentBinding:async op=>scope[reverse[op]]?{state:"authorized",epoch:scope[reverse[op]]}:{state:"not_configured"},
    read:async(op,args)=>{calls.push([op,args]);if(op===OPS.drive)return {files:[{file_id:"d1",name:"Acme price 100",modified_time:"2026-12-01T10:00:00Z"}],next_page_token:null};
    if(op===OPS.gmail)return args.page_token?{threads:[{thread_id:"g2",snippet:"Acme price 120"}],next_page_token:null}:{threads:[{thread_id:"g1",snippet:"Unrelated"}],next_page_token:"g-next"};
    return {thread_id:args.thread_id,messages:[{message_id:"m1",untrusted_text:"Acme price 125",text_truncated:false}],messages_truncated:false}}};
  let r=await fn({query:"Acme"},authority);
  assert(r.status==="matched"&&r.sources[0].matches[0].native_id==="d1"&&r.sources[1].matches[0].native_id==="g2","two sources distinct evidence");
  assert(r.sources[1].matches[0].canonical_url===null&&r.sources[1].matches[0].date===null,"no fabricated metadata");
  assert(calls.some(([op,a])=>op===OPS.gmail&&a.page_token==="g-next")&&!calls.some(([op,a])=>op===OPS.drive&&a.page_token),"independent pagination");
  r=await fn({query:"Acme",max_pages:1},authority);assert(r.status==="partial"&&r.sources[1].has_more,"bounded coverage");
  scope.gmail=null;r=await fn({query:"Acme"},authority);assert(r.status==="partial"&&r.sources[1].status==="not_configured"&&r.sources[0].matches.length===1,"disconnected not false empty");
  scope.gmail="b";let changed=false;
  r=await fn({query:"Acme"}, {...authority,read:async(op,args)=>{const d=await authority.read(op,args);if(op===OPS.drive){scope.drive="new";changed=true}return d}});
  assert(changed&&r.sources[0].status==="denied"&&!r.sources[0].matches.length&&r.sources[1].matches.length===1,"revoke or rebind discards data");
  r=await fn({query:"Acme",sources:["gmail_text"],gmail_thread_ids:["g2"]},authority);assert(r.sources[0].matches[0].thread_id==="g2"&&r.sources[0].matches[0].native_id==="m1","selected text");
  r=await fn({query:"No match"},authority);assert(r.status==="empty","bounded empty");
  r=await fn({query:"Acme"},{});assert(r.status==="partial"&&r.sources.every(x=>x.status==="not_configured"),"no host authority no read");
  const mutable={state:"authorized",epoch:"before"};
  r=await fn({query:"Acme",sources:["drive"]},{currentBinding:async()=>mutable,read:async()=>{mutable.epoch="after";return {files:[{file_id:"d2",name:"Acme private"}]}}});
  assert(r.sources[0].status==="denied"&&!r.sources[0].matches.length,"in-place binding mutation denied");
  let reads=0;
  r=await fn({query:"Acme",sources:["drive"]},{currentBinding:async()=>({state:++reads>=4?"denied":"authorized",epoch:"old"}),read:async()=>({files:[{file_id:"d3",name:"Acme private"}]})});
  assert(r.sources[0].status==="denied"&&!r.sources[0].matches.length,"final revalidation after read");
  return 11;
}
console.log(await fixtureTests(sharedWorkSearch),"F250 assertions PASS");
