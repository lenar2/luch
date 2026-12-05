"""Official Instagram Login public comment reply; existing Core dispatch only.

Meta: https://developers.facebook.com/documentation/instagram-platform/comment-moderation
POST /{comment-id}/replies, JSON message, success id. No new store/queue.
resolve must enforce current common account + app + operation permission.
dispatch_once is the existing durable Core operation/receipt boundary: binds
operation_id to exact intent, persists PRE_SEND before invoking send, invokes
at most once across calls/processes, retains uncertain results for reconciliation,
and returns stored receipt on replay. Never pass an unjournaled direct callback.
The caller supplies operation_id from its existing authorized task, not tool args.
"""
import json
import re
import hashlib
import urllib.request
from .instagram_professional import (
    BASIC, COMMENTS, Binding, ProviderError, MAX_BODY, _OPENER, _get, _id, execute
)

OP = "instagram_reply_comment"


class UncertainReply(ProviderError):
    """External write may have happened; never automatically resend."""


def _post(version, comment_id, message, token):
    url = "https://graph.instagram.com/" + version + "/" + _id(comment_id) + "/replies"
    req = urllib.request.Request(url, data=json.dumps({"message": message},
        ensure_ascii=False).encode("utf-8"), headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json",
        "Accept": "application/json"}, method="POST")
    try:
        with _OPENER.open(req, timeout=20) as res:
            raw = res.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError()
        result = json.loads(raw)
        if not isinstance(result, dict) or "error" in result:
            raise ValueError()
        return _id(result.get("id"))
    except Exception:
        # Even a lost/malformed acknowledgement must not cause another POST.
        raise UncertainReply("instagram_reply_outcome_unknown") from None


