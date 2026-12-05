from dataclasses import replace
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from home.app import core_mcp, google_docs_read as docs, google_drive_metadata as drive


A, B = "account-a", "account-b"
HOME, TELEGRAM = "home", "telegram"
PERMISSION_A, PERMISSION_B = "test-drive-owner-a", "test-drive-owner-b"
TOKEN_A, TOKEN_B = "synthetic-google-token-a", "synthetic-google-token-b"
DOCUMENT = "synthetic_Doc-1"
DOC_PATH = "/v1/documents/" + DOCUMENT
DRIVE_PATH = drive.FILES_PATH + "/" + DOCUMENT
PRIVATE = "fixture-provider-ignored-field"
ARGS = {"document_id": DOCUMENT}


def owned(owner=PERMISSION_A, **overrides):
    return {"id": DOCUMENT, "name": "Документ", "mimeType": docs.DOCUMENT_MIME, "ownedByMe": True,
            "shared": False, "trashed": False, "owners": [{"permissionId": owner}], **overrides}


def paragraph(*runs):
    return {"paragraph": {"elements": [{"textRun": {"content": run, "textStyle": {"link": {"url": PRIVATE}}}}
                                        for run in runs] + [{"inlineObjectElement": {"inlineObjectId": PRIVATE}}]}}


def table(*cells):
    return {"table": {"tableRows": [{"tableCells": [{"content": cell} for cell in cells]}]}}


def tab(tab_id, title, content=(), children=()):
    return {"tabProperties": {"tabId": tab_id, "title": title}, "childTabs": list(children),
            "documentTab": {"body": {"content": list(content)}, "headers": {"ignored": PRIVATE}}}


def document(*tabs):
    return {"documentId": DOCUMENT, "title": "Документ", "tabs": list(tabs), "revisionId": PRIVATE}


class HTTPResult(BytesIO):
    headers = {"Content-Type": "application/json"}


