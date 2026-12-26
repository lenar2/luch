"""Read projections and compare-and-set helpers for the existing Home process.

No HTTP listener, user store, job queue or grant fallback. A cursor has no authority.
The caller rechecks membership on every read. Revisions are opaque equality tags.
"""
import hashlib
import json
import re

REQUIRED = ("task_submit", "task_status")
PAGE = 20
VERSION = re.compile(r"[0-9a-f]{64}")


def tag(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def describe(row, enabled):
    name = row["name"]
    result = {"name": name, "available": name in enabled}
    if not result["available"] and name in (*REQUIRED, "job_status"):
        meta = row.get("_meta")
        meta = meta if isinstance(meta, dict) else {}
        if meta.get("luch/enabled") is False or meta.get("luch/preferenceState") == "USER_DISABLED":
            result["reason"] = "disabled"
        elif "luch/availability" not in meta or "luch/enabled" not in meta:
            result["reason"] = "unconfirmed"
        else:
            result["reason"] = "unavailable"
    return result


def availability(binding):
    tools = binding["catalog"]["tools"] if binding else []
    blocked = {}
    for name in REQUIRED:
        entries = [item for item in tools if item["name"] == name]
        if len(entries) != 1:
            blocked[name] = "ambiguous" if entries else "missing"
        elif entries[0].get("available") is not True:
            blocked[name] = entries[0].get("reason", "unavailable")
    return {"available": bool(binding) and not blocked,
            "task_gate": {"connected": bool(binding), "blocked": blocked if binding else {}}}


def recheck(core, c, uid, sid, expected):
    # The original server-side session remains in account_core. Never return
    # credentials, subject, raw descriptors, or change account settings.
    with core.lock:
        binding = core._binding(c, uid, sid)[1]
        if not binding or not owns(core, c, uid, binding, expected):
            return 403, {"error": "Account connection changed."}
        old = binding["catalog"]
    try:
        catalog = core.workspace_discovery(binding)
    except Exception:
        return 503, {"error": "CORE catalogue unavailable."}
    with core.lock:
        current = core._binding(c, uid, sid)[1]
        if current is not binding or not owns(core, c, uid, current, expected):
            return 403, {"error": "Account connection changed."}
        if current["catalog"] is not old:
            return 409, {"error": "Catalogue changed. Refresh."}
        current["catalog"] = catalog
        return 200, {"scope": expected, **availability(current)}


def owns(core, c, uid, binding, scope):
    if not isinstance(scope, str):
        return False
    return c.execute("""SELECT 1 FROM home_recovery_scopes
        WHERE user_id=? AND subject=? AND client=? AND resource=? AND scope=?""",
        (uid, binding["subject"], core.CLIENT_ID, core.mcp.ENDPOINTS["public"], scope)).fetchone() is not None


def stamp(task, scope):
    # Delivery status and human input belong to the result version as well.
    task["revision"] = tag(scope, {k: v for k, v in task.items() if k != "revision"})
    return task


def receipts(c, account):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='home_goal_control_receipts'").fetchone():
        return {}
    return dict(c.execute("SELECT target,max(seq) FROM home_goal_control_receipts WHERE account=? GROUP BY target",
                          (account,)))


def telegram_version(c, account, row, seqs=None):
    # Include the last control receipt even for a pause and resume within one second.
    if seqs is None:
        seqs = receipts(c, account)
    seq = seqs.get(row["update_id"], 0)
    return tag(account, seq, {k: row[k] for k in row.keys() if k not in ("control_binding","long_origin")})


def is_page(data):
    return (isinstance(data, dict) and data.get("view") == "workspace-history"
            and set(data) in ({"view","source","q"}, {"view","source","q","cursor"})
            and data["source"] in ("all","web","telegram")
            and isinstance(data["q"], str) and len(data["q"]) <= 4096)


def page(scope, tasks, data):
    if not is_page(data):
        return 400, {"error":"Invalid history request."}
    source, query = data["source"], data["q"].strip().casefold()
    rows, seen = [], {}
    for task in sorted(tasks, key=lambda x:(x["created"],x["id"]), reverse=True):
        if source != "all" and (source == "telegram") != (task["surface"] == "telegram"):
            continue
        if query and query not in (task["intent"] + "\n" + (task.get("result") or "")).casefold():
            continue
        key = task["id"]
        if key in seen:
            if task != seen[key]:
                return 409, {"error":"Different versions of one task."}
            continue
        rows.append(task)
        seen[key] = task
    # A deleted/renamed result, rebind or change of search invalidates pagination.
    # No merging a new first page into a stale tail.
    version = tag(scope, source, query, [(t["id"], t["revision"]) for t in rows])
    pos = 0
    if "cursor" in data:
        cursor = data["cursor"]
        if (not isinstance(cursor, dict) or set(cursor) != {"v","offset"}
                or type(cursor["offset"]) is not int or cursor["offset"] <= 0 or cursor["offset"] % PAGE):
            return 400, {"error":"Invalid cursor."}
        if cursor["v"] != version or cursor["offset"] >= len(rows):
            return 409, {"error":"History changed. Refresh."}
        pos = cursor["offset"]
    next_pos = pos + PAGE
    following = {"v":version,"offset":next_pos} if next_pos < len(rows) else None
    return 200, {"scope":scope, "tasks":rows[pos:next_pos], "next_cursor":following, "snapshot":version}
