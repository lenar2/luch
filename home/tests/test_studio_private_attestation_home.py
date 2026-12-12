"""Existing private install HTTP + real SQLite, with a synthetic Authority scope."""
from dataclasses import replace
import unittest

from studio_private_attestation import bind_installed_grant, verify_for_fenced_write, UnverifiedPrivateResult
import test_studio_private_install as install_tests
from test_studio_private_attestation import JOB, SCOPE, proof


class ResultUsesActualInstall(unittest.TestCase):
    def test_existing_authentic_install_export_is_not_its_own_grant(self):
        h = install_tests.InstallHttpTests("test_private_preview_explicit_install_and_no_core_grant")
        self.addCleanup(h.doCleanups)
        h.setUp()
        token=h.issue()
        i=h.install(token)[1]["install"]["id"]
        request={"id":i}
        path="/api/studio/private/handoff"
        status,handoff,_=h.req(path,request,h.buyer)
        self.assertEqual(status,200)
        self.assertEqual(h.req(path,request,h.other)[0],404)
        self.assertFalse(handoff["core_grant_created"])
        with self.assertRaises(UnverifiedPrivateResult):
            bind_installed_grant(handoff,None)
        scope=replace(SCOPE,install_id=i,app_id=handoff["oauth_config"]["app_id"],
                      configuration_revision=handoff["configuration_revision"])
        self.assertIs(bind_installed_grant(handoff,scope),scope)
        verified=verify_for_fenced_write(scope,scope,JOB,proof(scope))
        self.assertEqual(verified["install_id"],i)
        with self.assertRaises(UnverifiedPrivateResult):
            bind_installed_grant(handoff,replace(scope,client_id="22345678-1000-4000-8000-0123456789ab"))


if __name__=="__main__":
    unittest.main()
