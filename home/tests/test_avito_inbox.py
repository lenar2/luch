from contextlib import contextmanager
from dataclasses import replace
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from home.app import avito_inbox as avito
from home.app import core_mcp


SUBJECT, CLIENT, ACCOUNT = "fixture-account", "fixture-app", "123456"
CHAT = "u2i-fixture_01"
PROVIDER_TOKEN = "fixture-avito-secret"
CHATS_PATH = f"/messenger/v2/accounts/{ACCOUNT}/chats"
DETAIL_PATH = f"{CHATS_PATH}/{CHAT}"
MESSAGES_PATH = f"/messenger/v3/accounts/{ACCOUNT}/chats/{CHAT}/messages/"


def chat(chat_id=CHAT):
    return {"id": chat_id, "updated": 1760000000, "context": {"value": {
        "title": "Fixture listing", "url": "https://invalid.example/private-cdn-token"}},
        "users": [{"name": "Buyer", "public_user_profile": {"url": "https://invalid.example/profile"}}]}


def provider_result(path):
    if path == CHATS_PATH:
        return {"chats": [chat()]}
    if path == DETAIL_PATH:
        return chat()
    if path == MESSAGES_PATH:
        return [{"id": "m1", "type": "text", "created": 1760000010, "direction": "in",
                 "content": {"text": "Здравствуйте!\nЕсть доставка?"}},
                {"id": "m2", "type": "image", "content": {"image": {"url": "https://invalid.test/private"}}}]
    raise AssertionError(f"Unexpected provider route {path}")


class HTTPResult(BytesIO):
    headers = {"Content-Type": "application/json"}


