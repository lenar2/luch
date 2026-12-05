"""Instagram Login provider slice for the existing LUCH account/Core authority.

No HTTP listener, new user store, OAuth grant, or public tool registration.
The Core owner supplies resolve(subject, client, operation), backed by the
existing permission and provider-connection stores. It must return a fresh
Binding only for the authenticated subject/app and exact operation; never
construct a binding from MCP arguments. The provider token stays server-side.
Official Instagram Login, not Facebook Login/consumer account scraping.
"""
from dataclasses import dataclass, field
import json
import re
import urllib.request
import urllib.parse
import urllib.error

BASIC = "instagram_business_basic"
MESSAGES = "instagram_business_manage_messages"
COMMENTS = "instagram_business_manage_comments"
PUBLISH = "instagram_business_content_publish"
INSIGHTS = "instagram_business_manage_insights"
SCOPES = {
    "instagram_profile": frozenset([BASIC]),
    "instagram_media": frozenset([BASIC]),
    "instagram_conversations": frozenset([BASIC, MESSAGES]),
    "instagram_messages": frozenset([BASIC, MESSAGES]),
    "instagram_comments": frozenset([BASIC, COMMENTS]),
    "instagram_media_insights": frozenset([BASIC, INSIGHTS]),
}
MAX_BODY = 2 * 1024 * 1024

class ProviderError(RuntimeError):
    pass

@dataclass(frozen=True)
class Binding:
    subject: str
    client: str
    connection_id: str
    generation: int
    ig_user_id: str
    scopes: frozenset
    token: str = field(repr=False)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

_OPENER = urllib.request.build_opener(NoRedirect())

def _get(version, path, query, token):
    url = "https://graph.instagram.com/" + version + "/" + path
    url += "?" + urllib.parse.urlencode(query)
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
    }, method="GET")
    try:
        with _OPENER.open(req, timeout=20) as res:
            raw = res.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ProviderError("instagram_response_too_large")
        result = json.loads(raw)
    except urllib.error.HTTPError as e:
        status = e.code
        # Do not expose provider URLs, bodies, tokens, or private content.
        e.close()
        raise ProviderError("instagram_http_" + str(status)) from None
    except ProviderError:
        raise
    except Exception:
        raise ProviderError("instagram_transport_error") from None
    if not isinstance(result, dict) or "error" in result:
        raise ProviderError("instagram_provider_error")
    return result

def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", value):
        raise ProviderError("instagram_invalid_id")
    return value

def _page(result):
    rows = result.get("data")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ProviderError("instagram_invalid_page")
    # Do not relay Graph paging URLs: they may embed the bearer token.
    paging = result.get("paging", {})
    cursors = paging.get("cursors", {}) if isinstance(paging, dict) else {}
    after = cursors.get("after") if isinstance(cursors, dict) else None
    return {"data": rows, "after": after if isinstance(after, str) and
            len(after) <= 4096 and paging.get("next") else None}

