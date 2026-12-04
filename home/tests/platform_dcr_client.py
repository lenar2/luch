"""Actual Home registration + existing pinned SDK authorization and Core run."""
import base64,hashlib,http.client,json,os,pathlib,secrets,socket,sys,tempfile,threading,time
import urllib.request as u,urllib.error as e
from urllib.parse import urlsplit,parse_qs,urlencode
P=pathlib.Path
I="http://issuer:8000"; G="http://gate:9260"; AUD="https://p029-r6.invalid/mcp"
checks={}
def ck(k,v):
    checks[k]=bool(v)
    if not v:raise AssertionError(k)
def http(base,path,body=None,cookie=None,csrf=None,origin=None):
    headers={"Content-Type":"application/json","Accept":"application/json,text/event-stream"}
    if cookie:headers["Cookie"]=cookie
    if csrf:headers["X-LUCH-CSRF"]=csrf
    if origin:headers["Origin"]=origin
    req=u.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
    try:
        with u.urlopen(req,timeout=22) as r:status=r.status;raw=r.read();hdr=r.headers
    except e.HTTPError as ex:status=ex.code;raw=ex.read();hdr=ex.headers
    text=raw.decode()
    text=next((x[6:] for x in text.splitlines() if x.startswith("data: ")),text)
    return status,json.loads(text),hdr
def session(h):return h.get("Set-Cookie","").split(";")[0]
def install_for_recipient(req, dev, recipient, app, manifest, oauth):
    """The runnable fixture obtains the handoff from authenticated Home, not a local copy."""
    a,ac=dev;b,bc=recipient
    prefix="/api/studio/private/"
    st,code,_=req(prefix+"recipient-code",{},b,bc)
    ck("private_recipient_code_issued",st==201)
    st,invite,_=req(prefix+"invite",{"id":app["id"],"draft_revision":app["draft_revision"],
                                   "recipient_code":code["recipient_code"]},a,ac)
    ck("private_invite_for_saved_app",st==201 and invite["core_grant_created"] is False)
    proof={"invite":invite["invite"]}
    ck("private_developer_cannot_use_recipient_invite",req(prefix+"preview",proof,a,ac)[0]==404)
    st,preview,_=req(prefix+"preview",proof,b,bc)
    ck("private_preview_matches_saved_app",st==200 and preview["app"]["name"]==app["name"]
        and preview["app"]["requested_scope"]==manifest["requested_scope"]
        and preview["core_grant_created"] is False)
    ck("private_install_requires_confirmation",req(prefix+"install",{**proof,"confirmed":False},b,bc)[0]==400)
    st,installed,_=req(prefix+"install",{**proof,"confirmed":True},b,bc)
    ck("private_install_active_without_grant",st==201 and installed["install"]["core_grant_created"] is False)
    identity={"id":installed["install"]["id"]}
    ck("private_developer_cannot_get_handoff",req(prefix+"handoff",identity,a,ac)[0]==404)
    st,export,_=req(prefix+"handoff",identity,b,bc)
    ck("private_recipient_handoff_exact",st==200 and export["install_id"]==identity["id"]
        and export["configuration_revision"]==app["draft_revision"]
        and export["sdk_config"]==manifest and export["oauth_config"]==oauth
        and export["core_grant_created"] is False)
    return export

def configure_fixture_issuer(server):
    oauth=server.studio.studio_oauth
    oauth.ISSUER="https://p029-r6-fixture.invalid"
    oauth.REGISTRATION_ENDPOINT=I+"/oauth/clients/register"
    oauth.AUTHORIZATION_ENDPOINT=I+"/oauth/authorize"
    oauth.TOKEN_ENDPOINT=I+"/oauth/token"
    oauth.OAUTH_RESOURCE=AUD
    oauth.OAUTH_SCOPE="files_read"

