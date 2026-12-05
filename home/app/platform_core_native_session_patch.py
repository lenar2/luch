"""Prepare an exact-source candidate for the existing public Core R5.
Never writes the mounted source. The operator owns production release.
Native session existence is not an Authority grant or an original-consent witness.
"""
import hashlib
from pathlib import Path
import sys

BASE = "4e7ba20569aba28d86050da9a0165875121eca31e12b9aeefae67b8011f5a86b"
HELPER = r'''
// App identity stays request-local; never merge it into the shared subject account.
const nativeOAuthContext = new WeakMap();
function nativeOAuthUuid(v) {
  return typeof v==="string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(v)
    && v!=="00000000-0000-0000-0000-000000000000";
}
async function nativeOAuthSessionStatus(tok,payload){
  if(![payload.sub,payload.client_id,payload.session_id].every(nativeOAuthUuid))return "denied";
  // Use only the already configured issuer; never forward a bearer to redirects.
  if(OAUTH_ISSUER!=="https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1" || !SUPABASE_PUBLISHABLE_KEY)
    return "unavailable";
  try{
    const reply=await fetch(OAUTH_ISSUER+"/oauth/userinfo",{
      method:"GET",redirect:"error",cache:"no-store",
      headers:{authorization:"Bearer "+tok,apikey:SUPABASE_PUBLISHABLE_KEY,accept:"application/json"},
      signal:AbortSignal.timeout(4000)
    });
    if(reply.status===401 || reply.status===403){await reply.body?.cancel();return "denied";}
    if(reply.status!==200){await reply.body?.cancel();return "unavailable";}
    const result=await reply.json();
    return result?.sub===payload.sub?"active":"denied";
  }catch{return "unavailable";}
}
function nativeOAuthStatus(req){return nativeOAuthContext.get(req)?.status;}
'''
def replace_once(text, old, new):
    if text.count(old)!=1:
        raise ValueError("unexpected source marker")
    return text.replace(old,new,1)

def compose(data):
    if hashlib.sha256(data).hexdigest()!=BASE:
        raise ValueError("live source changed; rebase required")
    text=data.decode("utf-8")
    text=replace_once(text,"async function accountFor(req){",HELPER+"\nasync function accountFor(req){")
    old="      if(!coreAdmittedSubject(payload.sub))return null;\n"
    text=replace_once(text,old,old+'''      if(String(req.url||"").split("?")[0].startsWith("/mcp")){
        const status=await nativeOAuthSessionStatus(tok,payload);
        nativeOAuthContext.set(req,Object.freeze({status,subject:payload.sub,
          clientId:payload.client_id,sessionId:payload.session_id}));
        if(status!=="active")return null;
      }
''')
    old='      if(!getUser)return send(res,401,{jsonrpc:"2.0",error:{code:-32001,message:"Unauthorized"},id:null},{"www-authenticate":accountChallenge(req)});'
    text=replace_once(text,old,'''      if(!getUser && nativeOAuthStatus(req)==="unavailable")return send(res,503,{jsonrpc:"2.0",error:{code:-32002,message:"OAuth issuer temporarily unavailable"},id:null});
'''+old)
    old='    if(!user){\n      if(mcpBody?.method==="tools/call")'
    text=replace_once(text,old,'''    if(!user){
      if(nativeOAuthStatus(req)==="unavailable")return send(res,503,{jsonrpc:"2.0",error:{code:-32002,message:"OAuth issuer temporarily unavailable"},id:mcpBody?.id??null});
      if(mcpBody?.method==="tools/call")''')
    return text.encode("utf-8")

if __name__=="__main__":
    src,dest=map(Path,sys.argv[1:])
    if src.resolve()==dest.resolve():
        raise SystemExit("stage destination must differ from source")
    with dest.open("xb") as f:
        f.write(compose(src.read_bytes()))
    print(hashlib.sha256(dest.read_bytes()).hexdigest())
