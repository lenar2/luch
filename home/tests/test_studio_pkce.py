"""Real local HTTP token exchange + pinned SDK read; synthetic issuer/resource only."""
import base64,hashlib,http.server,importlib.util,json,pathlib,sys,threading,urllib.request,uuid
from urllib.parse import parse_qs,urlsplit
root=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("check",root/"frontend/studio-sdk-check.py")
check=importlib.util.module_from_spec(spec);spec.loader.exec_module(check)
m={"schema":"luch.studio.sdk-config.v1","app_id":"a"*32,"name":"Reader","redirect_uri":"https://app.example.invalid/callback?variant=studio","requested_scope":"files_read","oauth_registered":False,"sdk_ref":check.SDK_REF,"sdk_sha256":check.SDK_SHA256}
c={"schema":"luch.studio.oauth-client.v1","app_id":m["app_id"],"client_id":str(uuid.uuid4()),"client_name":"Reader","redirect_uri":m["redirect_uri"],"issuer":check.ISSUER,"authorization_endpoint":check.ISSUER+"/oauth/authorize","token_endpoint":check.ISSUER+"/oauth/token","scope":"openid email profile","resource":check.RESOURCE,"grant_type":"authorization_code","token_endpoint_auth_method":"none","code_challenge_method":"S256","core_grant_verified":False}
sdk=pathlib.Path(sys.argv[1]).read_bytes()
requests=[];challenge=None;revoked=False;unavailable=False;checks=[]
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_POST(self):
        raw=self.rfile.read(int(self.headers["Content-Length"]))
        if self.path=="/token":
            q=parse_qs(raw.decode());requests.append(("token",q))
            observed=base64.urlsafe_b64encode(hashlib.sha256(q["code_verifier"][0].encode()).digest()).decode().rstrip("=")
            if observed!=challenge or q["client_id"]!=[c["client_id"]] or q["redirect_uri"]!=[m["redirect_uri"]] or q["code"]!=["synthetic-code"] or q.get("resource")!=[c["resource"]]:
                self.send_error(400);return
            result={"token_type":"Bearer","access_token":"synthetic-private-app-token"}
        elif self.path=="/mcp":
            q=json.loads(raw);requests.append(("mcp",q))
            if unavailable:
                self.send_error(503);return
            if revoked or self.headers.get("Authorization")!="Bearer synthetic-private-app-token":
                self.send_error(403);return
            result={"jsonrpc":"2.0","id":q["id"],"result":{"tools":[{"name":"files_read"}]} if q["method"]=="tools/list" else {"structuredContent":{"data":"source-backed fixture"}}}
        else:
            self.send_error(404);return
        b=json.dumps(result).encode();self.send_response(200);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
class LocalIssuer:
    def open(self,req,timeout):
        assert req.full_url==c["token_endpoint"]
        return urllib.request.build_opener(check.NoRedirect()).open(urllib.request.Request(base+"/token",req.data,dict(req.header_items())),timeout=timeout)
def ck(label,value):
    assert value,label
    checks.append(label)
def denied(label,fn):
    before=len(requests)
    try:fn()
    except ValueError:ck(label,len(requests)==before)
    else:raise AssertionError(label)
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
base="http://127.0.0.1:"+str(server.server_port)
try:
    denied("different app",lambda:check.OAuthAttempt(m,{**c,"app_id":"b"*32}))
    denied("other endpoint",lambda:check.OAuthAttempt(m,{**c,"token_endpoint":"https://other.invalid/token"}))
    denied("different callback",lambda:check.OAuthAttempt(m,{**c,"redirect_uri":"https://other.invalid/callback"}))
    a=check.OAuthAttempt(m,c);q=parse_qs(urlsplit(a.url()).query)
    ck("PKCE URL bound to exact client and callback",q["client_id"]==[c["client_id"]] and q["redirect_uri"]==[m["redirect_uri"]] and q["code_challenge_method"]==["S256"] and q["response_type"]==["code"] and q["scope"]==[c["scope"]] and q.get("resource")==[c["resource"]])
    for label,make in [
      ("wrong state",lambda a:m["redirect_uri"]+"&state=wrong&code=synthetic-code"),
      ("wrong callback",lambda a:"https://other.invalid/callback?variant=studio&state="+a.state+"&code=synthetic-code"),
      ("missing static query",lambda a:m["redirect_uri"].split("?")[0]+"?state="+a.state+"&code=synthetic-code"),
      ("duplicate code",lambda a:m["redirect_uri"]+"&state="+a.state+"&code=synthetic-code&code=other"),
      ("owner declines",lambda a:m["redirect_uri"]+"&state="+a.state+"&error=access_denied")]:
        t=check.OAuthAttempt(m,c);denied(label,lambda:t.exchange(make(t),LocalIssuer()))
    challenge=q["code_challenge"][0]
    callback=m["redirect_uri"]+"&state="+a.state+"&code=synthetic-code"
    token=a.exchange(callback,LocalIssuer())
    ck("actual HTTP exchange uses original PKCE verifier",token=="synthetic-private-app-token" and len(requests)==1 and requests[0][1].get("resource")==[c["resource"]])
    denied("same code not replayed",lambda:a.exchange(callback,LocalIssuer()))
    env={"LUCH_MCP_ENDPOINT":base+"/mcp","LUCH_OWNER_GRANTED_OAUTH_TOKEN":token,"LUCH_REGISTERED_REDIRECT_URI":m["redirect_uri"],"LUCH_OAUTH_CLIENT_ID":c["client_id"],"LUCH_GRANTED_DEVICE_ID":"fixture-device","LUCH_GRANTED_TEST_FILE":"/synthetic/reader.txt"}
    expected=hashlib.sha256(b"source-backed fixture").hexdigest()
    code,result=check.run(m,sdk,env,read=True,expected=expected,fixture=True)
    ck("pinned SDK performs useful fixture read",code==0 and result["sha256"]==expected and result["status"]=="EXPECTED_RESULT_MATCH")
    ck("read result never prints bearer",token not in json.dumps(result))
    before=len(requests)
    result=check.verify_old_bearer(m,sdk,env,fixture=True)
    ck("old bearer still reads before revoke",result[0]==6 and result[1]["status"]=="OLD_BEARER_STILL_READS")
    ck("one actual call not discovery or fresh OAuth",len(requests)==before+1 and requests[-1][1]["method"]=="tools/call" and requests[-1][1]["params"]["arguments"]["path"]==env["LUCH_GRANTED_TEST_FILE"])
    unavailable=True
    result=check.verify_old_bearer(m,sdk,env,fixture=True)
    ck("outage is not proof of denial",result[0]==7 and result[1]["status"]=="OLD_BEARER_DENIAL_UNCONFIRMED")
    unavailable=False
    revoked=True
    before=len(requests)
    result=check.verify_old_bearer(m,sdk,env,fixture=True)
    ck("same bearer direct read denied after revoke",result[0]==0 and result[1]["status"]=="OLD_BEARER_DENIED" and len(requests)==before+1 and requests[-1][1]["method"]=="tools/call")
    ck("no token in new receipt",token not in json.dumps(result))
    ck("fixture old bearer denied after revoke",check.run(m,sdk,env,read=True,fixture=True)[1]["status"]=="ACCESS_DENIED_OR_REVOKED")
    print(json.dumps({"passed":len(checks),"checks":checks,"mode":"synthetic local issuer/resource with actual pinned SDK HTTP; not live Core"}))
finally:server.shutdown();server.server_close()
