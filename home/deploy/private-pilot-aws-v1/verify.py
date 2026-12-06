"""Loopback witness on pinned AWS Home, never Google or production state."""
from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit

CANON = "https://luchone.com"
OLD = "https://luch.lenarsalimov.ru"
SERVER = """
import os
import urllib.parse
import server

class FixtureIssuer:
    def __init__(self, host, timeout):
        assert host == urllib.parse.urlsplit(server.account_core.ISSUER).hostname
    def request(self, method, path):
        u=urllib.parse.urlsplit(path)
        q=urllib.parse.parse_qs(u.query)
        assert method == "GET" and u.path.endswith("/oauth/authorize")
        assert q["redirect_uri"] == [server.account_core.CANONICAL_REDIRECT]
        assert q["code_challenge_method"] == ["S256"] and len(q["code_challenge"][0]) == 43
        assert q["client_id"] == ["12345678-1000-4000-8000-0123456789ab"]
    def getresponse(self):
        class Reply:
            status=302
            def getheader(self, name, default):
                assert name == "Location"
                if os.environ.get("TEST_REJECT_ISSUER_LOCATION")=="1":
                    return "https://not-our-issuer.invalid/browser-bridge-v1/oauth/consent?authorization_id=fixture"
                return "https://api.lenarsalimov.ru/browser-bridge-v1/oauth/consent?authorization_id=fixture"
        return Reply()
    def close(self): pass

# Intercept the installed Home's new eager first issuer hop at its transport.
# Do not replace the real redirect validation/rewrite path.
server.http.client.HTTPSConnection=FixtureIssuer
server.initialize()
h = server.BoundedServer(('127.0.0.1',0),server.Handler)
print(h.server_port,flush=True)
h.serve_forever()
"""


@contextmanager
def serve(root, db, flag, reject=False):
    env = {**os.environ, "LUCH_HOME_DB":str(db),
           "LUCH_STUDIO_PRIVATE_PILOT":str(int(flag)),
           "TEST_REJECT_ISSUER_LOCATION":str(int(reject)),
           "LUCH_HOME_OAUTH_CLIENT_ID":"12345678-1000-4000-8000-0123456789ab"}
    p = subprocess.Popen([sys.executable,"-c",SERVER],cwd=root/"app",env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,text=True)
    try:
        port = int(p.stdout.readline().strip() or "0")
        assert port, p.stderr.read()

        def request(path, data=None, *, origin=CANON, marker=True, cookie="", csrf=""):
            c = http.client.HTTPConnection("127.0.0.1", port,timeout=4)
            headers = {"Host":urlsplit(origin).hostname,"Origin":origin}
            if marker: headers["X-LUCH-Public-Origin"] = CANON
            if data is not None: headers["Content-Type"]="application/json"
            if cookie: headers["Cookie"]=cookie
            if csrf: headers["X-LUCH-CSRF"]=csrf
            try:
                c.request("GET" if data is None else "POST",path,headers=headers,
                          body=None if data is None else json.dumps(data))
                r=c.getresponse()
                return r.status,r.read(),dict(r.getheaders())
            finally: c.close()
        yield request
    finally:
        p.terminate()
        p.wait(timeout=10)


def compare(baseline, candidate):
    with tempfile.TemporaryDirectory() as td:
        db=Path(td)/"test.sqlite"
        bodies=None
        cookie=csrf=""
        for source,flag in ((baseline,False),(candidate,False),(candidate,True)):
            with serve(source,db,flag) as req:
                if not cookie:
                    code, data, headers = req("/api/register",{"username":"existing_witness",
                        "password":"disposable-release-witness", "accepted_terms":True})
                    assert code==200, (code,data)
                    csrf=json.loads(data)["csrf"]
                    cookie=headers["Set-Cookie"].split(";",1)[0]
                view = {}
                for path, code in {"/?lang=ru":200,"/login.js":200,"/login.css":200,
                    "/login-return.js":200,"/guest-browser/?lang=ru":200,"/recovery-tasks.js":200,
                    "/luch-voice.js":200,"/brand-wordmark.svg":200,
                    "/app.js":200,"/app.css":200,"/developers/":200,
                    "/guest-browser/guest.js":200,"/guest-browser/guest.css":200,"/studio.css":200,
                    "/api/integrations":401,"/studio/":200}.items():
                    status, raw, _=req(path)
                    assert status == code,(path,status,code)
                    if path != "/studio/": view[path]=raw  # Studio HTML is an intentional overlay.
                for path in ("/api/state","/api/integrations"):
                    status, raw, _=req(path,cookie=cookie)
                    assert status==200,(path,status)
                    if path=="/api/state": assert json.loads(raw)["username"]=="existing_witness"
                    else: view["signed catalog"]=raw
                status, raw, _=req("/api/core/tasks/history",{},cookie=cookie,csrf=csrf)
                assert status==403 and "Reconnect" in json.loads(raw)["error"], (status,raw)
                for origin,marker in ((CANON,True),(OLD,False)):
                    status,raw,h=req("/api/login/google",{"accepted_terms":True,"lang":"ru"},
                                     origin=origin,marker=marker)
                    assert status==200,(origin,status)
                    auth=json.loads(raw)["authorization_url"]
                    if marker:
                        assert auth==CANON+"/browser-bridge-v1/oauth/consent?authorization_id=fixture"
                    else:
                        q=parse_qs(urlsplit(auth).query)
                        assert q["redirect_uri"]==[origin+"/home/api/core/callback"]
                        assert q["code_challenge_method"]==["S256"]
                    assert "HttpOnly" in h["Set-Cookie"]
                assert req("/api/login/google",{"accepted_terms":True,"lang":"ru"},marker=False)[0]==403
                assert req("/install/")[0]==(200 if flag else 404)
                assert req("/api/studio/private/installs")[0]==(401 if flag else 404)
                assert req("/api/studio/private/installs",cookie=cookie)[0]==(200 if flag else 404)
                if bodies is None: bodies=view
                else: assert bodies==view
        with serve(candidate,db,True,reject=True) as req:
            st,_,h=req("/api/login/google",{"accepted_terms":True,"lang":"ru"})
            assert st==503 and "Set-Cookie" not in h
        print("PASS: 16 unchanged AWS route responses; existing account across restart; dual-origin Google starts with fixture issuer, canonical consent rewrite and rejected foreign redirect; private route gates.")


if __name__=="__main__":
    compare(*(Path(x).resolve() for x in sys.argv[1:]))
