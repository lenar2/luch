"""Actual pinned SDK HTTP protocol fixture; NOT the Core or independent QA."""
import base64,hashlib,http.server,importlib.util,json,os,pathlib,sys,threading
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("check",ROOT/"frontend/studio-sdk-check.py")
check=importlib.util.module_from_spec(spec);spec.loader.exec_module(check)
sdk=pathlib.Path(sys.argv[1]).read_bytes()
m={"schema":"luch.studio.sdk-config.v1","app_id":"a"*32,"name":"Reader","redirect_uri":"https://example.invalid/callback","requested_scope":"files_read","oauth_registered":False,"sdk_ref":check.SDK_REF,"sdk_sha256":check.SDK_SHA256}
requests=[];mode="normal";checks=[];reauth_requests=[]
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_POST(self):
        q=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append(q)
        if mode=="denied":self.send_error(403);return
        if mode.startswith("reauth_"):
            bearer=self.headers.get("Authorization","").removeprefix("Bearer ")
            reauth_requests.append((bearer,q["method"]))
            if q["method"]=="tools/call" and mode=="reauth_unavailable":
                self.send_error(503);return
            if (q["method"]=="tools/call" and bearer==old_token
                    and mode in ("reauth_revoked","reauth_renewed")):
                self.send_error(403);return
        if q["method"]=="tools/list":
            tool={"name":"files_read"}
            availability={
                "disabled":("USER_DISABLED",False),
                "unavailable":("RESOURCE_GRANT_REQUIRED",True),
                "enabled":("AVAILABLE",True),
            }
            if mode in availability:
                status,enabled=availability[mode]
                tool["_meta"]={"luch/availability":status,"luch/enabled":enabled}
            result={"tools":[] if mode=="revoked" else [tool]}
        else:result={"structuredContent":{"data":"fixture content"}}
        if q["method"]=="tools/call" and mode=="unknown":self.send_error(503);return
        if q["method"]=="tools/call" and mode.startswith("native_"):
            raw="fixture content".encode()
            payload={"path":"/synthetic/example.txt","size":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                     "truncated":False,"encoding":"utf8","data":raw.decode()}
            envelope={"ok":True,"provider":"luch.files.v0.1","operation":"read","result":payload}
            if mode=="native_base64":
                payload.update(encoding="base64",data=base64.b64encode(raw).decode())
            if mode=="native_truncated":payload["truncated"]=True
            if mode=="native_size":payload["size"]+=1
            if mode=="native_other_path":payload["path"]="/synthetic/other.txt"
            if mode=="native_hash":payload["sha256"]="0"*64
            if mode=="native_error":envelope["ok"]=False
            if mode=="native_text":result={"content":[{"type":"text","text":json.dumps(envelope)}]}
            else:result={"structuredContent":envelope}
        if q["method"]=="tools/call" and mode=="invalid_result":result={"structuredContent":{"other":True}}
        if q["method"]=="tools/call" and mode in ("scope_denial","authority_down","forged_denial"):
            result={"isError":True,"content":[{"type":"text","text":json.dumps({"ok":False,"error":"AUTHORITY_UNAVAILABLE" if mode=="authority_down" else "APP_TOOL_DENIED",**({"data":"unexpected"} if mode=="forged_denial" else {})})}]}
        b=json.dumps({"jsonrpc":"2.0","id":q["id"],"result":result}).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
