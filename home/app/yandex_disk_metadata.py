"""Yandex Disk's own selected-folder metadata, through existing account authority.

Source candidate only: the existing Core owner must supply a verified account-scoped
binding after ordinary provider consent. This module creates no OAuth client,
token storage, job, registration or provider permissions.
"""
from dataclasses import dataclass, field
from http.client import HTTPException
import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

LIST_FOLDER="yandex_disk_list_folder_metadata"
GET_RESOURCE="yandex_disk_get_resource_metadata"
OPERATIONS=frozenset((LIST_FOLDER,GET_RESOURCE))
READ_SCOPE="cloud_api:disk.read"
RESOURCES_URL="https://cloud-api.yandex.net/v1/disk/resources"
MAX_BODY=1024*1024
BASE_FIELDS="name,path,type,modified,created,size,mime_type"
LIST_FIELDS=BASE_FIELDS+",_embedded.path,_embedded.offset,_embedded.limit,_embedded.total," + ",".join("_embedded.items."+key for key in BASE_FIELDS.split(","))
PATH_SCHEMA={"type":"string","pattern":"^disk:/","maxLength":4096}
SCHEMAS={
    LIST_FOLDER:{"type":"object","additionalProperties":False,"properties":{
        "path":PATH_SCHEMA,"limit":{"type":"integer","minimum":1,"maximum":100},
        "offset":{"type":"integer","minimum":0}}},
    GET_RESOURCE:{"type":"object","additionalProperties":False,"properties":{"path":PATH_SCHEMA},"required":["path"]},
}

class ProviderError(RuntimeError):pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

_OPENER=build_opener(NoRedirect())

@dataclass(frozen=True)
class Binding:
    subject:str
    client:str
    connection_id:str
    generation:int
    provider_account_id:str
    selected_root:str
    scopes:frozenset[str]
    token:str=field(repr=False)

def _path(value):
    if (not isinstance(value,str) or not value.startswith("disk:/") or len(value)>4096
            or any(ord(ch)<32 or ord(ch)==127 for ch in value) or "\\" in value):
        raise ProviderError("yandex_disk_invalid_path")
    tail=value[len("disk:/"):]
    if tail.endswith("/"):tail=tail[:-1]
    parts=tail.split("/") if tail else []
    if any(not p or p in (".","..") for p in parts):
        raise ProviderError("yandex_disk_invalid_path")
    return "disk:/"+"/".join(parts)

def _within(path,root):
    return path==root or path.startswith(root.rstrip("/")+"/")

def _binding(subject,client,operation,resolve):
    try:b=resolve(subject,client,operation)
    except Exception:raise ProviderError("yandex_disk_authority_unavailable") from None
    if b is None:raise ProviderError("yandex_disk_not_configured")
    if (not isinstance(b,Binding) or b.subject!=subject or b.client!=client
            or not isinstance(b.connection_id,str) or not b.connection_id
            or type(b.generation) is not int or b.generation<1
            or not isinstance(b.provider_account_id,str) or not b.provider_account_id
            or not isinstance(b.scopes,frozenset) or READ_SCOPE not in b.scopes
            or not isinstance(b.token,str) or not b.token
            or any(not 33<=ord(ch)<=126 for ch in b.token)):
        raise ProviderError("yandex_disk_not_authorized")
    _path(b.selected_root)
    return b

def _get(query,token):
    req=Request(RESOURCES_URL+"?"+urlencode(query),method="GET",
                headers={"Accept":"application/json","Authorization":"OAuth "+token})
    try:
        with _OPENER.open(req,timeout=10) as response:
            raw=response.read(MAX_BODY+1)
        if len(raw)>MAX_BODY:raise ProviderError("yandex_disk_response_too_large")
        return json.loads(raw)
    except HTTPError as error:
        status=error.code;error.close()
        if status in (429,503):raise ProviderError("yandex_disk_provider_backoff") from None
        if status in (401,403):raise ProviderError("yandex_disk_not_authorized") from None
        if status==404:raise ProviderError("yandex_disk_resource_unavailable") from None
        raise ProviderError("yandex_disk_provider_error") from None
    except ProviderError:raise
    except (ValueError,TypeError):raise ProviderError("yandex_disk_invalid_response") from None
    except (OSError,HTTPException):raise ProviderError("yandex_disk_transport_error") from None

