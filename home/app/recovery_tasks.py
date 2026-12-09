"""Account-scoped Home delivery adapter. CORE owns execution, checkpoints and verification."""
import extension_consent
import home_checklist
import home_github_grant
import home_github_issue
import home_issue_workflow
import home_telegram_delivery
import hashlib
import json
import re
import secrets
import threading
import time

OPEN_STATES = ("SAVED", "ACCEPTED", "PENDING", "WAITING_INPUT")
UUID = re.compile(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}")
wake = threading.Event()


def initialize(c):
    extension_consent.initialize(c)
    c.executescript("""
        CREATE TABLE IF NOT EXISTS home_recovery_scopes (
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            subject TEXT NOT NULL, client TEXT NOT NULL, resource TEXT NOT NULL, scope TEXT NOT NULL UNIQUE,
            PRIMARY KEY(user_id,subject,client,resource));
        CREATE TABLE IF NOT EXISTS home_recovery_tasks (
            scope TEXT NOT NULL REFERENCES home_recovery_scopes(scope) ON DELETE CASCADE,
            id TEXT NOT NULL, intent TEXT NOT NULL, created INTEGER NOT NULL,
            state TEXT NOT NULL, operation TEXT, result TEXT, next_try INTEGER NOT NULL,
            attempt INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(scope,id));
        CREATE INDEX IF NOT EXISTS home_recovery_due ON home_recovery_tasks(scope,next_try)
            WHERE state IN ('SAVED','ACCEPTED','PENDING');
    """)
    columns = {column[1] for column in c.execute("PRAGMA table_info(home_recovery_tasks)")}
    if 'surface' not in columns:
        c.execute("ALTER TABLE home_recovery_tasks ADD COLUMN surface TEXT NOT NULL DEFAULT 'home'")
    if 'workflow' not in columns:
        c.execute("ALTER TABLE home_recovery_tasks ADD COLUMN workflow TEXT")
    if 'delivery' not in columns:
        c.execute("ALTER TABLE home_recovery_tasks ADD COLUMN delivery TEXT")
    home_telegram_delivery.initialize(c)
    home_github_issue.initialize(c)


def available(binding):
    enabled = {item["name"] for item in binding["catalog"]["tools"] if item.get("available") is True}
    return {"task_submit", "task_status"} <= enabled


def account_scope(core, c, uid, binding):
    owner = (uid, binding["subject"], core.CLIENT_ID, core.mcp.ENDPOINTS["public"])
    c.execute("INSERT OR IGNORE INTO home_recovery_scopes VALUES (?,?,?,?,?)", (*owner,secrets.token_hex(16)))
    row = c.execute("SELECT scope FROM home_recovery_scopes WHERE user_id=? AND subject=? AND client=? AND resource=?",
                    owner).fetchone()
    return row["scope"] if row else None


def source(binding, panel_subject):
    if not binding:
        return None
    if panel_subject is None:
        return "home"
    if panel_subject and panel_subject == binding["subject"]:
        return "agent_web"
    return None


# These projections read the existing scoped tasks. The execution ledger stays unchanged.
TASK_DETAILS = """SELECT t.id,t.intent,t.created,t.state,t.result,t.operation,t.delivery,t.surface,
                   d.state AS delivery_state,d.telegram_message_id,t.delivery_activity,
                   CASE WHEN json_valid(t.workflow) THEN
                     CASE WHEN json_extract(t.workflow,'$.steps[0].input.name')='home_github_issue'
                          THEN 'github_issue' END END AS workflow_kind,
                   CASE WHEN json_valid(t.workflow) THEN
                     CASE WHEN json_extract(t.workflow,'$.steps[0].input.name')='home_github_issue'
                          THEN json_extract(t.workflow,'$.steps[0].input.args.repo') END END AS github_repo
            FROM home_recovery_tasks AS t LEFT JOIN home_telegram_delivery AS d
              ON d.scope=t.scope AND d.id=t.id AND d.operation=t.operation"""
