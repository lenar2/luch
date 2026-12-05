"""One real Home + pinned SDK HTTP run per version on an isolated fixture."""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import sys
import threading
import unittest

from test_studio_private_install import HOME, P
import test_studio_private_install as home_fixture

# Only this isolated process can call the result writer; the Home API still cannot.
sys.path[:0] = [str(HOME / x) for x in ("frontend", "tests/fixtures", "app")]
import developer_studio as studio
from luch_core_sdk import LuchCore
from release_notes import exact_notes_bytes, index_notes
from studio_private_result import record_isolated

DOC = "## Release 2026.12\nNew feature.\n## Release 2026.11\nFixed issue."
DEVICE, FILE, TOKEN = "dev_p029_delta", "/synthetic/releases.md", "local-fixture-only"


class Lifecycle(unittest.TestCase):
    def test_selected_version_runs_and_history_survives_rollback(self):
        # Use the same real Home HTTP/SQLite harness without inheriting its test methods.
        home = home_fixture.InstallHttpTests()
        self.addCleanup(home.doCleanups)
        home.setUp()
        sdk = HOME / "frontend/luch_core_sdk.py"
        self.assertEqual(hashlib.sha256(sdk.read_bytes()).hexdigest(), studio.SDK_SHA256)
        inv1 = home.issue()
        one = home.install(inv1)[1]["install"]
        revision1 = one["draft_revision"]

        def configured(description):
            data = {k:v for k,v in home.data.items() if k != "intent_key"} | {"id": home.app, "description": description}
            self.assertEqual(home.req("/api/studio/configure", data, home.dev)[0], 200)
            home.revision = home.req("/api/studio", who=home.dev)[1]["apps"][0]["draft_revision"]
            return home.revision

        rev2 = configured("Private test · Release Notes 2.0.0")
        self.assertEqual(configured(home.data["description"]), revision1)
        # Exact closed release registry, never a request parameter or an arbitrary description.
        versions = {revision1: "1.0.0", rev2: "2.0.0"}
        seen = []

        class Provider(BaseHTTPRequestHandler):
            def log_message(self, *_): pass

            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append(req["method"])
                if self.headers.get("Authorization") != "Bearer "+TOKEN:
                    self.send_error(403)
                    return
                if req["method"] == "tools/list":
                    result = {"tools": [{"name": "files_read"}]}
                elif req["method"] == "tools/call" and req.get("params") == {
                    "name":"files_read","arguments":{"deviceId":DEVICE,"path":FILE,"operation":"read"}
                }:
                    raw = DOC.encode("utf-8")
                    result = {"structuredContent": {"ok": True, "provider": "luch.files.v0.1",
                        "operation": "read", "result": {"path": FILE, "size": len(raw), "encoding": "utf8",
                        "sha256": hashlib.sha256(raw).hexdigest(), "truncated": False, "data": DOC}}}
                else:
                    self.send_error(403)
                    return
                body = json.dumps({"jsonrpc":"2.0", "id":req["id"], "result": result}).encode()
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.end_headers()
                self.wfile.write(body)

        provider = ThreadingHTTPServer(("127.0.0.1",0), Provider)
        th = threading.Thread(target=provider.serve_forever, kwargs={"poll_interval":.01}, daemon=True)
        th.start()
        self.addCleanup(provider.server_close)
        self.addCleanup(th.join, 2)
        self.addCleanup(provider.shutdown)
        core = LuchCore("http://127.0.0.1:"+str(provider.server_port)+"/mcp", TOKEN)

        def handoff(c, uid, ident):
            return studio.studio_install._handoff(c,uid,ident,studio.draft_revision,studio.studio_oauth.export,studio.sdk_config)

        def run(row, run_id):
            ident = row["id"]
            st, active, _ = home.req(P+"handoff", {"id":ident}, home.buyer)
            self.assertEqual(st,200)
            report = index_notes(core, version=versions[active["configuration_revision"]], device=DEVICE, file=FILE)
            digest = hashlib.sha256(DOC.encode()).hexdigest()
            self.assertEqual(report["document_sha256"], digest)
            with sqlite3.connect(home.db) as c:
                c.row_factory = sqlite3.Row
                uid = c.execute("SELECT id FROM users WHERE username='clientone'").fetchone()[0]
                args=dict(install_handoff=active,uid=uid,run_id=run_id,
                    sdk_result={"status":"EXPECTED_RESULT_MATCH","app_id":home.app,"sha256":digest,"bytes":len(DOC.encode())},
                    exact_handoff=handoff)
                with self.assertRaisesRegex(ValueError,"unverified_reference_report"):
                    record_isolated(c,**args,release_notes=report|{"document_sha256":"0"*64})
                with self.assertRaisesRegex(ValueError,"unexpected_reference_report"):
                    record_isolated(c,**args,release_notes=report|{"raw_file":DOC})
                if "latest_release" in report:
                    with self.assertRaisesRegex(ValueError,"invalid_reference_heading"):
                        record_isolated(c,**args,release_notes=report|{"latest_release":"Unexpected heading"})
                self.assertTrue(record_isolated(c,**args,release_notes=report))
                self.assertFalse(record_isolated(c,**args,release_notes=report))
            return report

        def swap(description, previous):
            rev = configured(description)
            st, invite, _ = home.share(home.code())
            self.assertEqual(st, 201)
            token = invite["invite"]
            st, out, _ = home.req(P+"install", {"invite":token,"confirmed":True,"replace_install_id":previous["id"]}, home.buyer)
            self.assertEqual(st,201)
            self.assertEqual(out["install"]["draft_revision"],rev)
            return out["install"]

        a = run(one, "1"*32)
        two = swap("Private test · Release Notes 2.0.0", one)
        self.assertEqual(seen.count("tools/call"), 1)
        b = run(two, "2"*32)
        # One additional SDK read has already completed, but its projection arrives
        # after rollback. It must not be assigned to either revision.
        st, held, _ = home.req(P+"handoff", {"id":two["id"]}, home.buyer)
        self.assertEqual(st, 200)
        late_report = index_notes(core, version=versions[held["configuration_revision"]], device=DEVICE, file=FILE)
        restored = swap(home.data["description"], two)
        self.assertEqual(seen.count("tools/call"), 3)
        with sqlite3.connect(home.db) as c:
            c.row_factory = sqlite3.Row
            uid = c.execute("SELECT id FROM users WHERE username='clientone'").fetchone()[0]
            args = dict(install_handoff=held, uid=uid, run_id="4"*32,
                        sdk_result={"status":"EXPECTED_RESULT_MATCH","app_id":home.app,
                                    "sha256":late_report["document_sha256"],"bytes":len(DOC.encode())},
                        exact_handoff=handoff, release_notes=late_report)
            with self.assertRaisesRegex(ValueError,"install_changed_or_not_owned"):
                record_isolated(c, **args)
            self.assertIsNone(c.execute("SELECT 1 FROM studio_private_results WHERE run_id=?", ("4"*32,)).fetchone())
        self.assertEqual(run(restored, "3"*32), a)
        self.assertEqual(b["latest_release"], "Release 2026.12")
        self.assertNotIn("latest_release", a)
        self.assertEqual(seen, ["tools/list", "tools/call"]*4)
        self.assertEqual(home.req(P+"handoff", {"id":two["id"]}, home.buyer)[0],404)
        data = home.req(P+"installs",who=home.buyer)[1]["installs"]
        receipts = {r["id"]:r["last_test_result"] for r in data}
        self.assertEqual(receipts[two["id"]]["release_notes"]["latest_release"],"Release 2026.12")
        self.assertEqual(receipts[restored["id"]]["run_id"],"3"*32)
        self.assertEqual(receipts[one["id"]]["run_id"],"1"*32)
        self.assertNotIn(DOC,json.dumps(data))
        self.assertNotIn(TOKEN,json.dumps(data))
        self.assertEqual(home.req(P+"installs",who=home.other)[1]["installs"],[])

    def test_reference_app_accepts_only_exact_native_result(self):
        raw = DOC.encode("utf-8")
        data = {"path": FILE, "size": len(raw), "encoding": "utf8", "data": DOC,
                "sha256": hashlib.sha256(raw).hexdigest(), "truncated": False}
        envelope = {"ok": True, "provider": "luch.files.v0.1", "operation": "read", "result": data}
        self.assertEqual(exact_notes_bytes(envelope,FILE), raw)
        self.assertEqual(exact_notes_bytes(envelope|{"result":data|{"encoding":"base64",
                         "data":base64.b64encode(raw).decode("ascii")}},FILE), raw)
        self.assertRaises(ValueError,exact_notes_bytes,{"data":DOC},FILE)
        for override in ({"path": "/synthetic/other.md"},{"sha256":"0"*64},{"truncated":True},
                         {"size":32769},{"size":True},{"encoding":"base64","data":"?"*len(raw)}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                exact_notes_bytes(envelope|{"result":data|override},FILE)

    def test_latest_receipt_is_commit_order_not_wall_clock_or_random_id(self):
        from unittest.mock import patch
        home = home_fixture.InstallHttpTests()
        self.addCleanup(home.doCleanups)
        home.setUp()
        install = home.install(home.issue())[1]["install"]["id"]
        state, handoff, _ = home.req(P+"handoff", {"id": install}, home.buyer)
        self.assertEqual(state, 200)
        def exact(c, uid, ident):
            return studio.studio_install._handoff(c, uid, ident, studio.draft_revision,
                studio.studio_oauth.export, studio.sdk_config)
        def record(run, when, size):
            with sqlite3.connect(home.db) as c:
                c.row_factory = sqlite3.Row
                uid = c.execute("SELECT id FROM users WHERE username='clientone'").fetchone()[0]
                with patch("studio_private_result.time", type("Clock", (), {"time": staticmethod(lambda: when)})):
                    return record_isolated(c, install_handoff=handoff, uid=uid, run_id=run*32,
                        sdk_result={"status": "EXPECTED_RESULT_MATCH", "app_id": home.app,
                                    "bytes": size, "sha256": run*64}, exact_handoff=exact)
        def latest():
            return home.req(P+"installs", who=home.buyer)[1]["installs"][0]["last_test_result"]
        self.assertTrue(record("f", 200, 1))
        self.assertTrue(record("1", 200, 2))
        self.assertEqual((latest()["run_id"],latest()["bytes"]), ("1"*32,2))
        # Simulate the old on-disk schema and rerun its real initialization.
        # Neither reinitialization nor VACUUM may reselect an earlier receipt.
        from studio_private_result import initialize
        with sqlite3.connect(home.db) as c:
            c.execute("DROP INDEX studio_private_results_order")
            c.execute("ALTER TABLE studio_private_results DROP COLUMN commit_order")
            initialize(c)
            initialize(c)
        with sqlite3.connect(home.db) as c:
            c.execute("VACUUM")
        self.assertEqual(latest()["run_id"], "1"*32)
        self.assertTrue(record("2", 190, 3))
        self.assertFalse(record("f", 210, 1))
        self.assertEqual((latest()["run_id"],latest()["bytes"]), ("2"*32,3))
        self.assertEqual(home.req(P+"installs",who=home.other)[1]["installs"],[])


if __name__ == "__main__":
    unittest.main()
