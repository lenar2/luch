"""Exercise the new bridge with real SQLite and exact R15.6 grant checks.

Usage: python3 -B test_platform_authority_binding.py AUTHORITY_SOURCE
Issuer cursor is a double: this does not establish a real OAuth transaction.
"""
import ast
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from datetime import datetime, timezone, timedelta
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from platform_authority_binding import initialize, bind_approval, authorize_native, RESOURCE
from platform_issuer_session import ISSUER
from platform_authority_binding import APPROVAL_SQL, BOUND_SESSION_SQL

source = Path(sys.argv.pop(1)).read_text()
start = source.index("def check_scope(")
end = source.find("def bootstrap(", start)
extract = source[start:] if end == -1 else source[start:end]
assert hashlib.sha256(extract.encode()).hexdigest() == "5b2cb1b5d9a2fe1e08d56c787471c09d1399c13c794a066d60b65a4f9de716ad"
env = {"json": json}
exec(compile(ast.parse(extract), "<pinned-authority>", "exec"), env)
grant_check = env["grant_check"]
U="30000000-0000-0000-0000-000000000001"
V="30000000-0000-0000-0000-000000000002"
C="20000000-0000-0000-0000-000000000001"
D="20000000-0000-0000-0000-000000000002"
S="50000000-0000-0000-0000-000000000001"
T="50000000-0000-0000-0000-000000000002"
Z="50000000-0000-0000-0000-000000000003"
CONSENT="60000000-0000-0000-0000-000000000001"
STAMP=datetime(2026,12,5,tzinfo=timezone.utc)
NEWSTAMP=STAMP+timedelta(seconds=1)
SCOPE="openid email profile"
OP={"tool":"files_read","deviceId":"device","path":"/permitted/test.md","operation":"text"}
POLICY=json.dumps({"tools":["files_read"],"devices":["device"],"fileOps":["text"],"fileRoots":["/permitted"]})

class Issuer:
    def __init__(self):
        self.approvals={"approval1":(U,C,CONSENT,STAMP),"approval2":(U,C,CONSENT,NEWSTAMP),
                        "same-version":(U,C,CONSENT,STAMP.astimezone(timezone(timedelta(hours=7))))}
        self.sessions={S:(U,C,CONSENT,STAMP),T:(U,C,CONSENT,STAMP),Z:(U,C,CONSENT,NEWSTAMP)}
        self.fail=False; self.after=None; self.calls=0
    def cursor(self): return self
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def execute(self,sql,p):
        self.calls+=1
        if self.fail: raise RuntimeError("issuer unavailable")
        if sql==APPROVAL_SQL:
            aid,u,c,res,scope,scope2=p
            assert res==RESOURCE and scope==scope2=="email openid profile"
            a=self.approvals.get(aid)
            self.row=a[2:] if a and a[:2]==(u,c) else None
        elif sql==BOUND_SESSION_SQL:
            sid,u,c,consent,stamp,scope,scope2,res,scope3=p
            assert res==RESOURCE and scope==scope2==scope3=="email openid profile"
            self.row=(self.sessions.get(sid)==(u,c,consent,stamp),)
            if self.after: self.after()
        else: raise AssertionError("unexpected SQL")
    def fetchone(self): return self.row

