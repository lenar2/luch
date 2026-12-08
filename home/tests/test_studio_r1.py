"""Actual HTTP with inherited Home auth and temporary SQLite; no Core assertion."""
import http.client,json,os,pathlib,subprocess,sys,tempfile,time,socket
root=pathlib.Path(__file__).resolve().parents[1]
def main():
    with tempfile.TemporaryDirectory() as d:
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        env={**os.environ,"LUCH_HOME_DB":d+"/db.sqlite","PORT":str(port),"LUCH_STUDIO_ISOLATED_SANDBOX":"1"}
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
            data={"name":"Example reader","redirect_uri":"https://example.com/callback","requested_scope":"files_read","description":"Private test","intent_key":"a"*32}
            ck("anonymous list denied",req("/api/studio")[0]==401)
            ck("anonymous write denied",req("/api/studio/register",data)[0]==401)
            ck("no public sandbox receipt writer",req("/api/studio/sandbox-receipt",{},a,ac)[0] in (400,404))
            ck("csrf required",req("/api/studio/register",data,a)[0]==403)
            ck("wrong origin denied",req("/api/studio/register",data,a,ac,"https://other.invalid")[0]==403)
            ck("initial empty",req("/api/studio",cookie=a)[1]["apps"]==[])
            ck("anonymous composed Core denied",req("/api/core")[0]==401 and req("/api/core-settings-link")[0]==401)
            for label,cookie in (("A",a),("B",b)):
                st,core,_=req("/api/core",cookie=cookie)
                ck("same Home session reads Core "+label,st==200 and core["linked"] is False and core["session_ready"] is False)
                st,settings,_=req("/api/core-settings-link",cookie=cookie)
                ck("same Home session reads settings "+label,st==200 and settings["stage"]=="UNLINKED")
            st,home,_=req("/")
            ck("Home links directly to Studio",st==200 and home.count(b'href="/home/studio?lang=en"')==2)
            st,js,_=req("/app.js")
            ck("Studio entry language retained",st==200 and b"'/home/studio?lang='+lang" in js)
            for name,change in [("http rejected",{"redirect_uri":"http://example.com/callback"}),("fragment rejected",{"redirect_uri":"https://example.com/callback#x"}),("userinfo rejected",{"redirect_uri":"https://user@example.com/callback"}),("unsupported scope",{"requested_scope":"server_exec"}),("extra grant field",{"granted":True})]:
                ck(name,req("/api/studio/register",{**data,**change},a,ac)[0]==400)
            for query in ("code=", "%73tate=existing", "error=existing", "error_description=existing", "%69ss=existing"):
                ck("ambiguous OAuth query rejected "+query,req("/api/studio/register",{**data,"redirect_uri":data["redirect_uri"]+"?"+query},a,ac)[0]==400)
            data["redirect_uri"]+="?view=private&tag=a%2Bb&tag=two"
            st,x,_=req("/api/studio/register",data,a,ac);ck("register",st==201);i=x["id"]
            st,x,_=req("/api/studio",cookie=a);app=x["apps"][0]
            ck("private persisted",st==200 and app["name"]==data["name"] and app["visibility"]=="private")
            ck("no execution or grant claimed",app["oauth_status"]=="not_registered" and app["execution_status"]=="not_connected" and not x["runtime_connected"] and "token" not in app)
            ck("B cannot list A",req("/api/studio",cookie=b)[1]["apps"]==[])
            ck("Studio draft does not grant Home Core",req("/api/core",cookie=a)[1]["linked"] is False and req("/api/core-settings-link",cookie=a)[1]["stage"]=="UNLINKED")
            export="/api/studio/sdk-config/"+i
            ck("SDK config requires login",req(export)[0]==401)
            ck("SDK config owner only",req(export,cookie=b)[0]==404)
            st,manifest,_=req(export,cookie=a)
            ck("SDK config exact saved app",st==200 and manifest["app_id"]==i and manifest["redirect_uri"]==data["redirect_uri"] and manifest["requested_scope"]=="files_read")
            ck("SDK config contains no credential or grant",set(manifest)=={"schema","app_id","name","redirect_uri","requested_scope","oauth_registered","sdk_ref","sdk_sha256"} and manifest["oauth_registered"] is False)
            ck("SDK pin exact",manifest["sdk_sha256"]=="0fb75debd4fbf7eb507ef07890e864cad1c87b7038e6f55d3f6f624e8a4a5a94" and manifest["sdk_ref"]=="7fc4a54f1fdd3a037c4d07aefc3f53ca77936f49")
            ck("unknown app SDK config denied",req("/api/studio/sdk-config/"+"f"*32,cookie=a)[0]==404)
            ck("Python checker actually served",req("/studio-sdk-check.py")[0]==200 and b"SDK_PIN_MISMATCH" in req("/studio-sdk-check.py")[1])
            import hashlib
            for doc_path in ("/developers","/developers/"):
                st,docs,_=req(doc_path)
                ck("public docs "+doc_path,st==200 and b'id="ru"' in docs and b'id="en"' in docs and b'/home/luch_core_sdk.py' in docs and b'--verify-revoke' in docs)
            st,download,_=req("/luch_core_sdk.py")
            ck("public SDK exact pin",st==200 and hashlib.sha256(download).hexdigest()==manifest["sdk_sha256"])
            st,checker,_=req("/studio-sdk-check.py")
            with tempfile.TemporaryDirectory() as downloaded:
                target=pathlib.Path(downloaded)
                (target/"luch_core_sdk.py").write_bytes(download)
                (target/"studio-sdk-check.py").write_bytes(checker)
                (target/"studio-app.json").write_text(json.dumps(manifest))
                validation=subprocess.run([sys.executable,"studio-sdk-check.py","studio-app.json","--sdk-file","luch_core_sdk.py","--validate-only"],cwd=target,capture_output=True,text=True,timeout=10)
                ck("downloaded SDK and checker execute",validation.returncode==0 and json.loads(validation.stdout)["status"]=="LOCAL_INPUTS_VALID" and json.loads(validation.stdout)["sdk_bytes_verified"] is True)
            st,studio_html,_=req("/studio")
            ck("Studio links actual docs and download",st==200 and b'href="/home/developers"' in studio_html and b'href="/home/luch_core_sdk.py"' in studio_html)
            ck("no arbitrary frontend source route",req("/developers.html")[0]==404)
            st,replay,_=req("/api/studio/register",data,a,ac)
            ck("same intent returns same ID",st==200 and replay["id"]==i and replay["replayed"])
            ck("changed payload same intent conflict",req("/api/studio/register",{**data,"name":"Changed"},a,ac)[0]==409)
            ck("single row after repeat",len(req("/api/studio",cookie=a)[1]["apps"])==1)
            ck("intent lookup scoped",req("/api/studio",cookie=a)[1]["apps"][0]["intent_key"]==data["intent_key"])
            st,other,_=req("/api/studio/register",data,b,bc)
            ck("same key different owner independent",st==201 and other["id"]!=i)
            st,distinct,_=req("/api/studio/register",{**data,"intent_key":"b"*32},a,ac)
            ck("intentional identical second app",st==201 and distinct["id"]!=i)
            ck("malformed key rejected",req("/api/studio/register",{**data,"intent_key":"bad"},a,ac)[0]==400)
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                results=list(pool.map(lambda _:req("/api/studio/register",{**data,"intent_key":"c"*32},a,ac),range(4)))
            ck("concurrent same intent exactly one insert",sorted(r[0] for r in results)==[200,200,200,201] and len({r[1]["id"] for r in results})==1)
            ck("B cannot change A",req("/api/studio/configure",{**{k:v for k,v in data.items() if k!="intent_key"},"id":i,"name":"Other"},b,bc)[0]==404)
            ck("A configuration persists",req("/api/studio/configure",{**{k:v for k,v in data.items() if k!="intent_key"},"id":i,"name":"Updated"},a,ac)[0]==200 and next(v for v in req("/api/studio",cookie=a)[1]["apps"] if v["id"]==i)["name"]=="Updated")
            ck("SDK config uses saved edited name",req(export,cookie=a)[1]["name"]=="Updated")
            launch="/api/studio/sandbox/start"
            old_digest=app["configuration_digest"]
            current=next(v for v in req("/api/studio",cookie=a)[1]["apps"] if v["id"]==i)["configuration_digest"]
            payload={"id":i,"intent_key":"d"*32,"synthetic_consent":True,"configuration_digest":current}
            ck("launch denies stale preview",old_digest!=current and req(launch,{**payload,"configuration_digest":old_digest},a,ac)[0]==409)
            ck("launch requires digest",req(launch,{k:v for k,v in payload.items() if k!="configuration_digest"},a,ac)[0]==400)
            ck("launch requires CSRF",req(launch,payload,a)[0]==403)
            ck("launch owner only",req(launch,payload,b,bc)[0]==404)
            ck("launch accepts exact current preview",req(launch,payload,a,ac)[0]==202)
            ck("launch intent replay returns existing job",req(launch,payload,a,ac)[0]==200)
            ck("queue readback exact owner",next(v for v in req("/api/studio",cookie=a)[1]["apps"] if v["id"]==i)["sandbox_job"]["status"]=="queued")

            ck("logout clears session",req("/api/logout",{},a,ac)[0]==200 and req("/api/studio",cookie=a)[0]==401)
            ck("same logout invalidates Core and settings",req("/api/core",cookie=a)[0]==401 and req("/api/core-settings-link",cookie=a)[0]==401)
            st,x,c=req("/api/login",{"username":"studioa","password":"isolated-studio-test-password"});assert st==200
            a,ac=c.split(";")[0],x["csrf"]
            ck("metadata survives login",any(v["id"]==i for v in req("/api/studio",cookie=a)[1]["apps"]))
            for path,marker in [("/studio",b"Private listing preview"),("/studio.css",b":root"),("/studio.js",b"studio/configure")]:
                st,x,_=req(path);ck("served "+path,st==200 and marker in x)
            ck("delete B",req("/api/delete-account",{"username":"studiob"},b,bc)[0]==200)
            ck("delete owner cascades",req("/api/delete-account",{"username":"studioa"},a,ac)[0]==200)
            import sqlite3
            with sqlite3.connect(d+"/db.sqlite") as db:ck("no orphaned app",db.execute("select count(*) from studio_apps").fetchone()[0]==0);ck("no orphaned intent",db.execute("select count(*) from studio_registration_intents").fetchone()[0]==0)
            print(json.dumps({"passed":len(checks),"checks":checks,"mode":"actual HTTP and SQLite, isolated, not browser or Core"},indent=2))
        finally:p.terminate();p.wait(timeout=10)
if __name__=="__main__":main()