def register():
    # Current Home server, current owner/session/CSRF, actual DCR HTTP issuer.
    sys.path.insert(0,"/home-source/app")
    with tempfile.TemporaryDirectory() as d:
        os.environ["LUCH_HOME_DB"]=d+"/home.sqlite"
        if os.environ.get("PLATFORM_PRIVATE_INSTALL")=="1":
            os.environ["LUCH_STUDIO_PRIVATE_PILOT"]="1"
        import server
        configure_fixture_issuer(server)
        for _ in range(40):
            try:
                if http(I,"/health")[0]==200:break
            except OSError:time.sleep(.25)
        else:raise RuntimeError("issuer not ready")
        server.initialize()
        home=server.BoundedServer(("127.0.0.1",0),server.Handler)
        t=threading.Thread(target=home.serve_forever,daemon=True);t.start()
        H="http://127.0.0.1:"+str(home.server_port)
        def req(path,body=None,cookie=None,csrf=None):
            return http(H,path,body,cookie,csrf,server.PUBLIC_ORIGIN)
        def signup(name):
            st,x,h=req("/api/register",{"username":name,"password":"isolated-studio-platform-password","accepted_terms":True})
            ck("home_registered_"+name,st==200 and bool(session(h)))
            return session(h),x["csrf"]
        try:
            a,ac=signup("platforma");b,bc=signup("platformb")
            st,x,_=req("/api/studio/register",{"name":"Private resource reader","redirect_uri":"https://studio-app.invalid/return?variant=platform","requested_scope":"files_read","description":"Private developer app","intent_key":"a"*32},a,ac)
            ck("studio_app_saved",st==201);appid=x["id"]
            st,view,_=req("/api/studio",cookie=a)
            app=view["apps"][0];data={"id":appid,"draft_revision":app["draft_revision"]}
            ck("studio_dcr_cross_owner_denied",req("/api/studio/oauth/register",data,b,bc)[0]==404)
            st,x,_=req("/api/studio/oauth/register",data,a,ac)
            ck("issuer_dynamic_client_registered",st==201 and x["registration"]["status"]=="registered")
            ident=x["registration"]["client_id"]
            ck("repeat_registration_same_identity",req("/api/studio/oauth/register",data,a,ac)[1]["registration"]["client_id"]==ident)
            st,m,_=req("/api/studio/sdk-config/"+appid,cookie=a);ck("manifest_downloaded",st==200)
            st,c,_=req("/api/studio/oauth-config/"+appid,cookie=a);ck("oauth_config_downloaded",st==200 and c["client_id"]==ident and c["app_id"]==appid)
            ck("other_home_account_cannot_export",req("/api/studio/oauth-config/"+appid,cookie=b)[0]==404 and req("/api/studio/sdk-config/"+appid,cookie=b)[0]==404)
            ck("registration_no_resource_grant",c["core_grant_verified"] is False and req("/api/studio",cookie=a)[1]["apps"][0]["execution_status"]=="not_connected")
            export=install_for_recipient(req,(a,ac),(b,bc),app,m,c) if server.studio.studio_install.enabled() else None
            if export and os.environ.get("PLATFORM_KEEP_PRIVATE_RESULT")=="1":
                import sqlite3
                target=P("/results/isolated-private-home.sqlite")
                assert not target.exists()
                with server.connect_db() as src, sqlite3.connect(target) as dst:
                    src.backup(dst)
                target.chmod(0o600)
            P("/results/platform-registration.json").write_text(json.dumps({"manifest":m,"oauth":c,"checks":checks,"private_handoff":export}))
            print("PLATFORM_DCR_HTTP_REGISTERED",len(checks),flush=True)
        finally:home.shutdown();home.server_close()
