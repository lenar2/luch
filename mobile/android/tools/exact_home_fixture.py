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
    "e": "e348b9b6-bb07-4d58-ae8a-5e378c7cc2e6",
    "f": "f348b9b6-bb07-4d58-ae8a-5e378c7cc2e6",
}
SAMPLES = json.loads((pathlib.Path(__file__).resolve().parents[2] / "contracts/artifacts-v6-fixture.json").read_text())["artifacts"]
M6_FILES = {owner: {f"{owner}{row['index']}48b9b6-bb07-4d58-ae8a-5e378c7cc2e6":
                    (row["filename"], base64.b64decode(row["base64"], validate=True)) for row in SAMPLES}
            for owner in "78"}
ARTIFACT = b"\x00exact Home fixture file\n\xff"
TOOLS = ("device_list", "chat_bridge_status", "chat_bridge_threads", "chat_bridge_send",
         "chat_bridge_result", "job_status", "job_list", "job_cancel")
TASKS = {owner: {kind: f"{owner}{index}48b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
                 for index, kind in enumerate(("normal", "lost", "claimed", "done"), 1)}
         for owner in ("c", "d")}

# M24 is opt-in synthetic test data on the unchanged Home HTTP/SQLite handlers.
# Distinct request/carrier/native UUIDs, no chat submission or cancellation at all.
M24_RID = {owner: {kind: owner * 31 + digit for kind, digit in
                  (("pending", "1"), ("admitting", "2"), ("first", "3"), ("second", "4"))}
           for owner in ("a", "b")}
M24_CARRIER = {owner: {kind: f"{owner}{digit}68b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
                      for kind, digit in (("pending", "1"), ("first", "3"), ("second", "4"))}
               for owner in ("a", "b")}
M24_NATIVE = {owner: {"waiting": f"{owner}968b9b6-bb07-4d58-ae8a-5e378c7cc2e6",
                     "done": f"{owner}868b9b6-bb07-4d58-ae8a-5e378c7cc2e6"}
              for owner in ("a", "b")}
# M25: a stable set larger than the recent-20 window, with independently
# owned original requests. Nothing here submits a message or creates a job.
M25_COUNT = 26


def m25_id(owner, index):
    return f"{owner}{index:031x}"


def m25_carrier(owner, index):
    return f"{owner}5f00000-bb07-4d58-ae8a-{index:012x}"


