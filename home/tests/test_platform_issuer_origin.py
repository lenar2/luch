"""Adapter contract only; no real issuer, database or grant is created."""
import unittest
from datetime import datetime, timezone
from dataclasses import replace
from platform_issuer_session import (
    ISSUER, SQL, EXCHANGE_SQL, IssuerBinding, active_session, active_exchange_session,
)

U, C, S, G = [str(x)*8+"-"+str(x)*4+"-"+str(x)*4+"-"+str(x)*4+"-"+str(x)*12 for x in range(1,5)]
R = "https://example.test/mcp"
A = "approved_authorization"
B = IssuerBinding(U, C, S, G, datetime(2026,12,5,tzinfo=timezone.utc), 7, "openid email")
CLAIMS = {"iss": ISSUER, "sub": U, "client_id": C, "session_id": S}

class DB:
    def __init__(self, result=True, failure=False):
        self.result, self.failure, self.calls = result, failure, []
    def cursor(self): return self
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def execute(self, stmt, params):
        self.calls.append((stmt, params))
        if self.failure: raise RuntimeError("unavailable")
    def fetchone(self): return (self.result,) if self.result is not None else None

class Contract(unittest.TestCase):
    def check(self, db, claims=CLAIMS, binding=B, generation=7, auth=A, resource=R):
        return active_exchange_session(db, claims, binding, generation,
                                       authorization_id=auth, expected_resource=resource)
    def test_exact_single_query(self):
        db=DB()
        self.assertTrue(self.check(db))
        self.assertEqual(len(db.calls),1)
        stmt,params=db.calls[0]
        self.assertEqual(stmt,EXCHANGE_SQL)
        self.assertEqual(params,(S,U,C,G,B.granted_at,"openid email","openid email",A,R,"openid email"))
        self.assertEqual(stmt.count("%s"),len(params))
        for term in ("o.session_id=s.id","o.subject=s.user_id","o.client_id=s.oauth_client_id",
                     "o.authorization_id=%s","o.resource=%s","o.consent_id=c.id",
                     "o.consent_granted_at=c.granted_at","string_to_array(o.scope",
                     "c.granted_at=%s","c.revoked_at is null"):
            self.assertIn(term,stmt)
    def test_missing_origin_denies(self):
        db=DB(False); self.assertFalse(self.check(db)); self.assertEqual(len(db.calls),1)
    def test_empty_db_result_denies(self): self.assertFalse(self.check(DB(None)))
    def test_unavailable_not_revoked(self):
        with self.assertRaises(RuntimeError): self.check(DB(failure=True))
    def test_stale_generation_no_query(self):
        db=DB(); self.assertFalse(self.check(db,generation=8)); self.assertEqual(db.calls,[])
    def test_cross_user_no_query(self):
        db=DB(); self.assertFalse(self.check(db,claims={**CLAIMS,"sub":C})); self.assertEqual(db.calls,[])
    def test_cross_client_no_query(self):
        db=DB(); self.assertFalse(self.check(db,claims={**CLAIMS,"client_id":U})); self.assertEqual(db.calls,[])
    def test_cross_session_no_query(self):
        db=DB(); self.assertFalse(self.check(db,claims={**CLAIMS,"session_id":U})); self.assertEqual(db.calls,[])
    def test_missing_original_authorization_no_query(self):
        db=DB(); self.assertFalse(self.check(db,auth="")); self.assertEqual(db.calls,[])
    def test_malformed_authorization_no_query(self):
        db=DB(); self.assertFalse(self.check(db,auth="wrong id")); self.assertEqual(db.calls,[])
    def test_missing_resource_no_query(self):
        db=DB(); self.assertFalse(self.check(db,resource="")); self.assertEqual(db.calls,[])
    def test_legacy_contract_retained(self):
        db=DB(); self.assertTrue(active_session(db,CLAIMS,B,7)); self.assertEqual(db.calls[0][0],SQL)
        self.assertEqual(len(db.calls[0][1]),7)
    def test_naive_timestamp_no_query(self):
        db=DB(); self.assertFalse(self.check(db,binding=replace(B,granted_at=B.granted_at.replace(tzinfo=None)))); self.assertEqual(db.calls,[])
if __name__=="__main__": unittest.main()
