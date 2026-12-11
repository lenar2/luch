import copy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import threading
import unittest
from product_admin_orders import MerchantAdmin, AdminError
from admin_order_commands import execute,parse

class Sandbox:
    """Test-only merchant. No external connection, credentials or money."""
    def __init__(self):
        self.lock=threading.Lock();self.calls=0;self.reads=0;self.mode="normal";self.receipts={}
        self.data={}
        self.add("customer-a","paid-order","paid",10000,10000,0)
        self.add("customer-a","auth-order","authorized",2000,0,2000)
        self.add("customer-a","open-order","open",3000,0,0)
        self.add("customer-b","other-order","paid",6000,6000,0)
    def add(self,account,order,state,total,paid,authorized):
        self.data[(account,order)]={"merchant_id":"luch-test","account_id":account,"order_id":order,"revision":1,"currency":"RUB","total_minor":total,"paid_minor":paid,"refunded_minor":0,"authorized_minor":authorized,"state":state,"payment_id":None if state=="open" else "payment-"+order,"items":[{"product_id":"luch-plan","title":"LUCH test subscription","quantity":1}]}
    def get_order(self,account,order):
        self.reads+=1
        r=self.data.get((account,order));return copy.deepcopy(r)
    def list_orders(self,account,cursor):
        return {"orders":[copy.deepcopy(r) for (a,o),r in self.data.items() if a==account],"next_cursor":None}
    def execute(self,account,order,action,amount,revision,key):
        with self.lock:
            if key in self.receipts:return copy.deepcopy(self.receipts[key])
            self.calls+=1
            r=self.data[(account,order)]
            value=amount if action=="refund" else r["authorized_minor"] if action=="capture" else 0
            receipt={"merchant_id":"luch-test","account_id":account,"order_id":order,"action":action,"provider_key":key,"state":"confirmed","receipt_id":"receipt-"+str(self.calls),"amount_minor":value,"currency":r["currency"],"revision":revision+1}
            if revision!=r["revision"] or self.mode=="decline":
                receipt.update(state="declined",revision=r["revision"])
            elif self.mode=="bank":receipt.update(state="provider_action_required",revision=revision)
            elif self.mode!="false_success":
                if action=="refund":r["refunded_minor"]+=amount
                elif action=="capture":r.update(paid_minor=value,authorized_minor=0,state="paid")
                else:r.update(authorized_minor=0,state="cancelled")
                r["revision"]+=1
            self.receipts[key]=copy.deepcopy(receipt)
            if self.mode=="lost":raise TimeoutError()
            if self.mode=="wrong_scope":return {**receipt,"account_id":"customer-b"}
            return receipt
    def status(self,account,order,key):return copy.deepcopy(self.receipts.get(key))

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"admin.sqlite";self.provider=Sandbox();self.admin=object();self.viewer=object();self.customer=object()
        self.service=self.make()
    def make(self):
        def auth(p,a,k):
            if p is self.admin:return "verified-admin"
            if p is self.viewer and k in ("orders_read","access_read","operations_read"):return "verified-viewer"
            return None
        return MerchantAdmin(self.path,authorize=auth,account_exists=lambda a:a in ("customer-a","customer-b"),provider=self.provider,merchant_id="luch-test")
    def call(self,action,op="op-1",principal=None,account="customer-a",**kw):
        return self.service.dispatch(self.admin if principal is None else principal,{"action":action,"account_id":account,**kw},op)
    def test_orders_scoped(self):
        r=self.call("orders_read",principal=self.viewer);self.assertEqual(r[0],200)
        self.assertEqual(len(r[1]["result"]["orders"]),3)
        self.assertEqual(r[1]["result"]["orders"][0]["items"][0]["title"],"LUCH test subscription")
        self.assertEqual(self.call("orders_read",principal=self.customer)[0],403)
        self.assertEqual(self.call("orders_read",account="missing")[0],404)
        self.assertEqual(self.call("orders_read",account="customer-b")[1]["result"]["orders"][0]["order_id"],"other-order")
    def test_access_state_and_idempotency(self):
        a=self.call("access_write",suspended=True);self.assertEqual(a[0],200)
        self.assertEqual(a,self.call("access_write",suspended=True))
        self.assertEqual(self.call("access_write",suspended=False)[0],409)
        self.assertTrue(self.make().access_state("customer-a")["suspended"])
        self.assertFalse(self.service.access_state("customer-b")["suspended"])
        with self.assertRaises(AdminError) as err:self.service.require_active("customer-a")
        self.assertEqual(err.exception.code,"account_suspended")
        self.assertFalse(self.service.require_active("customer-b")["suspended"])
        self.assertEqual(self.call("access_write",op="undo",suspended=False)[0],200)
        self.assertFalse(self.service.access_state("customer-a")["suspended"])
        self.assertFalse(self.service.require_active("customer-a")["suspended"])
        self.assertEqual(self.provider.calls,0)
    def test_refund_partial_and_replay(self):
        a=self.call("refund",order_id="paid-order",amount_minor=2500)
        self.assertEqual(a[1]["result"]["state"],"confirmed")
        self.assertEqual(a,self.call("refund",order_id="paid-order",amount_minor=2500))
        self.assertEqual(self.provider.calls,1)
        self.assertEqual(self.provider.data[("customer-a","paid-order")]["refunded_minor"],2500)
        self.assertEqual(self.call("refund",op="over",order_id="paid-order",amount_minor=7501)[0],409)
        self.assertEqual(self.call("refund",op="rest",order_id="paid-order",amount_minor=7500)[1]["result"]["state"],"confirmed")
        self.assertEqual(self.call("refund",op="again",order_id="paid-order",amount_minor=1)[0],409)
    def test_capture_requires_existing_authorization(self):
        self.assertEqual(self.call("capture",order_id="open-order")[0],409)
        self.assertEqual(self.provider.calls,0)
        a=self.call("capture",order_id="auth-order");self.assertEqual(a[1]["result"]["state"],"confirmed")
        self.assertEqual(self.provider.data[("customer-a","auth-order")]["paid_minor"],2000)
        self.assertEqual(self.call("capture",op="repeat",order_id="auth-order")[0],409)
    def test_cancel_unpaid_not_paid(self):
        self.assertEqual(self.call("cancel",order_id="paid-order")[0],409)
        self.assertEqual(self.call("cancel",order_id="open-order")[1]["result"]["state"],"confirmed")
        self.assertEqual(self.call("cancel",op="void",order_id="auth-order")[1]["result"]["state"],"confirmed")
        self.assertEqual(self.provider.data[("customer-a","auth-order")]["authorized_minor"],0)
    def test_unknown_no_retry_and_reconcile(self):
        self.provider.mode="lost"
        args={"order_id":"paid-order","amount_minor":500}
        self.assertEqual(self.call("refund",**args)[1]["result"]["state"],"unknown")
        self.service=self.make()
        self.assertEqual(self.call("refund",**args)[1]["result"]["state"],"unknown")
        self.assertEqual(self.call("refund",op="different",**args)[0],409)
        self.assertEqual(self.call("operations_read",operation_id="op-1")[1]["result"]["state"],"confirmed")
        self.assertEqual(self.provider.calls,1)
    def test_bank_requirement_preserved(self):
        self.provider.mode="bank"
        r=self.call("capture",order_id="auth-order");self.assertEqual(r[1]["result"]["state"],"provider_action_required")
        self.assertEqual(self.call("capture",op="new",order_id="auth-order")[0],409)
        self.assertEqual(self.provider.calls,1)
    def test_false_success_not_confirmed(self):
        self.provider.mode="false_success"
        self.assertEqual(self.call("refund",order_id="paid-order",amount_minor=500)[1]["result"]["state"],"unknown")
        self.assertEqual(self.call("operations_read",operation_id="op-1")[1]["result"]["state"],"unknown")
        self.assertEqual(self.provider.calls,1)
    def test_wrong_receipt_scope(self):
        self.provider.mode="wrong_scope"
        self.assertEqual(self.call("refund",order_id="paid-order",amount_minor=500)[1]["result"]["state"],"unknown")
        self.assertEqual(self.call("operations_read",operation_id="op-1")[1]["result"]["state"],"confirmed")
    def test_concurrent_replay(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows=list(pool.map(lambda _:self.call("refund",order_id="paid-order",amount_minor=500),range(12)))
        self.assertTrue(all(x[0]==200 for x in rows));self.assertEqual(self.provider.calls,1)
        self.assertEqual(self.call("operations_read",operation_id="op-1")[1]["result"]["state"],"confirmed")
    def test_concurrent_full_refund_replays_receipt(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows=list(pool.map(lambda _:self.call("refund",order_id="paid-order",amount_minor=10000),range(12)))
        self.assertTrue(all(x[0]==200 for x in rows))
        self.assertEqual(self.provider.calls,1)
        self.assertEqual(self.call("operations_read",operation_id="op-1")[1]["result"]["state"],"confirmed")

    def test_concurrent_distinct_refunds_cannot_exceed_paid(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows=list(pool.map(lambda i:self.call("refund",op="distinct-"+str(i),order_id="paid-order",amount_minor=7000),range(12)))
        confirmed=[x for x in rows if x[0]==200 and x[1]["result"]["state"]=="confirmed"]
        self.assertEqual(len(confirmed),1)
        self.assertEqual(self.provider.data[("customer-a","paid-order")]["refunded_minor"],7000)

    def test_permission_and_scope_denial(self):
        for p in (self.viewer,self.customer,{"role":"admin"}):
            self.assertEqual(self.call("refund",principal=p,order_id="paid-order",amount_minor=500)[0],403)
            self.assertEqual(self.call("access_write",principal=p,suspended=True)[0],403)
        self.assertEqual(self.call("refund",order_id="other-order",amount_minor=500)[0],404)
        self.assertEqual(self.provider.calls,0)
    def test_bad_provider_order(self):
        self.provider.data[("customer-a","paid-order")]["merchant_id"]="other-merchant"
        self.assertEqual(self.call("refund",order_id="paid-order",amount_minor=500)[0],502)
        self.assertEqual(self.provider.calls,0)
    def test_declined(self):
        self.provider.mode="decline"
        self.assertEqual(self.call("refund",order_id="paid-order",amount_minor=500)[1]["result"]["state"],"declined")
        self.assertEqual(self.provider.data[("customer-a","paid-order")]["refunded_minor"],0)
    def test_parser_and_real_sandbox_dispatch(self):
        msg="Верни 500 копеек по заказу paid-order клиенту customer-a"
        self.assertIsNone(parse("Не "+msg));self.assertIsNone(parse('Покажи карту клиента customer-a'))
        self.assertEqual(execute(self.service,self.admin,msg,"msg-1")[0],400)
        r=execute(self.service,self.admin,msg,"msg-1",directly_authored=True)
        self.assertEqual(r[1]["result"]["state"],"confirmed")
        self.assertEqual(execute(self.service,self.admin,"Верни 10 центов по заказу paid-order клиенту customer-a","msg-2",directly_authored=True)[0],409)
        self.assertEqual(self.provider.calls,1)
        self.assertEqual(parse("Верни 25,50 рублей по заказу paid-order клиенту customer-a")["amount_minor"],2550)
        self.assertEqual(execute(self.service,self.admin,"Верни 10 USD по заказу paid-order клиенту customer-a","msg-2b",directly_authored=True)[0],409)
        self.assertTrue(execute(self.service,self.admin,"Заблокируй клиента customer-b","msg-3",directly_authored=True)[1]["result"]["after"]["suspended"])
        self.assertEqual(execute(self.service,self.viewer,"Отмени заказ open-order клиента customer-a","msg-4",directly_authored=True)[0],403)

if __name__=="__main__":unittest.main()
