"""Studio R1.3: disposable binding against existing R15.6.1 substrate.
Usage: python3 test_studio_core_binding.py STAGED_R156_DIR PINNED_SDK_FILE
Existing local Docker images, isolated networks, no public ports/production state.
"""
import argparse,hashlib,json,pathlib,shutil,sqlite3,subprocess,tempfile,sys,os
P=pathlib.Path
PIN={
"app/server.mjs":"295021b6d1066d1e7108d74720395cb600109fab17b5b21e6b1ff72564009ecd",
"app/authority-r15.py":"6bd4eed337d7154f1810bd4d96534c1c55232b589513dafcb95b3f675d492869",
"app/guarded-provider-r14.py":"a1872d246e08fb576316758edd7abc0cec895fefc11035241880da6a6375fc36",
"app/generate.mjs":"b801016ce166e4ff0316e89fe74b7ef64d6598f3cb17856b585e87885df61ea8",
"app/test-oauth-idp.mjs":"a4982bb13886366d557e4b672ecec6539dd9ece0ac929e7155d3d125b39923d6",
"app/pinned_ingress_gate.py":"22603144b72f1060d4e837b98e8337d278edf7d89dd3cde5d7582e38779a6292",
"tests/test_external_oauth_app.py":"14e4bd22d8ef02373fac6c57a3e1c52258ebfdadb8e6e2f14112d98baf9692ce",
"tests/synthetic_companion_worker.py":"3343b609e28a194bedfa26a85b03fc67e3aded6bd445db7659ce28ae05494536",
"run-r15-6-isolated.sh":"bc9c50d5ee417025f2e05cf4b4dd81a201562fb90514ca4d123f19bf3fe00952"}
SDK="0fb75debd4fbf7eb507ef07890e864cad1c87b7038e6f55d3f6f624e8a4a5a94"
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def swap(s,old,new):
    if s.count(old)!=1:raise RuntimeError("fixture anchor mismatch: "+old[:80])
    return s.replace(old,new,1)
