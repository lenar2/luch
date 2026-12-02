"""LUCH Telegram OAuth account linking. Reuse existing LUCH Auth and MCP.
No shared owner token, no new executor, no anonymous admission.
"""
import base64, hashlib, html, json, os, re, secrets, sqlite3, threading, time
import urllib.parse, urllib.request, urllib.error
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ISSUER="https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1"
REDIRECT="https://luch.lenarsalimov.ru/home/telegram/oauth/callback"
ENDPOINTS={"public":"https://api.lenarsalimov.ru/luch/core/mcp",
           "owner":"https://api.lenarsalimov.ru/luch/mcp"}
# User grants access to the existing account; expose only ordinary client tools
# for this first personal-computer integration, not operator/administrative tools.
DEVICE_TOOLS={"device_list","browser_list","browser_tabs","browser_navigate",
              "browser_read_text","browser_new_tab","browser_reload","browser_close_tab","browser_click","browser_click_at","browser_type",
              "browser_screenshot","browser_accessibility_snapshot",
              "computer_read","computer_action","computer_capabilities",
              "files_capabilities","files_read","files_write","files_manage",
              "job_status","job_list"}
TTL=600
class LinkError(RuntimeError): pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
OPENER=urllib.request.build_opener(NoRedirect())
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def b64(b):return base64.urlsafe_b64encode(b).decode().rstrip("=")
def secret():return secrets.token_urlsafe(32)
def private_write(p,obj):
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=p.with_name(p.name+"."+secrets.token_hex(8)+".tmp")
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(obj,f,ensure_ascii=False,separators=(",",":"));f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if tmp.exists():tmp.unlink()
def read_private(p):
    if not p.is_file() or p.stat().st_mode&0o077:raise LinkError("configuration_missing_or_unprotected")
    return json.loads(p.read_text(encoding="utf-8"))
def json_request(url,form=None,token=None,timeout=20):
    headers={"Accept":"application/json"}
    if token:headers["Authorization"]="Bearer "+token
    body=None
    if form is not None:
        body=urllib.parse.urlencode(form).encode();headers["Content-Type"]="application/x-www-form-urlencoded"
    try:
        with OPENER.open(urllib.request.Request(url,body,headers),timeout=timeout) as r:
            raw=r.read(1024*1024+1)
            if len(raw)>1024*1024:raise LinkError("response_too_large")
            return json.loads(raw)
    except urllib.error.HTTPError as e:raise LinkError("auth_http_"+str(e.code)) from None
    except LinkError:raise
    except Exception:raise LinkError("auth_transport_error") from None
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
                if "text/event-stream" in r.headers.get("Content-Type",""):
                    # Read only one matching JSON-RPC response, not an open-ended stream.
                    current=[];total=0
                    while total<4*1024*1024:
                        line=r.readline(512*1024+1);total+=len(line)
                        if not line:break
                        if line.startswith(b"data:"):current.append(line[5:].strip())
                        if not line.strip() and current:
                            obj=json.loads(b"\n".join(current));current=[]
                            if obj.get("id")==self.seq:break
                    else:raise LinkError("core_response_too_large")
                    if 'obj' not in locals() or obj.get("id")!=self.seq:raise LinkError("core_response_missing")
                else:
                    raw=r.read(4*1024*1024+1)
                    if len(raw)>4*1024*1024:raise LinkError("core_response_too_large")
                    obj=json.loads(raw)
        except urllib.error.HTTPError as e:raise LinkError("core_http_"+str(e.code)) from None
        except LinkError:raise
        except Exception:raise LinkError("core_transport_error") from None
        if obj.get("id")!=self.seq or obj.get("error") or "result" not in obj:raise LinkError("core_rpc_error")
        return obj["result"]
    def init(self):
        r=self.rpc("initialize",{"protocolVersion":self.version,"capabilities":{},"clientInfo":{"name":"LUCH Telegram Agent","version":"1.0"}})
        self.version=r.get("protocolVersion",self.version)
        self.rpc("notifications/initialized",notify=True)
        return r
    def list_tools(self):
        out=set();cursor=None
        for _ in range(10):
            r=self.rpc("tools/list",{"cursor":cursor} if cursor else {})
            out.update(t.get("name") for t in r.get("tools",[]) if isinstance(t.get("name"),str))
            cursor=r.get("nextCursor")
            if not cursor:return out
        raise LinkError("core_tool_pagination")
    def call(self,name,args):
        r=self.rpc("tools/call",{"name":name,"arguments":args})
        if r.get("isError"):raise LinkError("core_tool_error")
        if "structuredContent" in r:return r["structuredContent"]
        for c in r.get("content",[]):
            if c.get("type")=="text":
                try:return json.loads(c["text"])
                except (TypeError,ValueError,KeyError):pass
        raise LinkError("core_tool_result_missing")