class BindingTest(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:",isolation_level=None)
        self.c.executescript("""create table grants(subject text,client text,epoch integer,revoked integer,policy text,primary key(subject,client));
        create table pending_revocations(subject text,client text);
        create table grant_ops(request_id text primary key,subject text,client text,generation integer,state text);
        create table revocation_ops(request_id text primary key,subject text,client text,target_revoked integer,base_epoch integer,state text,result_epoch integer);""")
        initialize(self.c)
        self.issuer=Issuer()
    def bind(self,aid="approval1",gen=1,request="grant1",u=U,c=C):
        self.c.execute("begin immediate")
        try:
            if gen==1 and not self.c.execute("select 1 from grants").fetchone():
                self.c.execute("insert into grants values(?,?,1,0,?)",(U,C,POLICY))
                self.c.execute("insert into grant_ops values(?,?,?,1,'COMMITTED')",("grant1",U,C))
            if gen==3:
                self.c.execute("update grants set epoch=3,revoked=0 where epoch=2 and revoked=1")
                self.c.execute("insert into revocation_ops values(?,?,?,0,2,'COMMITTED',3)",("grant3",U,C))
            ok=bind_approval(self.c,self.issuer,subject=u,client_id=c,generation=gen,
              authorization_id=aid,oauth_scope=SCOPE,request_id=request)
            if ok: self.c.commit()
            else: self.c.rollback()
            return ok
        except:
            self.c.rollback();raise
    def auth(self,s=S,u=U,c=C,op=OP,gen=None,iss=ISSUER):
        return authorize_native(self.c,self.issuer,dict(iss=iss,sub=u,client_id=c,session_id=s),op,grant_check,expected_generation=gen)
    def revoke(self): self.c.execute("update grants set epoch=2,revoked=1")
    def test_unbound(self): self.assertFalse(self.auth()[0])
    def test_bind_and_use(self):
        self.assertTrue(self.bind()); self.assertEqual(self.auth(),(True,"",1))
    def test_no_transaction(self):
        with self.assertRaises(RuntimeError):
            bind_approval(self.c,self.issuer,subject=U,client_id=C,generation=1,authorization_id="approval1",oauth_scope=SCOPE,request_id="grant1")
    def test_wrong_operation(self):
        self.assertFalse(self.bind(request="other")); self.assertIsNone(self.c.execute("select 1 from grants").fetchone())
    def test_wrong_approval(self): self.assertFalse(self.bind(aid="missing"))
    def test_cross_identity(self):
        self.assertTrue(self.bind())
        before=self.issuer.calls
        self.assertFalse(self.auth(u=V)[0]);self.assertFalse(self.auth(c=D)[0])
        self.assertEqual(self.issuer.calls,before)
    def test_scope_and_identity_injection(self):
        self.assertTrue(self.bind())
        self.assertFalse(self.auth(op=dict(OP,path="/unpermitted/test.md"))[0])
        self.assertFalse(self.auth(op=dict(OP,subject=V))[0])
    def test_same_consent_second_session(self):
        self.assertTrue(self.bind());self.assertTrue(self.auth(s=T)[0])
    def test_revocation(self):
        self.assertTrue(self.bind());self.revoke();self.assertFalse(self.auth()[0])
    def test_pending(self):
        self.assertTrue(self.bind())
        self.c.execute("insert into pending_revocations values(?,?)",(U,C))
        self.assertFalse(self.auth()[0])
    def test_regrant_no_rebinding_old_consent(self):
        self.assertTrue(self.bind());self.revoke()
        self.assertFalse(self.bind(aid="same-version",gen=3,request="grant3"))
        self.assertEqual(self.c.execute("select epoch,revoked from grants").fetchone(),(2,1))
        self.assertFalse(self.auth()[0])
    def test_new_consent_new_generation(self):
        self.assertTrue(self.bind());self.revoke()
        self.assertTrue(self.bind(aid="approval2",gen=3,request="grant3"))
        self.assertFalse(self.auth()[0]);self.assertFalse(self.auth(s=Z,gen=1)[0])
        self.assertEqual(self.auth(s=Z,gen=3),(True,"",3))
    def test_noop_regrant_not_binding(self):
        self.c.execute("insert into grants values(?,?,1,0,?)",(U,C,POLICY))
        self.c.execute("insert into revocation_ops values(?,?,?,0,1,'COMMITTED',1)",("noop",U,C))
        self.assertFalse(self.bind(request="noop"))
    def test_idempotent_exact(self):
        self.assertTrue(self.bind());self.assertTrue(self.bind())
        self.assertFalse(self.bind(aid="same-version"))
    def test_issuer_unavailable(self):
        self.assertTrue(self.bind());self.issuer.fail=True
        with self.assertRaises(RuntimeError): self.auth()
    def test_revoke_during_issuer_read(self):
        self.assertTrue(self.bind());self.issuer.after=self.revoke
        self.assertFalse(self.auth()[0])
    def test_wrong_issuer_nil(self):
        self.assertTrue(self.bind())
        self.assertFalse(self.auth(iss="https://invalid")[0])
        self.assertFalse(self.auth(s="00000000-0000-0000-0000-000000000000")[0])
    def tearDown(self): self.c.close()

if __name__=="__main__": unittest.main(verbosity=2)
