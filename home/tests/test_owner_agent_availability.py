"""Regression: local capability availability is not a live Agent001 reply.
Real HTTP, real SQLite and a real temporary Unix socket; synthetic providers only.
"""
import importlib.util, json, pathlib, socket, tempfile, threading, time
import urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler
from socketserver import UnixStreamServer

spec = importlib.util.spec_from_file_location("home", pathlib.Path(__file__).resolve().parents[1] / "app/server.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

with tempfile.TemporaryDirectory() as directory:
    m.DB = pathlib.Path(directory) / "home.sqlite"
    m.initialize()
    server = m.BoundedServer(("127.0.0.1", 0), m.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root = "http://127.0.0.1:" + str(server.server_address[1])
    sock = socket.socket(socket.AF_UNIX)
    m.agent.SOCKET = str(pathlib.Path(directory) / "bridge.sock")
    sock.bind(m.agent.SOCKET)
    sock.listen()
    m.agent.KEY = "test-only-key-" * 4

    def call(path, data=None, session=None, csrf=None):
        headers = {"Origin": m.PUBLIC_ORIGIN, "Sec-Fetch-Site": "same-origin", "Content-Type": "application/json"}
        if session:
            headers["Cookie"] = session
        if csrf:
            headers["X-LUCH-CSRF"] = csrf
        req = urllib.request.Request(root + "/api/" + path, data=None if data is None else json.dumps(data).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=8) as res:
                return res.status, json.loads(res.read()), res.headers.get("Set-Cookie", "")
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read()), ""

    def user(name):
        data = {"username": name, "password": "Test-only-strong-password-123"}
        assert call("register", dict(data, accepted_terms=True))[0] == 200
        code, _, cookie = call("login", data)
        assert code == 200
        session = cookie.split(";")[0]
        return session, call("state", session=session)[1]["csrf"]

    try:
        owner, csrf = user("owneragent")
        other, other_csrf = user("otheragent")
        with m.connect_db() as c:
            m.agent.OWNER = c.execute("SELECT id FROM users WHERE username='owneragent'").fetchone()[0]
        def view():
            return call("agent", session=owner)[1]
        def post(path, data):
            return call("agent/" + path, data, owner, csrf)
        # A listening socket + key do not prove a provider can verify replies.
        assert not view()["configured"], "socket-only setup falsely enables the chat"
        assert not view()["status_configured"]
        assert post("grant", {"consent": True})[0] == 503
        class StatusClient:
            calls = 0
            owner_id = "wrong-owner"
            def call_tool(self, name, args):
                assert name == "chat_bridge_status" and args == {}
                self.calls += 1
                return {"ok": True, "routes": [{"url": m.agent.THREAD, "thread": "P029-LUCH-HOME-AGENT-001", "ready": False}]}
        client = StatusClient()
        m.agent.owner_core_client = client
        assert not view()["status_configured"]
        assert post("grant", {"consent": True})[0] == 503
        client.owner_id = m.agent.OWNER
        # The independent read-only Core capability does not require model socket.
        sock.close()
        pathlib.Path(m.agent.SOCKET).unlink()
        assert not view()["configured"] and view()["status_configured"]
        assert not call("agent", session=other)[1]["status_configured"]
        assert call("agent/grant", {"consent": True}, other, other_csrf)[0] == 403
        assert post("grant", {"consent": True})[0] == 200
        assert view()["authorized"]
        message = {"id": "a"*32, "message": "test"}
        assert post("send", message)[0] == 503
        read = {"id": "b"*32, "tool": "chat_bridge_status", "consent": True}
        assert post("core-status", dict(read, consent=False))[0] == 400
        assert post("core-status", read)[0] == 202
        for _ in range(100):
            result = view()
            job = next(j for j in result["jobs"] if j["id"] == read["id"])
            if job["state"] != "pending":
                break
            time.sleep(.03)
        assert job["state"] == "done" and job["receipt"]["ready"] is False
        assert result["tools_connected"] and not result["configured"] and client.calls == 1
        # Removal of provider must not hide the persisted grant or revoke action.
        m.agent.owner_core_client = None
        result = view()
        assert result["authorized"] and not result["status_configured"] and not result["tools_connected"]
        assert post("core-status", read)[1]["state"] == "done"  # no replay on disconnect
        assert post("core-status", dict(read, id="c"*32))[0] == 503
        assert post("revoke", {})[0] == 200
        assert not view()["authorized"] and not view()["jobs"]
        assert post("core-status", read)[0] == 403
        with m.connect_db() as c:
            assert c.execute("SELECT COUNT(*) FROM agent_jobs").fetchone()[0] == 1
            assert c.execute("SELECT receipt FROM agent_status_requests").fetchone()[0] is None
        # Positive model path uses the existing Unix HTTP contract plus a
        # synthetic verifier. No real model or provider credential is involved.
        class Bridge(BaseHTTPRequestHandler):
            calls = 0
            def log_message(self, *args):
                pass
            def do_POST(self):
                assert self.path == "/chat" and self.headers["X-Bridge-Key"] == m.agent.KEY
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                type(self).calls += 1
                payload = json.dumps({"ok": True, "provider": "chatgpt_browser_bridge",
                    "thread_url": m.agent.THREAD, "request_id": body["request_id"],
                    "verified_browser_receipt": True, "text": "SYNTHETIC VERIFIED REPLY"}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        class Verifier:
            calls = 0
            def verify_response(self, *, owner, generation, request_id, thread, response):
                self.calls += 1
                return (owner == m.agent.OWNER and generation == 3 and request_id == "d"*32
                    and thread == m.agent.THREAD and response["text"] == "SYNTHETIC VERIFIED REPLY")

        bridge = UnixStreamServer(m.agent.SOCKET, Bridge)
        threading.Thread(target=bridge.serve_forever, daemon=True).start()
        try:
            verifier = Verifier()
            m.agent.owner_reply_verifier = verifier
            assert view()["configured"] and not view()["status_configured"]
            assert post("grant", {"consent": True})[0] == 200
            assert post("send", {"id": "d"*32, "message": "test"})[0] == 202
            for _ in range(100):
                model_job = next(j for j in view()["jobs"] if j["id"] == "d"*32)
                if model_job["state"] != "pending":
                    break
                time.sleep(.03)
            assert model_job["state"] == "done" and model_job["reply"] == "SYNTHETIC VERIFIED REPLY"
            assert Bridge.calls == verifier.calls == 1
            m.agent.owner_reply_verifier = None
            assert not view()["configured"] and view()["authorized"]
            assert post("send", {"id": "e"*32, "message": "test"})[0] == 503
            assert post("revoke", {})[0] == 200 and Bridge.calls == 1
        finally:
            bridge.shutdown()
            bridge.server_close()

        print(json.dumps({"status":"PASS","socket_only_disabled":True,"wrong_owner_denied":True,"status_only":True,"disconnect_revoke":True,"unix_http_with_synthetic_verifier":True,"model_e2e":False}))
    finally:
        sock.close()
        server.shutdown()
        server.server_close()
