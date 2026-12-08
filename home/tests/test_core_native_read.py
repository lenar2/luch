import unittest
from unittest.mock import patch
from home.app import core_inbox_bridge as b, core_native_read as n
from home.app import google_drive_metadata as d, google_sheets_read as s, google_docs_read as docs
from home.app import kommo_read as k
from time import time
import hashlib

P={"subject":"a","client":"public","session":"current","resource":"https://api.lenarsalimov.ru/luch/mcp"}
Q={"subject":"a","client":"other","session":"different","resource":"https://api.lenarsalimov.ru/luch/mcp"}
def req(op,args=None,p=P):
    return {"principal":p,"operation":op,"args":args or {},"operation_id":None}
class Authority:
    def __init__(self):
        self.grants={}
        self.calls=[]
    def authorize(self,p,op):return (tuple(p.values()),op) in self.grants
    def resolve(self,p,op):
        self.calls.append((p.copy(),op))
        return self.grants.get((tuple(p.values()),op))
    def grant(self,p,op,binding):self.grants[tuple(p.values()),op]=binding
class Native(unittest.TestCase):
    def setUp(self):
        self.a=Authority()
        self.drive=d.Binding("a","public","drive",1,"permission",frozenset({d.METADATA_SCOPE,s.SHEETS_SCOPE}),"fixture")
        self.a.grant(P,s.GET_METADATA,self.drive)
    def test_exact_native_operations(self):
        self.assertEqual(len(n.OPERATIONS),23)
        for op,mod in n.MODULES.items():
            self.assertTrue(callable(mod.execute),op)
            self.assertEqual(b._validate(req(op))[1],op)
    def test_catalog_grants_only(self):
        self.a.grant(P,docs.READ_DOCUMENT,self.drive)
        self.assertEqual(b.dispatch(req("__catalog"),self.a)["result"]["granted_tools"],[s.GET_METADATA])
        self.assertEqual(b.dispatch(req("__catalog",p=Q),self.a)["result"]["granted_tools"],[])
        self.assertEqual(b.dispatch(req("__catalog"),None)["result"]["granted_tools"],[])
    def test_other_subject_binding(self):
        from dataclasses import replace
        self.a.grant(P,s.GET_METADATA,replace(self.drive,subject="other"))
        self.assertEqual(n.granted_names(P,self.a),[])
    def test_native_dispatch_and_scope(self):
        def run(subject,client,op,args,*,resolve):
            self.assertEqual((subject,client,op),("a","public",s.GET_METADATA))
            self.assertEqual(resolve(subject,client,op),self.drive)
            self.assertIsNone(resolve(subject,"other",op))
            self.assertIsNone(resolve(subject,client,docs.READ_DOCUMENT))
            return {"fixture":True}
        with patch.object(s,"execute",side_effect=run):
            self.assertEqual(b.dispatch(req(s.GET_METADATA),self.a),{"ok":True,"result":{"fixture":True}})
            self.assertFalse(b.dispatch(req(s.GET_METADATA,p=Q),self.a)["ok"])
            self.assertFalse(b.broker_call("wrong",req(s.GET_METADATA),self.a)["ok"])
            scope=hashlib.sha256(b"luch-browser-exchange-v1:a").hexdigest()
            self.assertTrue(b.broker_call(scope,req(s.GET_METADATA),self.a)["ok"])
    def test_revoke_midcall(self):
        def run(*a,**kw):
            self.a.grants.clear()
            return {"must_not_escape":True}
        with patch.object(s,"execute",side_effect=run):
            self.assertFalse(b.dispatch(req(s.GET_METADATA),self.a)["ok"])
    def test_bad_args_never_calls_provider(self):
        with patch.object(s,"_get",side_effect=AssertionError("network")):
            r=b.dispatch(req(s.GET_METADATA,{"subject":"other"}),self.a)
            self.assertFalse(r["ok"])
    def test_no_authority_no_grant(self):
        self.assertFalse(b.dispatch(req(s.GET_METADATA),None)["ok"])
        self.assertFalse(b.dispatch(req(docs.READ_DOCUMENT),self.a)["ok"])
    def test_no_operation_id_for_read(self):
        q=req(s.GET_METADATA);q["operation_id"]="no"
        self.assertFalse(b.dispatch(q,self.a)["ok"])

    def test_all_native_grant_dispatch_routes(self):
        from home.app import gmail_inbox as g, google_calendar_read as c, outlook_inbox as o
        fixtures={
            g:g.Binding("a","public","gmail",1,"a@example.test",g.BODY_READ_SCOPES,"fixture"),
            c:c.Binding("a","public","calendar",1,"a@example.test","a@example.test",c.CALENDAR_SCOPES|c.EVENT_SCOPES,"fixture"),
            d:self.drive,
            s:self.drive,
            docs:d.Binding("a","public","drive",1,"permission",frozenset({d.METADATA_SCOPE,docs.DOCS_SCOPE}),"fixture"),
            o:o.Binding("a","public","outlook",1,"inbox",o.MAIL_SCOPES,True,int(time())+3600,"fixture"),
            k:k.Binding("a","public","kommo",1,"tenant.kommo.com",123,True,int(time())+3600,"fixture"),
        }
        for op,mod in n.MODULES.items():
            self.a.grant(P,op,fixtures[mod])
        self.assertEqual(set(n.granted_names(P,self.a)),n.OPERATIONS)
        for op,mod in n.MODULES.items():
            with self.subTest(operation=op):
                def run(subject,client,operation,args,*,resolve):
                    self.assertEqual(resolve(subject,client,operation),fixtures[mod])
                    self.assertIsNone(resolve("other",client,operation))
                    self.assertIsNone(resolve(subject,client,"wrong"))
                    return {"op":op}
                with patch.object(mod,"execute",side_effect=run):
                    self.assertEqual(b.dispatch(req(op),self.a),{"ok":True,"result":{"op":op}})
        self.a.grant(P,k.READ_LEAD,k.Binding("a","public","kommo",1,"tenant.kommo.com",123,True,0,"fixture"))
        self.assertNotIn(k.READ_LEAD,n.granted_names(P,self.a))

    def test_exact_resource_boundary(self):
        owner = {**P, "resource": "https://api.lenarsalimov.ru/luch/core/mcp"}
        missing = {k:v for k,v in P.items() if k != "resource"}
        foreign = {**P, "resource": "https://example.test/mcp"}
        self.assertEqual(b.dispatch(req("__catalog",p=owner),self.a)["result"]["granted_tools"],[])
        self.a.grant(owner,s.GET_METADATA,self.drive)
        self.assertEqual(b.dispatch(req("__catalog",p=owner),self.a)["result"]["granted_tools"],[s.GET_METADATA])
        for bad in (missing, foreign, {**P,"extra":"x"}):
            self.assertEqual(b.dispatch(req("__catalog",p=bad),self.a)["error"],"provider_invalid_principal")
