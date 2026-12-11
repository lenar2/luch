import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from admin_api import APIError
from checkout_service import CheckoutService

class SandboxMerchant:
    """Pure local fake: no HTTP, credentials, money, or live merchant."""
    def __init__(self):
        self.lock=threading.Lock()
        self.charge_count=0
        self.status_count=0
        self.change_price=False
        self.mode="paid"
        self.results={}
    def quote(self,account,terms):
        return {**terms,"total_minor":terms["total_minor"]+int(self.change_price)}
    def charge(self,account,terms,key):
        with self.lock:
            self.charge_count+=1
            reply={"state":"paid","order_ref":"sandbox-order","payment_ref":"sandbox-payment"}
            if self.mode=="bank":reply={"state":"provider_action_required","action_ref":"sandbox-bank"}
            self.results[(account,key)]=reply
        if self.mode=="unknown":raise TimeoutError("sandbox lost response")
        return reply
    def status(self,account,key):
        with self.lock:
            self.status_count+=1
            return self.results.get((account,key),{"state":"unknown"})

class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.owner=object();self.other=object()
        self.terms={"merchant_ref":"sandbox-store","product_ref":"vase","variant_ref":"white",
            "quantity":1,"currency":"RUB","total_minor":150000,"cart_revision":"cart-1","delivery_ref":"sandbox-home"}
        self.authorizations={("owner","purchase-1"):self.terms}
        self.merchant=SandboxMerchant()
        self.path=Path(self.tmp.name)/"orders.sqlite"
        self.service=CheckoutService(self.path,self.subject,self.resolve,self.merchant)
    def subject(self,p):
        return "owner" if p is self.owner else "other" if p is self.other else None
    def resolve(self,account,aid):return self.authorizations.get((account,aid))
    def test_prepare_no_charge_and_authorized_payment(self):
        self.assertEqual(self.service.prepare(self.owner,"purchase-1")["state"],"prepared")
        self.assertEqual(self.merchant.charge_count,0)
        first=self.service.pay(self.owner,"purchase-1")
        self.assertEqual(first["state"],"paid")
        self.assertEqual(first,self.service.pay(self.owner,"purchase-1"))
        self.assertEqual(self.merchant.charge_count,1)
    def test_changed_price_no_charge(self):
        self.merchant.change_price=True
        self.assertEqual(self.service.pay(self.owner,"purchase-1")["state"],"terms_changed")
        self.assertEqual(self.merchant.charge_count,0)
    def test_missing_or_cross_account_authorization(self):
        for principal in (self.other,{"sub":"owner"},None):
            with self.assertRaises(APIError):
                self.service.pay(principal,"purchase-1")
        self.assertEqual(self.merchant.charge_count,0)
        with self.assertRaises(APIError):
            self.service.reconcile(self.other,"purchase-1")
    def test_unknown_no_retry_and_reconcile(self):
        self.merchant.mode="unknown"
        self.assertEqual(self.service.pay(self.owner,"purchase-1")["state"],"unknown")
        reopened=CheckoutService(self.path,self.subject,self.resolve,self.merchant)
        self.assertEqual(reopened.pay(self.owner,"purchase-1")["state"],"unknown")
        self.assertEqual(reopened.reconcile(self.owner,"purchase-1")["state"],"paid")
        self.assertEqual(self.merchant.charge_count,1)
        self.assertEqual(self.merchant.status_count,1)
    def test_provider_bank_authorization_preserved(self):
        self.merchant.mode="bank"
        first=self.service.pay(self.owner,"purchase-1")
        self.assertEqual(first["state"],"provider_action_required")
        self.assertEqual(first,self.service.pay(self.owner,"purchase-1"))
        self.assertEqual(self.service.reconcile(self.owner,"purchase-1")["state"],"provider_action_required")
        self.assertEqual(self.merchant.charge_count,1)
    def test_concurrent_submission(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            result=list(pool.map(lambda _:self.service.pay(self.owner,"purchase-1"),range(12)))
        self.assertTrue(all(x["state"] in ("submitted","paid") for x in result))
        self.assertEqual(self.service.reconcile(self.owner,"purchase-1")["state"],"paid")
        self.assertEqual(self.merchant.charge_count,1)
    def test_mutated_authorization_cannot_reuse_payment(self):
        self.service.pay(self.owner,"purchase-1")
        self.authorizations[("owner","purchase-1")]={**self.terms,"quantity":2}
        with self.assertRaises(APIError) as err:
            self.service.pay(self.owner,"purchase-1")
        self.assertEqual(err.exception.status,409)
        self.assertEqual(self.merchant.charge_count,1)

if __name__=="__main__":unittest.main()
