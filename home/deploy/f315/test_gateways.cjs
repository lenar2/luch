/* Test the exact live-derived candidate scripts with their installed Zod. */
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {createRequire} = require('node:module');
const [sourceFile, dependencyBase, route] = process.argv.slice(2);
const {z} = createRequire(dependencyBase)('zod');
const source = fs.readFileSync(sourceFile, 'utf8');
const cut = (start, end) => {
  const at = source.indexOf(start);
  assert(at >= 0);
  const until = source.indexOf(end, at);
  assert(until > at);
  return source.slice(at, until);
};
const registration = cut('const INBOX_CURSOR_JSON=', 'const inboxBearers =');
const ctx = vm.createContext({z, appToolMeta:{}, jsonText: value => value});
vm.runInContext(registration + '\nglobalThis.api = {reg:inboxRegisterPort, desc:INBOX_PORT_DESCRIPTORS}',ctx);
const descriptors = ctx.api.desc;
assert.deepEqual(Array.from(descriptors, x=>x.name),['inbox_list','inbox_history','inbox_reply']);
assert.deepEqual(Array.from(descriptors[1].inputSchema.properties.source.required), ['message_id']);
const thread = {provider:'instagram',id:'thread',connection:'a'.repeat(64),parent_cursor:null,parent_limit:9};
const principal = {subject:'synthetic',client:'fixture-app',session:'fixture-session',resource:route};
const inputs = {thread, cursor:{connection:thread.connection,position:'page2'}, limit:3, source:{message_id:'m',revision:'b'.repeat(64)}};
(async()=>{
 const handlers=new Map(), calls=[];
 const reg={registerTool:(name, opts, fn)=>handlers.set(name,{schema:z.object(opts.inputSchema),fn})};
 ctx.api.reg(reg,principal.subject,principal,{},async req=>{calls.push(req);return {ok:true,result:{source_state:'current'}};});
 const {schema,fn}=handlers.get('inbox_history');
 assert.equal(schema.safeParse({thread}).success,true);
 for(const s of [{},{message_id:'m',revision:'no'},{message_id:'x'.repeat(513)},{message_id:'m',other:1}])
    assert.equal(schema.safeParse({thread, source:s}).success,false);
 assert.deepEqual(await fn(schema.parse(inputs)),{source_state:'current'});
 assert.equal(calls.length,1);
 assert.deepEqual(calls[0].args,inputs);
 assert.equal(calls[0].principal,principal);
 assert.equal(calls[0].operation_id,null);
 ctx.api.reg(reg,'other-account',principal,{},async()=>{throw Error('Provider should not run');});
 const denied=await handlers.get('inbox_history').fn(inputs);
 assert.equal(denied.isError,true);
 assert.equal(JSON.parse(denied.content[0].text).error,'provider_authenticated_client_required');
 console.log('PASS '+route+' real registration and Zod');
})().catch(e=>{console.error(e);process.exitCode=1;});
