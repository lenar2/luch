"""Developer-side test using the existing source-pinned R15.6.1 SDK.
The Studio manifest is private metadata, NOT a registered OAuth client/grant.
Use an explicitly configured staging endpoint or the registered app's existing LUCH issuer and Core.
No credentials in the manifest, command arguments, or printed results.
"""
import argparse,base64,getpass,hashlib,hmac,http.client,json,os,re,secrets,sys,time,types,urllib.request,uuid,warnings
from urllib.parse import parse_qsl,urlencode
from pathlib import Path
from urllib.parse import urlsplit
SDK_REF="7fc4a54f1fdd3a037c4d07aefc3f53ca77936f49"
SDK_SHA256="0fb75debd4fbf7eb507ef07890e864cad1c87b7038e6f55d3f6f624e8a4a5a94"
FIELDS={"schema","app_id","name","redirect_uri","requested_scope","oauth_registered","sdk_ref","sdk_sha256"}
def validate(m):
    if not isinstance(m,dict) or set(m)!=FIELDS or m["schema"]!="luch.studio.sdk-config.v1" or m["sdk_ref"]!=SDK_REF or m["sdk_sha256"]!=SDK_SHA256 or m["requested_scope"]!="files_read" or m["oauth_registered"] is not False:
        raise ValueError("INVALID_MANIFEST")
    if not isinstance(m["app_id"],str) or not re.fullmatch(r"[a-f0-9]{32}",m["app_id"]):
        raise ValueError("INVALID_MANIFEST")
    if not isinstance(m["name"],str) or not isinstance(m["redirect_uri"],str):
        raise ValueError("INVALID_MANIFEST")
    u=urlsplit(m["redirect_uri"])
    if u.scheme!="https" or not u.hostname or u.username is not None or u.password is not None or u.fragment or not u.path.startswith("/"):
        raise ValueError("INVALID_MANIFEST")
ISSUER="https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1"
RESOURCE="https://api.lenarsalimov.ru/luch/core/mcp"
OAUTH_FIELDS={"schema","app_id","client_id","client_name","redirect_uri","issuer","authorization_endpoint","token_endpoint","scope","resource","grant_type","token_endpoint_auth_method","code_challenge_method","core_grant_verified"}

# The explicit fixture profile is used only by the isolated integration runner.
# No user-supplied issuer, arbitrary HTTP token endpoint or production fallback.
FIXTURE_ISSUER="https://p029-r6-fixture.invalid"
FIXTURE_RESOURCE="https://p029-r6.invalid/mcp"
FIXTURE_AUTH="http://issuer:8000/oauth/authorize"
FIXTURE_TOKEN="http://issuer:8000/oauth/token"

def validate_oauth(m,c,*,fixture=False):
    validate(m)
    issuer=FIXTURE_ISSUER if fixture else ISSUER
    auth=FIXTURE_AUTH if fixture else ISSUER+"/oauth/authorize"
    token=FIXTURE_TOKEN if fixture else ISSUER+"/oauth/token"
    resource=FIXTURE_RESOURCE if fixture else RESOURCE
    scope="files_read" if fixture else "openid email profile"
    if (not isinstance(c,dict) or set(c)!=OAUTH_FIELDS
        or c["schema"]!="luch.studio.oauth-client.v1" or c["app_id"]!=m["app_id"]
        or c["redirect_uri"]!=m["redirect_uri"] or c["issuer"]!=issuer
        or c["authorization_endpoint"]!=auth
        or c["token_endpoint"]!=token
        or c["resource"]!=resource or c["scope"]!=scope
        or c["grant_type"]!="authorization_code" or c["token_endpoint_auth_method"]!="none"
        or c["code_challenge_method"]!="S256" or c["core_grant_verified"] is not False
        or not isinstance(c["client_name"],str) or not isinstance(c["client_id"],str)):
        raise ValueError("OAUTH_CONFIG_MISMATCH")
    if str(uuid.UUID(c["client_id"]))!=c["client_id"].lower():
        raise ValueError("OAUTH_CLIENT_INVALID")
    if any(k in ("code","state","error","error_description","iss") for k,v in parse_qsl(urlsplit(c["redirect_uri"]).query,keep_blank_values=True)):
        raise ValueError("OAUTH_CALLBACK_RESERVED_QUERY")

