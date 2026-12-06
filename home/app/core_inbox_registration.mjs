// Shared MCP registration source, composed into both current Core registries.
// No caller-controlled account identity, token, server path or provider grant.
const INBOX_PORT_NAMES=["inbox_list","inbox_history","inbox_reply"];
const inboxPrincipals=new WeakMap();
function inboxVerifiedPrincipal(req,payload){
  // JWT verification/admission was performed by accountFor before this call.
  const vals=[payload?.sub,payload?.client_id,payload?.session_id];
  if(vals.every(x=>typeof x==="string"&&x.length>0&&x.length<=512&&x.trim()===x))
    inboxPrincipals.set(req,Object.freeze({subject:vals[0],client:vals[1],session:vals[2]}));
}
const INBOX_CURSOR_JSON={type:"object",additionalProperties:false,required:["connection","position"],
  properties:{connection:{type:"string",pattern:"^[0-9a-f]{64}$"},position:{oneOf:[{type:"integer",minimum:0,maximum:1000},{type:"string",minLength:1,maxLength:4096}]}}};
const INBOX_THREAD_JSON={type:"object",additionalProperties:false,required:["provider","id","connection","parent_cursor","parent_limit"],
  properties:{provider:{enum:["instagram","avito"]},id:{type:"string",minLength:1,maxLength:512},connection:{type:"string",pattern:"^[0-9a-f]{64}$"},parent_cursor:{oneOf:[INBOX_CURSOR_JSON,{type:"null"}]},parent_limit:{oneOf:[{type:"integer",minimum:1,maximum:50},{type:"null"}]}}};
const INBOX_LIMIT_JSON={type:"integer",minimum:1,maximum:50};
const INBOX_SOURCE_JSON={type:"object",additionalProperties:false,required:["message_id"],
  properties:{message_id:{type:"string",minLength:1,maxLength:512},revision:{type:"string",pattern:"^[0-9a-f]{64}$"}}};
