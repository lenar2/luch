# Private owner binding; no public provider credentials or arbitrary commands.
import http.client, json, os, pathlib, re, socket, threading, time
OWNER=os.environ.get("LUCH_HOME_AGENT_OWNER_ID","")
SOCKET=os.environ.get("LUCH_HOME_AGENT_SOCKET","")
KEY=os.environ.get("LUCH_AGENT_BRIDGE_KEY","")
THREAD="https://chatgpt.com/c/6afc1671-390c-83ed-909d-a2858c1526ef"
# Installed only by an owner-authenticated provider integration.
# An unbound Home process cannot call the operator's MCP connection.
owner_core_client = None
owner_reply_verifier = None
STATUS_TOOL = "chat_bridge_status"

def owner_route_status(uid, request_id, generation):
    client = owner_core_client
    if not _bound_status_client(client, uid):
        raise ValueError("Owner Core connection unavailable")
    status = client.call_tool(STATUS_TOOL, {})
    if status.get("ok") is not True or not isinstance(status.get("routes"), list):
        raise ValueError("Invalid bridge status")
    matches = [route for route in status["routes"] if route.get("url") == THREAD
               and route.get("thread") == "P029-LUCH-HOME-AGENT-001"]
    if len(matches) != 1 or type(matches[0].get("ready")) is not bool:
        raise ValueError("No unique bound Agent001 route")
    # Publish only this owner's route, never the entire provider inventory.
    return {"tool": STATUS_TOOL, "request_id": request_id, "generation": generation,
            "thread_url": THREAD, "ready": matches[0]["ready"]}

lock=threading.RLock()
def _is_owner(uid):
    return bool(OWNER and uid == OWNER)

def configured(uid):
    # A socket and key alone do not establish a verifiable model transport.
    return bool(_is_owner(uid) and SOCKET and len(KEY) >= 32
                and pathlib.Path(SOCKET).is_socket()
                and callable(getattr(owner_reply_verifier, "verify_response", None)))

def _bound_status_client(client, uid):
    return bool(_is_owner(uid) and getattr(client, "owner_id", None) == uid
                and callable(getattr(client, "call_tool", None)))

def status_configured(uid):
    return _bound_status_client(owner_core_client, uid)

def capability_available(uid, tool=None):
    return status_configured(uid) if tool == STATUS_TOOL else configured(uid)
