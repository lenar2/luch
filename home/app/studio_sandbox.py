"""Owner-scoped launch queue for the existing disposable OAuth/Core fixture.
The server setting enables staging only; this never grants live resource access.
"""
import os,re,time
def enabled():
    return os.environ.get("LUCH_STUDIO_ISOLATED_SANDBOX")=="1"
def initialize(c):
    c.execute("""CREATE TABLE IF NOT EXISTS studio_sandbox_jobs (
      job_id TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES studio_apps(id) ON DELETE CASCADE,
      configuration_digest TEXT NOT NULL, status TEXT NOT NULL,
      created INTEGER NOT NULL, updated INTEGER NOT NULL)""")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS studio_one_active_test
      ON studio_sandbox_jobs(app_id) WHERE status IN ('queued','running')""")
def view(c,uid,appid,job_id=None):
    import developer_studio as studio
    query = """SELECT j.* FROM studio_sandbox_jobs j JOIN studio_apps a
      ON a.id=j.app_id WHERE a.id=? AND a.user_id=?"""
    params = (appid, uid)
    if job_id is None:
        query += " ORDER BY j.rowid DESC LIMIT 1"
    else:
        query += " AND j.job_id=?"
        params += (job_id,)
    row=c.execute(query,params).fetchone()
    if not row:return None
    return {"job_id":row["job_id"],"status":row["status"],
            "configuration_current":row["configuration_digest"]==studio.configuration_digest(studio.sdk_config(c,uid,appid)),
            "mode":"isolated_synthetic_resources"}
def start(c,uid,data):
    import developer_studio as studio
    if not enabled():return 503,{"ok":False,"error":"isolated_sandbox_unavailable"}
    if set(data)!={"id","intent_key","synthetic_consent","configuration_digest"} or data["synthetic_consent"] is not True:
        return 400,{"ok":False,"error":"explicit_synthetic_consent_required"}
    appid,key=data["id"],data["intent_key"]
    expected=data["configuration_digest"]
    if not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):
        return 400,{"ok":False,"error":"invalid_configuration_digest"}
    if not isinstance(appid,str) or not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{32}",key):
        return 400,{"ok":False,"error":"invalid_test_request"}
    with c:
        c.execute("BEGIN IMMEDIATE")
        manifest=studio.sdk_config(c,uid,appid)
        if not manifest:return 404,{"ok":False,"error":"not_found"}
        digest=studio.configuration_digest(manifest)
        if expected!=digest:return 409,{"ok":False,"error":"configuration_changed"}
        previous=c.execute("SELECT * FROM studio_sandbox_jobs WHERE job_id=?",(key,)).fetchone()
        if previous:
            if previous["app_id"]!=appid or previous["configuration_digest"]!=digest:
                return 409,{"ok":False,"error":"test_intent_conflict"}
            return 200,{"ok":True,"job_id":key,"status":previous["status"]}
        active=c.execute("SELECT * FROM studio_sandbox_jobs WHERE app_id=? AND status IN ('queued','running')",(appid,)).fetchone()
        if active:return 409,{"ok":False,"error":"previous_test_active"}
        now=int(time.time())
        c.execute("INSERT INTO studio_sandbox_jobs VALUES(?,?,?,?,?,?)",(key,appid,digest,"queued",now,now))
    return 202,{"ok":True,"job_id":key,"status":"queued"}


def cancel(c, uid, data):
    if set(data) != {"id", "job_id"}:
        return 400, {"ok": False, "error": "invalid_test_request"}
    app_id, job_id = data["id"], data["job_id"]
    if any(not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32}", value)
           for value in (app_id, job_id)):
        return 400, {"ok": False, "error": "invalid_test_request"}
    # Claim and cancellation serialize on the same queue transaction.
    with c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("""SELECT j.status FROM studio_sandbox_jobs j JOIN studio_apps a
          ON a.id=j.app_id WHERE j.job_id=? AND j.app_id=? AND a.user_id=?""",
                        (job_id, app_id, uid)).fetchone()
        if row is None:
            return 404, {"ok": False, "error": "not_found"}
        if row["status"] == "queued":
            c.execute("UPDATE studio_sandbox_jobs SET status='cancelled',updated=? WHERE job_id=?",
                      (int(time.time()), job_id))
        elif row["status"] != "cancelled":
            return 409, {"ok": False, "error": "test_not_queued"}
    return 200, {"ok": True, "job_id": job_id, "status": "cancelled"}


def recover_interrupted(c):
    """Only under exclusive staging worker ownership; never replay effects."""
    if not enabled():return 0
    with c:
        c.execute("BEGIN IMMEDIATE")
        return c.execute("UPDATE studio_sandbox_jobs SET status='interrupted',updated=? WHERE status='running'",(int(time.time()),)).rowcount

def claim(c):
    import developer_studio as studio
    if not enabled():return None
    with c:
        c.execute("BEGIN IMMEDIATE")
        while True:
            row=c.execute("""SELECT j.*,a.user_id FROM studio_sandbox_jobs j JOIN studio_apps a
              ON a.id=j.app_id WHERE j.status='queued' ORDER BY j.rowid LIMIT 1""").fetchone()
            if not row:return None
            manifest=studio.sdk_config(c,row["user_id"],row["app_id"])
            if not manifest or studio.configuration_digest(manifest)!=row["configuration_digest"]:
                c.execute("UPDATE studio_sandbox_jobs SET status='stale',updated=? WHERE job_id=?",(int(time.time()),row["job_id"]))
                continue
            c.execute("UPDATE studio_sandbox_jobs SET status='running',updated=? WHERE job_id=?",(int(time.time()),row["job_id"]))
            return row["job_id"],row["user_id"],manifest
def finish(c,job,uid,manifest,report):
    import developer_studio as studio
    with c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("""SELECT j.* FROM studio_sandbox_jobs j JOIN studio_apps a ON a.id=j.app_id
          WHERE j.job_id=? AND j.app_id=? AND a.user_id=? AND j.status='running'""",(job,manifest["app_id"],uid)).fetchone()
        if not row or row["configuration_digest"]!=studio.configuration_digest(manifest):return False
        current=studio.sdk_config(c,uid,manifest["app_id"])
        status="stale" if current!=manifest else "failed"
        if current==manifest and report is not None:
            try:studio._record_isolated_sandbox_receipt(c,uid,manifest,report)
            except (ValueError,TypeError,KeyError):pass
            else:status="passed"
        c.execute("UPDATE studio_sandbox_jobs SET status=?,updated=? WHERE job_id=?",(status,int(time.time()),job))
    return status=="passed"
