"""Owner-scoped registration at the existing LUCH OAuth issuer (RFC 7591).
Registration is not authorization, consent, or a Core resource grant.
"""
import json,re,time,sqlite3,http.client,urllib.request,urllib.error,uuid
import core_mcp
ISSUER="https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1"
REGISTRATION_ENDPOINT=ISSUER+"/oauth/clients/register"
AUTHORIZATION_ENDPOINT=ISSUER+"/oauth/authorize"
TOKEN_ENDPOINT=ISSUER+"/oauth/token"
OAUTH_RESOURCE=core_mcp.ENDPOINTS["public"]
OAUTH_SCOPE="openid email profile"
LIMIT=32768
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
OPENER=urllib.request.build_opener(NoRedirect())
def initialize(c):
    c.execute("""CREATE TABLE IF NOT EXISTS studio_oauth_clients (
      app_id TEXT PRIMARY KEY REFERENCES studio_apps(id) ON DELETE CASCADE,
      client_name TEXT NOT NULL, redirect_uri TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('pending','registered','rejected','unknown')),
      client_id TEXT UNIQUE, updated INTEGER NOT NULL)""")
def _name(row):
    # Stable per-app suffix permits reconciliation of an ambiguous issuer response.
    suffix=" (LUCH Studio "+row["id"][:12]+")"
    return row["name"][:100-len(suffix)]+suffix
def _metadata(row):
    return {"client_name":_name(row),"redirect_uris":[row["redirect_uri"]],
            "client_type":"public","token_endpoint_auth_method":"none",
            "grant_types":["authorization_code"]}
def view(c,uid,appid):
    row=c.execute("""SELECT a.id,a.name,a.redirect_uri AS saved_redirect,
        o.client_name,o.redirect_uri,o.status,o.client_id,o.updated
        FROM studio_apps a LEFT JOIN studio_oauth_clients o ON o.app_id=a.id
        WHERE a.id=? AND a.user_id=?""",(appid,uid)).fetchone()
    if not row or not row["status"]:return None
    current=row["client_name"]==_name(row) and row["redirect_uri"]==row["saved_redirect"]
    return {"status":row["status"],"configuration_current":current,
            "client_id":row["client_id"],"client_name":row["client_name"],
            "redirect_uri":row["redirect_uri"],"updated":row["updated"]}
def export(c,uid,appid):
    x=view(c,uid,appid)
    if not x or x["status"]!="registered" or not x["configuration_current"]:return None
    return {"schema":"luch.studio.oauth-client.v1","app_id":appid,"client_id":x["client_id"],
            "client_name":x["client_name"],"redirect_uri":x["redirect_uri"],
            "issuer":ISSUER,"authorization_endpoint":AUTHORIZATION_ENDPOINT,
            "token_endpoint":TOKEN_ENDPOINT,"scope":OAUTH_SCOPE,
            "resource":OAUTH_RESOURCE,"grant_type":"authorization_code",
            "token_endpoint_auth_method":"none","code_challenge_method":"S256",
            "core_grant_verified":False}
def _send(metadata):
    req=urllib.request.Request(REGISTRATION_ENDPOINT,json.dumps(metadata).encode(),
        {"Content-Type":"application/json","Accept":"application/json"},method="POST")
    try:
        with OPENER.open(req,timeout=10) as r:
            raw=r.read(LIMIT+1)
            if r.status not in (200,201) or len(raw)>LIMIT: return "unknown",None
            out=json.loads(raw)
    except urllib.error.HTTPError as e:
        return ("rejected" if e.code in (400,401,403,404,405,422,429) else "unknown"),None
    except (OSError,ValueError,TypeError,http.client.HTTPException):
        return "unknown",None
    try:
        ident=out["client_id"]
        if (not isinstance(ident,str) or str(uuid.UUID(ident))!=ident.lower()
            or out.get("client_type")!="public" or out.get("client_secret")
            or out.get("token_endpoint_auth_method")!="none"
            or out.get("redirect_uris")!=metadata["redirect_uris"]
            or out.get("grant_types")!=metadata["grant_types"]
            or out.get("client_name")!=metadata["client_name"]
            or out.get("response_types",["code"])!=["code"]):
            return "unknown",None
    except (KeyError,TypeError,ValueError,AttributeError):
        return "unknown",None
    return "registered",ident
def register(c,uid,data,digest_fn):
    if (set(data)!={"id","draft_revision"}
        or not isinstance(data["id"],str) or not re.fullmatch(r"[a-f0-9]{32}",data["id"])
        or not isinstance(data["draft_revision"],str)
        or not re.fullmatch(r"[a-f0-9]{64}",data["draft_revision"])):
        return 400,{"ok":False,"error":"invalid_registration"}
    appid=data["id"]
    # Claim in a short transaction BEFORE the single outbound registration.
    with c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT id,name,redirect_uri,requested_scope,description FROM studio_apps WHERE id=? AND user_id=?",(appid,uid)).fetchone()
        if not row:return 404,{"ok":False,"error":"not_found"}
        if digest_fn(row)!=data["draft_revision"]:
            return 409,{"ok":False,"error":"draft_changed"}
        old=view(c,uid,appid)
        if old and old["status"]!="rejected":
            if old["status"]=="registered" and old["configuration_current"]:
                return 200,{"ok":True,"registration":old}
            return 409,{"ok":False,"error":"registration_requires_reconciliation","registration":old}
        metadata=_metadata(row)
        c.execute("""INSERT INTO studio_oauth_clients VALUES(?,?,?,'pending',NULL,?)
          ON CONFLICT(app_id) DO UPDATE SET client_name=excluded.client_name,
          redirect_uri=excluded.redirect_uri,status='pending',client_id=NULL,updated=excluded.updated""",
          (appid,metadata["client_name"],row["redirect_uri"],int(time.time())))
    status,ident=_send(metadata)
    def finish(state,client):
        with c:
            return c.execute("""UPDATE studio_oauth_clients SET status=?,client_id=?,updated=?
                WHERE app_id=? AND status='pending' AND client_name=? AND redirect_uri=?""",
                (state,client,int(time.time()),appid,metadata["client_name"],metadata["redirect_uris"][0])).rowcount
    try:changed=finish(status,ident)
    except sqlite3.IntegrityError:
        # A duplicate issuer client ID must not be assigned to a second application.
        status="unknown";changed=finish(status,None)
    if changed!=1:return 409,{"ok":False,"error":"registration_requires_reconciliation"}
    result=view(c,uid,appid)
    if status=="registered":return 201,{"ok":True,"registration":result}
    return (422 if status=="rejected" else 502),{"ok":False,"error":"issuer_"+status,"registration":result}