def validate_install_handoff(handoff, manifest, config, *, fixture=False):
    keys={"ok","schema","install_id","configuration_revision","sdk_config","oauth_config","core_grant_created"}
    if (type(handoff) is not dict or set(handoff)!=keys or handoff["ok"] is not True
            or handoff["schema"]!="luch.studio.install-handoff.v1" or handoff["core_grant_created"] is not False
            or type(handoff["install_id"]) is not str or not re.fullmatch(r"[a-f0-9]{32}",handoff["install_id"])
            or type(handoff["configuration_revision"]) is not str or not re.fullmatch(r"[a-f0-9]{64}",handoff["configuration_revision"])
            or handoff["sdk_config"]!=manifest or handoff["oauth_config"]!=config):
        raise ValueError("INSTALL_HANDOFF_MISMATCH")
    validate_oauth(manifest,config,fixture=fixture)
    # This local comparison is not an issuer or resource grant attestation.


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None

class OAuthAttempt:
    """One local in-memory PKCE attempt; never exports or stores the bearer."""
    def __init__(self,m,c,*,fixture=False):
        validate_oauth(m,c,fixture=fixture)
        self.fixture=fixture
        self.config=dict(c)
        self.state=secrets.token_urlsafe(32)
        self.verifier=secrets.token_urlsafe(48)
        self.deadline=time.monotonic()+600
        self.used=False
    def url(self):
        if self.used:raise ValueError("OAUTH_ATTEMPT_USED")
        c=self.config
        challenge=base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).decode().rstrip("=")
        params={"client_id":c["client_id"],"redirect_uri":c["redirect_uri"],"response_type":"code","scope":c["scope"],"state":self.state,"code_challenge":challenge,"code_challenge_method":"S256"}
        params["resource"]=c["resource"]
        return c["authorization_endpoint"]+"?"+urlencode(params)
    def exchange(self,callback,opener=None):
        if self.used or time.monotonic()>self.deadline:raise ValueError("OAUTH_ATTEMPT_EXPIRED_OR_USED")
        self.used=True
        c=self.config
        verifier=self.verifier
        self.verifier=""
        if not isinstance(callback,str) or len(callback)>8192 or any(ord(x)<32 for x in callback):raise ValueError("OAUTH_CALLBACK_INVALID")
        got,want=urlsplit(callback),urlsplit(c["redirect_uri"])
        if got.fragment or (got.scheme,got.netloc,got.path)!=(want.scheme,want.netloc,want.path):raise ValueError("OAUTH_CALLBACK_INVALID")
        pairs=parse_qsl(got.query,keep_blank_values=True,max_num_fields=100)
        for pair in parse_qsl(want.query,keep_blank_values=True):
            if pair not in pairs:raise ValueError("OAUTH_CALLBACK_INVALID")
            pairs.remove(pair)
        params={}
        for k,v in pairs:
            if k in params or k not in ("code","state","error","error_description","iss"):raise ValueError("OAUTH_CALLBACK_INVALID")
            params[k]=v
        if not hmac.compare_digest(params.get("state","").encode(),self.state.encode()):raise ValueError("OAUTH_STATE_INVALID")
        if "error" in params:raise ValueError("OAUTH_CONSENT_NOT_GRANTED")
        if params.get("iss",c["issuer"])!=c["issuer"] or not params.get("code"):raise ValueError("OAUTH_CALLBACK_INVALID")
        fields={"grant_type":"authorization_code","code":params["code"],"client_id":c["client_id"],"redirect_uri":c["redirect_uri"],"code_verifier":verifier}
        fields["resource"]=c["resource"]
        body=urlencode(fields).encode()
        req=urllib.request.Request(c["token_endpoint"],body,{"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"})
        try:
            with (opener or urllib.request.build_opener(NoRedirect())).open(req,timeout=15) as response:
                raw=response.read(32769)
                if response.status!=200 or len(raw)>32768:raise ValueError("OAUTH_TOKEN_RESPONSE_INVALID")
                d=json.loads(raw)
        except (OSError,ValueError,TypeError,http.client.HTTPException):
            raise ValueError("OAUTH_EXCHANGE_UNCONFIRMED") from None
        if not isinstance(d,dict) or str(d.get("token_type","")).lower()!="bearer" or not isinstance(d.get("access_token"),str) or not d["access_token"] or any(ord(x)<33 for x in d["access_token"]):
            raise ValueError("OAUTH_TOKEN_RESPONSE_INVALID")
        return d["access_token"]

