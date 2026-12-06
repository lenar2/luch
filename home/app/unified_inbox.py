"""Shared, account-scoped Inbox operations over the existing provider adapters.

Use from either existing MCP ingress AFTER its normal tool authorization.
The trusted dispatcher supplies subject/client, resolve and (for writes) the
existing persistent operation boundary. Tool args cannot choose a credential,
provider account, authority generation or operation ID. No new store or queue.
"""
from datetime import datetime, timezone
import hashlib
import json
import re

from . import avito_inbox as avito
from . import instagram_professional as ig
from . import instagram_direct_reply as direct

LIST = "inbox_list"
HISTORY = "inbox_history"
REPLY = "inbox_reply"
OPERATIONS = frozenset((LIST, HISTORY, REPLY))
PROVIDERS = frozenset(("instagram", "avito"))
_CURSOR_SCHEMA={"type":"object","additionalProperties":False,
    "properties":{"connection":{"type":"string","pattern":"^[0-9a-f]{64}$"},
                  "position":{"oneOf":[{"type":"integer","minimum":0,"maximum":1000},
                                       {"type":"string","minLength":1,"maxLength":4096}]}},
    "required":["connection","position"]}
_THREAD_SCHEMA={"type":"object","additionalProperties":False,
    "properties":{"provider":{"enum":["instagram","avito"]},"id":{"type":"string","minLength":1,"maxLength":512},
        "connection":{"type":"string","pattern":"^[0-9a-f]{64}$"},
        "parent_cursor":{"oneOf":[_CURSOR_SCHEMA,{"type":"null"}]},
        "parent_limit":{"oneOf":[{"type":"integer","minimum":1,"maximum":50},{"type":"null"}]}},
    "required":["provider","id","connection","parent_cursor","parent_limit"]}
_SOURCE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["message_id"],
                  "properties": {"message_id": {"type": "string", "minLength": 1, "maxLength": 512},
                                 "revision": {"type": "string", "pattern": "^[0-9a-f]{64}$"}}}

# These are shared schema candidates for the current ordinary/protected
# registries, not registrations or a grant. Both use the same dispatch below.
DESCRIPTORS = {
    LIST: {
        "title": "List Inbox conversations",
        "description": "Read one or more connected channels. Per-channel pagination and errors; no external write.",
        "inputSchema": {"type": "object", "additionalProperties": False,
            "properties": {
                "providers": {"type": "array", "items": {"enum": ["instagram","avito"]},
                              "minItems":1,"maxItems":2,"uniqueItems":True},
                "limit": {"type":"integer","minimum":1,"maximum":50},
                "cursors": {"type":"object","additionalProperties":False,
                    "properties":{"instagram":_CURSOR_SCHEMA,"avito":_CURSOR_SCHEMA}}},
            "required":["providers"]},
        "annotations":{"readOnlyHint":True}},
    HISTORY: {
        "title":"Read Inbox conversation",
        "description":"Read an authorized conversation page. To quote or reopen an original message on this page, pass source.message_id. The result includes a replayable source_call and identifies changed revisions. On the first page, suggested_action may propose checking an order, payment or access, or arranging a meeting based on the latest incoming message. Its source_call reopens the evidence.",
        "inputSchema":{"type":"object","additionalProperties":False,
            "properties":{"thread":_THREAD_SCHEMA,"cursor":_CURSOR_SCHEMA,"source":_SOURCE_SCHEMA,
                          "limit":{"type":"integer","minimum":1,"maximum":50}},
            "required":["thread"]},
        "annotations":{"readOnlyHint":True}},
    REPLY: {
        "title":"Reply to Inbox conversation",
        "description":"Reply to an exact inbound Instagram message using the current connection and persistent Core operation. Avito writes are not supported in this slice.",
        "inputSchema":{"type":"object","additionalProperties":False,
            "properties":{"thread":_THREAD_SCHEMA,"cursor":_CURSOR_SCHEMA,
                "limit":{"type":"integer","minimum":1,"maximum":50},
                "inbound_message_id":{"type":"string","minLength":1,"maxLength":512},
                "message":{"type":"string","minLength":1}},
            "required":["thread","inbound_message_id","message"]},
        "annotations":{"readOnlyHint":False,"destructiveHint":False,"idempotentHint":False}},
}


