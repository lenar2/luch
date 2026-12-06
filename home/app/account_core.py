"""Home-side adapter for existing LUCH Auth and public Core (R93).
Session credentials remain in memory; SQLite stores only grants/results.
"""
import base64, hashlib, importlib.util, json, os, pathlib, re, secrets, threading, time
import urllib.parse, urllib.request
_spec=importlib.util.spec_from_file_location("home_core_mcp",pathlib.Path(__file__).with_name("core_mcp.py"))
mcp=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mcp)
_file_spec = importlib.util.spec_from_file_location("home_native_file_result", pathlib.Path(__file__).with_name("native_file_result.py"))
native_file = importlib.util.module_from_spec(_file_spec)
_file_spec.loader.exec_module(native_file)
ISSUER="https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1"
REDIRECT="https://luch.lenarsalimov.ru/home/api/core/callback"
CLIENT_ID=os.environ.get("LUCH_HOME_OAUTH_CLIENT_ID","")
TELEGRAM_CLIENT="7651f929-e797-447b-afbd-771059dc1849"
TTL=600
lock=threading.RLock()
pending={}
sessions={}

def configured():
    separate_clients={TELEGRAM_CLIENT.lower(),os.getenv("LUCH_HOME_SETTINGS_CLIENT_ID","").lower()}
    return bool(CLIENT_ID.lower() not in separate_clients and re.fullmatch(r"[a-fA-F0-9-]{36}",CLIENT_ID))

