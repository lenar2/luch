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
import server
server.initialize()
h = server.BoundedServer(('127.0.0.1',0),server.Handler)
print(h.server_port,flush=True)
h.serve_forever()
"""


@contextmanager
def serve(root, db, flag):
    env = {**os.environ, "LUCH_HOME_DB":str(db),
           "LUCH_STUDIO_PRIVATE_PILOT":str(int(flag)),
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
                    q=parse_qs(urlsplit(json.loads(raw)["authorization_url"]).query)
                    assert q["redirect_uri"]==[origin+"/home/api/core/callback"]
                    assert q["code_challenge_method"]==["S256"] and "HttpOnly" in h["Set-Cookie"]
                assert req("/api/login/google",{"accepted_terms":True,"lang":"ru"},marker=False)[0]==403
                assert req("/install/")[0]==(200 if flag else 404)
                assert req("/api/studio/private/installs")[0]==(401 if flag else 404)
                assert req("/api/studio/private/installs",cookie=cookie)[0]==(200 if flag else 404)
                if bodies is None: bodies=view
                else: assert bodies==view
        print("PASS: 10 unchanged AWS route responses; existing account across restart; dual-origin Google starts; private route gates.")


if __name__=="__main__":
    compare(*(Path(x).resolve() for x in sys.argv[1:]))
