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

ISSUER = "https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1"

SQL = """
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
    if not isinstance(binding, IssuerBinding) or not isinstance(verified_claims, dict):
        return False
    if type(binding.generation) is not int or binding.generation < 1:
        return False
    if type(current_generation) is not int or current_generation != binding.generation:
        return False
    if not all(_uuid(v) for v in (binding.subject, binding.client_id,
                                  binding.session_id, binding.consent_id)):
        return False
    if (verified_claims.get("iss") != ISSUER
            or verified_claims.get("sub") != binding.subject
            or verified_claims.get("client_id") != binding.client_id
            or verified_claims.get("session_id") != binding.session_id):
        return False
    if not isinstance(binding.granted_at, datetime) or binding.granted_at.utcoffset() is None:
        return False
    if not isinstance(binding.oauth_scope, str):
        return False
    scopes = binding.oauth_scope.split()
    if not scopes or any(not s.isascii() or any(ord(c)<33 or ord(c)>126 for c in s) for s in scopes):
        return False
    scope = " ".join(scopes)
    with conn.cursor() as cur:
        cur.execute(SQL, (binding.session_id, binding.subject, binding.client_id,
                          binding.consent_id, binding.granted_at, scope, scope))
        row = cur.fetchone()
    return row is not None and row[0] is True
