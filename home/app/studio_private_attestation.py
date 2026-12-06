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


def scope_from_authority(c, issuer, *, handoff, recipient_subject, verified_claims,
                         operation, authorize_native, grant_check,
                         expected_generation=None):
    """Build the private-app scope from the existing native grant origin.

    Only the trusted writer may call this, inside its Authority fence. The
    handoff is an exact server-side lookup for the mapped Home recipient;
    recipient_subject comes from that same server-side identity mapping.
    The claims are already verified by Core, and operation is the exact
    normalized native request. This helper neither acquires the fence nor
    proves that it is held: in_transaction only rejects obvious misuse.
    """
    require(c.in_transaction)
    try:
        require(type(verified_claims) is dict and type(operation) is dict)
        subject = verified_claims["sub"]
        client = verified_claims["client_id"]
        require(type(recipient_subject) is str and subject == recipient_subject)
        require(type(handoff) is dict and handoff["oauth_config"]["client_id"] == client)
        require(set(operation) == {"tool", "deviceId", "path", "operation"})
        require(operation["tool"] == "files_read" and operation["operation"] == "read")
        ok, _, generation = authorize_native(c, issuer, verified_claims, operation,
                                            grant_check, expected_generation=expected_generation)
        require(ok is True and type(generation) is int and generation > 0)
        require(expected_generation is None or generation == expected_generation)
        # Reuse the immutable original grant/regrant request as the grant
        # identity. A native session ID and client metadata are not a grant.
        row = c.execute("""select o.request_id from native_grant_origins o
          join grants g on g.subject=o.subject and g.client=o.client
                       and g.epoch=o.generation
          where o.subject=? and o.client=? and o.generation=? and g.revoked=0
          and not exists(select 1 from pending_revocations p
            where p.subject=g.subject and p.client=g.client)""",
                        (subject, client, generation)).fetchone()
        require(row is not None)
        scope = Scope(subject=subject, client_id=client, grant_id=row[0],
                      generation=generation, install_id=handoff["install_id"],
                      app_id=handoff["oauth_config"]["app_id"],
                      configuration_revision=handoff["configuration_revision"],
                      device_id=operation["deviceId"], path=operation["path"])
        return bind_installed_grant(handoff, scope)
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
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


def complete_trusted_native_read(c, *, issuer, admitted, job_id, native_reply,
                                 handoff, recipient_subject, verified_claims,
                                 operation, authorize_native, grant_check,
                                 save_in_existing_transaction):
    """Existing native result writer hook. No public input or new result store.

    The writer loads the admission scope and untagged result from the exact
    native job. It resolves the current install under the same authoritative
    fence and passes its transaction and trusted transactional saver here.
    The saver receives verification metadata only and must not commit, use a
    separate connection, or call a remote writer. The caller owns commit and
    rollback. Without proven same-fence ordering, leave this hook unused.
    """
    require(c.in_transaction)
    require(type(admitted) is Scope)
    current = scope_from_authority(c, issuer, handoff=handoff,
        recipient_subject=recipient_subject, verified_claims=verified_claims,
        operation=operation, authorize_native=authorize_native,
        grant_check=grant_check, expected_generation=admitted.generation)
    try:
        job = native_reply["job"]
        # The existing native writer, not a component supplying the result,
        # binds its stored admission identity to this exact verified job.
        require(type(native_reply) is dict and type(job) is dict and "privateBinding" not in job)
        binding = _identity(admitted) | {"schema": ATTESTATION_SCHEMA, "job_id": job_id}
        candidate = {**native_reply, "job": {**job, "privateBinding": binding}}
        receipt = verify_for_fenced_write(admitted, current, job_id, candidate)
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise UnverifiedPrivateResult("PRIVATE_RESULT_NOT_VERIFIED") from None
    require(c.in_transaction)
    return save_in_existing_transaction(c, receipt)
