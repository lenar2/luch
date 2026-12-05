"""Compose actual Home DCR and the existing R15.6 issuer/Gateway/Core.
This is an isolated source-pinned release rehearsal; no production mutation.
The exact dynamically registered client is admitted by the staging operator at
Core boot, using the existing allowlist. It is not a dynamic production admission.
"""
import argparse,json,pathlib,shutil,subprocess,tempfile
from test_studio_core_binding import PIN,SDK,digest,swap
P=pathlib.Path
HOME=P(__file__).resolve().parents[1]
def issuer_overlay(s):
    # Reuse the pinned signing, login, owner consent, Authority and token paths.
    # DCR creates a public UUID at runtime; no fixed client or implicit grant.
    s=swap(s,"const CLIENT='p029-thirdparty-oauth-e2e';\nconst REDIRECT='https://p029-developer-app.invalid/callback';","const clients=new Map();")
    s=swap(s,"return x.client_id===CLIENT&&x.redirect_uri===REDIRECT&&x.resource===AUDIENCE;","return clients.has(x.client_id)&&clients.get(x.client_id).redirect_uris[0]===x.redirect_uri&&x.resource===AUDIENCE;")
    s=swap(s,"try{x=JSON.parse(raw)}catch{return reply(res,400,{error:'invalid_json'})}",'''try{x=req.headers['content-type']==='application/x-www-form-urlencoded'?Object.fromEntries(new URLSearchParams(raw)):JSON.parse(raw)}catch{return reply(res,400,{error:'invalid_json'})}''')
    s=swap(s," if(req.method==='POST'&&url.pathname==='/login'){",''' if(req.method==='POST'&&url.pathname==='/oauth/clients/register'){
  if(!x||typeof x.client_name!=='string'||!x.client_name||x.client_name.length>100||
     x.client_type!=='public'||x.token_endpoint_auth_method!=='none'||
     JSON.stringify(x.grant_types)!=='["authorization_code"]'||
     !Array.isArray(x.redirect_uris)||x.redirect_uris.length!==1||
     typeof x.redirect_uris[0]!=='string'||Object.keys(x).sort().join(',')!=='client_name,client_type,grant_types,redirect_uris,token_endpoint_auth_method')
    return reply(res,400,{error:'invalid_client_metadata'});
  let cb;try{cb=new URL(x.redirect_uris[0]);}catch{return reply(res,400,{error:'invalid_redirect'})}
  if(cb.protocol!=='https:'||cb.username||cb.password||cb.hash)return reply(res,400,{error:'invalid_redirect'});
  const client_id=crypto.randomUUID();
  const record={...x,client_id,response_types:['code']};
  clients.set(client_id,record);
  return reply(res,201,record);
 }
 if(req.method==='POST'&&url.pathname==='/login'){''')
    s=swap(s,"url.pathname==='/authorize'","(url.pathname==='/authorize'||url.pathname==='/oauth/authorize')")
    s=swap(s,"owner:user.username,client_id:CLIENT,","owner:user.username,client_id:args.client_id,")
    s=swap(s,"  const owner=users.find(y=>y.subject===user.sub);\n  let grant;","  const owner=users.find(y=>y.subject===user.sub);\n  const CLIENT=con.client_id, REDIRECT=con.redirect_uri;\n  if(!assertClient(con))return reply(res,400,{error:'client_not_registered'});\n  let grant;")
    s=swap(s,"redirect:REDIRECT+'?code='","redirect:REDIRECT+(REDIRECT.includes('?')?'&':'?')+'code='")
    s=swap(s,"url.pathname==='/token'","(url.pathname==='/token'||url.pathname==='/oauth/token')")
    s=swap(s,"client_id:CLIENT,session_id:random()","client_id:code.clientId,session_id:random()")
    s=swap(s,"  if(x.client_id!==CLIENT)return reply(res,403,{error:'other_client'});","  const CLIENT=x.client_id;\n  if(!clients.has(CLIENT))return reply(res,403,{error:'other_client'});")
    return s
