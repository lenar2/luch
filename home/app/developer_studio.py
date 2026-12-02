"""Private developer metadata. Requested scopes are not OAuth grants."""
import re,secrets,time,hashlib,json
from urllib.parse import urlsplit
SCOPE="files_read"
ROUTES=("/api/studio/register","/api/studio/configure")
def initialize(c):
    c.execute("""CREATE TABLE IF NOT EXISTS studio_apps (
      id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      name TEXT NOT NULL, redirect_uri TEXT NOT NULL, requested_scope TEXT NOT NULL,
      description TEXT NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS studio_owner ON studio_apps(user_id,created)")
    c.execute("""CREATE TABLE IF NOT EXISTS studio_registration_intents (
      user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      intent_key TEXT NOT NULL, app_id TEXT NOT NULL UNIQUE REFERENCES studio_apps(id) ON DELETE CASCADE,
      request_digest TEXT NOT NULL, PRIMARY KEY(user_id,intent_key))""")
def view(c,uid):
    rows=c.execute("SELECT a.id,a.name,a.redirect_uri,a.requested_scope,a.description,a.created,a.updated,i.intent_key FROM studio_apps a LEFT JOIN studio_registration_intents i ON i.app_id=a.id AND i.user_id=a.user_id WHERE a.user_id=? ORDER BY a.created,a.id",(uid,)).fetchall()
    return {"ok":True,"apps":[{**dict(r),"visibility":"private","oauth_status":"not_registered","execution_status":"not_connected"} for r in rows],
            "supported_requested_scopes":[SCOPE],"runtime_connected":False,"account_key":hashlib.sha256(uid.encode()).hexdigest()}
SDK_REF="7fc4a54f1fdd3a037c4d07aefc3f53ca77936f49"
SDK_SHA256="0fb75debd4fbf7eb507ef07890e864cad1c87b7038e6f55d3f6f624e8a4a5a94"
def sdk_config(c,uid,appid):
    if not re.fullmatch(r"[a-f0-9]{32}",appid):return None
    row=c.execute("SELECT id,name,redirect_uri,requested_scope FROM studio_apps WHERE id=? AND user_id=?",(appid,uid)).fetchone()
    if not row:return None
    return {"schema":"luch.studio.sdk-config.v1","app_id":row["id"],"name":row["name"],
            "redirect_uri":row["redirect_uri"],"requested_scope":row["requested_scope"],
            "oauth_registered":False,"sdk_ref":SDK_REF,"sdk_sha256":SDK_SHA256}
def config(data):
    name,uri,desc=(data.get(k) for k in ("name","redirect_uri","description"))
    if not isinstance(name,str) or not 1<=len(name.strip())<=100 or any(ord(x)<32 for x in name):
        raise ValueError("invalid_name")
    if not isinstance(desc,str) or len(desc)>500 or any(ord(x)<32 for x in desc):
        raise ValueError("invalid_description")
    if not isinstance(uri,str) or not 1<=len(uri)<=512 or any(ord(x)<33 or ord(x)>126 for x in uri) or chr(92) in uri:
        raise ValueError("invalid_redirect")
    try:
        u=urlsplit(uri)
        if u.scheme!="https" or not u.hostname or u.username is not None or u.password is not None or "#" in uri or u.port not in (443,None) or not u.path.startswith("/"):
            raise ValueError()
        if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?",u.hostname) or "." not in u.hostname:
            raise ValueError()
    except ValueError:
        raise ValueError("invalid_redirect") from None
    if data.get("requested_scope")!=SCOPE:
        raise ValueError("unsupported_requested_scope")
    return name.strip(),uri,SCOPE,desc.strip()
def post(c,uid,path,data):
    if path not in ROUTES:
        return 404,{"ok":False,"error":"not_found"}
    fields={"name","redirect_uri","description","requested_scope"}
    if set(data)!=(fields|({"id"} if path.endswith("/configure") else {"intent_key"})):
        return 400,{"ok":False,"error":"invalid_fields"}
    try:
        values=config(data)
    except ValueError as exc:
        return 400,{"ok":False,"error":str(exc)}
    now=int(time.time())
    if path.endswith("/register"):
        key=data["intent_key"]
        if not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{32}",key):
            return 400,{"ok":False,"error":"invalid_intent_key"}
        digest=hashlib.sha256(json.dumps(values,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        with c:
            c.execute("BEGIN IMMEDIATE")
            prior=c.execute("SELECT app_id,request_digest FROM studio_registration_intents WHERE user_id=? AND intent_key=?",(uid,key)).fetchone()
            if prior:
                if prior["request_digest"]!=digest:
                    return 409,{"ok":False,"error":"intent_conflict"}
                return 200,{"ok":True,"id":prior["app_id"],"replayed":True}
            appid=secrets.token_hex(16)
            c.execute("INSERT INTO studio_apps VALUES(?,?,?,?,?,?,?,?)",(appid,uid,*values,now,now))
            c.execute("INSERT INTO studio_registration_intents VALUES(?,?,?,?)",(uid,key,appid,digest))
        status=201
    else:
        appid=data["id"]
        if not isinstance(appid,str) or not re.fullmatch(r"[a-f0-9]{32}",appid):
            return 404,{"ok":False,"error":"not_found"}
        with c:changed=c.execute("UPDATE studio_apps SET name=?,redirect_uri=?,requested_scope=?,description=?,updated=? WHERE id=? AND user_id=?",(*values,now,appid,uid)).rowcount
        if changed!=1:return 404,{"ok":False,"error":"not_found"}
        status=200
    return status,{"ok":True,"id":appid}
