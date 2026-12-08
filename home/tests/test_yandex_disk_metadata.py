"""Offline provider-contract fixtures; no real OAuth token or network call."""
import dataclasses
import io
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
from urllib.error import HTTPError
from home.app import yandex_disk_metadata as yd

def binding(**kwargs):
    base=dict(subject="home-subject",client="home-client",connection_id="disk-connection",
              generation=1,provider_account_id="verified-provider-account",
              selected_root="disk:/Работа",scopes=frozenset({yd.READ_SCOPE}),token="fixture-token")
    base.update(kwargs)
    return yd.Binding(**base)

def folder(items=(),total=3,offset=0):
    return {"path":"disk:/Работа","name":"Работа","type":"dir",
            "_embedded":{"path":"disk:/Работа","offset":offset,"total":total,"items":list(items)}}
def file(path="disk:/Работа/Отчёт.pdf",name="Отчёт.pdf"):
    return {"path":path,"name":name,"type":"file","size":1234,"modified":"2026-12-07T10:00:00Z",
            "mime_type":"application/pdf","public_url":"https://unused.example.test/",
            "file":"https://unused-download.example.test/","public_key":"unused"}

class DiskTests(unittest.TestCase):
    def invoke(self,operation,args,resolve,get):
        return yd.execute("home-subject","home-client",operation,args,resolve=resolve,get=get)
    def test_list_selected_root_exact_metadata_and_paging(self):
        b=binding();calls=[]
        def get(q,t):
            calls.append((q,t));return folder([file(),{"path":"disk:/Работа/Папка","name":"Папка","type":"dir"}])
        result=self.invoke(yd.LIST_FOLDER,{"limit":2},lambda *a:b,get)
        self.assertEqual(calls[0][0]["path"],"disk:/Работа")
        self.assertEqual(calls[0][0]["limit"],2)
        self.assertEqual(result["next_offset"],2)
        self.assertEqual(result["items"][0]["size_bytes"],1234)
        self.assertEqual(result["items"][1]["type"],"dir")
        self.assertNotIn("public_url",result["items"][0])
        self.assertNotIn("file",result["items"][0])
        self.assertNotIn("fixture-token",json.dumps(result))
    def test_exact_metadata(self):
        b=binding()
        result=self.invoke(yd.GET_RESOURCE,{"path":"disk:/Работа/Отчёт.pdf"},lambda *a:b,lambda *a:file())
        self.assertEqual(result["resource"]["name"],"Отчёт.pdf")
        self.assertEqual(result["resource"]["path"],"disk:/Работа/Отчёт.pdf")
    def test_unconfigured_never_calls_provider(self):
        def forbidden(*args):self.fail("provider called without connection")
        with self.assertRaisesRegex(yd.ProviderError,"not_configured"):
            self.invoke(yd.LIST_FOLDER,{},lambda *a:None,forbidden)
    def test_scope_and_current_account_reconciled(self):
        def forbidden(*args):self.fail("provider called outside the current authorized binding")
        for b in (binding(subject="other"),binding(scopes=frozenset()),binding(client="other")):
            with self.assertRaisesRegex(yd.ProviderError,"not_authorized"):
                self.invoke(yd.LIST_FOLDER,{},lambda *a:b,forbidden)
        for path in ("disk:/Работа2/report.pdf","disk:/Other/report.pdf"):
            with self.assertRaisesRegex(yd.ProviderError,"outside_connection"):
                self.invoke(yd.GET_RESOURCE,{"path":path},lambda *a:binding(),forbidden)
        for path in ("disk:/Работа/../Other","https://example.test/"):
            with self.assertRaisesRegex(yd.ProviderError,"invalid_path"):
                self.invoke(yd.GET_RESOURCE,{"path":path},lambda *a:binding(),forbidden)
    def test_changed_binding_no_result(self):
        b=binding();later=dataclasses.replace(b,generation=2)
        versions=iter((b,later))
        with self.assertRaisesRegex(yd.ProviderError,"authority_changed"):
            self.invoke(yd.LIST_FOLDER,{},lambda *a:next(versions),lambda *a:folder([]))
    def test_invalid_page_and_unknown_total(self):
        b=binding()
        with self.assertRaisesRegex(yd.ProviderError,"invalid_page"):
            self.invoke(yd.LIST_FOLDER,{},lambda *a:b,lambda *a:folder([file("disk:/Другой/Report")]))
        unknow=self.invoke(yd.LIST_FOLDER,{},lambda *a:b,lambda *a:folder([file()],None))
        self.assertIsNone(unknow["next_offset"])
        self.assertTrue(unknow["more_unknown"])
    def test_fixed_get_request_and_no_payload_leak(self):
        class FakeResponse(io.BytesIO):
            def __enter__(self):return self
            def __exit__(self,*a):self.close()
        observed=[]
        class Opener:
            def open(self,req,timeout=0):
                observed.append((req,timeout))
                return FakeResponse(json.dumps(file()).encode())
        with patch.object(yd,"_OPENER",Opener()):
            self.assertEqual(yd._get({"path":"disk:/Работа/Отчёт.pdf"},"fixture-token")["name"],"Отчёт.pdf")
        req,timeout=observed[0];u=urlsplit(req.full_url)
        self.assertEqual((req.method,u.scheme,u.netloc,u.path),("GET","https","cloud-api.yandex.net","/v1/disk/resources"))
        self.assertEqual(parse_qs(u.query),{"path":["disk:/Работа/Отчёт.pdf"]})
        self.assertEqual(req.get_header("Authorization"),"OAuth fixture-token")
        self.assertEqual(timeout,10)
    def test_provider_backoff_typed(self):
        class Opener:
            def open(self,req,timeout=0):
                raise HTTPError(req.full_url,429,"fixture",{},io.BytesIO(b"private"))
        with patch.object(yd,"_OPENER",Opener()):
            with self.assertRaisesRegex(yd.ProviderError,"provider_backoff"):
                yd._get({"path":"disk:/Работа"},"fixture-token")
    def test_schema_rejects_unknown_argument(self):
        self.assertFalse(yd.SCHEMAS[yd.LIST_FOLDER]["additionalProperties"])
        with self.assertRaisesRegex(yd.ProviderError,"invalid_arguments"):
            self.invoke(yd.LIST_FOLDER,{"url":"https://example.test"},lambda *a:binding(),lambda *a:self.fail("unexpected request"))

if __name__=="__main__":unittest.main(verbosity=2)