class ProviderFixture(unittest.TestCase):
    def setUp(self):
        self.binding = avito.Binding(SUBJECT, CLIENT, "fixture-connection", 1, ACCOUNT,
                                     frozenset((avito.READ_SCOPE,)), PROVIDER_TOKEN)
        self.calls = []
        self.resolved = []
        self.net = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(self.net.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.binding

    def get(self, path, query, token):
        self.assertEqual(token, PROVIDER_TOKEN)
        self.calls.append((path, query))
        return provider_result(path)

    def run_op(self, operation, args=None, **options):
        return avito.execute(SUBJECT, CLIENT, operation, {} if args is None else args,
                             resolve=options.pop("resolve", self.resolve), get=options.pop("get", self.get),
                             **options)


class InboxTest(ProviderFixture):
    def test_list_defaults_and_provider_pagination(self):
        first = self.run_op(avito.LIST_CHATS, {"limit": 1})
        self.assertEqual(first, {"chats": [{"id": CHAT, "title": "Fixture listing", "participants": ["Buyer"],
                                          "updated": 1760000000}], "next_offset": 1})
        self.assertEqual(self.calls, [(CHATS_PATH, {"limit": 1, "offset": 0})])
        self.assertIsNone(self.run_op(avito.LIST_CHATS, {"limit": 1, "offset": 1000})["next_offset"])
        self.assertNotIn("invalid.example", json.dumps(first))

    def test_list_then_read_selected_message_array(self):
        chosen = self.run_op(avito.LIST_CHATS)["chats"][0]["id"]
        result = self.run_op(avito.READ_CHAT, {"chat_id": chosen, "offset": 1})
        self.assertEqual(result["chat"]["id"], CHAT)
        self.assertEqual(result["messages"], [
            {"id": "m1", "type": "text", "text": "Здравствуйте!\nЕсть доставка?", "created": 1760000010,
             "direction": "in"},
            {"id": "m2", "type": "image", "text": None, "created": None, "direction": None},
        ])
        self.assertEqual(self.calls, [(CHATS_PATH, {"limit": 20, "offset": 0}), (DETAIL_PATH, {}),
                                     (MESSAGES_PATH, {"limit": 20, "offset": 1})])
        self.assertTrue(all(who == SUBJECT and app == CLIENT for who, app, _ in self.resolved))
        self.assertNotIn(PROVIDER_TOKEN, repr(self.binding) + json.dumps(result))
        self.assertNotIn("private", json.dumps(result))

    def test_missing_or_foreign_binding_stops_before_provider_call(self):
        saved = self.binding
        for binding in (None, replace(saved, subject="foreign"), replace(saved, client="foreign-app"),
                        replace(saved, connection_id=""), replace(saved, generation=True),
                        replace(saved, token="wrong\nheader"), replace(saved, scopes=frozenset(("messenger:write",))),
                        replace(saved, avito_user_id="../123"), replace(saved, avito_user_id="9999999999999999999")):
            with self.subTest(binding=binding):
                self.binding = binding
                with self.assertRaisesRegex(avito.ProviderError, "avito_not_authorized"):
                    self.run_op(avito.LIST_CHATS)
        self.assertEqual(self.calls, [])

    def test_anonymous_dispatch_does_not_invoke_authority(self):
        with self.assertRaisesRegex(avito.ProviderError, "avito_not_authorized"):
            avito.execute("", CLIENT, avito.LIST_CHATS, {}, resolve=self.resolve, get=self.get)
        self.assertEqual(self.resolved, [])

    def test_authority_backend_failure_does_not_leak_details(self):
        def resolver(*_):
            raise RuntimeError(f"internal credential {PROVIDER_TOKEN}")

        with self.assertRaisesRegex(avito.ProviderError, "^avito_authority_unavailable$") as failure:
            self.run_op(avito.LIST_CHATS, resolve=resolver)
        self.assertTrue(failure.exception.__suppress_context__)
        self.assertEqual(self.calls, [])

    def test_arguments_cannot_select_credentials_accounts_or_mutations(self):
        for name in ("subject", "account", "user_id", "connection_id", "scope", "token", "url", "method"):
            with self.subTest(name=name), self.assertRaisesRegex(avito.ProviderError, "avito_invalid_arguments"):
                self.run_op(avito.READ_CHAT, {"chat_id": CHAT, name: "injected"})
        for operation in ("avito_send_message", "avito_mark_read", "avito_webhook", None, []):
            with self.subTest(operation=operation), self.assertRaisesRegex(avito.ProviderError, "avito_unsupported"):
                self.run_op(operation)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.resolved, [])

    def test_chat_path_and_pagination_reject_non_scalar_or_unsafe_values(self):
        for invalid in (None, ".", "..", "a/b", "a%2fb", "a\\b", "a?mode=all", "a#other", "a\n", []):
            with self.subTest(chat=invalid), self.assertRaisesRegex(avito.ProviderError, "avito_invalid_chat_id"):
                self.run_op(avito.READ_CHAT, {"chat_id": invalid})
        for argument, invalid in (("limit", 101), ("limit", 0), ("limit", True), ("offset", -1),
                                  ("offset", 1001), ("offset", "10")):
            with self.subTest(argument=argument, invalid=invalid), self.assertRaisesRegex(avito.ProviderError, "avito_invalid_"):
                self.run_op(avito.LIST_CHATS, {argument: invalid})
        self.assertEqual(self.calls, [])

    def test_foreign_or_mismatched_chat_never_fetches_messages(self):
        def unrelated(path, query, token):
            self.get(path, query, token)
            return chat("foreign-chat")

        with self.assertRaisesRegex(avito.ProviderError, "avito_chat_mismatch"):
            self.run_op(avito.READ_CHAT, {"chat_id": CHAT}, get=unrelated)
        self.assertEqual(self.calls, [(DETAIL_PATH, {})])

    def test_revocation_after_chat_details_stops_before_message_fetch(self):
        def revoke(path, query, token):
            result = self.get(path, query, token)
            self.binding = None
            return result

        with self.assertRaisesRegex(avito.ProviderError, "avito_not_authorized"):
            self.run_op(avito.READ_CHAT, {"chat_id": CHAT}, get=revoke)
        self.assertEqual(self.calls, [(DETAIL_PATH, {})])

    def test_remap_or_regrant_during_messages_cannot_release_an_old_result(self):
        saved = self.binding
        for changed in (replace(saved, generation=2), replace(saved, connection_id="other"),
                        replace(saved, avito_user_id="98765"), replace(saved, token="rotated")):
            self.binding = saved
            self.calls.clear()

            def rebind(path, query, token):
                result = self.get(path, query, token)
                if path == MESSAGES_PATH:
                    self.binding = changed
                return result

            with self.subTest(changed=changed), self.assertRaisesRegex(avito.ProviderError, "avito_authority_changed"):
                self.run_op(avito.READ_CHAT, {"chat_id": CHAT}, get=rebind)
            self.assertEqual([path for path, _ in self.calls], [DETAIL_PATH, MESSAGES_PATH])

    def test_provider_rejection_does_not_fall_through(self):
        def denied(path, query, token):
            self.get(path, query, token)
            raise avito.ProviderError("avito_http_403")

        with self.assertRaisesRegex(avito.ProviderError, "avito_http_403"):
            self.run_op(avito.READ_CHAT, {"chat_id": CHAT}, get=denied)
        self.assertEqual(self.calls, [(DETAIL_PATH, {})])

    def test_malformed_provider_data_fails_closed(self):
        for reply in ({"messages": []}, {"error": "denied"}, {"chats": [None]}, [None]):
            with self.subTest(reply=reply), self.assertRaisesRegex(avito.ProviderError, "avito_invalid_page"):
                self.run_op(avito.LIST_CHATS, get=lambda *_: reply)
        with self.assertRaisesRegex(avito.ProviderError, "avito_invalid_page"):
            self.run_op(avito.READ_CHAT, {"chat_id": CHAT, "limit": 1})


