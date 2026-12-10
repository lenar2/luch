"""Adapters for the existing LUCH account and usage boundary (no new credential type).

The caller must supply a principal derived by CORE's verified authentication,
not a token's unverified claims or an identity from request JSON. The owner
entitlement marker by itself is not an administrative grant. Administration
requires the existing server-side owner/admin authorization callback.
"""
import sqlite3
from pathlib import Path
from admin_api import APIError, integer, valid_id

class CanonicalUsage:
    """Read the actual Telegram/web usage ledger without modifying it.

    This is the exact current spend_for_account sum. Deployment must supply
    the existing database; this adapter never initializes or rewrites it.
    """
    def __init__(self, path):
        self.path = Path(path).resolve()
    def __call__(self, account):
        if not valid_id(account):
            raise APIError(400, "invalid_account")
        try:
            db = sqlite3.connect(self.path.as_uri()+"?mode=ro", uri=True, timeout=5)
            try:
                row = db.execute("""SELECT
                  (SELECT coalesce(sum(spent),0) FROM agent_telegram_costs WHERE account_id=?)
                  + (SELECT coalesce(sum(spent),0) FROM browser_agent_tasks WHERE account_id=?)""",
                  (account,account)).fetchone()
            finally:
                db.close()
            return integer(row[0])
        except (sqlite3.Error,OSError):
            raise APIError(503,"usage_ledger_unavailable") from None

class CoreAdminAuthorization:
    """Delegate authentication and admin-role decisions to the established host.

    verified_subject(principal) resolves the server's authenticated principal;
    is_account_admin(subject, target, action) checks existing scoped admin grants.
    No fallback to a user identifier, account entitlement, or self-asserted role.
    """
    def __init__(self, verified_subject, is_account_admin):
        self.verified_subject = verified_subject
        self.is_account_admin = is_account_admin
    def __call__(self, principal, account, action):
        subject = self.verified_subject(principal)
        if not valid_id(subject) or not valid_id(account):
            return None
        return subject if self.is_account_admin(subject,account,action) is True else None
