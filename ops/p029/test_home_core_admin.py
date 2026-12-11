import os
import sqlite3
import tempfile
import unittest
import time
import sys
import hashlib
from pathlib import Path
from contextlib import contextmanager
from types import SimpleNamespace
from admin_api import AdminAPI, EntitlementStore, APIError
from admin_core_adapters import CoreAdminAuthorization
from home_core_admin import HomeCoreAdminSession

class FakeCore:
    def __init__(self):
        self.binding={"subject":"owner"}
    def refresh_if_due(self,*args):pass
    def _current_binding(self,*args):return self.binding

class SessionTests(unittest.TestCase):
    def setUp(self):
        self.core=FakeCore()
        self.session={"uid":"home-account","digest":"session-hash","csrf":"fixture"}
        self.auth=HomeCoreAdminSession(self.connect,self.core)
        self.handler=SimpleNamespace(session=lambda c:self.session,check_origin=lambda:True,
            headers={"X-LUCH-CSRF":"fixture"})
    @contextmanager
    def connect(self):yield object()
    def test_existing_session_binding(self):
        p=self.auth.authenticate(self.handler,True)
        self.assertEqual(self.auth.verified_subject(p),"owner")
        self.core.binding=None
        self.assertIsNone(self.auth.verified_subject(p))
    def test_origin_csrf_and_no_client_claim(self):
        self.handler.headers={}
        with self.assertRaises(APIError):self.auth.authenticate(self.handler,True)
        self.handler.headers={"X-LUCH-CSRF":"fixture"}
        self.handler.check_origin=lambda:False
        with self.assertRaises(APIError):self.auth.authenticate(self.handler,True)
        self.assertIsNone(self.auth.verified_subject({"subject":"owner"}))
    def test_session_not_admin(self):
        p=self.auth.authenticate(self.handler,False)
        acl=CoreAdminAuthorization(self.auth.verified_subject,lambda subject,target,action:False)
        self.assertIsNone(acl(p,"owner","grant"))

@unittest.skipUnless(os.environ.get("LUCH_HOME_TEST_APP"),"requires actual Home source")
class ActualHomeBindingTests(unittest.TestCase):
    def test_existing_home_session_and_core_binding(self):
        # Actual deployed code, but only temporary sessions and test identity.
        # No production token, database, network call or server process.
        sys.path.insert(0,os.environ["LUCH_HOME_TEST_APP"])
        import server as home
        core=home.account_core
        sid="fixture-session-token-"+("x"*20)
        digest=hashlib.sha256(sid.encode()).hexdigest()
        uid="fixture-home";subject="fixture-core";now=int(time.time())
        with tempfile.TemporaryDirectory() as d:
            dbpath=Path(d)/"home.sqlite"
            @contextmanager
            def connect():
                c=sqlite3.connect(dbpath);c.row_factory=sqlite3.Row
                try:
                    with c:yield c
                finally:c.close()
            with connect() as c:
                c.executescript("""CREATE TABLE users(id TEXT PRIMARY KEY, username TEXT);
                  CREATE TABLE sessions(digest TEXT PRIMARY KEY,user_id TEXT,csrf TEXT,expires INT);
                  CREATE TABLE home_core_links(user_id TEXT PRIMARY KEY,subject TEXT,generation INT,active INT);""")
                c.execute("INSERT INTO users VALUES(?,?)",(uid,"fixture"))
                c.execute("INSERT INTO sessions VALUES(?,?,?,?)",(digest,uid,"fixture-csrf",now+86400))
                c.execute("INSERT INTO home_core_links VALUES(?,?,1,1)",(uid,subject))
            # Seed the same in-memory binding shape that account_core.complete
            # establishes after issuer verification; OAuth exchange is not tested.
            binding={"subject":subject,"generation":1,"expires":now+86400,"catalog":{}}
            core.sessions[(uid,digest)]=binding
            self.addCleanup(core.sessions.pop,(uid,digest),None)
            handler=SimpleNamespace(headers={"Cookie":"luch_home_sid="+sid,"X-LUCH-CSRF":"fixture-csrf",
                "Origin":home.PUBLIC_ORIGIN},client_address=("127.0.0.1",1))
            handler.session=lambda c:home.Handler.session(handler,c)
            handler.public_origin=lambda:home.PUBLIC_ORIGIN
            handler.check_origin=lambda:home.Handler.check_origin(handler)
            # The fixture has a fresh binding. Avoid any renewal/network path.
            original_refresh=core.refresh_if_due
            core.refresh_if_due=lambda *args:None
            self.addCleanup(setattr,core,"refresh_if_due",original_refresh)
            auth=HomeCoreAdminSession(connect,core)
            p=auth.authenticate(handler,True)
            self.assertEqual(auth.verified_subject(p),subject)
            acl=CoreAdminAuthorization(auth.verified_subject,lambda s,t,a:s==t==subject)
            store=EntitlementStore(Path(d)/"admin.sqlite",{"free":3000000},"free",lambda a:0)
            api=AdminAPI(store,acl,lambda a:a==subject)
            self.assertEqual(api.dispatch("POST","/v1/admin/accounts/"+subject+"/credit-grants",p,
                {"amount_micro_usd":1000},"fixture-op")[0],200)
            self.assertEqual(api.dispatch("POST","/v1/admin/accounts/other/credit-grants",p,
                {"amount_micro_usd":1000},"other-op")[0],403)
            with connect() as c:c.execute("UPDATE home_core_links SET active=0 WHERE user_id=?",(uid,))
            self.assertIsNone(auth.verified_subject(p))
            self.assertEqual(api.dispatch("POST","/v1/admin/accounts/"+subject+"/credit-grants",p,
                {"amount_micro_usd":1000},"after-revoke")[0],403)

if __name__=="__main__":unittest.main()
