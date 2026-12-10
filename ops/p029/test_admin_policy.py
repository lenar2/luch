import sqlite3
import tempfile
import unittest
from pathlib import Path
from admin_api import AdminAPI, EntitlementStore
from admin_core_adapters import CanonicalUsage, CoreAdminAuthorization

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p=Path(self.tmp.name)
        self.ledger=p/"ledger.sqlite"
        with sqlite3.connect(self.ledger) as c:
            c.executescript("""CREATE TABLE agent_telegram_costs(account_id TEXT, spent INTEGER);
             CREATE TABLE browser_agent_tasks(account_id TEXT, spent INTEGER);
             INSERT INTO agent_telegram_costs VALUES('demo-owner',1700000),('demo-other',20);
             INSERT INTO browser_agent_tasks VALUES('demo-owner',1800000);""")
        self.before=self.ledger.read_bytes()
        self.admin=object()
        self.member=object()
        self.usage=CanonicalUsage(self.ledger)
        self.auth=CoreAdminAuthorization(lambda p:"demo-owner" if p is self.admin else "demo-other" if p is self.member else None,
            lambda subject,target,action:subject==target=="demo-owner")
        self.store=EntitlementStore(p/"entitlements.sqlite",{"free":3000000,"paid":5000000,"unlimited":None},
            "free",self.usage,initial_plan_for=lambda a:"unlimited" if a=="demo-owner" else "free")
        self.api=AdminAPI(self.store,self.auth,lambda a:a in ("demo-owner","demo-other"))
    def call(self,body,op,principal=None,account="demo-owner"):
        return self.api.dispatch("PATCH",f"/v1/admin/accounts/{account}/entitlements",
            self.admin if principal is None else principal,body,op)
    def test_existing_owner_default_and_usage(self):
        state=self.store.read("demo-owner")
        self.assertIsNone(state["allowance_micro_usd"])
        self.assertEqual(state["spent_micro_usd"],3500000)
        self.assertEqual(self.store.read("demo-other")["allowance_micro_usd"],3000000)
        self.assertEqual(self.ledger.read_bytes(),self.before)
    def test_atomic_policy_and_grant(self):
        body={"plan":"paid","allowance_micro_usd":7000000,"task_quota":25,"max_task_seconds":5400}
        code,receipt=self.call(body,"policy1")
        self.assertEqual(code,200)
        after=receipt["receipt"]["after"]
        self.assertEqual((after["remaining_micro_usd"],after["task_quota"],after["max_task_seconds"]),(3500000,25,5400))
        self.assertEqual((code,receipt),self.call(body,"policy1"))
        self.assertEqual(self.call({"task_quota":3},"policy1")[0],409)
        self.assertEqual(self.api.dispatch("POST","/v1/admin/accounts/demo-owner/credit-grants",
            self.admin,{"amount_micro_usd":100000},"grant1")[0],200)
        self.assertEqual(self.store.read("demo-owner")["remaining_micro_usd"],3600000)
        self.assertEqual(self.ledger.read_bytes(),self.before)
    def test_inheritance_and_no_product_ceiling(self):
        self.assertEqual(self.call({"allowance_micro_usd":100,"task_quota":1,"max_task_seconds":60},"p1")[0],200)
        self.assertEqual(self.call({"plan":"unlimited","task_quota":None,"max_task_seconds":None},"p2")[0],200)
        state=self.store.read("demo-owner")
        self.assertIsNone(state["allowance_micro_usd"])
        self.assertIsNone(state["task_quota"])
        self.assertIsNone(state["max_task_seconds"])
        self.assertEqual(state["spent_micro_usd"],3500000)
        self.assertEqual(self.call({"allowance_micro_usd":100},"p3")[0],200)
        self.assertEqual(self.call({"inherit_plan_allowance":True},"p4")[0],200)
        self.assertIsNone(self.store.read("demo-owner")["allowance_micro_usd"])
    def test_scope_and_validation(self):
        for account,principal in (("demo-owner",self.member),("demo-other",self.admin),("demo-owner",{"sub":"demo-owner","admin":True})):
            self.assertEqual(self.call({"task_quota":None},"bad",principal,account)[0],403)
        for body in ({"max_task_seconds":0},{"task_quota":True},{"allowance_micro_usd":-1},{"allowance_micro_usd":None,"inherit_plan_allowance":True},{"unexpected":1},{}):
            self.assertEqual(self.call(body,"invalid")[0],400)
        self.assertEqual(self.ledger.read_bytes(),self.before)
    def test_plan_permission_does_not_imply_policy_permission(self):
        auth=CoreAdminAuthorization(lambda p:"demo-owner",lambda s,a,k:k=="set_plan")
        api=AdminAPI(self.store,auth,lambda a:True)
        path="/v1/admin/accounts/demo-owner/entitlements"
        self.assertEqual(api.dispatch("PATCH",path,self.admin,{"plan":"paid"},"planonly")[0],200)
        self.assertEqual(api.dispatch("PATCH",path,self.admin,{"max_task_seconds":9999},"notallowed")[0],403)

if __name__=="__main__":
    unittest.main()
