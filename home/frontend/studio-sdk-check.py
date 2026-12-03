"""Developer-side test using the existing source-pinned R15.6.1 SDK.
The Studio manifest is private metadata, NOT a registered OAuth client/grant.
Use only an explicitly configured staging endpoint and owner-granted token.
No credentials in the manifest, command arguments, or printed results.
"""
import argparse,hashlib,json,os,re,sys,types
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
def run(manifest,sdk_bytes,env,read=False,expected=None,fixture=False,validate_only=False):
    mode="local_validation" if validate_only else ("isolated_fixture" if fixture else "configured_staging")
    base={"app_id":None,"mode":mode,"oauth_binding":"not_verified_by_checker","core_launch_verified":False}
    def out(code,status,**kw):return code,{**base,"status":status,**kw}
    if validate_only and (read or expected is not None or fixture):return out(2,"INVALID_LOCAL_OPTIONS")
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
    try:core=sdk.LuchCore(endpoint,token,require_https=not fixture)
    except ValueError:return out(2,"INVALID_SDK_CONFIGURATION")
    phase="discovery"
    try:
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
        if not isinstance(result,dict) or not isinstance(result.get("data"),str):
            return out(4,"OUTCOME_UNKNOWN",phase=phase)
        data=result["data"].encode("utf-8")
        digest=hashlib.sha256(data).hexdigest()
        if expected is not None and digest!=expected:return out(5,"RESULT_MISMATCH",bytes=len(data),sha256=digest)
        return out(0,"EXPECTED_RESULT_MATCH" if expected is not None else "READ_RETURNED",bytes=len(data),sha256=digest)
    except sdk.LuchMcpError as e:
        if e.outcome_unknown:return out(4,"OUTCOME_UNKNOWN",phase=phase)
        if e.http_status in (401,403):return out(3,"ACCESS_DENIED_OR_REVOKED",phase=phase)
        return out(5,"SDK_REQUEST_FAILED",phase=phase,retryable=bool(e.retryable))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path);p.add_argument("--sdk-file",type=Path)
    p.add_argument("--validate-only",action="store_true",help="validate the manifest and optionally verify the pinned SDK file locally")
    p.add_argument("--read",action="store_true",help="explicitly read the authorized test file")
    p.add_argument("--expected-sha256");p.add_argument("--isolated-fixture",action="store_true",help="only the existing isolated gate or loopback fixture")
    a=p.parse_args()
    if a.sdk_file is None and not a.validate_only:p.error("--sdk-file is required for a staging check")
    try:
        m=json.loads(a.manifest.read_text(encoding="utf-8"))
        b=a.sdk_file.read_bytes() if a.sdk_file is not None else None
        code,result=run(m,b,os.environ,read=a.read,expected=a.expected_sha256,fixture=a.isolated_fixture,validate_only=a.validate_only)
    except (OSError,ValueError,UnicodeError):
        code,result=2,{"status":"CONFIGURATION_UNREADABLE","core_launch_verified":False}
    print(json.dumps(result,ensure_ascii=False));return code
if __name__=="__main__":sys.exit(main())