def ck(label,v):
    assert v,label
    checks.append(label)
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
env={"LUCH_MCP_ENDPOINT":"http://127.0.0.1:"+str(server.server_port)+"/mcp","LUCH_OWNER_GRANTED_OAUTH_TOKEN":"synthetic-fixture-token","LUCH_REGISTERED_REDIRECT_URI":m["redirect_uri"],"LUCH_OAUTH_CLIENT_ID":"fixture-client","LUCH_GRANTED_DEVICE_ID":"fixture-device","LUCH_GRANTED_TEST_FILE":"/synthetic/example.txt"}
def run(**kwargs):return check.run(m,sdk,env,fixture=True,**kwargs)
try:
    ck("pinned exact SDK bytes",hashlib.sha256(sdk).hexdigest()==check.SDK_SHA256)
    local_code,local=check.run(m,None,{},validate_only=True)
    ck("local manifest accepted before SDK access or credentials",local_code==0 and local["status"]=="LOCAL_INPUTS_VALID" and local["sdk_bytes_verified"] is False and local["core_launch_verified"] is False and not requests)
    ck("local check verifies exact supplied SDK without contacting configured endpoint",check.run(m,sdk,env,validate_only=True)[1]["sdk_bytes_verified"] is True and not requests)
    ck("local check rejects modified SDK bytes",check.run(m,sdk+b" ",{},validate_only=True)[1]["status"]=="SDK_PIN_MISMATCH" and not requests)
    ck("local check rejects incorrect manifest declarations",check.run({**m,"sdk_sha256":"0"*64},None,{},validate_only=True)[1]["status"]=="INVALID_MANIFEST" and not requests)
    ck("local check cannot stand in for requested execution",check.run(m,sdk,env,read=True,validate_only=True)[1]["status"]=="INVALID_LOCAL_OPTIONS" and not requests)
    ck("staging still requires SDK bytes",check.run(m,None,env)[1]["status"]=="SDK_FILE_REQUIRED" and not requests)
    ck("wrong pin makes no HTTP",check.run(m,sdk+b" ",env,fixture=True)[1]["status"]=="SDK_PIN_MISMATCH" and not requests)
    ck("metadata cannot elevate scope",check.run({**m,"requested_scope":"server_exec"},sdk,env,fixture=True)[1]["status"]=="INVALID_MANIFEST" and not requests)
    ck("manifest cannot claim OAuth registered",check.run({**m,"oauth_registered":True},sdk,env,fixture=True)[1]["status"]=="INVALID_MANIFEST" and not requests)
    ck("missing bearer stops before HTTP",check.run(m,sdk,{**env,"LUCH_OWNER_GRANTED_OAUTH_TOKEN":""},fixture=True)[1]["status"]=="STAGING_ENDPOINT_AND_CONSENT_REQUIRED" and not requests)
    ck("callback mismatch stops before HTTP",check.run(m,sdk,{**env,"LUCH_REGISTERED_REDIRECT_URI":"https://wrong.invalid/cb"},fixture=True)[1]["status"]=="REGISTERED_CLIENT_CONFIG_REQUIRED" and not requests)
    ck("nonfixture HTTP disallowed",check.run(m,sdk,env)[1]["status"]=="HTTPS_REQUIRED" and not requests)
    ck("legacy catalogue without availability metadata still works",run()[1]["status"]=="DISCOVERY_RETURNED" and len(requests)==1 and requests[0]["method"]=="tools/list")
    ck("read requires explicit resource",check.run(m,sdk,{**env,"LUCH_GRANTED_TEST_FILE":""},read=True,fixture=True)[1]["status"]=="EXPLICIT_TEST_RESOURCE_REQUIRED" and len(requests)==1)
    expected=hashlib.sha256(b"fixture content").hexdigest()
    code,res=run(read=True,expected=expected)
    ck("real SDK HTTP result matches",code==0 and res["status"]=="EXPECTED_RESULT_MATCH" and res["sha256"]==expected and res["core_launch_verified"] is False)
    ck("exact read arguments",requests[-1]["params"]=={"name":"files_read","arguments":{"deviceId":"fixture-device","path":"/synthetic/example.txt","operation":"read"}})
    ck("no result content or bearer printed","fixture content" not in json.dumps(res) and "synthetic-fixture-token" not in json.dumps(res))
    ck("wrong expected digest not success",run(read=True,expected="0"*64)[1]["status"]=="RESULT_MISMATCH")
    mode="revoked";n=len(requests)
    ck("no discovered grant means no call",run(read=True)[1]["status"]=="NO_FILES_READ_GRANT" and len(requests)==n+1)
    mode="disabled";n=len(requests)
    code,res=run()
    ck("listed disabled tool is unavailable during discovery",code==3 and res["status"]=="NO_FILES_READ_GRANT" and res["files_read_available"] is False and len(requests)==n+1)
    n=len(requests)
    ck("listed disabled tool stops before an explicit read",run(read=True)[1]["status"]=="NO_FILES_READ_GRANT" and len(requests)==n+1)
    mode="unavailable";n=len(requests)
    ck("listed unavailable tool stops before an explicit read",run(read=True)[1]["status"]=="NO_FILES_READ_GRANT" and len(requests)==n+1)
    mode="enabled";n=len(requests)
    ck("explicitly available tool supports discovery",run()[1]["status"]=="DISCOVERY_RETURNED" and len(requests)==n+1)
    mode="denied";ck("denied distinguished",run()[1]["status"]=="ACCESS_DENIED_OR_REVOKED")
    mode="unknown";n=len(requests)
    ck("503 call outcome unknown not retried",run(read=True)[1]["status"]=="OUTCOME_UNKNOWN" and len(requests)==n+2)
    mode="invalid_result";ck("invalid result not success",run(read=True)[1]["status"]=="OUTCOME_UNKNOWN")
    for mode in ("native_utf8","native_base64","native_text"):
        n=len(requests)
        code,res=run(read=True,expected=expected)
        ck(mode+" exact result accepted",code==0 and res["status"]=="EXPECTED_RESULT_MATCH" and res["sha256"]==expected and len(requests)==n+2)
    for mode in ("native_truncated","native_size","native_hash","native_error"):
        n=len(requests)
        ck(mode+" not success",run(read=True,expected=expected)[1]["status"]=="OUTCOME_UNKNOWN" and len(requests)==n+2)

    mode="native_other_path"
    for digest in (expected,None):
        n=len(requests)
        code,res=run(read=True,expected=digest)
        ck("native other path with identical bytes not success (digest="+str(digest is not None)+")",code!=0 and res["status"]=="OUTCOME_UNKNOWN" and len(requests)==n+2 and requests[-1]["params"]["arguments"]["path"]==env["LUCH_GRANTED_TEST_FILE"])

    mode="scope_denial";n=len(requests)
    code,res=check.verify_old_bearer(m,sdk,env,fixture=True)
    ck("R15.6 explicit MCP scope denial is a refusal not an unknown transport outcome",code==0 and res["probe"].get("scope_denial")=="APP_TOOL_DENIED" and len(requests)==n+1)
    mode="authority_down";n=len(requests)
    ck("authority unavailable is not revoke proof",check.verify_old_bearer(m,sdk,env,fixture=True)[0]==7 and len(requests)==n+1)
    mode="forged_denial";n=len(requests)
    ck("unexpected denial shape remains unknown",check.verify_old_bearer(m,sdk,env,fixture=True)[0]==7 and len(requests)==n+1)
    now=[1_000_000_000]
    def token(subject,expiry,key):
        encode=lambda v:base64.urlsafe_b64encode(json.dumps(v).encode()).decode().rstrip("=")
        return encode({"alg":"fixture"})+"."+encode({
            "iss":check.ISSUER,"sub":subject,"client_id":env["LUCH_OAUTH_CLIENT_ID"],"exp":expiry
        })+"."+key
    old_token=token("same-owner",now[0]+300,"first")
    new_token=token("same-owner",now[0]+600,"second")
    old={**env,"LUCH_OWNER_GRANTED_OAUTH_TOKEN":old_token}
    new={**env,"LUCH_OWNER_GRANTED_OAUTH_TOKEN":new_token}
    def start():
        global mode
        mode="reauth_active"
        return check.run(m,sdk,old,read=True,expected=expected,fixture=True)[1]
    def confirm():
        global mode
        mode="reauth_revoked";return True
    def renew(mode_after="reauth_renewed",cfg=None):
        global mode
        mode=mode_after;return new if cfg is None else cfg
    def check_cycle(initial=None,revoked=confirm,fresh=renew,original=old):
        first=start() if initial is None else initial
        reauth_requests.clear()
        return check.verify_reauthorization(m,sdk,original,first,expected,check.ISSUER,revoked,fresh,
                                           fixture=True,clock=lambda:now[0])
    code,res=check_cycle()
    ck("same original bearer denied both times and fresh bearer reads same file",code==0
       and res["status"]=="OLD_BEARER_DENIED_AFTER_REAUTHORIZATION" and reauth_requests==[
           (old_token,"tools/call"),(new_token,"tools/list"),(new_token,"tools/call"),(old_token,"tools/call")])
    result_json=json.dumps(res)
    ck("reauthorization receipt contains no bearer subject or callback",not any(t in result_json for t in
          (old_token,new_token,"same-owner","example.invalid","fixture content")))
    code,res=check_cycle(fresh=lambda:renew("reauth_revival"))
    ck("detect old bearer revival",code==6 and res["status"]=="OLD_BEARER_STILL_READS"
       and reauth_requests[-1]==(old_token,"tools/call"))
    code,res=check_cycle(fresh=lambda:renew(cfg={**new,"LUCH_OWNER_GRANTED_OAUTH_TOKEN":token("different-owner",now[0]+600,"third")}))
    ck("wrong reauthorization owner cannot become a positive control",code!=0
       and res["status"]=="NEW_CONSENT_CONTEXT_MISMATCH" and len(reauth_requests)==1)
    code,res=check_cycle(fresh=lambda:renew(cfg={**new,"LUCH_GRANTED_TEST_FILE":"/synthetic/other.txt"}))
    ck("different resource rejected before a fresh call",code!=0
       and res["status"]=="NEW_CONSENT_CONTEXT_MISMATCH" and len(reauth_requests)==1)
    code,res=check_cycle(fresh=lambda:renew(cfg=old))
    ck("identical bearer is not a new token",code!=0 and res["status"]=="NEW_CONSENT_CONTEXT_MISMATCH"
       and len(reauth_requests)==1)
    code,res=check_cycle(revoked=lambda:False)
    ck("explicit revoke confirmation is required",code!=0 and res["status"]=="REVOCATION_NOT_CHECKED" and not reauth_requests)
    code,res=check_cycle(initial={"status":"READ_RETURNED"})
    ck("exact initial result required",code!=0 and res["status"]=="INITIAL_FILE_NOT_VERIFIED" and not reauth_requests)
    code,res=check_cycle(fresh=lambda:renew("reauth_unavailable"))
    ck("fresh provider outage is not proof of reauthorization",code!=0
       and res["status"]=="FRESH_BEARER_READ_UNCONFIRMED" and len(reauth_requests)==3)
    def expire():
        now[0]+=301
        return renew()
    code,res=check_cycle(fresh=expire)
    ck("expired original is not successfully denied after reauthorization",code!=0
       and res["status"]=="TOKEN_EXPIRY_WINDOW_ELAPSED" and len(reauth_requests)==3)
    code,res=check_cycle(original={**old,"LUCH_OWNER_GRANTED_OAUTH_TOKEN":"opaque"})
    ck("unverifiable window makes no probe",code!=0 and res["status"]=="TOKEN_CONTEXT_UNAVAILABLE" and not reauth_requests)
    print(json.dumps({"passed":len(checks),"checks":checks,"mode":"real pinned SDK over isolated HTTP fixture; not Core"},indent=2))
finally:server.shutdown();server.server_close()
