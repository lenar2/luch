"""Bind a native OAuth consent version to the existing Authority grant epoch.

No new policy or grant issuer. The existing Authority owns grant creation,
regrant, scope, pending revocation and execution barriers. The trusted consent
bridge supplies the original authorization ID, not a caller-declared epoch or
latest-consent lookup. Integrate bind_approval inside its grant transaction,
after the operation receipt is written and before commit. No public binding
endpoint. A False result must roll back a new native grant/regrant.
"""
import re
import sqlite3
from datetime import datetime, timezone
from platform_issuer_session import ISSUER, _uuid, _SESSION_SQL, _exists

RESOURCE = "https://api.lenarsalimov.ru/luch/core/mcp"
APPROVAL_SQL = """
select a.consent_id, a.consent_granted_at
from p029_oauth_witness.approval_origin a
join auth.oauth_consents c on c.id=a.consent_id and c.user_id=a.subject
 and c.client_id=a.client_id and c.granted_at=a.consent_granted_at
join auth.oauth_clients x on x.id=a.client_id
where a.authorization_id=%s and a.subject=%s::uuid and a.client_id=%s::uuid
 and a.resource=%s and c.revoked_at is null and x.deleted_at is null
 and string_to_array(%s,' ') <@ string_to_array(a.scope,' ')
 and string_to_array(%s,' ') <@ string_to_array(c.scopes,' ')
"""
BOUND_SESSION_SQL = _SESSION_SQL + """
 and exists (
   select 1 from p029_oauth_witness.session_origin o
   where o.session_id=s.id and o.subject=s.user_id and o.client_id=s.oauth_client_id
   and o.resource=%s and o.consent_id=c.id and o.consent_granted_at=c.granted_at
   and string_to_array(%s,' ') <@ string_to_array(o.scope,' ')
 )
)
"""


def initialize(c):
    """Existing Authority database only; never modify its original grants."""
    c.execute("""create table if not exists native_grant_origins (
      subject text not null, client text not null, generation integer not null,
      authorization_id text not null unique, consent_id text not null,
      consent_granted_at text not null, oauth_scope text not null,
      request_id text not null unique,
      primary key(subject,client,generation),
      unique(subject,client,consent_id,consent_granted_at)
    )""")


def _valid_uuid(v):
    return _uuid(v) and v != "00000000-0000-0000-0000-000000000000"


def _scope(value):
    if not isinstance(value, str):
        return None
    parts = value.split()
    if not parts or any(not p.isascii() or any(ord(ch)<33 or ord(ch)>126 for ch in p) for p in parts):
        return None
    return " ".join(sorted(set(parts)))


def _live_grant(c, subject, client):
    return c.execute("""select g.epoch from grants g
      where g.subject=? and g.client=? and g.revoked=0
      and not exists(select 1 from pending_revocations p
          where p.subject=g.subject and p.client=g.client)""", (subject,client)).fetchone()


def bind_approval(c, issuer, *, subject, client_id, generation, authorization_id,
                  oauth_scope, request_id):
    """Attach the original consent inside the existing trusted grant transaction.

    This is an internal hook, not an independently authorized endpoint. The
    caller must be the actual grant/regrant transaction, not a later lookup.
    Issuer DB failures propagate; do not treat them as revocation or a grant.
    """
    if not c.in_transaction:
        raise RuntimeError("native binding requires the existing grant transaction")
    scope = _scope(oauth_scope)
    if (not _valid_uuid(subject) or not _valid_uuid(client_id)
            or type(generation) is not int or generation < 1 or scope is None
            or not isinstance(authorization_id, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", authorization_id)
            or not isinstance(request_id, str) or not request_id):
        return False
    current = _live_grant(c, subject, client_id)
    if current is None or current[0] != generation:
        return False
    op = c.execute("""select 1 from grant_ops
      where request_id=? and subject=? and client=? and generation=? and state='COMMITTED'
      union all
      select 1 from revocation_ops where request_id=? and subject=? and client=?
      and target_revoked=0 and state='COMMITTED' and result_epoch=?
      and result_epoch=base_epoch+1""",
      (request_id,subject,client_id,generation,request_id,subject,client_id,generation)).fetchall()
    if len(op) != 1:
        return False
    with issuer.cursor() as cur:
        cur.execute(APPROVAL_SQL, (authorization_id,subject,client_id,RESOURCE,scope,scope))
        row = cur.fetchone()
    if row is None:
        return False
    consent_id, stamp = str(row[0]), row[1]
    if not _valid_uuid(consent_id) or not isinstance(stamp, datetime) or stamp.utcoffset() is None:
        return False
    stamp = stamp.astimezone(timezone.utc).isoformat()
    value = (subject,client_id,generation,authorization_id,consent_id,stamp,scope,request_id)
    old = c.execute("""select subject,client,generation,authorization_id,consent_id,
       consent_granted_at,oauth_scope,request_id from native_grant_origins
       where subject=? and client=? and generation=?""", value[:3]).fetchone()
    if old is not None:
        return tuple(old) == value
    try:
        c.execute("insert into native_grant_origins values(?,?,?,?,?,?,?,?)", value)
    except sqlite3.IntegrityError:
        # An original consent version, authorization or operation is immutable
        # across Authority epochs; do not revive its old sessions on regrant.
        return False
    return True


def authorize_native(c, issuer, verified_claims, operation, grant_check, *,
                     expected_generation=None):
    """Admission/final dispatch hook for the existing Gateway and Authority.

    Claims MUST come from the trusted JWT verifier (signature, issuer, audience,
    resource and expiry), not request JSON. Operation carries no user/client
    identity. At dispatch, supply the existing job's immutable generation.
    Existing issuance/effect barriers still govern concurrent revocation;
    native revoke must also drive the existing Authority revocation barrier.
    This function executes no effect and grants no permission by itself.
    """
    if not isinstance(verified_claims, dict) or verified_claims.get("iss") != ISSUER:
        return False, "invalid_issuer", None
    subject, client, session = (verified_claims.get(k) for k in ("sub","client_id","session_id"))
    if not all(_valid_uuid(v) for v in (subject,client,session)):
        return False, "invalid_identity", None
    if not isinstance(operation, dict) or set(operation) != {"tool","deviceId","path","operation"}:
        return False, "invalid_operation", None
    if expected_generation is not None and type(expected_generation) is not int:
        return False, "invalid_generation", None
    row = c.execute("""select o.generation,o.consent_id,o.consent_granted_at,o.oauth_scope
      from native_grant_origins o join grants g on g.subject=o.subject
      and g.client=o.client and g.epoch=o.generation
      where o.subject=? and o.client=? and g.revoked=0
      and not exists(select 1 from pending_revocations p
          where p.subject=g.subject and p.client=g.client)""", (subject,client)).fetchone()
    if row is None:
        return False, "native_grant_not_active", None
    generation, consent_id, stamp, scope = row
    if expected_generation is not None and expected_generation != generation:
        return False, "stale_generation", None
    args = dict(operation, subject=subject, clientId=client, generation=generation)
    ok, why, epoch = grant_check(c, args)
    if not ok or epoch != generation:
        return False, why or "stale_generation", None
    params = (session,subject,client,consent_id,datetime.fromisoformat(stamp),scope,scope,RESOURCE,scope)
    if not _exists(issuer, BOUND_SESSION_SQL, params):
        return False, "native_session_not_bound", None
    # Recheck local grant after issuer read. The existing issuance/effect
    # transaction, not this read alone, supplies the final generation barrier.
    ok, why, epoch = grant_check(c, args)
    if not ok or epoch != generation:
        return False, why or "stale_generation", None
    return True, "", generation