def execute(subject, client, operation, args, *, resolve, version, get=_get):
    """Bounded read-only workflow; caller owns final dispatch barrier and audit.

    Each read obtains current authority, verifies the Instagram Login account,
    and rechecks the same binding before releasing data. No provider token,
    connection ID, account ID, URL, or OAuth scope is accepted from tool args.
    Nested reads require the target in the selected page of the user's own
    conversations/media. after = result cursor for list operations;
    parent_after = selected list page cursor for a nested operation.
    """
    if operation not in SCOPES or not isinstance(args, dict):
        raise ProviderError("instagram_unsupported_operation")
    if not isinstance(version, str) or not re.fullmatch(r"v[0-9]{1,3}\.0", version):
        raise ProviderError("instagram_version_unconfigured")
    insights = operation == "instagram_media_insights"
    nested = operation in ("instagram_messages", "instagram_comments") or insights
    allowed = {"limit", "after", "parent_after", "parent_limit", "id"} if nested else (
        set() if operation == "instagram_profile" else {"limit", "after"})
    if insights:
        allowed = {"limit", "parent_after", "id", "metrics"}
        metrics = args.get("metrics", ["reach"])
        if (not isinstance(metrics, list) or not 1 <= len(metrics) <= 2 or
                not all(isinstance(m, str) and m in ("reach", "views") for m in metrics)
                or len(set(metrics)) != len(metrics)):
            raise ProviderError("instagram_invalid_metrics")
    if set(args) - allowed:
        raise ProviderError("instagram_invalid_arguments")
    limit = args.get("limit", 20)
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ProviderError("instagram_invalid_limit")
    parent_limit = args.get("parent_limit", limit)
    if type(parent_limit) is not int or not 1 <= parent_limit <= 50:
        raise ProviderError("instagram_invalid_limit")
    for key in ("after", "parent_after"):
        if key in args and (not isinstance(args[key], str) or
                            not 1 <= len(args[key]) <= 4096):
            raise ProviderError("instagram_invalid_cursor")
    target = _id(args.get("id")) if nested else None
    def current():
        b = resolve(subject, client, operation)
        if (not isinstance(b, Binding) or b.subject != subject or b.client != client
                or type(b.generation) is not int or b.generation < 1
                or not b.connection_id or not isinstance(b.scopes, frozenset)
                or not SCOPES[operation].issubset(b.scopes)
                or not isinstance(b.token, str) or not b.token
                or any(c.isspace() for c in b.token)):
            raise ProviderError("instagram_not_authorized")
        _id(b.ig_user_id)
        return b
    initial = current()
    def unchanged():
        if current() != initial:
            raise ProviderError("instagram_authority_changed")
    def request(path, query):
        unchanged()
        result = get(version, path, query, initial.token)
        unchanged()
        return result
    profile = request("me", {"fields": "user_id,username"})
    if str(profile.get("user_id", "")) != initial.ig_user_id:
        raise ProviderError("instagram_account_mismatch")
    if not isinstance(profile.get("username"), str) or not profile["username"]:
        raise ProviderError("instagram_invalid_profile")
    if operation == "instagram_profile":
        return {"id": initial.ig_user_id, "username": profile["username"]}
    def page(path, fields, cursor=None, extra=None, page_limit=limit):
        q = {"fields": fields, "limit": page_limit}
        if cursor is not None:
            q["after"] = cursor
        if extra:
            q.update(extra)
        return _page(request(path, q))
    messaging = operation in ("instagram_conversations", "instagram_messages")
    path = initial.ig_user_id + ("/conversations" if messaging else "/media")
    fields = ("id,updated_time,participants" if messaging else
              "id,caption,media_type,permalink,timestamp")
    extra = {"platform": "instagram"} if messaging else None
    if not nested:
        return page(path, fields, args.get("after"), extra)
    parent = page(path, fields, args.get("parent_after"), extra, page_limit=parent_limit)
    if not any(row.get("id") == target for row in parent["data"]):
        raise ProviderError("instagram_target_not_in_owned_page")
    if insights:
        result = request(target + "/insights", {"metric": ",".join(metrics)})
        data = _page(result)["data"]
        # Missing or unavailable measurements are not zero. Preserve the actual
        # provider measurement shape, including periods and value metadata.
        names = [row.get("name") for row in data]
        if (not all(isinstance(name, str) and name in metrics for name in names)
                or len(set(names)) != len(names)):
            raise ProviderError("instagram_invalid_insights")
        return {"id": target, "data": data,
                "missing_metrics": [m for m in metrics if m not in names]}
    if messaging:
        return page(target + "/messages", "id,created_time,from,to,message",
                    args.get("after"))
    return page(target + "/comments", "id,text,username,timestamp",
                args.get("after"))

