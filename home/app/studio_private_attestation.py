"""Private-app file receipt gate for the existing trusted Core/Authority writer.

Not a transport, issuer, consent action, or database writer. A caller must be
the existing authenticated Core adapter and hold the *same* authorization
fence that orders revocation against the final receipt write. Do not expose
this verifier as a request handler or accept externally submitted reports.
"""
from dataclasses import dataclass, fields
import hashlib
import json
import re

from native_file_result import ARTIFACT_VIEW, verify_native_file


APP_RESOURCE = "https://api.lenarsalimov.ru/luch/core/mcp"
ATTESTATION_SCHEMA = "luch.studio.private-file-binding.v1"


class UnverifiedPrivateResult(ValueError):
    pass


def require(condition):
    if not condition:
        raise UnverifiedPrivateResult("PRIVATE_RESULT_NOT_VERIFIED")


@dataclass(frozen=True)
class Scope:
    # Construct only from the verified install, subject mapping and actual grant,
    # never from fields claimed by the app or by a browser.
    subject: str
    install_id: str
    app_id: str
    configuration_revision: str
    client_id: str
    grant_id: str
    generation: int
    device_id: str
    path: str
    audience: str = APP_RESOURCE
    operation: str = "files_read"


def _identity(scope):
    require(type(scope) is Scope)
    for k in ("subject", "client_id", "device_id", "grant_id", "path"):
        v = getattr(scope, k)
        require(type(v) is str and 0 < len(v) <= 1024 and all(ord(ch) >= 32 for ch in v))
    require(re.fullmatch(r"[a-zA-Z0-9_-]{32}",scope.install_id or ""))
    require(re.fullmatch(r"[a-f0-9]{32}",scope.app_id or ""))
    require(re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",scope.client_id))
    require(re.fullmatch(r"[a-f0-9]{64}",scope.configuration_revision or ""))
    require(scope.audience == APP_RESOURCE and scope.operation == "files_read")
    require(type(scope.generation) is int and scope.generation > 0)
    require(scope.path.startswith("/") and not scope.path.endswith("/"))
    require(not any(x in (".","..","") for x in scope.path[1:].split("/")))
    return {f.name:getattr(scope,f.name) for f in fields(scope)}


def bind_installed_grant(handoff, authority_scope):
    """Match the server-derived install export to a separately verified grant.

    The install export has neither issuer subject nor grant. A normal Home
    session/export cannot be substituted for an Authority scope.
    """
    try:
        require(type(handoff) is dict and handoff["ok"] is True)
        require(handoff["schema"] == "luch.studio.install-handoff.v1")
        s = _identity(authority_scope)
        sdk,oauth = handoff["sdk_config"],handoff["oauth_config"]
        require(sdk["schema"] == "luch.studio.sdk-config.v1" and
                oauth["schema"] == "luch.studio.oauth-client.v1")
        require((handoff["install_id"], handoff["configuration_revision"]) ==
                (s["install_id"], s["configuration_revision"]))
        require(sdk["app_id"] == oauth["app_id"] == s["app_id"])
        require(sdk["requested_scope"] == s["operation"] and
                oauth["resource"] == s["audience"] and oauth["client_id"] == s["client_id"])
        return authority_scope
    except (AttributeError,KeyError,TypeError,ValueError,RecursionError):
        raise UnverifiedPrivateResult("PRIVATE_RESULT_NOT_VERIFIED") from None


def verify_for_fenced_write(admitted, current, job_id, reply):
    """Return bounded result metadata, never file bytes, path, subject or bearer.

    `admitted` is the previously authorized job envelope. `current` is the
    reread under the authoritative final fence, None if revoked, expired,
    unlinked or unavailable. Return does not release that fence: the
    authorized caller has to commit while still holding it. Existing native
    receipts that carry only subject/device are explicitly rejected.
    """
    try:
        scope = _identity(admitted)
        require(_identity(current) == scope)
        job = reply["job"]
        binding = job["privateBinding"]
        require(type(binding) is dict and set(binding) == set(scope) | {"schema", "job_id"})
        require(binding["schema"] == ATTESTATION_SCHEMA and binding["job_id"] == job_id)
        require(type(binding["generation"]) is int and
                all(type(binding[k]) is type(v) and binding[k] == v for k,v in scope.items()))
        require(job["deviceId"] == admitted.device_id)
        checked = verify_native_file(reply, job_id, admitted.subject, ARTIFACT_VIEW)
        payload = json.loads(job["result"]["content"][0]["text"])
        require(payload["result"]["path"] == admitted.path and bool(checked.data))
        binding_digest = hashlib.sha256(json.dumps(binding,sort_keys=True,
            ensure_ascii=False,separators=(",",":")).encode("utf-8")).hexdigest()
        return {"job_id":job_id,"install_id":admitted.install_id,
                "configuration_revision":admitted.configuration_revision,
                "binding_sha256":binding_digest,"bytes":len(checked.data),"sha256":checked.sha256}
    except (AttributeError,KeyError,TypeError,ValueError,RecursionError):
        raise UnverifiedPrivateResult("PRIVATE_RESULT_NOT_VERIFIED") from None