def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS agent_grants(user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, active INTEGER NOT NULL, generation INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS agent_jobs(id TEXT NOT NULL,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,message TEXT NOT NULL,state TEXT NOT NULL,reply TEXT,created INTEGER NOT NULL,PRIMARY KEY(user_id,id));
    CREATE TABLE IF NOT EXISTS agent_status_requests(user_id TEXT NOT NULL, id TEXT NOT NULL, generation INTEGER NOT NULL, receipt TEXT, PRIMARY KEY(user_id,id), FOREIGN KEY(user_id,id) REFERENCES agent_jobs(user_id,id) ON DELETE CASCADE);
    """)
    c.execute("UPDATE agent_jobs SET state='failed' WHERE state='pending'")
class UnixHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)
def transport(message,rid,uid,generation):
    verifier = owner_reply_verifier
    if verifier is None:
        return None
    h=UnixHTTP("localhost",timeout=125)
    try:
        h.request("POST","/chat",json.dumps({"message":message,"request_id":rid}),{"Content-Type":"application/json","X-Bridge-Key":KEY})
        r=h.getresponse(); b=json.loads(r.read(32000))
        if (r.status==200 and b.get("ok") is True and b.get("provider")=="chatgpt_browser_bridge" and b.get("thread_url")==THREAD and b.get("request_id")==rid and b.get("verified_browser_receipt") is True and isinstance(b.get("text"),str) and b["text"].strip()):
            if verifier.verify_response(owner=uid, generation=generation, request_id=rid,
                                        thread=THREAD, response=b) is True:
                return b["text"][:3500]
    finally:
        h.close()
def view(c,uid):
    setup=configured(uid)
    status_setup=status_configured(uid)
    g=c.execute("SELECT active FROM agent_grants WHERE user_id=?",(uid,)).fetchone()
    # Consent survives a provider outage; the owner must still be able to revoke it.
    active=bool(_is_owner(uid) and g and g["active"])
    rows=c.execute("SELECT id,message,state,reply,created FROM agent_jobs WHERE user_id=? ORDER BY created DESC,rowid DESC LIMIT 20",(uid,)).fetchall() if active else []
    results = [dict(row) for row in reversed(rows)]
    connected = False
    for job in results:
        status = c.execute("SELECT receipt FROM agent_status_requests WHERE user_id=? AND id=?", (uid, job["id"])).fetchone()
        if status:
            job["tool"] = STATUS_TOOL
            job["receipt"] = json.loads(status["receipt"]) if status["receipt"] else None
            connected |= bool(job["receipt"])
    return {"configured":setup,"status_configured":status_setup,"authorized":active,
            "jobs":results,"tools_connected":bool(status_setup and connected)}
def execute(connect,uid,rid,message,generation,tool=None):
    receipt = None
    try:
        with lock,connect() as c:
            g=c.execute("SELECT active,generation FROM agent_grants WHERE user_id=?",(uid,)).fetchone()
            admitted=bool(capability_available(uid, tool) and g and g["active"] and g["generation"]==generation)
        reply = None
        if admitted and tool == STATUS_TOOL:
            receipt = owner_route_status(uid, rid, generation)
        elif admitted:
            reply = transport(message, rid, uid, generation)
    except Exception:
        reply=None
    with lock,connect() as c:
        updated = c.execute("UPDATE agent_jobs SET state=?,reply=? WHERE user_id=? AND id=? AND state='pending' AND EXISTS(SELECT 1 FROM agent_grants WHERE user_id=? AND active=1 AND generation=?)",("done" if reply or receipt else "failed",reply,uid,rid,uid,generation))
        if updated.rowcount and receipt:
            c.execute("UPDATE agent_status_requests SET receipt=? WHERE user_id=? AND id=? AND generation=?",
                      (json.dumps(receipt), uid, rid, generation))
def post(c,uid,path,data,connect,limited):
    def err(status,msg):return status,{"ok":False,"error":msg}
    if not OWNER or uid!=OWNER:return err(403,"Personal agent not bound to this account.")
    with lock:
        if path.endswith("/revoke"):
            if data:return err(400,"Unexpected fields.")
            c.execute("UPDATE agent_grants SET active=0,generation=generation+1 WHERE user_id=?",(uid,))
            c.execute("UPDATE agent_jobs SET state='failed',reply=NULL WHERE user_id=? AND state='pending'",(uid,))
            c.execute("UPDATE agent_status_requests SET receipt=NULL WHERE user_id=?", (uid,))
            c.commit();return 200,{"ok":True}
        if path.endswith("/grant"):
            if set(data)!={"consent"} or data["consent"] is not True:return err(400,"Explicit consent required.")
            if not (configured(uid) or status_configured(uid)):
                return err(503,"Personal connection not configured.")
            c.execute("INSERT INTO agent_grants VALUES(?,1,1) ON CONFLICT(user_id) DO UPDATE SET active=1,generation=generation+1 WHERE active=0",(uid,))
            c.commit();return 200,{"ok":True}
        g=c.execute("SELECT active,generation FROM agent_grants WHERE user_id=?",(uid,)).fetchone()
        if not g or not g["active"]:return err(403,"Authorize personal agent first.")
        tool = None
        if path.endswith("/core-status"):
            if set(data) != {"id","tool","consent"} or data["tool"] != STATUS_TOOL or data["consent"] is not True:
                return err(400,"Explicit route-status consent required.")
            tool = STATUS_TOOL
            data = {"id":data["id"], "message":STATUS_TOOL}
        rid=data.get("id");message=data.get("message")
        if set(data)!={"id","message"} or not isinstance(rid,str) or not re.fullmatch(r"[a-f0-9]{32}",rid) or not isinstance(message,str) or not 1<=len(message)<=450 or message!=message.strip():return err(400,"Invalid request.")
        old=c.execute("SELECT message,state FROM agent_jobs WHERE user_id=? AND id=?",(uid,rid)).fetchone()
        if old:
            prior_tool = c.execute("SELECT generation FROM agent_status_requests WHERE user_id=? AND id=?", (uid,rid)).fetchone()
            if bool(prior_tool) != bool(tool) or (prior_tool and prior_tool[0] != g["generation"]):
                return err(409,"Request ID conflict.")
            if old["message"]!=message:return err(409,"Request ID conflict.")
            return 200,{"ok":True,"id":rid,"state":old["state"]}
        if not capability_available(uid, tool):
            return err(503,"Owner Core connection unavailable." if tool else "Personal model connection not configured.")
        if c.execute("SELECT 1 FROM agent_jobs WHERE user_id=? AND state='pending'",(uid,)).fetchone():return err(409,"Previous request pending.")
        if limited("agent:"+uid,10,3600):return err(429,"Message limit reached.")
        c.execute("INSERT INTO agent_jobs VALUES(?,?,?,'pending',NULL,?)",(rid,uid,message,int(time.time())))
        if tool:
            c.execute("INSERT INTO agent_status_requests VALUES(?,?,?,NULL)", (uid,rid,g["generation"]))
        c.commit()
        threading.Thread(target=execute,args=(connect,uid,rid,message,g["generation"],tool),daemon=True).start()
        return 202,{"ok":True,"id":rid,"state":"pending"}
