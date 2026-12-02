"""Actual HTTP with inherited Home auth and temporary SQLite; no Core assertion."""
import http.client,json,os,pathlib,subprocess,sys,tempfile,time,socket
root=pathlib.Path(__file__).resolve().parents[1]
def main():
    with tempfile.TemporaryDirectory() as d:
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        env={**os.environ,"LUCH_HOME_DB":d+"/db.sqlite","PORT":str(port)}
        cmd="import server;server.initialize();server.BoundedServer(('127.0.0.1',"+str(port)+"),server.Handler).serve_forever()"
        p=subprocess.Popen([sys.executable,"-c",cmd],cwd=root/"app",env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        checks=[]
        def req(path,body=None,cookie=None,csrf=None,origin="https://luch.lenarsalimov.ru"):
            con=http.client.HTTPConnection("127.0.0.1",port,timeout=10)
            h={"Origin":origin}
            if cookie:h["Cookie"]=cookie
            if csrf:h["X-LUCH-CSRF"]=csrf
            if body is not None:h["Content-Type"]="application/json"
            try:
                con.request("GET" if body is None else "POST",path,body=json.dumps(body) if body is not None else None,headers=h)
                r=con.getresponse();raw=r.read();return r.status,json.loads(raw) if "json" in r.getheader("Content-Type","") else raw,r.getheader("Set-Cookie")
            finally:con.close()
        def ck(name,ok):
            assert ok,name
            checks.append(name)
        try:
            for i in range(50):
                try:
                    if req("/healthz")[0]==200:break
                except OSError:time.sleep(.1)
            else:raise RuntimeError("no test server")
            def signup(name):
                st,x,c=req("/api/register",{"username":name,"password":"isolated-studio-test-password","accepted_terms":True})
                assert st==200
                return c.split(";")[0],x["csrf"]
            a,ac=signup("studioa");b,bc=signup("studiob")
            data={"name":"Example reader","redirect_uri":"https://example.com/callback","requested_scope":"files_read","description":"Private test"}
            ck("anonymous list denied",req("/api/studio")[0]==401)
            ck("anonymous write denied",req("/api/studio/register",data)[0]==401)
            ck("csrf required",req("/api/studio/register",data,a)[0]==403)
            ck("wrong origin denied",req("/api/studio/register",data,a,ac,"https://other.invalid")[0]==403)
            ck("initial empty",req("/api/studio",cookie=a)[1]["apps"]==[])
            for name,change in [("http rejected",{"redirect_uri":"http://example.com/callback"}),("fragment rejected",{"redirect_uri":"https://example.com/callback#x"}),("userinfo rejected",{"redirect_uri":"https://user@example.com/callback"}),("unsupported scope",{"requested_scope":"server_exec"}),("extra grant field",{"granted":True})]:
                ck(name,req("/api/studio/register",{**data,**change},a,ac)[0]==400)
            st,x,_=req("/api/studio/register",data,a,ac);ck("register",st==201);i=x["id"]
            st,x,_=req("/api/studio",cookie=a);app=x["apps"][0]
            ck("private persisted",st==200 and app["name"]==data["name"] and app["visibility"]=="private")
            ck("no execution or grant claimed",app["oauth_status"]=="not_registered" and app["execution_status"]=="not_connected" and not x["runtime_connected"] and "token" not in app)
            ck("B cannot list A",req("/api/studio",cookie=b)[1]["apps"]==[])
            ck("B cannot change A",req("/api/studio/configure",{**data,"id":i,"name":"Other"},b,bc)[0]==404)
            ck("A configuration persists",req("/api/studio/configure",{**data,"id":i,"name":"Updated"},a,ac)[0]==200 and req("/api/studio",cookie=a)[1]["apps"][0]["name"]=="Updated")
            ck("logout clears session",req("/api/logout",{},a,ac)[0]==200 and req("/api/studio",cookie=a)[0]==401)
            st,x,c=req("/api/login",{"username":"studioa","password":"isolated-studio-test-password"});assert st==200
            a,ac=c.split(";")[0],x["csrf"]
            ck("metadata survives login",req("/api/studio",cookie=a)[1]["apps"][0]["id"]==i)
            for path,marker in [("/studio",b"Private listing preview"),("/studio.css",b":root"),("/studio.js",b"studio/configure")]:
                st,x,_=req(path);ck("served "+path,st==200 and marker in x)
            ck("delete owner cascades",req("/api/delete-account",{"username":"studioa"},a,ac)[0]==200)
            import sqlite3
            with sqlite3.connect(d+"/db.sqlite") as db:ck("no orphaned app",db.execute("select count(*) from studio_apps").fetchone()[0]==0)
            print(json.dumps({"passed":len(checks),"checks":checks,"mode":"actual HTTP and SQLite, isolated, not browser or Core"},indent=2))
        finally:p.terminate();p.wait(timeout=10)
if __name__=="__main__":main()
