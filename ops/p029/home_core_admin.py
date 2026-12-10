"""Home transport binding to the existing verified CORE account session.

Host integration: use the real Handler.session/check_origin, connect_db, and
account_core module. Supply the established server-side admin-role lookup and
canonical account registry to CoreAdminAuthorization/AdminAPI. No second login,
token copying, client-asserted identity, or entitlement-derived admin role.
"""
from dataclasses import dataclass
import hmac
from admin_api import APIError, valid_id
from admin_api_http import handle_admin

@dataclass(frozen=True)
class _Principal:
    uid: str
    sid: str
    binding: object

class HomeCoreAdminSession:
    def __init__(self,connect_db,account_core):
        self.connect_db=connect_db
        self.core=account_core

    def authenticate(self,handler,mutation):
        with self.connect_db() as c:
            session=handler.session(c)
        if not session:
            return None
        if mutation and (not handler.check_origin() or not hmac.compare_digest(
            handler.headers.get("X-LUCH-CSRF",""),session["csrf"])):
            raise APIError(403,"session_validation_failed")
        uid,sid=session["uid"],session["digest"]
        self.core.refresh_if_due(self.connect_db,uid,sid)
        binding=self.core._current_binding(self.connect_db,uid,sid)
        if not binding or not valid_id(binding.get("subject")):
            return None
        return _Principal(uid,sid,binding)

    def verified_subject(self,principal):
        if not isinstance(principal,_Principal):
            return None
        current=self.core._current_binding(self.connect_db,principal.uid,principal.sid)
        # Match the live binding object: a revoked or replaced OAuth session
        # must not authorize an administrative mutation.
        if current is not principal.binding:
            return None
        return current.get("subject")

    def handle(self,handler,api):
        return handle_admin(handler,api,self.authenticate)