class DocsTest(unittest.TestCase):
    def setUp(self):
        scopes = frozenset((drive.METADATA_SCOPE, docs.DOCS_SCOPE))
        self.bindings = {
            (A, HOME): drive.Binding(A, HOME, "google-a", 1, PERMISSION_A, scopes, TOKEN_A),
            (B, HOME): drive.Binding(B, HOME, "google-b", 1, PERMISSION_B, scopes, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.file = owned()
        grandchild = tab("leaf", "Вложенный", [paragraph("Внук\n")])
        child = tab("child", "Дочерний", [paragraph("Дочерний\n")], [grandchild])
        self.response = document(
            tab("top", "Главный", [paragraph("Привет", "!\n"),
                table([paragraph("Ячейка\n"), table([paragraph("Вложенная таблица\n")])], [paragraph("Вторая\n")]),
                {"tableOfContents": {"content": [paragraph("Оглавление\n")]}}, {"sectionBreak": {}}], [child]),
            tab("end", "Последний", [paragraph("Конец\n")]),
        )
        self.calls = []
        self.resolved = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def drive_get(self, path, query, token):
        self.calls.append((path, query, token))
        if path == drive.ABOUT_PATH:
            return {"user": {"permissionId": {TOKEN_A: PERMISSION_A, TOKEN_B: PERMISSION_B}[token]}}
        if path == DRIVE_PATH:
            return self.file if token == TOKEN_A else owned(ownedByMe=False, shared=True)
        raise AssertionError("unexpected Drive path")

    def docs_get(self, path, query, token):
        self.calls.append((path, query, token))
        self.assertEqual((path, token), (DOC_PATH, TOKEN_A))
        return self.response

    def call(self, args=ARGS, *, subject=A, client=HOME, operation=docs.READ_DOCUMENT, get=None, drive_get=None, resolve=None):
        return docs.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                            get=get or self.docs_get, drive_get=drive_get or self.drive_get)

    def test_selected_doc_uses_drive_proof_and_extracts_ordered_body_and_nested_tabs(self):
        result = self.call()
        self.assertEqual(result, {"document_id": DOCUMENT, "title": "Документ", "truncated": False, "tabs": [
            {"tab_id": "top", "parent_tab_id": None, "title": "Главный", "truncated": False,
             "text": "Привет!\nЯчейка\nВложенная таблица\nВторая\nОглавление\n"},
            {"tab_id": "child", "parent_tab_id": "top", "title": "Дочерний", "truncated": False, "text": "Дочерний\n"},
            {"tab_id": "leaf", "parent_tab_id": "child", "title": "Вложенный", "truncated": False, "text": "Внук\n"},
            {"tab_id": "end", "parent_tab_id": None, "title": "Последний", "truncated": False, "text": "Конец\n"},
        ]})
        self.assertNotIn(PRIVATE, json.dumps(result))
        self.assertEqual([path for path, _, _ in self.calls], [drive.ABOUT_PATH, DRIVE_PATH, DOC_PATH, drive.ABOUT_PATH, DRIVE_PATH])
        self.assertEqual([token for _, _, token in self.calls], [TOKEN_A] * 5)
        self.assertEqual(self.resolved, [(A, HOME, docs.READ_DOCUMENT)] * 11)

    def test_text_budget_is_shared_across_tabs_and_multibyte_text_is_intact(self):
        self.response = document(tab("one", "One", [paragraph("Жα")], [tab("two", "Two", [paragraph("🙂文x")])]),
                                 tab("three", "Three", [paragraph("last")]))
        result = self.call({**ARGS, "max_chars": 4})
        self.assertTrue(result["truncated"])
        self.assertEqual([(row["text"], row["truncated"]) for row in result["tabs"]],
                         [("Жα", False), ("🙂文", True), ("", True)])
        self.assertEqual(len("".join(row["text"] for row in result["tabs"])), 4)

    def test_exact_text_bound_with_empty_tail_is_not_truncated(self):
        self.response = document(tab("one", "One", [paragraph("x" * docs.MAX_TEXT, "")]), tab("empty", "Empty"))
        result = self.call({**ARGS, "max_chars": docs.MAX_TEXT})
        self.assertFalse(result["truncated"])
        self.assertEqual([len(row["text"]) for row in result["tabs"]], [docs.MAX_TEXT, 0])

    def test_tab_metadata_limit_marks_omitted_tabs(self):
        self.response = document(*[tab(f"tab-{index}", f"Tab {index}") for index in range(docs.MAX_TABS + 1)])
        result = self.call()
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["tabs"]), docs.MAX_TABS)
        self.assertEqual(result["tabs"][-1]["tab_id"], f"tab-{docs.MAX_TABS - 1}")

    def test_foreign_account_wrong_token_and_wrong_mime_stop_before_docs(self):
        with self.assertRaisesRegex(docs.ProviderError, "^docs_ownership_unavailable$"):
            self.call(subject=B)
        self.assertEqual([(path, token) for path, _, token in self.calls], [(drive.ABOUT_PATH, TOKEN_B), (DRIVE_PATH, TOKEN_B)])
        original = self.bindings[A, HOME]
        self.bindings[A, HOME] = replace(original, token=TOKEN_B)
        self.calls.clear()
        with self.assertRaisesRegex(docs.ProviderError, "^docs_ownership_unavailable$"):
            self.call()
        self.assertEqual(len(self.calls), 1)
        self.bindings[A, HOME] = original
        self.file = owned(mimeType="application/vnd.google-apps.shortcut")
        self.calls.clear()
        with self.assertRaisesRegex(docs.ProviderError, "^docs_not_native_document$"):
            self.call()
        self.assertEqual([path for path, _, _ in self.calls], [drive.ABOUT_PATH, DRIVE_PATH])

    def test_revocation_during_any_of_five_gets_discards_result(self):
        original = self.bindings[A, HOME]
        for stop_at in range(1, 6):
            self.calls.clear()
            self.bindings[A, HOME] = original

            def revoke(get):
                def request(*parameters):
                    result = get(*parameters)
                    if len(self.calls) == stop_at:
                        del self.bindings[A, HOME]
                    return result
                return request

            with self.subTest(stop=stop_at), self.assertRaisesRegex(docs.ProviderError, "^docs_(?:not_authorized|ownership_unavailable)$"):
                self.call(get=revoke(self.docs_get), drive_get=revoke(self.drive_get))
            self.assertEqual(len(self.calls), stop_at)
        self.assertIn((A, TELEGRAM), self.bindings)

    def test_owner_change_or_sharing_during_docs_get_discards_captured_result(self):
        for after in (owned(PERMISSION_B, ownedByMe=False, shared=True), owned(shared=True)):
            self.file = owned()
            self.calls.clear()

            def transfer(*parameters):
                response = self.docs_get(*parameters)
                self.file = after
                return response

            with self.subTest(file=after), self.assertRaisesRegex(docs.ProviderError, "^docs_ownership_unavailable$"):
                self.call(get=transfer)
            self.assertEqual([path for path, _, _ in self.calls[-2:]], [drive.ABOUT_PATH, DRIVE_PATH])
            self.assertEqual(len(self.calls), 5)

    def test_postcheck_requires_the_native_document_mime(self):
        def reclassified(*parameters):
            response = self.docs_get(*parameters)
            self.file = owned(mimeType="application/vnd.google-apps.spreadsheet")
            return response

        with self.assertRaisesRegex(docs.ProviderError, "^docs_not_native_document$"):
            self.call(get=reclassified)
        self.assertEqual([path for path, _, _ in self.calls[-2:]], [drive.ABOUT_PATH, DRIVE_PATH])

    def test_rebound_generation_after_docs_get_fails_before_postcheck(self):
        original = self.bindings[A, HOME]

        def rebind(*parameters):
            response = self.docs_get(*parameters)
            self.bindings[A, HOME] = replace(original, generation=2, drive_permission_id=PERMISSION_B, token=TOKEN_B)
            return response

        with self.assertRaisesRegex(docs.ProviderError, "^docs_authority_changed$"):
            self.call(get=rebind)
        self.assertEqual(len(self.calls), 3)

    def test_missing_either_scope_wrong_subject_or_wrong_client_fails_before_provider(self):
        original = self.bindings[A, HOME]
        for invalid in (None, replace(original, subject=B), replace(original, client=TELEGRAM),
                        replace(original, scopes=frozenset((docs.DOCS_SCOPE,))),
                        replace(original, scopes=frozenset((drive.METADATA_SCOPE,)))):
            with self.subTest(binding=invalid), self.assertRaisesRegex(docs.ProviderError, "^docs_not_authorized$"):
                self.call(resolve=lambda *_: invalid)
        self.assertEqual(self.calls, [])

    def test_arguments_reject_unbounded_text_content_mode_url_or_binding(self):
        for args in ({"document_id": "../other"}, {"document_id": "root"}, {"document_id": "https://bad.example/doc"},
                     {**ARGS, "max_chars": 0}, {**ARGS, "max_chars": True}, {**ARGS, "max_chars": docs.MAX_TEXT + 1},
                     {**ARGS, "includeTabsContent": False}, {**ARGS, "token": TOKEN_B}):
            with self.subTest(args=args), self.assertRaises(docs.ProviderError):
                self.call(args)
        with self.assertRaisesRegex(docs.ProviderError, "^docs_unsupported_operation$"):
            self.call(operation="google_docs_batch_update")
        self.assertEqual(self.calls, [])
        self.assertEqual(self.resolved, [])

    def test_mismatched_document_or_malformed_tab_data_is_rejected(self):
        for response in ({"documentId": "foreign", "tabs": [tab("tab", "Title")]}, {"documentId": DOCUMENT, "body": {}},
                         document(tab("dup", "First"), tab("dup", "Second")),
                         document(tab("one", "Title", [{"paragraph": {"elements": [{"textRun": {"content": []}}]}}]))):
            with self.subTest(response=response), self.assertRaisesRegex(docs.ProviderError, "^docs_invalid_document$"):
                self.call(get=lambda *_: response)

    def test_real_request_builders_call_only_fixed_get_routes_and_masks(self):
        requests = []

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc), ("https", "docs.googleapis.com"))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            self.assertEqual(timeout, 8)
            params = parse_qs(url.query)
            requests.append((url.path, params))
            return HTTPResult(json.dumps(self.docs_get(url.path, params, TOKEN_A)).encode())

        def open_drive(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc), ("https", "www.googleapis.com"))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            return HTTPResult(json.dumps(self.drive_get(url.path, parse_qs(url.query), TOKEN_A)).encode())

        with patch.object(docs._OPENER, "open", side_effect=open_get), patch.object(drive._OPENER, "open", side_effect=open_drive):
            docs.execute(A, HOME, docs.READ_DOCUMENT, ARGS, resolve=self.resolve)
        self.assertEqual(requests, [(DOC_PATH, {"includeTabsContent": ["true"], "suggestionsViewMode": ["PREVIEW_WITHOUT_SUGGESTIONS"],
                                               "fields": [docs.DOCUMENT_FIELDS]})])
        self.assertEqual([path for path, _, _ in self.calls], [drive.ABOUT_PATH, DRIVE_PATH, DOC_PATH, drive.ABOUT_PATH, DRIVE_PATH])
        self.assertTrue(any(isinstance(handler, core_mcp.NoRedirect) for handler in docs._OPENER.handlers))

    def test_response_byte_cap_and_http_errors_are_safe_and_not_retried(self):
        with patch.object(docs._OPENER, "open", return_value=HTTPResult(b" " * (docs.MAX_BODY + 1))) as opened:
            with self.assertRaisesRegex(docs.ProviderError, "^docs_response_too_large$"):
                self.call(get=docs._get)
            opened.assert_called_once()
        for code in (302, 401, 403, 429):
            body = HTTPResult(PRIVATE.encode())
            error = HTTPError("https://invalid.test", code, PRIVATE, {"Location": "https://invalid.test/"}, body)
            with self.subTest(code=code), patch.object(docs._OPENER, "open", side_effect=error) as opened:
                with self.assertRaisesRegex(docs.ProviderError, f"^docs_http_{code}$"):
                    self.call(get=docs._get)
                opened.assert_called_once()
                self.assertTrue(body.closed)

    def test_existing_core_client_contract_and_separate_client_revocation(self):
        endpoint = core_mcp.ENDPOINTS["public"]
        home, telegram = (core_mcp.MCP(endpoint, bearer) for bearer in ("fixture-home", "fixture-tg"))

        def core_open(request, timeout):
            self.assertEqual(request.full_url, endpoint)
            client = {"Bearer fixture-home": HOME, "Bearer fixture-tg": TELEGRAM}[request.get_header("Authorization")]
            rpc = json.loads(request.data)
            if rpc["method"] == "tools/list":
                available = (A, client) in self.bindings
                result = {"tools": [{"name": docs.READ_DOCUMENT, "_meta": {"luch/enabled": available,
                    "luch/availability": "AVAILABLE" if available else "UNAVAILABLE"}}]}
            else:
                self.assertEqual(rpc["method"], "tools/call")
                tool = rpc["params"]
                try:
                    result = {"structuredContent": self.call(tool["arguments"], client=client, operation=tool["name"])}
                except docs.ProviderError:
                    result = {"isError": True}
            return HTTPResult(json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": result}).encode())

        with patch.object(core_mcp.OPENER, "open", side_effect=core_open):
            self.assertEqual(core_mcp.public_account_tools(home), [docs.READ_DOCUMENT])
            self.assertEqual(core_mcp.public_account_tools(telegram), [docs.READ_DOCUMENT])
            self.assertEqual(home.call(docs.READ_DOCUMENT, ARGS), telegram.call(docs.READ_DOCUMENT, ARGS))
            del self.bindings[A, TELEGRAM]
            self.assertEqual(core_mcp.public_account_tools(telegram), [])
            self.assertEqual(core_mcp.public_account_tools(home), [docs.READ_DOCUMENT])
            with self.assertRaisesRegex(core_mcp.LinkError, "^core_tool_error$"):
                telegram.call(docs.READ_DOCUMENT, ARGS)
        self.assertEqual(len(self.calls), 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