def interactive_oauth(m,c,env):
    attempt=OAuthAttempt(m,c)
    print("Open this URL in your browser and authorize ONLY your own app/account:",file=sys.stderr)
    print(attempt.url(),file=sys.stderr)
    print("Return from your developer-controlled callback. OAuth login is not a Core resource grant; authorize the exact resource separately in LUCH.",file=sys.stderr)
    with warnings.catch_warnings():
        warnings.simplefilter("error",getpass.GetPassWarning)
        callback=getpass.getpass("Paste the returned callback URL (hidden): ")
    token=attempt.exchange(callback)
    return {**env,"LUCH_MCP_ENDPOINT":c["resource"],"LUCH_OWNER_GRANTED_OAUTH_TOKEN":token,
            "LUCH_REGISTERED_REDIRECT_URI":c["redirect_uri"],"LUCH_OAUTH_CLIENT_ID":c["client_id"]}
# R15.6 uses HTTP 200 / MCP isError for an explicit app-scope denial.
# Keep the pinned SDK's validated response-ID/transport/no-retry behavior.
# Only this read-only checker interprets exact known denial codes; generic
# provider errors, uncertain transport, malformed replies remain unknown.
APP_SCOPE_DENIALS=frozenset(("APP_TOOL_DENIED","APP_RESOURCE_DENIED",
                            "APP_PATH_OR_OPERATION_DENIED","R12_EXTERNAL_AUTH_DENIED",
                            "APP_GRANT_REVOKED"))
def scoped_read_core(sdk,endpoint,token,*,require_https):
    class ScopedReadCore(sdk.LuchCore):
        last_scope_denial=None
        def request(self,method,params=None):
            self.last_scope_denial=None
            self.inspect_scope_denial=(method=="tools/call" and isinstance(params,dict)
                and params.get("name")=="files_read" and isinstance(params.get("arguments"),dict)
                and params["arguments"].get("operation")=="read")
            return super().request(method,params)
        def _decode_response(self,data,content_type,request_id):
            reply=super()._decode_response(data,content_type,request_id)
            result=reply.get("result")
            if not self.inspect_scope_denial or not isinstance(result,dict) or result.get("isError") is not True or result.get("structuredContent") is not None:
                return reply
            nodes=result.get("content")
            if not isinstance(nodes,list) or len(nodes)!=1 or not isinstance(nodes[0],dict) or nodes[0].get("type")!="text":
                return reply
            try:detail=json.loads(nodes[0]["text"])
            except (TypeError,ValueError,KeyError):return reply
            if (isinstance(detail,dict) and set(detail)=={"ok","error"} and detail["ok"] is False
                and isinstance(detail["error"],str) and detail["error"] in APP_SCOPE_DENIALS):
                self.last_scope_denial=detail["error"]
            return reply
    return ScopedReadCore(endpoint,token,require_https=require_https)

def _read_result_bytes(result,requested_path):
    """Decode a complete, successful read without trusting provider metadata."""
    if not isinstance(result,dict):
        return None
    if "provider" in result or "operation" in result or "result" in result:
        if (result.get("ok") is not True or result.get("provider")!="luch.files.v0.1"
            or result.get("operation")!="read" or "error" in result or "data" in result):
            return None
        payload=result.get("result")
        if not isinstance(payload,dict) or not {"path","size","sha256","truncated","encoding","data"} <= payload.keys():
            return None
        if not isinstance(payload["path"],str) or payload["path"] != requested_path or payload["truncated"] is not False:
            return None
    else:
        payload=result
    if ("ok" in payload and payload["ok"] is not True) or "error" in payload:
        return None
    if "truncated" in payload and payload["truncated"] is not False:
        return None
    if not isinstance(payload.get("data"),str):
        return None
    try:
        encoding=payload.get("encoding","utf8")
        if encoding=="utf8":
            data=payload["data"].encode("utf-8")
        elif encoding=="base64":
            data=base64.b64decode(payload["data"],validate=True)
        else:
            return None
    except (ValueError,UnicodeError):
        return None
    if "size" in payload and (type(payload["size"]) is not int or payload["size"]!=len(data)):
        return None
    if "sha256" in payload and payload["sha256"]!=hashlib.sha256(data).hexdigest():
        return None
    return data