def main():
    a=argparse.ArgumentParser();a.add_argument("stage",type=P);a.add_argument("sdk",type=P);a.add_argument("--private-install",action="store_true");a=a.parse_args()
    for path,sha in PIN.items():
        if digest(a.stage/path)!=sha:raise RuntimeError("source pin mismatch: "+path)
    if digest(a.sdk)!=SDK:raise RuntimeError("SDK pin mismatch")
    with tempfile.TemporaryDirectory(prefix="platform-dcr-") as tmp:
        root=P(tmp)/"stage";shutil.copytree(a.stage,root,ignore=shutil.ignore_patterns("results","__pycache__"));(root/"results").mkdir()
        first_user=HOME/"tests/first-user-onboarding-demo.patch"
        if digest(first_user)!="567e5c731dfedc7d0afabbd7c72e1c6e9b2fc16de3f5a9e8d68a2557579c3358":
            raise RuntimeError("R15.6.1 first-user overlay pin mismatch")
        # Apply the original signup/resource/worker overlay only after verifying the baseline.
        subprocess.run(["patch","--batch","--forward","-p1","-i",str(first_user)],cwd=root,check=True)
        idp=root/"app/test-oauth-idp.mjs";idp.write_text(issuer_overlay(idp.read_text()))
        shutil.copyfile(a.sdk,root/"app/luch_core_sdk.py")
        shutil.copyfile(HOME/"frontend/studio-sdk-check.py",root/"tests/studio_sdk_check.py")
        shutil.copyfile(HOME/"tests/platform_dcr_client.py",root/"tests/platform_dcr_client.py")
        runner=root/"run-r15-6-isolated.sh";h=runner.read_text()
        # DCR and Home run on the separate app network, not the internal Core network.
        # Move the existing network creation to immediately after issuer startup.
        nets='docker network create --internal "$CLIENT_NET" >/dev/null\n'
        connect='docker network connect --alias issuer "$CLIENT_NET" "$NET-issuer"\n'
        h=swap(h,nets,"");h=swap(h,connect,"")
        marker='docker run -d --name "$NET-authority"'
        pos=h.index(marker)
        registration=r'''
docker network create --internal "$CLIENT_NET" >/dev/null
docker network connect --alias issuer "$CLIENT_NET" "$NET-issuer"
docker run --rm --network "$CLIENT_NET" --user "$UIDN:$GIDN" --read-only --memory 112m --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,mode=1777 -e "PLATFORM_PRIVATE_INSTALL=$PLATFORM_PRIVATE_INSTALL" -e "PLATFORM_KEEP_PRIVATE_RESULT=$PLATFORM_PRIVATE_INSTALL" -v "$STUDIO_HOME:/home-source:ro" -v "$TMP/tests:/tests:ro" -v "$TMP/results:/results" python:3.12-slim python /tests/platform_dcr_client.py register
CLIENT="$(python3 - "$TMP/results/platform-registration.json" <<'PYID'
import json,sys,uuid
x=json.load(open(sys.argv[1]))["oauth"]["client_id"]
assert str(uuid.UUID(x))==x
print(x)
PYID
)"
'''
        h=h[:pos]+registration+h[pos:]
        h=swap(h,'p029-b-model-fixture,p029-thirdparty-oauth-e2e','p029-b-model-fixture,"$CLIENT"')
        # Preserve actual Core, Gateway, Authority and worker startup; remove only
        # unrelated historical regression blocks from this targeted run.
        st=h.index('docker run --rm --network "$NET" --user "$UIDN:$GIDN" --read-only --memory 96m')
        gt=h.index('docker run -d --name "$NET-gate"')
        cut=h.index('CORE_IP=',gt)
        h=h[:st]+h[gt:cut]
        h="".join(line for line in h.splitlines(keepends=True) if "/tests/test_ingress_gate.py" not in line and 'cp "$TMP/results/r15-5-ingress.json"' not in line)
        st=h.index(' if [ "$code" -ne 0 ];then');en=h.index(' for n in core authority provider issuer gate oldgate worker;do docker rm',st)
        h=h[:st]+h[en:]
        h=swap(h,'cp "$ROOT/app/luch_core_sdk.py" "$TMP/tests/"','cp "$ROOT/app/luch_core_sdk.py" "$TMP/tests/"\ncp "$ROOT/tests/"{studio_sdk_check.py,platform_dcr_client.py} "$TMP/tests/"')
        h=swap(h,'python /tests/test_external_oauth_app.py','python /tests/platform_dcr_client.py launch')
        h=swap(h,'-v "$TMP/fixtures/private/oauth-users.json:/private/oauth-users.json:ro" -v "$TMP/results:/results" python:3.12-slim python /tests/platform_dcr_client.py launch',
            '-v "$TMP/fixtures/private/oauth-users.json:/private/oauth-users.json:ro" -v "$TMP/fixtures/private/signup-invite.json:/private/signup-invite.json:ro" -v "$TMP/results:/results" -v "$STUDIO_HOME:/home-source:ro" python:3.12-slim python /tests/platform_dcr_client.py launch')
        h="".join(line for line in h.splitlines(keepends=True)
            if 'python /tests/test_first_user_signup.py' not in line and 'cp "$TMP/results/r15-first-user-signup.json"' not in line)
        h=swap(h,'cp "$TMP/results/r15-6-network-isolated-developer.json" "$ROOT/results/r15-6-network-isolated-developer.json"','cp "$TMP/results/platform-result.json" "$ROOT/results/platform-result.json"')
        runner.write_text(h)
        import os
        done=subprocess.run(["bash",str(runner)],env={**os.environ,"STUDIO_HOME":str(HOME),"PLATFORM_PRIVATE_INSTALL":"1" if a.private_install else "0"},timeout=100)
        if done.returncode:raise SystemExit(done.returncode)
        report=json.loads((root/"results/platform-result.json").read_text())
        required={"fresh_owner_not_preseeded","fresh_owner_self_signup","fresh_owner_invite_one_use",
            "exact_fresh_owner_consent_resource","fresh_owner_useful_sdk_result",
            "fresh_owner_original_bearer_denied","cross_user_fresh_to_b_explicit_denial",
            "cross_user_b_to_fresh_explicit_denial","owner_b_still_reads"}
        if a.private_install:
            required.update(("private_recipient_code_issued","private_recipient_handoff_exact",
                "private_developer_cannot_get_handoff","private_install_active_without_grant",
                "private_export_checked_before_consent","private_result_home_durable_readback",
                "private_result_same_run_idempotent","private_result_no_public_writer"))
        assert report["passed"]==report["total"]==len(report["checks"])
        assert required.issubset(report["checks"]) and all(report["checks"].values())
        print(json.dumps(report),flush=True)
if __name__=="__main__":main()
