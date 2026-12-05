import unittest
from dataclasses import replace
from home.tests.test_core_native_read import Authority, P, Q, req
from home.app import core_inbox_bridge as b, google_drive_metadata as d, google_sheets_read as s, google_docs_read as docs
from home.app import unified_inbox as inbox

class Batch(Authority):
    def __init__(self, rows):
        super().__init__()
        self.rows=rows
        self.batches=[]
        self.checks=[]
    def granted_tools(self,p):
        self.batches.append(p.copy())
        if isinstance(self.rows,Exception): raise self.rows
        return self.rows(p) if callable(self.rows) else self.rows
    def authorize(self,p,op):
        self.checks.append(op)
        return super().authorize(p,op)

class TestBatchCatalog(unittest.TestCase):
    def catalog(self,a,p=P):
        return b.dispatch(req("__catalog",p=p),a)["result"]["granted_tools"]
    def binding(self):
        return d.Binding("a","public","drive",1,"permission",frozenset({d.METADATA_SCOPE,s.SHEETS_SCOPE}),"fixture")
    def test_existing_r5_one_batch_no_secret_resolution(self):
        a=Batch([inbox.LIST])
        self.assertEqual(self.catalog(a),[inbox.LIST])
        self.assertEqual(a.batches,[P])
        self.assertEqual(a.checks,[])
        self.assertEqual(a.calls,[])
    def test_empty_batch_never_falls_back_to_native_checks(self):
        a=Batch([])
        a.grant(P,s.GET_METADATA,self.binding())
        self.assertEqual(self.catalog(a),[])
        self.assertEqual((len(a.batches),a.checks,a.calls),(1,[],[]))
    def test_unavailable_batch_no_retry(self):
        a=Batch(RuntimeError("provider_authority_unconfigured"))
        self.assertEqual(self.catalog(a),[])
        self.assertEqual((len(a.batches),a.checks,a.calls),(1,[],[]))
    def test_malformed_batch(self):
        for rows in (None,{"granted_tools":[]},[inbox.LIST,3]):
            a=Batch(rows)
            self.assertEqual(self.catalog(a),[])
            self.assertEqual(a.checks,[])
    def test_native_candidate_requires_actual_binding_and_scope(self):
        a=Batch([s.GET_METADATA,docs.READ_DOCUMENT,"unknown",s.GET_METADATA])
        a.grant(P,s.GET_METADATA,self.binding())
        a.grant(P,docs.READ_DOCUMENT,self.binding())
        self.assertEqual(self.catalog(a),[s.GET_METADATA])
        self.assertEqual(set(a.checks),{s.GET_METADATA,docs.READ_DOCUMENT})
        self.assertEqual(len(a.batches),1)
    def test_foreign_binding_not_advertised(self):
        a=Batch([s.GET_METADATA])
        a.grant(P,s.GET_METADATA,replace(self.binding(),subject="other"))
        self.assertEqual(self.catalog(a),[])
    def test_resource_and_client_not_inferred(self):
        owner={**P,"resource":"https://api.lenarsalimov.ru/luch/core/mcp"}
        a=Batch(lambda p:[inbox.LIST] if p==P else [])
        self.assertEqual(self.catalog(a),[inbox.LIST])
        self.assertEqual(self.catalog(a,Q),[])
        self.assertEqual(self.catalog(a,owner),[])
        self.assertEqual(a.batches,[P,Q,owner])
    def test_legacy_fixture_still_checks_typed_binding(self):
        a=Authority()
        a.grant(P,s.GET_METADATA,self.binding())
        self.assertEqual(self.catalog(a),[s.GET_METADATA])
