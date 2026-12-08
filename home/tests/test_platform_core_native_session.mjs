import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import vm from "node:vm";
const [old,src]=process.argv.slice(2).map(p=>fs.readFileSync(p,"utf8"));
const u="30000000-0000-0000-0000-000000000001",c="20000000-0000-0000-0000-000000000001",d="20000000-0000-0000-0000-000000000002",s="50000000-0000-0000-0000-000000000001";
const issuer="https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1";
let mode="active",calls=0,redirects=0,n=0;
const srv=http.createServer((q,r)=>{
 if(q.url==="/redirect"){redirects++;r.end("{}");return;}
 calls++;assert.equal(q.url,"/oauth/userinfo");assert.equal(q.headers.authorization,"Bearer fixture");
 assert.equal(q.headers.apikey,"fixture-key");
 if(mode==="redirect"){r.writeHead(302,{location:"/redirect"});r.end();return;}
 r.writeHead(({revoked:403,unavailable:503,rate:429})[mode]||200,{"content-type":"application/json"});
 r.end(mode==="malformed"?"bad":JSON.stringify({sub:mode==="wrong"?d:u}));
});
await new Promise(r=>srv.listen(0,"127.0.0.1",r));
let payload={sub:u,client_id:c,session_id:s,role:"authenticated"},admitted=true;
function setup(text,modern){
 const ctx={bearer:()=>"fixture",AUTH_MODE:"oauth",JWKS:{},OAUTH_ISSUER:issuer,OAUTH_AUDIENCE:"authenticated",
 SUPABASE_PUBLISHABLE_KEY:"fixture-key",PUBLIC_CORE_ACTIVE:true,CORE_ALLOWED_CLIENT_IDS:new Set([c,d]),
 coreAdmittedSubject:()=>admitted,jwtVerify:async()=>({payload}),accounts:new Map(),console,AbortSignal,
 fetch:async(url,opt)=>{assert.equal(url,issuer+"/oauth/userinfo");assert.equal(opt.redirect,"error");
 if(mode==="network")throw Error("fixture");return fetch("http://127.0.0.1:"+srv.address().port+"/oauth/userinfo",opt)}};
 vm.createContext(ctx);
 vm.runInContext(text.slice(text.indexOf(modern?"const nativeOAuthContext =":"async function accountFor(req){"),text.indexOf("const LUCH_CANONICAL_OAUTH_METADATA="))+"\nthis.run=accountFor;"+(modern?"this.status=nativeOAuthStatus;this.identity=r=>nativeOAuthContext.get(r);":""),ctx);
 return ctx;
}
function pass(name){n++;console.log("PASS",name);}
try{
 const prior=setup(old,false),x=setup(src,true);
 mode="revoked";assert.equal((await prior.run({url:"/mcp"})).id,u);assert.equal(calls,0);pass("baseline lacks native check");
 async function run(url="/mcp"){const req={url};return [await x.run(req),x.status(req),req]}
 mode="active";let [user,status,req]=await run();assert.equal(user.id,u);assert.equal(status,"active");pass("active");
 for(const m of ["revoked","wrong","unavailable","rate","malformed","redirect","network"]){mode=m;let [a,b]=await run();assert.equal(a,null);assert.equal(b,["revoked","wrong"].includes(m)?"denied":"unavailable");pass(m);}
 assert.equal(redirects,0);pass("redirect not followed");
 let before=calls;mode="active";payload.session_id="00000000-0000-0000-0000-000000000000";assert.equal((await run())[0],null);assert.equal(calls,before);pass("nil session");
 payload.session_id=s;payload.client_id=u;assert.equal((await run())[0],null);assert.equal(calls,before);pass("existing client admission");
 payload.client_id=c;admitted=false;assert.equal((await run())[0],null);assert.equal(calls,before);pass("existing subject admission");
 admitted=true;payload.client_id=d;let [second,,secondReq]=await run();assert.equal(second.id,u);assert.equal(x.identity(secondReq).clientId,d);assert.equal(x.identity(req).clientId,c);pass("per-request app identity");
 before=calls;mode="revoked";assert.equal((await run("/v1/pairing/create"))[0].id,u);assert.equal(calls,before);pass("pairing unchanged");
 assert.ok(src.includes('if(!getUser && nativeOAuthStatus(req)==="unavailable")return send(res,503'));
 assert.ok(src.includes('if(nativeOAuthStatus(req)==="unavailable")return send(res,503'));pass("503 response branches");
 assert.equal(n,16);console.log("TOTAL",n);
}finally{await new Promise(r=>srv.close(r));}
