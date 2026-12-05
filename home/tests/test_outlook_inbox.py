from dataclasses import replace
from datetime import datetime
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from home.app import core_mcp, outlook_inbox as outlook, unified_inbox as inbox


A, B = "account-a", "account-b"
HOME, TELEGRAM = "home", "telegram"
FOLDER_A, FOLDER_B = "Fixture_Inbox-A=", "Fixture_Inbox-B="
TOKEN_A, TOKEN_B = "synthetic-graph-token-a", "synthetic-graph-token-b"
MESSAGE = "Fixture_Message-1="
MEMBER = outlook.MESSAGES_PATH + "/" + quote(MESSAGE, safe="")
NOW = 1_800_000_000
SECRET = "fixture-provider-hidden-field"
LIST_QUERY = {"$top": 2, "$select": outlook.LIST_FIELDS, "$orderby": outlook.ORDER}


def link(**kwargs):
    return outlook.ORIGIN + outlook.MESSAGES_PATH + "?" + urlencode({**LIST_QUERY, **kwargs})


def row(**overrides):
    return {"id": MESSAGE, "conversationId": "Fixture-Conversation", "parentFolderId": FOLDER_A,
            "subject": "Вопрос", "from": {"emailAddress": {"address": "sender@example.test", "name": "Покупатель"}},
            "receivedDateTime": "2026-12-05T10:00:00Z", "bodyPreview": "Текст контакта",
            "isRead": False, "hasAttachments": True, "body": {"contentType": "text", "content": "Привет\nКак дела?"},
            "webLink": SECRET, "attachments": [{"contentBytes": SECRET}], **overrides}


class HTTPResult(BytesIO):
    headers = {"Content-Type": "application/json"}


