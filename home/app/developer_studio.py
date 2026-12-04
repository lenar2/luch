"""Private developer metadata. Requested scopes are not OAuth grants."""
import re,secrets,time,hashlib,json
import studio_sandbox
import studio_oauth
import studio_install
from urllib.parse import urlsplit,parse_qsl
SCOPE="files_read"
ROUTES=("/api/studio/register","/api/studio/configure","/api/studio/sandbox/start","/api/studio/oauth/register","/api/studio/publish","/api/studio/unpublish",*studio_install.ROUTES)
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
    c.execute("""CREATE TABLE IF NOT EXISTS studio_sandbox_receipts (
      app_id TEXT PRIMARY KEY REFERENCES studio_apps(id) ON DELETE CASCADE,
      configuration_digest TEXT NOT NULL, report_digest TEXT NOT NULL,
      check_count INTEGER NOT NULL, recorded_at INTEGER NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS studio_listings (
      app_id TEXT PRIMARY KEY REFERENCES studio_apps(id) ON DELETE CASCADE,
      revision TEXT NOT NULL, client_id TEXT NOT NULL,
      website TEXT NOT NULL, published INTEGER NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS studio_listings_order ON studio_listings(published DESC,app_id)")
    studio_sandbox.initialize(c)
    studio_oauth.initialize(c)
    studio_install.initialize(c)
def configuration_digest(manifest):
    return hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def draft_revision(row):
    # The editor includes the description, which does not affect the SDK or sandbox.
    return configuration_digest({field: row[field] for field in ("name", "redirect_uri", "requested_scope", "description")})


def record_isolated_sandbox_receipt(c,uid,manifest,report):
    """Trusted local isolated test runner only; no HTTP writer.
    Historical test evidence, never a live OAuth registration, grant or connection.
    """
    with c:
        c.execute("BEGIN IMMEDIATE")
        _record_isolated_sandbox_receipt(c,uid,manifest,report)
def _record_isolated_sandbox_receipt(c,uid,manifest,report):
    required={
      "studio_exported_checker_read_owner_a","studio_exported_checker_read_owner_b",
      "explicit_owner_consent_owner-one","explicit_owner_consent_owner-two",
      "owner_a_cannot_use_owner_b_resource","owner_b_cannot_use_owner_a_resource",
      "owner_a_revocation_ack","old_oauth_token_a_action_denied",
      "studio_checker_denies_revoked_token","independent_owner_b_remains_authorized"}
    current=sdk_config(c,uid,manifest["app_id"])
    checks=report.get("checks")
    if (current!=manifest or report.get("app_id")!=manifest["app_id"]
        or report.get("client_id")!="studio-"+manifest["app_id"]
        or report.get("redirect_uri")!=manifest["redirect_uri"]
        or report.get("independent") is not False
        or not isinstance(checks,dict) or not required.issubset(checks)
        or len(checks)<39 or not all(v is True for v in checks.values())
        or report.get("passed")!=len(checks) or report.get("total")!=len(checks)
        or report.get("failures")!=[]):
        raise ValueError("unverified_or_stale_sandbox_report")
    evidence=hashlib.sha256(json.dumps(report,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    c.execute("""INSERT INTO studio_sandbox_receipts VALUES(?,?,?,?,?)
      ON CONFLICT(app_id) DO UPDATE SET configuration_digest=excluded.configuration_digest,
      report_digest=excluded.report_digest,check_count=excluded.check_count,recorded_at=excluded.recorded_at""",
      (manifest["app_id"],configuration_digest(manifest),evidence,len(checks),int(time.time())))
def sandbox_receipt(c,uid,appid):
    row=c.execute("""SELECT r.* FROM studio_sandbox_receipts r JOIN studio_apps a
      ON a.id=r.app_id WHERE a.id=? AND a.user_id=?""",(appid,uid)).fetchone()
    if not row:return None
    return {"mode":"isolated_synthetic_resources","status":"passed",
            "configuration_current":row["configuration_digest"]==configuration_digest(sdk_config(c,uid,appid)),
            "report_digest":row["report_digest"],"check_count":row["check_count"],
            "recorded_at":row["recorded_at"],"independent":False}
def view(c,uid):
    # Consent binds the displayed configuration, its digest, and its status to one snapshot.
    c.execute("SAVEPOINT studio_preview")
    try:
        rows = c.execute("""SELECT a.id,a.name,a.redirect_uri,a.requested_scope,a.description,
          a.created,a.updated,i.intent_key FROM studio_apps a
          LEFT JOIN studio_registration_intents i ON i.app_id=a.id AND i.user_id=a.user_id
          WHERE a.user_id=? ORDER BY a.created,a.id""", (uid,)).fetchall()
        apps = [{
            **dict(row), "visibility": "private",
            "execution_status": "not_connected",
            "draft_revision": draft_revision(row),
            "configuration_digest": configuration_digest(sdk_config(c, uid, row["id"])),
            "sandbox_receipt": sandbox_receipt(c, uid, row["id"]),
            "sandbox_job": studio_sandbox.view(c, uid, row["id"]),
        } for row in rows]
        for app in apps:
            registration=studio_oauth.view(c,uid,app["id"])
            app["listing"]=listing(c,uid,app["id"])
            app["oauth_registration"]=registration
            app["oauth_status"]=("not_registered" if registration is None else
                registration["status"] if registration["configuration_current"] else "stale")
    finally:
        c.execute("RELEASE SAVEPOINT studio_preview")
    return {"ok": True, "apps": apps, "supported_requested_scopes": [SCOPE],
            "runtime_connected": False, "isolated_sandbox_available": studio_sandbox.enabled(),
            "private_pilot_available": studio_install.enabled(),
            "account_key": hashlib.sha256(uid.encode()).hexdigest()}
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
        # These fields belong to the OAuth authorization response, not the
        # registered callback query. Duplicate fields make the response ambiguous.
        if any(k in {"code","state","error","error_description","iss"} for k,v in parse_qsl(u.query,keep_blank_values=True)):
            raise ValueError()
        if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?",u.hostname) or "." not in u.hostname:
            raise ValueError()
    except ValueError:
        raise ValueError("invalid_redirect") from None
    if data.get("requested_scope")!=SCOPE:
        raise ValueError("unsupported_requested_scope")
    return name.strip(),uri,SCOPE,desc.strip()
def post(c,uid,path,data):
    if path in ("/api/studio/publish","/api/studio/unpublish"):return publication(c,uid,path,data)
    if path in studio_install.ROUTES:
        if not studio_install.enabled():return 404,{"ok":False,"error":"not_found"}
        return studio_install.post(c,uid,path,data,draft_revision=draft_revision,oauth_view=studio_oauth.view,
                                   oauth_export=studio_oauth.export,sdk_config=sdk_config)
    if path=="/api/studio/oauth/register":return studio_oauth.register(c,uid,data,draft_revision)
    if path=="/api/studio/sandbox/start":return studio_sandbox.start(c,uid,data)
    if path not in ROUTES:
        return 404,{"ok":False,"error":"not_found"}
    editing = path.endswith("/configure")
    fields = {"name", "redirect_uri", "description", "requested_scope", "id" if editing else "intent_key"}
    expected = None
    if editing and "draft_revision" in data:
        fields.add("draft_revision")
        expected = data["draft_revision"]
        if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
            return 400, {"ok": False, "error": "invalid_draft_revision"}
    if set(data) != fields:
        return 400,{"ok":False,"error":"invalid_fields"}
    try:
        values=config(data)
    except ValueError as exc:
        return 400,{"ok":False,"error":str(exc)}
    now=int(time.time())
    if not editing:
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
        with c:
            if expected is not None:
                c.execute("BEGIN IMMEDIATE")
                current = c.execute("""SELECT name,redirect_uri,requested_scope,description FROM studio_apps
                    WHERE id=? AND user_id=?""", (appid, uid)).fetchone()
                if current is None:
                    return 404, {"ok": False, "error": "not_found"}
                if expected != draft_revision(current):
                    return 409, {"ok": False, "error": "draft_changed"}
            changed = c.execute("""UPDATE studio_apps SET name=?,redirect_uri=?,requested_scope=?,description=?,updated=?
                WHERE id=? AND user_id=?""", (*values, now, appid, uid)).rowcount
            if changed:
                current=c.execute("SELECT * FROM studio_apps WHERE id=? AND user_id=?",(appid,uid)).fetchone()
                c.execute("DELETE FROM studio_listings WHERE app_id=? AND revision<>?",(appid,draft_revision(current)))
        if changed!=1:return 404,{"ok":False,"error":"not_found"}
        status=200
    return status,{"ok":True,"id":appid}


def listing(c,uid,appid):
    row=c.execute("""SELECT l.*,a.name,a.redirect_uri,a.requested_scope,a.description
       FROM studio_listings l JOIN studio_apps a ON a.id=l.app_id
       WHERE a.user_id=? AND a.id=?""",(uid,appid)).fetchone()
    if not row:return None
    registration=studio_oauth.view(c,uid,appid)
    if (endpoint_key(row["website"])==endpoint_key(row["redirect_uri"])
        or row["revision"]!=draft_revision(row) or not registration
        or registration["status"]!="registered" or not registration["configuration_current"]
        or registration["client_id"]!=row["client_id"]):return None
    return {"website":row["website"],"published":row["published"]}


def endpoint_key(url):
    """Compare browser-equivalent HTTPS endpoints without rewriting OAuth bytes."""
    u=urlsplit(url)
    parts=(u.path or "/").split("/")
    normalized=[]
    for i,part in enumerate(parts):
        dot=re.sub(r"%2e",".",part,flags=re.I)
        if dot in (".",".."):
            if dot==".." and len(normalized)>1:normalized.pop()
            if i==len(parts)-1:normalized.append("")
        else:normalized.append(part)
    return (u.scheme.lower(),u.hostname,u.port or 443,"/".join(normalized))


def publication(c,uid,path,data):
    publish=path.endswith("/publish")
    fields={"id","draft_revision","website","public_consent"} if publish else {"id"}
    if set(data)!=fields or not isinstance(data["id"],str) or not re.fullmatch(r"[a-f0-9]{32}",data["id"]):
        return 400,{"ok":False,"error":"invalid_fields"}
    appid=data["id"]
    with c:
        c.execute("BEGIN IMMEDIATE")
        app=c.execute("SELECT * FROM studio_apps WHERE id=? AND user_id=?",(appid,uid)).fetchone()
        if not app:return 404,{"ok":False,"error":"not_found"}
        if not publish:
            c.execute("DELETE FROM studio_listings WHERE app_id=?",(appid,))
            return 200,{"ok":True,"listing":None}
        if data["public_consent"] is not True:
            return 400,{"ok":False,"error":"public_consent_required"}
        if data["draft_revision"]!=draft_revision(app):
            return 409,{"ok":False,"error":"draft_changed"}
        reg=studio_oauth.view(c,uid,appid)
        if not reg or reg["status"]!="registered" or not reg["configuration_current"]:
            return 409,{"ok":False,"error":"current_oauth_registration_required"}
        website=data["website"]
        # Public landing link, never an OAuth callback or a URL carrying credentials.
        try:
            if not isinstance(website,str) or not 1<=len(website)<=512 or any(ord(x)<33 or ord(x)>126 for x in website) or chr(92) in website:
                raise ValueError()
            u=urlsplit(website)
            if (u.scheme!="https" or not u.hostname or u.username is not None or u.password is not None
                or u.port not in (443,None) or "?" in website or "#" in website
                or not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?",u.hostname)
                or "." not in u.hostname or endpoint_key(website)==endpoint_key(app["redirect_uri"])):raise ValueError()
        except ValueError:
            return 400,{"ok":False,"error":"invalid_public_website"}
        prior=listing(c,uid,appid)
        if not prior or prior["website"]!=website:
            c.execute("""INSERT INTO studio_listings VALUES(?,?,?,?,?)
              ON CONFLICT(app_id) DO UPDATE SET revision=excluded.revision,client_id=excluded.client_id,
              website=excluded.website,published=excluded.published""",
              (appid,draft_revision(app),reg["client_id"],website,int(time.time())))
        return 200,{"ok":True,"listing":listing(c,uid,appid)}


def catalog(c,page=1):
    # Explicitly published, current metadata only. No identity, callback, client ID or grant.
    c.execute("SAVEPOINT studio_catalog")
    try:
        rows=c.execute("""SELECT l.*,a.id,a.name,a.redirect_uri,a.requested_scope,a.description,
          o.client_name,o.redirect_uri AS registered_redirect
          FROM studio_listings l JOIN studio_apps a ON a.id=l.app_id
          JOIN studio_oauth_clients o ON o.app_id=a.id AND o.client_id=l.client_id
          WHERE o.status='registered' ORDER BY l.published DESC,l.app_id""")
        entries=[]
        skip=(page-1)*50
        for row in rows:
            if (endpoint_key(row["website"])==endpoint_key(row["redirect_uri"])
                or row["revision"]!=draft_revision(row) or row["registered_redirect"]!=row["redirect_uri"]
                or row["client_name"]!=studio_oauth._name(row)):continue
            if skip:
                skip-=1
                continue
            entries.append({"name":row["name"],"description":row["description"],
                            "website":row["website"],"published":row["published"]})
            if len(entries)==51:break
        return {"ok":True,"apps":entries[:50],"page":page,"has_more":len(entries)>50}
    finally:c.execute("RELEASE SAVEPOINT studio_catalog")


def catalog_html(data,lang):
    from html import escape
    ru=lang=="ru"
    title="Каталог приложений" if ru else "App catalog"
    notice=("Карточки опубликованы разработчиками. LUCH не подтверждает работу интеграции или безопасность стороннего сайта. Доступ к ресурсам выдаётся отдельно." if ru else "Developer-published listings. LUCH has not verified the integration or external website. Resource access requires separate authorization.")
    action="Открыть сайт приложения" if ru else "Open app website"
    entries="".join('<section><h2>'+escape(a["name"])+'</h2><p>'+escape(a["description"])+'</p><p><a rel="noopener noreferrer" href="'+escape(a["website"],quote=True)+'">'+action+'</a></p><p class="note">'+escape(urlsplit(a["website"]).hostname or "")+'</p></section>' for a in data["apps"])
    if not entries:entries="<p>"+("Пока нет опубликованных приложений." if ru else "No published apps yet.")+"</p>"
    links=""
    for enabled,page,label in ((data["page"]>1,data["page"]-1,"Назад" if ru else "Previous"),(data["has_more"],data["page"]+1,"Далее" if ru else "Next")):
        if enabled:links+=f'<a href="/home/catalog?lang={lang}&amp;page={page}">{label}</a> '
    return f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} · LUCH</title><link rel="stylesheet" href="/home/studio.css"></head><body><header><a class="brand" href="/home/">LUCH<span>.</span></a><a href="/home/studio?lang={lang}">Developer Studio</a><a href="/home/catalog?lang={"en" if ru else "ru"}">{"EN" if ru else "РУ"}</a></header><main><h1>{title}</h1><p class="note">{notice}</p>{entries}<nav>{links}</nav></main></body></html>'