def run(manifest,sdk_bytes,env,read=False,expected=None,fixture=False,validate_only=False,revoke_probe=False):
    mode="local_validation" if validate_only else ("isolated_fixture" if fixture else ("configured_public" if env.get("LUCH_MCP_ENDPOINT")==RESOURCE else "configured_staging"))
    base={"app_id":None,"mode":mode,"oauth_binding":"not_verified_by_checker","core_launch_verified":False}
    def out(code,status,**kw):return code,{**base,"status":status,**kw}
    if revoke_probe and not read:return out(2,"INVALID_LOCAL_OPTIONS")
    if validate_only and (read or expected is not None or fixture or revoke_probe):return out(2,"INVALID_LOCAL_OPTIONS")
    try:validate(manifest)
    except (TypeError,ValueError,KeyError):return out(2,"INVALID_MANIFEST")
    base["app_id"]=manifest["app_id"]
    if sdk_bytes is not None and hashlib.sha256(sdk_bytes).hexdigest()!=SDK_SHA256:return out(2,"SDK_PIN_MISMATCH")
    if validate_only:return out(0,"LOCAL_INPUTS_VALID",sdk_bytes_verified=sdk_bytes is not None)
    if sdk_bytes is None:return out(2,"SDK_FILE_REQUIRED")
    endpoint=env.get("LUCH_MCP_ENDPOINT","")
    token=env.get("LUCH_OWNER_GRANTED_OAUTH_TOKEN","")
    if not endpoint or not token:return out(2,"STAGING_ENDPOINT_AND_CONSENT_REQUIRED")
    # The actual token's client/grant are enforced by the existing gateway.
    # This local check does not attest issuer registration or token subject.
    if env.get("LUCH_REGISTERED_REDIRECT_URI")!=manifest["redirect_uri"] or not env.get("LUCH_OAUTH_CLIENT_ID"):
        return out(2,"REGISTERED_CLIENT_CONFIG_REQUIRED")
    try:
        u=urlsplit(endpoint)
        if fixture and not (endpoint=="http://gate:9260/mcp" or (u.scheme=="http" and u.hostname in ("127.0.0.1","::1") and u.path=="/mcp")):
            return out(2,"INVALID_FIXTURE_ENDPOINT")
        if not fixture and u.scheme!="https":return out(2,"HTTPS_REQUIRED")
    except ValueError:return out(2,"INVALID_ENDPOINT")
    dev,path=env.get("LUCH_GRANTED_DEVICE_ID"),env.get("LUCH_GRANTED_TEST_FILE")
    if read and (not dev or not path):return out(2,"EXPLICIT_TEST_RESOURCE_REQUIRED")
    if expected is not None and (not read or not re.fullmatch(r"[a-f0-9]{64}",expected)):
        return out(2,"INVALID_EXPECTED_SHA256")
    sdk=types.ModuleType("pinned_luch_core_sdk")
    exec(compile(sdk_bytes,"luch_core_sdk.py","exec"),sdk.__dict__)
    try:core=scoped_read_core(sdk,endpoint,token,require_https=not fixture)
    except ValueError:return out(2,"INVALID_SDK_CONFIGURATION")
    phase="discovery"
    try:
        if not revoke_probe:
            # The pinned SDK's tools() returns only names. Core keeps disabled
            # tools in its catalogue and describes their state in the descriptor.
            tools=core.request("tools/list").get("tools")
            if not isinstance(tools,list) or any(
                    not isinstance(tool,dict) or not isinstance(tool.get("name"),str) for tool in tools):
                raise sdk.LuchMcpError("MCP_TOOLS_INVALID")
            descriptor=next((tool for tool in tools if tool["name"]=="files_read"),None)
            if descriptor is None:return out(3,"NO_FILES_READ_GRANT",phase=phase)
            meta=descriptor.get("_meta")
            if isinstance(meta,dict) and (meta.get("luch/enabled",True) is not True
                                         or meta.get("luch/availability","AVAILABLE")!="AVAILABLE"):
                return out(3,"NO_FILES_READ_GRANT",phase=phase,files_read_available=False)
            if not read:return out(0,"DISCOVERY_RETURNED",files_read_available=True)
        phase="read"
        result=core.call("files_read",deviceId=dev,path=path,operation="read")
        data=_read_result_bytes(result,path)
        if data is None:
            return out(4,"OUTCOME_UNKNOWN",phase=phase)
        digest=hashlib.sha256(data).hexdigest()
        if expected is not None and digest!=expected:return out(5,"RESULT_MISMATCH",bytes=len(data),sha256=digest)
        return out(0,"EXPECTED_RESULT_MATCH" if expected is not None else "READ_RETURNED",bytes=len(data),sha256=digest)
    except sdk.LuchMcpError as e:
        if phase=="read" and e.code=="MCP_TOOL_REPORTED_ERROR" and core.last_scope_denial:
            return out(3,"ACCESS_DENIED_OR_REVOKED",phase=phase,scope_denial=core.last_scope_denial)
        if e.outcome_unknown:return out(4,"OUTCOME_UNKNOWN",phase=phase)
        if e.http_status in (401,403):return out(3,"ACCESS_DENIED_OR_REVOKED",phase=phase)
        return out(5,"SDK_REQUEST_FAILED",phase=phase,retryable=bool(e.retryable))
