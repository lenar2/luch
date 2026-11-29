"""Owner-only HTTP contract. Fake transport is deliberately NOT model E2E."""
import importlib.util,json,pathlib,tempfile,threading,time,urllib.request,urllib.error
spec=importlib.util.spec_from_file_location("home",pathlib.Path(__file__).resolve().parents[1]/"app/server.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as d:
 m.DB=pathlib.Path(d)/"test.sqlite";m.initialize()
 server=m.BoundedServer(("127.0.0.1",0),m.Handler)
 threading.Thread(target=server.serve_forever,daemon=True).start()
 root="http://127.0.0.1:"+str(server.server_address[1])
 def call(path,data=None,session=None,csrf=None):
  h={"Origin":m.PUBLIC_ORIGIN,"Sec-Fetch-Site":"same-origin","Content-Type":"application/json"}
  if session:h["Cookie"]=session
  if csrf:h["X-LUCH-CSRF"]=csrf
  req=urllib.request.Request(root+"/api/"+path,data=None if data is None else json.dumps(data).encode(),headers=h)
  try:
   with urllib.request.urlopen(req,timeout=8) as r:return r.status,json.loads(r.read()),r.headers.get("Set-Cookie","")
  except urllib.error.HTTPError as e:return e.code,json.loads(e.read()),""
 def user(name):
  data={"username":name,"password":"Test-only-strong-password-123"}
  assert call("register",dict(data,accepted_terms=True))[0]==200
  code,_,cookie=call("login",data);assert code==200
  sid=cookie.split(";")[0]
  return sid,call("state",session=sid)[1]["csrf"]
 try:
  a,ac=user("owneragent");b,bc=user("otheragent")
  with m.connect_db() as c:m.agent.OWNER=c.execute("SELECT id FROM users WHERE username='owneragent'").fetchone()[0]
  # Simulate only the private socket boundary; no real ChatGPT called.
  m.agent.configured=lambda uid:uid==m.agent.OWNER
  started=threading.Event();release=threading.Event();calls=[]
  def fake(message,rid,uid,generation):
   assert uid == m.agent.OWNER and generation > 0
   calls.append(rid);started.set();release.wait(5);return "SYNTHETIC TEST REPLY"
  m.agent.transport=fake
  assert call("agent")[0]==401
  assert call("agent",session=b)[1]=={"configured":False,"status_configured":False,"authorized":False,"jobs":[],"tools_connected":False}
  assert call("agent/grant",{"consent":True},b,bc)[0]==403
  assert call("agent/grant",{"consent":True},a,"wrong")[0]==403
  assert call("agent/grant",{"consent":1},a,ac)[0]==400
  rid="a"*32;data={"id":rid,"message":"test"}
  assert call("agent/send",data,a,ac)[0]==403
  assert call("agent/grant",{"consent":True},a,ac)[0]==200
  assert call("agent/send",data,a,ac)[0]==202
  assert started.wait(3)
  assert call("agent/send",data,a,ac)[1]["state"]=="pending"
  assert call("agent/send",dict(data,message="changed"),a,ac)[0]==409
  assert call("agent/send",dict(data,id="b"*32),a,ac)[0]==409
  assert call("agent",session=b)[1]["jobs"]==[]
  release.set()
  for _ in range(50):
   jobs=call("agent",session=a)[1]["jobs"]
   if jobs and jobs[0]["state"]=="done":break
   time.sleep(.05)
  assert jobs[0]["reply"]=="SYNTHETIC TEST REPLY" and calls==[rid]
  assert call("agent/send",data,a,ac)[1]["state"]=="done"
  started.clear();release.clear()
  assert call("agent/send",dict(data,id="c"*32),a,ac)[0]==202
  assert started.wait(3)
  assert call("agent/revoke",{},a,ac)[0]==200
  assert call("agent",session=a)[1]["jobs"]==[]
  assert call("agent/send",dict(data,id="d"*32),a,ac)[0]==403
  release.set();time.sleep(.2)
  with m.connect_db() as c:
   row=c.execute("SELECT state,reply FROM agent_jobs WHERE id=?",("c"*32,)).fetchone()
   assert row["state"]=="failed" and row["reply"] is None
  assert call("agent/grant",{"consent":True},a,ac)[0]==200
  with m.connect_db() as c:c.execute("INSERT INTO agent_jobs VALUES(?,?,?,'pending',NULL,?)",("e"*32,m.agent.OWNER,"interrupted",int(time.time())))
  m.initialize()
  with m.connect_db() as c:assert c.execute("SELECT state FROM agent_jobs WHERE id=?",("e"*32,)).fetchone()["state"]=="failed"
  # HTTP session, CSRF and database are real. Only the provider is synthetic.
  status_path = "agent/core-status"
  req = {"id":"1"*32, "tool":"chat_bridge_status", "consent":True}
  def job_state(request_id):
   for _ in range(100):
    view = call("agent", session=a)[1]
    job = next(r for r in view["jobs"] if r["id"] == request_id)
    if job["state"] != "pending":
     return view,job
    time.sleep(.02)
   raise AssertionError("pending job did not finish")
  assert call(status_path,req,b,bc)[0] == 403
  assert call(status_path,dict(req, consent=False),a,ac)[0] == 400
  assert call(status_path,dict(req, tool="other"),a,ac)[0] == 400
  assert call(status_path,req,a,ac)[0] == 503
  view = call("agent",session=a)[1]
  assert not view["status_configured"] and not view["tools_connected"]
  assert all(job["id"] != req["id"] for job in view["jobs"])
  class BoundClient:
   owner_id = m.agent.OWNER
   calls = 0
   def call_tool(self,name,args):
    assert name == "chat_bridge_status" and args == {}
    self.calls += 1
    started.set()
    assert release.wait(4)
    return {"ok": True,"routes":[{"url":m.agent.THREAD,"thread":"P029-LUCH-HOME-AGENT-001","ready":False},
                                  {"url":"PRIVATE_OTHER_ROUTE"}]}
  client = BoundClient()
  m.agent.owner_core_client = client
  req["id"] = "2"*32
  assert call(status_path,req,a,ac)[0] == 202
  view,job = job_state(req["id"])
  assert job["state"] == "done" and job["receipt"]["ready"] is False
  assert isinstance(job["created"], int) and job["created"] > 0
  assert view["tools_connected"] and "PRIVATE_OTHER_ROUTE" not in json.dumps(view)
  assert call(status_path,req,a,ac)[1]["state"] == "done" and client.calls == 1
  assert call("agent/send",{"id":req["id"],"message":req["tool"]},a,ac)[0] == 409
  req["id"] = "3"*32
  started.clear();release.clear()
  assert call(status_path,req,a,ac)[0] == 202 and started.wait(2)
  assert call("agent/revoke",{},a,ac)[0] == 200
  assert call(status_path,req,a,ac)[0] == 403
  assert call("agent/grant",{"consent":True},a,ac)[0] == 200
  release.set();time.sleep(.2)
  view,job = job_state(req["id"])
  assert job["state"] == "failed" and not job["receipt"] and not view["tools_connected"]
  assert call(status_path,req,a,ac)[0] == 409
  assert call("logout",{},a,ac)[0]==200
  assert call("agent",session=a)[0]==401
  print(json.dumps({"status":"PASS","owner_only":True,"csrf":True,"duplicate_no_replay":True,"revocation_discards_late_reply":True,"interrupted_no_replay":True,"model_e2e":False,"transport":"synthetic"}))
 finally:
  release.set();server.shutdown();server.server_close()