PAGE_SIZE = 12
WORKSPACE_SOURCES = {"all": ("home", "agent_web", "extension"), "web": ("home", "agent_web"), "extension": ("extension",)}


def history_details(core, c, uid, sid, binding, rows):
    tasks = [dict(row) for row in rows]
    for task in tasks:
        if task["workflow_kind"] == "github_issue":
            waiting = task["state"] in OPEN_STATES and not task["delivery_activity"]
            authorized = waiting and github_session(core,c,uid,sid,binding,task["github_repo"])
            unavailable = task["state"] == "WAITING_INPUT" and bool(task["result"])
            task["github_connection_required"] = waiting and (not authorized or unavailable)
    return tasks


def workspace_history(core, c, uid, sid, data):
    options = {"error": "Invalid history request."}
    view = data.get("view")
    task_id = data.get("id")
    source_name = data.get("source", "all")
    query = data.get("q", "")
    cursor = data.get("cursor")
    if view == "workspace-task":
        if set(data) != {"view", "id"} or not isinstance(task_id, str) or not UUID.fullmatch(task_id):
            return 400, options
    elif view == "workspace-history":
        if (set(data) - {"view", "source", "q", "cursor"} or not isinstance(source_name, str)
                or source_name not in WORKSPACE_SOURCES or not isinstance(query, str) or len(query) > 120 or "\0" in query):
            return 400, options
        if cursor is not None and (not isinstance(cursor, dict) or set(cursor) != {"created", "id"}
                or type(cursor["created"]) is not int or not 0 <= cursor["created"] <= (1 << 53) - 1
                or not isinstance(cursor["id"], str) or not UUID.fullmatch(cursor["id"])):
            return 400, options
    else:
        return 400, options

    with core.lock:
        _, binding = core._binding(c, uid, sid)
        if not source(binding, None):
            return 403, {"error": "Reconnect the matching LUCH account."}
        scope = account_scope(core, c, uid, binding)
        if not scope:
            return 403, {"error": "Account connection changed."}
        c.commit()
        if view == "workspace-task":
            rows = c.execute(TASK_DETAILS + """ WHERE t.scope=? AND t.id=?
                AND t.surface IN ('home','agent_web','extension')""", (scope, task_id)).fetchall()
            tasks = history_details(core, c, uid, sid, binding, rows)
            return 200, {"scope": scope, "task": tasks[0] if tasks else None}

        home, web, extension = (scope_name if scope_name in WORKSPACE_SOURCES[source_name] else ''
                                for scope_name in ("home", "agent_web", "extension"))
        needle = query.strip().casefold()
        c.create_function("luch_history_matches", 1, lambda value: needle in (value or '').casefold())
        before_created = cursor["created"] if cursor else None
        before_id = cursor["id"] if cursor else None
        rows = c.execute("""SELECT id, SUBSTR(intent, 1, 260) AS intent, created, state, surface
            FROM home_recovery_tasks
            WHERE scope=? AND surface IN (?,?,?)
              AND (?='' OR luch_history_matches(intent) OR luch_history_matches(result))
              AND (? IS NULL OR (created,id) < (?,?))
            ORDER BY created DESC,id DESC LIMIT ?""",
            (scope, home, web, extension, needle, before_created, before_created, before_id, PAGE_SIZE + 1)).fetchall()
        items = [dict(row) for row in rows[:PAGE_SIZE]]
        next_cursor = ({"created":items[-1]["created"], "id":items[-1]["id"]} if len(rows) > PAGE_SIZE else None)
        return 200, {"scope": scope, "tasks": items, "next_cursor": next_cursor}