def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS home_core_links(
        user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        subject TEXT UNIQUE, generation INTEGER NOT NULL, active INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS home_core_jobs(
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        id TEXT NOT NULL, generation INTEGER NOT NULL, state TEXT NOT NULL,
        created INTEGER NOT NULL, result TEXT, PRIMARY KEY(user_id,id));
    CREATE TABLE IF NOT EXISTS home_core_chat(
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        id TEXT NOT NULL, subject TEXT NOT NULL, device TEXT NOT NULL, provider TEXT NOT NULL,
        thread TEXT NOT NULL, message TEXT NOT NULL, state TEXT NOT NULL, created INTEGER NOT NULL,
        job_id TEXT, reply TEXT, receipt TEXT, PRIMARY KEY(user_id,id));
    """)
    c.execute("UPDATE home_core_jobs SET state='unknown' WHERE state='pending'")
    c.execute("UPDATE home_core_chat SET state='unknown' WHERE state='admitting'")

def _alive(c,uid,sid):
    return bool(c.execute("SELECT 1 FROM sessions WHERE digest=? AND user_id=? AND expires>=?",(sid,uid,int(time.time()))).fetchone())

def _sweep():
    now=time.time()
    for key,v in list(pending.items()):
        if v["expires"]<=now:pending.pop(key,None)
    for key,v in list(sessions.items()):
        if v["expires"]<=now:sessions.pop(key,None)

def _forget(uid,sid=None):
    for k,v in list(pending.items()):
        if v["uid"]==uid and (sid is None or v["sid"]==sid):pending.pop(k,None)
    for k in list(sessions):
        if k[0]==uid and (sid is None or k[1]==sid):sessions.pop(k,None)

def logout(uid,sid):
    with lock:_forget(uid,sid)

def remove_account(uid):
    with lock:_forget(uid)

def prune(c,now,cutoff):
    with lock:
        _sweep()
        for uid,sid in list(sessions):
            if not _alive(c,uid,sid):sessions.pop((uid,sid),None)
    c.execute("DELETE FROM home_core_jobs WHERE created<? AND state!='pending'",(cutoff,))
    c.execute("DELETE FROM home_core_chat WHERE created<? AND state NOT IN ('pending','admitting')",(cutoff,))

def _digest(s):return hashlib.sha256(s.encode()).hexdigest()
def _b64(b):return base64.urlsafe_b64encode(b).decode().rstrip("=")

def _json_request(url,form=None,token=None):
    headers={"Accept":"application/json"}
    if token:headers["Authorization"]="Bearer "+token
    body=None
    if form is not None:
        body=urllib.parse.urlencode(form).encode()
        headers["Content-Type"]="application/x-www-form-urlencoded"
    try:
        with mcp.OPENER.open(urllib.request.Request(url,body,headers),timeout=15) as response:
            raw=response.read(1024*1024+1)
            if len(raw)>1024*1024:raise ValueError("response too large")
            data=json.loads(raw)
            if not isinstance(data,dict):raise ValueError("invalid response")
            return data
    except Exception:raise ValueError("Core authorization unavailable") from None

def _exchange(code,verifier):
    # Issuer UserInfo authenticates the bearer; Core independently verifies it.
    d=_json_request(ISSUER+"/oauth/token",{"grant_type":"authorization_code","code":code,
        "client_id":CLIENT_ID,"redirect_uri":REDIRECT,"code_verifier":verifier})
    token=d.get("access_token")
    if not isinstance(token,str) or not token or any(ord(x)<33 for x in token):
        raise ValueError("Invalid token")
    info=_json_request(ISSUER+"/oauth/userinfo",token=token)
    sub=info.get("sub")
    if not isinstance(sub,str) or not sub or len(sub)>128:raise ValueError("Missing subject")
    try:
        part=token.split(".")[1]
        claims=json.loads(base64.urlsafe_b64decode(part+"="*((-len(part))%4)))
        aud=claims.get("aud");now=time.time()
        expires=min(float(d["expires_in"])+now,float(claims["exp"]))
        if (claims.get("iss")!=ISSUER or claims.get("client_id")!=CLIENT_ID or claims.get("sub")!=sub
            or not (aud==mcp.ENDPOINTS["public"] or aud==[mcp.ENDPOINTS["public"]]) or expires<=now):
            raise ValueError("Token identity mismatch")
    except Exception:raise ValueError("Token identity mismatch") from None
    return sub,token,expires

def _discover(token):
    client=mcp.MCP(mcp.ENDPOINTS["public"],token)
    client.init()
    rows=client.tool_descriptors()
    class Snapshot:
        url=client.url
        def tool_descriptors(self):return rows
    enabled=set(mcp.public_account_tools(Snapshot()))
    catalog={"observed_at":int(time.time()),"tools":[{"name":r["name"],"available":r["name"] in enabled} for r in rows]}
    return client,catalog,[r for r in rows if r["name"] in enabled]

def subject_compatible(c,uid,sub):
    """Both independently authorized Core scopes use one workspace identity.
    Caller holds the SQLite write transaction when confirming either link.
    Do not copy tokens or infer an issuer subject from a Home username.
    """
    if not isinstance(sub,str) or not sub:return False
    task=c.execute("SELECT subject FROM home_core_links WHERE user_id=? AND active=1",(uid,)).fetchone()
    if task and task["subject"]!=sub:return False
    now=int(time.time())
    other=c.execute("""SELECT 1 FROM core_settings_link l JOIN sessions s ON s.digest=l.sid
        WHERE s.user_id=? AND s.expires>=? AND l.expires>? AND l.stage='LINKED' AND l.sub!=?""",
        (uid,now,now,sub)).fetchone()
    return other is None

def integration_return_language(uid, sid, state):
    if not isinstance(state, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", state):
        return None
    with lock:
        flow = pending.get(_digest(state))
        if flow and (flow["uid"], flow["sid"]) == (uid, sid) and flow["expires"] > time.time():
            return flow.get("integration_lang")

def start(c,uid,sid,data):
    if data not in ({}, {"return_to":"integrations","lang":"ru"}, {"return_to":"integrations","lang":"en"}):
        return 400,{"error":"Unexpected fields."}
    if not configured():return 503,{"error":"Home Core OAuth client not configured."}
    with lock:
        _sweep()
        if not _alive(c,uid,sid):return 401,{"error":"Sign in again."}
        state=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(48)
        for k,v in list(pending.items()):
            if v["uid"]==uid:pending.pop(k,None)
        pending[_digest(state)]={"uid":uid,"sid":sid,"verifier":verifier,"expires":time.time()+TTL}
        if data:
            pending[_digest(state)]["integration_lang"] = data["lang"]
    url=ISSUER+"/oauth/authorize?"+urllib.parse.urlencode({
        "client_id":CLIENT_ID,"redirect_uri":REDIRECT,"response_type":"code",
        "scope":"openid email profile","state":state,
        "code_challenge":_b64(hashlib.sha256(verifier.encode()).digest()),
        "code_challenge_method":"S256"})
    return 200,{"ok":True,"authorization_url":url}

def complete(connect,uid,sid,state,code):
    if not configured() or not re.fullmatch(r"[A-Za-z0-9_-]{43}",state or "") or not code or len(code)>2048:
        return False
    key=_digest(state)
    with lock:
        _sweep()
        p=pending.get(key)
        if not p or (p["uid"],p["sid"])!=(uid,sid) or p.get("exchanging"):return False
        p["exchanging"]=True
    try:
        sub,token,expires=_exchange(code,p["verifier"])
        _,catalog,_=_discover(token)
        with lock,connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if pending.get(key) is not p or p["expires"]<=time.time() or not _alive(c,uid,sid):return False
            if not subject_compatible(c,uid,sub):return False
            old=c.execute("SELECT subject,generation FROM home_core_links WHERE user_id=?",(uid,)).fetchone()
            if old and old["subject"] and old["subject"]!=sub:return False
            if c.execute("SELECT 1 FROM home_core_links WHERE subject=? AND user_id!=?",(sub,uid)).fetchone():return False
            gen=old["generation"]+1 if old else 1
            c.execute("INSERT INTO home_core_links VALUES(?,?,?,1) ON CONFLICT(user_id) DO UPDATE SET subject=excluded.subject,generation=excluded.generation,active=1",(uid,sub,gen))
            c.execute("UPDATE home_core_jobs SET state='unknown',result=NULL WHERE user_id=? AND state='pending'",(uid,))
            c.commit()
            _forget(uid)
            sessions[(uid,sid)]={"subject":sub,"generation":gen,"token":token,"expires":expires,"catalog":catalog}
            return True
    except Exception:return False
    finally:
        with lock:pending.pop(key,None)

def _binding(c,uid,sid):
    _sweep()
    b=sessions.get((uid,sid))
    row=c.execute("SELECT subject,generation,active FROM home_core_links WHERE user_id=?",(uid,)).fetchone()
    if not row or not row["active"] or not b or row["subject"]!=b["subject"] or row["generation"]!=b["generation"] or not _alive(c,uid,sid):return row,None
    return row,b

def view(c,uid,sid):
    with lock:
        row,b=_binding(c,uid,sid)
        # Revoked rows fence retries from earlier bindings. A new subject must not see them.
        rows=c.execute("""SELECT id,state,created,result FROM home_core_jobs
            WHERE user_id=? AND state!='revoked' ORDER BY created DESC,rowid DESC LIMIT 20""",(uid,)).fetchall() if b else []
        jobs=[{"id":r["id"],"state":r["state"],"created":r["created"],"result":json.loads(r["result"]) if r["result"] else None} for r in rows]
        return {"configured":configured(),"linked":bool(row and row["active"]),"session_ready":bool(b),
                "catalog":b["catalog"] if b else None,"jobs":list(reversed(jobs))}


def _current_binding(connect, uid, sid):
    with lock, connect() as c:
        return _binding(c, uid, sid)[1]


JOB_SUMMARY_VIEW = "summary-v1"
JOB_SOURCES = ("companion", "transport_router", "direct_agent_relay")
JOB_OWNER_FIELDS = ("ownerKey", "userId", "executionSubject")
JOB_STATUS_ERRORS = (
    "", "CANCELLED_BY_USER", "DEVICE_REVOKED", "TIMEOUT_BEFORE_CLAIM",
    "RESOURCE_GRANT_REVOKED_BEFORE_CLAIM",
)


def _advertises_job_summary(descriptors, tool_name):
    for descriptor in descriptors:
        if descriptor["name"] != tool_name:
            continue
        schema = descriptor.get("inputSchema")
        properties = schema.get("properties") if isinstance(schema, dict) else None
        view = properties.get("view") if isinstance(properties, dict) else None
        if not isinstance(view, dict) or view.get("type", "string") != "string":
            return False
        if view.get("const", JOB_SUMMARY_VIEW) != JOB_SUMMARY_VIEW:
            return False
        if "enum" in view:
            values = view["enum"]
            return isinstance(values, list) and JOB_SUMMARY_VIEW in values
        return "const" in view
    return False


def _job_summary_payload(reply, subject):
    if (reply.get("ok") is not True or not isinstance(reply.get("jobs"), list)
            or type(reply.get("partial")) is not bool or not isinstance(reply.get("sources"), dict)
            or any(reply.get(key, subject) != subject for key in JOB_OWNER_FIELDS)):
        return None

    sources = {}
    partial = reply["partial"]
    for name in JOB_SOURCES:
        source = reply["sources"].get(name)
        if not isinstance(source, dict) or type(source.get("available")) is not bool:
            partial = True
            continue
        sources[name] = {"available": source["available"], "partial": source.get("partial") is True}
        partial = partial or not source["available"] or sources[name]["partial"]
    if "companion" not in sources:
        return None

    jobs = []
    for row in reply["jobs"] if sources["companion"]["available"] else ():
        if not isinstance(row, dict) or row.get("listingSource") != "companion":
            continue
        job_id, tool, device_id, state = (row.get(key) for key in ("id", "tool", "deviceId", "state"))
        if not isinstance(job_id, str) or not native_file.NATIVE_JOB_ID.fullmatch(job_id):
            continue
        if (state not in ("PENDING", "CLAIMED", "DONE")
                or not isinstance(tool, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", tool)
                or not isinstance(device_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,512}", device_id)
                or any(row.get(key, subject) != subject for key in JOB_OWNER_FIELDS)):
            partial = True
            continue
        status = {"id": job_id, "tool": tool, "deviceId": device_id, "state": state, "listingSource": "companion"}
        for field in ("createdAt", "claimedAt", "leaseUntil", "attempts", "completedAt"):
            value = row.get(field)
            if type(value) is int and 0 <= value <= 2**53 - 1:
                status[field] = value
        for field in ("outcomeUnknown", "retryAllowed"):
            if type(row.get(field)) is bool:
                status[field] = row[field]
        if isinstance(row.get("error"), str):
            status["error"] = row["error"] if row["error"] in JOB_STATUS_ERRORS else "JOB_FAILED"
        jobs.append(status)
    return {"ok": True, "jobs": jobs, "partial": partial, "sources": sources}


def read_native_jobs(connect, uid, sid):
    binding = _current_binding(connect, uid, sid)
    if binding is None:
        return 403, None
    payload = None
    try:
        client, _, descriptors = _discover(binding["token"])
        if _current_binding(connect, uid, sid) is not binding:
            return 403, None
        if _advertises_job_summary(descriptors, "job_list"):
            reply = client.call("job_list", {"view": JOB_SUMMARY_VIEW})
            if isinstance(reply, dict):
                payload = _job_summary_payload(reply, binding["subject"])
                if payload is not None:
                    payload["canCancel"] = _advertises_job_summary(descriptors, "job_cancel")
    except mcp.LinkError:
        pass
    if _current_binding(connect, uid, sid) is not binding:
        return 403, None
    return (503, None) if payload is None else (200, payload)


def _cancel_result(reply, job_id, subject):
    if not isinstance(reply, dict):
        return None
    missing = (404, {"ok": False, "error": "JOB_NOT_FOUND"})
    if (reply.get("ok") is False and reply.get("error") == "job_not_found"
            or any(reply.get(key, subject) != subject for key in JOB_OWNER_FIELDS)):
        return missing
    job = reply.get("job")
    if not isinstance(job, dict) or job.get("id") != job_id:
        return None
    if any(job.get(key, subject) != subject for key in JOB_OWNER_FIELDS):
        return missing

    state = job.get("state")
    status = {"id": job_id, "state": state}
    if reply.get("ok") is False and reply.get("error") == "job_already_claimed" and state == "CLAIMED":
        for field in ("outcomeUnknown", "retryAllowed"):
            if type(job.get(field)) is bool:
                status[field] = job[field]
        return 409, {"ok": False, "error": "JOB_ALREADY_CLAIMED", "job": status}
    if reply.get("ok") is not True or state != "DONE":
        return None
    cancelled, already_done = reply.get("cancelled", False), reply.get("alreadyDone", False)
    if type(cancelled) is not bool or type(already_done) is not bool or cancelled == already_done:
        return None
    if isinstance(job.get("error"), str):
        status["error"] = job["error"] if job["error"] in JOB_STATUS_ERRORS else "JOB_FAILED"
    flag = "cancelled" if cancelled else "alreadyDone"
    return 200, {"ok": True, flag: True, "job": status}


def cancel_native_job(connect, uid, sid, data):
    job_id = data.get("jobId")
    if set(data) != {"jobId"} or not isinstance(job_id, str) or not native_file.NATIVE_JOB_ID.fullmatch(job_id):
        return 400, {"ok": False, "error": "INVALID_JOB_ID"}
    binding_required = (403, {"ok": False, "error": "CORE_BINDING_REQUIRED"})
    binding = _current_binding(connect, uid, sid)
    if binding is None:
        return binding_required

    result = (503, {"ok": False, "error": "CANCEL_UNAVAILABLE"})
    try:
        client, _, descriptors = _discover(binding["token"])
        if _current_binding(connect, uid, sid) is not binding:
            return binding_required
        if _advertises_job_summary(descriptors, "job_cancel"):
            result = (503, {"ok": False, "error": "CANCEL_UNCONFIRMED"})
            reply = client.call("job_cancel", {"jobId": job_id, "view": JOB_SUMMARY_VIEW})
            projected = _cancel_result(reply, job_id, binding["subject"])
            if projected is not None:
                result = projected
    except mcp.LinkError:
        pass
    if _current_binding(connect, uid, sid) is not binding:
        return binding_required
    return result


def read_artifact(connect, uid, sid, job_id):
    if not native_file.NATIVE_JOB_ID.fullmatch(job_id):
        return 404, None
    binding = _current_binding(connect, uid, sid)
    if binding is None:
        return 403, None
    try:
        client, _, descriptors = _discover(binding["token"])
        if not any(tool["name"] == "job_status" for tool in descriptors):
            return 503, None
        if _current_binding(connect, uid, sid) is not binding:
            return 403, None
        args = native_file.artifact_status_args(job_id, descriptors)
        reply = client.call("job_status", args)
        artifact = native_file.verify_native_file(reply, job_id, binding["subject"], requested_view=args.get("view"))
    except mcp.LinkError:
        return 503, None
    except native_file.NativeFileError:
        return 404, None
    if _current_binding(connect, uid, sid) is not binding:
        return 403, None
    return 200, artifact


def revoke(c,uid):
    with lock:
        _forget(uid)
        c.execute("UPDATE home_core_links SET active=0,subject=NULL,generation=generation+1 WHERE user_id=?",(uid,))
        c.execute("UPDATE home_core_jobs SET state='revoked',result=NULL WHERE user_id=?",(uid,))
        c.execute("UPDATE home_core_chat SET state='revoked',subject='',message='',reply=NULL,receipt=NULL,job_id=NULL WHERE user_id=?",(uid,))
        c.commit()
    return 200,{"ok":True}

def _inventory(data):
    if not isinstance(data,dict) or data.get("ok") is False:raise ValueError("Invalid inventory")
    rows=data.get("devices")
    if not isinstance(rows,list):raise ValueError("Invalid inventory")
    devices=[]
    for row in rows:
        if not isinstance(row,dict):raise ValueError("Invalid device")
        name=row.get("deviceName") or row.get("name")
        if not isinstance(name,str) or not name:raise ValueError("Invalid device name")
        online=row.get("online")
        if type(online) is not bool:raise ValueError("Invalid device status")
        kind=row.get("executorKind") or row.get("kind") or ""
        devices.append({"name":name[:160],"kind":kind[:80] if isinstance(kind,str) else "","online":online})
    return {"tool":"device_list","observed_at":int(time.time()),"devices":devices,"count":len(devices)}

def execute(connect,uid,sid,rid,generation):
    with lock,connect() as c:
        _,b=_binding(c,uid,sid)
        if not b or b["generation"]!=generation:
            c.execute("UPDATE home_core_jobs SET state='unknown' WHERE user_id=? AND id=? AND generation=? AND state='pending'",(uid,rid,generation))
            return
    result=None;final="failed";catalog=None
    try:
        client,catalog,_=_discover(b["token"])
        if any(t["name"]=="device_list" and t["available"] for t in catalog["tools"]):
            with lock,connect() as c:
                _,current=_binding(c,uid,sid)
                if current is not b:raise ValueError("Permission changed")
            final="unknown"
            result=_inventory(client.call("device_list",{}))
            final="done"
    except Exception:pass
    with lock,connect() as c:
        _,current=_binding(c,uid,sid)
        if current is not b:
            c.execute("UPDATE home_core_jobs SET state='unknown',result=NULL WHERE user_id=? AND id=? AND generation=? AND state='pending'",(uid,rid,generation))
            return
        if catalog is not None:b["catalog"]=catalog
        c.execute("UPDATE home_core_jobs SET state=?,result=? WHERE user_id=? AND id=? AND generation=? AND state='pending'",
                  (final,json.dumps(result) if result is not None else None,uid,rid,generation))

def task(c,uid,sid,data,connect,limited):
    if set(data)!={"id","consent"} or data.get("consent") is not True or not isinstance(data.get("id"),str) or not re.fullmatch(r"[a-f0-9]{32}",data["id"]):
        return 400,{"error":"Explicit device inventory consent required."}
    rid=data["id"]
    with lock:
        _,b=_binding(c,uid,sid)
        if not b:return 403,{"error":"Connect your Core account first."}
        old=c.execute("SELECT generation,state FROM home_core_jobs WHERE user_id=? AND id=?",(uid,rid)).fetchone()
        if old:
            if old["generation"]!=b["generation"]:return 409,{"error":"Request belongs to an earlier permission."}
            return 200,{"ok":True,"id":rid,"state":old["state"]}
        if c.execute("SELECT 1 FROM home_core_jobs WHERE user_id=? AND state='pending'",(uid,)).fetchone():return 409,{"error":"Previous request pending."}
        gen=b["generation"]
        c.execute("INSERT INTO home_core_jobs VALUES(?,?,?,'pending',?,NULL)",(uid,rid,gen,int(time.time())))
        c.commit()
        threading.Thread(target=execute,args=(connect,uid,sid,rid,gen),daemon=True).start()
    return 202,{"ok":True,"id":rid,"state":"pending"}


# Account-owned assistant conversations via the existing public Core.
# Home stores admission/receipt references, never a second execution queue.
_CHAT_TOOLS = {"device_list","chat_bridge_status","chat_bridge_threads","chat_bridge_send","chat_bridge_result"}
_CHAT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
_CHAT_UUID = re.compile(r"[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}")
def _chat_ready(b, tool):
    return b and tool in _CHAT_TOOLS and any(x.get("name")==tool and x.get("available") is True for x in b["catalog"]["tools"])

def _chat_call(connect,uid,sid,b,tool,args):
    if not _chat_ready(b,tool):raise ValueError("Core tool unavailable.")
    if _current_binding(connect,uid,sid) is not b:raise ValueError("Core connection changed.")
    client=mcp.MCP(mcp.ENDPOINTS["public"],b["token"])
    client.init()
    return client.call(tool,args)

def _chat_row(r):
    return {k:r[k] for k in ("id","device","provider","thread","message","state","created","job_id","reply","receipt")}

def chat_history(c,uid,sid):
    with lock:
        _,b=_binding(c,uid,sid)
        if not b:return 403,{"error":"Connect your Core account first."}
        rows=c.execute("""SELECT * FROM home_core_chat WHERE user_id=? AND subject=? AND state!='revoked'
            ORDER BY created DESC,rowid DESC LIMIT 20""",(uid,b["subject"])).fetchall()
        return 200,{"ok":True,"jobs":[_chat_row(r) for r in reversed(rows)]}

def chat_options(connect,uid,sid,data):
    if set(data) not in (set(),{"deviceId"}):return 400,{"error":"Invalid request."}
    b=_current_binding(connect,uid,sid)
    if not b:return 403,{"error":"Connect your Core account first."}
    try:
        if not data:
            x=_chat_call(connect,uid,sid,b,"device_list",{})
            if not isinstance(x,dict) or x.get("ok") is False or not isinstance(x.get("devices"),list):raise ValueError("Device inventory unavailable.")
            devices=[]
            for d in x["devices"]:
                did=d.get("deviceId") if isinstance(d,dict) else None
                if isinstance(did,str) and did and d.get("online") is True:
                    devices.append({"id":did,"name":str(d.get("deviceName") or d.get("name") or did)})
            if _current_binding(connect,uid,sid) is not b:return 409,{"error":"Core connection changed."}
            return 200,{"ok":True,"devices":devices}
        did=data["deviceId"]
        if not isinstance(did,str) or not did:return 400,{"error":"Choose a connected device."}
        with lock:b.setdefault("chat_routes",{}).pop(did,None)
        x=_chat_call(connect,uid,sid,b,"chat_bridge_status",{"deviceId":did})
        if not isinstance(x,dict) or x.get("ok") is not True or x.get("deviceId")!=did or x.get("sendAvailable") is not True:
            return 200,{"ok":True,"ready":False,"threads":[]}
        y=_chat_call(connect,uid,sid,b,"chat_bridge_threads",{"deviceId":did})
        if not isinstance(y,dict) or y.get("ok") is not True or y.get("deviceId")!=did or not isinstance(y.get("threads"),list):raise ValueError("Conversation list unavailable.")
        threads=[]
        for t in y["threads"]:
            if isinstance(t,dict) and t.get("ready") is True and t.get("provider") in ("chatgpt","claude") and isinstance(t.get("thread"),str) and _CHAT_NAME.fullmatch(t["thread"]):
                threads.append({"provider":t["provider"],"thread":t["thread"]})
        with lock:
            if _current_binding(connect,uid,sid) is not b:return 409,{"error":"Core connection changed."}
            b.setdefault("chat_routes",{})[did]={(t["provider"],t["thread"]) for t in threads}
        return 200,{"ok":True,"ready":bool(threads),"threads":threads}
    except Exception:return 503,{"error":"Could not read connected AI conversations."}

def chat_send(connect,uid,sid,data):
    if set(data)!={"id","deviceId","provider","thread","message"}:return 400,{"error":"Invalid message request."}
    rid,did,provider,thread,message=(data[k] for k in ("id","deviceId","provider","thread","message"))
    if not all(isinstance(x,str) for x in (rid,did,provider,thread,message)) or not re.fullmatch(r"[a-f0-9]{32}",rid) or not did or provider not in ("chatgpt","claude") or not _CHAT_NAME.fullmatch(thread) or not message.strip():
        return 400,{"error":"Choose a conversation and enter a message."}
    with lock,connect() as c:
        _,b=_binding(c,uid,sid)
        if not b:return 403,{"error":"Connect your Core account first."}
        old=c.execute("SELECT * FROM home_core_chat WHERE user_id=? AND id=?",(uid,rid)).fetchone()
        if old:
            if old["subject"]!=b["subject"] or old["state"]=="revoked" or (old["device"],old["provider"],old["thread"],old["message"])!=(did,provider,thread,message):
                return 409,{"error":"This request belongs to a different message."}
            return 200,{"ok":True,"job":_chat_row(old)}
        if not _chat_ready(b,"chat_bridge_send") or (provider,thread) not in b.get("chat_routes",{}).get(did,set()):
            return 409,{"error":"Load your connected conversations first."}
        c.execute("""INSERT INTO home_core_chat(user_id,id,subject,device,provider,thread,message,state,created)
            VALUES(?,?,?,?,?,?,?,'admitting',?)""",(uid,rid,b["subject"],did,provider,thread,message,int(time.time())))
        c.commit()
    job=None;status="unknown"
    try:
        x=_chat_call(connect,uid,sid,b,"chat_bridge_send",{"deviceId":did,"provider":provider,"thread":thread,"message":message,"idempotencyKey":"home:"+rid})
        if isinstance(x,dict) and x.get("ok") is True and x.get("accepted") is True and x.get("provider")==provider and x.get("thread")==thread and isinstance(x.get("jobId"),str) and _CHAT_UUID.fullmatch(x["jobId"]):
            job=x["jobId"];status="pending"
    except Exception:pass
    with lock,connect() as c:
        _,current=_binding(c,uid,sid)
        if current is not b:
            # Preserve the admitted job identity for the same account, never expose it to another session.
            c.execute("UPDATE home_core_chat SET state=?,job_id=? WHERE user_id=? AND id=? AND subject=? AND state='admitting'",(status,job,uid,rid,b["subject"]))
            return 409,{"error":"Core connection changed. Reconnect to read the saved status."}
        c.execute("UPDATE home_core_chat SET state=?,job_id=? WHERE user_id=? AND id=? AND subject=? AND state='admitting'",(status,job,uid,rid,b["subject"]))
        row=c.execute("SELECT * FROM home_core_chat WHERE user_id=? AND id=? AND subject=?",(uid,rid,b["subject"])).fetchone()
        return 200,{"ok":True,"job":_chat_row(row)}

def chat_result(connect,uid,sid,data):
    if set(data)!={"id"} or not isinstance(data["id"],str) or not re.fullmatch(r"[a-f0-9]{32}",data["id"]):return 400,{"error":"Invalid request."}
    rid=data["id"]
    with lock,connect() as c:
        _,b=_binding(c,uid,sid)
        if not b:return 403,{"error":"Connect your Core account first."}
        row=c.execute("SELECT * FROM home_core_chat WHERE user_id=? AND id=? AND subject=? AND state!='revoked'",(uid,rid,b["subject"])).fetchone()
        if not row:return 404,{"error":"Message not found."}
        if row["state"] not in ("pending","unknown") or not row["job_id"]:return 200,{"ok":True,"job":_chat_row(row)}
        saved=dict(row)
    try:x=_chat_call(connect,uid,sid,b,"chat_bridge_result",{"jobId":saved["job_id"]})
    except Exception:return 503,{"error":"Result unavailable. The message has not been resent."}
    if not isinstance(x,dict) or x.get("jobId")!=saved["job_id"]:return 503,{"error":"Result not confirmed."}
    status="pending";reply=None;receipt=None
    if x.get("done") is True:
        z=x.get("result")
        if (x.get("ok") is True and x.get("executionProven") is True and isinstance(z,dict) and z.get("provider")==saved["provider"] and z.get("thread")==saved["thread"] and z.get("messageSha256")==_digest(saved["message"]) and isinstance(z.get("reply"),str) and z["reply"].strip() and isinstance(x.get("receiptSha256"),str) and re.fullmatch(r"[a-f0-9]{64}",x["receiptSha256"])):
            status="done";reply=z["reply"];receipt=x["receiptSha256"]
        else:status="unknown"
    elif x.get("ok") is not True:return 503,{"error":"Result not confirmed."}
    elif x.get("outcomeUnknown") is True:status="unknown"
    with lock,connect() as c:
        if _binding(c,uid,sid)[1] is not b:return 409,{"error":"Core connection changed."}
        c.execute("UPDATE home_core_chat SET state=?,reply=?,receipt=? WHERE user_id=? AND id=? AND subject=? AND state IN ('pending','unknown') AND job_id=?",(status,reply,receipt,uid,rid,b["subject"],saved["job_id"]))
        row=c.execute("SELECT * FROM home_core_chat WHERE user_id=? AND id=? AND subject=?",(uid,rid,b["subject"])).fetchone()
        return 200,{"ok":True,"job":_chat_row(row)}