def _text(value):
    return value[:1024] if isinstance(value,str) else None

def _metadata(row,expected=None):
    if not isinstance(row,dict):raise ProviderError("yandex_disk_invalid_resource")
    path=_path(row.get("path"))
    kind=row.get("type")
    if kind not in ("file","dir") or expected is not None and path!=expected:
        raise ProviderError("yandex_disk_invalid_resource")
    name=row.get("name")
    if not isinstance(name,str) or not name:raise ProviderError("yandex_disk_invalid_resource")
    size=row.get("size")
    return {"path":path,"name":_text(name),"type":kind,
            "size_bytes":size if type(size) is int and size>=0 else None,
            "modified_time":_text(row.get("modified")),
            "created_time":_text(row.get("created")),
            "mime_type":_text(row.get("mime_type"))}

def execute(subject,client,operation,args,*,resolve,get=_get):
    """Use the existing dispatcher's verified account/client and current selected root."""
    if not all(isinstance(v,str) and v for v in (subject,client)):
        raise ProviderError("yandex_disk_not_authorized")
    if not isinstance(operation,str) or operation not in OPERATIONS or not isinstance(args,dict):
        raise ProviderError("yandex_disk_unsupported_operation")
    listing=operation==LIST_FOLDER
    if args.keys()-({"path","limit","offset"} if listing else {"path"}):
        raise ProviderError("yandex_disk_invalid_arguments")
    binding=_binding(subject,client,operation,resolve)
    root=_path(binding.selected_root)
    path=_path(args.get("path",root) if listing else args.get("path"))
    if not _within(path,root):raise ProviderError("yandex_disk_resource_outside_connection")
    limit=args.get("limit",20);offset=args.get("offset",0)
    if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:
        raise ProviderError("yandex_disk_invalid_pagination")
    query={"path":path,"fields":LIST_FIELDS if listing else BASE_FIELDS}
    if listing:query.update(limit=limit,offset=offset)
    response=get(query,binding.token)
    if _binding(subject,client,operation,resolve)!=binding:
        raise ProviderError("yandex_disk_authority_changed")
    if not isinstance(response,dict) or "error" in response:
        raise ProviderError("yandex_disk_invalid_response")
    item=_metadata(response,path)
    if not listing:return {"resource":item}
    if item["type"]!="dir":raise ProviderError("yandex_disk_not_a_folder")
    embedded=response.get("_embedded")
    if not isinstance(embedded,dict):raise ProviderError("yandex_disk_invalid_page")
    if embedded.get("path") is not None and _path(embedded["path"])!=path:
        raise ProviderError("yandex_disk_invalid_page")
    if embedded.get("offset") is not None and (type(embedded["offset"]) is not int or embedded["offset"]!=offset):
        raise ProviderError("yandex_disk_invalid_page")
    rows=embedded.get("items")
    if not isinstance(rows,list) or len(rows)>limit:raise ProviderError("yandex_disk_invalid_page")
    items=[]; seen=set();prefix=path.rstrip("/")+"/"
    for row in rows:
        meta=_metadata(row);child=meta["path"]
        if not child.startswith(prefix) or "/" in child[len(prefix):] or not child[len(prefix):] or child in seen:
            raise ProviderError("yandex_disk_invalid_page")
        seen.add(child);items.append(meta)
    total=embedded.get("total")
    if type(total) is not int or total<offset+len(items):total=None
    next_offset=offset+len(items) if items and total is not None and offset+len(items)<total else None
    return {"folder":item,"items":items,"next_offset":next_offset,"total":total,
            "more_unknown":total is None}