def verify_old_bearer(manifest,sdk_bytes,env,*,fixture=False):
    """One direct read with the original bearer; refusal is not proof of its cause."""
    code,result=run(manifest,sdk_bytes,env,read=True,fixture=fixture,revoke_probe=True)
    if code==3 and result["status"]=="ACCESS_DENIED_OR_REVOKED" and result.get("phase")=="read":
        return 0,{"status":"OLD_BEARER_DENIED","probe":result}
    if code==0 and result["status"]=="READ_RETURNED":
        return 6,{"status":"OLD_BEARER_STILL_READS","probe":result}
    return 7,{"status":"OLD_BEARER_DENIAL_UNCONFIRMED","probe":result}

def _probe_token_context(token, client_id, issuer, now):
    """Unverified claims only for matching the two probes and bounding their timing.
    The actual protected Core read is responsible for cryptographic verification.
    """
    if not isinstance(token,str) or len(token)>16384:
        raise ValueError("TOKEN_CONTEXT_UNAVAILABLE")
    parts=token.split(".")
    if len(parts)!=3 or any(not re.fullmatch(r"[A-Za-z0-9_-]+",p) for p in parts):
        raise ValueError("TOKEN_CONTEXT_UNAVAILABLE")
    claims=json.loads(base64.urlsafe_b64decode(parts[1]+"="*(-len(parts[1])%4)))
    if (type(claims) is not dict or claims.get("iss")!=issuer
            or claims.get("client_id")!=client_id or type(claims.get("sub")) is not str
            or not claims["sub"] or type(claims.get("exp")) is not int):
        raise ValueError("TOKEN_CONTEXT_UNAVAILABLE")
    if claims["exp"]<=now:
        raise ValueError("TOKEN_EXPIRY_WINDOW_ELAPSED")
    return claims["sub"],claims["exp"]

