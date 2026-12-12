"""Private pilot contract at the existing Home HTTP boundary, disposable SQLite only."""
import concurrent.futures
import json
import importlib.util
import pathlib
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import os

HOME = pathlib.Path(__file__).resolve().parents[1]
P = "/api/studio/private/"


class InstallHttpTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = pathlib.Path(tmp.name)/"home.sqlite"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port = sock.getsockname()[1]
        self.base = f"http://127.0.0.1:{port}"
        env = {**os.environ,"LUCH_HOME_DB":str(self.db),"LUCH_STUDIO_PRIVATE_PILOT":"1"}
        env["LUCH_STUDIO_ISSUER_PERMISSIONS"] = "1" if self._testMethodName=="test_permission_link_stays_exact_after_remove" else "0"
        cmd = f"import server;server.initialize();server.BoundedServer(('127.0.0.1',{port}),server.Handler).serve_forever()"
        self.proc = subprocess.Popen([sys.executable,"-c",cmd],cwd=HOME/"app",env=env,
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop)
        for _ in range(60):
            try:
                if self.req("/healthz")[0]==200:break
            except OSError:time.sleep(.025)
        else:self.fail("server never started")
        self.dev = self.account("appauthor")
        self.buyer = self.account("clientone")
        self.other = self.account("clienttwo")
        self.data = {"name":"Release notes reader","redirect_uri":"https://demo.invalid/callback",
                     "requested_scope":"files_read","description":"Private test","intent_key":"a"*32}
        self.app = self.req("/api/studio/register", self.data, self.dev)[1]["id"]
        self.revision = self.req("/api/studio", who=self.dev)[1]["apps"][0]["draft_revision"]

    def stop(self):
        self.proc.terminate()
        self.proc.wait(timeout=10)

    def req(self,path,body=None,who=None,*,csrf=True,origin="https://luch.lenarsalimov.ru"):
        h = {"Origin":origin}
        if who:
            h["Cookie"]=who[0]
            if csrf:h["X-LUCH-CSRF"]=who[1]
        if body is not None:h["Content-Type"]="application/json"
        q=urllib.request.Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers=h)
        try:r=urllib.request.urlopen(q,timeout=4)
        except urllib.error.HTTPError as e:r=e
        with r:
            return r.status, json.loads(r.read()) if "json" in r.headers.get("content-type","") else {},r.headers

    def account(self,name):
        st,x,h=self.req("/api/register",{"username":name,"password":"temporary-pilot-test-password","accepted_terms":True})
        self.assertEqual(st,200)
        return h["set-cookie"].split(";")[0],x["csrf"]

    def register_fixture_client(self):
        # No DCR claims: the separate existing Platform DCR integration suite covers issuance.
        with sqlite3.connect(self.db) as c:
            c.execute("INSERT INTO studio_oauth_clients VALUES(?,?,?,'registered',?,?)",
                      (self.app,self.data["name"]+" (LUCH Studio "+self.app[:12]+")",self.data["redirect_uri"],
                       "12345678-1000-4000-8000-0123456789ab",int(time.time())))

    def code(self,who=None):
        st,x,_=self.req(P+"recipient-code",{},who or self.buyer)
        self.assertEqual(st,201)
        return x["recipient_code"]

    def share(self,code,who=None):
        return self.req(P+"invite",{"id":self.app,"draft_revision":self.revision,"recipient_code":code},who or self.dev)

    def issue(self):
        self.register_fixture_client()
        st,x,_=self.share(self.code())
        self.assertEqual(st,201)
        return x["invite"]

    def install(self,token,who=None,confirmed=True):
        return self.req(P+"install",{"invite":token,"confirmed":confirmed},who or self.buyer)

    def test_owner_requires_current_issuer_registration_and_code_is_one_use(self):
        code=self.code()
        self.assertEqual(self.share(code)[0],409)
        self.register_fixture_client()
        self.assertEqual(self.share(code,self.other)[0],404)
        self.assertEqual(self.share(code)[0],201)
        self.assertEqual(self.share(code)[0],404)

    def test_private_preview_explicit_install_and_no_core_grant(self):
        token=self.issue()
        self.assertEqual(self.req(P+"preview",{"invite":token},self.other)[0],404)
        self.assertEqual(self.req(P+"preview",{"invite":token})[0],401)
        self.assertEqual(self.req(P+"preview",{"invite":token},self.buyer,csrf=False)[0],403)
        self.assertEqual(self.req(P+"preview",{"invite":token},self.buyer,origin="https://other.invalid")[0],403)
        st,x,_=self.req(P+"preview",{"invite":token},self.buyer)
        self.assertEqual(st,200);self.assertEqual(x["app"]["developer"],"appauthor")
        self.assertFalse(x["core_grant_created"])
        self.assertNotIn("client_id",oneline(x))
        self.assertEqual(self.install(token,self.other)[0],404)
        self.assertEqual(self.install(token,confirmed=False)[0],400)
        st,x,_=self.install(token)
        self.assertEqual(st,201);self.assertFalse(x["install"]["core_grant_created"])
        self.assertEqual(x["install"]["execution_status"],"not_connected")
        self.assertFalse(self.req("/api/core",who=self.buyer)[1]["linked"])
        self.assertEqual(self.req(P+"installs",who=self.other)[1]["installs"],[])

    def test_concurrent_redeem_and_lost_ack_return_same_install(self):
        token=self.issue()
        with concurrent.futures.ThreadPoolExecutor(4) as p:
            receipts=list(p.map(lambda _:self.install(token), range(4)))
        self.assertEqual(sorted(st for st,_,_ in receipts),[200,200,200,201])
        self.assertEqual(len({x["install"]["id"] for _,x,_ in receipts}),1)
        self.assertEqual(len(self.req(P+"installs",who=self.buyer)[1]["installs"]),1)
        with sqlite3.connect(self.db) as c:
            self.assertIsNone(c.execute("SELECT digest FROM studio_private_invites WHERE digest=?",(token,)).fetchone())
            self.assertEqual(c.execute("SELECT COUNT(*) FROM grants").fetchone()[0],0)

    def test_lost_reply_status_is_exact_active_recipient_and_expiry_bound(self):
        token=self.issue()
        self.assertNotIn("installation_confirmed",self.req(P+"preview",{"invite":token},self.buyer)[1])
        st, installed, _=self.install(token)
        self.assertEqual(st,201)
        status={"ok":True,"installation_confirmed":True,"version_switched":False,"core_grant_created":False}
        for _ in range(2):
            s, data, _=self.req(P+"preview",{"invite":token},self.buyer)
            self.assertEqual((s,data),(200,status))
        self.assertEqual(self.req(P+"preview",{"invite":token},self.other)[0],404)
        self.assertEqual(self.req(P+"preview",{"invite":token})[0],401)
        self.assertEqual(self.req(P+"preview",{"invite":token},self.buyer,csrf=False)[0],403)
        with sqlite3.connect(self.db) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM studio_private_installs").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM grants").fetchone()[0],0)
            c.execute("UPDATE studio_private_invites SET expires=0")
        self.assertEqual(self.req(P+"preview",{"invite":token},self.buyer)[0],404)
        self.assertEqual(self.req(P+"remove",{"id":installed["install"]["id"]},self.buyer)[0],200)

    def test_permission_link_stays_exact_after_remove(self):
        token=self.issue()
        ident=self.install(token)[1]["install"]["id"]
        want="https://api.lenarsalimov.ru/browser-bridge-v1/oauth/consent?manage_client=12345678-1000-4000-8000-0123456789ab"
        def permission(who):
            return self.req(P+"installs",who=who)
        self.assertEqual(permission(None)[0],401)
        self.assertEqual(permission(self.dev)[1]["installs"],[])
        self.assertEqual(permission(self.other)[1]["installs"],[])
        self.assertEqual(permission(self.buyer)[1]["installs"][0]["issuer_permission_url"],want)
        st,x,_=self.req(P+"remove",{"id":ident},self.buyer)
        self.assertEqual(st,200)
        self.assertFalse(x["core_grant_revoked"])
        self.assertEqual(permission(self.buyer)[1]["installs"][0]["issuer_permission_url"],want)

    def test_removed_app_cannot_be_reinstalled_by_old_link(self):
        token=self.issue()
        ident=self.install(token)[1]["install"]["id"]
        self.assertEqual(self.req(P+"remove",{"id":ident},self.other)[0],404)
        st,x,_=self.req(P+"remove",{"id":ident},self.buyer)
        self.assertEqual(st,200);self.assertFalse(x["core_grant_revoked"])
        self.assertEqual(self.install(token)[0],404)
        row=self.req(P+"installs",who=self.buyer)[1]["installs"][0]
        self.assertIsNotNone(row["removed"])
        self.assertNotIn("issuer_permission_url",row)

    def test_changed_draft_and_expired_invite_rejected(self):
        token=self.issue()
        update={k:v for k,v in self.data.items() if k!="intent_key"}|{"id":self.app,"description":"Changed"}
        self.assertEqual(self.req("/api/studio/configure",update,self.dev)[0],200)
        self.assertEqual(self.install(token)[0],409)
        with sqlite3.connect(self.db) as c:c.execute("UPDATE studio_private_invites SET expires=0")
        self.assertEqual(self.install(token)[0],404)

    def test_same_account_cannot_offer_to_itself_and_code_rotation_revokes_previous(self):
        self.register_fixture_client()
        self.assertEqual(self.share(self.code(self.dev))[0],404)
        old=self.code();new=self.code()
        self.assertEqual(self.share(old)[0],404)
        self.assertEqual(self.share(new)[0],201)

    def test_consent_setup_only_from_exact_active_recipient_install(self):
        token=self.issue()
        installed=self.install(token)[1]["install"]
        req={"id":installed["id"]}
        self.assertEqual(self.req(P+"handoff",req,self.other)[0],404)
        self.assertEqual(self.req(P+"handoff",req,self.dev)[0],404)
        self.assertEqual(self.req(P+"handoff",req,self.buyer,csrf=False)[0],403)
        st,x,_=self.req(P+"handoff",req,self.buyer)
        self.assertEqual(st,200)
        self.assertEqual(x["install_id"],installed["id"])
        self.assertFalse(x["core_grant_created"])
        self.assertEqual(x["oauth_config"]["client_id"],"12345678-1000-4000-8000-0123456789ab")
        self.assertNotIn("access_token",oneline(x))
        self.assertNotIn("client_secret",oneline(x))
        self.assertFalse(self.req("/api/core",who=self.buyer)[1]["linked"])
        spec=importlib.util.spec_from_file_location("sdk_check", HOME/"frontend/studio-sdk-check.py")
        checker=importlib.util.module_from_spec(spec);spec.loader.exec_module(checker)
        checker.validate_install_handoff(x,x["sdk_config"],x["oauth_config"])
        alien={**x["oauth_config"],"client_id":"22345678-1000-4000-8000-0123456789ab"}
        with self.assertRaisesRegex(ValueError,"INSTALL_HANDOFF_MISMATCH"):
            checker.validate_install_handoff(x,x["sdk_config"],alien)
        self.assertEqual(self.req(P+"remove",req,self.buyer)[0],200)
        self.assertEqual(self.req(P+"handoff",req,self.buyer)[0],404)

    def test_consent_setup_refuses_rotated_issuer_client_identity(self):
        installed=self.install(self.issue())[1]["install"]
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE studio_oauth_clients SET client_id=? WHERE app_id=?",
                      ("32345678-1000-4000-8000-0123456789ab",self.app))
        self.assertEqual(self.req(P+"handoff",{"id":installed["id"]},self.buyer)[0],409)

    def test_installed_version_keeps_exact_handoff_during_compatible_draft(self):
        installed=self.install(self.issue())[1]["install"]
        req={"id":installed["id"]}
        status, original, _ = self.req(P+"handoff",req,self.buyer)
        self.assertEqual(status,200)
        data={k:v for k,v in self.data.items() if k!="intent_key"}|{"id":self.app}
        self.assertEqual(self.req("/api/studio/configure",data|{"description":"Unreleased version"},self.dev)[0],200)
        self.assertEqual(self.req(P+"handoff",req,self.buyer)[:2],(200,original))
        self.assertEqual(self.req(P+"handoff",req,self.other)[0],404)
        self.assertEqual(self.req("/api/studio/configure",data|{"redirect_uri":"https://demo.example/different"},self.dev)[0],200)
        self.assertEqual(self.req(P+"handoff",req,self.buyer)[0],409)
        self.assertEqual(self.req("/api/studio/configure",data,self.dev)[0],200)
        self.assertEqual(self.req(P+"handoff",req,self.buyer)[:2],(200,original))
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE studio_oauth_clients SET status='unknown' WHERE app_id=?",(self.app,))
        self.assertEqual(self.req(P+"handoff",req,self.buyer)[0],409)

    def test_legacy_install_cannot_infer_identity_from_later_draft(self):
        installed=self.install(self.issue())[1]["install"]
        req={"id":installed["id"]}
        with sqlite3.connect(self.db) as c:
            c.execute("DELETE FROM studio_private_install_identity WHERE install_id=?",(installed["id"],))
        self.assertEqual(self.req(P+"handoff",req,self.buyer)[0],200)
        data={k:v for k,v in self.data.items() if k!="intent_key"}|{"id":self.app,"description":"Unreleased"}
        self.assertEqual(self.req("/api/studio/configure",data,self.dev)[0],200)
        self.assertEqual(self.req(P+"handoff",req,self.buyer)[0],409)
        with sqlite3.connect(self.db) as c:
            self.assertIsNone(c.execute("SELECT 1 FROM studio_private_install_identity WHERE install_id=?",
                                        (installed["id"],)).fetchone())

    def test_explicit_update_and_rollback_keep_revision_bound_history(self):
        v1_token=self.issue()
        v1_rev=self.revision
        v1=self.install(v1_token)[1]["install"]["id"]

        def edit(description):
            update={k:v for k,v in self.data.items() if k!="intent_key"}|{"id":self.app,"description":description}
            self.assertEqual(self.req("/api/studio/configure",update,self.dev)[0],200)
            self.revision=self.req("/api/studio",who=self.dev)[1]["apps"][0]["draft_revision"]
            st,r,_=self.share(self.code())
            self.assertEqual(st,201)
            return r["invite"]

        def seed_receipt(install_id, revision, run):
            # Prior durable result reader exercised here; trusted SDK writer covered in the isolated integration.
            summary=json.dumps({"bytes":42,"sha256":"a"*64})
            with sqlite3.connect(self.db) as c:
                c.execute("INSERT INTO studio_private_results VALUES(?,?,?,?,?,1)",(run,install_id,revision,int(time.time()),summary))

        def replace(token, prior, who=None):
            return self.req(P+"install",{"invite":token,"confirmed":True,"replace_install_id":prior},who or self.buyer)

        seed_receipt(v1,v1_rev,"b"*32)
        token=edit("Private test · v2")
        v2_rev=self.revision
        self.assertNotEqual(v1_rev,v2_rev)
        self.assertEqual(self.req(P+"preview",{"invite":token},self.buyer)[1]["replace_install_id"],v1)
        self.assertEqual(self.install(token)[1]["error"],"replacement_confirmation_required")
        self.assertEqual(replace(token,"1"*32)[0],409)
        self.assertEqual(replace(token,v1,self.other)[0],404)
        st,x,_=replace(token,v1)
        self.assertEqual(st,201)
        v2=x["install"]["id"]
        self.assertEqual(x["replaced_install_id"],v1)
        self.assertEqual(self.req(P+"preview",{"invite":token},self.buyer)[1],
                         {"ok":True,"installation_confirmed":True,"version_switched":True,"core_grant_created":False})
        self.assertEqual(self.req(P+"preview",{"invite":v1_token},self.buyer)[0],404)
        self.assertEqual(replace(token,v1)[1]["install"]["id"],v2)
        self.assertEqual(self.install(v1_token)[0],404)
        seed_receipt(v2,v2_rev,"c"*32)

        rollback=edit(self.data["description"])
        self.assertEqual(self.revision,v1_rev)
        competing=self.share(self.code())[1]["invite"]
        st,x,_=replace(rollback,v2)
        self.assertEqual(st,201)
        new=x["install"]["id"]
        self.assertNotIn(new,(v1,v2))
        self.assertEqual(replace(competing,v2)[1]["error"],"install_changed")
        self.assertEqual(self.req(P+"handoff",{"id":v1},self.buyer)[0],404)
        self.assertEqual(self.req(P+"handoff",{"id":v2},self.buyer)[0],404)
        self.assertEqual(self.req(P+"handoff",{"id":new},self.buyer)[1]["configuration_revision"],v1_rev)
        installs={r["id"]:r for r in self.req(P+"installs",who=self.buyer)[1]["installs"]}
        self.assertEqual([r["id"] for r in installs.values() if r["removed"] is None],[new])
        self.assertEqual(installs[v1]["last_test_result"]["run_id"],"b"*32)
        self.assertEqual(installs[v2]["last_test_result"]["run_id"],"c"*32)
        self.assertIsNone(installs[new]["last_test_result"])
        self.assertEqual(self.req(P+"installs",who=self.other)[1]["installs"],[])
        with sqlite3.connect(self.db) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM grants").fetchone()[0],0)

    def test_replacement_does_not_inherit_changed_client(self):
        v1=self.install(self.issue())[1]["install"]["id"]
        update={k:v for k,v in self.data.items() if k!="intent_key"}|{"id":self.app,"description":"v2"}
        self.assertEqual(self.req("/api/studio/configure",update,self.dev)[0],200)
        self.revision=self.req("/api/studio",who=self.dev)[1]["apps"][0]["draft_revision"]
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE studio_oauth_clients SET client_id=? WHERE app_id=?",
                      ("32345678-1000-4000-8000-0123456789ab",self.app))
        self.assertEqual(self.share(self.code())[1]["error"],"replacement_permission_changed")
        self.assertEqual(self.req(P+"installs",who=self.buyer)[1]["installs"][0]["id"],v1)

    def test_ui_routes_and_sensitive_fragment_absent_from_requests(self):
        st,_,headers=self.req("/install")
        self.assertEqual(st,200);self.assertEqual(headers["Referrer-Policy"],"no-referrer")
        self.assertIn("no-store",headers["Cache-Control"])
        self.assertEqual(self.req("/install.js")[0],200)


def oneline(x):
    return json.dumps(x,separators=(",",":"))


if __name__=="__main__":
    unittest.main(verbosity=2)
