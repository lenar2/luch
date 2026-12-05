#!/usr/bin/env python3
"""Exercise the published Home Google-login implementation, with synthetic issuer/SQLite only.

Input is the immutable, credential-free `release.json.gz.b64` from the existing Home owner
and exact PR35 checkout. Apply only its original Google module / subject-compatibility hunk
into a temporary copy. No server, provider or browser request is made by this harness.
"""
import argparse
import base64
import contextlib
import gzip
import hashlib
import json
import pathlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse

PACKAGE_BLOB = "dc723d27a234ba5dce14a7a8894ca54ad4321b84"
CORE_BLOB = "bcb618f3723dde0374f7526c1a1cdc653ae0944f"
HOME_COMMIT = "2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24"
ISSUER = "https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1"
WEB_CALLBACK = "https://luch.lenarsalimov.ru/home/api/core/callback"


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def run(checkout, package):
    assert subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip() == HOME_COMMIT
    raw = package.read_bytes()
    assert git_blob(raw) == PACKAGE_BLOB, "Source package differs from the immutable owner blob"
    patch = json.loads(gzip.decompress(base64.b64decode(raw)))["home.patch"]
    sections = re.split(r"(?m)(?=^--- a/)", patch)
    google = next(x for x in sections if x.startswith("--- a/app/home_google_login.py\n"))
    subject = next(x for x in sections if x.startswith("--- a/app/account_core.py\n"))
    server = next(x for x in sections if x.startswith("--- a/app/server.py\n"))
    assert '"/api/login/google"' in server and '"/home/?login="' in server
    assert 'self.send_header("Set-Cookie",issued)' in server and 'self.send_response(303)' in server
    assert git_blob((checkout / "home/app/account_core.py").read_bytes()) == CORE_BLOB
    with tempfile.TemporaryDirectory(prefix="luch-mobile-exact-google-") as temp:
        root = pathlib.Path(temp)
        shutil.copytree(checkout / "home/app", root / "app")
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1"], cwd=root, input=subject + google, text=True, check=True)
        google_source = (root / "app/home_google_login.py").read_bytes()
        # Compare actual added source bytes to the immutable diff, independent of patch application.
        expected = "\n".join(line[1:] for line in google.splitlines() if line.startswith("+") and not line.startswith("+++")) + "\n"
        assert google_source == expected.encode()
        print("EXACT_GOOGLE_SOURCE_SHA256=" + hashlib.sha256(google_source).hexdigest(), flush=True)
        sys.path.insert(0, str(root / "app"))
        import account_core as core
        import home_google_login as gl
        core.CLIENT_ID = "11111111-2222-4333-8444-555555555555" # wholly synthetic; no provider call

        class Contract(unittest.TestCase):
            def setUp(self):
                self.db_dir = tempfile.TemporaryDirectory(dir=root)
                self.addCleanup(self.db_dir.cleanup)
                self.db = pathlib.Path(self.db_dir.name) / "fixture.sqlite"
                self.discoverable = True
                self.exchanges = []
                gl._pending.clear()
                core.sessions.clear()
                core.pending.clear()
                core._exchange = self.exchange
                core._discover = self.discover
                with self.connect() as c:
                    c.executescript("""CREATE TABLE users(id TEXT PRIMARY KEY,username TEXT UNIQUE,salt BLOB,password_hash BLOB,
                        created INTEGER,recovery_digest TEXT,terms_version TEXT,terms_accepted_at INTEGER);
                        CREATE TABLE sessions(digest TEXT PRIMARY KEY,user_id TEXT,csrf TEXT,created INT,expires INT);
                        CREATE TABLE core_settings_link(sid TEXT,stage TEXT,expires INT,sub TEXT);""")
                    core.initialize(c); gl.initialize(c)
                    for uid in ("a", "b"):
                        c.execute("INSERT INTO users VALUES(?,?,X'00',X'00',0,NULL,'terms',0)", (uid, "home-" + uid))
                        c.execute("INSERT INTO sessions VALUES(?,?,?,?,?)", ("old-" + uid, uid, "fixture-csrf", 0, int(time.time()) + 600))
                    c.execute("INSERT INTO home_core_links VALUES('a','fixture-subject-a',7,1)")
                    c.execute("INSERT INTO home_core_chat VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", ("a", "1" * 32, "fixture-subject-a", "device-a",
                        "chatgpt", "thread-a", "existing shared history", "pending", int(time.time()), "fixture-carrier", None, None))

            @contextlib.contextmanager
            def connect(self):
                c = sqlite3.connect(self.db); c.row_factory = sqlite3.Row
                c.execute("PRAGMA foreign_keys=ON")
                try:
                    with c: yield c
                finally: c.close()

            def exchange(self, code, verifier):
                self.exchanges.append((code, core._b64(hashlib.sha256(verifier.encode()).digest())))
                subject = {"synthetic-a": "fixture-subject-a", "synthetic-b": "fixture-subject-b", "synthetic-new": "fixture-subject-new"}[code]
                return subject, "synthetic-core-token", time.time() + 300

            def discover(self, _):
                if not self.discoverable: raise ValueError("synthetic Core unavailable")
                return None, {"observed_at": 1, "tools": []}, []

            def begin(self, session=None, locale="ru"):
                value, cookie = gl.start(core, session, locale)
                url = urllib.parse.urlsplit(value["authorization_url"])
                query = urllib.parse.parse_qs(url.query)
                self.assertEqual(ISSUER + "/oauth/authorize", f"{url.scheme}://{url.netloc}{url.path}")
                self.assertEqual([WEB_CALLBACK], query["redirect_uri"])
                self.assertEqual(["S256"], query["code_challenge_method"])
                self.assertEqual(["openid email profile"], query["scope"])
                self.assertIn("HttpOnly; Secure; SameSite=Lax", cookie)
                self.assertIn("Path=/home/api/core/callback", cookie)
                return query["state"][0], cookie.split(";")[0], query["code_challenge"][0]

            def finish(self, state, cookie, code="synthetic-a", session=None):
                return gl.finish(core, self.connect, state, code, cookie, session, 3600, "terms", lambda *_: None)

            def session_digest(self, issued):
                self.assertIsNotNone(issued); self.assertIn("Path=/home; HttpOnly; Secure; SameSite=Lax", issued)
                return gl.digest(issued.split(";", 1)[0].split("=", 1)[1])

            def test_browser_bound_state_and_s256_existing_home_subject(self):
                state, cookie, challenge = self.begin()
                self.assertIsNone(self.finish(state, "luch_home_google=" + "A" * 43)[0])
                self.assertEqual([], self.exchanges)
                issued, locale = self.finish(state, cookie)
                sid = self.session_digest(issued); self.assertEqual("ru", locale)
                self.assertEqual([("synthetic-a", challenge)], self.exchanges)
                with self.connect() as c:
                    self.assertEqual("a", c.execute("SELECT user_id FROM home_google_identity WHERE issuer=? AND subject=?", (ISSUER, "fixture-subject-a")).fetchone()[0])
                    self.assertEqual("a", c.execute("SELECT user_id FROM sessions WHERE digest=?", (sid,)).fetchone()[0])
                    self.assertEqual(2, c.execute("SELECT COUNT(*) FROM users").fetchone()[0])
                    self.assertEqual(7, core._binding(c, "a", sid)[1]["generation"])
                    self.assertEqual("existing shared history", core.chat_history(c, "a", sid)[1]["jobs"][0]["message"])

            def test_repeat_browser_signin_reuses_same_account_generation_and_history(self):
                for locale in ("ru", "en"):
                    state, cookie, _ = self.begin(locale=locale); issued, actual_locale = self.finish(state, cookie)
                    sid = self.session_digest(issued); self.assertEqual(locale, actual_locale)
                    with self.connect() as c:
                        self.assertEqual("a", c.execute("SELECT user_id FROM sessions WHERE digest=?", (sid,)).fetchone()[0])
                        self.assertEqual(7, core._binding(c, "a", sid)[1]["generation"])
                        self.assertEqual(1, len(core.chat_history(c, "a", sid)[1]["jobs"]))
                        self.assertEqual(2, c.execute("SELECT COUNT(*) FROM users").fetchone()[0])

            def test_new_synthetic_subject_provisioned_once_not_per_client(self):
                owners = []
                for _ in range(2):
                    state, cookie, _ = self.begin(); issued, _ = self.finish(state, cookie, "synthetic-new")
                    sid = self.session_digest(issued)
                    with self.connect() as c: owners.append(c.execute("SELECT user_id FROM sessions WHERE digest=?", (sid,)).fetchone()[0])
                self.assertEqual(owners[0], owners[1])
                with self.connect() as c: self.assertEqual(3, c.execute("SELECT COUNT(*) FROM users").fetchone()[0])

            def test_existing_foreign_signed_in_account_cannot_take_linked_subject(self):
                b = {"uid": "b", "digest": "old-b"}
                state, cookie, _ = self.begin(b)
                self.assertIsNone(self.finish(state, cookie, session=b)[0])
                with self.connect() as c:
                    self.assertEqual(0, c.execute("SELECT COUNT(*) FROM home_google_identity WHERE user_id='b'").fetchone()[0])
                    self.assertEqual(2, c.execute("SELECT COUNT(*) FROM users").fetchone()[0])

            def test_cancel_expiry_duplicate_and_session_mismatch_do_not_issue_cookie(self):
                state, cookie, _ = self.begin(); self.assertIsNone(self.finish(state, cookie, "")[0]); self.assertIsNone(self.finish(state, cookie)[0])
                state, cookie, _ = self.begin(); gl._pending[gl.digest(state)]["expires"] = 0
                self.assertIsNone(self.finish(state, cookie)[0])
                state, cookie, _ = self.begin({"uid": "b", "digest": "old-b"}); self.assertIsNone(self.finish(state, cookie)[0])
                self.assertEqual([], self.exchanges)
                state, cookie, _ = self.begin(); self.assertIsNotNone(self.finish(state, cookie)[0]); self.assertIsNone(self.finish(state, cookie)[0])
                self.assertEqual(1, len(self.exchanges))

            def test_identity_survives_without_fabricated_core_authorization(self):
                self.discoverable = False
                state, cookie, _ = self.begin(); issued, _ = self.finish(state, cookie)
                sid = self.session_digest(issued)
                with self.connect() as c:
                    self.assertEqual("a", c.execute("SELECT user_id FROM sessions WHERE digest=?", (sid,)).fetchone()[0])
                    self.assertFalse(core.view(c, "a", sid)["session_ready"])
                    self.assertEqual(403, core.chat_history(c, "a", sid)[0])
                    self.assertFalse(core.subject_compatible(c, "a", "fixture-subject-b"))
                    # Original live Google-identity guard still denies a different Core subject after removing the old active link.
                    c.execute("UPDATE home_core_links SET active=0,subject=NULL WHERE user_id='a'")
                    self.assertFalse(core.subject_compatible(c, "a", "fixture-subject-b"))

        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Contract))
        if not result.wasSuccessful(): raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--home-checkout", type=pathlib.Path, required=True)
    parser.add_argument("--source-package", type=pathlib.Path, required=True)
    args = parser.parse_args()
    run(args.home_checkout.resolve(), args.source_package.resolve())