def _selftest():
    import unittest
    from dataclasses import replace
    class Test(unittest.TestCase):
        def setUp(self):
            self.binding = Binding("owner", "app", "conn", 1, "123",
                frozenset([BASIC, MESSAGES, COMMENTS]), "test-token")
            self.calls = []
        def resolve(self, subject, client, operation):
            return self.binding
        def get(self, version, path, query, token):
            self.calls.append((path, query))
            self.assertEqual(token, "test-token")
            if path == "me":
                return {"user_id": "123", "username": "demo"}
            if path == "123/conversations":
                return {"data": [{"id": "thread1"}], "paging": {
                    "next": "https://graph.instagram.com/?access_token=test-token",
                    "cursors": {"after": "cursor"}}}
            if path == "123/media":
                return {"data": [{"id": "media1"}]}
            return {"data": [{"id": "child", "text": "hello"}]}
        def run_op(self, op, args=None):
            return execute("owner", "app", op, args or {}, resolve=self.resolve,
                           version="v22.0", get=self.get)
        def test_profile(self):
            self.assertEqual(self.run_op("instagram_profile")["id"], "123")
        def test_inbox(self):
            r = self.run_op("instagram_conversations")
            self.assertEqual(r, {"data": [{"id": "thread1"}], "after": "cursor"})
            self.assertEqual(self.calls[-1][1]["platform"], "instagram")
        def test_messages(self):
            self.run_op("instagram_messages", {"id": "thread1", "parent_after": "p"})
            self.assertEqual(self.calls[-2][1]["after"], "p")
            self.assertEqual(self.calls[-1][0], "thread1/messages")
        def test_comments(self):
            self.run_op("instagram_comments", {"id": "media1"})
            self.assertEqual(self.calls[-1][0], "media1/comments")
        def test_foreign_target(self):
            with self.assertRaisesRegex(ProviderError, "target_not_in_owned_page"):
                self.run_op("instagram_comments", {"id": "foreign"})
            self.assertEqual(len(self.calls), 2)
        def test_scope(self):
            self.binding = replace(self.binding, scopes=frozenset([BASIC]))
            with self.assertRaisesRegex(ProviderError, "not_authorized"):
                self.run_op("instagram_conversations")
            self.assertEqual(self.calls, [])
        def test_other_owner(self):
            self.binding = replace(self.binding, subject="other")
            with self.assertRaisesRegex(ProviderError, "not_authorized"):
                self.run_op("instagram_media")
        def test_other_app(self):
            self.binding = replace(self.binding, client="other")
            with self.assertRaisesRegex(ProviderError, "not_authorized"):
                self.run_op("instagram_media")
        def test_account_mismatch(self):
            self.binding = replace(self.binding, ig_user_id="999")
            with self.assertRaisesRegex(ProviderError, "account_mismatch"):
                self.run_op("instagram_media")
            self.assertEqual(len(self.calls), 1)
        def test_revocation_during_read(self):
            original = self.get
            def revoke(*args):
                result = original(*args)
                self.binding = None
                return result
            self.get = revoke
            with self.assertRaisesRegex(ProviderError, "not_authorized"):
                self.run_op("instagram_media")
        def test_regrant_during_read(self):
            original = self.get
            def regrant(*args):
                result = original(*args)
                self.binding = replace(self.binding, generation=2)
                return result
            self.get = regrant
            with self.assertRaisesRegex(ProviderError, "authority_changed"):
                self.run_op("instagram_media")
        def test_argument_injection(self):
            for args in ({"token": "x"}, {"ig_user_id": "999"}, {"url": "https://evil"},
                         {"limit": True}):
                with self.assertRaises(ProviderError):
                    self.run_op("instagram_media", args)
            self.assertEqual(self.calls, [])
        def test_path_injection(self):
            with self.assertRaisesRegex(ProviderError, "invalid_id"):
                self.run_op("instagram_messages", {"id": "../me"})
        def test_writes_not_exposed(self):
            with self.assertRaisesRegex(ProviderError, "unsupported_operation"):
                self.run_op("instagram_send")
        def prepare_insights(self):
            self.binding = replace(self.binding, scopes=self.binding.scopes | {INSIGHTS})
            original = self.get
            def get(version, path, query, token):
                if path == "media1/insights":
                    self.calls.append((path, query))
                    return {"data": [{"name": "reach", "period": "lifetime",
                                     "values": [{"value": 0}]}]}
                return original(version, path, query, token)
            self.get = get
        def test_insights_requires_scope(self):
            with self.assertRaisesRegex(ProviderError, "not_authorized"):
                self.run_op("instagram_media_insights", {"id": "media1"})
            self.assertEqual(self.calls, [])
        def test_insights_owned_media_and_missing(self):
            self.prepare_insights()
            r = self.run_op("instagram_media_insights", {
                "id": "media1", "metrics": ["reach", "views"], "parent_after": "p"})
            self.assertEqual(self.calls[-2][1]["after"], "p")
            self.assertEqual(self.calls[-1], ("media1/insights", {"metric": "reach,views"}))
            self.assertEqual(r["data"][0]["values"][0]["value"], 0)
            self.assertEqual(r["missing_metrics"], ["views"])
        def test_insights_foreign(self):
            self.prepare_insights()
            with self.assertRaisesRegex(ProviderError, "target_not_in_owned_page"):
                self.run_op("instagram_media_insights", {"id": "foreign"})
            self.assertEqual(len(self.calls), 2)
        def test_insights_invalid_metrics(self):
            self.prepare_insights()
            for metrics in ([], ["plays"], ["reach", "reach"], "views", [{}]):
                with self.assertRaisesRegex(ProviderError, "invalid_metrics"):
                    self.run_op("instagram_media_insights", {"id": "media1", "metrics": metrics})
            self.assertEqual(self.calls, [])
        def test_insights_unrequested_result(self):
            self.prepare_insights()
            with self.assertRaisesRegex(ProviderError, "invalid_insights"):
                self.run_op("instagram_media_insights", {"id": "media1", "metrics": ["views"]})
        def test_insights_revoke_during_read(self):
            self.prepare_insights()
            original = self.get
            def get(version, path, query, token):
                result = original(version, path, query, token)
                if path == "media1/insights":
                    self.binding = None
                return result
            self.get = get
            with self.assertRaisesRegex(ProviderError, "not_authorized"):
                self.run_op("instagram_media_insights", {"id": "media1"})
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Test)
    return unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()

if __name__ == "__main__":
    raise SystemExit(0 if _selftest() else 1)