def persist_and_read_home_result(handoff, report):
    # This is the existing isolated trusted runner process, never an HTTP writer.
    old=P("/results/isolated-private-home.sqlite")
    if not old.is_file():
        return
    sys.path.insert(0,"/home-source/app")
    os.environ["LUCH_HOME_DB"]=str(old)
    os.environ["LUCH_STUDIO_PRIVATE_PILOT"]="1"
    import server
    from studio_private_result import record_isolated
    configure_fixture_issuer(server)
    studio=server.studio
    run_id=secrets.token_hex(16)
    def exact(c,uid,ident):
        return studio.studio_install._handoff(c,uid,ident,studio.draft_revision,
            studio.studio_oauth.export,studio.sdk_config)
    with server.connect_db() as c:
        uid=c.execute("SELECT id FROM users WHERE username='platformb'").fetchone()[0]
        other=c.execute("SELECT id FROM users WHERE username='platforma'").fetchone()[0]
        args={"install_handoff":handoff,"run_id":run_id,"sdk_result":report,"exact_handoff":exact}
        ck("private_result_committed",record_isolated(c,uid=uid,**args))
        ck("private_result_same_run_idempotent",not record_isolated(c,uid=uid,**args))
        for label, candidate, owner in (("other_account",args,other),
                ("changed_result",{**args,"sdk_result":{**report,"sha256":"0"*64}}, uid),
                ("wrong_revision",{**args,"install_handoff":{**handoff,"configuration_revision":"0"*64}},uid)):
            try:record_isolated(c,uid=owner,**candidate)
            except ValueError:ck("private_result_denies_"+label,True)
            else:ck("private_result_denies_"+label,False)
        ck("private_result_saved_one_row",c.execute("SELECT count(*) FROM studio_private_results").fetchone()[0]==1)
    # Fresh Home server connection and recipient sign-in after the stage boundary.
    home=server.BoundedServer(("127.0.0.1",0),server.Handler)
    thread=threading.Thread(target=home.serve_forever,daemon=True);thread.start()
    base="http://127.0.0.1:"+str(home.server_port)
    try:
        def login(name):
            st,x,h=http(base,"/api/login",{"username":name,
                "password":"isolated-studio-platform-password"},origin=server.PUBLIC_ORIGIN)
            ck("private_result_home_login_"+name,st==200 and bool(session(h)))
            return session(h),x["csrf"]
        a,_=login("platforma");b,bc=login("platformb")
        endpoint="/api/studio/private/installs"
        ck("private_result_anonymous_denied",http(base,endpoint)[0]==401)
        ck("private_result_not_shared_with_developer",http(base,endpoint,cookie=a)[1]["installs"]==[])
        st,out,_=http(base,endpoint,cookie=b)
        result=out["installs"][0]["last_test_result"]
        ck("private_result_home_durable_readback",st==200 and result["mode"]=="isolated_reference"
            and result["run_id"]==run_id and result["sha256"]==report["sha256"]
            and result["configuration_revision"]==handoff["configuration_revision"])
        st,_,_=http(base,"/api/studio/private/result",{"id":handoff["install_id"],"result":report},
                     b,bc,server.PUBLIC_ORIGIN)
        ck("private_result_no_public_writer",st in (400,404,405))
    finally:home.shutdown();home.server_close();old.unlink(missing_ok=True)

