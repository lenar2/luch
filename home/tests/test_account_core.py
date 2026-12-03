"""R93 loopback integration: actual Home HTTP + SQLite + OAuth/MCP fixture.
No external credentials, real provider, or production claim.
"""
import base64, hashlib, importlib.util, json, os, pathlib, tempfile, threading, time
import urllib.parse as u
import urllib.request as q
import urllib.error
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
spec=importlib.util.spec_from_file_location("home",pathlib.Path(__file__).resolve().parents[1]/"app/server.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
core=m.account_core
core.CLIENT_ID="11111111-2222-4333-8444-555555555555"
codes={};tokens={};calls=[];provider_events=[]
available={"a":True,"b":True,"c":True}
entered=threading.Event();release=threading.Event();block=[False]
ARTIFACT_ID = "a348b9b6-bb07-4d58-ae8a-5e378c7cc2e6"
ARTIFACT_BYTES = b"\x00exact fixture artifact\n\xff"
artifact_calls = []
artifact_arguments = []
artifact_projection = set()
artifact_available = {"a": True, "b": True, "c": True}
artifact_mode = "valid"
artifact_entered, artifact_release = threading.Event(), threading.Event()


def artifact_reply(sub, job_id, view=None):
    artifact_calls.append((sub, job_id))
    if job_id != ARTIFACT_ID or sub != "a":
        return {"ok": False, "error": "job_not_found", "private": "upstream-diagnostic"}
    digest = hashlib.sha256(ARTIFACT_BYTES).hexdigest()
    path = '/owned/fixture"\r\nX-Injected: true.bin' if artifact_mode == "unsafe-name" else "/owned/fixture.bin"
    data = base64.b64encode(ARTIFACT_BYTES).decode("ascii")
    out = {"ok": True, "provider": "luch.files.v0.1", "operation": "read", "result": {
        "path": path, "truncated": artifact_mode == "truncated", "encoding": "base64",
        "data": data.rstrip("=") if artifact_mode == "invalid-base64" else data,
        "size": 2 * 1024 * 1024 + 1 if artifact_mode == "oversized" else len(ARTIFACT_BYTES), "sha256": digest,
    }}
    raw = json.dumps(out, separators=(",", ": " if artifact_mode == "reformatted" else ":"), ensure_ascii=False)
    receipt = {"schema": "luch.core.native-result-bytes.v1", "jobId": job_id,
               "executionSubject": "b" if artifact_mode == "foreign-receipt" else "a", "deviceId": "fixture-device",
               "result": {"encoding": "utf8", "bytes": len(raw.encode()), "sha256": hashlib.sha256(raw.encode()).hexdigest()},
               "artifact": {"encoding": "base64-content", "bytes": len(ARTIFACT_BYTES), "sha256": digest}}
    if artifact_mode == "reformatted":
        raw = raw.replace('\": ', '\":', 1) + " "  # Same length and parsed JSON, different bytes.
    structured = out if artifact_mode != "conflict" else {**out, "provider": "fixture-conflicting-provider"}
    job = {"id": job_id, "tool": "files_read", "deviceId": "fixture-device", "state": "DONE", "error": "",
           "resultByteBinding": "UNATTESTED" if artifact_mode == "unattested" else "VERIFIED",
           "resultByteReceipt": receipt,
           "result": {"isError": False, "content": [{"type": "text", "text": raw}], "structuredContent": structured}}
    if view == "artifact-bytes-v1":
        job["resultProjection"] = view
        job["result"].pop("structuredContent")
    if artifact_mode == "blocked":
        artifact_entered.set()
        assert artifact_release.wait(8)
    return {"ok": True, "job": job}


class Fixture(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def reply(self,status,data,headers={}):
  raw=json.dumps(data).encode()
  self.send_response(status);self.send_header("Content-Type","application/json")
  self.send_header("Content-Length",str(len(raw)))
  for k,v in headers.items():self.send_header(k,v)
  self.end_headers();self.wfile.write(raw)
 def do_GET(self):
  token=self.headers.get("Authorization","").removeprefix("Bearer ")
  if self.path!="/oauth/userinfo" or token not in tokens:return self.reply(401,{})
  self.reply(200,{"sub":tokens[token]})
 def do_POST(self):
  raw=self.rfile.read(int(self.headers.get("Content-Length",0)))
  if self.path=="/oauth/token":
   f=u.parse_qs(raw.decode());code=f.get("code",[""])[0];entry=codes.pop(code,None)
   if not entry:return self.reply(400,{})
   sub,challenge,aud=entry
   ver=f.get("code_verifier",[""])[0]
   if core._b64(hashlib.sha256(ver.encode()).digest())!=challenge or f.get("client_id")!=[core.CLIENT_ID] or f.get("redirect_uri")!=[core.REDIRECT]:return self.reply(400,{})
   claim={"iss":core.ISSUER,"aud":aud,"client_id":core.CLIENT_ID,"sub":sub,"exp":int(time.time())+600}
   token="fixture."+core._b64(json.dumps(claim).encode())+".fixture"
   tokens[token]=sub;provider_events.append(("exchange",sub))
   return self.reply(200,{"access_token":token,"expires_in":600})
  token=self.headers.get("Authorization","").removeprefix("Bearer ")
  if self.path!="/mcp" or token not in tokens:return self.reply(401,{})
  sub=tokens[token];d=json.loads(raw);method=d["method"];provider_events.append((method,sub))
  if method=="initialize":result={"protocolVersion":"2025-03-26"}
  elif self.headers.get("Mcp-Session-Id")!="fixture-"+sub:return self.reply(400,{})
  elif method=="notifications/initialized":return self.reply(202,{})
  elif method=="tools/list":
   cursor=d.get("params",{}).get("cursor")
   job_properties = {"jobId": {"type": "string"}}
   if sub in artifact_projection:
    job_properties["view"] = {"type": "string", "enum": ["artifact-bytes-v1"]}
   result={"tools":[{"name":"device_list","_meta":{"luch/availability":"AVAILABLE" if available[sub] else "UNAVAILABLE","luch/enabled":available[sub]}}],"nextCursor":"page2"} if not cursor else {"tools":[
       {"name":"fixture_future_tool","_meta":{"luch/availability":"UNAVAILABLE","luch/enabled":False}},
       {"name":"job_status","inputSchema":{"type":"object","properties":job_properties},
        "_meta":{"luch/availability":"AVAILABLE" if artifact_available[sub] else "UNAVAILABLE","luch/enabled":artifact_available[sub]}},
   ]}
  elif method=="tools/call":
   if d["params"]["name"]=="job_status":
    arguments = d["params"]["arguments"]
    assert set(arguments) in ({"jobId"}, {"jobId", "view"})
    assert "view" not in arguments or (sub in artifact_projection and arguments["view"] == "artifact-bytes-v1")
    artifact_arguments.append((sub, arguments))
    result={"content":[{"type":"text","text":json.dumps(artifact_reply(sub,arguments["jobId"],arguments.get("view")))}]}
   else:
    assert d["params"]=={"name":"device_list","arguments":{}}
    calls.append(sub)
    if block[0]:entered.set();release.wait(8)
    result={"structuredContent":{"ok":True,"devices":[{"deviceName":sub+"-device","online":True,"executorKind":"mac","secret":"never-return"}]}}
  else:return self.reply(400,{})
  self.reply(200,{"jsonrpc":"2.0","id":d["id"],"result":result},{"Mcp-Session-Id":"fixture-"+sub})
fixture=ThreadingHTTPServer(("127.0.0.1",0),Fixture)
threading.Thread(target=fixture.serve_forever,daemon=True).start()
core.ISSUER="http://127.0.0.1:"+str(fixture.server_address[1])
core.mcp.ENDPOINTS["public"]=core.ISSUER+"/mcp"
class NoRedirect(q.HTTPRedirectHandler):
 def redirect_request(self,*a,**kw):return None
opener=q.build_opener(NoRedirect())
checks=[]
def check(name,condition):
 assert condition,name
 checks.append(name)
with tempfile.TemporaryDirectory() as d:
 m.DB=pathlib.Path(d)/"home.sqlite";m.initialize()
 server=m.BoundedServer(("127.0.0.1",0),m.Handler)
 threading.Thread(target=server.serve_forever,daemon=True).start()
 root="http://127.0.0.1:"+str(server.server_address[1])
 def req(path,data=None,session=None,csrf=None,method=None,origin=None,raw_response=False):
  h={"Origin":origin or m.PUBLIC_ORIGIN,"Sec-Fetch-Site":"same-origin","Content-Type":"application/json"}
  if session:h["Cookie"]=session
  if csrf:h["X-LUCH-CSRF"]=csrf
  r=q.Request(root+path,data=None if data is None else json.dumps(data).encode(),headers=h,method=method)
  try:
   with opener.open(r,timeout=12) as res:
    raw=res.read();return res.status,raw if raw_response else json.loads(raw) if raw else {},dict(res.headers)
  except urllib.error.HTTPError as e:
   raw=e.read();return e.code,raw if raw_response else json.loads(raw) if raw else {},dict(e.headers)
 def user(name):
  d={"username":name,"password":"Fixture-Only-Password-123","accepted_terms":True}
  assert req("/api/register",d)[0]==200
  d.pop("accepted_terms");status,body,headers=req("/api/login",d)
  assert status==200
  sid=headers["Set-Cookie"].split(";")[0]
  return sid,req("/api/state",session=sid)[1]["csrf"]
 def begin(sid,csrf,sub,code,aud=None):
  status,p,_=req("/api/core/link",{},sid,csrf);assert status==200
  query=u.parse_qs(u.urlsplit(p["authorization_url"]).query)
  assert query["code_challenge_method"]==["S256"] and query["client_id"]==[core.CLIENT_ID]
  codes[code]=(sub,query["code_challenge"][0],aud or core.mcp.ENDPOINTS["public"])
  return "/api/core/callback?"+u.urlencode({"state":query["state"][0],"code":code})
 def view(sid):return req("/api/core",session=sid)[1]
 def task(sid,csrf,rid):return req("/api/core/devices",{"id":rid,"consent":True},sid,csrf)
 def wait(sid,rid):
  for _ in range(100):
   rows=[j for j in view(sid)["jobs"] if j["id"]==rid]
   if rows and rows[0]["state"]!="pending":return rows[0]
   time.sleep(.04)
  raise AssertionError("pending timeout")
 a,ac=user("fixturea");b,bc=user("fixtureb")
 artifact_path = "/api/core/artifacts/" + ARTIFACT_ID
 check("anonymous_status",req("/api/core")[0]==401)
 check("artifact_requires_home_session",req(artifact_path,raw_response=True)[0]==401 and not artifact_calls)
 check("artifact_requires_core_link",req(artifact_path,session=a,raw_response=True)[0]==403 and not artifact_calls)
 check("csrf",req("/api/core/link",{},a)[0]==403)
 check("origin",req("/api/core/link",{},a,ac,origin="https://invalid.example")[0]==403)
 check("not_linked",task(a,ac,"1"*32)[0]==403)
 prev=core.CLIENT_ID;core.CLIENT_ID=""
 check("unavailable_client",req("/api/core/link",{},a,ac)[0]==503)
 core.CLIENT_ID=core.TELEGRAM_CLIENT
 check("telegram_client_rejected",req("/api/core/link",{},a,ac)[0]==503)
 core.CLIENT_ID=prev
 saved_settings_client=os.environ.get("LUCH_HOME_SETTINGS_CLIENT_ID")
 try:
  os.environ["LUCH_HOME_SETTINGS_CLIENT_ID"]=prev
  check("settings_client_not_execution_client",req("/api/core/link",{},a,ac)[0]==503)
 finally:
  if saved_settings_client is None:os.environ.pop("LUCH_HOME_SETTINGS_CLIENT_ID",None)
  else:os.environ["LUCH_HOME_SETTINGS_CLIENT_ID"]=saved_settings_client
 cb=begin(a,ac,"a","code-a")
 check("callback_head_no_exchange",req(cb,session=a,method="HEAD")[0]==405 and not provider_events)
 check("wrong_session_callback",req(cb,session=b)[2]["Location"].find("not-connected")>=0 and not provider_events)
 check("oauth_callback",req(cb,session=a)[2]["Location"].find("core=linked")>=0)
 check("callback_replay",req(cb,session=a)[2]["Location"].find("not-connected")>=0)
 v=view(a)
 check("full_observed_catalog",v["session_ready"] and [t["available"] for t in v["catalog"]["tools"]]==[True,False,True])
 check("no_token_in_view","fixture." not in json.dumps(v))
 check("consent_required",req("/api/core/devices",{"id":"1"*32,"consent":False},a,ac)[0]==400)
 check("accepted_task",task(a,ac,"1"*32)[0]==202)
 j=wait(a,"1"*32)
 check("read_result",j["state"]=="done" and j["result"]["devices"]==[{"name":"a-device","kind":"mac","online":True}])
 check("idempotent",task(a,ac,"1"*32)[0]==200 and calls==["a"])
 check("no_cross_account_history",view(b)["jobs"]==[] and not view(b)["linked"])
 cb=begin(b,bc,"a","code-same")
 check("duplicate_subject_denied","not-connected" in req(cb,session=b)[2]["Location"])
 cb=begin(b,bc,"b","code-bad-aud","https://wrong.example")
 check("audience_denied","not-connected" in req(cb,session=b)[2]["Location"])
 cb=begin(b,bc,"b","code-b")
 check("second_account_link","core=linked" in req(cb,session=b)[2]["Location"])
 check("second_account_task",task(b,bc,"1"*32)[0]==202 and wait(b,"1"*32)["result"]["devices"][0]["name"]=="b-device")
 before_artifact = view(a)["jobs"]
 check("head_has_no_core_read",req(artifact_path,session=a,method="HEAD",raw_response=True)[0]==405 and not artifact_calls)
 check("carrier_alias_only",req("/api/core/artifacts/rtr:fixture",session=a,raw_response=True)[0]==404 and not artifact_calls)
 single_lookup = [(method,"a") for method in ("initialize","notifications/initialized","tools/list","tools/list","tools/call")]
 first_operation = len(provider_events)
 status,content,headers=req(artifact_path,session=a,raw_response=True)
 check("verified_artifact_exact",status==200 and content==ARTIFACT_BYTES and artifact_calls==[("a",ARTIFACT_ID)])
 check("legacy_artifact_single_lookup",artifact_arguments==[("a",{"jobId":ARTIFACT_ID})]
       and provider_events[first_operation:]==single_lookup)
 check("artifact_download_headers",headers["Content-Type"]=="application/octet-stream"
       and headers["Content-Disposition"]=='attachment; filename="fixture.bin"'
       and headers["Cache-Control"]=="no-store" and headers["X-Content-Type-Options"]=="nosniff")
 check("artifact_repeat_read_only",req(artifact_path,session=a,raw_response=True)[:2]==(200,ARTIFACT_BYTES)
       and artifact_calls==[("a",ARTIFACT_ID)]*2 and view(a)["jobs"]==before_artifact and calls==["a","b"])
 artifact_projection.add("a")
 first_operation = len(provider_events)
 projected=req(artifact_path,session=a,raw_response=True)
 check("advertised_projection_single_lookup",artifact_arguments[-1]==("a",{"jobId":ARTIFACT_ID,"view":"artifact-bytes-v1"})
       and provider_events[first_operation:]==single_lookup)
 check("projected_artifact_exact",projected[:2]==(200,ARTIFACT_BYTES)
       and projected[2]["Content-Disposition"]==headers["Content-Disposition"] and view(a)["jobs"]==before_artifact)
 artifact_projection.remove("a")
 foreign = req(artifact_path,session=b,raw_response=True)
 missing = req(artifact_path[:-1]+"7",session=b,raw_response=True)
 check("foreign_artifact_indistinguishable_from_missing",foreign[:2]==missing[:2] and foreign[0]==404
       and b"upstream-diagnostic" not in foreign[1] and artifact_calls[-2:]==[("b",ARTIFACT_ID),("b",ARTIFACT_ID[:-1]+"7")])
 for artifact_mode in ("foreign-receipt","reformatted","conflict","truncated","unattested","invalid-base64","oversized"):
  rejected=req(artifact_path,session=a,raw_response=True)
  check("artifact_rejects_"+artifact_mode,rejected[0]==404 and ARTIFACT_BYTES not in rejected[1])
 artifact_mode = "unsafe-name"
 status,content,headers=req(artifact_path,session=a,raw_response=True)
 check("artifact_filename_is_path_free_and_header_safe",status==200 and content==ARTIFACT_BYTES
       and headers["Content-Disposition"]=='attachment; filename="fixture___X-Injected_ true.bin"'
       and "X-Injected" not in headers and "/owned/" not in headers["Content-Disposition"])
 artifact_mode = "valid"
 artifact_available["a"] = False
 count = len(artifact_calls)
 check("job_status_scope_must_be_available",req(artifact_path,session=a,raw_response=True)[0]==503 and len(artifact_calls)==count)
 artifact_available["a"] = True
 available["a"]=False
 check("fresh_discovery_task",task(a,ac,"2"*32)[0]==202)
 check("disabled_at_provider",wait(a,"2"*32)["state"]=="failed" and calls==["a","b"])
 # Fresh discovery must recover without a new login when availability returns.
 available["a"]=True
 check("recovered_without_relink",task(a,ac,"5"*32)[0]==202 and wait(a,"5"*32)["state"]=="done")
 block[0]=True
 check("inflight_accepted",task(a,ac,"3"*32)[0]==202 and entered.wait(5))
 check("disconnect",req("/api/core/revoke",{},a,ac)[0]==200)
 release.set();block[0]=False;time.sleep(.25)
 check("revoked_no_history",not view(a)["session_ready"] and view(a)["jobs"]==[])
 check("revoked_no_task",task(a,ac,"4"*32)[0]==403)
 check("other_account_intact",view(b)["session_ready"] and view(b)["jobs"][0]["result"]["devices"][0]["name"]=="b-device")
 with m.connect_db() as c:
  rows=c.execute("SELECT state,result FROM home_core_jobs WHERE id=?",("3"*32,)).fetchall()
  check("late_result_not_persisted",len(rows)==1 and rows[0]["state"]=="revoked" and rows[0]["result"] is None)
 # Composition tests: distinct settings bearer/client, same Home workspace subject.
 link=m.corelink
 link.config=lambda:("fixture-settings-client","https://api.lenarsalimov.ru/browser-bridge-v1/v1/settings/tools")
 prefs={}
 def settings_fixture(url,method="GET",form=None,body=None,token=None):
  if url==link.ISSUER+"/oauth/token":
   assert form["client_id"]=="fixture-settings-client" and form["redirect_uri"]==link.REDIRECT
   return {"access_token":"settings-fixture-"+form["code"],"expires_in":900,"token_type":"Bearer"}
  assert token.startswith("settings-fixture-")
  sub=token.removeprefix("settings-fixture-")
  if url==link.ISSUER+"/oauth/userinfo":return {"sub":sub}
  assert url==link.config()[1]
  if method=="PUT":prefs[sub]=body
  return {"ok":True,"account":sub,"revision":0,"tools":[]}
 link.json_request=settings_fixture
 def settings_authorize(sid,csrf,sub):
  status,p,_=req("/api/core-settings-connect",{},sid,csrf);assert status==200
  params=u.parse_qs(u.urlsplit(p["authorize_url"]).query)
  assert params["client_id"]==["fixture-settings-client"] and params["redirect_uri"]==[link.REDIRECT]
  cb="/api/core-settings-callback?"+u.urlencode({"state":params["state"][0],"code":sub})
  assert req(cb,session=sid)[0]==303
  return req("/api/core-settings-confirm",{"subject":sub},sid,csrf)
 check("task_first_settings_wrong_subject_denied",settings_authorize(b,bc,"a")[0]==409)
 check("task_first_settings_same_subject",settings_authorize(b,bc,"b")[0]==200)
 check("separate_settings_bearer",req("/api/core-settings",session=b)[1]["account"]=="b")
 check("settings_first_confirm",settings_authorize(a,ac,"a")[0]==200)
 cb=begin(a,ac,"c","cross-subject");check("settings_first_task_wrong_subject_denied","not-connected" in req(cb,session=a)[2]["Location"])
 cb=begin(a,ac,"a","same-subject");check("settings_first_task_same_subject","core=linked" in req(cb,session=a)[2]["Location"])
 check("settings_disconnect_leaves_task",req("/api/core-settings-disconnect",{},a,ac)[0]==200 and view(a)["session_ready"])
 check("task_disconnect_leaves_settings",req("/api/core/revoke",{},b,bc)[0]==200 and req("/api/core-settings",session=b)[1]["account"]=="b")
 artifact_mode = "blocked"
 pending_download = []
 release_download = threading.Thread(target=lambda:pending_download.append(req(artifact_path,session=a,raw_response=True)),daemon=True)
 release_download.start()
 check("artifact_read_in_flight",artifact_entered.wait(5))
 check("both_scopes_disconnected",req("/api/core/revoke",{},a,ac)[0]==200 and req("/api/core-settings",session=a)[0]==403)
 cb=begin(a,ac,"c","switch-after-unlink")
 check("new_subject_after_unlink", "core=linked" in req(cb,session=a)[2]["Location"])
 artifact_release.set()
 release_download.join(5)
 check("late_artifact_denied_after_relink",len(pending_download)==1 and pending_download[0][0]==403
       and ARTIFACT_BYTES not in pending_download[0][1])
 check("new_subject_cannot_read_previous_artifact",req(artifact_path,session=a,raw_response=True)[0]==404
       and artifact_calls[-1]==("c",ARTIFACT_ID))
 check("new_subject_cannot_see_previous_request_history", view(a)["session_ready"] and view(a)["jobs"]==[])
 before_retry=list(calls)
 check("old_request_retry_still_fenced",task(a,ac,"1"*32)[0]==409 and calls==before_retry)
 check("logout",req("/api/logout",{},b,bc)[0]==200 and req("/api/core",session=b)[0]==401)
 check("no_bearer_persisted",all(b"fixture." not in p.read_bytes() for p in pathlib.Path(d).glob("home.sqlite*")))
 server.shutdown()
fixture.shutdown()
print(json.dumps({"pass":len(checks),"checks":checks,"device_calls":calls,"provider_fixture":True},ensure_ascii=False))