class InboxError(RuntimeError):
    pass


def _text(x, max_len=512):
    return x if isinstance(x,str) and 0 < len(x) <= max_len and x.strip() else None


def _epoch(x):
    if type(x) is int and 0 <= x < 253402300800:
        return x
    if isinstance(x,str):
        try:
            dt=datetime.fromisoformat(x.replace("Z","+00:00"))
            if dt.tzinfo is not None:
                t=int(dt.timestamp())
                return t if 0 <= t < 253402300800 else None
        except (ValueError,TypeError,OverflowError,OSError):
            pass
    return None


def _binding(subject, client, provider, operation, resolve):
    try:
        b=resolve(subject,client,operation)
    except Exception:
        raise InboxError("inbox_connection_unavailable") from None
    typ=ig.Binding if provider=="instagram" else avito.Binding
    account=b.ig_user_id if isinstance(b,ig.Binding) else (
        b.avito_user_id if isinstance(b,avito.Binding) else None)
    if (not isinstance(b,typ) or b.subject!=subject or b.client!=client
            or not _text(b.connection_id) or type(b.generation) is not int or b.generation<1
            or not _text(account) or not isinstance(b.scopes,frozenset)
            or not (ig.MESSAGES in b.scopes and ig.BASIC in b.scopes if provider=="instagram"
                    else avito.READ_SCOPE in b.scopes)):
        raise InboxError("inbox_not_authorized")
    return b,account


def _connection_ref(b, provider, account):
    # Not a credential, signature or permission. Pins references/cursors to the
    # currently authorized connection+grant. The resolver is still authoritative.
    return hashlib.sha256(json.dumps([b.subject,b.client,provider,b.connection_id,
        b.generation,account],separators=(",",":"),ensure_ascii=False).encode()).hexdigest()


def _pin(subject,client,provider,operation,resolve):
    original,account=_binding(subject,client,provider,operation,resolve)
    ref=_connection_ref(original,provider,account)
    def current():
        b,_=_binding(subject,client,provider,operation,resolve)
        if b!=original:
            raise InboxError("inbox_connection_changed")
        return b
    def pinned(s,c,op):
        if (s,c,op)!=(subject,client,operation):
            raise InboxError("inbox_wrong_dispatch")
        return current()
    return account,ref,current,pinned


def _cursor(value,provider,ref):
    if value is None:
        return None if provider=="instagram" else 0
    if not isinstance(value,dict) or set(value)!={"connection","position"}:
        raise InboxError("inbox_invalid_cursor")
    if value["connection"]!=ref:
        raise InboxError("inbox_stale_cursor")
    pos=value["position"]
    if provider=="instagram":
        if not _text(pos,4096): raise InboxError("inbox_invalid_cursor")
    elif type(pos) is not int or not 0<=pos<=avito.MAX_OFFSET:
        raise InboxError("inbox_invalid_cursor")
    return pos


def _next_cursor(pos,ref):
    return None if pos is None else {"connection":ref,"position":pos}


def _thread(value):
    if not isinstance(value,dict) or set(value)!={"provider","id","connection","parent_cursor","parent_limit"}:
        raise InboxError("inbox_invalid_thread")
    provider=value["provider"]
    if not isinstance(provider,str) or provider not in PROVIDERS or not _text(value["id"]) or not _text(value["connection"],64):
        raise InboxError("inbox_invalid_thread")
    parent_limit=value["parent_limit"]
    if (provider=="instagram" and (type(parent_limit) is not int or not 1<=parent_limit<=50)
            or provider=="avito" and parent_limit is not None):
        raise InboxError("inbox_invalid_thread")
    return provider,value["id"],value["connection"],value["parent_cursor"],parent_limit


