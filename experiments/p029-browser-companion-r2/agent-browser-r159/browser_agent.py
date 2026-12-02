"""Direct browser chat transport for the existing LUCH Agent.
OAuth PKCE, account-owned durable sessions and shared usage ledger. No Telegram identity required.
"""
import base64,hashlib,hmac,html,json,os,re,secrets,sqlite3,threading,time
import urllib.parse
from pathlib import Path
import oauth_link as oauth
import media_input as media

PREFIX="/telegram/oauth/agent"
BROWSER_MCP="https://api.lenarsalimov.ru/luch/browser/mcp"
CORE_MCP=oauth.ENDPOINTS["public"]
TOKEN_RE=re.compile(r"^[A-Za-z0-9_-]{43}$")
MAX_BODY=29*1024*1024
LOCKS={};LOCK_GUARD=threading.Lock()
class ChatError(RuntimeError):pass

def account_lock(account):
    with LOCK_GUARD:return LOCKS.setdefault(str(account),threading.RLock())

def ensure_tables(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS browser_agent_links(telegram_uid INTEGER PRIMARY KEY,account_id TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS browser_agent_auth(state_hash TEXT PRIMARY KEY,claim_hash TEXT NOT NULL UNIQUE,verifier TEXT NOT NULL,stage TEXT NOT NULL,expires INTEGER NOT NULL,binding TEXT);
      CREATE TABLE IF NOT EXISTS browser_agent_sessions(token_hash TEXT PRIMARY KEY,account_id TEXT NOT NULL,binding TEXT NOT NULL,created INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS browser_agent_tasks(account_id TEXT NOT NULL,request_id TEXT NOT NULL,question TEXT NOT NULL,state TEXT NOT NULL,answer TEXT,spent INTEGER NOT NULL DEFAULT 0,created INTEGER NOT NULL,PRIMARY KEY(account_id,request_id));
    """)
def map_telegram(db,uid,account):
    if not isinstance(account,str) or not re.fullmatch(r"[a-fA-F0-9-]{36}",account):return
    with db:db.execute("INSERT INTO browser_agent_links VALUES(?,?) ON CONFLICT(telegram_uid) DO UPDATE SET account_id=excluded.account_id",(uid,account))
def account_of(db,uid):
    r=db.execute("SELECT account_id FROM browser_agent_links WHERE telegram_uid=?",(uid,)).fetchone()
    return r[0] if r else None
def spend_for_account(db,account):
    a=db.execute("SELECT coalesce(sum(u.spent),0) FROM users u JOIN browser_agent_links l ON l.telegram_uid=u.uid WHERE l.account_id=?",(account,)).fetchone()[0]
    b=db.execute("SELECT coalesce(sum(spent),0) FROM browser_agent_tasks WHERE account_id=?",(account,)).fetchone()[0]
    return int(a+b)
def spend_for_telegram(db,uid):
    sub=account_of(db,uid)
    if sub:return spend_for_account(db,sub)
    r=db.execute("SELECT spent FROM users WHERE uid=?",(uid,)).fetchone()
    return int(r[0]) if r else 0
def hash_secret(s):return hashlib.sha256(s.encode()).hexdigest()
def b64(b):return base64.urlsafe_b64encode(b).decode().rstrip("=")
def secret():return secrets.token_urlsafe(32)
def valid_secret(s):return isinstance(s,str) and TOKEN_RE.fullmatch(s)
def browser_origin(s):
    return s in ("https://luch.lenarsalimov.ru",) or bool(re.fullmatch(r"(?:chrome|moz|safari-web)-extension://[A-Za-z0-9._-]{8,128}",s or ""))

class BrowserAgent:
    def __init__(self,root,model,model_key,budget,cost_fn):
        self.root=Path(root);self.path=self.root/"state.db"
        self.cfg=oauth.read_private(self.root/"oauth-browser-client.json")
        if self.cfg.get("issuer")!=oauth.ISSUER or self.cfg.get("redirect_uri")!=oauth.REDIRECT or self.cfg.get("auth_method")!="none" or not self.cfg.get("client_id"):raise ChatError("browser_client_invalid")
        self.model=model;self.key=model_key;self.budget=budget;self.cost_fn=cost_fn
        with self.db() as db:
            ensure_tables(db)
            db.execute("UPDATE browser_agent_tasks SET state='UNKNOWN' WHERE state='PROCESSING'")
            for p in (self.root/"bindings").glob("*.json"):
                try:
                    d=oauth.read_private(p);uid=int(p.stem)
                    if d.get("telegram_user_id")==uid and d.get("oauth_client_id"):map_telegram(db,uid,d.get("luch_account_id"))
                except Exception:pass
    def db(self):
        c=sqlite3.connect(self.path,timeout=15);c.execute("PRAGMA secure_delete=ON");return c
    def start(self):
        state=secret();claim=secret();verifier=secrets.token_urlsafe(48);now=int(time.time())
        with self.db() as db:
            db.execute("DELETE FROM browser_agent_auth WHERE expires<?",(now,))
            db.execute("INSERT INTO browser_agent_auth VALUES(?,?,?,'WAITING',?,NULL)",(hash_secret(state),hash_secret(claim),verifier,now+oauth.TTL))
        url=oauth.ISSUER+"/oauth/authorize?"+urllib.parse.urlencode({"client_id":self.cfg["client_id"],"redirect_uri":oauth.REDIRECT,"response_type":"code","scope":"openid email profile offline_access","state":state,"code_challenge":b64(hashlib.sha256(verifier.encode()).digest()),"code_challenge_method":"S256"})
        return {"authorization_url":url,"claim":claim,"expires_in":oauth.TTL}
    def owns_callback(self,state):
        if not valid_secret(state):return False
        with self.db() as db:return bool(db.execute("SELECT 1 FROM browser_agent_auth WHERE state_hash=?",(hash_secret(state),)).fetchone())
    def exchange(self,form):
        d=oauth.json_request(oauth.ISSUER+"/oauth/token",{**form,"client_id":self.cfg["client_id"]})
        if not isinstance(d.get("access_token"),str) or not isinstance(d.get("expires_in"),(int,float)):raise ChatError("token_invalid")
        info=oauth.json_request(oauth.ISSUER+"/oauth/userinfo",token=d["access_token"])
        sub=info.get("sub")
        if not isinstance(sub,str) or not re.fullmatch(r"[a-fA-F0-9-]{36}",sub):raise ChatError("identity_invalid")
        # UserInfo authenticates the token at the issuer; these checks bind it to this app.
        try:
            seg=d["access_token"].split(".")[1]
            claims=json.loads(base64.urlsafe_b64decode(seg+"="*((-len(seg))%4)))
        except Exception:raise ChatError("token_claims_invalid") from None
        if claims.get("iss")!=oauth.ISSUER or claims.get("sub")!=sub or claims.get("client_id")!=self.cfg["client_id"]:raise ChatError("identity_mismatch")
        return {"account_id":sub,"authorization":d["access_token"],"refresh_token":d.get("refresh_token"),"expires_at":int(time.time())+int(d["expires_in"]),"oauth_client_id":self.cfg["client_id"]}
    def complete(self,state,code):
        if not valid_secret(state) or not isinstance(code,str) or not code or len(code)>2048:raise ChatError("invalid_callback")
        h=hash_secret(state)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT verifier,stage,expires FROM browser_agent_auth WHERE state_hash=?",(h,)).fetchone()
            if not row or row[1]!="WAITING" or row[2]<time.time():raise ChatError("expired_or_replayed")
            db.execute("UPDATE browser_agent_auth SET stage='EXCHANGING' WHERE state_hash=?",(h,))
        try:
            b=self.exchange({"grant_type":"authorization_code","code":code,"redirect_uri":oauth.REDIRECT,"code_verifier":row[0]})
            with self.db() as db:
                n=db.execute("UPDATE browser_agent_auth SET stage='AUTHORIZED',verifier='',binding=?,expires=? WHERE state_hash=? AND stage='EXCHANGING'",(json.dumps(b),int(time.time())+oauth.TTL,h)).rowcount
                if n!=1:raise ChatError("login_superseded")
        except Exception:
            with self.db() as db:db.execute("UPDATE browser_agent_auth SET stage='FAILED',verifier='',binding=NULL WHERE state_hash=?",(h,))
            raise
    def finish(self,claim):
        if not valid_secret(claim):raise ChatError("login_expired")
        h=hash_secret(claim)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT stage,binding,expires FROM browser_agent_auth WHERE claim_hash=?",(h,)).fetchone()
            if not row or row[2]<time.time():raise ChatError("login_expired")
            if row[0]=="FAILED":raise ChatError("login_failed")
            if row[0]!="AUTHORIZED":return {"pending":True}
            b=json.loads(row[1]);token=secret()
            db.execute("INSERT INTO browser_agent_sessions VALUES(?,?,?,?)",(hash_secret(token),b["account_id"],json.dumps(b),int(time.time())))
            db.execute("DELETE FROM browser_agent_auth WHERE claim_hash=?",(h,))
            return {"session":token,"signed_in":True}
    def session(self,token):
        if not valid_secret(token):raise ChatError("sign_in_required")
        h=hash_secret(token)
        with self.db() as db:
            row=db.execute("SELECT account_id,binding FROM browser_agent_sessions WHERE token_hash=?",(h,)).fetchone()
        if not row:raise ChatError("sign_in_required")
        b=json.loads(row[1])
        if b.get("account_id")!=row[0] or b.get("oauth_client_id")!=self.cfg["client_id"]:raise ChatError("sign_in_required")
        return h,b
    def renewed(self,h,b):
        if int(b.get("expires_at",0))>int(time.time())+90:return b
        if not b.get("refresh_token"):raise ChatError("sign_in_required")
        new=self.exchange({"grant_type":"refresh_token","refresh_token":b["refresh_token"]})
        if new["account_id"]!=b["account_id"]:raise ChatError("identity_mismatch")
        new["refresh_token"]=new.get("refresh_token") or b["refresh_token"]
        with self.db() as db:
            if db.execute("UPDATE browser_agent_sessions SET binding=? WHERE token_hash=?",(json.dumps(new),h)).rowcount!=1:raise ChatError("sign_in_required")
        return new
    def discover(self,b):
        # Only the signed-in user's existing authorized routes. Never borrow another account's credentials.
        token=b["authorization"]
        for endpoint in (BROWSER_MCP,CORE_MCP):
            try:
                m=oauth.MCP(endpoint,token);m.init();names=m.list_tools()
                if endpoint==BROWSER_MCP:
                    names={n for n in names if n.startswith("browser_") and n not in {"browser_companion_pairing_create","browser_companion_revoke_device"}}
                    if "browser_companion_status" not in names and "browser_list_approved_tabs" not in names:continue
                else:
                    names=names&oauth.DEVICE_TOOLS
                    if "device_list" not in names:continue
                return {"server_url":endpoint,"authorization":token,"allowed_tools":sorted(names)}
            except Exception:continue
        return None
    def status(self,token):
        h,b=self.session(token);sub=b["account_id"]
        with self.db() as db:
            spent=spend_for_account(db,sub)
            count=db.execute("SELECT count(*) FROM browser_agent_tasks WHERE account_id=? AND state='COMPLETED'",(sub,)).fetchone()[0]
        return {"signed_in":True,"spent":spent,"remaining":max(0,self.budget-spent),"allowance":self.budget,"completed":count}
    def history(self,token):
        _,b=self.session(token)
        with self.db() as db:
            rows=db.execute("SELECT request_id,question,state,answer FROM browser_agent_tasks WHERE account_id=? ORDER BY created DESC,rowid DESC LIMIT 40",(b["account_id"],)).fetchall()
        return {"tasks":[dict(zip(("id","question","state","answer"),r)) for r in rows[::-1]]}
    def logout(self,token):
        h,_=self.session(token)
        with self.db() as db:db.execute("DELETE FROM browser_agent_sessions WHERE token_hash=?",(h,))
        return {"signed_in":False}
    def chat(self,token,data):
        h,b=self.session(token);sub=b["account_id"]
        rid=data.get("id")
        if not isinstance(rid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,80}",rid):raise ChatError("request_id_invalid")
        text=data.get("text") or "";attachment=data.get("attachment")
        if not isinstance(text,str) or len(text)>30000 or (not text.strip() and not attachment):raise ChatError("message_invalid")
        with account_lock(sub):
            h,b=self.session(token)
            b=self.renewed(h,b)
            with self.db() as db:
                old=db.execute("SELECT state,answer,spent FROM browser_agent_tasks WHERE account_id=? AND request_id=?",(sub,rid)).fetchone()
                if old:return {"state":old[0],"answer":old[1],"remaining":max(0,self.budget-spend_for_account(db,sub))}
                spent=spend_for_account(db,sub)
                if spent>=self.budget:raise ChatError("beta_budget")
            question=text.strip();model_input=question;audio_cost=0
            raw=None;meta=None
            if attachment:
                if not isinstance(attachment,dict):raise ChatError("attachment_invalid")
                name=Path(str(attachment.get("name") or "file")).name[:160]
                ext=Path(name).suffix.lower()
                try:raw=base64.b64decode(attachment.get("base64",""),validate=True)
                except Exception:raise ChatError("attachment_invalid") from None
                if not raw or len(raw)>media.MAX_BYTES:raise ChatError("file_too_large")
                kind="audio" if ext in media.AUDIO_EXT else "image" if ext in media.IMAGE_MIME else "file"
                meta={"kind":kind,"name":name}
                if kind=="file" and ext not in media.DOC_EXT:raise ChatError("unsupported_document")
                question=(question+"\n" if question else "")+"["+name+"]"
            with self.db() as db:
                history=[]
                for q,a in db.execute("SELECT question,answer FROM browser_agent_tasks WHERE account_id=? AND state='COMPLETED' ORDER BY created DESC,rowid DESC LIMIT 10",(sub,)).fetchall()[::-1]:
                    history.extend([{"role":"user","content":q},{"role":"assistant","content":a or ""}])
                # Keep the existing agent context size bound.
                while sum(len(x["content"]) for x in history)>18000 and len(history)>=2:history=history[2:]
                db.execute("INSERT INTO browser_agent_tasks(account_id,request_id,question,state,created) VALUES(?,?,?,'PROCESSING',?)",(sub,rid,question,int(time.time())))
            try:
                if meta:
                    if meta["kind"]=="audio":
                        transcript,duration=media.transcribe(self.key,raw,meta["name"])
                        audio_cost=media.duration_cost(duration if duration is not None else max(1,float(attachment.get("duration") or 1)))
                        with self.db() as db:
                            db.execute("UPDATE browser_agent_tasks SET spent=? WHERE account_id=? AND request_id=?",(audio_cost,sub,rid))
                        model_input=(text+"\n" if text else "")+transcript;question=model_input
                    else:model_input=[{"type":"input_text","text":text or "Describe this attachment and help me understand it."},media.content(meta,raw)]
                with self.db() as db:
                    if spend_for_account(db,sub)>=self.budget:raise ChatError("beta_budget")
                binding=self.discover(b)
                answer,usage,response_id,search_calls,tools,status=self.model(self.key,sub,model_input,history,binding)
                cost=self.cost_fn(usage,search_calls)+audio_cost
                state="COMPLETED" if status=="completed" else "INCOMPLETE"
                with self.db() as db:
                    db.execute("UPDATE browser_agent_tasks SET question=?,state=?,answer=?,spent=? WHERE account_id=? AND request_id=?",(question,state,answer,cost,sub,rid))
                    remaining=max(0,self.budget-spend_for_account(db,sub))
                return {"state":state,"answer":answer,"remaining":remaining,"tool_calls":tools,"browser_connected":bool(binding)}
            except Exception:
                with self.db() as db:db.execute("UPDATE browser_agent_tasks SET state='UNKNOWN' WHERE account_id=? AND request_id=? AND state='PROCESSING'",(sub,rid))
                raise
    def reply(self,h,status,data):
        b=json.dumps(data,ensure_ascii=False).encode()
        h.send_response(status);h.send_header("Content-Type","application/json; charset=utf-8");h.send_header("Cache-Control","no-store");h.send_header("Referrer-Policy","no-referrer");h.send_header("Vary","Origin")
        origin=h.headers.get("Origin","")
        if browser_origin(origin):h.send_header("Access-Control-Allow-Origin",origin)
        h.send_header("Content-Length",str(len(b)));h.end_headers();h.wfile.write(b)
    def callback_page(self,h,ok):
        title="LUCH — account connected" if ok else "LUCH — connection not completed"
        message="Return to the LUCH side panel. You can close this tab. / Вернитесь в боковую панель LUCH. Эту вкладку можно закрыть." if ok else "Return to the LUCH side panel and sign in again. / Вернитесь в панель LUCH и повторите вход."
        b=("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>"+html.escape(title)+"</title><style>body{font:18px system-ui;max-width:560px;margin:12vh auto;padding:24px;color:#143c43}</style><h1>"+html.escape(title)+"</h1><p>"+html.escape(message)+"</p>").encode()
        h.send_response(200 if ok else 400);h.send_header("Content-Type","text/html; charset=utf-8");h.send_header("Cache-Control","no-store");h.send_header("Referrer-Policy","no-referrer");h.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");h.send_header("Content-Length",str(len(b)));h.end_headers();h.wfile.write(b)
    def handle(self,h,method,path):
        if not path.startswith(PREFIX+"/"):return False
        if method=="OPTIONS":
            origin=h.headers.get("Origin","")
            h.send_response(204)
            if browser_origin(origin):
                h.send_header("Access-Control-Allow-Origin",origin);h.send_header("Access-Control-Allow-Methods","GET, POST, OPTIONS");h.send_header("Access-Control-Allow-Headers","Authorization, Content-Type")
            h.send_header("Vary","Origin");h.end_headers();return True
        op=path[len(PREFIX)+1:]
        try:
            if op=="health" and method=="GET":self.reply(h,200,{"ok":True,"service":"LUCH Agent Browser"});return True
            if method!="POST":raise ChatError("method_not_allowed")
            n=int(h.headers.get("Content-Length","0"))
            if n<0 or n>MAX_BODY:raise ChatError("file_too_large")
            data=json.loads(h.rfile.read(n)) if n else {}
            if not isinstance(data,dict):raise ChatError("invalid_json")
            auth=h.headers.get("Authorization","");token=auth[7:] if auth.startswith("Bearer ") else ""
            if op=="auth/start":out=self.start()
            elif op=="auth/finish":out=self.finish(data.get("claim"))
            elif op=="status":out=self.status(token)
            elif op=="history":out=self.history(token)
            elif op=="logout":out=self.logout(token)
            elif op=="chat":out=self.chat(token,data)
            else:raise ChatError("not_found")
            self.reply(h,200,{"ok":True,**out})
        except (ChatError,media.MediaError,oauth.LinkError) as e:
            code=str(e)
            if not re.fullmatch(r"[a-z0-9_]{1,80}",code):code="request_failed"
            self.reply(h,401 if code=="sign_in_required" else 400,{"ok":False,"error":code})
        except Exception as e:
            print("browser_agent_error",type(e).__name__,flush=True)
            self.reply(h,502,{"ok":False,"error":"request_failed"})
        return True
