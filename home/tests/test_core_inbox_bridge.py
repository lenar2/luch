"""Author tests for shared provider bridge, not actual external authorization."""
import unittest
from datetime import datetime,timezone
import hashlib
from dataclasses import replace
from home.app import core_inbox_bridge as b, unified_inbox as u, instagram_professional as ig, avito_inbox as av
from home.app import instagram_direct_reply as d
NOW=datetime(2026,12,5,9,tzinfo=timezone.utc)
P={"subject":"account1","client":"owner","session":"owner-session","resource":"https://api.lenarsalimov.ru/luch/core/mcp"}
Q={"subject":"account1","client":"public","session":"public-session","resource":"https://api.lenarsalimov.ru/luch/mcp"}
R={"subject":"other","client":"public","session":"other-session","resource":"https://api.lenarsalimov.ru/luch/mcp"}

class Authority:
    def __init__(self):
        self.revoked=set()
        self.journal={}
        self.connections={}
        for p,num in ((P,"123"),(Q,"123"),(R,"999")):
            key=(p["subject"],p["client"],p["session"],p["resource"])
            self.connections[key,"instagram"]=ig.Binding(p["subject"],p["client"],"ig"+num,1,num,
                frozenset([ig.BASIC,ig.MESSAGES]),"fake"+num)
            self.connections[key,"avito"]=av.Binding(p["subject"],p["client"],"av"+num,1,num,
                frozenset([av.READ_SCOPE]),"fakeav"+num)
        self.calls=[]
    def k(self,p):return tuple(p[x] for x in ("subject","client","session","resource"))
    def authorize(self,p,op):return (self.k(p),"instagram") in self.connections and (self.k(p),op) not in self.revoked
    def resolve(self,p,op):
        self.calls.append((self.k(p),op))
        provider=b.PROVIDER_OPERATION[op]
        return self.connections.get((self.k(p),provider))
    def instagram_version(self,p):return "v27.0"
    def dispatch_once(self,p,key,intent,invoke):
        # Fixture of the actual shared authority boundary, never shipped as production.
        k=(p["subject"],key)
        if k in self.journal:
            old,r=self.journal[k]
            if old!=intent:raise d.UnknownDirectResult("operation_conflict")
            if r is None:raise d.UnknownDirectResult("operation_uncertain")
            return r
        self.journal[k]=(intent,None)
        r=invoke();self.journal[k]=(intent,r);return r

