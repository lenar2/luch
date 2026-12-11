import json, tempfile, threading, unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from admin_api import AdminAPI,EntitlementStore,APIError
from admin_api_http import handle_admin

class HTTPTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            spent={"demo":3500000}
            store=EntitlementStore(Path(d)/"fixture.sqlite",{"free":3000000,"paid":5000000},"free",spent.__getitem__)
            admin=object()
            api=AdminAPI(store,lambda p,a,k:"fixture-admin" if p is admin else None,spent.__contains__)
            def authenticate(handler,mutation):
                # Test-only identity fixture; never a production authentication method.
                if handler.headers.get("Authorization")!="Bearer fixture": return None
                if mutation and handler.headers.get("X-Test-CSRF")!="fixture":
                    raise APIError(403,"session_validation_failed")
                return admin
            class Handler(BaseHTTPRequestHandler):
                def log_message(self,*a): pass
                def json(self,status,payload):
                    body=json.dumps(payload).encode()
                    self.send_response(status)
                    self.send_header("Content-Type","application/json")
                    self.send_header("Content-Length",str(len(body)))
                    self.end_headers();self.wfile.write(body)
                def route(self):
                    if not handle_admin(self,api,authenticate):
                        self.json(404,{"ok":False})
                do_GET=do_POST=do_PATCH=route
            server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            base=f"http://127.0.0.1:{server.server_port}/v1/admin/accounts/demo/"
            def call(method,resource,data=None,auth=True,csrf=True):
                headers={"Content-Type":"application/json","Idempotency-Key":"fixture-operation"}
                if auth:headers["Authorization"]="Bearer fixture"
                if csrf:headers["X-Test-CSRF"]="fixture"
                req=Request(base+resource,None if data is None else json.dumps(data).encode(),headers,method=method)
                try:r=urlopen(req,timeout=4)
                except HTTPError as exc:r=exc
                with r:return r.code,json.load(r)
            try:
                self.assertEqual(call("GET","usage",auth=False)[0],401)
                self.assertEqual(call("POST","credit-grants",{"amount_micro_usd":900000},csrf=False)[0],403)
                a=call("POST","credit-grants",{"amount_micro_usd":900000})
                self.assertEqual(a[0],200)
                self.assertEqual(a,call("POST","credit-grants",{"amount_micro_usd":900000}))
                self.assertEqual(call("GET","entitlements")[1]["state"]["remaining_micro_usd"],400000)
                self.assertEqual(call("GET","usage")[1]["state"]["spent_micro_usd"],3500000)
            finally:server.shutdown();server.server_close();t.join()
if __name__=="__main__":unittest.main(verbosity=2)
