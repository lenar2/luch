"""Home consumer of existing R161 public MCP transport and discovery.
Source: oauth_link.py SHA256 a740d0e9274e5b2e9cdc1f923a408ddb89db608bd6428c3b87c9290957c9a42e.
No operator endpoint, bearer export, redirect or tools/call retry.
"""
import json,re,urllib.request,urllib.error
ENDPOINTS={"public":"https://api.lenarsalimov.ru/luch/core/mcp"}
MCP_RESPONSE_LIMIT=4*1024*1024
class LinkError(RuntimeError): pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
OPENER=urllib.request.build_opener(NoRedirect())

def _event_lines(response):
    """Bound the stream, not just each line. EOF never terminates an SSE event."""
    read = getattr(response, "read1", None) or response.readline
    remaining = MCP_RESPONSE_LIMIT
    pending = bytearray()
    after_cr = False
    terminator = re.compile(rb"\r\n?|\n")
    while remaining:
        block = read(min(65536, remaining))
        if not block:
            return
        remaining -= len(block)
        if remaining < 0:
            break
        # A CR dispatches immediately. Swallow a following LF even across reads.
        start = int(after_cr and block.startswith(b"\n"))
        after_cr = block.endswith(b"\r")
        for end in terminator.finditer(block, start):
            pending.extend(block[start:end.start()])
            yield bytes(pending)
            pending.clear()
            start = end.end()
        pending.extend(block[start:])
    raise LinkError("core_response_too_large")


def _read_rpc_event(response, request_id):
    data = bytearray()
    for i, line in enumerate(_event_lines(response)):
        if not i:
            line = line.removeprefix(b"\xef\xbb\xbf")
        if not line:
            if data:
                obj = json.loads(data)
                data.clear()
                if isinstance(obj, dict) and type(obj.get("id")) is int and obj["id"] == request_id:
                    return obj
        elif line == b"data" or line.startswith(b"data:"):
            data.extend(line[5:].removeprefix(b" "))
            data.append(10)
    raise LinkError("core_response_missing")


class MCP:
    def __init__(self,url,token):
        if url not in ENDPOINTS.values():raise LinkError("unexpected_core")
        self.url=url;self.token=token;self.session=None;self.version="2025-03-26";self.seq=0
    def rpc(self,method,params=None,notify=False):
        self.seq+=1
        data={"jsonrpc":"2.0","method":method}
        if params is not None:data["params"]=params
        if not notify:data["id"]=self.seq
        headers={"Authorization":"Bearer "+self.token,"Accept":"application/json, text/event-stream","Content-Type":"application/json"}
        if self.session:headers["Mcp-Session-Id"]=self.session
        if method!="initialize":headers["MCP-Protocol-Version"]=self.version
        try:
            req=urllib.request.Request(self.url,json.dumps(data).encode(),headers,method="POST")
            with OPENER.open(req,timeout=50) as r:
                if r.headers.get("Mcp-Session-Id"):self.session=r.headers["Mcp-Session-Id"]
                if notify:return None
                media=r.headers.get("Content-Type","").partition(";")[0].strip().lower()
                if media=="text/event-stream":
                    obj=_read_rpc_event(r,self.seq)
                else:
                    raw=r.read(MCP_RESPONSE_LIMIT+1)
                    if len(raw)>MCP_RESPONSE_LIMIT:raise LinkError("core_response_too_large")
                    obj=json.loads(raw)
        except urllib.error.HTTPError as e:raise LinkError("core_http_"+str(e.code)) from None
        except LinkError:raise
        except Exception:raise LinkError("core_transport_error") from None
        if not isinstance(obj,dict) or obj.get("jsonrpc")!="2.0" or obj.get("id")!=self.seq or "error" in obj or not isinstance(obj.get("result"),dict):raise LinkError("core_rpc_error")
        return obj["result"]
    def init(self):
        r=self.rpc("initialize",{"protocolVersion":self.version,"capabilities":{},"clientInfo":{"name":"LUCH Home","version":"1.0"}})
        self.version=r.get("protocolVersion",self.version)
        self.rpc("notifications/initialized",notify=True)
        return r
    def tool_descriptors(self):
        out=[];seen=set();cursor=None;cursors=set()
        while True:
            r=self.rpc("tools/list",{"cursor":cursor} if cursor else {})
            rows=r.get("tools")
            if not isinstance(rows,list):raise LinkError("core_catalog_invalid")
            for t in rows:
                if not isinstance(t,dict) or not isinstance(t.get("name"),str) or not re.fullmatch(r"[A-Za-z0-9_.-]+",t["name"]) or t["name"] in seen:
                    raise LinkError("core_catalog_invalid")
                out.append(t);seen.add(t["name"])
            cursor=r.get("nextCursor")
            if not cursor:return out
            if not isinstance(cursor,str) or cursor in cursors:raise LinkError("core_catalog_pagination")
            cursors.add(cursor)
    def list_tools(self):
        return {t["name"] for t in self.tool_descriptors()}
    def call(self,name,args):
        r=self.rpc("tools/call",{"name":name,"arguments":args})
        if r.get("isError"):raise LinkError("core_tool_error")
        if "structuredContent" in r:
            if not isinstance(r["structuredContent"],dict):raise LinkError("core_tool_result_invalid")
            return r["structuredContent"]
        for c in r.get("content",[]):
            if c.get("type")=="text":
                try:return json.loads(c["text"])
                except (TypeError,ValueError,KeyError):pass
        raise LinkError("core_tool_result_missing")
def public_account_tools(mcp):
    """The authenticated public Core is the sole source of released tool availability.
    The legacy public endpoint lists only registered callable tools.
    CORE-166 also returns full catalogue descriptors, including unreleased entries;
    its availability metadata distinguishes real grants from catalogue visibility.
    Never apply this policy to the legacy owner/administrative route.
    """
    if mcp.url!=ENDPOINTS["public"]:raise LinkError("public_catalog_route_mismatch")
    rows=mcp.tool_descriptors()
    metas=[t.get("_meta") if isinstance(t.get("_meta"),dict) else {} for t in rows]
    marked=any("luch/availability" in m or "luch/enabled" in m for m in metas)
    if marked:
        if not all("luch/availability" in m and isinstance(m.get("luch/enabled"),bool) for m in metas):
            raise LinkError("public_catalog_metadata_incomplete")
        return sorted(t["name"] for t,m in zip(rows,metas) if m["luch/availability"]=="AVAILABLE" and m["luch/enabled"] is True)
    return sorted(t["name"] for t in rows)
