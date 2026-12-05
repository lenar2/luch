"""Loopback HTTP release witness: private pilot and preserved mounted Home routes.

Arguments: an authorized captured Home source kept in BASELINE and a composed
candidate kept in CANDIDATE. Uses only synthetic accounts and a disposable DB.
Does not connect to Google, the guest worker or Core.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlsplit, parse_qs
from urllib.request import urlopen, Request

SERVER = """
import server
server.initialize()
h = server.BoundedServer(('127.0.0.1',0),server.Handler)
server.PUBLIC_ORIGIN = 'http://127.0.0.1:'+str(h.server_port)
print(server.PUBLIC_ORIGIN,flush=True)
h.serve_forever()
"""

def observe(root, pilot):
    with tempfile.TemporaryDirectory() as td:
        env = {**os.environ,"LUCH_HOME_DB":str(Path(td)/"test.sqlite"),
               "LUCH_STUDIO_PRIVATE_PILOT":str(int(pilot)),
               "LUCH_HOME_OAUTH_CLIENT_ID":"12345678-1000-4000-8000-0123456789ab"}
        proc = subprocess.Popen([sys.executable,"-c",SERVER],cwd=root/"app",env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,text=True)
        try:
            origin = proc.stdout.readline().strip()
            assert origin.startswith("http://127.0.0.1:"), (root,proc.stderr.read())
            def call(path, body=None, cookie=None, csrf=None):
                headers = {"Origin":origin}
                if body is not None: headers["Content-Type"]="application/json"
                if cookie: headers["Cookie"]=cookie
                if csrf: headers["X-LUCH-CSRF"]=csrf
                req = Request(origin+path,None if body is None else json.dumps(body).encode(),headers=headers)
                try:r=urlopen(req,timeout=4)
                except HTTPError as e:r=e
                with r:return r.status,r.read(),r.headers
            preserved = {}
            def get(label,path,marker):
                st,data,h=call(path)
                assert st==200 and marker in data,(label,st)
                preserved[label]=data
                return h
            get("dedicated google page","/?lang=ru",b'id="google-signin"')
            assert b'guest-open-browser' not in preserved["dedicated google page"]
            get("legacy home path","/?legacy=1",b'id="guest"')
            guest=get("guest standalone page","/guest-browser/?lang=ru",b"guest.js")
            assert "media-src blob:" in guest.get("Content-Security-Policy",""), guest
            get("guest streaming frontend","/guest-browser/guest.js",b"new WebSocket")
            get("recovery ui","/recovery-tasks.js",b"core/tasks/history")
            get("recovery client","/luch_tasks.py",b"class LuchTasks")
            get("voice ui","/luch-voice.js",b"voice")
            get("wordmark","/brand-wordmark.svg",b"<svg")
            st,raw,h=call("/api/login/google",{"accepted_terms":True,"lang":"ru"})
            assert st==200
            auth=urlsplit(json.loads(raw)["authorization_url"])
            params=parse_qs(auth.query)
            assert auth.scheme=="https" and auth.path.endswith("/oauth/authorize")
            assert params["code_challenge_method"]==["S256"] and params["redirect_uri"]==[
                "https://luch.lenarsalimov.ru/home/api/core/callback"]
            assert "HttpOnly" in h.get("Set-Cookie","")
            assert call("/api/core/tasks/history",{})[0]==401
            st,raw,h=call("/api/register",{"username":"witnessuser","password":"isolated-release-witness",
                                           "accepted_terms":True})
            assert st==200
            cookie=h["Set-Cookie"].split(";",1)[0]
            csrf=json.loads(raw)["csrf"]
            st,raw,_=call("/api/core/tasks/history",{},cookie,csrf)
            assert st==403 and "Reconnect" in json.loads(raw)["error"], (st,raw)
            st,raw,_=call("/",cookie=cookie)
            assert st==200 and raw==preserved["legacy home path"]
            assert call("/install")[0]==(200 if pilot else 404)
            assert call("/api/studio/private/installs")[0]==(401 if pilot else 404)
            assert call("/api/studio/private/installs",cookie=cookie)[0]==(200 if pilot else 404)
            return preserved
        finally:
            proc.terminate()
            proc.wait(timeout=10)

if __name__=="__main__":
    baseline=Path(sys.argv[1]).resolve(); candidate=Path(sys.argv[2]).resolve()
    mounted=observe(baseline,False)
    assert mounted==observe(candidate,False)==observe(candidate,True)
    print("PASS: actual loopback HTTP; 8 exact preserved route bodies across baseline/flag off/flag on, same callback/PKCE, recovery auth + unlinked denial, private API gating.")