def run_saved_manifest(stage,sdk,m):
    """Existing pinned isolated test issuer and shared Core; no live registration."""
    for path,sha in PIN.items():
        if digest(stage/path)!=sha:raise RuntimeError("source pin mismatch: "+path)
    if digest(sdk)!=SDK:raise RuntimeError("SDK pin mismatch")
    home=P(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="studio-sandbox-") as tmp:
        root=P(tmp)/"stage";shutil.copytree(stage,root,ignore=shutil.ignore_patterns("results","__pycache__"));(root/"results").mkdir()
        app=m["app_id"];client="studio-"+app;redirect=m["redirect_uri"]
        # Provision this single app into the existing TEST issuer and Core's
        # exact-client admission configuration at boot. Not dynamic/public registration.
        idp=root/"app/test-oauth-idp.mjs";s=idp.read_text()
        s=swap(s,"const CLIENT='p029-thirdparty-oauth-e2e';","const CLIENT="+json.dumps(client)+";")
        s=swap(s,"const REDIRECT='https://p029-developer-app.invalid/callback';","const REDIRECT="+json.dumps(redirect)+";")
        # RFC 6749: retain the existing redirect query when appending OAuth fields.
        # This is a private overlay on the pinned TEST issuer, never a live issuer change.
        s=swap(s,"redirect:REDIRECT+'?code='","redirect:REDIRECT+(REDIRECT.includes('?')?'&':'?')+'code='")
        idp.write_text(s)
        shutil.copyfile(sdk,root/"app/luch_core_sdk.py")
        shutil.copyfile(home/"frontend/studio-sdk-check.py",root/"tests/studio_sdk_check.py")
        (root/"tests/studio_manifest.json").write_text(json.dumps(m))
        test=root/"tests/test_external_oauth_app.py";s=test.read_text()
        s=swap(s,'CLIENT="p029-thirdparty-oauth-e2e"','MANIFEST=json.loads(Path("/tests/studio_manifest.json").read_text())\nCLIENT="studio-"+MANIFEST["app_id"]')
        s=swap(s,'REDIR="https://p029-developer-app.invalid/callback"','REDIR=MANIFEST["redirect_uri"]')
        s=swap(s,'parsed.netloc=="p029-developer-app.invalid"','redirect.startswith(REDIR+("&" if "?" in REDIR else "?")) and len(q.get("code",[]))==1 and not parsed.fragment')
        s=swap(s,' code=q["code"][0]',''' prefix=REDIR+("&" if "?" in REDIR else "?")
 suffix=parse_qs(redirect[len(prefix):],keep_blank_values=True) if redirect.startswith(prefix) else {}
 valid=not parsed.fragment and set(suffix)=={"code","state"} and suffix.get("state")==[state] and len(suffix.get("code",[]))==1 and bool(suffix["code"][0]) and q.get("code")==suffix.get("code") and q.get("state")==suffix.get("state")
 check("exact_registered_callback_query_retained_"+name,valid)
 if not valid:return None
 code=suffix["code"][0]''')
        s=swap(s,'st,form,_=http(I,"/authorize?"+urlencode(params),headers={"Cookie":cookie},method="GET")',
'''for field,value in (("client_id","other-client"),("redirect_uri",REDIR+"/wrong")):
  st,_,_=http(I,"/authorize?"+urlencode({**params,field:value}),headers={"Cookie":cookie},method="GET")
  check("reject_wrong_"+field+"_"+name,st==400)
 st,form,_=http(I,"/authorize?"+urlencode(params),headers={"Cookie":cookie},method="GET")''')
        s=swap(s,'check("authorize_"+name,st==200 and form.get("requested_scope")=="files_read",(st,form))','check("authorize_"+name,st==200 and form.get("requested_scope")==MANIFEST["requested_scope"] and form.get("client_id")==CLIENT)')
        s=swap(s,'return token.get("access_token")','''bearer=token.get("access_token")
 if bearer:
  import base64
  part=bearer.split(".")[1];claims=json.loads(base64.urlsafe_b64decode(part+"="*(-len(part)%4)))
  check("issued_client_bound_to_saved_app_"+name,claims.get("client_id")==CLIENT)
 return bearer''')
        start=s.index("def sdk_call(");end=s.index("# The app is physically",start)
        s=s[:start]+'''from studio_sdk_check import run as studio_check
def checker(token,dev,path,expected=None):
 env={"LUCH_MCP_ENDPOINT":C+"/mcp","LUCH_OWNER_GRANTED_OAUTH_TOKEN":token,
      "LUCH_REGISTERED_REDIRECT_URI":REDIR,"LUCH_OAUTH_CLIENT_ID":CLIENT,
      "LUCH_GRANTED_DEVICE_ID":dev,"LUCH_GRANTED_TEST_FILE":path}
 return studio_check(MANIFEST,Path("/tests/luch_core_sdk.py").read_bytes(),env,
     read=True,expected=hashlib.sha256(expected.encode()).hexdigest() if expected is not None else None,fixture=True)
def sdk_call(token,dev,path,label,expected):
 code,result=checker(token,dev,path,expected)
 check("studio_exported_checker_read_"+label,code==0 and result["status"]=="EXPECTED_RESULT_MATCH" and result["app_id"]==MANIFEST["app_id"],result)
 return result
'''+s[end:]
        s=swap(s,'check("old_oauth_token_a_loses_discovery",appA.tools()==[])','''check("old_oauth_token_a_loses_discovery",appA.tools()==[])
 status,receipt=checker(tokenA,"dev_p029_alpha","/synthetic/alpha.txt")
 check("studio_checker_denies_revoked_token",status==3 and receipt["status"] in ("NO_FILES_READ_GRANT","ACCESS_DENIED_OR_REVOKED"))''')
        s=swap(s,'report={"suite":"R15.6 third-party SDK + OAuth2 code PKCE + explicit owner consent + grant/revoke, two test users",','report={"suite":"Studio saved app + R15.6.1 SDK + actual isolated issuer/Core/Authority/provider", "app_id":MANIFEST["app_id"],"client_id":CLIENT,"redirect_uri":REDIR,')
        # Never print failing response details that could contain a code/cookie.
        s=swap(s,'[(k,str(v)[:130]) for k,v in notes.items()]','list(notes)')
        s=swap(s,'"failures":notes','"failures":list(notes)')
        s=swap(s,'st,who,_=http(I,"/health",method="GET")','''st,pin,_=http(C,"/health",method="GET")
check("pinned_gateway_health",st==200 and pin.get("pinned") is True)
st,_,_=http(C,"/v1/admin/revoke",{})
check("gateway_admin_route_closed",st==404)
st,who,_=http(I,"/health",method="GET")''')
        test.write_text(s)
        runner=root/"run-r15-6-isolated.sh";h=runner.read_text()
        # Existing isolated startup + existing pinned gateway, worker and app test.
        st=h.index('docker run --rm --network "$NET" --user "$UIDN:$GIDN" --read-only --memory 96m')
        gt=h.index('docker run -d --name "$NET-gate"')
        cut=h.index('CORE_IP=',gt)
        h=h[:st]+h[gt:cut]
        # The old ingress suite requires the earlier R15.2 grant seed. This
        # targeted run instead validates the pinned gateway via fresh owner consent.
        lines=h.splitlines(keepends=True)
        h="".join(line for line in lines if "/tests/test_ingress_gate.py" not in line and 'cp "$TMP/results/r15-5-ingress.json"' not in line)
        st=h.index(' if [ "$code" -ne 0 ];then');en=h.index(' for n in core authority provider issuer gate oldgate worker;do docker rm',st)
        h=h[:st]+h[en:]
        h=swap(h,'p029-b-model-fixture,p029-thirdparty-oauth-e2e','p029-b-model-fixture,'+client)
        h=swap(h,'cp "$ROOT/app/luch_core_sdk.py" "$TMP/tests/"','cp "$ROOT/app/luch_core_sdk.py" "$TMP/tests/"\ncp "$ROOT/tests/"{studio_manifest.json,studio_sdk_check.py} "$TMP/tests/"')
        runner.write_text(h)
        print("Studio registration/export/account isolation verified; isolated client:",client,flush=True)
        p=subprocess.run(["bash",str(runner)],timeout=100)
        report=root/"results/r15-6-network-isolated-developer.json"
        if report.exists():print(report.read_text(),flush=True)
        if p.returncode:raise SystemExit(p.returncode)
        assert report.exists()
        result=json.loads(report.read_text())
        assert result["total"]>=39 and result["passed"]==result["total"] and result["app_id"]==app
        return result
