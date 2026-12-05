#!/usr/bin/env python3
"""Run checkout's unchanged Home HTTP/SQLite routes with synthetic accounts/Core, loopback only.

No OAuth exchange, real credentials, provider, external network or production state is used.
The only substitutions are transport to the deterministic Core fixture and the /home edge prefix.
"""
import argparse
import base64
import hashlib
import importlib.util
import json
import pathlib
import re
import sys
import tempfile
import time
import uuid


FILES = {
    "a": "a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6",
    "b": "b348b9b6-bb07-4d58-ae8a-5e378c7cc2e6",
}
ARTIFACT = b"\x00exact Home fixture file\n\xff"
TOOLS = ("device_list", "chat_bridge_status", "chat_bridge_threads", "chat_bridge_send",
         "chat_bridge_result", "job_status", "job_list", "job_cancel")
TASKS = {owner: {kind: f"{owner}{index}48b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
                 for index, kind in enumerate(("normal", "lost", "claimed", "done"), 1)}
         for owner in ("c", "d")}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def descriptors():
    rows = [{"name": t, "_meta": {"luch/availability": "AVAILABLE", "luch/enabled": True}}
            for t in TOOLS]
    for name in ("job_list", "job_cancel"):
        next(r for r in rows if r["name"] == name)["inputSchema"] = {
            "properties": {"view": {"type": "string", "enum": ["summary-v1"]}}}
    return rows


class FixtureCore:
    runs = {}
    tasks = {(owner, job_id): {"id": job_id, "tool": "device_list", "deviceId": "device-" + owner,
                              "state": "PENDING", "listingSource": "companion"}
             for owner, kinds in TASKS.items() for job_id in kinds.values()}
    link_error = None

    def __init__(self, url, token):
        assert token in ("fixture-core-a", "fixture-core-b", "fixture-core-c", "fixture-core-d")
        self.owner = token[-1]
        self.url = url

    def init(self):
        return None

    def tool_descriptors(self):
        return descriptors()

    def call(self, tool, args):
        owner = self.owner
        dev, thread = f"device-{owner}", f"thread-{owner}"
        print("FIXTURE_CORE_CALL " + json.dumps({"owner": owner, "tool": tool}), flush=True)
        if tool == "device_list":
            return {"ok": True, "devices": [{"deviceId": dev, "deviceName": "Fixture device", "online": True}]}
        if tool in ("chat_bridge_status", "chat_bridge_threads"):
            assert args == {"deviceId": dev}
            if tool == "chat_bridge_status":
                return {"ok": True, "deviceId": dev, "sendAvailable": True}
            return {"ok": True, "deviceId": dev, "threads": [
                {"provider": "chatgpt", "thread": thread, "ready": True}]}
        if tool == "chat_bridge_send":
            assert args["deviceId"] == dev and args["thread"] == thread and args["provider"] == "chatgpt"
            assert re.fullmatch(r"home:[a-f0-9]{32}", args["idempotencyKey"])
            job = str(uuid.uuid4())
            self.runs[(owner, job)] = (args["message"], 0)
            return {"ok": True, "accepted": True, "provider": "chatgpt", "thread": thread, "jobId": job}
        if tool == "chat_bridge_result":
            job = args["jobId"]
            if (owner, job) not in self.runs:
                return {"ok": False}
            message, reads = self.runs[(owner, job)]
            self.runs[(owner, job)] = (message, reads + 1)
            if reads == 0:
                return {"ok": True, "jobId": job, "done": False}
            reply = "Exact Home fixture answer: " + message
            return {"ok": True, "jobId": job, "done": True, "executionProven": True,
                    "result": {"provider": "chatgpt", "thread": thread,
                               "messageSha256": digest(message.encode()), "reply": reply},
                    "receiptSha256": digest(reply.encode())}
        if tool == "job_list":
            assert args == {"view": "summary-v1"}
            rows = ([{"id": FILES[owner], "tool": "files_read", "deviceId": dev,
                      "state": "DONE", "listingSource": "companion"}] if owner in FILES else
                    [dict(row) for (account, _), row in self.tasks.items() if account == owner])
            return {"ok": True, "partial": False,
                    "sources": {name: {"available": True, "partial": False}
                                for name in ("companion", "transport_router", "direct_agent_relay")},
                    "jobs": rows}
        if tool == "job_cancel":
            assert args == {"jobId": args["jobId"], "view": "summary-v1"}
            job_id = args["jobId"]
            row = self.tasks.get((owner, job_id))
            if row is None:
                return {"ok": False, "error": "job_not_found"}
            print("FIXTURE_CANCEL_ID " + json.dumps({"owner": owner, "jobId": job_id}), flush=True)
            # Deterministic task transitions at the actual Home dispatch boundary, never a real job.
            if row["state"] == "PENDING" and job_id == TASKS[owner]["claimed"]:
                row.update(state="CLAIMED", outcomeUnknown=True, retryAllowed=False)
            if row["state"] == "PENDING" and job_id == TASKS[owner]["done"]:
                row.update(state="DONE", error="")
            if row["state"] == "CLAIMED":
                return {"ok": False, "error": "job_already_claimed", "job": dict(row)}
            if row["state"] == "DONE":
                return {"ok": True, "alreadyDone": True, "job": dict(row)}
            assert row["state"] == "PENDING"
            row.update(state="DONE", error="CANCELLED_BY_USER")
            if job_id == TASKS[owner]["lost"]:
                raise self.link_error("synthetic receipt lost after atomic cancel")
            return {"ok": True, "cancelled": True, "job": dict(row)}
        if tool == "job_status":
            job = args["jobId"]
            if job != FILES.get(owner):
                return {"ok": False, "error": "job_not_found"}
            encoded = base64.b64encode(ARTIFACT).decode()
            payload = {"ok": True, "provider": "luch.files.v0.1", "operation": "read",
                       "result": {"path": "/fixture/Отчёт.bin", "truncated": False, "encoding": "base64",
                                  "data": encoded, "size": len(ARTIFACT), "sha256": digest(ARTIFACT)}}
            raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
            receipt = {"schema": "luch.core.native-result-bytes.v1", "jobId": job,
                       "executionSubject": f"fixture-subject-{owner}", "deviceId": dev,
                       "result": {"encoding": "utf8", "bytes": len(raw.encode()), "sha256": digest(raw.encode())},
                       "artifact": {"encoding": "base64-content", "bytes": len(ARTIFACT), "sha256": digest(ARTIFACT)}}
            return {"ok": True, "job": {"id": job, "tool": "files_read", "deviceId": dev,
                                        "state": "DONE", "error": "", "resultByteBinding": "VERIFIED",
                                        "resultByteReceipt": receipt,
                                        "result": {"isError": False, "content": [{"type": "text", "text": raw}],
                                                   "structuredContent": payload}}}
        raise AssertionError("Unexpected fixture tool")