def history(core, c, uid, sid, data, *, panel_subject=None):
    if data:
        if panel_subject is None and data.get("view") in ("workspace-history", "workspace-task"):
            return workspace_history(core, c, uid, sid, data)
        return 400, {"error":"Unexpected fields."}
    with core.lock:
        _, binding = core._binding(c, uid, sid)
        surface = source(binding, panel_subject)
        if not surface:
            return 403, {"error":"Reconnect the matching Core account."}
        scope = account_scope(core,c, uid, binding)
        if not scope:
            return 403, {"error":"Account connection changed."}
        c.commit()
        rows = c.execute(TASK_DETAILS + """
            WHERE t.scope=? AND t.surface=? AND (t.state IN ('SAVED','PENDING','ACCEPTED','WAITING_INPUT') OR t.id IN (
                SELECT id FROM home_recovery_tasks WHERE scope=? AND surface=? AND state IN ('VERIFIED','REJECTED')
                ORDER BY created DESC,rowid DESC LIMIT 20)) ORDER BY t.created DESC,t.rowid DESC""",
            (scope, surface, scope, surface)).fetchall()
        tasks = history_details(core, c, uid, sid, binding, rows)
        for task in tasks:
            task.pop("surface")  # Keep the existing clients' result projection.
        result = {"scope":scope, "available":available(binding), "tasks":tasks}
        if panel_subject is None:
            result["workspace_history"] = True
        return 200, result


def submit(core, c, uid, sid, data, *, panel_subject=None):
    if set(data) != {"id","scope","text"}:
        return 400, {"error":"Invalid task."}
    rid, scope, text = data["id"], data["scope"], data["text"]
    if not isinstance(rid,str) or not UUID.fullmatch(rid) or not isinstance(scope,str):
        return 400, {"error":"Invalid task identifier."}
    if not isinstance(text,str) or "\0" in text:
        return 400, {"error":"Invalid task text."}
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        return 400, {"error":"Invalid task text."}
    if not text.strip() or size > 4096 or (panel_subject is not None and not extension_consent.task_text(text)):
        return 400, {"error":"Invalid task text."}
    with core.lock:
        c.execute("BEGIN IMMEDIATE")
        _, binding = core._binding(c,uid,sid)
        surface = source(binding, panel_subject)
        if not surface or account_scope(core,c,uid,binding) != scope:
            return 403, {"error":"Account connection changed."}
        previous = c.execute("SELECT intent,surface FROM home_recovery_tasks WHERE scope=? AND id=?", (scope,rid)).fetchone()
        if previous and (previous["intent"] != text or previous["surface"] != surface):
            return 409, {"error":"Task identifier belongs to a different request."}
        if not previous:
            if not available(binding):
                return 503, {"error":"Reconnect to enable Core tasks."}
            delivery, workflow, error = None, None, None
            if surface == "home":
                try:
                    workflow = home_issue_workflow.parse(text.strip())
                    if workflow:
                        delivery = "self_telegram"
                    else:
                        workflow, delivery = home_checklist.checklist_plan(text.strip())
                except home_issue_workflow.IncompleteRequest as incomplete:
                    error = str(incomplete)
                except home_checklist.UnsupportedChecklist:
                    error = ("Уточните поручение. Введите пункты с новой строки или начните со слов "
                             "«Подготовь чек-лист:». Для одного текстового пункта используйте «- »."
                             if re.search(r"[А-Яа-яЁё]", text) else
                             "Please clarify this task. Enter one item per line or start with "
                             "“Prepare a checklist:”. Prefix a single text item with “- ”.")
            c.execute("""INSERT INTO home_recovery_tasks(scope,id,intent,created,state,next_try,surface,
                       result,workflow,delivery) VALUES(?,?,?,?,?,0,?,?,?,?)""",
                      (scope,rid,text,int(time.time()),'REJECTED' if error else 'SAVED',surface,error,
                       json.dumps(workflow,ensure_ascii=False,separators=(',',':')) if workflow else None,delivery))
        c.commit()
    wake.set()
    return 202, {"ok":True,"id":rid,"scope":scope}


def github_session(core, c, uid, sid, binding, repo):
    """Use the credential only inside the active matching Home/CORE session that holds it."""
    repo = repo.lower()
    if (binding.get(home_github_grant.GRANT) or {}).get("repo") == repo:
        return sid, binding
    for other_uid, other_sid in reversed(list(core.sessions)):
        if other_uid != uid or other_sid == sid:
            continue
        _, candidate = core._binding(c, uid, other_sid)
        if (candidate and candidate["subject"] == binding["subject"] and available(candidate)
                and (candidate.get(home_github_grant.GRANT) or {}).get("repo") == repo):
            return other_sid, candidate
    return None


