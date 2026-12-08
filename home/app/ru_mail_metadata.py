"""Read-only Russian mailbox operations using an existing verified connection.

No account registration, credential acquisition, new grant, sending or mailbox
mutation. Provider resolution is supplied by the existing Core authority.
"""
from dataclasses import dataclass, field
from email import policy
from email.parser import BytesHeaderParser, BytesParser
import imaplib
import re
import ssl

YANDEX_LIST="yandex_mail_list_recent_message_metadata"
YANDEX_READ="yandex_mail_get_selected_message_text"
MAILRU_LIST="mailru_mail_list_recent_message_metadata"
MAILRU_READ="mailru_mail_get_selected_message_text"
OPERATIONS={YANDEX_LIST:("yandex",False),YANDEX_READ:("yandex",True),
            MAILRU_LIST:("mailru",False),MAILRU_READ:("mailru",True)}
HOSTS={"yandex":"imap.yandex.ru","mailru":"imap.mail.ru"}
READ_SCOPE="mail:imap_ro"
UID_MAX=2**32-1
HEADER_BYTES=16384
MESSAGE_BYTES=65536
_UID=re.compile(rb"\bUID\s+(\d+)\b",re.I)
_SIZE=re.compile(rb"\bRFC822\.SIZE\s+(\d+)\b",re.I)
LIST_SCHEMA={"type":"object","additionalProperties":False,
             "properties":{"limit":{"type":"integer","minimum":1,"maximum":50}}}
GET_SCHEMA={"type":"object","additionalProperties":False,"required":["uid","uidvalidity"],
            "properties":{"uid":{"type":"integer","minimum":1,"maximum":UID_MAX},
                          "uidvalidity":{"type":"integer","minimum":1,"maximum":UID_MAX}}}
SCHEMAS={op:GET_SCHEMA if read else LIST_SCHEMA for op,(_,read) in OPERATIONS.items()}

class ProviderError(RuntimeError):pass

@dataclass(frozen=True)
class Binding:
    subject:str
    client:str
    connection_id:str
    generation:int
    provider:str
    provider_account_id:str
    login:str=field(repr=False)
    mailbox_wire:str
    scopes:frozenset[str]
    allowed_operations:frozenset[str]
    verified_read_consent:bool
    token:str=field(repr=False)

def _binding(subject,client,operation,resolve):
    try:b=resolve(subject,client,operation)
    except Exception:raise ProviderError("ru_mail_authority_unavailable") from None
    if b is None:raise ProviderError("ru_mail_not_configured")
    provider,_=OPERATIONS[operation]
    if (not isinstance(b,Binding) or b.subject!=subject or b.client!=client
            or b.provider!=provider or not isinstance(b.connection_id,str) or not b.connection_id
            or type(b.generation) is not int or b.generation<1
            or not isinstance(b.provider_account_id,str) or not b.provider_account_id
            or not isinstance(b.allowed_operations,frozenset) or operation not in b.allowed_operations
            or b.verified_read_consent is not True or not isinstance(b.scopes,frozenset)
            or (provider=="yandex" and READ_SCOPE not in b.scopes and "mail:imap_full" not in b.scopes)
            or not isinstance(b.login,str) or not b.login or len(b.login)>320
            or any(ord(c)<32 or ord(c)==127 for c in b.login)
            or not isinstance(b.token,str) or not b.token or any(not 33<=ord(c)<=126 for c in b.token)
            or not isinstance(b.mailbox_wire,str) or not b.mailbox_wire or len(b.mailbox_wire)>1024
            or any(not 32<=ord(c)<=126 for c in b.mailbox_wire)):
        raise ProviderError("ru_mail_not_authorized")
    # Mail.ru's exact provider scope is not guessed; current authority must attest
    # read consent and the specific operation before returning a Binding.
    return b

def _connect(provider):
    return imaplib.IMAP4_SSL(HOSTS[provider],993,ssl_context=ssl.create_default_context(),timeout=12)

def _ok(reply):
    return isinstance(reply,tuple) and len(reply)==2 and reply[0] in ("OK",b"OK")

def _num(value,minimum=1,maximum=UID_MAX):
    if type(value) is not int or not minimum<=value<=maximum:
        raise ProviderError("ru_mail_invalid_argument")
    return value

def _uidvalidity(conn):
    value=conn.response("UIDVALIDITY")
    if not isinstance(value,tuple) or len(value)!=2 or not isinstance(value[1],list) or not value[1]:
        raise ProviderError("ru_mail_uidvalidity_unavailable")
    raw=value[1][0]
    if not isinstance(raw,bytes) or not raw.isdigit():raise ProviderError("ru_mail_uidvalidity_unavailable")
    number=int(raw)
    if not 1<=number<=UID_MAX:raise ProviderError("ru_mail_uidvalidity_unavailable")
    return number

def _box(value):
    return '"'+value.replace("\\","\\\\").replace('"','\\"')+'"'

