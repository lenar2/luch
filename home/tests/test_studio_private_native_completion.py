"""Existing Home HTTP and Authority fixture joined only in disposable tests."""
import sqlite3
import unittest

import developer_studio as studio
import studio_install
import studio_oauth
import studio_private_result
from platform_authority_binding import authorize_native
from platform_issuer_session import ISSUER
from studio_private_attestation import (
    UnverifiedPrivateResult, complete_trusted_native_read, scope_from_authority,
)
from test_studio_private_attestation import DATA, JOB, SCOPE, digest, proof
import test_studio_private_authority_scope as authority
import test_studio_private_install as install


class Completion(unittest.TestCase):
    def setUp(self):
        h = install.InstallHttpTests("test_private_preview_explicit_install_and_no_core_grant")
        self.addCleanup(h.doCleanups)
        h.setUp()
        self.home = h
        self.v1 = h.install(h.issue())[1]["install"]["id"]
        a = authority.AuthorityScope("test_exact_origin_reaches_native_result")
        self.addCleanup(a.doCleanups)
        a.setUp()
        self.db = a.db
        self.issuer = a.issuer
        self.db.commit()
        self.db.execute("ATTACH DATABASE ? AS fixture_home", (str(h.db),))
        self.db.row_factory = sqlite3.Row
        self.buyer_uid = self.db.execute("select id from fixture_home.users where username='clientone'").fetchone()[0]
        self.addCleanup(self.db.rollback)
        self.saves = 0

    @staticmethod
    def exact(c, uid, ident):
        return studio_install._handoff(c,uid,ident,
            studio.draft_revision,studio_oauth.export,studio.sdk_config)

    def handoff(self, ident):
        code, value = self.exact(self.db,self.buyer_uid,ident)
        self.assertEqual(code,200)
        return value

    def args(self, ident, session=authority.OLD):
        def grant_check(c,args):
            row=c.execute("select epoch,revoked from main.grants where subject=? and client=?",
                          (args["subject"],args["clientId"])).fetchone()
            exact=all(args[key]==value for key,value in authority.OP.items())
            return (bool(row and row[1]==0 and exact),"not_granted",row[0] if row else None)
        return dict(issuer=self.issuer,handoff=self.handoff(ident),recipient_subject=authority.SUB,
            verified_claims={"iss":ISSUER,"sub":authority.SUB,"client_id":SCOPE.client_id,"session_id":session},
            operation=authority.OP,authorize_native=authorize_native,grant_check=grant_check)

    def store(self,c,receipt):
        self.assertIs(c,self.db)
        self.assertTrue(c.in_transaction)
        self.saves+=1
        self.assertEqual(set(receipt),{"job_id","install_id","configuration_revision","binding_sha256","bytes","sha256"})
        return studio_private_result.record_fenced_native(c, install_handoff=self.handoff(receipt["install_id"]),
            uid=self.buyer_uid, receipt=receipt, exact_handoff=self.exact)

    def admit(self, ident):
        self.db.execute("begin immediate")
        scope=scope_from_authority(self.db,**self.args(ident))
        self.db.commit()
        reply=proof(scope)
        del reply["job"]["privateBinding"]
        return scope,reply

    def complete(self,scope,reply,ident):
        return complete_trusted_native_read(self.db,admitted=scope,job_id=JOB,native_reply=reply,
            save_in_existing_transaction=self.store,**self.args(ident))

    def result(self, ident, who=None):
        code, data, _=self.home.req(install.P+"installs",who=who or self.home.buyer)
        self.assertEqual(code,200)
        return next((r["last_test_result"] for r in data["installs"] if r["id"]==ident),None)

    def test_completed_native_result_survives_http_reload_and_exact_reconciliation(self):
        scope,reply=self.admit(self.v1)
        self.db.execute("begin immediate")
        self.assertTrue(self.complete(scope,reply,self.v1))
        self.assertNotIn("privateBinding",reply["job"])
        self.assertIsNone(self.result(self.v1))  # Other connection sees only committed work.
        self.db.commit()
        for _ in range(2):
            r=self.result(self.v1)
            self.assertEqual((r["run_id"],r["sha256"],r["bytes"]),(JOB,digest(DATA),len(DATA)))
            self.assertEqual(r["mode"],"authoritative_native")  # Synthetic provider; same production-shaped path.
            self.assertEqual(set(r),{"mode","operation","run_id","configuration_revision","recorded_at","bytes","sha256"})
        self.assertIsNone(self.result(self.v1,self.home.other))
        self.db.execute("begin immediate")
        self.assertFalse(self.complete(scope,reply,self.v1))
        self.db.commit()
        self.assertEqual(self.db.execute("select count(*) from fixture_home.studio_private_results").fetchone()[0],1)

    def test_revocation_before_completion_leaves_no_result_or_save(self):
        scope,reply=self.admit(self.v1)
        self.db.execute("insert into pending_revocations values (?,?)",(authority.SUB,SCOPE.client_id))
        self.db.execute("begin immediate")
        with self.assertRaises(UnverifiedPrivateResult):
            self.complete(scope,reply,self.v1)
        self.db.rollback()
        self.assertEqual(self.saves,0)
        self.assertIsNone(self.result(self.v1))

    def test_same_revision_rollback_does_not_save_old_job(self):
        scope,reply=self.admit(self.v1)
        h=self.home
        def switch(description,prior):
            data={k:v for k,v in h.data.items() if k!="intent_key"}|{"id":h.app,"description":description}
            self.assertEqual(h.req("/api/studio/configure",data,h.dev)[0],200)
            h.revision=h.req("/api/studio",who=h.dev)[1]["apps"][0]["draft_revision"]
            st,r,_=h.share(h.code())
            self.assertEqual(st,201)
            st,installed,_=h.req(install.P+"install",{"invite":r["invite"],"confirmed":True,"replace_install_id":prior},h.buyer)
            self.assertEqual(st,201)
            return installed["install"]["id"]
        new=switch(h.data["description"],switch("Private test v2",self.v1))
        self.assertNotEqual(new,self.v1)
        self.assertEqual(self.handoff(new)["configuration_revision"],scope.configuration_revision)
        self.db.execute("begin immediate")
        with self.assertRaises(UnverifiedPrivateResult):
            self.complete(scope,reply,new)
        self.db.rollback()
        self.assertEqual(self.saves,0)
        self.assertIsNone(self.result(new))

    def test_native_sink_obeys_writer_transaction_and_conflict_is_nonmutating(self):
        scope,reply=self.admit(self.v1)
        self.db.execute("begin immediate")
        self.assertTrue(self.complete(scope,reply,self.v1))
        self.db.rollback()
        self.assertIsNone(self.result(self.v1))

        self.db.execute("begin immediate")
        self.assertTrue(self.complete(scope,reply,self.v1))
        self.db.commit()
        check = {"job_id":JOB,"install_id":scope.install_id,"configuration_revision":scope.configuration_revision,
            "binding_sha256":"a"*64,"bytes":len(DATA),"sha256":digest(DATA)}
        kwargs = dict(install_handoff=self.handoff(self.v1),uid=self.buyer_uid,
            receipt=check,exact_handoff=self.exact)
        with self.assertRaisesRegex(ValueError,"native_result_requires_writer_transaction"):
            studio_private_result.record_fenced_native(self.db,**kwargs)
        self.db.execute("begin immediate")
        with self.assertRaisesRegex(ValueError,"native_run_conflict"):
            studio_private_result.record_fenced_native(self.db,**kwargs)
        with self.assertRaisesRegex(ValueError,"invalid_native_result"):
            studio_private_result.record_fenced_native(self.db,**(kwargs|{"receipt":check|{"path":scope.path}}))
        with self.assertRaisesRegex(ValueError,"install_changed_or_not_owned"):
            studio_private_result.record_fenced_native(self.db,**(kwargs|{"uid":"unrelated"}))
        self.db.rollback()
        self.assertEqual(self.result(self.v1)["sha256"],digest(DATA))
        self.assertEqual(self.db.execute("select count(*) from fixture_home.studio_private_results").fetchone()[0],1)

    def test_prior_binding_on_provider_reply_is_not_written(self):
        scope,_=self.admit(self.v1)
        self.db.execute("begin immediate")
        with self.assertRaises(UnverifiedPrivateResult):
            self.complete(scope,proof(scope),self.v1)
        self.db.rollback()
        self.assertEqual(self.saves,0)
        self.assertIsNone(self.result(self.v1))


if __name__=="__main__":
    unittest.main(verbosity=2)