def run(repo):
    app = repo / "home/app"
    sys.path.insert(0, str(app))
    spec = importlib.util.spec_from_file_location("exact_home_fixture", app / "server.py")
    home = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(home)
    core = home.account_core
    with tempfile.TemporaryDirectory(prefix="luch-mobile-home-fixture-") as tmp:
        home.DB = pathlib.Path(tmp) / "fixture.sqlite"
        core.CLIENT_ID = "11111111-2222-4333-8444-555555555555"
        core.mcp.MCP = FixtureCore
        FixtureCore.link_error = core.mcp.LinkError
        home.initialize()
        now = int(time.time())
        with home.connect_db() as db:
            for owner in ("a", "b", "c", "d"):
                uid, username = f"fixture-user-{owner}", f"fixture-{owner}"
                sid = digest((owner * 48).encode())
                db.execute("INSERT INTO users(id,username,salt,password_hash,created) VALUES(?,?,?,?,?)",
                           (uid, username, b"fixture", b"fixture", now))
                db.execute("INSERT INTO sessions(digest,user_id,csrf,created,expires) VALUES(?,?,?,?,?)",
                           (sid, uid, f"fixture-csrf-{owner}", now, now + 3600))
                subject = f"fixture-subject-{owner}"
                db.execute("INSERT INTO home_core_links(user_id,subject,generation,active) VALUES(?,?,1,1)", (uid, subject))
                core.sessions[(uid, sid)] = {"subject": subject, "generation": 1, "token": f"fixture-core-{owner}",
                    "expires": now + 3600, "catalog": {"observed_at": now,
                    "tools": [{"name": t, "available": True} for t in TOOLS]}}

        class EdgePrefix(home.Handler):
            def do_GET(self):
                if not self.path.startswith("/home/api/"):
                    return self.problem(404, "Fixture only")
                self.path = self.path.removeprefix("/home")
                return super().do_GET()

            def do_POST(self):
                if not self.path.startswith("/home/api/"):
                    return self.problem(404, "Fixture only")
                self.path = self.path.removeprefix("/home")
                return super().do_POST()

        with home.BoundedServer(("127.0.0.1", 0), EdgePrefix) as server:
            print(f"HOME_FIXTURE_URL=http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--home-checkout", type=pathlib.Path, required=True)
    run(parser.parse_args().home_checkout.resolve())