const INBOX_PORT_DESCRIPTORS=[
  {name:"inbox_list",title:"List Inbox conversations",description:"Unified Instagram and Avito conversations; connected accounts only. Each provider has a separate status and cursor.",
   inputSchema:{type:"object",additionalProperties:false,required:["providers"],properties:{providers:{type:"array",items:{enum:["instagram","avito"]},minItems:1,maxItems:2,uniqueItems:true},limit:INBOX_LIMIT_JSON,cursors:{type:"object",additionalProperties:false,properties:{instagram:INBOX_CURSOR_JSON,avito:INBOX_CURSOR_JSON}}}},annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:true}},
  {name:"inbox_history",title:"Read Inbox history",description:"Read an authorized conversation page. To quote or reopen an original message on this page, pass source.message_id. The result includes a replayable source_call and identifies changed revisions. On the first page, suggested_action may propose checking an order, payment or access, or arranging a meeting based on the latest incoming message. Its source_call reopens the evidence.",inputSchema:{type:"object",additionalProperties:false,required:["thread"],properties:{thread:INBOX_THREAD_JSON,cursor:INBOX_CURSOR_JSON,limit:INBOX_LIMIT_JSON,source:INBOX_SOURCE_JSON}},annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:true}},
  {name:"inbox_reply",title:"Reply to Inbox conversation",description:"Send a text reply to an exact inbound Instagram message. Requires connected provider, existing task operation id and shared receipt boundary; provider acceptance is not delivery. Avito remains read only.",
   inputSchema:{type:"object",additionalProperties:false,required:["thread","inbound_message_id","message"],properties:{thread:INBOX_THREAD_JSON,cursor:INBOX_CURSOR_JSON,limit:INBOX_LIMIT_JSON,inbound_message_id:{type:"string",minLength:1,maxLength:512},message:{type:"string",minLength:1}}},annotations:{readOnlyHint:false,destructiveHint:false,idempotentHint:false,openWorldHint:true}}
];
function inboxPortError(error){return {isError:true,content:[{type:"text",text:JSON.stringify({ok:false,error})}]}}
function inboxRegisterPort(s,userId,principal,requestMeta,invoke){
  const hash=z.string().regex(/^[0-9a-f]{64}$/),cursor=z.object({connection:hash,position:z.union([z.number().int().min(0).max(1000),z.string().min(1).max(4096)])}).strict();
  const thread=z.object({provider:z.enum(["instagram","avito"]),id:z.string().min(1).max(512),connection:hash,parent_cursor:cursor.nullable(),parent_limit:z.number().int().min(1).max(50).nullable()}).strict();
  const limit=z.number().int().min(1).max(50).optional();
  const schemas={
    inbox_list:{providers:z.array(z.enum(["instagram","avito"])).min(1).max(2),limit,cursors:z.object({instagram:cursor.optional(),avito:cursor.optional()}).strict().optional()},
    inbox_history:{thread,cursor:cursor.optional(),limit,source:z.object({message_id:z.string().min(1).max(512),revision:hash.optional()}).strict().optional()},
    inbox_reply:{thread,cursor:cursor.optional(),limit,inbound_message_id:z.string().min(1).max(512),message:z.string().min(1)}
  };
  for(const d of INBOX_PORT_DESCRIPTORS){
    s.registerTool(d.name,{title:d.title,description:d.description,inputSchema:schemas[d.name],annotations:d.annotations,_meta:appToolMeta},async(args)=>{
      if(!principal||principal.subject!==userId)return inboxPortError("provider_authenticated_client_required");
      const operation_id=d.name==="inbox_reply"?requestMeta?.["luch/operation_id"]:null;
      if(d.name==="inbox_reply"&&(typeof operation_id!=="string"||!operation_id||operation_id.length>200))
        return inboxPortError("provider_operation_id_required");
      const req={principal,operation:d.name,args,operation_id};
      let result;
      try{result=await invoke(req)}catch{return inboxPortError("provider_transport_unavailable")}
      if(result?.ok!==true){
        const code=typeof result?.error==="string"&&/^(?:inbox|instagram|avito|provider|authority|operation)_[a-z0-9_]{1,80}$/.test(result.error)?result.error:"provider_operation_unavailable";
        return inboxPortError(code);
      }
      return jsonText(result.result);
    });
  }
}
async function inboxOwnerTransport(req){
  // Reads reuse the existing fixed host executor. Never put a reply body into
  // argv. Writes use the same private broker and durable provider authority as
  // protected Core; existing release config must mount only its Unix socket.
  if(req.operation==="inbox_reply")return inboxPrivateTransport(req,"/run/luch-inbox-provider.sock");
  const r=await executeServerDirect("server_exec",{
    argv:["/usr/bin/python3","-m","home.app.core_inbox_bridge",JSON.stringify(req)],
    cwd:"/home/lenar/.local/lib/luch-inbox-core",timeoutSeconds:60});
  if(r?.ok!==true||r?.exit_code!==0||r?.stdout_truncated===true)return {ok:false,error:"provider_transport_unavailable"};
  try{return JSON.parse(r.stdout)}catch{return {ok:false,error:"provider_response_invalid"}}
}
async function inboxPrivateTransport(req,socketPath){
  const net=await import("node:net");
  const scope=crypto.createHash("sha256").update("luch-browser-exchange-v1:"+req.principal.subject).digest("hex");
  return new Promise(resolve=>{
    let done=false,bytes=0,chunks=[];
    const socket=net.createConnection({path:socketPath});
    const finish=r=>{if(done)return;done=true;socket.destroy();resolve(r)};
    socket.setTimeout(75000);
    socket.on("connect",()=>socket.write(JSON.stringify({scope,action:"luch_inbox",args:req})+"\n"));
    socket.on("data",b=>{bytes+=b.length;if(bytes>8*1024*1024)return finish({ok:false,error:"provider_response_too_large"});chunks.push(b);
      if(b.includes(10)){try{finish(JSON.parse(Buffer.concat(chunks).toString("utf8")))}catch{finish({ok:false,error:"provider_response_invalid"})}}});
    socket.on("error",()=>finish({ok:false,error:"provider_transport_unavailable"}));
    socket.on("timeout",()=>finish({ok:false,error:"provider_transport_unconfirmed"}));
    socket.on("end",()=>finish({ok:false,error:"provider_transport_unconfirmed"}));
  });
}