def github_connected(core, connect, uid, sid, repo):
    """Wake only rows parked on GitHub permissions for this newly connected account/repo."""
    now = int(time.time())
    with core.lock, connect() as c:
        _, binding = core._binding(c, uid, sid)
        if not binding or (binding.get(home_github_grant.GRANT) or {}).get("repo") != repo:
            return
        c.execute("""UPDATE home_recovery_tasks SET next_try=?,result=NULL
            WHERE scope IN (SELECT scope FROM home_recovery_scopes
                WHERE user_id=? AND subject=? AND client=? AND resource=?)
              AND surface='home' AND delivery='self_telegram' AND state='WAITING_INPUT'
              AND delivery_activity IS NULL AND result IS NOT NULL AND next_try<=?
              AND json_extract(workflow,'$.steps[0].input.name')='home_github_issue'
              AND lower(json_extract(workflow,'$.steps[0].input.args.repo'))=?""",
            (now,uid,binding["subject"],core.CLIENT_ID,core.mcp.ENDPOINTS["public"],now+30,repo))
        c.commit()
    wake.set()


def claim(core, connect):
    now = int(time.time())
    with core.lock, connect() as c:
        core._sweep()
        for uid, sid in list(core.sessions):
            _, binding = core._binding(c, uid, sid)
            if not binding or not available(binding):
                continue
            row = c.execute("""SELECT t.* FROM home_recovery_tasks t JOIN home_recovery_scopes s USING(scope)
                WHERE s.user_id=? AND s.subject=? AND s.client=? AND s.resource=? AND t.state IN ('SAVED','ACCEPTED','PENDING','WAITING_INPUT') AND t.next_try<=?
                AND (t.delivery_activity IS NULL OR t.state<>'WAITING_INPUT' OR EXISTS (
                    SELECT 1 FROM home_telegram_delivery d WHERE d.scope=t.scope AND d.id=t.id
                      AND d.operation=t.operation AND d.state='delivered'))
                AND (t.surface!='extension' OR EXISTS (SELECT 1 FROM home_extension_consents g WHERE g.scope=t.scope
                       AND g.task_id=t.id AND g.state='ACTIVE' AND g.expires>?))
                ORDER BY t.next_try,t.created LIMIT 1""", (uid,binding["subject"],core.CLIENT_ID,core.mcp.ENDPOINTS["public"],now,now)).fetchone()
            if row:
                won = c.execute("""UPDATE home_recovery_tasks SET attempt=attempt+1,next_try=?
                    WHERE scope=? AND id=? AND attempt=? AND next_try<=?""",
                    (now+180,row["scope"],row["id"],row["attempt"],now))
                if won.rowcount:
                    if (row["surface"] == "home" and row["delivery"] == "self_telegram"
                            and not row["delivery_activity"] and row["workflow"]):
                        args = home_issue_workflow.arguments(json.loads(row["workflow"]))
                        if args:
                            sid,binding = github_session(core,c,uid,sid,binding,args["repo"]) or (sid,binding)
                    return uid,sid,binding,dict(row)
    return None


def expects_telegram_activity(row):
    if row["surface"] != "home" or row["delivery"] != "self_telegram" or not row["workflow"]:
        return False
    # Already admitted workflows retain the exact plan used in the original submission.
    plan = json.loads(row["workflow"])
    return any(step.get("id") == "telegram" and step.get("action") == "activity"
               for step in plan.get("steps", ()))


