from dataclasses import replace
from http.client import IncompleteRead
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from home.app import core_mcp, gmail_inbox as gmail


A, B = "account-a", "account-b"
HOME, TELEGRAM = "home", "telegram"
MAIL_A, MAIL_B = "a+approved@example.test", "b@example.test"
TOKEN_A, TOKEN_B = "fixture-provider-a", "fixture-provider-b"
THREAD = "abc123"
LIST_A = "/gmail/v1/users/a%2Bapproved%40example.test/threads"
LIST_B = "/gmail/v1/users/b%40example.test/threads"
HEADER = {"name": "Subject", "value": "Входящее сообщение"}
PRIVATE = "fixture-provider-private-body"


def item(message_id="a1", labels=("INBOX",), headers=(HEADER,), thread_id=THREAD):
    return {"id": message_id, "threadId": thread_id, "labelIds": list(labels), "snippet": PRIVATE,
            "payload": {"headers": list(headers), "body": {"data": PRIVATE}}, "raw": PRIVATE}


class HTTPResult(BytesIO):
    headers = {"Content-Type": "application/json"}


class InboxTest(unittest.TestCase):
    def setUp(self):
        self.bindings = {
            (A, HOME): gmail.Binding(A, HOME, "google-a", 1, MAIL_A, frozenset((gmail.METADATA,)), TOKEN_A),
            (B, HOME): gmail.Binding(B, HOME, "google-b", 1, MAIL_B, frozenset((gmail.METADATA,)), TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.calls = []
        self.resolved = []
        # A miswired provider in these tests must fail before touching a real mailbox.
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def provider(self, path, query, token):
        self.calls.append((path, query, token))
        if path == LIST_A and token == TOKEN_A:
            return {"threads": [{"id": THREAD, "snippet": "Тема нового сообщения", "payload": PRIVATE}],
                    "nextPageToken": "a+b/2==", "next": PRIVATE}
        if path == LIST_A + "/" + THREAD and token == TOKEN_A:
            return {"id": THREAD, "messages": [item(headers=(HEADER, {"name": "from", "value": "A <a@example.test>"},
                     {"name": "X-Extra", "value": PRIVATE})), item("a2", ("SENT",), ()),
                     item("a3", ("TRASH",)), item("a4", ("INBOX", "SPAM"))]}
        if path == LIST_B and token == TOKEN_B:
            return {}
        if path == LIST_B + "/" + THREAD and token == TOKEN_B:
            raise gmail.ProviderError("gmail_http_404")
        raise AssertionError("unexpected provider route")

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None):
        return gmail.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                             get=get or self.provider)

    def test_list_uses_inbox_label_and_opaque_pagination(self):
        page = self.call(gmail.LIST_THREADS, {"limit": 2, "page_token": "a+b/2=="})
        self.assertEqual(page, {"threads": [{"thread_id": THREAD, "snippet": "Тема нового сообщения"}],
                                "next_page_token": "a+b/2=="})
        self.assertEqual(self.calls, [(LIST_A, [("labelIds", "INBOX"), ("includeSpamTrash", "false"),
                                              ("maxResults", 2), ("fields", "nextPageToken,threads(id,snippet)"),
                                              ("pageToken", "a+b/2==")], TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, gmail.LIST_THREADS)] * 2)

    def test_empty_inbox_omits_default_provider_list(self):
        self.assertEqual(self.call(gmail.LIST_THREADS, {}, subject=B), {"threads": [], "next_page_token": None})

    def test_read_selected_thread_only_projects_safe_headers(self):
        thread = self.call(gmail.READ_THREAD, {"thread_id": THREAD})
        self.assertEqual(thread, {"thread_id": THREAD, "messages": [
            {"message_id": "a1", "from": "A <a@example.test>", "subject": HEADER["value"], "date": None},
            {"message_id": "a2", "from": None, "subject": None, "date": None},
        ]})
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn(TOKEN_A, repr(self.bindings[A, HOME]))
        self.assertNotIn(PRIVATE, json.dumps(thread))
        self.assertEqual(self.resolved, [(A, HOME, gmail.READ_THREAD)] * 2)

    def test_foreign_account_cannot_read_the_selected_thread(self):
        chosen = self.call(gmail.LIST_THREADS, {})["threads"][0]["thread_id"]
        with self.assertRaisesRegex(gmail.ProviderError, "^gmail_http_404$"):
            self.call(gmail.READ_THREAD, {"thread_id": chosen}, subject=B)
        self.assertEqual([(path, token) for path, _, token in self.calls],
                         [(LIST_A, TOKEN_A), (LIST_B + "/" + THREAD, TOKEN_B)])

    def test_revoked_scope_wrong_subject_or_wrong_client_never_contacts_provider(self):
        binding = self.bindings[A, HOME]
        for invalid in (None, replace(binding, subject=B), replace(binding, client=TELEGRAM),
                        replace(binding, generation=True), replace(binding, connection_id=""),
                        replace(binding, scopes=frozenset(("https://www.googleapis.com/auth/gmail.send",))),
                        replace(binding, token="invalid\r\nheader"), replace(binding, mailbox="https://other.invalid")):
            with self.subTest(binding=invalid), self.assertRaisesRegex(gmail.ProviderError, "^gmail_not_authorized$"):
                self.call(gmail.LIST_THREADS, {}, resolve=lambda *_: invalid)
        self.assertEqual(self.calls, [])

    def test_grant_revoke_during_list_and_thread_get_discards_bytes(self):
        binding = self.bindings[A, HOME]

        def revoke(path, query, token):
            result = self.provider(path, query, token)
            del self.bindings[A, HOME]
            return result

        for operation, args in ((gmail.LIST_THREADS, {}), (gmail.READ_THREAD, {"thread_id": THREAD})):
            self.bindings[A, HOME] = binding
            with self.subTest(operation=operation), self.assertRaisesRegex(gmail.ProviderError, "^gmail_not_authorized$"):
                self.call(operation, args, get=revoke)
        self.assertEqual(len(self.calls), 2)
        self.assertIn((A, TELEGRAM), self.bindings)

    def test_same_subject_new_connection_or_generation_during_get_discards_bytes(self):
        original = self.bindings[A, HOME]
        for replacement in (replace(original, generation=2), replace(original, token="rotated"),
                            replace(original, mailbox=MAIL_B, token=TOKEN_B, connection_id="google-b")):
            self.bindings[A, HOME] = original

            def rebind(path, query, token):
                result = self.provider(path, query, token)
                self.bindings[A, HOME] = replacement
                return result

            with self.subTest(binding=replacement), self.assertRaisesRegex(gmail.ProviderError, "^gmail_authority_changed$"):
                self.call(gmail.READ_THREAD, {"thread_id": THREAD}, get=rebind)
        self.assertEqual([token for _, _, token in self.calls], [TOKEN_A] * 3)

    def test_operations_accept_only_their_documented_inputs(self):
        args_cases = (("gmail_send", {}), (gmail.LIST_THREADS, {"q": "is:unread"}),
                      (gmail.LIST_THREADS, {"limit": True}), (gmail.LIST_THREADS, {"limit": 501}),
                      (gmail.LIST_THREADS, {"page_token": "unsafe\r\n"}), (gmail.LIST_THREADS, {"mailbox": MAIL_B}),
                      (gmail.READ_THREAD, {"thread_id": "../other"}), (gmail.READ_THREAD, {"thread_id": ".."}),
                      (gmail.READ_THREAD, {"thread_id": THREAD, "token": TOKEN_B}))
        for operation, args in args_cases:
            with self.subTest(operation=operation, args=args), self.assertRaises(gmail.ProviderError):
                self.call(operation, args)
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_foreign_thread_response_and_archived_thread_fail_closed(self):
        for data, error in (({"id": "another", "messages": [item()]}, "gmail_invalid_thread"),
                            ({"id": THREAD, "messages": [item(thread_id="another")]}, "gmail_invalid_thread"),
                            ({"id": THREAD, "messages": [item(labels=("SENT",))]}, "gmail_thread_not_in_inbox"),
                            ({"id": THREAD, "messages": [item(labels=("INBOX", "TRASH"))]}, "gmail_thread_not_in_inbox")):
            with self.subTest(error=error), self.assertRaisesRegex(gmail.ProviderError, f"^{error}$"):
                self.call(gmail.READ_THREAD, {"thread_id": THREAD}, get=lambda *_: data)

    def test_provider_error_envelope_and_malformed_page_are_not_relayed(self):
        for response, error in (({"error": {"message": PRIVATE}}, "gmail_invalid_response"),
                                ({"threads": [None]}, "gmail_invalid_page"),
                                ({"threads": [{"id": THREAD}], "nextPageToken": 99}, "gmail_invalid_page_token")):
            with self.subTest(error=error), self.assertRaisesRegex(gmail.ProviderError, f"^{error}$"):
                self.call(gmail.LIST_THREADS, {}, get=lambda *_: response)

    def test_urllib_requests_match_googles_two_get_contracts(self):
        requests = []

        def open_get(request, timeout):
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            self.assertEqual(timeout, 15)
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc), ("https", "gmail.googleapis.com"))
            requests.append((url.path, parse_qs(url.query)))
            return HTTPResult(json.dumps(self.provider(url.path, [], TOKEN_A)).encode())

        with patch.object(gmail._OPENER, "open", side_effect=open_get):
            self.call(gmail.LIST_THREADS, {"limit": 2, "page_token": "a+b/2=="}, get=gmail._get)
            self.call(gmail.READ_THREAD, {"thread_id": THREAD}, get=gmail._get)
        self.assertEqual(requests, [
            (LIST_A, {"labelIds": ["INBOX"], "includeSpamTrash": ["false"], "maxResults": ["2"],
                      "fields": ["nextPageToken,threads(id,snippet)"], "pageToken": ["a+b/2=="]}),
            (LIST_A + "/" + THREAD, {"format": ["metadata"], "metadataHeaders": ["From", "Subject", "Date"],
                                     "fields": ["id,messages(id,threadId,labelIds,payload(headers))"]}),
        ])
        self.assertTrue(any(isinstance(handler, core_mcp.NoRedirect) for handler in gmail._OPENER.handlers))

    def test_provider_429_403_and_redirect_are_sanitized_without_retry(self):
        for status in (302, 401, 403, 429):
            raw = HTTPResult(PRIVATE.encode())
            error = HTTPError("https://invalid.test", status, PRIVATE, {"Location": "https://invalid.test/"}, raw)
            with self.subTest(status=status), patch.object(gmail._OPENER, "open", side_effect=error) as opened:
                with self.assertRaisesRegex(gmail.ProviderError, f"^gmail_http_{status}$"):
                    self.call(gmail.LIST_THREADS, {}, get=gmail._get)
                opened.assert_called_once()
                self.assertTrue(raw.closed)

    def test_invalid_json_and_truncated_body_do_not_leak_the_response(self):
        with patch.object(gmail._OPENER, "open", side_effect=IncompleteRead(PRIVATE.encode())):
            with self.assertRaisesRegex(gmail.ProviderError, "^gmail_transport_error$"):
                self.call(gmail.LIST_THREADS, {}, get=gmail._get)
        for data, error in ((PRIVATE.encode(), "gmail_invalid_response"),
                            (b" " * (gmail.MAX_BODY + 1), "gmail_response_too_large")):
            with self.subTest(error=error), patch.object(gmail._OPENER, "open", return_value=HTTPResult(data)):
                with self.assertRaisesRegex(gmail.ProviderError, f"^{error}$"):
                    self.call(gmail.LIST_THREADS, {}, get=gmail._get)

    def test_existing_core_client_sees_same_results_for_independently_authorized_surfaces(self):
        endpoint = core_mcp.ENDPOINTS["public"]
        home, telegram = (core_mcp.MCP(endpoint, bearer) for bearer in ("fixture-home", "fixture-telegram"))
        metadata_operations = sorted((gmail.LIST_THREADS, gmail.READ_THREAD))

        def core_open(request, timeout):
            self.assertEqual(request.full_url, endpoint)
            caller = {"Bearer fixture-home": HOME, "Bearer fixture-telegram": TELEGRAM}[request.get_header("Authorization")]
            rpc = json.loads(request.data)
            if rpc["method"] == "tools/list":
                available = (A, caller) in self.bindings
                result = {"tools": [{"name": name, "_meta": {"luch/enabled": available,
                    "luch/availability": "AVAILABLE" if available else "UNAVAILABLE"}} for name in metadata_operations]}
            else:
                self.assertEqual(rpc["method"], "tools/call")
                params = rpc["params"]
                try:
                    content = self.call(params["name"], params["arguments"], client=caller)
                    result = {"structuredContent": content}
                except gmail.ProviderError:
                    result = {"isError": True}
            return HTTPResult(json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": result}).encode())

        with patch.object(core_mcp.OPENER, "open", side_effect=core_open):
            self.assertEqual(core_mcp.public_account_tools(home), metadata_operations)
            self.assertEqual(core_mcp.public_account_tools(telegram), metadata_operations)
            selected = home.call(gmail.LIST_THREADS, {})["threads"][0]["thread_id"]
            self.assertEqual(home.call(gmail.READ_THREAD, {"thread_id": selected}),
                             telegram.call(gmail.READ_THREAD, {"thread_id": selected}))
            del self.bindings[A, TELEGRAM]
            self.assertEqual(core_mcp.public_account_tools(telegram), [])
            self.assertEqual(core_mcp.public_account_tools(home), metadata_operations)
            with self.assertRaisesRegex(core_mcp.LinkError, "^core_tool_error$"):
                telegram.call(gmail.READ_THREAD, {"thread_id": selected})
        self.assertEqual(len(self.calls), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
