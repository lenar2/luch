import copy
import unittest
from urllib.parse import urlsplit, parse_qs
from yookassa_admin_readback import OrderBinding, read_order, read_refund, EvidenceError

P='11111111-1111-4111-8111-111111111111'
R='22222222-2222-4222-8222-222222222222'
R2='33333333-3333-4333-8333-333333333333'
B=OrderBinding('1555325','fixture-account','fixture-order',P,199000,True)

class Tests(unittest.TestCase):
    def setUp(self):
        self.payment={'id':P,'test':True,'recipient':{'account_id':'1555325'},'metadata':{'order_id':'fixture-order','account_id':'fixture-account'},'amount':{'value':'1990.00','currency':'RUB'},'paid':True,'status':'succeeded','refunded_amount':{'value':'250.00','currency':'RUB'},'refundable':True,'receipt_registration':'pending','payment_method':{'card':{'last4':'0000'}}}
        self.refund={'id':R,'payment_id':P,'status':'succeeded','amount':{'value':'250.00','currency':'RUB'}}
        self.calls=[]
    def get(self,path):
        self.calls.append(path)
        if path=='/payments/'+P:return copy.deepcopy(self.payment)
        if path=='/refunds/'+R:return copy.deepcopy(self.refund)
        if urlsplit(path).path=='/refunds':
            self.assertEqual(parse_qs(urlsplit(path).query)['payment_id'],[P])
            return {'type':'list','items':[copy.deepcopy(self.refund)]}
        self.fail('unexpected GET '+path)
    def test_paid_and_refund(self):
        r=read_refund(self.get,B,R,25000)
        self.assertEqual(r['outcome'],'succeeded')
        self.assertEqual(r['fiscal_receipt_status'],'unverified')
        self.assertEqual(r['bank_settlement_status'],'unverified')
        self.assertTrue(r['test'])
        self.assertEqual(self.calls.count('/payments/'+P),2)
    def test_no_payment_secrets_or_metadata(self):
        r=read_order(self.get,B)
        self.assertEqual(r['fiscal_receipt_status'],'pending')
        self.assertNotIn('0000',str(r))
        self.assertNotIn('metadata',r)
        self.assertNotIn('payment_method',r)
    def test_pending_refund_not_success(self):
        self.refund['status']='pending';self.payment['refunded_amount']['value']='0.00'
        self.assertEqual(read_refund(self.get,B,R,25000)['outcome'],'pending')
    def test_canceled_refund_not_success(self):
        self.refund['status']='canceled';self.payment['refunded_amount']['value']='0.00'
        self.assertEqual(read_refund(self.get,B,R,25000)['outcome'],'canceled')
    def test_mode_shop_order_and_amount_mismatch(self):
        for k,v in [('test',False),('recipient',{'account_id':'other'}),('metadata',{'order_id':'other'}),('amount',{'value':'1.00','currency':'RUB'}),('id',R)]:
            original=self.payment[k];self.payment[k]=v
            with self.subTest(k=k),self.assertRaises(EvidenceError):read_order(self.get,B)
            self.payment[k]=original
    def test_cross_account_metadata_denied(self):
        self.payment['metadata']['account_id']='another'
        with self.assertRaises(EvidenceError):read_order(self.get,B)
    def test_wrong_refund_parent_denied(self):
        self.refund['payment_id']=R2
        with self.assertRaises(EvidenceError):read_order(self.get,B)
    def test_expected_amount_not_inferred(self):
        self.assertEqual(read_refund(self.get,B,R,1)['outcome'],'unverified')
    def test_missing_aggregate_not_zero(self):
        del self.payment['refunded_amount']
        self.assertEqual(read_refund(self.get,B,R,25000)['outcome'],'unverified')
    def test_total_mismatch(self):
        self.payment['refunded_amount']['value']='249.00'
        self.assertEqual(read_refund(self.get,B,R,25000)['outcome'],'unverified')
    def test_pagination(self):
        second={**self.refund,'id':R2,'amount':{'value':'10.00','currency':'RUB'}}
        self.payment['refunded_amount']['value']='260.00'
        def get(path):
            if path.startswith('/refunds?'):
                if 'cursor=' in path:return {'type':'list','items':[second]}
                return {'type':'list','items':[self.refund],'next_cursor':'next-page'}
            return self.get(path)
        self.assertEqual(read_order(get,B)['reconciliation'],'verified')
    def test_duplicate_refund(self):
        def get(path):
            if path.startswith('/refunds?'):return {'type':'list','items':[self.refund,self.refund]}
            return self.get(path)
        with self.assertRaises(EvidenceError):read_order(get,B)
    def test_cursor_cycle(self):
        def get(path):
            if path.startswith('/refunds?'):return {'type':'list','items':[],'next_cursor':'same'}
            return self.get(path)
        with self.assertRaises(EvidenceError):read_order(get,B)
    def test_changed_payment_during_read(self):
        def get(path):
            r=self.get(path)
            if path=='/payments/'+P and self.calls.count(path)>1:r['refunded_amount']['value']='260.00'
            return r
        self.assertEqual(read_order(get,B)['reconciliation'],'unverified')
    def test_authorized_not_captured(self):
        self.payment.update(status='waiting_for_capture',paid=True,refunded_amount={'value':'0.00','currency':'RUB'})
        def get(path):return {'type':'list','items':[]} if path.startswith('/refunds?') else self.get(path)
        r=read_order(get,B)
        self.assertEqual((r['authorized_minor'],r['paid_minor']),(199000,0))
    def test_live_and_sandbox_never_interchangeable(self):
        live=OrderBinding('1555325','fixture-account','fixture-order',P,199000,False)
        with self.assertRaises(EvidenceError):read_order(self.get,live)

if __name__=='__main__':unittest.main()