def telegram_wait(operation, progress, github=None, issue_url=None):
    waiting = progress.get("waiting") or {}
    activity = waiting.get("activity") or {}
    args = activity.get("args") or {}
    checkpoints = progress.get("checkpoints") or []
    activity_id = home_issue_workflow.activity_id(operation, "telegram")
    if (waiting.get("stepId") != "telegram" or waiting.get("activityId") != activity_id
            or activity.get("name") != "home_self_telegram" or not checkpoints):
        return None
    done = checkpoints[-1]
    text = args.get("text")
    if github:
        if text == issue_url and home_issue_workflow.github_checkpoint(checkpoints, text, github):
            return activity_id, text
        return None
    if (done.get("id") == "list" and done.get("action") == "checklist"
            and isinstance(text, str) and text and done.get("output") == text):
        return activity_id, text
    return None


def delivery_proof(connect, row):
    if not row["delivery_activity"] or not row["result"]:
        return None
    with connect() as c:
        receipt = c.execute("""SELECT telegram_message_id FROM home_telegram_delivery
            WHERE scope=? AND id=? AND operation=? AND state='delivered'""",
            (row["scope"], row["id"], row["operation"])).fetchone()
    if not receipt or type(receipt[0]) is not int or receipt[0] <= 0:
        return None
    return {"activity_id": row["delivery_activity"], "telegram_message_id": receipt[0],
            "text_sha256": hashlib.sha256(row["result"].encode()).hexdigest()}


