"""Use an actual Home private export at the existing Studio CLI consent boundary."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_studio_private_install import HOME, P
import test_studio_private_install as home_fixture

spec = importlib.util.spec_from_file_location("studio_recipient_cli",HOME/"frontend/studio-sdk-check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class RecipientCLI(unittest.TestCase):
    def setUp(self):
        home = home_fixture.InstallHttpTests()
        self.addCleanup(home.doCleanups)
        home.setUp()
        install = home.install(home.issue())[1]["install"]["id"]
        code,self.export,_ = home.req(P+"handoff",{"id":install},home.buyer)
        self.assertEqual(code,200)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.handoff = self.write("handoff.json",self.export)
        self.manifest = self.write("manifest.json",self.export["sdk_config"])
        self.oauth = self.write("oauth.json",self.export["oauth_config"])
        self.sdk = str(HOME/"frontend/luch_core_sdk.py")

    def write(self, name, value):
        file = self.path/name
        file.write_text(json.dumps(value),encoding="utf-8")
        return str(file)

    def cli(self, *args, consent=None):
        output = io.StringIO()
        with patch("sys.argv",["studio-sdk-check.py",*args]), contextlib.redirect_stdout(output), \
             patch.object(check,"interactive_oauth",side_effect=consent,return_value={}) as oauth, \
             patch.object(check,"run",return_value=(0,{"status":"DISCOVERY_RETURNED"})) as run:
            code = check.main()
        return code,json.loads(output.getvalue()),oauth,run

    def test_check_downloads_locally_without_loading_sdk_or_opening_network(self):
        def offline(*args):
            output = io.StringIO()
            with patch("sys.argv",["studio-sdk-check.py","--validate-only","--install-handoff",*args]), \
                 contextlib.redirect_stdout(output), \
                 patch.object(check,"interactive_oauth",side_effect=AssertionError("network")), \
                 patch.object(check.urllib.request,"build_opener",side_effect=AssertionError("network")):
                code = check.main()
            return code,json.loads(output.getvalue())
        code, result = offline(self.handoff,"--sdk-file",self.sdk)
        self.assertEqual((code,result["status"]),(0,"LOCAL_INPUTS_VALID"))
        self.assertIs(result["sdk_bytes_verified"],True)
        self.assertIs(result["core_launch_verified"],False)
        self.assertNotIn("oauth_exchange_completed",result)
        corrupt = self.write("tampered.py",{"not":"sdk"})
        code, result = offline(self.handoff,"--sdk-file",corrupt)
        self.assertEqual((code,result["status"]),(2,"SDK_PIN_MISMATCH"))
        corrupt = self.write("untrusted.json",{**self.export,"oauth_config":{
            **self.export["oauth_config"],"token_endpoint":"https://unrelated.invalid/oauth/token"}})
        code, result = offline(corrupt,"--sdk-file",self.sdk)
        self.assertEqual((code,result["status"]),(2,"CONFIGURATION_UNREADABLE"))

    def test_recipient_setup_is_enough_to_start_separate_oauth(self):
        exit_code,receipt,oauth,run = self.cli("--sdk-file",self.sdk,"--install-handoff",self.handoff)
        self.assertEqual(exit_code,0)
        self.assertIs(receipt["oauth_exchange_completed"],True)
        self.assertEqual(oauth.call_args.args[:2],(self.export["sdk_config"],self.export["oauth_config"]))
        run.assert_called_once()
        self.assertFalse(run.call_args.kwargs["read"])

    def test_no_core_call_when_recipient_declines_consent(self):
        exit_code,receipt,oauth,run = self.cli("--sdk-file",self.sdk,"--install-handoff",self.handoff,
                                              consent=ValueError("not completed"))
        self.assertEqual((exit_code,receipt["status"]),(2,"OAUTH_NOT_COMPLETED"))
        oauth.assert_called_once()
        run.assert_not_called()

    def test_old_command_and_exact_explicit_files_still_supported(self):
        for extra in ([],["--install-handoff",self.handoff]):
            with self.subTest(extra=extra):
                code,_,oauth,run = self.cli(self.manifest,"--sdk-file",self.sdk,"--oauth-config",self.oauth,*extra)
                self.assertEqual(code,0)
                oauth.assert_called_once()
                run.assert_called_once()

    def test_local_mismatch_and_untrusted_configuration_stop_before_network(self):
        wrong = self.write("unrelated.json",{**self.export["sdk_config"],"app_id":"b"*32})
        changed_endpoint = self.write("untrusted.json",{**self.export,"oauth_config":{
            **self.export["oauth_config"],"token_endpoint":"https://unrelated.invalid/oauth/token"}})
        fake_handoff = self.write("wrong-shape.json",[])
        invalid_revision = self.write("bad-revision.json",{**self.export,"configuration_revision":"bad"})
        for handoff,other in ((self.handoff,[wrong]),(changed_endpoint,[]),(fake_handoff,[]),(invalid_revision,[])):
            with self.subTest(handoff=handoff,other=other):
                code,_,oauth,run = self.cli(*other,"--sdk-file",self.sdk,"--install-handoff",handoff)
                self.assertEqual(code,2)
                oauth.assert_not_called()
                run.assert_not_called()

    def test_bound_setup_can_start_explicit_reauthorization_witness(self):
        env = {"LUCH_GRANTED_DEVICE_ID":"isolated-device","LUCH_GRANTED_TEST_FILE":"/synthetic/releases.md"}
        expected = "a"*64
        with patch.dict("os.environ",env,clear=True), patch.object(check,"verify_reauthorization",
                return_value=(7,{"status":"REVOCATION_NOT_CHECKED"})) as witness, contextlib.redirect_stderr(io.StringIO()):
            code,receipt,oauth,run = self.cli("--sdk-file",self.sdk,"--install-handoff",self.handoff,
                                              "--read","--expected-sha256",expected,"--verify-reauthorize")
        self.assertEqual((code,receipt["status"]),(7,"REVOCATION_NOT_CHECKED"))
        oauth.assert_called_once()
        run.assert_called_once()
        witness.assert_called_once()
        self.assertEqual(witness.call_args.args[4],expected)

    def test_read_requires_a_designated_resource_before_consent(self):
        with patch.dict("os.environ",{},clear=True):
            code,_,oauth,run = self.cli("--sdk-file",self.sdk,"--install-handoff",self.handoff,"--read")
        self.assertEqual(code,2)
        oauth.assert_not_called()
        run.assert_not_called()

    def test_local_invalid_sdk_stops_before_consent(self):
        invalid = self.write("not-sdk.py",{"not":"sdk"})
        code,_,oauth,run = self.cli("--sdk-file",invalid,"--install-handoff",self.handoff)
        self.assertEqual(code,2)
        oauth.assert_not_called()
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