def launch():
    from studio_sdk_check import OAuthAttempt,run,validate_install_handoff,verify_old_bearer
    from luch_core_sdk import LuchCore,LuchMcpError
    registered=json.loads(P("/results/platform-registration.json").read_text());checks.update(registered["checks"])
    m,c=registered["manifest"],registered["oauth"];ident=c["client_id"]
    sdk=P("/tests/luch_core_sdk.py").read_bytes()
    users={x["username"]:x for x in json.loads(P("/private/oauth-users.json").read_text())}
    def login(name):
        st,x,h=http(I,"/login",{"username":name,"password":users[name]["password"]})
        ck("issuer_login_"+name,st==200 and bool(session(h)))
        return session(h)
    def authorize(name,cookie,config=None,*,approve=True,wrong_verifier=False,expected_owner=None,handoff=None):
        config=config or c
        manifest=m
        if handoff is not None:
            validate_install_handoff(handoff,m,config,fixture=True)
            ck("private_export_checked_before_consent",True)
            manifest,config=handoff["sdk_config"],handoff["oauth_config"]
        attempt=OAuthAttempt(manifest,config,fixture=True)
        path=urlsplit(attempt.url()).path+"?"+urlsplit(attempt.url()).query
        for field,value in (("client_id","unknown-client"),("redirect_uri",config["redirect_uri"]+"/wrong")):
            parts={k:v[0] for k,v in parse_qs(urlsplit(attempt.url()).query).items()};parts[field]=value
            ck("reject_"+field+"_"+name,http(I,"/oauth/authorize?"+urlencode(parts),cookie=cookie)[0]==400)
        st,form,_=http(I,path,cookie=cookie)
        ck("consent_for_dynamic_client_"+name,st==200 and form["client_id"]==config["client_id"] and form["requested_scope"]=="files_read")
        if expected_owner is not None:
            ck("exact_fresh_owner_consent_resource",form.get("device")==expected_owner["device"] and form.get("path")==expected_owner["path"])
        st,out,_=http(I,"/consent",{"consentId":form["consentId"],"csrf":form["csrf"],"approve":approve},cookie)
        if not approve:
            ck("explicit_decline_no_code_"+name,st==403 and out.get("error")=="consent_denied" and "redirect" not in out)
            return
        ck("explicit_owner_consent_"+name,st==200 and out["consent_accepted"] is True)
        code=parse_qs(urlsplit(out["redirect"]).query)["code"][0]
        if wrong_verifier:
            attempt.verifier="wrong-"+attempt.verifier
            try:attempt.exchange(out["redirect"])
            except ValueError:ck("issuer_pkce_wrong_verifier_denied",True)
            else:ck("issuer_pkce_wrong_verifier_denied",False)
            return
        verifier=attempt.verifier
        bearer=attempt.exchange(out["redirect"])
        st,replay,_=http(I,"/token",{"grant_type":"authorization_code","client_id":config["client_id"],
            "redirect_uri":config["redirect_uri"],"code":code,"code_verifier":verifier,"resource":AUD})
        ck("issuer_code_one_use_"+name,st==400 and replay.get("error")=="invalid_grant")
        raw=bearer.split(".")[1];claims=json.loads(base64.urlsafe_b64decode(raw+"="*(-len(raw)%4)))
        ck("signed_token_dynamic_identity_"+name,claims["client_id"]==config["client_id"] and claims["aud"]==AUD)
        if expected_owner is not None:
            ck("fresh_owner_token_subject_matches_invitation",claims["sub"]==expected_owner["subject"])
        try:attempt.exchange(out["redirect"])
        except ValueError:ck("local_attempt_one_use_"+name,True)
        else:ck("local_attempt_one_use_"+name,False)
        return bearer
    for host in ("core","authority","provider","oldgate"):
        try:socket.getaddrinfo(host,None)
        except socket.gaierror:ck("app_cannot_resolve_"+host,True)
        else:ck("app_cannot_resolve_"+host,False)
    st,pin,_=http(G,"/health");ck("gateway_pinned",st==200 and pin.get("pinned") is True)
    a=login("owner-one");b=login("owner-two")
    authorize("decline",a,approve=False)
    authorize("bad-pkce",a,wrong_verifier=True)
    ta=authorize("owner-one",a);tb=authorize("owner-two",b)
    # A second registered client with signed consent is still not Core-admitted.
    st,other,_=http(I,"/oauth/clients/register",{"client_name":"Not admitted test app",
        "redirect_uris":[c["redirect_uri"]],"client_type":"public",
        "token_endpoint_auth_method":"none","grant_types":["authorization_code"]})
    ck("second_dynamic_client_distinct",st==201 and other["client_id"]!=ident)
    tc=authorize("unadmitted",a,{**c,"client_id":other["client_id"]})
    try:LuchCore(G+"/mcp",tc).tools()
    except LuchMcpError as ex:ck("registered_but_unadmitted_client_denied",ex.http_status==401)
    else:ck("registered_but_unadmitted_client_denied",False)
    def read_env(token,device,path,client=ident):
        return {"LUCH_MCP_ENDPOINT":G+"/mcp","LUCH_OWNER_GRANTED_OAUTH_TOKEN":token,"LUCH_REGISTERED_REDIRECT_URI":c["redirect_uri"],"LUCH_OAUTH_CLIENT_ID":client,"LUCH_GRANTED_DEVICE_ID":device,"LUCH_GRANTED_TEST_FILE":path}
    def read(token,device,path,expected):
        return run(m,sdk,read_env(token,device,path),read=True,expected=hashlib.sha256(expected.encode()).hexdigest(),fixture=True)
    for label,token,device,path in (("a",ta,"dev_p029_gamma","/synthetic/gamma.txt"),("b",tb,"dev_p029_alpha","/synthetic/alpha.txt")):
        code,result=verify_old_bearer(m,sdk,read_env(token,device,path),fixture=True)
        ck("cross_user_"+label+"_explicit_denial",code==0 and result["probe"].get("scope_denial")=="APP_RESOURCE_DENIED")
    sa,ra=read(ta,"dev_p029_alpha","/synthetic/alpha.txt","R13_SYNTHETIC_ALPHA_RESOURCE")
    sb,rb=read(tb,"dev_p029_gamma","/synthetic/gamma.txt","R13_SYNTHETIC_GAMMA_RESOURCE")
    ck("actual_sdk_owner_a_result",sa==0 and ra["status"]=="EXPECTED_RESULT_MATCH")
    ck("actual_sdk_owner_b_result",sb==0 and rb["status"]=="EXPECTED_RESULT_MATCH")
    # Original R15.6.1 invite-only signup, using this dynamically issued app.
    inv=json.loads(P("/private/signup-invite.json").read_text())
    name="firstuser_"+secrets.token_hex(5);password=secrets.token_urlsafe(24)
    creds={"username":name,"password":password}
    ck("fresh_owner_not_preseeded",http(I,"/login",creds)[0]==401)
    ck("fresh_owner_invalid_invite_denied",http(I,"/signup",{**creds,"invite":"wrong"})[0]==403)
    st,x,_=http(I,"/signup",{**creds,"invite":inv["invite"]})
    ck("fresh_owner_self_signup",st==201 and x.get("requires_login") is True)
    ck("fresh_owner_invite_one_use",http(I,"/signup",{**creds,"username":"seconduser_"+secrets.token_hex(4),"invite":inv["invite"]})[0]==409)
    ck("fresh_owner_bad_password_denied",http(I,"/login",{**creds,"password":"incorrect"})[0]==401)
    st,x,h=http(I,"/login",creds);fresh=session(h)
    ck("fresh_owner_login",st==200 and bool(fresh))
    tf=authorize("fresh-owner",fresh,expected_owner=inv,handoff=registered.get("private_handoff"))
    ck("fresh_owner_only_file_tool",LuchCore(G+"/mcp",tf).tools()==["files_read"])
    for label,token,device,path in (("fresh_to_b",tf,"dev_p029_gamma","/synthetic/gamma.txt"),("b_to_fresh",tb,inv["device"],inv["path"])):
        code,result=verify_old_bearer(m,sdk,read_env(token,device,path),fixture=True)
        ck("cross_user_"+label+"_explicit_denial",code==0 and result["probe"].get("scope_denial")=="APP_RESOURCE_DENIED")
    sf,rf=read(tf,inv["device"],inv["path"],"R15_FIRST_USER_ONBOARDING_RESOURCE")
    ck("fresh_owner_useful_sdk_result",sf==0 and rf["status"]=="EXPECTED_RESULT_MATCH")
    if registered.get("private_handoff") is not None:
        persist_and_read_home_result(registered["private_handoff"],rf)
    st,rev,_=http(I,"/revoke-consent",{"client_id":ident},fresh)
    ck("fresh_owner_revokes",st==200 and rev.get("revoked") is True)
    code,probe=verify_old_bearer(m,sdk,read_env(tf,inv["device"],inv["path"]),fixture=True)
    ck("fresh_owner_original_bearer_denied",code==0 and probe["probe"].get("scope_denial")=="APP_TOOL_DENIED")
    ck("fresh_owner_old_bearer_discovery_empty",LuchCore(G+"/mcp",tf).tools()==[])
    ck("fresh_owner_login_survives_revocation",http(I,"/login",creds)[0]==200)
    st,rev,_=http(I,"/revoke-consent",{"client_id":ident},a)
    ck("owner_a_revoked",st==200 and rev.get("revoked") is True)
    code,probe=verify_old_bearer(m,sdk,read_env(ta,"dev_p029_alpha","/synthetic/alpha.txt"),fixture=True)
    ck("old_original_bearer_explicit_denial",code==0 and probe["status"]=="OLD_BEARER_DENIED" and probe["probe"].get("scope_denial")=="APP_TOOL_DENIED")
    ck("old_bearer_discovery_empty",LuchCore(G+"/mcp",ta).tools()==[])
    sb2,rb2=read(tb,"dev_p029_gamma","/synthetic/gamma.txt","R13_SYNTHETIC_GAMMA_RESOURCE")
    ck("owner_b_still_reads",sb2==0 and rb2["sha256"]==rb["sha256"])
    report={"passed":len(checks),"total":len(checks),"checks":checks,"app_id":m["app_id"],"client_id":ident,"resource_result_a":ra["sha256"],"resource_result_b":rb["sha256"],"resource_result_fresh":rf["sha256"],"mode":"actual isolated Home DCR issuer PKCE SDK Gateway Core Authority guarded provider; synthetic owners/resources; operator boot admission","independent":False}
    P("/results/platform-result.json").write_text(json.dumps(report))
    print("PLATFORM_DCR_CORE_E2E",len(checks),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="register":register()
    elif sys.argv[1]=="launch":launch()
    else:raise SystemExit(2)
