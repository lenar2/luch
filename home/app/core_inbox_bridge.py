"""Fixed host provider bridge for the two existing Core MCP runtimes.

The authenticated Core ingress supplies the principal. An installed existing
Authority adapter supplies authorize/resolve and the shared durable operation
boundary. No connection is manufactured from MCP arguments, no credential is
returned, no standalone listener, no new journal. A missing provider link is
a real setup state; reads from other providers remain independent.
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import hashlib

from . import unified_inbox as inbox
from . import avito_inbox as av
from . import instagram_professional as ig
from . import instagram_direct_reply as direct
from . import core_native_read as native_read

AUTHORITY_PATH=Path("/home/lenar/.local/lib/luch-provider-authority/provider_authority.py")
PROVIDER_OPERATION={
    "instagram_conversations":"instagram","instagram_messages":"instagram",
    direct.OP:"instagram",av.LIST_CHATS:"avito",av.READ_CHAT:"avito"}
SAFE_CODE=re.compile(r"^(?:inbox|instagram|avito|provider|authority|operation)_[a-z0-9_]{1,80}$")
MAX_REQUEST=1024*1024

def _ident(x):
    return isinstance(x,str) and 0<len(x)<=512 and x.strip()==x and all(ord(c)>=32 for c in x)

def _error(code):
    return {"ok":False,"error":code}

def _validate(req):
    if not isinstance(req,dict) or set(req)!={"principal","operation","args","operation_id"}:
        raise ValueError("provider_invalid_request")
    p=req["principal"]
    if not isinstance(p,dict) or set(p)!={"subject","client","session","resource"} or not all(_ident(p[k]) for k in p) or p["resource"] not in ("https://api.lenarsalimov.ru/luch/mcp","https://api.lenarsalimov.ru/luch/core/mcp"):
        raise ValueError("provider_invalid_principal")
    op=req["operation"]
    if not isinstance(op,str) or op not in (*inbox.OPERATIONS, *native_read.OPERATIONS, "__catalog") or not isinstance(req["args"],dict):
        raise ValueError("provider_invalid_operation")
    if op=="__catalog" and req["args"]:
        raise ValueError("provider_invalid_request")
    key=req["operation_id"]
    if op==inbox.REPLY:
        if not _ident(key) or len(key)>200:raise ValueError("provider_operation_id_required")
    elif key is not None:raise ValueError("provider_invalid_operation_id")
    return p,op,req["args"],key

def granted_inbox_names(p, authority):
    """Discover current account/client grants only; never perform provider IO."""
    if authority is None:
        return []
    def eligible(workflow, native, provider):
        try:
            if not authority.authorize(p, workflow):
                return False
            def resolve(subject,client,operation):
                if (subject,client,operation)!=(p["subject"],p["client"],native):
                    return None
                return authority.resolve(p,native)
            if provider=="avito":
                av._current_binding(p["subject"],p["client"],native,resolve)
            else:
                b,_=inbox._binding(p["subject"],p["client"],provider,native,resolve)
                ig._id(b.ig_user_id)
                if not isinstance(b.token,str) or not b.token or any(c.isspace() for c in b.token):
                    return False
                version=authority.instagram_version(p)
                if not isinstance(version,str) or not re.fullmatch(r"v[0-9]{1,3}\.0",version):
                    return False
            return bool(authority.authorize(p,workflow))
        except Exception:
            return False
    result=[]
    for op,ig_op,av_op in ((inbox.LIST,"instagram_conversations",av.LIST_CHATS),
                           (inbox.HISTORY,"instagram_messages",av.READ_CHAT)):
        if eligible(op,ig_op,"instagram") or eligible(op,av_op,"avito"):
            result.append(op)
    if callable(getattr(authority,"dispatch_once",None)) and eligible(inbox.REPLY,direct.OP,"instagram"):
        result.append(inbox.REPLY)
    return result

def granted_provider_names(p, authority):
    """Reuse the existing R5 batch authority for discovery.
    R5's current response contains only Inbox grants; native names become
    candidates only when the same Authority actually reports them.
    Native typed binding checks still run on every reported native operation.
    Never retry a failed batch with per-operation remote calls.
    """
    if authority is None:
        return []
    batch=getattr(authority,"granted_tools",None)
    if not callable(batch):
        # Existing isolated / pre-batch authority contract.
        return granted_inbox_names(p,authority)+native_read.granted_names(p,authority)
    try:
        rows=batch(p)
        if not isinstance(rows,list) or any(not isinstance(x,str) for x in rows):
            return []
        allowed=set(rows)
        return sorted(allowed & set(inbox.OPERATIONS))+native_read.granted_names(p,authority,candidates=allowed)
    except Exception:
        return []


def dispatch(req,authority,*,ig_get=ig._get,avito_get=av._get,ig_post=direct._post,clock=None):
    """authority is the server-side connection/grant owner, NOT a tool argument.
    authorize(principal, workflow_op) checks the current same-account/client
    application permission. resolve(principal, native_op) returns a current
    provider Binding only after its verified OAuth connection and scope.
    dispatch_once(principal, operation_id, intent, invoke) is the existing
    *shared* persistent receipt barrier, not a local in-memory fallback.
    """
    try:
        p,op,args,key=_validate(req)
        if op=="__catalog":
            return {"ok":True,"result":{"granted_tools":granted_provider_names(p,authority)}}
        if authority is None:
            return _error("provider_authority_unconfigured")
        if not authority.authorize(p,op):
            return _error("provider_not_authorized")
        if op in native_read.OPERATIONS:
            return {"ok":True,"result":native_read.execute(p,op,args,authority)}
        def resolve(s,c,native):
            if (s,c)!=(p["subject"],p["client"]) or native not in PROVIDER_OPERATION:
                return None
            if not authority.authorize(p,op):
                return None
            return authority.resolve(p,native)
        use_ig=("instagram" in args.get("providers",[]) if isinstance(args.get("providers"),list)
                else isinstance(args.get("thread"),dict) and args["thread"].get("provider")=="instagram")
        # A missing Instagram configuration must not erase a valid Avito page.
        version=None
        if use_ig:
            try:version=authority.instagram_version(p)
            except Exception:pass
        dispatch_once=None
        if op==inbox.REPLY:
            durable=getattr(authority,"dispatch_once",None)
            if not callable(durable):
                return _error("provider_shared_receipt_unconfigured")
            def dispatch_once(operation_id,intent,invoke):
                if not authority.authorize(p,op):
                    raise inbox.InboxError("inbox_not_authorized")
                return durable(p,operation_id,intent,invoke)
        opts={"resolve":resolve,"version":version,"operation_id":key,
            "dispatch_once":dispatch_once,"ig_get":ig_get,"avito_get":avito_get,"ig_post":ig_post}
        if clock is not None:opts["clock"]=clock
        result=inbox.execute(p["subject"],p["client"],op,args,**opts)
        return {"ok":True,"result":result}
    except native_read.ERRORS as e:
        code=str(e)
        return _error(code if re.fullmatch(r"(?:gmail|calendar|drive|sheets|docs|outlook|kommo|provider)_[a-z0-9_]{1,80}",code) else "provider_operation_failed")
    except (ValueError,inbox.InboxError,ig.ProviderError,av.ProviderError) as e:
        code=str(e)
        return _error(code if SAFE_CODE.fullmatch(code) else "provider_operation_failed")
    except Exception:
        return _error("provider_operation_unavailable")

def load_authority():
    """Load only the deployment-owned adapter of the existing Authority.
    This file is NOT installed by this release unless the existing Authority
    owner supplies its implementation. No arbitrary path in requests.
    """
    if not AUTHORITY_PATH.is_file():
        return None
    spec=importlib.util.spec_from_file_location("luch_existing_provider_authority",AUTHORITY_PATH)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def broker_call(scope,args,authority=None):
    """Restricted addition to the already trusted private public-Core RPC.
    Never accept a model-supplied principal in public MCP inputSchema.
    """
    try:
        p,_,_,_=_validate(args)
        expected=hashlib.sha256(("luch-browser-exchange-v1:"+p["subject"]).encode()).hexdigest()
        if scope!=expected:return _error("provider_scope_mismatch")
        return dispatch(args,load_authority() if authority is None else authority)
    except Exception:
        return _error("provider_operation_unavailable")

def main():
    # Existing direct-server route uses an exact fixed executable; no token or
    # credentials in arguments. Write requests are not accepted via this CLI
    # (message content must not be put into command-line telemetry).
    try:
        if len(sys.argv)!=2 or len(sys.argv[1].encode())>MAX_REQUEST:
            print(json.dumps(_error("provider_invalid_request")));return
        req=json.loads(sys.argv[1]);_,op,_,_=_validate(req)
        if op==inbox.REPLY:
            print(json.dumps(_error("provider_private_write_transport_required")));return
        print(json.dumps(dispatch(req,load_authority()),ensure_ascii=False,separators=(",",":")))
    except Exception:
        print(json.dumps(_error("provider_operation_unavailable")))

if __name__=="__main__":main()
