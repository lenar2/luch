"""Private install composition through real Home HTTP/SQLite and a local DCR double."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
import uuid
from unittest.mock import patch

import platform_dcr_client as client

HOME = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("studio_checker", HOME / "frontend/studio-sdk-check.py")
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class Issuer(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send_json(self, status, value):
        raw = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.send_json(200 if self.path == "/health" else 404, {})

    def do_POST(self):
        if self.path != "/oauth/clients/register":
            return self.send_json(404, {})
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(request)
        self.send_json(201, {**request, "client_id": self.server.client_id,
                             "response_types": ["code"]})


class Composition(unittest.TestCase):
    def test_exact_recipient_export_from_dynamic_registration(self):
        with tempfile.TemporaryDirectory() as work, contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {"PLATFORM_PRIVATE_INSTALL": "1"}))
            stack.enter_context(patch.object(sys, "path", [str(HOME / "app"), *sys.path]))
            stack.enter_context(patch.object(client, "checks", {}))
            def test_path(path):
                return Path(work) / path.removeprefix("/results/")
            stack.enter_context(patch.object(client, "P", test_path))
            issuer = ThreadingHTTPServer(("127.0.0.1", 0), Issuer)
            issuer.client_id = str(uuid.uuid4())
            issuer.requests = []
            thread = threading.Thread(target=issuer.serve_forever)
            thread.start()
            for cleanup in (issuer.server_close, thread.join, issuer.shutdown):
                stack.callback(cleanup)
            stack.enter_context(patch.object(client, "I", "http://127.0.0.1:" + str(issuer.server_port)))
            # The actual export must carry the normal fixture issuer fields checked before OAuth.
            # The standalone harness rewrites issuer globals; restore them when
            # this test is run in the same process as lifecycle/receipt tests.
            import studio_oauth
            fields = ("ISSUER", "REGISTRATION_ENDPOINT", "AUTHORIZATION_ENDPOINT",
                      "TOKEN_ENDPOINT", "OAUTH_RESOURCE", "OAUTH_SCOPE")
            stack.enter_context(patch.multiple(studio_oauth, **{
                field: getattr(studio_oauth,field) for field in fields}))
            client.register()
            self.assertEqual(len(issuer.requests), 1)
            report = test_path("/results/platform-registration.json").read_text()
            data = json.loads(report)
            export = data["private_handoff"]
            self.assertTrue(data["checks"]["private_recipient_handoff_exact"])
            self.assertEqual(export["oauth_config"]["client_id"], issuer.client_id)
            self.assertNotIn('"recipient_code"', report)
            self.assertNotIn('"invite"', report)
            # Map only transport to the pinned fixture host; the exact equality checks remain.
            oauth = data["oauth"]
            for field in ("authorization_endpoint", "token_endpoint"):
                oauth[field] = oauth[field].replace(client.I, "http://issuer:8000", 1)
            export["oauth_config"] = dict(oauth)
            checker.validate_install_handoff(export, data["manifest"], oauth, fixture=True)
            with self.assertRaisesRegex(ValueError, "INSTALL_HANDOFF_MISMATCH"):
                checker.validate_install_handoff({**export, "core_grant_created": True},
                                                 data["manifest"], oauth, fixture=True)
            with self.assertRaisesRegex(ValueError, "INSTALL_HANDOFF_MISMATCH"):
                checker.validate_install_handoff(export, data["manifest"],
                                                 {**oauth, "client_id": str(uuid.uuid4())},
                                                 fixture=True)
            with self.assertRaisesRegex(ValueError, "OAUTH_CONFIG_MISMATCH"):
                checker.validate_install_handoff(export, data["manifest"], oauth)


if __name__ == "__main__":
    unittest.main()