def main():
    a=argparse.ArgumentParser();a.add_argument("stage",type=P);a.add_argument("sdk",type=P);a.add_argument("--redirect-uri",default="https://studio-app.invalid/return");args=a.parse_args()
    for path,sha in PIN.items():
        if digest(args.stage/path)!=sha:raise RuntimeError("source pin mismatch: "+path)
    if digest(args.sdk)!=SDK:raise RuntimeError("SDK pin mismatch")
    home=P(__file__).resolve().parents[1]
    sys.path.insert(0,str(home/"app"))
    import developer_studio as studio
    import studio_sandbox as jobs
    os.environ["LUCH_STUDIO_ISOLATED_SANDBOX"]="1"
    with tempfile.TemporaryDirectory(prefix="studio-core-r13-") as tmp:
        db=sqlite3.connect(P(tmp)/"home.sqlite");db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON");db.execute("CREATE TABLE users(id TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO users VALUES(?)",[("developer-a",),("developer-b",)])
        studio.initialize(db);db.commit()
        data={"name":"Studio private reader","redirect_uri":args.redirect_uri,"requested_scope":"files_read","description":"Isolated read","intent_key":"a"*32}
        status,row=studio.post(db,"developer-a","/api/studio/register",data)
        assert status==201
        app=row["id"];m=studio.sdk_config(db,"developer-a",app)
        assert m and m["app_id"]==app and m["redirect_uri"]==data["redirect_uri"] and not m["oauth_registered"]
        assert studio.sdk_config(db,"developer-b",app) is None and not studio.view(db,"developer-b")["apps"]
        jobdata={"id":app,"intent_key":"d"*32,"synthetic_consent":True,"configuration_digest":studio.configuration_digest(m)}
        status,queued=jobs.start(db,"developer-a",jobdata)
        assert status==202 and queued["status"]=="queued"
        job,uid,saved=jobs.claim(db)
        assert uid=="developer-a" and saved==m and jobs.claim(db) is None
        db.close()
        result=run_saved_manifest(args.stage,args.sdk,saved)
        db=sqlite3.connect(P(tmp)/"home.sqlite")
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        assert studio.view(db,"developer-a")["apps"][0]["sandbox_receipt"] is None
        checks=[]
        def ck(label,ok):
            assert ok,label
            checks.append(label)
        for label,owner,report in (("other developer denied","developer-b",result),
                                  ("failed report denied","developer-a",{**result,"passed":0}),
                                  ("wrong app denied","developer-a",{**result,"app_id":"wrong"})):
            try:studio.record_isolated_sandbox_receipt(db,owner,m,report)
            except ValueError:ck(label,True)
            else:raise AssertionError(label)
        ck("actual local job claimed for exact saved manifest",job==queued["job_id"] and saved==m)
        ck("atomic job and actual network receipt committed",jobs.finish(db,job,uid,saved,result))
        ck("actual job readback passed",jobs.view(db,uid,app)["status"]=="passed")
        ck("no automatic duplicate job execution",jobs.claim(db) is None)
        listing=studio.view(db,"developer-a")["apps"][0]
        receipt=listing["sandbox_receipt"]
        ck("actual network report persisted",receipt["check_count"]==result["total"] and receipt["configuration_current"])
        ck("no claim of live grant",listing["oauth_status"]=="not_registered" and listing["execution_status"]=="not_connected")
        ck("safe historical metadata only",set(receipt)=={"mode","status","configuration_current","report_digest","check_count","recorded_at","independent"} and receipt["independent"] is False)
        ck("other developer cannot read receipt",studio.sandbox_receipt(db,"developer-b",app) is None)
        db.close()
        db=sqlite3.connect(P(tmp)/"home.sqlite")
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        ck("receipt survives reopening database",studio.sandbox_receipt(db,"developer-a",app)==receipt)
        changed={k:v for k,v in data.items() if k!="intent_key"}
        changed.update(id=app,redirect_uri="https://studio-app.invalid/changed")
        ck("edit marks historical receipt stale",studio.post(db,"developer-a","/api/studio/configure",changed)[0]==200 and not studio.sandbox_receipt(db,"developer-a",app)["configuration_current"])
        try:studio.record_isolated_sandbox_receipt(db,"developer-a",m,result)
        except ValueError:ck("stale config report denied",True)
        else:raise AssertionError("stale accepted")
        with db:db.execute("DELETE FROM users WHERE id=?",("developer-a",))
        ck("deleting account cascades receipt",db.execute("SELECT COUNT(*) FROM studio_sandbox_receipts").fetchone()[0]==0)
        db.close()
        print(json.dumps({"suite":"R1.6 actual isolated Core result custody and local job binding","passed":len(checks),"checks":checks,"receipt":receipt,"independent":False}),flush=True)
if __name__=="__main__":main()