def _participants(row,account):
    raw=row.get("participants")
    raw=raw.get("data") if isinstance(raw,dict) else raw
    if not isinstance(raw,list):
        return []
    return [{"id":x["id"],"name":_text(x.get("username")) or _text(x.get("name"))}
            for x in raw if isinstance(x,dict) and _text(x.get("id")) and x["id"]!=account]


def _provider_page(provider,subject,client,limit,pos,parent,thread_id,version,pinned,ig_get,avito_get,parent_limit=None):
    if provider=="instagram":
        q={"limit":limit}
        if pos is not None:q["after"]=pos
        if thread_id is not None:
            q["id"]=thread_id
            q["parent_limit"]=parent_limit or limit
            if parent is not None:q["parent_after"]=parent
        return ig.execute(subject,client,"instagram_messages" if thread_id is not None else "instagram_conversations",
                          q,resolve=pinned,version=version,get=ig_get)
    q={"limit":limit,"offset":pos}
    if thread_id is not None:q["chat_id"]=thread_id
    return avito.execute(subject,client,avito.READ_CHAT if thread_id is not None else avito.LIST_CHATS,
                         q,resolve=pinned,get=avito_get)


def _list_one(subject,client,provider,limit,cursor,resolve,version,ig_get,avito_get):
    op="instagram_conversations" if provider=="instagram" else avito.LIST_CHATS
    account,ref,current,pinned=_pin(subject,client,provider,op,resolve)
    pos=_cursor(cursor,provider,ref)
    page=_provider_page(provider,subject,client,limit,pos,None,None,version,pinned,ig_get,avito_get)
    rows=page["data"] if provider=="instagram" else page["chats"]
    out=[]
    seen=set()
    for row in rows:
        native_id=ig._id(row.get("id")) if provider=="instagram" else row["id"]
        if native_id in seen: raise InboxError("inbox_duplicate_thread")
        seen.add(native_id)
        thread={"provider":provider,"id":native_id,"connection":ref,
                "parent_cursor":cursor if provider=="instagram" else None,
                "parent_limit":limit if provider=="instagram" else None}
        out.append({"thread":thread,"title":None if provider=="instagram" else _text(row.get("title")),
                    "participants":_participants(row,account) if provider=="instagram" else
                                   [{"id":None,"name":x} for x in row["participants"] if _text(x)],
                    "updated_at":_epoch(row.get("updated_time") if provider=="instagram" else row.get("updated"))})
    current()
    return {"status":"ok","threads":out,"next_cursor":_next_cursor(
        page["after"] if provider=="instagram" else page["next_offset"],ref)},current


# Signals describe an operator's possible next step. They never assert a payment,
# order or entitlement state, and they never initiate provider actions.
_ACTION_SIGNALS = {
    "check_order": re.compile(
        r"\b(?:где (?:мой |наш )?заказ|когда (?:прид[её]т|доставят) (?:мой )?заказ|"
        r"where(?:'s| is) (?:my |our )?order|track my order)\b"),
    "check_payment": re.compile(
        r"\b(?:оплата не прошла|плат[её]ж (?:не прош[её]л|отклон[её]н)|"
        r"не проходит (?:оплата|плат[её]ж)|(?:payment|card) (?:was |is )?(?:declined|failed)|"
        r"payment (?:didn't|did not) go through)\b"),
    "check_access": re.compile(
        r"\b(?:нет доступа к|не могу открыть курс|не получил[аи]? доступ|"
        r"курс не открывается|(?:cannot|can't|unable to) access (?:the |my )?(?:course|membership)|"
        r"(?:course|membership) access (?:is )?(?:missing|denied))\b"),
    "propose_meeting": re.compile(
        r"\b(?:когда (?:можно|можем) (?:созвониться|встретиться)|давайте (?:созвонимся|встретимся)|"
        r"(?:can|could) we (?:schedule|book) (?:a |an )?(?:meeting|call)|when can we meet)\b"),
}
_RESOLVED = re.compile(
    r"\b(?:вопрос (?:уже )?(?:закрыт|реш[её]н)|уже (?:работает|получил[аи]? заказ)|"
    r"вс[её] (?:уже )?заработало|issue (?:is |was )?resolved|never mind|works now|order (?:has )?arrived)\b"
)