def device_rows(x):
    if isinstance(x,list):return x
    if isinstance(x,dict):
        if x.get("ok") is False:raise LinkError("core_device_list_error")
        for k in ("devices","result","data"):
            if k in x:
                y=device_rows(x[k])
                if y is not None:return y
    return None

class OAuthLink:
    def __init__(self,root):
        self.root=Path(root);self.cfg=read_private(self.root/"oauth-client.json")
        if self.cfg.get("issuer")!=ISSUER or self.cfg.get("redirect_uri")!=REDIRECT or self.cfg.get("auth_method")!="none" or not self.cfg.get("client_id"):raise LinkError("invalid_oauth_client")
        # Owner and public Core have different resource audiences.
        # Keep the existing owner grant/client intact.
        self.public_cfg=None
        public_path=self.root/"oauth-public-client.json"
        if public_path.is_file():
            c=read_private(public_path)
            if (c.get("issuer")!=ISSUER or c.get("redirect_uri")!=REDIRECT or c.get("auth_method")!="none"
                or not c.get("client_id") or c.get("client_id")==self.cfg["client_id"]
                or c.get("resource")!=ENDPOINTS["public"]):
                raise LinkError("invalid_public_oauth_client")
            self.public_cfg=c
        self.db_path=self.root/"oauth-links.sqlite"
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        with self.db() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS links(state_hash TEXT PRIMARY KEY, uid INTEGER NOT NULL,
            verifier TEXT NOT NULL, route TEXT NOT NULL, expires INTEGER NOT NULL,
            stage TEXT NOT NULL, proof_hash TEXT, binding TEXT)""")
        os.chmod(self.db_path,0o600)
    def db(self):
        c=sqlite3.connect(self.db_path,timeout=15)
        c.execute("PRAGMA secure_delete=ON")
        return c
    def route_config(self,route):
        if route=="owner":return self.cfg
        if route=="public" and self.public_cfg:return self.public_cfg
        raise LinkError("public_client_not_configured" if route=="public" else "invalid_route")
    def start(self,uid,route="public"):
        cfg=self.route_config(route)
        state=secret();verifier=secrets.token_urlsafe(48);now=int(time.time())
        with self.db() as c:
            c.execute("DELETE FROM links WHERE expires<? OR uid=?",(now,uid))
            c.execute("INSERT INTO links VALUES(?,?,?,?,?,'WAITING',NULL,NULL)",(digest(state),uid,verifier,route,now+TTL))
        return ISSUER+"/oauth/authorize?"+urllib.parse.urlencode({"client_id":cfg["client_id"],"redirect_uri":REDIRECT,
            "response_type":"code","scope":"openid email profile offline_access","state":state,
            "code_challenge":b64(hashlib.sha256(verifier.encode()).digest()),"code_challenge_method":"S256"})
    def exchange(self,form,route="owner"):
        cfg=self.route_config(route)
        d=json_request(ISSUER+"/oauth/token",{**form,"client_id":cfg["client_id"]})
        if not isinstance(d.get("access_token"),str) or not d["access_token"] or not isinstance(d.get("expires_in"),(int,float)):raise LinkError("auth_token_invalid")
        info=json_request(ISSUER+"/oauth/userinfo",token=d["access_token"])
        if not isinstance(info.get("sub"),str) or not info["sub"]:raise LinkError("auth_identity_missing")
        if route=="public":
            # A consistency check, not JWT authentication. Issuer userinfo and
            # the real public Core verify the signed bearer independently.
            try:
                seg=d["access_token"].split(".")[1]
                claims=json.loads(base64.urlsafe_b64decode(seg+"="*((-len(seg))%4)))
            except Exception:raise LinkError("public_token_claims_invalid") from None
            if claims.get("iss")!=ISSUER or claims.get("client_id")!=cfg["client_id"] or claims.get("sub")!=info["sub"]:
                raise LinkError("public_token_identity_mismatch")
            aud=claims.get("aud")
            if not (aud==ENDPOINTS["public"] or (isinstance(aud,list) and aud==[ENDPOINTS["public"]])):
                raise LinkError("public_token_audience_mismatch")
        return d,info["sub"]
    def complete(self,state,code):
        if not isinstance(state,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",state) or not code or len(code)>2048:raise LinkError("invalid_callback")
        h=digest(state);now=int(time.time())
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT uid,verifier,route,expires,stage FROM links WHERE state_hash=?",(h,)).fetchone()
            if not row or row[3]<now or row[4]!="WAITING":raise LinkError("expired_or_replayed")
            c.execute("UPDATE links SET stage='EXCHANGING' WHERE state_hash=?",(h,))
        uid,verifier,route,_,_=row
        try:
            d,sub=self.exchange({"grant_type":"authorization_code","code":code,"redirect_uri":REDIRECT,"code_verifier":verifier},route)
            m=MCP(ENDPOINTS[route],d["access_token"]);m.init()
            allowed=sorted(m.list_tools()&DEVICE_TOOLS)
            if "device_list" not in allowed:raise LinkError("device_tool_unavailable")
            devices=device_rows(m.call("device_list",{}))
            if devices is None:raise LinkError("device_inventory_invalid")
            proof=secret();now=int(time.time())
            binding={"telegram_user_id":uid,"luch_account_id":sub,"server_url":ENDPOINTS[route],
                     "authorization":d["access_token"],"allowed_tools":allowed,"oauth_route":route,
                     "oauth_client_id":self.route_config(route)["client_id"],"refresh_token":d.get("refresh_token"),
                     "expires_at":now+int(d["expires_in"]),"linked_at":now,"devices_at_link":len(devices)}
            with self.db() as c:
                c.execute("BEGIN IMMEDIATE")
                n=c.execute("UPDATE links SET verifier='',stage='AUTHORIZED',proof_hash=?,binding=?,expires=? WHERE state_hash=? AND stage='EXCHANGING'",
                            (digest(proof),json.dumps(binding),now+TTL,h)).rowcount
                if n!=1:raise LinkError("link_superseded")
            return proof,len(devices)
        except Exception:
            with self.db() as c:c.execute("DELETE FROM links WHERE state_hash=?",(h,))
            raise
    def confirm(self,uid,proof):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}",proof or ""):raise LinkError("invalid_confirmation")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT state_hash,binding,expires FROM links WHERE proof_hash=? AND uid=? AND stage='AUTHORIZED'",(digest(proof),uid)).fetchone()
            if not row or row[2]<int(time.time()):raise LinkError("confirmation_expired_or_wrong_account")
            b=json.loads(row[1])
            if b["telegram_user_id"]!=uid:raise LinkError("identity_mismatch")
            private_write(self.root/"bindings"/(str(uid)+".json"),b)
            c.execute("DELETE FROM links WHERE uid=?",(uid,))
            return int(b["devices_at_link"])
    def disconnect(self,uid):
        with self.db() as c:c.execute("DELETE FROM links WHERE uid=?",(uid,))
        p=self.root/"bindings"/(str(uid)+".json")
        if p.is_file():p.unlink()
    def refresh(self,uid,b):
        if not b.get("oauth_client_id"):return b
        route=b.get("oauth_route")
        cfg=self.route_config(route)
        if b.get("oauth_client_id")!=cfg["client_id"] or b.get("server_url")!=ENDPOINTS.get(route):raise LinkError("binding_route_mismatch")
        if int(b.get("expires_at",0))>int(time.time())+90:return b
        if not b.get("refresh_token"):raise LinkError("reconnect_required")
        d,sub=self.exchange({"grant_type":"refresh_token","refresh_token":b["refresh_token"]},route)
        if sub!=b["luch_account_id"]:raise LinkError("refresh_identity_mismatch")
        b={**b,"authorization":d["access_token"],"refresh_token":d.get("refresh_token") or b["refresh_token"],"expires_at":int(time.time())+int(d["expires_in"])}
        private_write(self.root/"bindings"/(str(uid)+".json"),b)
        return b

def serve(link,host="0.0.0.0",port=8097,browser_agent=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def page(self,code,title,body,proof=None):
            href="https://t.me/LuchAgentBot?start=link_"+proof if proof else "https://t.me/LuchAgentBot"
            out=('<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LUCH</title><style>body{background:#0b2930;color:#eaf7f5;font:18px system-ui;max-width:560px;margin:12vh auto;padding:24px}a{display:inline-block;background:#d3eee7;color:#0b2930;padding:14px 22px;border-radius:12px;text-decoration:none}p{line-height:1.55}</style><h1>'+html.escape(title)+'</h1><p>'+html.escape(body)+'</p><a href="'+html.escape(href,quote=True)+'">Open Telegram / Открыть Telegram</a></html>').encode()
            self.send_response(code);self.send_header("Content-Type","text/html; charset=utf-8");self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer");self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'");self.send_header("Content-Length",str(len(out)));self.end_headers();self.wfile.write(out)
        def do_OPTIONS(self):
            if browser_agent and browser_agent.handle(self,"OPTIONS",urllib.parse.urlsplit(self.path).path):return
            self.send_error(404)
        def do_POST(self):
            if browser_agent and browser_agent.handle(self,"POST",urllib.parse.urlsplit(self.path).path):return
            self.send_error(404)
        def do_GET(self):
            p=urllib.parse.urlsplit(self.path)
            if browser_agent and browser_agent.handle(self,"GET",p.path):return
            if p.path=="/telegram/oauth/health":
                self.send_response(200);self.send_header("Content-Type","text/plain");self.send_header("Content-Length","2");self.end_headers();self.wfile.write(b"OK");return
            if p.path!="/telegram/oauth/callback":return self.page(404,"LUCH","Not found.")
            if len(p.query)>5000:return self.page(400,"LUCH","Invalid callback.")
            q=urllib.parse.parse_qs(p.query)
            state=q.get("state",[""])[0]
            if browser_agent and browser_agent.owns_callback(state):
                channel=browser_agent.callback_channel(state)
                try:
                    if q.get("error"):raise LinkError("consent_denied")
                    browser_agent.complete(state,q.get("code",[""])[0])
                    if channel=="web":return browser_agent.web_redirect(self,True)
                    return browser_agent.callback_page(self,True)
                except Exception:
                    if channel=="web":return browser_agent.web_redirect(self,False)
                    return browser_agent.callback_page(self,False)
            if q.get("error"):return self.page(400,"LUCH","Access was not granted / Доступ не предоставлен.")
            try:
                proof,count=link.complete(q.get("state",[""])[0],q.get("code",[""])[0])
                return self.page(200,"LUCH — account authorized","Account verified through LUCH Core. Devices: "+str(count)+". Return to the same Telegram account to finish linking. / Аккаунт проверен. Вернитесь в тот же Telegram для завершения подключения.",proof)
            except LinkError as e:
                reason=str(e)
                if reason in ("core_http_401","core_http_403"):detail="This account or OAuth client is not admitted on this Core route. / Этот аккаунт или OAuth-клиент пока не допущен к выбранному Core."
                elif reason=="public_token_audience_mismatch":detail="Public LUCH authorization is not configured for the correct resource. / Публичная авторизация LUCH пока не настроена для этого ресурса."
                else:detail="Link could not be completed. Start /connect again. / Не удалось завершить подключение. Начните /connect заново."
                return self.page(400,"LUCH — connection not completed",detail)
            except Exception:return self.page(502,"LUCH","Connection unavailable. / Подключение недоступно.")
    server=ThreadingHTTPServer((host,port),Handler);server.daemon_threads=True
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    return server

def self_test():
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    with TemporaryDirectory() as d:
        root=Path(d);private_write(root/"oauth-client.json",{"issuer":ISSUER,"redirect_uri":REDIRECT,"auth_method":"none","client_id":"test-client"})
        private_write(root/"oauth-public-client.json",{"issuer":ISSUER,"redirect_uri":REDIRECT,"auth_method":"none","client_id":"test-public-client","resource":ENDPOINTS["public"]})
        x=OAuthLink(root);url=x.start(101,"owner");q=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        assert q["client_id"]==["test-client"]
        pub=urllib.parse.parse_qs(urllib.parse.urlsplit(x.start(202,"public")).query)
        assert pub["client_id"]==["test-public-client"] and pub["redirect_uri"]==[REDIRECT]
        def fixture_token(aud):
            return "fixture."+b64(json.dumps({"aud":aud,"iss":ISSUER,"sub":"fixture-user","client_id":"test-public-client"}).encode())+".fixture"
        def exchange_test(aud):
            calls=[]
            def request(url,form=None,token=None,timeout=20):
                calls.append((url,form))
                if url.endswith("/token"):
                    assert form["client_id"]=="test-public-client"
                    return {"access_token":fixture_token(aud),"refresh_token":"fixture-refresh","expires_in":3600}
                return {"sub":"fixture-user"}
            with patch(__name__+".json_request",request):
                return x.exchange({"grant_type":"authorization_code","code":"fixture"},"public")
        assert exchange_test(ENDPOINTS["public"])[1]=="fixture-user"
        try:exchange_test("authenticated");raise AssertionError("incorrect public audience")
        except LinkError as e:assert str(e)=="public_token_audience_mismatch"

        state=q["state"][0]
        with x.db() as c:r=c.execute("SELECT verifier FROM links WHERE state_hash=?",(digest(state),)).fetchone()
        assert q["code_challenge"][0]==b64(hashlib.sha256(r[0].encode()).digest())
        class Fake:
            def __init__(self,url,token):assert url==ENDPOINTS["owner"] and token=="fixture-access"
            def init(self):return {}
            def list_tools(self):return {"device_list","computer_read","computer_action","server_exec"}
            def call(self,n,a):assert n=="device_list";return {"ok":True,"devices":[{"deviceId":"fixture-mac"}]}
        with patch(__name__+".MCP",Fake),patch.object(x,"exchange",return_value=({"access_token":"fixture-access","refresh_token":"fixture-refresh","expires_in":3600},"fixture-user")):
            proof,count=x.complete(state,"fixture-code");assert count==1
            try:x.complete(state,"fixture-code");raise AssertionError("replayed")
            except LinkError:pass
            try:x.confirm(202,proof);raise AssertionError("wrong account")
            except LinkError:pass
            assert not (root/"bindings"/"202.json").exists()
            assert x.confirm(101,proof)==1
            b=read_private(root/"bindings"/"101.json")
            assert b["allowed_tools"]==["computer_action","computer_read","device_list"] and b["luch_account_id"]=="fixture-user"
            assert x.refresh(101,b)==b
            try:x.confirm(101,proof);raise AssertionError("replayed confirmation")
            except LinkError:pass
        x.disconnect(101);assert not (root/"bindings"/"101.json").exists()
        # A newer request invalidates earlier state.
        first=urllib.parse.parse_qs(urllib.parse.urlsplit(x.start(101)).query)["state"][0]
        x.start(101)
        try:x.complete(first,"fixture-code");raise AssertionError("superseded")
        except LinkError:pass
        print("PASS OAuth PKCE, distinct owner/public client selection, public audience consistency, one-time callback, Telegram owner binding, replay rejection, tool scope, refresh identity, disconnect; mocked OAuth/MCP.")
if __name__=="__main__":self_test()