def reply(subject, client, operation_id, args, *, resolve, dispatch_once,
          version, get=_get, post=_post):
    if not isinstance(version, str) or not re.fullmatch(r"v[0-9]{1,3}\.0", version):
        raise ProviderError("instagram_version_unconfigured")
    _id(operation_id)
    if not isinstance(args, dict) or not {"media_id", "comment_id", "message"} <= set(args) or (
            set(args) - {"media_id", "comment_id", "message", "limit", "after", "parent_after"}):
        raise ProviderError("instagram_invalid_arguments")
    media_id, comment_id = _id(args["media_id"]), _id(args["comment_id"])
    message = args["message"]
    if not isinstance(message, str) or not message.strip():
        raise ProviderError("instagram_invalid_message")
    # Same bounded input envelope as the existing transport; no provider length claim.
    try:
        encoded = message.encode("utf-8")
    except UnicodeError:
        raise ProviderError("instagram_invalid_message") from None
    if len(encoded) > MAX_BODY // 8:
        raise ProviderError("instagram_invalid_message")

    def current():
        b = resolve(subject, client, OP)
        if (not isinstance(b, Binding) or b.subject != subject or b.client != client
                or type(b.generation) is not int or b.generation < 1
                or not b.connection_id or not isinstance(b.scopes, frozenset)
                or not {BASIC, COMMENTS} <= b.scopes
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

    # Verify both media ownership and the specific comment on that media.
    # This uses write authority, not a separately selected read-only connection.
    def pinned_resolver(s, c, op):
        if (s, c, op) != (subject, client, "instagram_comments"):
            raise ProviderError("instagram_not_authorized")
        return unchanged()
    query = {k: args[k] for k in ("limit", "after", "parent_after") if k in args}
    query["id"] = media_id

    # Durable intent binds the actual user, app, connection and grant generation,
    # account, API version, target and exact message. Cursor changes aren't edits.
    intent = hashlib.sha256(json.dumps([OP, subject, client, initial.connection_id,
        initial.generation, initial.ig_user_id, version, media_id, comment_id, message],
        ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
    invoked = False
    def send():
        nonlocal invoked
        if invoked:
            raise UncertainReply("instagram_reply_already_invoked")
        # Only the existing dispatch boundary may call this closure.
        invoked = True
        page = execute(subject, client, "instagram_comments", query,
                       resolve=pinned_resolver, version=version, get=get)
        if not any(row.get("id") == comment_id for row in page["data"]):
            raise ProviderError("instagram_comment_not_on_owned_media")
        unchanged()
        try:
            reply_id = _id(post(version, comment_id, message, initial.token))
        except Exception:
            raise UncertainReply("instagram_reply_outcome_unknown") from None
        # The provider id is the actual write receipt. Persist it even if authority
        # changed while the request was in flight; no second write or rollback.
        return {"id": reply_id, "status": "provider_confirmed"}
    result = dispatch_once(operation_id, intent, send)
    if not isinstance(result, dict) or result.get("status") != "provider_confirmed":
        raise UncertainReply("instagram_reply_outcome_unknown")
    return {"id": _id(result.get("id")), "status": "provider_confirmed"}


def _selftest():
    import unittest
    from dataclasses import replace
    class Test(unittest.TestCase):
        def setUp(self):
            self.binding = Binding("owner","app","conn",1,"123",
                frozenset([BASIC,COMMENTS]), "test-token")
            self.posts = []
            self.journal = {}
            self.args = {"media_id":"media1","comment_id":"comment1","message":"Thanks!"}
        def resolve(self, s, c, op):
            self.assertEqual(op, OP)
            return self.binding
        def get(self, version, path, query, token):
            if path == "me":
                return {"user_id":"123","username":"demo"}
            if path == "123/media":
                return {"data":[{"id":"media1"}]}
            if path == "media1/comments":
                return {"data":[{"id":"comment1","text":"Hello"}]}
            self.fail(path)
        def post(self, v, c, m, t):
            self.posts.append((v,c,m,t))
            return "reply1"
        def dispatch(self, op_id, intent, send):
            # Fixture for existing durable Core contract, not production journal.
            if op_id in self.journal:
                old, result = self.journal[op_id]
                if old != intent:
                    raise ProviderError("operation_conflict")
                if result is None:
                    raise UncertainReply("operation_uncertain")
                return result
            self.journal[op_id] = (intent, None)
            result = send()
            self.journal[op_id] = (intent, result)
            return result
        def run_reply(self):
            return reply("owner","app","op1",self.args,resolve=self.resolve,
                         dispatch_once=self.dispatch,version="v27.0",
                         get=self.get,post=self.post)
        def test_success_and_replay(self):
            self.assertEqual(self.run_reply(),{"id":"reply1","status":"provider_confirmed"})
            self.assertEqual(self.run_reply()["id"],"reply1")
            self.assertEqual(self.posts,[("v27.0","comment1","Thanks!","test-token")])
        def test_changed_message(self):
            self.run_reply()
            self.args["message"] = "Edited"
            with self.assertRaisesRegex(ProviderError,"operation_conflict"):
                self.run_reply()
            self.assertEqual(len(self.posts),1)
        def test_other_media(self):
            self.args["media_id"]="other"
            with self.assertRaises(ProviderError):
                self.run_reply()
            self.assertEqual(self.posts,[])
        def test_other_comment(self):
            self.args["comment_id"]="other"
            with self.assertRaisesRegex(ProviderError,"comment_not_on_owned_media"):
                self.run_reply()
            self.assertEqual(self.posts,[])
        def test_missing_scope(self):
            self.binding=replace(self.binding, scopes=frozenset([BASIC]))
            with self.assertRaises(ProviderError):
                self.run_reply()
            self.assertEqual(self.posts,[])
        def test_wrong_app(self):
            self.binding=replace(self.binding, client="other")
            with self.assertRaises(ProviderError):
                self.run_reply()
            self.assertEqual(self.posts,[])
        def test_revocation_before_write(self):
            original=self.get
            def get(*a):
                result=original(*a)
                if a[1]=="media1/comments":
                    self.binding=None
                return result
            self.get=get
            with self.assertRaises(ProviderError):
                self.run_reply()
            self.assertEqual(self.posts,[])
        def test_regrant_conflict(self):
            self.run_reply()
            self.binding=replace(self.binding,generation=2)
            with self.assertRaisesRegex(ProviderError,"operation_conflict"):
                self.run_reply()
            self.assertEqual(len(self.posts),1)
        def test_uncertain_no_replay(self):
            def post(*a):
                self.posts.append(a)
                raise TimeoutError()
            self.post=post
            for _ in range(2):
                with self.assertRaises(UncertainReply):
                    self.run_reply()
            self.assertEqual(len(self.posts),1)
        def test_invalid_receipt(self):
            self.post=lambda *a: None
            with self.assertRaises(UncertainReply):
                self.run_reply()
        def test_injected_token(self):
            self.args["token"]="evil"
            with self.assertRaises(ProviderError):
                self.run_reply()
            self.assertEqual(self.posts,[])
        def test_receipt_survives_revocation_in_flight(self):
            original=self.post
            def post(*a):
                result=original(*a)
                self.binding=None
                return result
            self.post=post
            self.assertEqual(self.run_reply()["id"],"reply1")
            self.assertEqual(self.journal["op1"][1]["id"],"reply1")
    return unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(Test)).wasSuccessful()


if __name__ == "__main__":
    raise SystemExit(0 if _selftest() else 1)