def _authenticate(conn,b):
    # Standard XOAUTH2; callback is used by imaplib's normal authentication path.
    # No credential printing or retry, and no password fallback.
    response=("user="+b.login+"\x01auth=Bearer "+b.token+"\x01\x01").encode("utf-8")
    used=False
    def callback(_challenge):
        nonlocal used
        if used:return b""
        used=True
        return response
    if not _ok(conn.authenticate("XOAUTH2",callback)):
        raise ProviderError("ru_mail_not_authorized")

def _rows(reply,maximum):
    if not _ok(reply) or not isinstance(reply[1],list):
        raise ProviderError("ru_mail_invalid_response")
    items=[];seen=set()
    for item in reply[1]:
        if not isinstance(item,tuple):continue
        if len(item)!=2 or not all(isinstance(v,bytes) for v in item):
            raise ProviderError("ru_mail_invalid_response")
        prefix,data=item
        uid=_UID.search(prefix);size=_SIZE.search(prefix)
        if not uid:raise ProviderError("ru_mail_invalid_response")
        n=int(uid.group(1))
        if not 1<=n<=UID_MAX or n in seen or len(data)>maximum:
            raise ProviderError("ru_mail_invalid_response")
        seen.add(n);items.append((n,int(size.group(1)) if size else None,data))
    return items

def _text(value):
    return str(value)[:1024] if value is not None else None

def _header(data,uid,size):
    parsed=BytesHeaderParser(policy=policy.default).parsebytes(data)
    return {"uid":uid,"subject":_text(parsed.get("Subject")),"from":_text(parsed.get("From")),
            "date":_text(parsed.get("Date")),"message_id":_text(parsed.get("Message-ID")),"size_bytes":size}

def _read(binding,args,read,connect):
    conn=None
    try:
        conn=connect(binding.provider)
        _authenticate(conn,binding)
        reply=conn.select(_box(binding.mailbox_wire),readonly=True)
        if not _ok(reply):raise ProviderError("ru_mail_folder_unavailable")
        version=_uidvalidity(conn)
        if read:
            if version!=args["uidvalidity"]:raise ProviderError("ru_mail_mailbox_revision_changed")
            rows=_rows(conn.uid("FETCH",str(args["uid"]),"(UID RFC822.SIZE BODY.PEEK[]<0."+str(MESSAGE_BYTES)+">)"),MESSAGE_BYTES)
            if len(rows)!=1 or rows[0][0]!=args["uid"]:raise ProviderError("ru_mail_message_unavailable")
            uid,size,data=rows[0]
            meta=_header(data,uid,size)
            part=BytesParser(policy=policy.default).parsebytes(data).get_body(preferencelist=("plain",))
            text=None; body_chars=None
            if part is not None and part.get_content_disposition()!="attachment":
                try:
                    candidate=part.get_content()
                    if isinstance(candidate,str):body_chars=len(candidate);text=candidate[:32768]
                except (ValueError,TypeError,UnicodeError):pass
            message_complete=type(size) is int and size<=len(data)
            return {"uidvalidity":version,"message":meta,"text":text,"text_available":text is not None,
                    "message_complete":message_complete,"text_complete":message_complete and body_chars is not None and body_chars<=32768,
                    "attachments_returned":False}
        counts=reply[1]
        if not isinstance(counts,list) or not counts or not isinstance(counts[0],bytes) or not counts[0].isdigit():
            raise ProviderError("ru_mail_invalid_response")
        count=int(counts[0]);limit=args.get("limit",20)
        if count==0:return {"uidvalidity":version,"mailbox_count":0,"messages":[]}
        begin=max(1,count-limit+1)
        fields="(UID RFC822.SIZE BODY.PEEK[HEADER.FIELDS (DATE FROM SUBJECT MESSAGE-ID)]<0."+str(HEADER_BYTES)+">)"
        rows=_rows(conn.fetch(str(begin)+":"+str(count),fields),HEADER_BYTES)
        if len(rows)>limit:raise ProviderError("ru_mail_invalid_response")
        return {"uidvalidity":version,"mailbox_count":count,
                "messages":[_header(data,uid,size) for uid,size,data in rows]}
    except ProviderError:raise
    except (imaplib.IMAP4.error,OSError,ValueError,TypeError,UnicodeError):
        raise ProviderError("ru_mail_transport_error") from None
    finally:
        if conn is not None:
            try:conn.logout()
            except Exception:pass

def execute(subject,client,operation,args,*,resolve,connect=_connect):
    if not all(isinstance(s,str) and s for s in (subject,client)):
        raise ProviderError("ru_mail_not_authorized")
    if not isinstance(operation,str) or operation not in OPERATIONS or not isinstance(args,dict):
        raise ProviderError("ru_mail_unsupported_operation")
    _,read=OPERATIONS[operation]
    if args.keys()-({"uid","uidvalidity"} if read else {"limit"}):
        raise ProviderError("ru_mail_invalid_arguments")
    if read:
        _num(args.get("uid"));_num(args.get("uidvalidity"))
    else:_num(args.get("limit",20),1,50)
    b=_binding(subject,client,operation,resolve)
    result=_read(b,args,read,connect)
    if _binding(subject,client,operation,resolve)!=b:
        raise ProviderError("ru_mail_authority_changed")
    return result
