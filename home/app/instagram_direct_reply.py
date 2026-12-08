"""Instagram Login Direct reply using the existing Core authority/operation seam.

First vertical: reply to a selected inbound message in an owned 1:1 conversation
inside the standard 24h messaging window. No bulk/new unsolicited messages,
no tag, no new store. Provider response is acceptance, not delivery/read status.
dispatch_once MUST be the existing persistent PRE_SEND/receipt boundary, not a
direct callback. operation_id is supplied by the existing authorized task.
"""
from datetime import datetime, timezone, timedelta
import hashlib
import json
import re
import urllib.request

from .instagram_professional import (
    BASIC, MESSAGES, Binding, ProviderError, MAX_BODY, _OPENER, _get, _id, execute
)

OP = "instagram_reply_direct"


class UnknownDirectResult(ProviderError):
    """External send outcome unknown; never blindly retry."""


def _post(version, owner, recipient, message, token):
    url = "https://graph.instagram.com/" + version + "/" + _id(owner) + "/messages"
    body = {"recipient": {"id": _id(recipient)}, "message": {"text": message}}
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                 "Accept": "application/json"}, method="POST")
    try:
        with _OPENER.open(req, timeout=20) as res:
            raw = res.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError()
        result = json.loads(raw)
        if not isinstance(result, dict) or "error" in result:
            raise ValueError()
        return {"recipient_id": _id(result.get("recipient_id")),
                "message_id": _id(result.get("message_id"))}
    except Exception:
        raise UnknownDirectResult("instagram_direct_outcome_unknown") from None


def _ids(value):
    # Graph returns a collection under data for recipients; tolerate singleton
    # representation, but do not infer missing destination or participant IDs.
    if not isinstance(value, dict):
        return []
    rows = value.get("data", [value])
    if not isinstance(rows, list) or not all(isinstance(x, dict) for x in rows):
        return []
    return [_id(x.get("id")) for x in rows]