def _message_source(args, message, limit):
    data = json.dumps(message, sort_keys=True, separators=(",", ":")).encode()
    source = {"message_id": message["id"], "revision": hashlib.sha256(data).hexdigest()}
    return {"name": HISTORY, "arguments": {**args, "limit": limit, "source": source}}


def _suggested_action(args, messages, limit):
    # A historical page, an unknown timestamp or a tied latest message cannot
    # establish which request is still current. Never choose by array order.
    if args.get("cursor") or not messages or any(m["created_at"] is None for m in messages):
        return None
    latest_time = max(m["created_at"] for m in messages)
    latest = [m for m in messages if m["created_at"] == latest_time]
    if len(latest) != 1:
        return None
    message = latest[0]
    if message["direction"] != "incoming" or message["type"] != "text" or not message["text"]:
        return None
    text = " ".join(message["text"].casefold().replace("’", "'").split())
    if _RESOLVED.search(text):
        return None
    matches = [action for action, signal in _ACTION_SIGNALS.items() if signal.search(text)]
    if len(matches) == 1:
        return {"action": matches[0], "source_call": _message_source(args, message, limit)}
    return None


def execute(subject,client,operation,args,*,resolve,version=None,
            operation_id=None,dispatch_once=None,ig_get=ig._get,avito_get=avito._get,
            ig_post=direct._post,clock=None):
    if not _text(subject) or not _text(client):
        raise InboxError("inbox_not_authorized")
    if not isinstance(operation,str) or operation not in OPERATIONS or not isinstance(args,dict):
        raise InboxError("inbox_invalid_operation")
    allowed={"providers","limit","cursors"} if operation==LIST else {"thread","limit","cursor"}
    if operation==HISTORY:allowed.add("source")
    if operation==REPLY:allowed|={"inbound_message_id","message"}
    if set(args)-allowed:
        raise InboxError("inbox_invalid_arguments")
    limit=args.get("limit",20)
    if type(limit) is not int or not 1<=limit<=50:
        raise InboxError("inbox_invalid_limit")
    if "source" in args:
        source = args["source"]
        if (not isinstance(source, dict) or set(source) - {"message_id", "revision"}
                or not _text(source.get("message_id"))
                or ("revision" in source and (not isinstance(source["revision"], str)
                                              or not re.fullmatch("[0-9a-f]{64}", source["revision"])))):
            raise InboxError("inbox_invalid_source")

    if operation==LIST:
        providers=args.get("providers")
        cursors=args.get("cursors",{})
        if (not isinstance(providers,list) or not 1<=len(providers)<=2
                or not all(isinstance(p,str) and p in PROVIDERS for p in providers)
                or len(set(providers))!=len(providers) or not isinstance(cursors,dict)
                or set(cursors)-set(providers)):
            raise InboxError("inbox_invalid_providers")
        result={}
        verifiers={}
        for provider in providers:
            try:
                result[provider],verifiers[provider]=_list_one(subject,client,provider,limit,cursors.get(provider),
                    resolve,version,ig_get,avito_get)
            except (InboxError,ig.ProviderError,avito.ProviderError) as e:
                # A missing/failed provider is not an empty inbox. Keep other
                # authorized providers usable. Never copy provider error bodies.
                code=str(e) if isinstance(e,InboxError) else "inbox_provider_unavailable"
                result[provider]={"status":"unavailable","error":code}
        # A later provider can take time. Revalidate each earlier connection
        # before releasing the aggregate, rather than returning revoked data.
        for provider,verify in verifiers.items():
            try:
                verify()
            except InboxError as e:
                result[provider]={"status":"unavailable","error":str(e)}
        return {"providers":result,"complete":all(x["status"]=="ok" for x in result.values())}

    provider,thread_id,expected_ref,parent_cursor,parent_limit=_thread(args.get("thread"))
    if operation==REPLY and provider!="instagram":
        raise InboxError("inbox_reply_not_supported")
    op=(direct.OP if operation==REPLY else
        ("instagram_messages" if provider=="instagram" else avito.READ_CHAT))
    account,ref,current,pinned=_pin(subject,client,provider,op,resolve)
    if ref!=expected_ref:
        raise InboxError("inbox_stale_thread")
    if provider=="avito" and parent_cursor is not None:
        raise InboxError("inbox_invalid_thread")
    parent=_cursor(parent_cursor,provider,ref) if provider=="instagram" else None
    pos=_cursor(args.get("cursor"),provider,ref)

    if operation==REPLY:
        if not callable(dispatch_once) or not _text(operation_id):
            raise InboxError("inbox_durable_dispatch_required")
        q={"thread_id":thread_id,"inbound_message_id":args.get("inbound_message_id"),
           "message":args.get("message"),"limit":limit,"parent_limit":parent_limit}
        if pos is not None:q["after"]=pos
        if parent is not None:q["parent_after"]=parent
        kwargs={"clock":clock} if clock is not None else {}
        receipt=direct.reply(subject,client,operation_id,q,resolve=pinned,
                     dispatch_once=dispatch_once,version=version,get=ig_get,post=ig_post,**kwargs)
        # Provider acceptance is not delivery/read status. Preserve existing
        # operation receipt even when consent changes during the external POST.
        return {"provider":provider,"thread_id":thread_id,"receipt":receipt}

    page=_provider_page(provider,subject,client,limit,pos,parent,thread_id,version,pinned,ig_get,avito_get,parent_limit)
    rows=page["data"] if provider=="instagram" else page["messages"]
    out=[]
    seen=set()
    for row in rows:
        mid=ig._id(row.get("id")) if provider=="instagram" else row["id"]
        if mid in seen: raise InboxError("inbox_duplicate_message")
        seen.add(mid)
        if provider=="instagram":
            sender=row.get("from")
            sender_id=_text(sender.get("id")) if isinstance(sender,dict) else None
            direction="outgoing" if sender_id==account else ("incoming" if sender_id else None)
            text=row.get("message")
            stamp=row.get("created_time")
            kind="text" if isinstance(text,str) else None
        else:
            sender_id=None
            direction={"in":"incoming","out":"outgoing"}.get(row["direction"])
            text,stamp,kind=row["text"],row["created"],row["type"]
        out.append({"id":mid,"direction":direction,"sender_id":sender_id,
                    "text":text if isinstance(text,str) else None,"type":kind,"created_at":_epoch(stamp)})
    current()
    if "source" in args:
        message = next((row for row in out if row["id"] == source["message_id"]), None)
        if message is None:
            raise InboxError("inbox_source_not_on_page")
        call = _message_source(args, message, limit)
        revision = call["arguments"]["source"]["revision"]
        return {"thread": args["thread"], "messages": [message],
                "source_state": "changed" if "revision" in source and source["revision"] != revision else "current",
                "source_call": call}
    result = {"thread": args["thread"], "messages": out,
              "next_cursor": _next_cursor(page["after"] if provider == "instagram" else page["next_offset"], ref)}
    suggestion = _suggested_action(args, out, limit)
    if suggestion is not None:
        result["suggested_action"] = suggestion
    return result
