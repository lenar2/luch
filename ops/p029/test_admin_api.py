import tempfile,unittest,sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from admin_api import EntitlementStore,AdminAPI

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.spent={"demo-a":3400000,"demo-b":200000}
        self.store=EntitlementStore(Path(self.tmp.name)/"test.sqlite",
            {"free_beta":3000000,"paid":10000000,"unlimited":None},"free_beta",self.spent.__getitem__)
        self.api=AdminAPI(self.store,lambda principal,account,action:
            "verified-admin" if principal is self.admin else None,self.spent.__contains__)
    admin=object()
    def call(self,method,resource,body=None,op=None,principal=admin,account="demo-a"):
        return self.api.dispatch(method,f"/v1/admin/accounts/{account}/{resource}",principal,body,op)
    def test_read_exhausted(self):
        code,r=self.call("GET","entitlements")
        self.assertEqual(code,200)
        self.assertEqual(r["state"]["remaining_micro_usd"],0)
        self.assertEqual(r["state"]["spent_micro_usd"],3400000)
    def test_grant_and_replay(self):
        a=self.call("POST","credit-grants",{"amount_micro_usd":1000000},"op1")
        self.assertEqual(a[0],200)
        self.assertEqual(a[1]["receipt"]["after"]["remaining_micro_usd"],600000)
        self.assertEqual(a,self.call("POST","credit-grants",{"amount_micro_usd":1000000},"op1"))
        self.assertEqual(self.spent["demo-a"],3400000)
        self.assertEqual(self.call("POST","credit-grants",{"amount_micro_usd":2000000},"op1")[0],409)
    def test_plan_and_isolation(self):
        code,r=self.call("PATCH","entitlements",{"plan":"unlimited"},"op2")
        self.assertEqual(code,200)
        self.assertIsNone(r["receipt"]["after"]["allowance_micro_usd"])
        self.assertEqual(self.call("GET","entitlements",account="demo-b")[1]["state"]["plan"],"free_beta")
        self.assertEqual(self.call("GET","usage")[1]["state"]["spent_micro_usd"],3400000)
    def test_denial(self):
        self.assertEqual(self.call("GET","usage",principal=None)[0],401)
        self.assertEqual(self.call("POST","credit-grants",{"amount_micro_usd":100},"op3",principal="ordinary")[0],403)
        self.assertEqual(self.call("GET","usage",account="missing")[0],404)
        self.assertEqual(self.call("PATCH","entitlements",{"plan":"bogus"},"op4")[0],400)
        for value in (0,-1,True,0.5):
            self.assertEqual(self.call("POST","credit-grants",{"amount_micro_usd":value},"op5")[0],400)
        self.assertEqual(self.call("GET","credit-grants")[0],405)
        self.assertEqual(self.call("GET","entitlements")[1]["state"]["granted_micro_usd"],0)
    def test_concurrent_idempotency(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            result=list(pool.map(lambda _:self.call("POST","credit-grants",{"amount_micro_usd":500},"same"),range(12)))
        self.assertTrue(all(x==result[0] for x in result))
        self.assertEqual(self.call("GET","entitlements")[1]["state"]["granted_micro_usd"],500)
    def test_reopen_persistence(self):
        self.call("POST","credit-grants",{"amount_micro_usd":4000},"op6")
        again=EntitlementStore(self.store.path,self.store.plans,self.store.default_plan,self.spent.__getitem__)
        self.assertEqual(again.read("demo-a")["granted_micro_usd"],4000)
if __name__=="__main__":
    unittest.main(verbosity=2)