class M25RateClock:
    """Only this loopback test models user refreshes separated by 61 seconds.
    Preserve the actual Home limiter's counters, keys, 24/60 thresholds and
    POST handlers. No production clock, headers, session expiry or limit changes."""
    offset = 0

    def monotonic(self):
        return time.monotonic() + self.offset

    def advance_refresh(self):
        self.offset += 61
        print(f"FIXTURE_M25_ELAPSED simulated user refresh interval; monotonic offset={self.offset}", flush=True)

    def __getattr__(self, name):
        return getattr(time, name)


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
    e_lists = 0
    seven_lists = 0
    tasks = {(owner, job_id): {"id": job_id, "tool": "device_list", "deviceId": "device-" + owner,
                              "state": "PENDING", "listingSource": "companion"}
             for owner, kinds in TASKS.items() for job_id in kinds.values()}
    link_error = None
    m24_mode = None
    m24_connect = None
    m24_rollover = False

    def __init__(self, url, token):
        assert token in tuple("fixture-core-" + owner for owner in "abcdef789012")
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
        if self.m24_mode and tool in ("chat_bridge_send", "job_cancel"):
            raise AssertionError("M24 is readback-only")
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
            if self.m24_mode in ("fairness", "coincident"):
                # Previously admitted, still unfinished. Repeated reads must not
                # accidentally remove the prefix and hide rotation starvation.
                return {"ok": True, "jobId": job, "done": False}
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
            if self.m24_mode and owner in M24_NATIVE:
                rows = [{"id": job_id, "tool": "device_list", "deviceId": dev,
                         "state": "PENDING" if kind == "waiting" else "DONE",
                         "listingSource": "companion"} for kind, job_id in M24_NATIVE[owner].items()]
            if self.m24_mode == "identity" and owner == "a" and not self.__class__.m24_rollover:
                # The actual first history read preceded this actual owned job-list read.
                # Twenty newer synthetic rows represent other-device history, not a Send.
                with self.__class__.m24_connect() as db:
                    now = int(time.time())
                    for idx in range(20):
                        rid = f"3{idx:031x}"
                        reply = f"M24 newer saved row {idx}"
                        db.execute("""INSERT INTO home_core_chat(user_id,id,subject,device,provider,thread,message,state,created,job_id,reply,receipt)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                            ("fixture-user-a", rid, "fixture-subject-a", "device-a", "chatgpt", "thread-a",
                             f"M24 newer fixture {idx}", "done", now + 100 + idx,
                             f"3848b9b6-bb07-4d58-ae8a-{idx:012x}", reply, digest(reply.encode())))
                self.__class__.m24_rollover = True
                print("FIXTURE_M24_ROLLOVER 20 newer owned SQLite rows; original rows retained", flush=True)
            if owner == "e":
                # External synthetic executor: first observed running, then completed, then absent
                # from recent list. The original verified result remains under the same UUID.
                self.__class__.e_lists += 1
                if self.e_lists == 1: rows[0]["state"] = "CLAIMED"
                elif self.e_lists > 2: rows = []
            if owner in M6_FILES:
                rows = [{"id": job, "tool": "files_read", "deviceId": dev,
                         "state": "DONE", "listingSource": "companion"} for job in M6_FILES[owner]]
                if owner == "7":
                    self.__class__.seven_lists += 1
                    if self.seven_lists > 1: rows = [] # older verified identities remain directly readable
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
            sample = M6_FILES.get(owner, {}).get(job)
            if sample is None and (job != FILES.get(owner) or owner == "e" and self.e_lists < 2):
                return {"ok": False, "error": "job_not_found"}
            name, content = sample if sample is not None else ("Отчёт.bin", ARTIFACT)
            encoded = base64.b64encode(content).decode()
            payload = {"ok": True, "provider": "luch.files.v0.1", "operation": "read",
                       "result": {"path": "/fixture/" + name, "truncated": False, "encoding": "base64",
                                  "data": encoded, "size": len(content), "sha256": digest(content)}}
            raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
            receipt = {"schema": "luch.core.native-result-bytes.v1", "jobId": job,
                       "executionSubject": f"fixture-subject-{owner}", "deviceId": dev,
                       "result": {"encoding": "utf8", "bytes": len(raw.encode()), "sha256": digest(raw.encode())},
                       "artifact": {"encoding": "base64-content", "bytes": len(content), "sha256": digest(content)}}
            return {"ok": True, "job": {"id": job, "tool": "files_read", "deviceId": dev,
                                        "state": "DONE", "error": "", "resultByteBinding": "VERIFIED",
                                        "resultByteReceipt": receipt,
                                        "result": {"isError": False, "content": [{"type": "text", "text": raw}],
                                                   "structuredContent": payload}}}
        raise AssertionError("Unexpected fixture tool")


def run(repo, m24_mode=None):
    app = repo / "home/app"
    sys.path.insert(0, str(app))
    spec = importlib.util.spec_from_file_location("exact_home_fixture", app / "server.py")
    home = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(home)
    core = home.account_core
    m25_clock = M25RateClock() if m24_mode in ("fairness", "coincident") else None
    if m25_clock is not None:
        # Rate windows still expire through existing limited(), not by clearing
        # buckets or substituting another API. Native hard timeout is separately
        # driven by the actual Android looper in the host test.
        home.time = m25_clock
    with tempfile.TemporaryDirectory(prefix="luch-mobile-home-fixture-") as tmp:
        home.DB = pathlib.Path(tmp) / "fixture.sqlite"
        core.CLIENT_ID = "11111111-2222-4333-8444-555555555555"
        core.mcp.MCP = FixtureCore
        FixtureCore.link_error = core.mcp.LinkError
        FixtureCore.m24_mode = m24_mode
        FixtureCore.m24_connect = home.connect_db
        FixtureCore.m24_rollover = False
        home.initialize()
        now = int(time.time())
        with home.connect_db() as db:
            for owner in "abcdef789012":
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
            # M5's previously saved reply is deliberately older than Home's 20-row recent list.
            # Seed the original schema, not a new endpoint, and perform zero provider/model sends.
            for idx in range(21):
                rid = "e" * 32 if idx == 0 else f"{idx:032x}"
                carrier = "e648b9b6-bb07-4d58-ae8a-5e378c7cc2e6" if idx == 0 else str(uuid.uuid4())
                reply = "Saved exact Home M5 reply" if idx == 0 else f"Other synthetic reply {idx}"
                db.execute("""INSERT INTO home_core_chat(user_id,id,subject,device,provider,thread,message,state,created,job_id,reply,receipt)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", ("fixture-user-e", rid, "fixture-subject-e", "device-e", "chatgpt",
                    "thread-e", "Previously saved synthetic message", "done", now + idx, carrier, reply, digest(reply.encode())))
            # M7: an older saved answer and twenty more terminal answers, all seeded under an
            # independent synthetic owner, so no execution is needed to exercise exact read-aloud.
            for idx in range(21):
                rid = "9" * 32 if idx == 0 else f"C{idx:031x}".lower()
                carrier = "9648b9b6-bb07-4d58-ae8a-5e378c7cc2e6" if idx == 0 else str(uuid.uuid4())
                reply = "Сохранённый точный ответ M7 🌿\nExact saved answer." if idx == 0 else f"M7 recent saved reply {idx}"
                db.execute("""INSERT INTO home_core_chat(user_id,id,subject,device,provider,thread,message,state,created,job_id,reply,receipt)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", ("fixture-user-9", rid, "fixture-subject-9", "device-9", "chatgpt",
                    "thread-9", "Previously saved synthetic message", "done", now + idx, carrier, reply, digest(reply.encode())))
            if m24_mode in ("callbacks", "identity"):
                for owner in "ab":
                    kinds = ("first", "second") + (("pending", "admitting") if m24_mode == "identity" and owner == "a" else ())
                    for idx, kind in enumerate(kinds):
                        rid = M24_RID[owner][kind]
                        carrier = M24_CARRIER[owner].get(kind)
                        message = f"M24 {owner} {kind} original"
                        state = "pending" if kind == "pending" else "admitting" if kind == "admitting" else "done"
                        reply = f"M24 {owner} {kind} verified saved answer" if state == "done" else None
                        db.execute("""INSERT INTO home_core_chat(user_id,id,subject,device,provider,thread,message,state,created,job_id,reply,receipt)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (f"fixture-user-{owner}", rid, f"fixture-subject-{owner}", f"device-{owner}",
                             "chatgpt", f"thread-{owner}", message, state, now + idx, carrier, reply,
                             digest(reply.encode()) if reply else None))
                        if kind == "pending":
                            FixtureCore.runs[(owner, carrier)] = (message, 0)
            if m24_mode in ("fairness", "coincident"):
                for owner in "ab":
                    uid, subject = f"fixture-user-{owner}", f"fixture-subject-{owner}"
                    for idx in range(1, M25_COUNT + 1):
                        rid = m25_id(owner, idx)
                        state = "done" if idx in (22, 26) else "admitting" if idx % 2 else "pending"
                        carrier = None if state == "admitting" else m25_carrier(owner, idx)
                        message = f"M25 {owner} original {idx}"
                        reply = f"M25 {owner} verified original {idx}" if state == "done" else None
                        created = now - 1000 + (22 if m24_mode == "coincident" and idx == 26 else idx)
                        db.execute("""INSERT INTO home_core_chat(user_id,id,subject,device,provider,thread,message,state,created,job_id,reply,receipt)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (uid, rid, subject, f"device-{owner}", "chatgpt", f"thread-{owner}",
                            message, state, created, carrier, reply, digest(reply.encode()) if reply else None))
                        if state == "pending":
                            FixtureCore.runs[(owner, carrier)] = (message, 0)
                    for idx in range(1, 21):
                        reply = f"M25 {owner} recent saved row {idx}"
                        db.execute("""INSERT INTO home_core_chat(user_id,id,subject,device,provider,thread,message,state,created,job_id,reply,receipt)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (uid, m25_id(owner, 100 + idx), subject, f"device-{owner}", "chatgpt", f"thread-{owner}",
                             f"M25 {owner} newer {idx}", "done", now + idx, m25_carrier(owner,100 + idx),
                             reply, digest(reply.encode())))
                print("FIXTURE_M25_SEEDED 26 prior owned rows and 20 newer per A/B; no submit", flush=True)
                if m24_mode == "coincident":
                    print("FIXTURE_M27_SEEDED originals 22 and 26 with identical created timestamp", flush=True)

        class EdgePrefix(home.Handler):
            def do_GET(self):
                if not self.path.startswith("/home/api/"):
                    return self.problem(404, "Fixture only")
                if m25_clock is not None and self.path == "/home/api/core/chats":
                    m25_clock.advance_refresh()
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
    parser.add_argument("--m24-mode", choices=("callbacks", "identity", "fairness", "coincident"))
    args = parser.parse_args()
    run(args.home_checkout.resolve(), args.m24_mode)
