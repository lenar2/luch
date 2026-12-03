"""Session-bound Home -> existing Core preferences, OAuth PKCE; no preference store."""
import base64, hashlib, json, os, secrets, time, threading, urllib.parse as u, urllib.request as q
from contextlib import contextmanager

ISSUER="https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1"
REDIRECT="https://luch.lenarsalimov.ru/home/api/core-settings-callback"
class LinkError(Exception):
    def __init__(self,status,code): self.status,self.code=status,code
class NoRedirect(q.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def config():
    client=os.getenv("LUCH_HOME_SETTINGS_CLIENT_ID","")
    endpoint=os.getenv("LUCH_HOME_SETTINGS_ENDPOINT","")
    v=u.urlsplit(endpoint)
    if not client or v.scheme!="https" or v.netloc!="api.lenarsalimov.ru" or not v.path.endswith("/v1/settings/tools") or v.query or v.fragment:
        raise LinkError(503,"SETTINGS_CONNECTION_NOT_CONFIGURED")
    return client,endpoint
def json_request(url,method="GET",form=None,body=None,token=None):
    headers={"Accept":"application/json"}
    data=None
    if form is not None:
        data=u.urlencode(form).encode();headers["Content-Type"]="application/x-www-form-urlencoded"
    if body is not None:
        data=json.dumps(body).encode();headers["Content-Type"]="application/json"
    if token: headers["Authorization"]="Bearer "+token
    req=q.Request(url,data=data,headers=headers,method=method)
    try:
        with q.build_opener(NoRedirect()).open(req,timeout=12) as res:
            status=res.status;raw=res.read(131073)
    except q.HTTPError as e:
        if e.code in (401,403,409,429): raise LinkError(e.code,"CORE_REVISION_CONFLICT" if e.code==409 else "CORE_REQUEST_DENIED")
        raise LinkError(502,"CORE_REQUEST_FAILED") from None
    except (OSError,ValueError):
        raise LinkError(502,"CORE_REQUEST_FAILED") from None
    if status!=200 or len(raw)>131072: raise LinkError(502,"CORE_INVALID_RESPONSE")
    try: result=json.loads(raw)
    except ValueError: raise LinkError(502,"CORE_INVALID_RESPONSE") from None
    if not isinstance(result,dict): raise LinkError(502,"CORE_INVALID_RESPONSE")
    return result
# Access tokens live only in this process, never in the Home SQLite file or backups.
_tokens={};_token_lock=threading.Lock()
# Serialize only dispatch and link invalidation for one Home session.
# Waiters retain the same lock; idle sessions leave no lock-map entry.
_link_guards={};_link_guards_lock=threading.Lock()
@contextmanager
def link_guard(sid):
    with _link_guards_lock:
        entry=_link_guards.get(sid)
        if entry is None:
            entry=[threading.RLock(),0]
            _link_guards[sid]=entry
        entry[1]+=1
    try:
        with entry[0]:yield
    finally:
        with _link_guards_lock:
            entry[1]-=1
            if entry[1]==0:del _link_guards[sid]
def linked_row(c,sid,client):
    now=int(time.time())
    return c.execute("""SELECT l.* FROM core_settings_link l
       JOIN sessions s ON s.digest=l.sid
       WHERE l.sid=? AND l.stage='LINKED' AND l.expires>? AND l.client_id=?
         AND s.expires>=?""",(sid,now,client,now)).fetchone()
def token_for(row):
    with _token_lock:return _tokens.get((row["sid"],row["state_hash"]))
def drop_tokens(sid):
    with _token_lock:
        for key in list(_tokens):
            if key[0]==sid: _tokens.pop(key,None)
def prune(c,now):
    c.execute("DELETE FROM core_settings_link WHERE expires<=?",(now,))
    valid={(r["sid"],r["state_hash"]) for r in c.execute("SELECT sid,state_hash FROM core_settings_link WHERE expires>?",(now,))}
    with _token_lock:
        for key in list(_tokens):
            if key not in valid:_tokens.pop(key,None)
def initialize(c):
    c.execute("""CREATE TABLE IF NOT EXISTS core_settings_link (
      sid TEXT PRIMARY KEY REFERENCES sessions(digest) ON DELETE CASCADE,
      state_hash TEXT NOT NULL, verifier TEXT NOT NULL, stage TEXT NOT NULL,
      expires INTEGER NOT NULL, client_id TEXT NOT NULL, sub TEXT, label TEXT
    )""")
def state(c,sid):
    row=c.execute("SELECT * FROM core_settings_link WHERE sid=?",(sid,)).fetchone()
    if not row or row["expires"]<=int(time.time()): return {"ok":True,"stage":"UNLINKED"}
    if row["stage"] in ("AUTHORIZED","LINKED") and not token_for(row):return {"ok":True,"stage":"UNLINKED"}
    return {"ok":True,"stage":row["stage"],"subject":row["sub"],"account":row["label"]}
def start(c,sid):
    client,_=config()
    nonce=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(48)
    with link_guard(sid):
        drop_tokens(sid)
        c.execute("DELETE FROM core_settings_link WHERE sid=?",(sid,))
        c.execute("INSERT INTO core_settings_link(sid,state_hash,verifier,stage,expires,client_id) VALUES(?,?,?,'PENDING',?,?)",(sid,digest(nonce),verifier,int(time.time())+600,client))
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return {"ok":True,"authorize_url":ISSUER+"/oauth/authorize?"+u.urlencode({"client_id":client,"redirect_uri":REDIRECT,"response_type":"code","scope":"openid email","state":nonce,"code_challenge":challenge,"code_challenge_method":"S256"})}
def callback(db,sid,query):
    client,_=config()
    params=u.parse_qs(query,keep_blank_values=True)
    if "error" in params or any(len(params.get(k,[]))!=1 or not params[k][0] for k in ("state","code")):
        raise LinkError(400,"OAUTH_CALLBACK_INVALID")
    with db() as c:
        row=c.execute("SELECT * FROM core_settings_link WHERE sid=? AND state_hash=? AND stage='PENDING' AND client_id=? AND expires>?",(sid,digest(params["state"][0]),client,int(time.time()))).fetchone()
        if not row: raise LinkError(400,"OAUTH_STATE_INVALID")
        changed=c.execute("UPDATE core_settings_link SET stage='EXCHANGING',verifier='' WHERE sid=? AND state_hash=? AND stage='PENDING'",(sid,row["state_hash"])).rowcount
        if changed!=1: raise LinkError(409,"OAUTH_STATE_USED")
    d=json_request(ISSUER+"/oauth/token","POST",form={"grant_type":"authorization_code","code":params["code"][0],"client_id":client,"redirect_uri":REDIRECT,"code_verifier":row["verifier"]})
    token=d.get("access_token");ttl=d.get("expires_in")
    if not isinstance(token,str) or not token or type(ttl) not in (int,float) or not 1<=ttl<=31536000 or str(d.get("token_type","")).lower()!="bearer": raise LinkError(502,"OAUTH_TOKEN_INVALID")
    info=json_request(ISSUER+"/oauth/userinfo",token=token);sub=info.get("sub")
    if not isinstance(sub,str) or not sub: raise LinkError(502,"OAUTH_SUBJECT_INVALID")
    label=info.get("email") if info.get("email_verified") is True else sub
    if not isinstance(label,str): label=sub
    with link_guard(sid):
        with db() as c:
            changed=c.execute("""UPDATE core_settings_link SET stage='AUTHORIZED',sub=?,label=?,expires=?
                WHERE sid=? AND state_hash=? AND stage='EXCHANGING' AND EXISTS
                (SELECT 1 FROM sessions WHERE digest=? AND expires>?)""",
                (sub,label,int(time.time())+int(ttl),sid,row["state_hash"],sid,int(time.time()))).rowcount
            if changed!=1: raise LinkError(409,"OAUTH_SESSION_CHANGED")
        with _token_lock:_tokens[(sid,row["state_hash"])]=token
def confirm(c,sid,subject):
    if not isinstance(subject,str) or not subject: raise LinkError(400,"OAUTH_SUBJECT_INVALID")
    row=c.execute("SELECT * FROM core_settings_link WHERE sid=?",(sid,)).fetchone()
    if not row or not token_for(row):raise LinkError(403,"CORE_ACCOUNT_LINK_REQUIRED")
    n=c.execute("UPDATE core_settings_link SET stage='LINKED' WHERE sid=? AND stage='AUTHORIZED' AND sub=? AND expires>?",(sid,subject,int(time.time()))).rowcount
    if n!=1: raise LinkError(409,"OAUTH_CONFIRMATION_CHANGED")
    return state(c,sid)
def disconnect(c,sid):
    # A previously dispatched request may finish; disconnect waits for it.
    # A request still checking userinfo cannot dispatch after invalidation.
    with link_guard(sid):
        drop_tokens(sid)
        c.execute("DELETE FROM core_settings_link WHERE sid=?",(sid,))
    return {"ok":True,"stage":"UNLINKED"}
def settings(c,sid,body=None):
    client,endpoint=config()
    row=linked_row(c,sid,client)
    if not row: raise LinkError(403,"CORE_ACCOUNT_LINK_REQUIRED")
    token=token_for(row)
    if not token:raise LinkError(403,"CORE_ACCOUNT_LINK_REQUIRED")
    # Revalidate issuer subject before each operation; Core independently verifies client and token.
    info=json_request(ISSUER+"/oauth/userinfo",token=token)
    if info.get("sub")!=row["sub"]: raise LinkError(403,"OAUTH_SUBJECT_CHANGED")
    if body is not None:
        if set(body)!={"revision","enabled"} or type(body["revision"]) is not int or body["revision"]<0 or not isinstance(body["enabled"],dict) or not body["enabled"] or len(body["enabled"])>166 or any(type(v) is not bool for v in body["enabled"].values()):
            raise LinkError(400,"INVALID_TOOL_SETTINGS")
    with link_guard(sid):
        current=linked_row(c,sid,client)
        if not current or current["state_hash"]!=row["state_hash"] or current["sub"]!=row["sub"] or token_for(current)!=token:
            raise LinkError(403,"CORE_ACCOUNT_LINK_REQUIRED")
        # Holding only this session's guard through submission/response means
        # disconnect cannot acknowledge before an already-dispatched call settles.
        return json_request(endpoint,"GET" if body is None else "PUT",body=body,token=token)
