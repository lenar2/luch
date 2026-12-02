"""Private developer metadata. Requested scopes are not OAuth grants."""
import re,secrets,time
from urllib.parse import urlsplit
SCOPE="files_read"
ROUTES=("/api/studio/register","/api/studio/configure")
def initialize(c):
    c.execute("""CREATE TABLE IF NOT EXISTS studio_apps (
      id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      name TEXT NOT NULL, redirect_uri TEXT NOT NULL, requested_scope TEXT NOT NULL,
      description TEXT NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS studio_owner ON studio_apps(user_id,created)")
def view(c,uid):
    rows=c.execute("SELECT id,name,redirect_uri,requested_scope,description,created,updated FROM studio_apps WHERE user_id=? ORDER BY created,id",(uid,)).fetchall()
    return {"ok":True,"apps":[{**dict(r),"visibility":"private","oauth_status":"not_registered","execution_status":"not_connected"} for r in rows],
            "supported_requested_scopes":[SCOPE],"runtime_connected":False}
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
    if set(data)!=(fields|({"id"} if path.endswith("/configure") else set())):
        return 400,{"ok":False,"error":"invalid_fields"}
    try:
        values=config(data)
    except ValueError as exc:
        return 400,{"ok":False,"error":str(exc)}
    now=int(time.time())
    if path.endswith("/register"):
        appid=secrets.token_hex(16)
        with c:c.execute("INSERT INTO studio_apps VALUES(?,?,?,?,?,?,?,?)",(appid,uid,*values,now,now))
        status=201
    else:
        appid=data["id"]
        if not isinstance(appid,str) or not re.fullmatch(r"[a-f0-9]{32}",appid):
            return 404,{"ok":False,"error":"not_found"}
        with c:changed=c.execute("UPDATE studio_apps SET name=?,redirect_uri=?,requested_scope=?,description=?,updated=? WHERE id=? AND user_id=?",(*values,now,appid,uid)).rowcount
        if changed!=1:return 404,{"ok":False,"error":"not_found"}
        status=200
    return status,{"ok":True,"id":appid}
