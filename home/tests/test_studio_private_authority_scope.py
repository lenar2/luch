"""Run against the existing PR35 adapter via PYTHONPATH, not against production."""
from contextlib import contextmanager
import sqlite3
import unittest

from platform_authority_binding import (
    APPROVAL_SQL, BOUND_SESSION_SQL, authorize_native, bind_approval, initialize,
)
from platform_issuer_session import ISSUER
from studio_private_attestation import scope_from_authority, verify_for_fenced_write, UnverifiedPrivateResult
from test_studio_private_attestation import JOB, SCOPE, proof

from datetime import datetime, timedelta, timezone

SUB = "30000000-0000-0000-0000-000000000001"
OTHER = "30000000-0000-0000-0000-000000000002"
OLD = "50000000-0000-0000-0000-000000000001"
NEW = "50000000-0000-0000-0000-000000000002"
CONSENT = "60000000-0000-0000-0000-000000000001"
STAMP = datetime(2026, 12, 6, tzinfo=timezone.utc)
OP = {"tool": "files_read", "deviceId": SCOPE.device_id, "path": SCOPE.path, "operation": "read"}
HANDOFF = dict(ok=True, schema="luch.studio.install-handoff.v1",
    install_id=SCOPE.install_id, configuration_revision=SCOPE.configuration_revision,
    oauth_config=dict(schema="luch.studio.oauth-client.v1", client_id=SCOPE.client_id,
                      resource=SCOPE.audience, app_id=SCOPE.app_id),
    sdk_config=dict(schema="luch.studio.sdk-config.v1", app_id=SCOPE.app_id,
                    requested_scope="files_read"))


class Witness:
    # Synthetic PostgreSQL answers, checked against the real PR35 query objects.
    @contextmanager
    def cursor(self):
        yield self

    def execute(self, query, params):
        if getattr(self, "unavailable", False):
            raise RuntimeError("issuer read failed")
        if query == APPROVAL_SQL:
            version, sub, client, resource, *_ = params
            self.row = (CONSENT, STAMP + timedelta(seconds=int(version))) if (
                sub, client, resource) == (SUB, SCOPE.client_id, SCOPE.audience) else None
        elif query == BOUND_SESSION_SQL:
            session, sub, client, consent, stamp, _, _, resource, _ = params
            self.row = ((sub,client,consent,resource)==(SUB,SCOPE.client_id,CONSENT,SCOPE.audience)
                        and {OLD:STAMP+timedelta(seconds=1),NEW:STAMP+timedelta(seconds=3)}.get(session)==stamp,)
        else:
            raise AssertionError("unexpected issuer operation")

    def fetchone(self):
        return self.row


class AuthorityScope(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(self.db.close)
        self.db.executescript("""
          create table grants(subject text, client text, epoch integer, revoked integer);
          create table pending_revocations(subject text, client text);
          create table grant_ops(request_id text, subject text, client text, generation integer, state text);
          create table revocation_ops(request_id text, subject text, client text,
            target_revoked integer, base_epoch integer, state text, result_epoch integer);
        """)
        initialize(self.db)
        self.issuer = Witness()
        self.db.execute("begin immediate")
        self.addCleanup(self.db.rollback)
        self.db.execute("insert into grants values (?,?,1,0)",(SUB,SCOPE.client_id))
        self.db.execute("insert into grant_ops values ('original-operation',?,?,1,'COMMITTED')",(SUB,SCOPE.client_id))
        self.assertTrue(self.bind(1, "original-operation"))

    def bind(self, generation, request):
        return bind_approval(self.db,self.issuer,subject=SUB,client_id=SCOPE.client_id,
            generation=generation,authorization_id=str(generation),oauth_scope="openid",request_id=request)

    def scope(self, *, session=OLD, subject=SUB, recipient=SUB, op=OP,
              handoff=HANDOFF, expected=None, authorizer=authorize_native):
        def grant_check(c,args):
            row=c.execute("select epoch,revoked from grants where subject=? and client=?",
                          (args["subject"],args["clientId"])).fetchone()
            exact=all(args[key]==value for key,value in OP.items())
            return (bool(row and row[1]==0 and exact), "scope_not_granted", row[0] if row else None)
        return scope_from_authority(self.db, self.issuer, handoff=handoff, recipient_subject=recipient,
            verified_claims={"iss":ISSUER,"sub":subject,"client_id":SCOPE.client_id,"session_id":session},
            operation=op,authorize_native=authorizer,grant_check=grant_check,expected_generation=expected)

    def test_exact_origin_reaches_native_result(self):
        scope=self.scope()
        self.assertEqual((scope.subject,scope.client_id,scope.grant_id,scope.generation),
                         (SUB,SCOPE.client_id,"original-operation",1))
        self.assertEqual(verify_for_fenced_write(scope,self.scope(expected=1),JOB,proof(scope))["install_id"],
                         HANDOFF["install_id"])

    def test_wrong_recipient_unbound_session_or_operation_do_not_become_a_scope(self):
        for kwargs in ({"recipient":OTHER},{"subject":OTHER},{"session":NEW},
                       {"op":dict(OP,path="/fixture/other.md")},
                       {"op":dict(OP,operation="text")}):
            with self.subTest(kwargs=kwargs), self.assertRaises(UnverifiedPrivateResult):
                self.scope(**kwargs)

    def test_live_binding_does_not_follow_install_replacement(self):
        old=self.scope()
        new=self.scope(handoff=dict(HANDOFF,install_id="b"*32),expected=1)
        self.assertEqual(old.grant_id,new.grant_id)
        with self.assertRaises(UnverifiedPrivateResult):
            verify_for_fenced_write(old,new,JOB,proof(old))

    def test_revoke_and_regrant_have_distinct_origin_and_never_reattach_old_receipt(self):
        old=self.scope()
        self.db.execute("insert into pending_revocations values (?,?)",(SUB,SCOPE.client_id))
        with self.assertRaises(UnverifiedPrivateResult):
            self.scope(expected=old.generation)
        self.db.execute("delete from pending_revocations")
        self.db.execute("update grants set epoch=3")
        self.db.execute("insert into revocation_ops values ('regrant-operation',?,?,0,2,'COMMITTED',3)",
                        (SUB,SCOPE.client_id))
        self.assertTrue(self.bind(3,"regrant-operation"))
        new=self.scope(session=NEW,expected=3)
        self.assertEqual((new.grant_id,new.generation),("regrant-operation",3))
        with self.assertRaises(UnverifiedPrivateResult):
            self.scope(expected=old.generation)
        with self.assertRaises(UnverifiedPrivateResult):
            self.scope(expected=3)
        with self.assertRaises(UnverifiedPrivateResult):
            verify_for_fenced_write(old,new,JOB,proof(old))
        self.assertEqual(verify_for_fenced_write(new,new,JOB,proof(new))["install_id"],new.install_id)

    def test_no_scope_after_native_grant_changes_before_projection(self):
        def after_check(*args,**kwargs):
            result=authorize_native(*args,**kwargs)
            self.assertTrue(result[0])
            self.db.execute("insert into pending_revocations values (?,?)",(SUB,SCOPE.client_id))
            return result
        with self.assertRaises(UnverifiedPrivateResult):
            self.scope(authorizer=after_check)

    def test_no_transaction_and_issuer_failure_are_not_positive_controls(self):
        self.issuer.unavailable=True
        with self.assertRaisesRegex(RuntimeError,"issuer read failed"):
            self.scope()
        self.db.rollback()
        with self.assertRaises(UnverifiedPrivateResult):
            self.scope()


if __name__ == "__main__":
    unittest.main(verbosity=2)