class OutlookTest(unittest.TestCase):
    def setUp(self):
        scopes = frozenset((outlook.MAIL_READ,))
        self.bindings = {
            (A, HOME): outlook.Binding(A, HOME, "graph-a", 1, FOLDER_A, scopes, True, NOW + 60, TOKEN_A),
            (B, HOME): outlook.Binding(B, HOME, "graph-b", 1, FOLDER_B, scopes, True, NOW + 60, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.page = {"value": [row()], "@odata.nextLink": link(**{"$skip": "30"})}
        self.next_page = {"value": []}
        self.detail = row()
        self.calls = []
        self.resolved = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def reference(self, binding=None):
        binding = binding or self.bindings[A, HOME]
        return {"provider": "outlook", "id": MESSAGE,
                "connection": inbox._connection_ref(binding, "outlook", binding.inbox_folder_id)}

    def provider(self, url, token, prefer):
        self.calls.append((url, token, prefer))
        parts = urlsplit(url)
        if parts.path == outlook.FOLDER_PATH:
            return {"id": {TOKEN_A: FOLDER_A, TOKEN_B: FOLDER_B}[token], "displayName": "Входящие"}
        if parts.path == outlook.MESSAGES_PATH and token == TOKEN_A:
            query = parse_qs(parts.query)
            return self.next_page if "$skip" in query or "$skiptoken" in query else self.page
        if parts.path == MEMBER and token == TOKEN_A:
            return self.detail
        raise AssertionError("unexpected Graph path or token")

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None, now=lambda: NOW):
        return outlook.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                               get=get or self.provider, now=now)

    def test_inbox_list_proves_actual_mailbox_and_reuses_bound_reference_and_cursor(self):
        result = self.call(outlook.LIST_MESSAGES, {"limit": 2})
        self.assertEqual(result, {"provider": "outlook", "status": "ok", "messages": [{
            "id": MESSAGE, "message_ref": self.reference(), "sender_id": "sender@example.test", "sender_name": "Покупатель",
            "created_at": int(datetime.fromisoformat("2026-12-05T10:00:00+00:00").timestamp()),
            "type": "email", "direction": None, "conversation_id": "Fixture-Conversation", "subject": "Вопрос",
            "preview": "Текст контакта", "is_read": False, "has_attachments": True,
        }], "next_cursor": inbox._next_cursor(self.page["@odata.nextLink"], self.reference()["connection"])})
        self.assertNotIn(SECRET, json.dumps(result))
        self.assertEqual(self.calls, [(outlook.ORIGIN + outlook.FOLDER_PATH + "?%24select=id", TOKEN_A, None),
                                     (link(), TOKEN_A, outlook.IMMUTABLE_ID)])
        self.assertEqual(self.resolved, [(A, HOME, outlook.LIST_MESSAGES)] * 5)

    def test_graph_next_link_keeps_opaque_token_and_original_url(self):
        fields = ",".join(reversed(outlook.LIST_FIELDS.split(",")))
        next_link = link(**{"$skiptoken": "opaque+abc/==", "$select": fields})
        self.page["@odata.nextLink"] = next_link
        cursor = self.call(outlook.LIST_MESSAGES, {"limit": 2})["next_cursor"]
        result = self.call(outlook.LIST_MESSAGES, {"cursor": cursor})
        self.assertEqual(result, {"provider": "outlook", "status": "ok", "messages": [], "next_cursor": None})
        self.assertEqual(self.calls[-1], (next_link, TOKEN_A, outlook.IMMUTABLE_ID))
        self.assertEqual(len(self.calls), 4)

    def test_cursor_cannot_forward_bearer_to_other_origin_path_or_query(self):
        valid = link(**{"$skip": "4"})
        attacks = (valid.replace("graph.microsoft.com", "attacker.invalid"),
                   valid.replace("graph.microsoft.com", "graph.microsoft.com@attacker.invalid"),
                   valid.replace("https://", "http://"), valid + "#fragment", valid + "&access_token=other",
                   valid.replace("/inbox/", "/sentitems/"), valid.replace("/inbox/", "/inbox/../"),
                   valid.replace("%24top=2", "%24top=51"), valid + "&%24top=1",
                   link(**{"$skip": "4", "$select": "body"}), link(**{"$skiptoken": "%0d" + "\n"}),
                   valid.replace("%24skip=4", "%24skip=foreign"), valid + "&%24expand=attachments")
        for bad in attacks:
            with self.subTest(cursor=bad), self.assertRaisesRegex(outlook.ProviderError, "^outlook_invalid_cursor$"):
                self.call(outlook.LIST_MESSAGES, {"cursor": {"position": bad, "connection": self.reference()["connection"]}})
        self.assertEqual(self.calls, [])
        self.assertEqual(self.resolved, [])

    def test_mutated_or_server_malformed_continuation_does_not_invent_last_page(self):
        cursor = {"connection": self.reference()["connection"], "position": link(**{"$skip": "4"})}
        with self.assertRaisesRegex(outlook.ProviderError, "^outlook_cursor_limit_changed$"):
            self.call(outlook.LIST_MESSAGES, {"limit": 3, "cursor": cursor})
        self.assertEqual(self.calls, [])
        self.page["@odata.nextLink"] = link(**{"$skip": "4", "$top": 3})
        with self.assertRaisesRegex(outlook.ProviderError, "^outlook_cursor_limit_changed$"):
            self.call(outlook.LIST_MESSAGES, {"limit": 2})

    def test_wrong_account_client_or_generation_cannot_reuse_cursor_or_message_ref(self):
        ref = self.reference()
        cursor = {"connection": ref["connection"], "position": link(**{"$skip": "4"})}
        with self.assertRaisesRegex(outlook.ProviderError, "^outlook_stale_message_ref$"):
            self.call(outlook.READ_MESSAGE, {"message": ref}, subject=B)
        with self.assertRaisesRegex(outlook.ProviderError, "^outlook_stale_message_ref$"):
            self.call(outlook.READ_MESSAGE, {"message": ref}, client=TELEGRAM)
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], generation=2)
        with self.assertRaisesRegex(outlook.ProviderError, "^outlook_stale_cursor$"):
            self.call(outlook.LIST_MESSAGES, {"cursor": cursor})
        self.assertEqual(self.calls, [])

    def test_same_binding_with_wrong_graph_token_fails_mailbox_proof(self):
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], token=TOKEN_B)
        with self.assertRaisesRegex(outlook.ProviderError, "^outlook_account_mismatch$"):
            self.call(outlook.LIST_MESSAGES, {})
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(urlsplit(self.calls[0][0]).path, outlook.FOLDER_PATH)

    def test_selected_message_is_plain_bounded_and_preserves_read_state(self):
        self.detail = row(body={"contentType": "text", "content": "🙂文abc"})
        data = self.call(outlook.READ_MESSAGE, {"message": self.reference(), "max_chars": 3})["message"]
        self.assertEqual(data["text"], "🙂文a")
        self.assertTrue(data["truncated"])
        self.assertFalse(data["is_read"])
        self.assertTrue(data["has_attachments"])
        self.assertNotIn(SECRET, json.dumps(data))
        self.assertEqual(self.calls[-1][2], outlook.TEXT_BODY)
        self.assertEqual(urlsplit(self.calls[-1][0]).path, MEMBER)

    def test_message_outside_inbox_wrong_id_or_html_body_is_denied(self):
        for data, error in ((row(parentFolderId="moved-folder"), "outlook_message_outside_inbox"),
                            (row(id="different-id"), "outlook_message_mismatch"),
                            (row(body={"contentType": "html", "content": SECRET}), "outlook_text_body_unavailable")):
            self.detail = data
            with self.subTest(error=error), self.assertRaisesRegex(outlook.ProviderError, f"^{error}$"):
                self.call(outlook.READ_MESSAGE, {"message": self.reference()})

    def test_provider_page_is_bounded_and_invalid_envelopes_remain_errors(self):
        for page, limit, error in (({"value": [row(), row()]}, 2, "outlook_duplicate_message"),
                                   ({"value": [row(), row(id="another")]}, 1, "outlook_invalid_page"),
                                   ({"value": [row(parentFolderId=FOLDER_B)]}, 2, "outlook_message_outside_inbox"),
                                   ({"error": {"message": SECRET}}, 2, "outlook_invalid_response")):
            self.page = page
            with self.subTest(error=error), self.assertRaisesRegex(outlook.ProviderError, f"^{error}$"):
                self.call(outlook.LIST_MESSAGES, {"limit": limit})

    def test_revocation_during_each_get_discards_list_or_selected_message(self):
        original = self.bindings[A, HOME]
        for operation, args in ((outlook.LIST_MESSAGES, {"limit": 2}), (outlook.READ_MESSAGE, {"message": self.reference()})):
            for stop in (1, 2):
                self.calls.clear()
                self.bindings[A, HOME] = original

                def revoke(*parameters):
                    result = self.provider(*parameters)
                    if len(self.calls) == stop:
                        del self.bindings[A, HOME]
                    return result

                with self.subTest(operation=operation, stop=stop), self.assertRaisesRegex(
                        outlook.ProviderError, "^outlook_not_authorized$"):
                    self.call(operation, args, get=revoke)
                self.assertEqual(len(self.calls), stop)

    def test_rebound_generation_after_get_discards_response(self):
        original = self.bindings[A, HOME]

        def rebind(*parameters):
            result = self.provider(*parameters)
            if len(self.calls) == 2:
                self.bindings[A, HOME] = replace(original, generation=2, inbox_folder_id=FOLDER_B, token=TOKEN_B)
            return result

        with self.assertRaisesRegex(outlook.ProviderError, "^outlook_authority_changed$"):
            self.call(outlook.READ_MESSAGE, {"message": self.reference()}, get=rebind)
        self.assertEqual(len(self.calls), 2)

    def test_expired_binding_before_and_after_get_returns_explicit_error(self):
        with self.assertRaisesRegex(outlook.ProviderError, "^outlook_binding_expired$"):
            self.call(outlook.LIST_MESSAGES, {}, now=lambda: NOW + 60)
        self.assertEqual(self.calls, [])
        times = iter((NOW, NOW, NOW + 60))
        with self.assertRaisesRegex(outlook.ProviderError, "^outlook_binding_expired$"):
            self.call(outlook.LIST_MESSAGES, {}, now=lambda: next(times))
        self.assertEqual(len(self.calls), 1)

    def test_requires_delegated_mail_read_and_never_takes_caller_urls_or_send(self):
        original = self.bindings[A, HOME]
        for bad in (None, replace(original, subject=B), replace(original, client=TELEGRAM), replace(original, delegated=False),
                    replace(original, scopes=frozenset(("Mail.ReadBasic",))), replace(original, inbox_folder_id="tab/no")):
            with self.subTest(binding=bad), self.assertRaisesRegex(outlook.ProviderError, "^outlook_not_authorized$"):
                self.call(outlook.LIST_MESSAGES, {}, resolve=lambda *_: bad)
        for operation, args in (("outlook_send", {}), (outlook.LIST_MESSAGES, {"url": "https://bad.example"}),
                                (outlook.READ_MESSAGE, {"message": {**self.reference(), "id": "../other"}}),
                                (outlook.READ_MESSAGE, {"message": self.reference(), "max_chars": outlook.MAX_TEXT + 1})):
            with self.subTest(args=args), self.assertRaises(outlook.ProviderError):
                self.call(operation, args)
        self.assertEqual(self.calls, [])

    def test_graph_429_keeps_numeric_retry_after_and_401_is_auth_error_without_retry(self):
        for status, headers, code, delay in ((429, {"Retry-After": "12"}, "outlook_throttled", 12),
                                             (429, {}, "outlook_throttled", None),
                                             (401, {}, "outlook_provider_auth_required", None),
                                             (403, {}, "outlook_provider_access_denied", None),
                                             (302, {"Location": "https://invalid.test"}, "outlook_http_302", None)):
            body = HTTPResult(SECRET.encode())
            error = HTTPError("https://invalid.test", status, SECRET, headers, body)
            with self.subTest(status=status), patch.object(outlook._OPENER, "open", side_effect=error) as opened:
                with self.assertRaisesRegex(outlook.ProviderError, f"^{code}$") as caught:
                    self.call(outlook.LIST_MESSAGES, {}, get=outlook._get)
                self.assertEqual(caught.exception.retry_after_seconds, delay)
                opened.assert_called_once()
                self.assertTrue(body.closed)

    def test_exact_urllib_get_routes_and_response_byte_bound(self):
        requests = []

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc), ("https", "graph.microsoft.com"))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            self.assertEqual(timeout, 10)
            prefer = request.get_header("Prefer")
            requests.append((url.path, parse_qs(url.query), prefer))
            return HTTPResult(json.dumps(self.provider(request.full_url, TOKEN_A, prefer)).encode())

        with patch.object(outlook._OPENER, "open", side_effect=open_get):
            self.call(outlook.LIST_MESSAGES, {"limit": 2}, get=outlook._get)
            self.call(outlook.READ_MESSAGE, {"message": self.reference()}, get=outlook._get)
        self.assertEqual(requests[0], (outlook.FOLDER_PATH, {"$select": ["id"]}, None))
        self.assertEqual(requests[1], (outlook.MESSAGES_PATH, {"$top": ["2"], "$select": [outlook.LIST_FIELDS],
                                                             "$orderby": [outlook.ORDER]}, outlook.IMMUTABLE_ID))
        self.assertEqual(requests[3], (MEMBER, {"$select": [outlook.LIST_FIELDS + ",body"]}, outlook.TEXT_BODY))
        self.assertTrue(any(isinstance(handler, core_mcp.NoRedirect) for handler in outlook._OPENER.handlers))
        with patch.object(outlook._OPENER, "open", return_value=HTTPResult(b" " * (outlook.MAX_BODY + 1))):
            with self.assertRaisesRegex(outlook.ProviderError, "^outlook_response_too_large$"):
                self.call(outlook.LIST_MESSAGES, {}, get=outlook._get)

    def test_core_client_contract_preserves_client_refs_and_revocation(self):
        endpoint = core_mcp.ENDPOINTS["public"]
        home, telegram = (core_mcp.MCP(endpoint, bearer) for bearer in ("fixture-home", "fixture-tg"))

        def core_open(request, timeout):
            self.assertEqual(request.full_url, endpoint)
            client = {"Bearer fixture-home": HOME, "Bearer fixture-tg": TELEGRAM}[request.get_header("Authorization")]
            rpc = json.loads(request.data)
            if rpc["method"] == "tools/list":
                available = (A, client) in self.bindings
                result = {"tools": [{"name": name, "_meta": {"luch/enabled": available,
                    "luch/availability": "AVAILABLE" if available else "UNAVAILABLE"}} for name in sorted(outlook.OPERATIONS)]}
            else:
                self.assertEqual(rpc["method"], "tools/call")
                tool = rpc["params"]
                try:
                    result = {"structuredContent": self.call(tool["name"], tool["arguments"], client=client)}
                except outlook.ProviderError:
                    result = {"isError": True}
            return HTTPResult(json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": result}).encode())

        with patch.object(core_mcp.OPENER, "open", side_effect=core_open):
            self.assertEqual(core_mcp.public_account_tools(home), sorted(outlook.OPERATIONS))
            home_ref, tg_ref = [client.call(outlook.LIST_MESSAGES, {"limit": 2})["messages"][0]["message_ref"]
                                for client in (home, telegram)]
            self.assertNotEqual(home_ref["connection"], tg_ref["connection"])
            self.assertEqual(home.call(outlook.READ_MESSAGE, {"message": home_ref})["message"]["text"],
                             telegram.call(outlook.READ_MESSAGE, {"message": tg_ref})["message"]["text"])
            del self.bindings[A, TELEGRAM]
            self.assertEqual(core_mcp.public_account_tools(telegram), [])
            self.assertEqual(core_mcp.public_account_tools(home), sorted(outlook.OPERATIONS))
            with self.assertRaisesRegex(core_mcp.LinkError, "^core_tool_error$"):
                telegram.call(outlook.READ_MESSAGE, {"message": tg_ref})
        self.assertEqual(len(self.calls), 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
