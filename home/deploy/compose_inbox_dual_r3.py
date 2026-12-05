"""Compose exact ordinary/protected source and existing private broker.
Writes only this stage, never live files.
"""
from pathlib import Path
import hashlib,json,re
D=Path(__file__).parent
H=lambda b:hashlib.sha256(b).hexdigest()
PINS={"ordinary":"978884fbf70e0c5e9cc1169013c4750170f89a22ebd9e8ebf67b52444cd2e9c8",
"protected":"40afcd015a8aea79920836c03546bc0c0b9080f7220b4f5821da915cf94bfe7b",
"broker":"b056015f23d2041c3640889bb64868646e4c633b6ea434d5c41845af030b85ba"}
def once(s,a,b):
    if s.count(a)!=1:raise ValueError(("source marker mismatch",a[:100],s.count(a)))
    return s.replace(a,b,1)
def source(name,ext):
    raw=(D/(name+".base."+ext)).read_bytes()
    if H(raw)!=PINS[name]:raise ValueError("base changed "+name)
    return raw.decode()
def build(name):
    s=source(name,"mjs")
    helper=(D/"home/app/core_inbox_registration.mjs").read_text()
    marker="async function accountFor(req){"
    s=once(s,marker,helper+"\n"+marker)
    # This marker is inside the successfully verified OAuth branch, AFTER
    # protected Core's existing admission checks. Never read unverified JWT.
    marker='    const uid=String(payload.sub||"");\n    if(!uid) return null;'
    s=once(s,marker,marker+'\n    inboxVerifiedPrincipal(req,payload);')
    s=once(s,"function makeMcp(userId,coreRequestMeta={}){",
        "function makeMcp(userId,coreRequestMeta={},inboxPrincipal=null){")
    # Register after existing wrapper so all normal per-route policies apply.
    marker="    return registerOriginal(toolName,...args);\n  };"
    transport="inboxOwnerTransport" if name=="ordinary" else 'req=>inboxPrivateTransport(req,"/state/public-browser-rpc.sock")'
    s=once(s,marker,marker+"\n  inboxRegisterPort(s,userId,inboxPrincipal,coreRequestMeta,"+transport+");")
    marker='const mcp=makeMcp(user.id,mcpBody?.method==="tools/call"?mcpBody.params?._meta||{}:{});'
    s=once(s,marker,'const mcp=makeMcp(user.id,mcpBody?.method==="tools/call"?mcpBody.params?._meta||{}:{},inboxPrincipals.get(req));')
    # The shared authority owns Inbox write custody. Do not layer a second
    # per-port R613 journal over it. All existing ingress/admission/preference
    # checks still run first; other tools retain their exact prior wrappers.
    marker='      return coreR613Run(userId,toolName,input,coreRequestMeta'
    assert s.count(marker)==1
    s=s.replace(marker,'      if(toolName==="inbox_reply")return original(input,...rest);\n'+marker,1)
    if name=="ordinary":
        a=re.search(r"^const CORE_CATALOG=.*;$",s,re.M).group()
        s=once(s,a,a[:-2]+",...INBOX_PORT_DESCRIPTORS];")
        a='const CORE_CURRENT_EXPECTED_NAMES=[...CORE_EXPECTED_NAMES.filter(n=>n!=="critic_send"),"audio_analyze","chat_bridge_register_metadata"];'
        s=once(s,a,a[:-2]+",...INBOX_PORT_NAMES];")
    else:
        a=re.search(r"^const PUBLIC_CORE_ALLOWED_TOOLS = new Set\(\[.*\]\);$",s,re.M).group()
        before=json.loads(a[a.index("["):a.rindex("]")+1])
        assert len(before)==166 and not set(before)&{"inbox_list","inbox_history","inbox_reply"}
        s=once(s,a,a[:-3]+",...INBOX_PORT_NAMES]);")
        a=re.search(r"^  s.server.setRequestHandler\(ListToolsRequestSchema,async\(\)=>\(\{tools:\[.*$",s,re.M).group()
        s=once(s,a,once(a,"P034_H2_DISABLED_DESCRIPTOR].filter","P034_H2_DISABLED_DESCRIPTOR,...INBOX_PORT_DESCRIPTORS].filter"))
    out=D/(name+".candidate.mjs");out.write_text(s)
    return H(out.read_bytes())
def broker():
    s=source("broker","py")
    marker='    action=req.get("action");scope=req.get("scope");a=req.get("args")'
    s=once(s,marker,marker+'''
    if action=="luch_inbox":
        # Fixed internal action only; existing browser actions untouched.
        # The existing private Unix socket is not exposed as MCP input.
        try:
            import sys
            root="/home/lenar/.local/lib/luch-inbox-core"
            if root not in sys.path:sys.path.insert(0,root)
            from home.app.core_inbox_bridge import broker_call
            return broker_call(scope,a)
        except Exception:return error("provider_transport_unavailable",503)''')
    compile(s,"broker.candidate.py","exec")
    out=D/"broker.candidate.py";out.write_text(s);return H(out.read_bytes())
if __name__=="__main__":
    print(json.dumps({k:build(k) for k in ("ordinary","protected")}|{"broker":broker()}))