class TransportAndHomeTest(ProviderFixture):
    def test_exact_urllib_get_requests_and_no_mark_read(self):
        @contextmanager
        def open_get(request, timeout):
            path, _, query_string = request.full_url.removeprefix("https://api.avito.ru").partition("?")
            self.assertEqual(request.get_method(), "GET")
            self.assertIsNone(request.data)
            self.assertEqual(request.headers["Authorization"], "Bearer " + PROVIDER_TOKEN)
            self.assertEqual(timeout, 15)
            self.calls.append((path, query_string))
            yield HTTPResult(json.dumps(provider_result(path)).encode())

        with patch.object(avito._OPENER, "open", side_effect=open_get) as requests:
            self.run_op(avito.LIST_CHATS, {"limit": 6, "offset": 7}, get=avito._get)
            self.run_op(avito.READ_CHAT, {"chat_id": CHAT}, get=avito._get)
        self.assertEqual(requests.call_count, 3)
        self.assertEqual(self.calls, [(CHATS_PATH, "limit=6&offset=7"), (DETAIL_PATH, ""),
                                     (MESSAGES_PATH, "limit=20&offset=0")])
        self.assertTrue(any(isinstance(handler, core_mcp.NoRedirect) for handler in avito._OPENER.handlers))

    def test_http_errors_redacted_and_never_retried(self):
        for status in (302, 401, 403, 429):
            raw = HTTPResult(PROVIDER_TOKEN.encode())
            error = HTTPError("https://invalid.test/?auth=" + PROVIDER_TOKEN, status,
                              PROVIDER_TOKEN, {"Location": "https://invalid.test/"}, raw)
            with self.subTest(status=status), patch.object(avito._OPENER, "open", side_effect=error) as request:
                with self.assertRaisesRegex(avito.ProviderError, f"^avito_http_{status}$"):
                    self.run_op(avito.LIST_CHATS, get=avito._get)
                self.assertEqual(request.call_count, 1)
                self.assertTrue(raw.closed)

    def test_invalid_or_oversize_response_is_sanitized(self):
        for raw, expected in ((b"invalid-json-secret", "avito_invalid_response"),
                              (b" " * (avito.MAX_BODY + 1), "avito_response_too_large")):
            with self.subTest(expected=expected), patch.object(avito._OPENER, "open", return_value=HTTPResult(raw)):
                with self.assertRaisesRegex(avito.ProviderError, f"^{expected}$"):
                    self.run_op(avito.LIST_CHATS, get=avito._get)

    def test_existing_home_core_client_consumes_authorized_read_only_operations(self):
        endpoint = core_mcp.ENDPOINTS["public"]
        core = core_mcp.MCP(endpoint, "fixture-core-bearer")

        def mock_core(request, timeout):
            self.assertEqual(request.full_url, endpoint)
            self.assertEqual(request.headers["Authorization"], "Bearer fixture-core-bearer")
            payload = json.loads(request.data)
            if payload["method"] == "tools/list":
                ready = self.binding is not None
                result = {"tools": [{"name": name, "_meta": {
                    "luch/enabled": ready, "luch/availability": "AVAILABLE" if ready else "UNAVAILABLE",
                }} for name in sorted(avito.OPERATIONS)]}
            else:
                self.assertEqual(payload["method"], "tools/call")
                params = payload["params"]
                result = {"structuredContent": self.run_op(params["name"], params["arguments"])}
            return HTTPResult(json.dumps({"jsonrpc": "2.0", "id": payload["id"], "result": result}).encode())

        with patch.object(core_mcp.OPENER, "open", side_effect=mock_core):
            self.assertEqual(core_mcp.public_account_tools(core), sorted(avito.OPERATIONS))
            listing = core.call(avito.LIST_CHATS, {})
            read = core.call(avito.READ_CHAT, {"chat_id": listing["chats"][0]["id"]})
            self.assertEqual(read["messages"][0]["text"], "Здравствуйте!\nЕсть доставка?")
            self.binding = None
            self.assertEqual(core_mcp.public_account_tools(core), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