def verify_reauthorization(manifest,sdk_bytes,original_env,initial,expected,issuer,
                           confirm_revoked,reauthorize,*,fixture=False,clock=time.time):
    """Evidence from protected reads, not proof of the operator's grant mutation.
    The same original bearer stays in memory; no token, claims or callback is emitted.
    """
    env=dict(original_env)
    client=env.get("LUCH_OAUTH_CLIENT_ID")
    old=env.get("LUCH_OWNER_GRANTED_OAUTH_TOKEN")
    result={"status":"REAUTHORIZATION_UNCONFIRMED","core_launch_verified":False,
            "initial_read":initial.get("status"),"checks":{}}
    def finish(code,status):
        result["status"]=status
        return code,result
    if initial.get("status")!="EXPECTED_RESULT_MATCH" or initial.get("sha256")!=expected:
        return finish(7,"INITIAL_FILE_NOT_VERIFIED")
    def old_probe(name):
        # Need time on both sides of the actual request. A denial received after
        # expiry is not evidence that reauthorization failed to revive a live token.
        if expires<=clock():
            return 7,"TOKEN_EXPIRY_WINDOW_ELAPSED"
        code,report=verify_old_bearer(manifest,sdk_bytes,env,fixture=fixture)
        if expires<=clock():
            return 7,"TOKEN_EXPIRY_WINDOW_ELAPSED"
        result["checks"][name]=report["status"]
        return code,report["status"]
    try:
        subject,expires=_probe_token_context(old,client,issuer,clock())
        if not confirm_revoked():
            return finish(7,"REVOCATION_NOT_CHECKED")
        code,status=old_probe("original_after_revoke")
        if code!=0:
            return finish(code,status)
        fresh=reauthorize()
        if fresh is None:
            return finish(7,"REAUTHORIZATION_NOT_CHECKED")
        fixed=("LUCH_MCP_ENDPOINT","LUCH_REGISTERED_REDIRECT_URI","LUCH_OAUTH_CLIENT_ID",
               "LUCH_GRANTED_DEVICE_ID","LUCH_GRANTED_TEST_FILE")
        token=fresh.get("LUCH_OWNER_GRANTED_OAUTH_TOKEN")
        if token==old or any(fresh.get(k)!=env.get(k) for k in fixed):
            return finish(7,"NEW_CONSENT_CONTEXT_MISMATCH")
        new_subject,_=_probe_token_context(token,client,issuer,clock())
        if new_subject!=subject:
            return finish(7,"NEW_CONSENT_CONTEXT_MISMATCH")
        # Require a positive control on the same currently authorized resource
        # before retrying the original token after regrant.
        code,report=run(manifest,sdk_bytes,fresh,read=True,expected=expected,fixture=fixture)
        result["checks"]["fresh_after_reauthorization"]=report["status"]
        if code!=0 or report["status"]!="EXPECTED_RESULT_MATCH":
            return finish(7,"FRESH_BEARER_READ_UNCONFIRMED")
        code,status=old_probe("original_after_reauthorization")
        if code!=0:
            return finish(code,status)
        return finish(0,"OLD_BEARER_DENIED_AFTER_REAUTHORIZATION")
    except (ValueError,getpass.GetPassWarning,EOFError,KeyboardInterrupt) as e:
        status=str(e) if type(e) is ValueError and str(e) in ("TOKEN_CONTEXT_UNAVAILABLE","TOKEN_EXPIRY_WINDOW_ELAPSED") else "REAUTHORIZATION_UNCONFIRMED"
        return finish(7,status)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path,nargs="?",help="Studio manifest (not needed with --install-handoff)");p.add_argument("--sdk-file",type=Path)
    p.add_argument("--validate-only",action="store_true",help="validate the manifest and optionally verify the pinned SDK file locally")
    p.add_argument("--install-handoff",type=Path,help="use the public setup downloaded from the installed app in Home; other supplied configs must match")
    p.add_argument("--oauth-config",type=Path,help="use downloaded OAuth configuration and developer-controlled callback")
    p.add_argument("--read",action="store_true",help="explicitly read the authorized test file")
    p.add_argument("--verify-revoke",action="store_true",help="probe the same bearer after the owner revokes the exact resource grant")
    p.add_argument("--verify-reauthorize",action="store_true",help="verify the original still-unexpired bearer after manual revoke and same-app reauthorization")
    p.add_argument("--expected-sha256");p.add_argument("--isolated-fixture",action="store_true",help="only the existing isolated gate or loopback fixture")
    a=p.parse_args()
    interactive=bool(a.install_handoff or a.oauth_config)
    if a.manifest is None and not a.install_handoff:p.error("provide a Studio manifest or --install-handoff")
    if a.verify_reauthorize and (a.verify_revoke or not a.install_handoff or not a.read or not a.expected_sha256 or a.validate_only or a.isolated_fixture):p.error("--verify-reauthorize requires --install-handoff, --read and --expected-sha256; do not combine with --verify-revoke")
    if a.verify_revoke and (not interactive or not a.read or a.validate_only or a.isolated_fixture):p.error("--verify-revoke requires --install-handoff or --oauth-config, and --read")
    if interactive and (a.isolated_fixture or (a.validate_only and not a.install_handoff)):
        p.error("OAuth setup requires a real SDK check unless validating an install handoff offline")
    if a.sdk_file is None and (a.install_handoff or not a.validate_only):
        p.error("--sdk-file is required for an install handoff or a staging check")
    try:
        def load(path):return json.loads(path.read_text(encoding="utf-8"))
        handoff=load(a.install_handoff) if a.install_handoff else None
        if a.install_handoff and type(handoff) is not dict:
            raise ValueError("INSTALL_HANDOFF_MISMATCH")
        m=load(a.manifest) if a.manifest else handoff.get("sdk_config")
        b=a.sdk_file.read_bytes() if a.sdk_file is not None else None
        env=os.environ
        if interactive:
            config=load(a.oauth_config) if a.oauth_config else handoff.get("oauth_config")
            if a.install_handoff:validate_install_handoff(handoff,m,config)
            else:validate_oauth(m,config)
        if interactive and not a.validate_only:
            if hashlib.sha256(b).hexdigest()!=SDK_SHA256:raise ValueError("SDK_PIN_MISMATCH")
            if a.read and (not env.get("LUCH_GRANTED_DEVICE_ID") or not env.get("LUCH_GRANTED_TEST_FILE")):raise ValueError("EXPLICIT_TEST_RESOURCE_REQUIRED")
            if a.expected_sha256 is not None and (not a.read or not re.fullmatch(r"[a-f0-9]{64}",a.expected_sha256)):raise ValueError("INVALID_EXPECTED_SHA256")
            try:env=interactive_oauth(m,config,env)
            except (ValueError,getpass.GetPassWarning,EOFError,KeyboardInterrupt):
                print(json.dumps({"status":"OAUTH_NOT_COMPLETED","core_launch_verified":False}));return 2
        code,result=run(m,b,env,read=a.read,expected=a.expected_sha256,fixture=a.isolated_fixture,validate_only=a.validate_only)
        if interactive and not a.validate_only:result["oauth_exchange_completed"]=True
        if a.verify_reauthorize and code==0:
            print("Revoke the exact grant through LUCH; keep this process open.",file=sys.stderr)
            # Interactive only; never grant or revoke automatically.
            def ask(message,word):
                print(message,end="",flush=True,file=sys.stderr)
                return input()==word
            def renewed():
                if not ask("Type REAUTHORIZE to consent again to the same app and file (anything else cancels): ","REAUTHORIZE"):
                    return None
                return interactive_oauth(m,config,os.environ)
            code,result=verify_reauthorization(
                m,b,env,result,a.expected_sha256,config["issuer"],
                lambda:ask("After revocation type REVOKED (anything else cancels): ","REVOKED"),renewed)
        if a.verify_revoke and code==0:
            initial=result
            print(json.dumps(initial,ensure_ascii=False),file=sys.stderr)
            print("Revoke the exact resource grant in LUCH as its owner. Keep this process open; no new OAuth token will be requested.",file=sys.stderr)
            try:
                print("After owner revocation, type REVOKED to run one read with the original bearer (anything else cancels): ",end="",flush=True,file=sys.stderr)
                confirmation=input()
            except (EOFError,KeyboardInterrupt):confirmation=""
            if confirmation!="REVOKED":
                code,result=7,{"status":"REVOCATION_NOT_CHECKED","initial_read":initial,"core_launch_verified":False}
            else:
                code,probe=verify_old_bearer(m,b,env)
                result={"status":probe["status"],"initial_read":initial,"revocation_probe":probe["probe"],"owner_revocation_reported":True,"core_launch_verified":False}
    except (OSError,ValueError,UnicodeError):
        code,result=2,{"status":"CONFIGURATION_UNREADABLE","core_launch_verified":False}
    print(json.dumps(result,ensure_ascii=False));return code
if __name__=="__main__":sys.exit(main())
