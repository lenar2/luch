"""Targeted compatibility witness: new platform routes on installed account-chat Home.
Run with --home pointing at an exact staged Home tree. No external provider sends.
"""
import argparse,hashlib,http.client,json,os,pathlib,sqlite3,sys,tempfile,threading,time
P=pathlib.Path
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--home",type=P,required=True)
    parser.add_argument("--baseline",action="store_true")
    args=parser.parse_args()
    sys.path.insert(0,str(args.home.resolve()/"app"))
    checks=[]
    def ck(label,ok):
        assert ok,label
        checks.append(label)
    with tempfile.TemporaryDirectory() as d:
        db=P(d)/"db.sqlite"
        os.environ["LUCH_HOME_DB"]=str(db)
        import server
        server.initialize()
        home=server.BoundedServer(("127.0.0.1",0),server.Handler)
        t=threading.Thread(target=home.serve_forever,daemon=True);t.start()
        def req(path,body=None,cookie=None,csrf=None,subject=None):
            h={"Origin":server.PUBLIC_ORIGIN,"Connection":"close"}
            if cookie:h["Cookie"]=cookie
            if csrf:h["X-LUCH-CSRF"]=csrf
            if subject is not None:h["X-LUCH-Browser-Subject"]=subject
            if body is not None:h["Content-Type"]="application/json"
            conn=http.client.HTTPConnection("127.0.0.1",home.server_port,timeout=12)
            try:
                conn.request("GET" if body is None else "POST",path,body=json.dumps(body) if body is not None else None,headers=h)
                r=conn.getresponse();raw=r.read()
                return r.status,json.loads(raw) if "application/json" in r.getheader("Content-Type","") else raw,r.getheader("Set-Cookie")
            finally:conn.close()
        def signup(name):
            st,x,c=req("/api/register",{"username":name,"password":"isolated-compose-password","accepted_terms":True})
            assert st==200
            return c.split(";")[0],x["csrf"]
        def seed(name):
            with server.connect_db() as c:
                row=c.execute("SELECT id FROM users WHERE username=?",(name,)).fetchone()
                uid=row["id"]
                sid=c.execute("SELECT digest FROM sessions WHERE user_id=?",(uid,)).fetchone()["digest"]
                subject="synthetic-"+name
                c.execute("INSERT INTO home_core_links VALUES(?,?,1,1)",(uid,subject))
                c.execute("""INSERT INTO home_core_chat(user_id,id,subject,device,provider,thread,message,state,created,job_id,reply,receipt)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (uid,("a" if name.endswith("a") else "b")*32,subject,"device-"+name,"chatgpt","fixture","message-"+name,"done",int(time.time()),"job-"+name,"reply-"+name,"c"*64))
                server.account_core.sessions[(uid,sid)]={"subject":subject,"generation":1,"token":"isolated-not-used","expires":time.time()+600,"catalog":{"tools":[]}}
        try:
            st,html,_=req("/")
            ck("installed account-owned chat panel retained",st==200 and b'id="account-chat-panel"' in html)
            st,js,_=req("/app.js")
            ck("installed chat JS retained",st==200 and b"accountChatSend" in js and b"syncAccountChat" in js)
            ck("guest chat history protected",req("/api/core/chats")[0]==401)
            a,ac=signup("composea");b,bc=signup("composeb")
            seed("composea");seed("composeb")
            for label,cookie in (("composea",a),("composeb",b)):
                st,x,_=req("/api/core/chats",cookie=cookie)
                ck("only own stored chat history "+label,st==200 and len(x["jobs"])==1 and x["jobs"][0]["reply"]=="reply-"+label)
            ck("chat post routes still registered and CSRF protected",all(req("/api/core/chats/"+p,{},a)[0]==403 for p in ("options","send","result")))
            ck("Studio private API still protected",req("/api/studio")[0]==401)
            if args.baseline:
                for route in ("/developers","/luch_core_sdk.py","/catalog","/api/catalog"):
                    ck("baseline missing "+route,req(route)[0]==404)
            else:
                for route in ("/developers","/developers/"):
                    st,x,_=req(route);ck("guide actual HTML "+route,st==200 and b'id="en"' in x and b'id="ru"' in x and b'/home/luch_core_sdk.py' in x)
                st,sdk,_=req("/luch_core_sdk.py")
                ck("guest SDK original byte pin",st==200 and hashlib.sha256(sdk).hexdigest()=="0fb75debd4fbf7eb507ef07890e864cad1c87b7038e6f55d3f6f624e8a4a5a94")
                for lang,label in (("en",b"App catalog"),("ru","Каталог приложений".encode())):
                    st,x,_=req("/catalog?lang="+lang);ck("guest catalog rendered "+lang,st==200 and label in x)
                st,x,_=req("/api/catalog")
                ck("catalog JSON is real empty listing",st==200 and x["apps"]==[])
                ck("malformed catalog page rejected",req("/api/catalog?page=-1")[0]==400)
                st,x,_=req("/studio")
                ck("Studio links new real routes",st==200 and b'/home/developers' in x and b'/home/luch_core_sdk.py' in x and b'/home/catalog' in x)
                ck("anonymous publish protected",req("/api/studio/publish",{})[0]==401)
            if not args.baseline:
                route="/api/browser/binding"
                ck("browser binding requires Home session",req(route,subject="synthetic-composea")[0]==401)
                ck("browser binding requires explicit matching subject",req(route,cookie=a)[0]==403)
                ck("browser binding rejects other account",req(route,cookie=a,subject="synthetic-composeb")[0]==403)
                ck("browser binding rejects inverse account",req(route,cookie=b,subject="synthetic-composea")[0]==403)
                ck("browser binding matches A",req(route,cookie=a,subject="synthetic-composea")[:2]==(200,{"ok":True}))
                ck("browser binding matches B",req(route,cookie=b,subject="synthetic-composeb")[:2]==(200,{"ok":True}))
                for asset in ("/direct-browser.js","/direct-browser.css"):
                    ck("browser asset served "+asset,req(asset)[0]==200)
                ck("browser asset and Studio coexist",b'direct-browser.js' in html and req("/studio")[0]==200)
            st,x,_=req("/api/core/chats",cookie=a)
            ck("chat history unchanged after guest route reads",st==200 and x["jobs"][0]["reply"]=="reply-composea")
            ck("revoke uses existing Home handler",req("/api/core/revoke",{},a,ac)[0]==200)
            ck("revoked A history inaccessible",req("/api/core/chats",cookie=a)[0]==403)
            if not args.baseline:
                ck("browser binding A denied after revoke",req("/api/browser/binding",cookie=a,subject="synthetic-composea")[0]==403)
                ck("browser binding B remains",req("/api/browser/binding",cookie=b,subject="synthetic-composeb")[0]==200)
            st,x,_=req("/api/core/chats",cookie=b)
            ck("B history survives A revoke",st==200 and x["jobs"][0]["reply"]=="reply-composeb")
            print(json.dumps({"passed":len(checks),"checks":checks,"baseline":args.baseline,"mode":"isolated actual HTTP and SQLite; seeded test-only history, no provider send or OAuth effect"}))
        finally:home.shutdown();home.server_close()
if __name__=="__main__":main()
