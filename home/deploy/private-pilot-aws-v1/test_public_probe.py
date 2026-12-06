"""One loopback HTTP witness using assembled Home and an isolated routing fault fixture."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import public_probe as probe

ROOT=Path(sys.argv.pop(1)).resolve()
MANIFEST=json.loads(probe.MANIFEST.read_text())
SERVER="""
import sys, server
class TestEdge(server.Handler):
    def parse_request(self):
        if not super().parse_request(): return False
        if self.path.startswith('/home/'): self.path=self.path[5:]
        return True
    def do_GET(self):
        assert not self.headers.get("Cookie") and not self.headers.get("Authorization")
        if sys.argv[1]=="redirect" and self.path.startswith("/install"):
            self.send_response(302)
            self.send_header("Location","https://legacy.invalid/home/install/")
            self.send_header("Content-Length","0")
            self.end_headers()
            return
        return super().do_GET()
server.initialize()
app=server.BoundedServer(('127.0.0.1',0),TestEdge)
print(app.server_port,flush=True)
app.serve_forever()
"""


class ExactPublicBranch(unittest.TestCase):
    def witness(self, flag, mode, manifest=MANIFEST):
        with tempfile.TemporaryDirectory() as td:
            env={**os.environ,"LUCH_HOME_DB":str(Path(td)/"test.sqlite"),
                 "LUCH_STUDIO_PRIVATE_PILOT":str(flag)}
            with subprocess.Popen([sys.executable,"-c",SERVER,mode],cwd=ROOT/"app",env=env,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as p:
                try:
                    line=p.stdout.readline()
                    self.assertTrue(line, "Home did not start")
                    return probe.check(probe.transport("http://127.0.0.1:"+str(int(line))),manifest)
                finally:
                    p.terminate()
                    p.wait(timeout=5)

    def test_exact_installed_assets_are_only_public_evidence(self):
        report=self.witness(1,"normal")
        self.assertTrue(report["public_routes_ready"],report)
        for k in ("authenticated_install_verified","authoritative_core_result_verified","old_session_denial_verified"):
            self.assertIs(report[k],False)

    def test_flag_off_and_wrong_origin_both_fail_differently(self):
        self.assertEqual(self.witness(0,"normal")["routes"]["/home/install"]["result"],"NOT_EXPOSED")
        report=self.witness(1,"redirect")
        self.assertFalse(report["public_routes_ready"],report)
        self.assertEqual(report["routes"]["/home/install"]["result"],"REDIRECT_OTHER_ORIGIN")
        self.assertEqual(report["routes"][probe.INSTALLS]["result"],"EXACT_ANONYMOUS_DENIAL")

    def test_200_old_checker_is_not_a_release_match(self):
        pins={**MANIFEST,"pilot_overlay":{**MANIFEST["pilot_overlay"],"frontend/studio-sdk-check.py":"a"*64}}
        report=self.witness(1,"normal",pins)
        self.assertFalse(report["public_routes_ready"],report)
        self.assertEqual(report["routes"]["/home/studio-sdk-check.py"],{"http":200,"result":"VERSION_MISMATCH"})

    def test_refuses_unexpected_anonymous_data_without_logging_it(self):
        def get(path):
            return 200,{},b"private fixture marker"
        report=probe.check(get,MANIFEST)
        self.assertEqual(report["routes"][probe.INSTALLS]["result"],"UNEXPECTED_ANONYMOUS_SUCCESS")
        self.assertNotIn("private fixture marker",json.dumps(report))


if __name__=="__main__":
    unittest.main()
