"""Real Home HTTP + SQLite and disposable HTTP DCR fixture, not live issuer/Core."""
import http.client,json,os,pathlib,sys,tempfile,threading,uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
root=pathlib.Path(__file__).resolve().parents[1]
def main():
    requests=[];mode=["ok"]
    class Issuer(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_POST(self):
            data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path,data))
            code=201;result={**data,"client_id":str(uuid.uuid4()),"response_types":["code"]}
            if mode[0]=="reject":code=400;result={"error":"invalid_client_metadata"}
            if mode[0]=="unknown":code=503;result={}
            if mode[0]=="mismatch":result["redirect_uris"]=["https://other.invalid/callback"]
            self.send_response(code);self.send_header("Content-Type","application/json");self.end_headers()
            self.wfile.write(json.dumps(result).encode())
    with tempfile.TemporaryDirectory() as d:
        os.environ["LUCH_HOME_DB"]=d+"/db.sqlite"
        sys.path.insert(0,str(root/"app"))
        import server
        issuer=ThreadingHTTPServer(("127.0.0.1",0),Issuer)
        server.studio.studio_oauth.REGISTRATION_ENDPOINT="http://127.0.0.1:%s/oauth/clients/register"%issuer.server_port
        server.initialize()
        home=server.BoundedServer(("127.0.0.1",0),server.Handler)
        for instance in (issuer,home):
            threading.Thread(target=instance.serve_forever,daemon=True).start()
        checks=[]
        def ck(label,ok):
            assert ok,label
            checks.append(label)
        def req(path,body=None,cookie=None,csrf=None,origin=None):
            h={"Origin":origin or server.PUBLIC_ORIGIN}
            if cookie:h["Cookie"]=cookie
            if csrf:h["X-LUCH-CSRF"]=csrf
            if body is not None:h["Content-Type"]="application/json"
            conn=http.client.HTTPConnection("127.0.0.1",home.server_port,timeout=15)
            try:
                conn.request("GET" if body is None else "POST",path,body=json.dumps(body) if body is not None else None,headers=h)
                r=conn.getresponse();return r.status,json.loads(r.read()),r.getheader("Set-Cookie")
            finally:conn.close()
        def signup(name):
            st,x,c=req("/api/register",{"username":name,"password":"isolated-studio-test-password","accepted_terms":True})
            assert st==200
            return c.split(";")[0],x["csrf"]
        def new(key):
            data={"name":"Private Reader","redirect_uri":"https://app.example.com/callback?variant=studio","requested_scope":"files_read","description":"DCR fixture","intent_key":key*32}
            st,x,_=req("/api/studio/register",data,a,ac);assert st==201
            return x["id"],data
        def app(i):
            return next(x for x in req("/api/studio",cookie=a)[1]["apps"] if x["id"]==i)
        path="/api/studio/oauth/register"
        def request_for(i):return {"id":i,"draft_revision":app(i)["draft_revision"]}
        try:
            a,ac=signup("oauthstudioa");b,bc=signup("oauthstudiob")
            i,data=new("a");body=request_for(i);export="/api/studio/oauth-config/"+i
            ck("anonymous DCR denied",req(path,body)[0]==401)
            ck("missing CSRF denied",req(path,body,a)[0]==403)
            ck("wrong origin denied",req(path,body,a,ac,"https://other.invalid")[0]==403)
            ck("other owner denied",req(path,body,b,bc)[0]==404)
            ck("stale revision denied",req(path,{**body,"draft_revision":"0"*64},a,ac)[0]==409)
            ck("caller cannot supply OAuth scope or issuer",req(path,{**body,"scope":"admin"},a,ac)[0]==400)
            ck("no outbound DCR before authorized request",not requests)
            ck("unregistered OAuth export denied",req(export,cookie=a)[0]==404)
            st,x,_=req(path,body,a,ac);ck("actual DCR HTTP registration accepted",st==201 and x["registration"]["status"]=="registered")
            ident=x["registration"]["client_id"]
            ck("exact saved callback/public PKCE grant metadata",requests==[("/oauth/clients/register",{"client_name":"Private Reader (LUCH Studio "+i[:12]+")","redirect_uris":[data["redirect_uri"]],"client_type":"public","token_endpoint_auth_method":"none","grant_types":["authorization_code"]})])
            v=app(i);ck("issuer registration distinct from runtime",v["oauth_status"]=="registered" and v["execution_status"]=="not_connected")
            ck("repeat returns original ID without new POST",req(path,body,a,ac)[1]["registration"]["client_id"]==ident and len(requests)==1)
            st,x,_=req(export,cookie=a)
            ck("owner OAuth export has exact callback/client and no grant",st==200 and x["app_id"]==i and x["client_id"]==ident and x["redirect_uri"]==data["redirect_uri"] and x["core_grant_verified"] is False and x["code_challenge_method"]=="S256" and "client_secret" not in x)
            ck("OAuth export requires own session",req(export)[0]==401 and req(export,cookie=b)[0]==404)
            ck("other owner listing excludes client",req("/api/studio",cookie=b)[1]["apps"]==[])
            change={k:v for k,v in data.items() if k!="intent_key"};change.update(id=i,redirect_uri="https://app.example.com/changed")
            ck("edit saved callback",req("/api/studio/configure",change,a,ac)[0]==200)
            ck("stale registration not exported as current",app(i)["oauth_status"]=="stale" and req(export,cookie=a)[0]==404)
            ck("changed app cannot orphan old client by blind re-registration",req(path,request_for(i),a,ac)[0]==409 and len(requests)==1)
            j,_=new("b");bj=request_for(j);mode[0]="reject"
            ck("definite rejection displayed",req(path,bj,a,ac)[0]==422 and app(j)["oauth_status"]=="rejected")
            mode[0]="ok";ck("definite rejection permits deliberate retry",req(path,bj,a,ac)[0]==201)
            k,_=new("c");bk=request_for(k);mode[0]="unknown"
            ck("ambiguous response stored as unknown",req(path,bk,a,ac)[0]==502 and app(k)["oauth_status"]=="unknown")
            count=len(requests);ck("unknown is not replayed",req(path,bk,a,ac)[0]==409 and len(requests)==count)
            m,_=new("d");bm=request_for(m);mode[0]="mismatch"
            ck("wrong callback from issuer never accepted",req(path,bm,a,ac)[0]==502 and app(m)["oauth_status"]=="unknown")
            ck("registration does not change Home Core authorization",req("/api/core",cookie=a)[1]["linked"] is False)
            print(json.dumps({"passed":len(checks),"checks":checks,"mode":"actual Home HTTP/SQLite and DCR HTTP fixture, not live issuer or Core"}))
        finally:
            for instance in (home,issuer):instance.shutdown();instance.server_close()
if __name__=="__main__":main()