def reply(subject, client, operation_id, args, *, resolve, dispatch_once,
          version, get=_get, post=_post, clock=lambda: datetime.now(timezone.utc)):
    if not isinstance(version, str) or not re.fullmatch(r"v[0-9]{1,3}\.0", version):
        raise ProviderError("instagram_version_unconfigured")
    _id(operation_id)
    required = {"thread_id", "inbound_message_id", "message"}
    if (not isinstance(args, dict) or not required <= set(args) or
            set(args) - required - {"limit", "after", "parent_after", "parent_limit"}):
        raise ProviderError("instagram_invalid_arguments")
    thread_id, anchor_id = _id(args["thread_id"]), _id(args["inbound_message_id"])
    body = args["message"]
    if not isinstance(body, str) or not body.strip():
        raise ProviderError("instagram_invalid_message")
    try:
        encoded = body.encode("utf-8")
    except UnicodeError:
        raise ProviderError("instagram_invalid_message") from None
    if len(encoded) > MAX_BODY // 8:
        raise ProviderError("instagram_invalid_message")

    def current():
        b = resolve(subject, client, OP)
        if (not isinstance(b, Binding) or b.subject != subject or b.client != client
                or type(b.generation) is not int or b.generation < 1
                or not b.connection_id or not isinstance(b.scopes, frozenset)
                or not {BASIC, MESSAGES} <= b.scopes
                or not isinstance(b.token, str) or not b.token
                or any(c.isspace() for c in b.token)):
            raise ProviderError("instagram_not_authorized")
        _id(b.ig_user_id)
        return b

    initial = current()
    def unchanged():
        if current() != initial:
            raise ProviderError("instagram_authority_changed")
        return initial

    # Use the same write binding for every read, not another account's read grant.
    def pinned(s, c, op):
        if (s, c, op) != (subject, client, "instagram_messages"):
            raise ProviderError("instagram_not_authorized")
        return unchanged()
    query = {k: args[k] for k in ("limit", "after", "parent_after", "parent_limit") if k in args}
    query["id"] = thread_id
    intent = hashlib.sha256(json.dumps([OP, subject, client, initial.connection_id,
        initial.generation, initial.ig_user_id, version, thread_id, anchor_id, body],
        ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
    invoked = False

    def send():
        nonlocal invoked
        if invoked:
            raise UnknownDirectResult("instagram_direct_already_invoked")
        invoked = True
        page = execute(subject, client, "instagram_messages", query,
                       resolve=pinned, version=version, get=get)
        hits = [row for row in page["data"] if row.get("id") == anchor_id]
        if len(hits) != 1:
            raise ProviderError("instagram_inbound_not_in_owned_thread")
        anchor = hits[0]
        sender = anchor.get("from")
        recipient = _id(sender.get("id") if isinstance(sender, dict) else None)
        if recipient == initial.ig_user_id or _ids(anchor.get("to")) != [initial.ig_user_id]:
            raise ProviderError("instagram_not_inbound_1to1")
        try:
            created = datetime.fromisoformat(anchor["created_time"].replace("Z", "+00:00"))
            now = clock()
            if created.tzinfo is None or now.tzinfo is None:
                raise ValueError()
            age = now - created
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ProviderError("instagram_invalid_message_time") from None
        # Standard window only. Ad-origin 7d and human agent tags are separate
        # documented capabilities, not inferred from an arbitrary old message.
        if not timedelta(0) <= age < timedelta(hours=24):
            raise ProviderError("instagram_standard_window_not_proven")
        unchanged()
        try:
            result = post(version, initial.ig_user_id, recipient, body, initial.token)
            if (not isinstance(result, dict) or result.get("recipient_id") != recipient):
                raise ValueError()
            mid = _id(result.get("message_id"))
            if mid in {row.get("id") for row in page["data"]}:
                raise ValueError()
        except Exception:
            raise UnknownDirectResult("instagram_direct_outcome_unknown") from None
        # Retain the receipt even if the binding was revoked in flight. It proves
        # provider acceptance, not recipient delivery or a new permission.
        return {"message_id": mid, "recipient_id": recipient,
                "thread_id": thread_id, "status": "provider_confirmed"}

    result = dispatch_once(operation_id, intent, send)
    if (not isinstance(result, dict) or result.get("thread_id") != thread_id or
            result.get("status") != "provider_confirmed"):
        raise UnknownDirectResult("instagram_direct_outcome_unknown")
    return {"message_id": _id(result.get("message_id")),
            "recipient_id": _id(result.get("recipient_id")),
            "thread_id": thread_id, "status": "provider_confirmed"}


def _selftest():
    import unittest
    from dataclasses import replace
    class Test(unittest.TestCase):
        def setUp(self):
            self.binding = Binding("owner", "app", "conn", 1, "123",
                frozenset([BASIC, MESSAGES]), "fake-token")
            self.args = {"thread_id":"thread1","inbound_message_id":"mid1","message":"Thanks!"}
            self.now = datetime(2026, 12, 5, 7, tzinfo=timezone.utc)
            self.anchor = {"id":"mid1","from":{"id":"789"},"to":{"data":[{"id":"123"}]},
                           "created_time":"2026-12-05T06:00:00+0000","message":"Hello"}
            self.posts = []
            self.journal = {}
        def resolve(self, s, c, op):
            self.assertEqual(op, OP)
            return self.binding
        def get(self, v, path, q, t):
            self.assertEqual(t, "fake-token")
            if path == "me":
                return {"user_id":"123","username":"demo"}
            if path == "123/conversations":
                return {"data":[{"id":"thread1"}]}
            if path == "thread1/messages":
                return {"data":[self.anchor]}
            self.fail(path)
        def post(self, v, owner, recipient, body, token):
            self.posts.append((v,owner,recipient,body,token))
            return {"message_id":"sent1","recipient_id":"789"}
        def dispatch(self, op, intent, send):
            # Fixture only; actual persistent Core boundary remains required.
            if op in self.journal:
                old, result = self.journal[op]
                if old != intent:
                    raise ProviderError("operation_conflict")
                if result is None:
                    raise UnknownDirectResult("operation_uncertain")
                return result
            self.journal[op] = (intent,None)
            result = send()
            self.journal[op] = (intent,result)
            return result
        def run_reply(self):
            return reply("owner","app","op1",self.args,resolve=self.resolve,
                dispatch_once=self.dispatch,version="v27.0",get=self.get,
                post=self.post,clock=lambda:self.now)
        def test_success_and_replay(self):
            expected={"message_id":"sent1","recipient_id":"789",
                      "thread_id":"thread1","status":"provider_confirmed"}
            self.assertEqual(self.run_reply(),expected)
            self.assertEqual(self.run_reply(),expected)
            self.assertEqual(self.posts,[("v27.0","123","789","Thanks!","fake-token")])
        def test_wrong_thread(self):
            self.args["thread_id"]="foreign"
            with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_missing_anchor(self):
            self.args["inbound_message_id"]="other"
            with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_outgoing_anchor(self):
            self.anchor["from"]={"id":"123"}
            with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_wrong_destination(self):
            self.anchor["to"]={"data":[{"id":"999"}]}
            with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_group_destination(self):
            self.anchor["to"]["data"].append({"id":"999"})
            with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_expired_window(self):
            self.anchor["created_time"]="2026-12-04T07:00:00+0000"
            with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_future_or_invalid_time(self):
            for value in ("2026-12-05T08:00:00Z","not-a-date","2026-12-05T06:00:00"):
                self.journal.clear()
                self.anchor["created_time"]=value
                with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_missing_scope(self):
            self.binding=replace(self.binding, scopes=frozenset([BASIC]))
            with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_account_changed(self):
            self.binding=replace(self.binding,ig_user_id="999")
            with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_revoke_before_write(self):
            original=self.get
            def get(*a):
                result=original(*a)
                if a[1]=="thread1/messages": self.binding=None
                return result
            self.get=get
            with self.assertRaises(ProviderError): self.run_reply()
            self.assertEqual(self.posts,[])
        def test_edit_operation_conflict(self):
            self.run_reply()
            self.args["message"]="Edited"
            with self.assertRaisesRegex(ProviderError,"operation_conflict"): self.run_reply()
            self.assertEqual(len(self.posts),1)
        def test_unknown_no_retry(self):
            def post(*a):
                self.posts.append(a)
                raise TimeoutError()
            self.post=post
            for _ in range(2):
                with self.assertRaises(UnknownDirectResult): self.run_reply()
            self.assertEqual(len(self.posts),1)
        def test_wrong_receipt(self):
            self.post=lambda *a: {"message_id":"sent1","recipient_id":"999"}
            with self.assertRaises(UnknownDirectResult): self.run_reply()
        def test_old_receipt(self):
            self.post=lambda *a: {"message_id":"mid1","recipient_id":"789"}
            with self.assertRaises(UnknownDirectResult): self.run_reply()
        def test_no_injected_recipient_or_tag(self):
            for key in ("recipient_id","tag","token","ig_user_id"):
                self.args[key]="x"
                with self.assertRaises(ProviderError): self.run_reply()
                del self.args[key]
            self.assertEqual(self.posts,[])
        def test_receipt_survives_revocation_in_flight(self):
            original=self.post
            def post(*a):
                r=original(*a)
                self.binding=None
                return r
            self.post=post
            self.assertEqual(self.run_reply()["message_id"],"sent1")
            self.assertEqual(self.journal["op1"][1]["message_id"],"sent1")
        def test_transport_exact_request(self):
            import sys
            from unittest.mock import patch
            from io import BytesIO
            module=sys.modules[__name__]
            def open_req(req,timeout):
                self.assertEqual(req.full_url,"https://graph.instagram.com/v27.0/123/messages")
                self.assertEqual(req.get_method(),"POST")
                self.assertEqual(req.get_header("Authorization"),"Bearer fake-token")
                self.assertEqual(json.loads(req.data),{"recipient":{"id":"789"},
                    "message":{"text":"Спасибо"}})
                return BytesIO(b'{"message_id":"sent1","recipient_id":"789"}')
            with patch.object(module._OPENER,"open",side_effect=open_req):
                self.assertEqual(_post("v27.0","123","789","Спасибо","fake-token"),
                                 {"message_id":"sent1","recipient_id":"789"})
    return unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(Test)).wasSuccessful()


if __name__ == "__main__":
    raise SystemExit(0 if _selftest() else 1)