def reconcile(core, connect):
    job = claim(core, connect)
    if not job:
        return False
    uid, sid, binding, row = job
    state, operation, result = row["state"], row["operation"], row["result"]
    activity_id = row["delivery_activity"]
    delay = min(60, 2 ** min(row["attempt"] + 1, 6))
    try:
        if core._current_binding(connect,uid,sid) is not binding:
            return True
        client = core.mcp.MCP(core.mcp.ENDPOINTS["public"],binding["token"])
        client.init()
        if row["surface"]=="extension":
            with core.lock,connect() as c:
                if not c.execute("""SELECT 1 FROM home_extension_consents WHERE scope=? AND task_id=?
                                 AND state='ACTIVE' AND expires>?""",(row["scope"],row["id"],int(time.time()))).fetchone():
                    return True
        if operation:
            reply = client.call("task_status", {"operationId":operation})
        else:
            key = row["surface"] + ":" + row["scope"] + ":" + row["id"]
            payload = {"requestKey":key,"text":row["intent"]}
            if row["workflow"]:
                payload["workflow"] = json.loads(row["workflow"])
            elif row["surface"] == "home" and not home_checklist.HEADER.match(row["intent"].strip()):
                header = "Собери чек-лист" if re.search(r"[А-Яа-яЁё]", row["intent"]) else "Create a checklist"
                payload["text"] = header + "\n" + row["intent"]
            reply = client.call("task_submit", payload)
        remote_state = reply.get("state")
        remote_id = reply.get("operationId")
        telegram_activity = expects_telegram_activity(row)
        github = home_issue_workflow.arguments(json.loads(row["workflow"])) if telegram_activity else None
        if remote_state == "REJECTED" and reply.get("ok") is False and (not operation or operation == remote_id):
            state = "REJECTED"
            result = reply["error"] if isinstance(reply.get("error"), str) else None
        elif (reply.get("ok") is True and remote_state in ("ACCEPTED","PENDING","WAITING_INPUT","VERIFIED")
              and isinstance(remote_id,str) and 0 < len(remote_id) <= 256
              and (not operation or operation == remote_id)):
            operation = remote_id
            if remote_state in ("ACCEPTED","PENDING"):
                state, delay = remote_state, 3
                if not activity_id:
                    result = None
            elif remote_state == "WAITING_INPUT":
                progress = reply.get("progress") or {}
                waiting = progress.get("waiting")
                github_activity = home_issue_workflow.waiting(operation, progress, github) if github else None
                if github_activity:
                    state, delay, result = "WAITING_INPUT", 3, None
                    target = dict(row, operation=operation)
                    try:
                        url = home_github_issue.advance(core, connect, uid, sid, binding, target,
                                                       github_activity, github["repo"], github["title"])
                    except home_github_issue.IssueUnavailable as unavailable:
                        result, delay = str(unavailable), 30
                    else:
                        if home_issue_workflow.valid_url(url, github["repo"]):
                            client.call("task_submit", {
                                "requestKey": "home-receipt:" + github_activity, "text": "Workflow reply",
                                "stepResult": {"operationId": operation, "stepId": "github", "value": url}})
                elif telegram_activity:
                    issue_url = (home_github_issue.confirmed_url(connect, row,
                        home_issue_workflow.activity_id(operation, "github")) if github else None)
                    verified_wait = telegram_wait(operation, progress, github, issue_url)
                    if verified_wait and (not activity_id or verified_wait == (activity_id, result)):
                        activity_id, result = verified_wait
                        state, delay = "WAITING_INPUT", 3
                        proof = delivery_proof(connect, row)
                        if proof:
                            client.call("task_submit", {
                                "requestKey": "home-receipt:" + activity_id,
                                "text": "Workflow reply",
                                "stepResult": {"operationId": operation, "stepId": "telegram", "value": proof}})
                elif (isinstance(waiting,dict) and isinstance(waiting.get("stepId"),str)
                    and isinstance(waiting.get("instruction"),str) and waiting["instruction"]):
                    ru = row["intent"].strip().casefold().startswith("выполни поручение")
                    heading = "Ответ для поручения" if ru else "Workflow reply"
                    marker = "<ваш ответ>" if ru else "<your answer>"
                    result = f"{waiting['instruction']}\n\n{heading}\n{remote_id}\n{waiting['stepId']}\n{marker}"
                    state, delay = remote_state, 30
            elif isinstance(reply.get("resultText"),str) and reply["resultText"].strip():
                proof = reply.get("result") or {}
                digest = proof.get("sha256") if isinstance(proof,dict) else None
                expected_digest=hashlib.sha256(reply["resultText"].encode("utf-8")).hexdigest()
                checklist = row["intent"].strip().casefold().startswith(("собери чек-лист","create a checklist"))
                bare_checklist = (row["surface"] == "home" and not row["workflow"]
                                  and not home_checklist.HEADER.match(row["intent"].strip()))
                valid_activity = True
                if telegram_activity:
                    receipt = delivery_proof(connect, row)
                    steps = (reply.get("progress") or {}).get("checkpoints") or []
                    valid_activity = bool(receipt and result == reply["resultText"] and steps and
                        steps[-1] == {"id": "telegram", "action": "activity", "output": receipt})
                    if valid_activity and github:
                        recorded = home_github_issue.confirmed_url(connect, row,
                            home_issue_workflow.activity_id(operation, "github"))
                        valid_activity = (recorded == result and
                            home_issue_workflow.github_checkpoint(steps[:-1], result, github))
                if valid_activity and ((digest == expected_digest and (not row["workflow"] or proof.get("kind") == "workflow")) or
                    (not digest and not row["workflow"] and (checklist or bare_checklist) and row["surface"] != "extension")):
                    state, result = "VERIFIED", reply["resultText"]
    except (core.mcp.LinkError, ValueError, OSError):
        pass
    with core.lock, connect() as c:
        if core._binding(c,uid,sid)[1] is binding:
            applied=c.execute("""UPDATE home_recovery_tasks SET state=?,operation=?,result=?,next_try=?,delivery_activity=?
                WHERE scope=? AND id=? AND attempt=? AND state IN ('SAVED','ACCEPTED','PENDING','WAITING_INPUT')""",
                (state,operation,result,int(time.time())+delay,activity_id,row["scope"],row["id"],row["attempt"]+1))
            if applied.rowcount and state=="VERIFIED" and row["surface"]=="extension":
                c.execute("""UPDATE home_extension_consents SET result_digest=? WHERE scope=? AND task_id=?
                             AND state='ACTIVE'""",(hashlib.sha256(result.encode("utf-8")).hexdigest(),row["scope"],row["id"]))
    return True


def worker(core, connect, stop):
    while not stop.is_set():
        try:
            if reconcile(core,connect):
                continue
        except Exception:
            # Durable claim becomes eligible again after the lease.
            pass
        wake.wait(3)
        wake.clear()
