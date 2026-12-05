"""R15.6: native Supabase session witness for an already bound LUCH app grant.

This is an additional issuer-state check, not a grant issuer or an account-level
authorization fallback. The existing Authority must supply the immutable binding
from the actual consent/code-to-session transaction; do not construct it from the
latest consent row or token issuance time. No production migration is required
for the query. Only an existing trusted server-side PostgreSQL connection may
call it; never expose auth tables or credentials to a developer client.

The deployed issuer does not expose an authorization_id on auth.sessions.
Capturing that exact association is still an issuer/operator integration task.
This module intentionally cannot manufacture a binding for an unbound token.
"""
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID
import re

ISSUER = "https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1"

_SESSION_SQL = """
select exists (
 select 1 from auth.sessions s
 join auth.oauth_consents c on c.user_id=s.user_id and c.client_id=s.oauth_client_id
 join auth.oauth_clients a on a.id=s.oauth_client_id
 where s.id=%s::uuid
 and s.user_id=%s::uuid
 and s.oauth_client_id=%s::uuid
 and c.id=%s::uuid
 and c.granted_at=%s::timestamptz
 and c.revoked_at is null and a.deleted_at is null
 and (s.not_after is null or s.not_after>statement_timestamp())
 and string_to_array(%s,' ') <@ string_to_array(coalesce(s.scopes,''),' ')
 and string_to_array(%s,' ') <@ string_to_array(coalesce(c.scopes,''),' ')
"""
SQL = _SESSION_SQL + ")\n"
EXCHANGE_SQL = _SESSION_SQL + """
 and exists (
   select 1 from p029_oauth_witness.session_origin o
   where o.session_id=s.id and o.subject=s.user_id and o.client_id=s.oauth_client_id
   and o.authorization_id=%s and o.resource=%s
   and o.consent_id=c.id and o.consent_granted_at=c.granted_at
   and string_to_array(%s,' ') <@ string_to_array(o.scope,' ')
 )
)
"""

@dataclass(frozen=True)
class IssuerBinding:
    subject: str
    client_id: str
    session_id: str
    consent_id: str
    granted_at: datetime
    generation: int
    oauth_scope: str

def _uuid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except (ValueError, AttributeError):
        return False

def active_session(conn, verified_claims, binding, current_generation):
    """Check issuer state for an immutable, independently verified grant binding.

    verified_claims must come from the existing trusted JWT verifier (signature,
    issuer, audience/resource and expiry validated, not decoded client input).
    binding must originate from the existing Authority, not the request body.
    The caller must still check Authority resource permissions and generation
    at admission and dispatch. DB errors propagate as unavailable, not proof of
    revocation. This function performs no writes and issues no tokens.
    """
    params = _validated_parameters(verified_claims, binding, current_generation)
    return params is not None and _exists(conn, SQL, params)


def _validated_parameters(verified_claims, binding, current_generation):
    if not isinstance(binding, IssuerBinding) or not isinstance(verified_claims, dict):
        return None
    if type(binding.generation) is not int or binding.generation < 1:
        return None
    if type(current_generation) is not int or current_generation != binding.generation:
        return None
    if not all(_uuid(v) for v in (binding.subject, binding.client_id,
                                  binding.session_id, binding.consent_id)):
        return None
    if (verified_claims.get("iss") != ISSUER
            or verified_claims.get("sub") != binding.subject
            or verified_claims.get("client_id") != binding.client_id
            or verified_claims.get("session_id") != binding.session_id):
        return None
    if not isinstance(binding.granted_at, datetime) or binding.granted_at.utcoffset() is None:
        return None
    if not isinstance(binding.oauth_scope, str):
        return None
    scopes = binding.oauth_scope.split()
    if not scopes or any(not s.isascii() or any(ord(c)<33 or ord(c)>126 for c in s) for s in scopes):
        return None
    scope = " ".join(scopes)
    return (binding.session_id, binding.subject, binding.client_id,
            binding.consent_id, binding.granted_at, scope, scope)


def _exists(conn, statement, params):
    with conn.cursor() as cur:
        cur.execute(statement, params)
        row = cur.fetchone()
    return row is not None and row[0] is True


def active_exchange_session(conn, verified_claims, binding, current_generation,
                            *, authorization_id, expected_resource):
    """Check exact original authorization and session provenance in one snapshot.

    Authority supplies authorization_id from the actual original approval and
    expected_resource from its trusted resource configuration, never the request.
    A witness is not a grant. Do not recover the authorization ID or grant
    generation from the latest consent, browser telemetry, or token issuance time.
    Requires the separately reviewed native exchange witness to be installed.
    The existing Authority still checks resource permissions at final dispatch.
    A missing witness denies; DB failures propagate as unavailable.
    """
    params = _validated_parameters(verified_claims, binding, current_generation)
    if params is None:
        return False
    if not isinstance(authorization_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", authorization_id):
        return False
    if not isinstance(expected_resource, str) or not expected_resource.startswith("https://") or len(expected_resource) > 2048:
        return False
    return _exists(conn, EXCHANGE_SQL, params + (authorization_id, expected_resource, params[-1]))