class Test(unittest.TestCase):
    def setUp(self):
        self.a=Authority();self.posts=[];self.gets=[]
    def req(self,p,op,args,key=None):return {"principal":p,"operation":op,"args":args,"operation_id":key}
    def ig_get(self,v,path,q,token):
        self.gets.append(path)
        n=token[4:]
        if path=="me":return {"user_id":n,"username":"own"}
        if path==n+"/conversations":return {"data":[{"id":"chat"+n}]}
        if path=="chat"+n+"/messages":return {"data":[{"id":"m"+n,"from":{"id":"sender"+n},"to":{"data":[{"id":n}]},"message":"Hello","created_time":"2026-12-05T08:30:00Z"}]}
        raise AssertionError(path)
    def av_get(self,path,q,token):
        n=token[6:]
        if path=="/messenger/v2/accounts/"+n+"/chats":
            return {"chats":[{"id":"av"+n,"users":[],"updated":1796460000}]}
        raise AssertionError(path)
    def post(self,v,owner,recipient,msg,token):
        self.posts.append((owner,recipient,msg))
        return {"recipient_id":recipient,"message_id":"reply"+owner}
    def call(self,p,op,args,key=None,**kw):
        opts={"ig_get":self.ig_get,"avito_get":self.av_get,"ig_post":self.post,"clock":lambda:NOW}
        opts.update(kw)
        return b.dispatch(self.req(p,op,args,key),self.a,**opts)
    def thread(self,p=P):
        return self.call(p,u.LIST,{"providers":["instagram"]})["result"]["providers"]["instagram"]["threads"][0]["thread"]
    def replyargs(self,p=P):
        t=self.thread(p)
        return {"thread":t,"inbound_message_id":"m"+("999" if p==R else "123"),"message":"Thanks"}
    def test_owner_read(self):
        r=self.call(P,u.HISTORY,{"thread":self.thread()})
        self.assertTrue(r["ok"]);self.assertEqual(r["result"]["messages"][0]["text"],"Hello")
    def test_public_read(self):
        r=self.call(Q,u.HISTORY,{"thread":self.thread(Q)})
        self.assertTrue(r["ok"]);self.assertEqual(r["result"]["messages"][0]["id"],"m123")
    def test_quote_roundtrip_is_reauthorized_via_each_core_resource(self):
        for principal, other in ((P, Q), (Q, P)):
            with self.subTest(resource=principal["resource"]):
                args = {"thread": self.thread(principal), "source": {"message_id": "m123"}}
                opened = self.call(principal, u.HISTORY, args)
                call = opened["result"]["source_call"]
                self.assertEqual(self.call(principal, call["name"], call["arguments"]), opened)
                self.assertEqual(self.call(other, call["name"], call["arguments"])["error"], "inbox_stale_thread")
                grant = (self.a.k(principal), u.HISTORY)
                self.a.revoked.add(grant)
                self.assertEqual(self.call(principal, call["name"], call["arguments"])["error"], "provider_not_authorized")
                self.a.revoked.remove(grant)
        self.assertEqual(self.posts, [])
    def test_suggestion_reopens_current_request_with_same_resource_and_grant(self):
        for principal, kind, phrase in ((P, "check_access", "Оплатил, но нет доступа к курсу"),
                                        (R, "check_order", "Where’s my order?")):
            with self.subTest(resource=principal["resource"]):
                def messages(*args):
                    page = self.ig_get(*args)
                    if args[1].endswith("/messages"):
                        page["data"][0]["message"] = phrase
                    return page

                args = {"thread": self.thread(principal)}
                result = self.call(principal, u.HISTORY, args, ig_get=messages)["result"]
                suggestion = result["suggested_action"]
                self.assertEqual(suggestion["action"], kind)
                call = suggestion["source_call"]
                reopened = self.call(principal, call["name"], call["arguments"], ig_get=messages)["result"]
                self.assertEqual(reopened["messages"][0]["text"], phrase)
                self.assertEqual(reopened["source_state"], "current")
                self.assertNotIn("suggested_action", reopened)
                self.assertEqual(self.call(Q, call["name"], call["arguments"])["error"], "inbox_stale_thread")
                self.a.revoked.add((self.a.k(principal), u.HISTORY))
                self.assertEqual(self.call(principal, call["name"], call["arguments"])["error"], "provider_not_authorized")
        self.assertEqual(self.posts, [])
        self.assertEqual(self.a.journal, {})

    def test_other_subject_ref_denied(self):
        r=self.call(R,u.HISTORY,{"thread":self.thread(P)})
        self.assertEqual(r["error"],"inbox_stale_thread")
    def test_other_client_ref_denied(self):
        r=self.call(Q,u.HISTORY,{"thread":self.thread(P)})
        self.assertEqual(r["error"],"inbox_stale_thread")
    def test_no_authority(self):
        self.assertEqual(b.dispatch(self.req(P,u.LIST,{"providers":["instagram"]}),None)["error"],"provider_authority_unconfigured")
    def test_wrong_session(self):
        r=self.call({**P,"session":"not-verified"},u.LIST,{"providers":["instagram"]})
        self.assertEqual(r["error"],"provider_not_authorized")
    def test_principal_from_args_not_accepted(self):
        r=self.call(P,u.LIST,{"providers":["instagram"],"subject":"other"})
        self.assertEqual(r["error"],"inbox_invalid_arguments")
    def test_broker_scope(self):
        req=self.req(P,u.LIST,{"providers":["instagram"]})
        self.assertEqual(b.broker_call("a"*64,req,self.a)["error"],"provider_scope_mismatch")
    def test_provider_partial(self):
        self.a.connections[self.a.k(P),"instagram"]=None
        # The account workflow grant still exists; one external provider does not.
        r=self.call(P,u.LIST,{"providers":["instagram","avito"]})
        self.assertTrue(r["ok"]);self.assertEqual(r["result"]["providers"]["instagram"]["status"],"unavailable")
        self.assertEqual(r["result"]["providers"]["avito"]["status"],"ok")
    def test_version_failure_preserves_avito(self):
        def bad(p):raise RuntimeError("no Instagram config")
        self.a.instagram_version=bad
        r=self.call(P,u.LIST,{"providers":["instagram","avito"]})
        self.assertEqual(r["result"]["providers"]["avito"]["status"],"ok")
    def test_send_requires_existing_key(self):
        r=self.call(P,u.REPLY,self.replyargs())
        self.assertEqual(r["error"],"provider_operation_id_required")
        self.assertEqual(self.posts,[])
    def test_send_requires_shared_boundary(self):
        self.a.dispatch_once=None
        r=self.call(P,u.REPLY,self.replyargs(),"op")
        self.assertEqual(r["error"],"provider_shared_receipt_unconfigured")
        self.assertEqual(self.posts,[])
    def test_shared_duplicate(self):
        a=self.replyargs()
        r=self.call(P,u.REPLY,a,"op")
        self.assertTrue(r["ok"])
        self.assertEqual(self.call(P,u.REPLY,a,"op"),r)
        self.assertEqual(len(self.posts),1)
    def test_same_operation_changed_client_not_replayed(self):
        self.assertTrue(self.call(P,u.REPLY,self.replyargs(P),"op")["ok"])
        self.assertEqual(self.call(Q,u.REPLY,self.replyargs(Q),"op")["error"],"operation_conflict")
        self.assertEqual(len(self.posts),1)
    def test_send_public_context(self):
        r=self.call(Q,u.REPLY,self.replyargs(Q),"public-op")
        self.assertTrue(r["ok"]);self.assertEqual(self.posts,[("123","sender123","Thanks")])
    def test_unknown_not_replayed(self):
        a=self.replyargs()
        def lost(*x):self.posts.append(("attempt",));raise TimeoutError()
        self.assertFalse(self.call(P,u.REPLY,a,"op",ig_post=lost)["ok"])
        self.assertFalse(self.call(P,u.REPLY,a,"op",ig_post=lost)["ok"])
        self.assertEqual(self.posts,[("attempt",)])
    def test_authority_exception_redacted(self):
        def bad(p,op):raise RuntimeError("fake-secret")
        self.a.authorize=bad
        self.assertEqual(self.call(P,u.LIST,{"providers":["instagram"]}),{"ok":False,"error":"provider_operation_unavailable"})
    def test_revoke_after_read(self):
        t=self.thread()
        def get(v,path,q,token):
            r=self.ig_get(v,path,q,token)
            if path.endswith("/messages"):self.a.revoked.add((self.a.k(P),u.HISTORY))
            return r
        self.assertFalse(self.call(P,u.HISTORY,{"thread":t},ig_get=get)["ok"])
    def test_no_provider_secret_result(self):
        self.assertNotIn("fake",str(self.call(P,u.LIST,{"providers":["instagram","avito"]})))

if __name__=="__main__":unittest.main()
