"""Isolated provider and authenticated-dispatch context tests, no live send."""
import unittest
from dataclasses import replace
from datetime import datetime,timezone
from home.app import unified_inbox as u, instagram_professional as ig, avito_inbox as av, instagram_direct_reply as d

NOW=datetime(2026,12,5,8,50,tzinfo=timezone.utc)
STAMP="2026-12-05T08:30:00+00:00"

class Test(unittest.TestCase):
    def setUp(self):
        self.b={}
        self.calls=[]
        self.posts=[]
        self.receipts={}
        self.revoked=set()
        for sub,client,n in (("founder","owner-port",1),("customer","public-port",2),("founder","public-port",1)):
            self.b[sub,client,"instagram"]=ig.Binding(sub,client,"ig-"+str(n),1,str(n),
                frozenset((ig.BASIC,ig.MESSAGES)),"fake-ig-"+str(n))
            self.b[sub,client,"avito"]=av.Binding(sub,client,"av-"+str(n),1,str(n),
                frozenset((av.READ_SCOPE,)),"fake-av-"+str(n))

    def resolve(self,s,c,op):
        provider="instagram" if op.startswith("instagram_") else "avito"
        if (s,c,provider) in self.revoked:return None
        return self.b.get((s,c,provider))

    def ig_get(self,version,path,q,token):
        self.assertEqual(version,"v27.0")
        self.calls.append(("ig",path,q.copy()))
        n=token.rsplit("-",1)[1]
        if path=="me":return {"id":n,"user_id":n,"username":"own"+n}
        if path==n+"/conversations":
            return {"data":[{"id":"thread"+n,
                "participants":{"data":[{"id":n,"username":"own"+n},{"id":"9"+n,"username":"guest"+n}]},
                "updated_time":STAMP}], "paging":{"next":"https://unused.invalid/?access_token=secret","cursors":{"after":"next"+n}}}
        if path=="thread"+n+"/messages":
            return {"data":[{"id":"in"+n,"from":{"id":"9"+n},"to":{"data":[{"id":n}]},"message":"hello","created_time":STAMP},
                {"id":"out"+n,"from":{"id":n},"to":{"data":[{"id":"9"+n}]},"message":"answer","created_time":STAMP},
                {"id":"media"+n,"from":{"id":"9"+n},"to":{"data":[{"id":n}]},"created_time":STAMP}]}
        raise AssertionError(path)

    def av_get(self,path,q,token):
        self.calls.append(("av",path,q.copy()))
        n=token.rsplit("-",1)[1]
        base="/messenger/v2/accounts/"+n+"/chats"
        row={"id":"chat"+n,"context":{"value":{"title":"Listing "+n}},"users":[{"name":"Guest"}],"updated":1796460000}
        if path==base:return {"chats":[row]}
        if path==base+"/chat"+n:return row
        if path=="/messenger/v3/accounts/"+n+"/chats/chat"+n+"/messages/":
            return [{"id":"av-in"+n,"type":"text","content":{"text":"hello"},"created":1796460000,"direction":"in"}]
        raise AssertionError(path)

    def post(self,version,account,recipient,body,token):
        self.posts.append((account,recipient,body))
        return {"recipient_id":recipient,"message_id":"verified"+account}

    def dispatch(self,operation_id,intent,invoke):
        # Fixture only. Production must pass the existing durable dispatcher.
        if operation_id in self.receipts:
            old,state=self.receipts[operation_id]
            if old!=intent:raise d.UnknownDirectResult("operation_conflict")
            if state is None:raise d.UnknownDirectResult("outcome_unknown")
            return state
        self.receipts[operation_id]=(intent,None)
        receipt=invoke()
        self.receipts[operation_id]=(intent,receipt)
        return receipt

    def execute(self,op,args,s="founder",c="owner-port",**kw):
        opts=dict(resolve=self.resolve,version="v27.0",ig_get=self.ig_get,
                  avito_get=self.av_get,ig_post=self.post,clock=lambda:NOW,
                  dispatch_once=self.dispatch,operation_id="existing-op-1")
        opts.update(kw)
        return u.execute(s,c,op,args,**opts)

    def listed(self,p="instagram",s="founder",c="owner-port",**args):
        return self.execute(u.LIST,{"providers":[p],**args},s,c)["providers"][p]

    def thread(self,p="instagram",s="founder",c="owner-port"):
        return self.listed(p,s,c)["threads"][0]["thread"]

    def replyargs(self):
        return {"thread":self.thread(),"inbound_message_id":"in1","message":"Thanks"}

    def test_list_both(self):
        r=self.execute(u.LIST,{"providers":["instagram","avito"]})
        self.assertTrue(r["complete"])
        self.assertEqual(r["providers"]["instagram"]["threads"][0]["participants"],[{"id":"91","name":"guest1"}])
        self.assertEqual(r["providers"]["avito"]["threads"][0]["title"],"Listing 1")
        self.assertNotIn("access_token",str(r))
        self.assertNotIn("fake-ig",str(r))
        self.assertNotIn("fake-av",str(r))

    def test_public_context_same_contract(self):
        t=self.thread("instagram","customer","public-port")
        r=self.execute(u.HISTORY,{"thread":t},"customer","public-port")
        self.assertEqual(t["id"],"thread2")
        self.assertEqual(r["messages"][0]["sender_id"],"92")

    def test_owner_history(self):
        r=self.execute(u.HISTORY,{"thread":self.thread()})
        self.assertEqual([x["direction"] for x in r["messages"]],["incoming","outgoing","incoming"])
        self.assertIsNone(r["messages"][2]["text"])
        self.assertEqual(r["messages"][0]["created_at"],int(datetime.fromisoformat(STAMP).timestamp()))

    def test_avito_history(self):
        r=self.execute(u.HISTORY,{"thread":self.thread("avito")})
        self.assertEqual(r["messages"][0]["direction"],"incoming")
        self.assertEqual(r["messages"][0]["text"],"hello")
        self.assertIsNone(r["messages"][0]["sender_id"])

    def test_quote_reopens_exact_provider_message_on_its_original_page(self):
        for provider, mid, position in (("instagram", "in1", "child-page"), ("avito", "av-in1", 12)):
            with self.subTest(provider=provider):
                thread = self.thread(provider)
                args = {"thread": thread, "limit": 3, "cursor": {"connection": thread["connection"], "position": position},
                        "source": {"message_id": mid}}
                result = self.execute(u.HISTORY, args)
                self.assertEqual([row["id"] for row in result["messages"]], [mid])
                self.assertEqual(result["messages"][0]["text"], "hello")
                call = result["source_call"]
                self.assertEqual(call["name"], u.HISTORY)
                self.assertEqual(call["arguments"]["cursor"], args["cursor"])
                self.assertEqual(call["arguments"]["limit"], 3)
                self.assertEqual(self.execute(call["name"], call["arguments"]), result)
                key = "after" if provider == "instagram" else "offset"
                self.assertEqual(self.calls[-1][2][key], position)
                self.assertEqual(self.posts, [])

    def test_reopening_edited_quote_returns_current_original_and_marks_change(self):
        args = {"thread": self.thread(), "source": {"message_id": "in1"}}
        initial = self.execute(u.HISTORY, args)
        def edited(*params):
            page = self.ig_get(*params)
            if params[1].endswith("/messages"):
                page["data"][0]["message"] = "Исправлено\nвручную"
            return page
        call = initial["source_call"]
        revised = self.execute(call["name"], call["arguments"], ig_get=edited)
        self.assertEqual(revised["source_state"], "changed")
        self.assertEqual(revised["messages"][0]["text"], "Исправлено\nвручную")
        self.assertNotEqual(revised["source_call"], call)
        self.assertEqual(self.execute(u.HISTORY, revised["source_call"]["arguments"], ig_get=edited)["source_state"], "current")

    def test_missing_message_cannot_quote_another_row_and_media_has_no_invented_text(self):
        thread = self.thread()
        with self.assertRaisesRegex(u.InboxError, "inbox_source_not_on_page"):
            self.execute(u.HISTORY, {"thread": thread, "source": {"message_id": "removed"}})
        result = self.execute(u.HISTORY, {"thread": thread, "source": {"message_id": "media1"}})
        self.assertIsNone(result["messages"][0]["text"])

    def test_bad_source_fails_before_provider_read(self):
        thread = self.thread()
        self.calls.clear()
        for source in (None, {}, {"message_id": " "}, {"message_id": "in1", "revision": "broken"},
                       {"message_id": "in1", "text": "unverified quote"}):
            with self.subTest(source=source), self.assertRaisesRegex(u.InboxError, "inbox_invalid_source"):
                self.execute(u.HISTORY, {"thread": thread, "source": source})
        self.assertEqual(self.calls, [])

    def test_avito_suggestion_uses_verified_latest_inbound_message(self):
        thread = self.thread("avito")
        for phrase, expected in (("Оплата не прошла", "check_payment"),
                                 ("Can we book a call?", "propose_meeting"),
                                 ("Спасибо, заказ получил", None),
                                 ("Оплата не прошла, но вопрос уже решён.", None),
                                 ("Где мой заказ и когда можно созвониться?", None)):
            with self.subTest(phrase=phrase):
                def messages(*args):
                    base = self.av_get(*args)
                    if not isinstance(base, list):
                        return base
                    newest = {**base[0], "id": "active", "created": base[0]["created"] + 5,
                              "content": {"text": phrase}}
                    return [base[0], newest]  # deliberately oldest first
                result = self.execute(u.HISTORY, {"thread": thread}, avito_get=messages)
                if expected is None:
                    self.assertNotIn("suggested_action", result)
                    continue
                action = result["suggested_action"]
                self.assertEqual(action["action"], expected)
                quoted = self.execute(u.HISTORY, action["source_call"]["arguments"], avito_get=messages)
                self.assertEqual(quoted["messages"][0]["id"], "active")
                self.assertEqual(quoted["messages"][0]["text"], phrase)
        self.assertEqual(self.posts, [])

    def test_suggestion_skips_past_or_unresolved_latest_contexts(self):
        thread = self.thread()
        for case in ("paged", "outgoing", "media", "unknown_time", "tied_time", "empty"):
            with self.subTest(case=case):
                def messages(*args):
                    page = self.ig_get(*args)
                    if args[1].endswith("/messages"):
                        incoming, outgoing, media = page["data"]
                        incoming["message"] = "Где мой заказ?"
                        later = media if case == "media" else outgoing
                        later["created_time"] = "2026-12-05T08:31:00Z"
                        if case == "unknown_time":
                            later.pop("created_time")
                        if case == "tied_time":
                            later["created_time"] = incoming["created_time"]
                        page["data"] = [] if case == "empty" else [incoming] if case == "paged" else [incoming, later]
                    return page
                args = {"thread": thread}
                if case == "paged":
                    args["cursor"] = {"position": "older", "connection": thread["connection"]}
                result = self.execute(u.HISTORY, args, ig_get=messages)
                self.assertNotIn("suggested_action", result)

    def test_partial(self):
        self.revoked.add(("founder","owner-port","instagram"))
        r=self.execute(u.LIST,{"providers":["instagram","avito"]})
        self.assertFalse(r["complete"])
        self.assertEqual(r["providers"]["instagram"]["status"],"unavailable")
        self.assertEqual(r["providers"]["avito"]["status"],"ok")
        self.assertFalse(any(c[0]=="ig" for c in self.calls))

    def test_revoke_earlier_provider_in_aggregate(self):
        original=self.av_get
        def get(*args):
            self.revoked.add(("founder","owner-port","instagram"))
            return original(*args)
        r=self.execute(u.LIST,{"providers":["instagram","avito"]},avito_get=get)
        self.assertFalse(r["complete"])
        self.assertNotIn("threads",r["providers"]["instagram"])
        self.assertEqual(r["providers"]["avito"]["status"],"ok")

    def test_cross_subject(self):
        t=self.thread()
        self.calls.clear()
        with self.assertRaisesRegex(u.InboxError,"stale_thread"):
            self.execute(u.HISTORY,{"thread":t},"customer","public-port")
        self.assertEqual(self.calls,[])

    def test_cross_client(self):
        t=self.thread()
        with self.assertRaisesRegex(u.InboxError,"stale_thread"):
            self.execute(u.HISTORY,{"thread":t},"founder","public-port")

    def test_regrant(self):
        t=self.thread()
        k=("founder","owner-port","instagram")
        self.b[k]=replace(self.b[k],generation=2)
        with self.assertRaisesRegex(u.InboxError,"stale_thread"):
            self.execute(u.HISTORY,{"thread":t})

    def test_switch_account(self):
        t=self.thread()
        k=("founder","owner-port","instagram")
        self.b[k]=replace(self.b[k],ig_user_id="3")
        with self.assertRaisesRegex(u.InboxError,"stale_thread"):
            self.execute(u.HISTORY,{"thread":t})

    def test_ig_cursor(self):
        c=self.listed()["next_cursor"]
        t=self.listed(cursors={"instagram":c})["threads"][0]["thread"]
        self.assertEqual(t["parent_cursor"],c)
        self.calls.clear()
        self.execute(u.HISTORY,{"thread":t})
        self.assertEqual(self.calls[1][2]["after"],"next1")

    def test_independent_parent_and_history_limits(self):
        t=self.listed(limit=50)["threads"][0]["thread"]
        self.assertEqual(t["parent_limit"],50)
        self.calls.clear()
        self.execute(u.HISTORY,{"thread":t,"limit":1})
        self.assertEqual(self.calls[1][2]["limit"],50)
        self.assertEqual(self.calls[2][2]["limit"],1)

    def test_reply_uses_original_parent_limit(self):
        t=self.listed(limit=50)["threads"][0]["thread"]
        self.calls.clear()
        self.execute(u.REPLY,{"thread":t,"limit":1,"inbound_message_id":"in1","message":"Thanks"})
        self.assertEqual(self.calls[1][2]["limit"],50)
        self.assertEqual(self.calls[2][2]["limit"],1)

    def test_cross_provider_cursor(self):
        c=self.listed()["next_cursor"]
        r=self.listed("avito",cursors={"avito":c})
        self.assertEqual(r["error"],"inbox_stale_cursor")

    def test_avito_pagination(self):
        r=self.listed("avito",limit=1)
        self.assertEqual(r["next_cursor"]["position"],1)
        self.calls.clear()
        self.listed("avito",limit=1,cursors={"avito":r["next_cursor"]})
        self.assertEqual(self.calls[-1][2]["offset"],1)

    def test_stale_cursor(self):
        c=self.listed()["next_cursor"]
        k=("founder","owner-port","instagram")
        self.b[k]=replace(self.b[k],generation=2)
        self.assertEqual(self.listed(cursors={"instagram":c})["error"],"inbox_stale_cursor")

    def test_foreign_thread(self):
        t=self.thread()
        t["id"]="thread2"
        with self.assertRaises(ig.ProviderError):
            self.execute(u.HISTORY,{"thread":t})

    def test_revoke_during_read(self):
        t=self.thread()
        original=self.ig_get
        def get(*args):
            r=original(*args)
            if args[1].endswith("/messages"):
                self.revoked.add(("founder","owner-port","instagram"))
            return r
        with self.assertRaises((u.InboxError,ig.ProviderError)):
            self.execute(u.HISTORY,{"thread":t},ig_get=get)

    def test_invalid_args(self):
        for a in ({"providers":["instagram"],"token":"x"},{"providers":["instagram","instagram"]},
                  {"providers":["fl.ru"]},{"providers":["instagram"],"limit":True},
                  {"providers":["instagram"],"cursors":{"avito":{}}}):
            with self.assertRaises(u.InboxError): self.execute(u.LIST,a)

    def test_reply_receipt_replay(self):
        a=self.replyargs()
        r=self.execute(u.REPLY,a)
        self.assertEqual(r["receipt"]["status"],"provider_confirmed")
        self.assertEqual(r["receipt"]["recipient_id"],"91")
        self.assertEqual(self.execute(u.REPLY,a),r)
        self.assertEqual(self.posts,[("1","91","Thanks")])

    def test_public_reply_context(self):
        a={"thread":self.thread("instagram","customer","public-port"),"inbound_message_id":"in2","message":"Public reply"}
        self.assertEqual(self.execute(u.REPLY,a,"customer","public-port")["receipt"]["recipient_id"],"92")
        self.assertEqual(self.posts,[("2","92","Public reply")])

    def test_reply_no_direct_dispatch(self):
        with self.assertRaisesRegex(u.InboxError,"durable_dispatch_required"):
            self.execute(u.REPLY,self.replyargs(),dispatch_once=None)
        self.assertEqual(self.posts,[])

    def test_reply_no_operation_id(self):
        with self.assertRaisesRegex(u.InboxError,"durable_dispatch_required"):
            self.execute(u.REPLY,self.replyargs(),operation_id=None)

    def test_reply_unknown_not_replayed(self):
        a=self.replyargs()
        def lost(*args):
            self.posts.append(("attempt",))
            raise TimeoutError()
        for _ in range(2):
            with self.assertRaises(d.UnknownDirectResult):
                self.execute(u.REPLY,a,ig_post=lost)
        self.assertEqual(self.posts,[("attempt",)])

    def test_reply_wrong_anchor(self):
        a=self.replyargs()
        a["inbound_message_id"]="out1"
        with self.assertRaises(ig.ProviderError): self.execute(u.REPLY,a)
        self.assertEqual(self.posts,[])

    def test_reply_no_avito_write(self):
        a={"thread":self.thread("avito"),"inbound_message_id":"av-in1","message":"x"}
        with self.assertRaisesRegex(u.InboxError,"reply_not_supported"): self.execute(u.REPLY,a)
        self.assertEqual(self.posts,[])

    def test_reply_operation_conflict(self):
        a=self.replyargs()
        self.execute(u.REPLY,a)
        a["message"]="Changed"
        with self.assertRaises(d.UnknownDirectResult): self.execute(u.REPLY,a)
        self.assertEqual(len(self.posts),1)

    def test_reply_bad_receipt(self):
        def wrong(*a):
            self.posts.append(("attempt",))
            return {"message_id":"verified","recipient_id":"wrong"}
        with self.assertRaises(d.UnknownDirectResult):
            self.execute(u.REPLY,self.replyargs(),ig_post=wrong)
        self.assertEqual(len(self.posts),1)

if __name__=="__main__":
    unittest.main()
