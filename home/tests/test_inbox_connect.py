"""HTTP and session contract for Home's Inbox flow; no external accounts."""
import contextlib
import hashlib
import http.client
import io
import json
import pathlib
import secrets
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))
import server


class TestInboxHome(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(server, "DB", pathlib.Path(temp.name) / "home.db"))
        server.initialize()
        self.enterContext(patch.object(server.account_core, "sessions", {}))
        self.log = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.httpd = server.BoundedServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.client = self.enterContext(patch.object(server.account_core.mcp, "MCP"))
        self.client.return_value.rpc.side_effect = self.rpc
        self.rpc_calls = []
        self.states = {}
        self.account = self.make_account("owner")
        self.other = self.make_account("another")

    def make_account(self, uid):
        sid = secrets.token_urlsafe(32)
        digest = hashlib.sha256(sid.encode()).hexdigest()
        now = int(time.time())
        with server.connect_db() as c:
            c.execute("INSERT INTO users(id,username,salt,password_hash,created) VALUES(?,?,?,?,?)",
                      (uid, uid, b"fixture", b"fixture", now))
            c.execute("INSERT INTO sessions VALUES(?,?,?,?,?)", (digest, uid, "csrf", now, now + 600))
            c.execute("INSERT INTO home_core_links VALUES(?,?,1,1)", (uid, "sub-" + uid))
        server.account_core.sessions[(uid, digest)] = {"subject": "sub-" + uid, "generation": 1,
            "token": "private-core-bearer-" + uid, "expires": now + 600, "catalog": {}}
        return "luch_home_sid=" + sid

    def rpc(self, method, params):
        self.assertEqual(method, "luch/inbox/enrollment")
        self.rpc_calls.append(params)
        if params == {"action":"catalog"}:
            return {"ok": True, "services":[{"id":"avito", "name":"Avito","category":"marketplace",
                "description":{"ru":"Чаты","en":"Chats"},"origin":"https://avito.ru","path":"/oauth","status":"authorized"}]}
        if params.get("action")=="disconnect":
            return {"ok":True,"status":"disconnected","pending":0,"token":"private-upstream-value"}
        provider = params["provider"]
        if params["action"] == "finish":
            return {"ok": True, "token": "private-upstream-value"}
        state = secrets.token_urlsafe(32)
        self.states[provider] = state
        host, path = server.inbox_connect.PROVIDERS[provider]
        fields = {"client_id": "123456", "state": state, "response_type": "code",
                  "scope": ",".join(sorted(server.inbox_connect.SCOPES[provider]))}
        if provider == "instagram":
            fields["redirect_uri"] = server.PUBLIC_ORIGIN + "/home/api/inbox/instagram/callback"
        else:
            fields["pro_users_flow"] = "true"
        return {"ok": True, "authorize_url": "https://" + host + path + "?" + urlencode(fields),
                "token": "private-upstream-value"}

    def request(self, path, *, body=None, account=None, csrf="csrf", origin=None, method=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=3)
        headers = {"Origin": origin or server.PUBLIC_ORIGIN, "Cookie": account or "", "X-LUCH-CSRF": csrf,
                   "Content-Type": "application/json"}
        conn.request(method or ("POST" if body is not None else "GET"), path,
                     body=json.dumps(body).encode() if body is not None else None, headers=headers)
        response = conn.getresponse()
        data = response.read()
        result = response.status, dict(response.getheaders()), json.loads(data) if data else None
        conn.close()
        return result

    def start(self, provider):
        result = self.request(f"/api/inbox/{provider}/start", body={"lang": "ru"}, account=self.account)
        self.assertEqual(result[0], 200)
        self.assertEqual(set(result[2]), {"ok", "authorize_url"})
        return self.states[provider]

    def test_directory_core_link_returns_to_inbox_and_refetches_real_catalog(self):
        core = server.account_core
        core.sessions.clear()
        self.enterContext(patch.object(core, "pending", {}))
        self.enterContext(patch.object(core, "configured", return_value=True))
        self.enterContext(patch.object(core, "_exchange", return_value=("sub-owner", "fixture-token", time.time()+600)))
        self.enterContext(patch.object(core, "_discover", return_value=(None, {"tools":[]}, [])))
        self.assertEqual(self.request("/api/integrations", account=self.account)[2]["inbox_state"], "unlinked")
        self.assertEqual(self.rpc_calls, [])
        path = "/api/core/link"
        data = {"return_to":"integrations","lang":"ru"}
        self.assertEqual(self.request(path, account=self.account, body=data, csrf="wrong")[0], 403)
        self.assertEqual(self.request(path, account=self.account, body={**data,"return_to":"https://example.org"})[0], 400)
        with self.subTest("cancel"):
            start = self.request(path, account=self.account, body=data)[2]
            state = parse_qs(urlsplit(start["authorization_url"]).query)["state"][0]
            canceled = self.request("/api/core/callback?"+urlencode({"state":state,"error":"access_denied"}), account=self.account)
            self.assertEqual(canceled[1]["Location"], "/home/?core=not-connected&directory=integrations&lang=ru#permissions")
            self.assertEqual(self.request("/api/integrations", account=self.account)[2]["inbox_state"], "unlinked")
        start = self.request(path, account=self.account, body={**data,"lang":"en"})[2]
        state = parse_qs(urlsplit(start["authorization_url"]).query)["state"][0]
        callback = "/api/core/callback?"+urlencode({"state":state,"code":"fixture-code"})
        self.assertEqual(self.request(callback, account=self.other)[1]["Location"], "/home/?core=not-connected#assistants")
        self.assertEqual(self.request(callback, account=self.account)[1]["Location"], "/home/?core=linked&directory=integrations&lang=en#permissions")
        view = self.request("/api/integrations", account=self.account)[2]
        self.assertEqual(view["inbox_state"], "available")
        self.assertEqual(view["services"][0]["id"], "avito")
        self.assertEqual(self.rpc_calls, [{"action":"catalog"}])

    def test_both_providers_have_bound_callback_and_real_result_projection(self):
        for p in ("avito", "instagram"):
            with self.subTest(p=p):
                state = self.start(p)
                path = f"/api/inbox/{p}/callback?" + urlencode({"state": state, "code": "private-fixture-code"})
                wrong = self.request(path, account=self.other)
                self.assertIn("inbox=invalid", wrong[1]["Location"])
                self.assertEqual(self.request(path, account=self.account, method="HEAD")[0], 405)
                status, headers, data = self.request(path, account=self.account)
                self.assertEqual((status, data), (303, None))
                self.assertEqual(headers["Location"], f"/home/?lang=ru&inbox={p}#permissions")
                self.assertEqual(headers["Cache-Control"], "no-store")
                self.assertEqual(headers["Referrer-Policy"], "no-referrer")
                self.assertEqual(self.rpc_calls[-1], {"action": "finish", "provider": p, "code": "private-fixture-code", "state": state})
                self.assertEqual(self.request(f"/api/inbox/{p}/result", account=self.account)[2], {"ok": True, "status": "authorized"})
                self.assertEqual(self.request(f"/api/inbox/{p}/result", account=self.other)[2]["status"], "unknown")
                self.assertIn("inbox=invalid", self.request(path, account=self.account)[1]["Location"])
                self.assertNotIn(state, self.log.getvalue())
        self.assertTrue(all(args.args == (server.account_core.mcp.ENDPOINTS["public"], "private-core-bearer-owner")
                            for args in self.client.call_args_list))
        self.assertEqual(self.client.return_value.init.call_count, 4)
        self.assertNotIn("private-", self.log.getvalue())

    def test_catalog_uses_current_account_and_never_grants_access(self):
        self.assertEqual(self.request("/api/integrations")[0],401)
        self.assertEqual(self.request("/api/integrations",account=self.account,method="HEAD")[0],405)
        data=self.request("/api/integrations",account=self.account)
        self.assertEqual(data[0],200)
        self.assertEqual(data[2]["services"][0]["status"],"authorized")
        surfaces = {row["id"]: row for row in data[2]["services"][1:]}
        self.assertEqual(set(surfaces), {"getcourse", "google", "telegram"})
        self.assertTrue(all(row["status"] == "managed" and row["can_connect"] is False
                            for row in surfaces.values()))
        self.assertEqual(data[2]["inbox_state"], "available")
        self.assertEqual(self.rpc_calls,[{"action":"catalog"}])
        self.assertNotIn("private-",json.dumps(data))

    def test_existing_integrations_available_before_core_link_and_during_inbox_outage(self):
        with server.connect_db() as c:
            c.execute("UPDATE home_core_links SET active=0 WHERE user_id='another'")
        status, _, result = self.request("/api/integrations", account=self.other)
        self.assertEqual((status, result["inbox_state"]), (200, "unlinked"))
        self.assertEqual([s["id"] for s in result["services"]], ["getcourse", "google", "telegram"])
        self.client.assert_not_called()
        self.client.return_value.rpc.side_effect = server.account_core.mcp.LinkError("offline")
        status, _, result = self.request("/api/integrations", account=self.account)
        self.assertEqual((status, result["inbox_state"]), (200, "unavailable"))
        self.assertTrue(all(s["status"] == "managed" for s in result["services"]))

    def test_directory_keeps_new_core_provider_and_discards_stale_catalog(self):
        self.client.return_value.rpc.side_effect = None
        telegram = {"id": "telegram", "status": "authorized"}
        self.client.return_value.rpc.return_value = {"ok": True, "services": [telegram]}
        data = self.request("/api/integrations", account=self.account)[2]["services"]
        self.assertEqual([s for s in data if s["id"] == "telegram"], [telegram])
        def unlink_on_response(method, params):
            with server.connect_db() as c:
                c.execute("UPDATE home_core_links SET active=0 WHERE user_id='owner'")
            raise server.account_core.mcp.LinkError("lost link")
        self.client.return_value.rpc.side_effect = unlink_on_response
        status, _, result = self.request("/api/integrations", account=self.account)
        self.assertEqual((status, result["error"]), (409, "home_core_changed"))

    def test_disconnect_current_session_and_csrf(self):
        path="/api/integrations/disconnect"
        data={"connection_id":"fixture-connection"}
        self.assertEqual(self.request(path,body=data)[0],401)
        self.assertEqual(self.request(path,body=data,account=self.account,csrf="wrong")[0],403)
        self.assertEqual(self.request(path,body=data,account=self.account,origin="https://other.test")[0],403)
        self.assertEqual(self.request(path,body={**data,"subject":"other"},account=self.account)[0],400)
        self.client.assert_not_called()
        status,_,result=self.request(path,body=data,account=self.account)
        self.assertEqual((status,result),(200,{"ok":True,"status":"disconnected","pending":0}))
        self.assertEqual(self.rpc_calls,[{"action":"disconnect",**data}])

    def test_explicit_denial_and_malformed_callback(self):
        start = self.start("avito")
        path = "/api/inbox/avito/callback?" + urlencode({"state": start, "error": "access_denied"})
        self.assertEqual(self.request(path, account=self.account)[0], 303)
        self.assertEqual(self.request("/api/inbox/avito/result", account=self.account)[2]["status"], "cancelled")
        state = self.start("instagram")
        path = "/api/inbox/instagram/callback?" + urlencode({"state": state}) + "&code=a&code=b"
        self.assertEqual(self.request(path, account=self.account)[0], 303)
        self.assertEqual(self.request("/api/inbox/instagram/result", account=self.account)[2]["status"], "failed")
        self.assertEqual([p["action"] for p in self.rpc_calls], ["start", "start"])

    def test_start_requires_csrf_same_origin_and_current_binding(self):
        path = "/api/inbox/instagram/start"
        self.assertEqual(self.request(path, body={})[0], 401)
        self.assertEqual(self.request(path, body={}, account=self.account, csrf="wrong")[0], 403)
        self.assertEqual(self.request(path, body={}, account=self.account, origin="https://other.test")[0], 403)
        self.assertEqual(self.request(path, body={"subject": "other"}, account=self.account)[0], 400)
        with server.connect_db() as c:
            c.execute("UPDATE home_core_links SET active=0 WHERE user_id='owner'")
        self.assertEqual(self.request(path, body={}, account=self.account)[0], 403)
        self.client.assert_not_called()

    def test_unexpected_authorization_target_is_not_returned(self):
        self.client.return_value.rpc.side_effect = None
        self.client.return_value.rpc.return_value = {"ok": True, "authorize_url": "https://third-party.test/leak?code=fixture"}
        result = self.request("/api/inbox/instagram/start", body={}, account=self.account)
        self.assertEqual(result[0], 502)
        self.assertNotIn("authorize_url", result[2])

    def test_unconfigured_provider_explained_and_extra_permissions_rejected(self):
        self.client.return_value.rpc.side_effect = None
        self.client.return_value.rpc.return_value = {"ok": False, "error": "provider_enrollment_unconfigured"}
        code, _, body = self.request("/api/inbox/avito/start", body={}, account=self.account)
        self.assertEqual((code, body["error"]), (503, "provider_enrollment_unconfigured"))
        original = self.rpc("luch/inbox/enrollment", {"action": "start", "provider": "avito"})["authorize_url"]
        for altered in (original.replace("&scope=", "&scope=messenger%3Awrite%2C"), original.replace("pro_users_flow=true", "pro_users_flow=false"),
                        original.replace("client_id=123456", "client_id="), original + "&code=private-fixture-code"):
            with self.subTest(url=altered):
                self.client.return_value.rpc.return_value = {"ok": True, "authorize_url": altered}
                self.assertEqual(self.request("/api/inbox/avito/start", body={}, account=self.account)[0], 502)


if __name__ == "__main__":
    unittest.main()
