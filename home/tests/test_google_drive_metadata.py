from dataclasses import replace
from http.client import IncompleteRead
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from home.app import core_mcp, google_drive_metadata as drive


A, B = "account-a", "account-b"
HOME, TELEGRAM = "home", "telegram"
PERMISSION_A, PERMISSION_B = "test-drive-owner-a", "test-drive-owner-b"
TOKEN_A, TOKEN_B = "synthetic-drive-token-a", "synthetic-drive-token-b"
FILE_ID = "fixture_Drive-File"
DETAIL_PATH = drive.FILES_PATH + "/" + FILE_ID
CURSOR = "opaque+a/b=="
PRIVATE = "fixture-private-payload"


def owned(file_id=FILE_ID, owner=PERMISSION_A, **overrides):
    return {"id": file_id, "name": "Точный отчёт", "mimeType": "application/pdf", "modifiedTime": "2026-12-05T07:00:00Z",
            "size": "9007199254740993", "ownedByMe": True, "owners": [{"permissionId": owner}], "shared": False,
            "trashed": False, "description": PRIVATE, "webContentLink": PRIVATE, "exportLinks": {"pdf": PRIVATE},
            "permissions": [PRIVATE], **overrides}


EXPECTED = {"file_id": FILE_ID, "name": "Точный отчёт", "mime_type": "application/pdf",
            "modified_time": "2026-12-05T07:00:00Z", "size_bytes": "9007199254740993"}


class HTTPResult(BytesIO):
    headers = {"Content-Type": "application/json"}


class DriveMetadataTest(unittest.TestCase):
    def setUp(self):
        scopes = frozenset((drive.METADATA_SCOPE,))
        self.bindings = {
            (A, HOME): drive.Binding(A, HOME, "google-a", 1, PERMISSION_A, scopes, TOKEN_A),
            (B, HOME): drive.Binding(B, HOME, "google-b", 1, PERMISSION_B, scopes, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.selected = owned()
        self.calls = []
        self.resolved = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def provider(self, path, query, token):
        self.calls.append((path, query, token))
        if path == drive.ABOUT_PATH:
            return {"user": {"permissionId": {TOKEN_A: PERMISSION_A, TOKEN_B: PERMISSION_B}[token], "emailAddress": PRIVATE}}
        if path == drive.FILES_PATH and token == TOKEN_A:
            if query.get("pageToken") == CURSOR:
                return {"files": [owned("shared-b", PERMISSION_B, ownedByMe=False, shared=True)], "nextPageToken": "third"}
            return {"files": [owned(), owned("shared-by-me", shared=True), owned("trash", trashed=True),
                    owned("shared-drive", driveId="some-shared-drive"), owned("not-proven", shared=None),
                    owned("foreign-owner", PERMISSION_B), owned("legacy-coowner", owners=[
                        {"permissionId": PERMISSION_A}, {"permissionId": PERMISSION_B}])],
                    "nextPageToken": CURSOR, "incompleteSearch": True}
        if path == drive.FILES_PATH and token == TOKEN_B:
            return {}
        if path == DETAIL_PATH and token == TOKEN_A:
            return self.selected
        if path == DETAIL_PATH and token == TOKEN_B:
            return owned(ownedByMe=False, shared=True)
        raise AssertionError("unexpected provider route")

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None):
        return drive.execute(subject, client, operation, args, resolve=resolve or self.resolve, get=get or self.provider)

    def test_list_excludes_shared_trashed_shared_drive_foreign_and_unproved_files(self):
        result = self.call(drive.LIST_FILES, {"limit": 7})
        self.assertEqual(result, {"files": [EXPECTED], "next_page_token": CURSOR, "incomplete_search": True})
        self.assertEqual(self.calls[1], (drive.FILES_PATH, {"q": "'me' in owners and trashed = false",
                         "corpora": "user", "spaces": "drive", "includeItemsFromAllDrives": "false", "pageSize": 7,
                         "fields": f"nextPageToken,incompleteSearch,files({drive.FILE_FIELDS})"}, TOKEN_A))
        self.assertEqual(self.resolved, [(A, HOME, drive.LIST_FILES)] * 4)

    def test_empty_filtered_page_keeps_cursor_without_automatically_pulling_more(self):
        result = self.call(drive.LIST_FILES, {"limit": 1, "page_token": CURSOR})
        self.assertEqual(result, {"files": [], "next_page_token": "third", "incomplete_search": False})
        self.assertEqual([path for path, _, _ in self.calls], [drive.ABOUT_PATH, drive.FILES_PATH])
        self.assertEqual(self.calls[1][1]["pageToken"], CURSOR)
        self.assertEqual(self.call(drive.LIST_FILES, {}, subject=B),
                         {"files": [], "next_page_token": None, "incomplete_search": False})

    def test_selected_file_returns_metadata_only(self):
        result = self.call(drive.GET_FILE, {"file_id": FILE_ID})
        self.assertEqual(result, {"file": EXPECTED})
        self.assertNotIn(TOKEN_A, repr(self.bindings[A, HOME]))
        self.assertNotIn(PRIVATE, json.dumps(result))
        self.assertFalse(any(key in result["file"] for key in ("owners", "shared", "permissions", "webContentLink")))
        self.assertEqual(self.resolved, [(A, HOME, drive.GET_FILE)] * 4)

    def test_selected_file_projects_only_its_exact_google_open_link(self):
        canonical = f"https://drive.google.com/file/d/{FILE_ID}/view"
        self.selected = owned(webViewLink=canonical + "?resourcekey=" + PRIVATE + "#section")
        result = self.call(drive.GET_FILE, {"file_id": FILE_ID})
        self.assertEqual(result, {"file": {**EXPECTED, "web_view_url": canonical, "file_url": canonical}})
        self.assertNotIn(PRIVATE, json.dumps(result))
        self.assertEqual([call[0] for call in self.calls], [drive.ABOUT_PATH, DETAIL_PATH])
        self.assertEqual(self.calls[-1][1]["fields"], f"{drive.FILE_FIELDS},webViewLink")

    def test_selected_google_editor_and_folder_links_match_type_and_id(self):
        for mime_type, path in (
            ("application/vnd.google-apps.document", f"docs.google.com/document/d/{FILE_ID}/edit"),
            ("application/vnd.google-apps.spreadsheet", f"docs.google.com/spreadsheets/d/{FILE_ID}/edit"),
            ("application/vnd.google-apps.presentation", f"docs.google.com/presentation/d/{FILE_ID}/edit"),
            ("application/vnd.google-apps.folder", f"drive.google.com/drive/folders/{FILE_ID}"),
        ):
            with self.subTest(mime_type=mime_type):
                url = "https://" + path
                self.selected = owned(mimeType=mime_type, webViewLink=url + "?usp=drivesdk")
                result = self.call(drive.GET_FILE, {"file_id": FILE_ID})
                self.assertEqual(result["file"]["web_view_url"], url)

    def test_mismatched_or_unsupported_links_leave_metadata_available(self):
        for mime_type, url in (
            ("application/pdf", f"https://drive.google.com.example.test/file/d/{FILE_ID}/view"),
            ("application/pdf", f"http://drive.google.com/file/d/{FILE_ID}/view"),
            ("application/pdf", f"https://username@drive.google.com/file/d/{FILE_ID}/view"),
            ("application/pdf", f"https://drive.google.com/file/d/{FILE_ID}other/view"),
            ("application/pdf", f"https://drive.google.com/file/d/{FILE_ID}%2Fother/view"),
            ("application/pdf", f"https://drive.google.com/uc?id={FILE_ID}&export=download"),
            ("application/pdf", f"https://docs.google.com/document/d/{FILE_ID}/edit"),
            ("application/vnd.google-apps.shortcut", f"https://drive.google.com/file/d/{FILE_ID}/view"),
            ("application/vnd.google-apps.folder", f"https://drive.google.com/file/d/{FILE_ID}/view"),
            ({"bad": "type"}, f"https://drive.google.com/file/d/{FILE_ID}/view"),
        ):
            with self.subTest(mime_type=mime_type, url=url):
                self.selected = owned(mimeType=mime_type, webViewLink=url)
                result = self.call(drive.GET_FILE, {"file_id": FILE_ID})
                self.assertEqual(result["file"]["file_id"], FILE_ID)
                self.assertNotIn("web_view_url", result["file"])
                self.assertNotIn("file_url", result["file"])

    def test_list_does_not_request_or_return_a_browser_link(self):
        def list_with_link(path, query, token):
            if path == drive.ABOUT_PATH:
                return self.provider(path, query, token)
            self.assertEqual(path, drive.FILES_PATH)
            self.assertNotIn("webViewLink", query["fields"])
            return {"files": [owned(webViewLink=f"https://drive.google.com/file/d/{FILE_ID}/view")]}

        response = self.call(drive.LIST_FILES, {}, get=list_with_link)
        self.assertEqual(response["files"], [EXPECTED])

    def test_selected_shortcut_is_projected_without_fetching_the_target(self):
        self.selected = owned(mimeType="application/vnd.google-apps.shortcut", size=None,
                              shortcutDetails={"targetId": "foreign-target", "targetResourceKey": PRIVATE})
        result = self.call(drive.GET_FILE, {"file_id": FILE_ID})
        self.assertEqual(result, {"file": {**EXPECTED, "mime_type": "application/vnd.google-apps.shortcut", "size_bytes": None}})
        self.assertEqual([path for path, _, _ in self.calls], [drive.ABOUT_PATH, DETAIL_PATH])

    def test_cross_account_file_denial_and_wrong_token_identity(self):
        with self.assertRaisesRegex(drive.ProviderError, "^drive_file_unavailable$"):
            self.call(drive.GET_FILE, {"file_id": FILE_ID}, subject=B)
        self.assertEqual([(path, token) for path, _, token in self.calls],
                         [(drive.ABOUT_PATH, TOKEN_B), (DETAIL_PATH, TOKEN_B)])
        self.calls.clear()
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], token=TOKEN_B)
        with self.assertRaisesRegex(drive.ProviderError, "^drive_account_mismatch$"):
            self.call(drive.LIST_FILES, {})
        self.assertEqual(len(self.calls), 1)

    def test_ownership_change_between_list_and_selected_get_is_denied(self):
        choice = self.call(drive.LIST_FILES, {})["files"][0]["file_id"]
        self.selected = owned(owner=PERMISSION_B)
        with self.assertRaisesRegex(drive.ProviderError, "^drive_file_unavailable$"):
            self.call(drive.GET_FILE, {"file_id": choice})
        self.assertEqual(self.calls[-1][0], DETAIL_PATH)

    def test_selected_get_checks_identity_and_all_visibility_fields_again(self):
        for data in (owned("mismatched-id"), owned(trashed=True), owned(shared=True), owned(shared=None),
                     owned(driveId="shared-drive"), owned(owners=[]), owned(ownedByMe=False)):
            self.selected = data
            with self.subTest(data=data), self.assertRaisesRegex(drive.ProviderError, "^drive_file_unavailable$"):
                self.call(drive.GET_FILE, {"file_id": FILE_ID})

    def test_revocation_during_either_get_discards_list_or_selected_metadata(self):
        self.selected = owned(webViewLink=f"https://drive.google.com/file/d/{FILE_ID}/view")
        original = self.bindings[A, HOME]
        for operation, args in ((drive.LIST_FILES, {}), (drive.GET_FILE, {"file_id": FILE_ID})):
            for stop_at in (1, 2):
                self.calls.clear()
                self.bindings[A, HOME] = original

                def revoke(path, query, token):
                    result = self.provider(path, query, token)
                    if len(self.calls) == stop_at:
                        del self.bindings[A, HOME]
                    return result

                with self.subTest(operation=operation, step=stop_at), self.assertRaisesRegex(
                        drive.ProviderError, "^drive_not_authorized$"):
                    self.call(operation, args, get=revoke)
                self.assertEqual(len(self.calls), stop_at)
        self.assertIn((A, TELEGRAM), self.bindings)

    def test_rebind_before_file_get_or_after_response_fails_closed(self):
        original = self.bindings[A, HOME]
        replacement = replace(original, generation=2, drive_permission_id=PERMISSION_B, token=TOKEN_B)
        for change_at in (3, 4):
            self.calls.clear()
            self.resolved.clear()

            def rebind(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return replacement if len(self.resolved) == change_at else binding

            with self.subTest(change_at=change_at), self.assertRaisesRegex(drive.ProviderError, "^drive_authority_changed$"):
                self.call(drive.GET_FILE, {"file_id": FILE_ID}, resolve=rebind)
            self.assertEqual([token for _, _, token in self.calls], [TOKEN_A] * (change_at - 2))

    def test_missing_narrow_scope_and_foreign_subject_client_stop_before_provider(self):
        original = self.bindings[A, HOME]
        for bad in (None, replace(original, subject=B), replace(original, client=TELEGRAM),
                    replace(original, drive_permission_id=""), replace(original, generation=True),
                    replace(original, token="token\r\n"),
                    replace(original, scopes=frozenset(("https://www.googleapis.com/auth/drive.readonly",)))):
            with self.subTest(binding=bad), self.assertRaisesRegex(drive.ProviderError, "^drive_not_authorized$"):
                self.call(drive.GET_FILE, {"file_id": FILE_ID}, resolve=lambda *_: bad)
        self.assertEqual(self.calls, [])

    def test_args_cannot_supply_provider_identity_url_content_mode_or_unbounded_page(self):
        for operation, args in (("google_drive_download", {}), (drive.LIST_FILES, {"q": "sharedWithMe"}),
                                (drive.LIST_FILES, {"limit": 101}), (drive.LIST_FILES, {"limit": True}),
                                (drive.LIST_FILES, {"page_token": "bad\r\n"}), (drive.LIST_FILES, {"page_token": "x" * 4097}),
                                (drive.GET_FILE, {"file_id": "https://bad.example/api"}),
                                (drive.GET_FILE, {"file_id": "root"}), (drive.GET_FILE, {"file_id": "../other"}),
                                (drive.GET_FILE, {"file_id": FILE_ID, "alt": "media"}),
                                (drive.GET_FILE, {"file_id": FILE_ID, "access_token": TOKEN_B})):
            with self.subTest(operation=operation, args=args), self.assertRaises(drive.ProviderError):
                self.call(operation, args)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.resolved, [])

    def test_malformed_provider_metadata_does_not_escape_projection(self):
        def malformed(path, query, token):
            if path == drive.ABOUT_PATH:
                return self.provider(path, query, token)
            return {"files": [owned()] * 2, "nextPageToken": PRIVATE}

        with self.assertRaisesRegex(drive.ProviderError, "^drive_invalid_page$"):
            self.call(drive.LIST_FILES, {"limit": 1}, get=malformed)

    def test_actual_urllib_routes_use_metadata_fields_and_get_only(self):
        requests = []

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc), ("https", "www.googleapis.com"))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            self.assertEqual(timeout, 10)
            params = parse_qs(url.query)
            requests.append((url.path, params))
            return HTTPResult(json.dumps(self.provider(url.path, {key: values[0] for key, values in params.items()}, TOKEN_A)).encode())

        with patch.object(drive._OPENER, "open", side_effect=open_get):
            self.call(drive.LIST_FILES, {"limit": 1, "page_token": CURSOR}, get=drive._get)
            self.call(drive.GET_FILE, {"file_id": FILE_ID}, get=drive._get)
        self.assertEqual(requests[0], (drive.ABOUT_PATH, {"fields": ["user(permissionId)"]}))
        self.assertEqual(requests[1][1]["pageToken"], [CURSOR])
        self.assertEqual(requests[2], requests[0])
        self.assertEqual(requests[3], (DETAIL_PATH, {"fields": [f"{drive.FILE_FIELDS},webViewLink"],
                                                     "supportsAllDrives": ["false"]}))
        self.assertTrue(any(isinstance(handler, core_mcp.NoRedirect) for handler in drive._OPENER.handlers))

    def test_provider_errors_are_redacted_and_never_retried(self):
        for status in (302, 401, 403, 429):
            body = HTTPResult(PRIVATE.encode())
            error = HTTPError("https://invalid.test", status, PRIVATE, {"Location": "https://invalid.test/"}, body)
            with self.subTest(status=status), patch.object(drive._OPENER, "open", side_effect=error) as opened:
                with self.assertRaisesRegex(drive.ProviderError, f"^drive_http_{status}$"):
                    self.call(drive.LIST_FILES, {}, get=drive._get)
                opened.assert_called_once()
                self.assertTrue(body.closed)
        with patch.object(drive._OPENER, "open", side_effect=IncompleteRead(PRIVATE.encode())):
            with self.assertRaisesRegex(drive.ProviderError, "^drive_transport_error$"):
                self.call(drive.LIST_FILES, {}, get=drive._get)

    def test_existing_core_client_shares_metadata_and_keeps_revocation_per_client(self):
        endpoint = core_mcp.ENDPOINTS["public"]
        home, telegram = (core_mcp.MCP(endpoint, bearer) for bearer in ("fixture-home", "fixture-tg"))

        def core_open(request, timeout):
            self.assertEqual(request.full_url, endpoint)
            client = {"Bearer fixture-home": HOME, "Bearer fixture-tg": TELEGRAM}[request.get_header("Authorization")]
            rpc = json.loads(request.data)
            if rpc["method"] == "tools/list":
                available = (A, client) in self.bindings
                result = {"tools": [{"name": name, "_meta": {"luch/enabled": available,
                    "luch/availability": "AVAILABLE" if available else "UNAVAILABLE"}} for name in sorted(drive.OPERATIONS)]}
            else:
                self.assertEqual(rpc["method"], "tools/call")
                params = rpc["params"]
                try:
                    result = {"structuredContent": self.call(params["name"], params["arguments"], client=client)}
                except drive.ProviderError:
                    result = {"isError": True}
            return HTTPResult(json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": result}).encode())

        with patch.object(core_mcp.OPENER, "open", side_effect=core_open):
            self.assertEqual(core_mcp.public_account_tools(home), sorted(drive.OPERATIONS))
            self.assertEqual(core_mcp.public_account_tools(telegram), sorted(drive.OPERATIONS))
            selected = home.call(drive.LIST_FILES, {})["files"][0]["file_id"]
            args = {"file_id": selected}
            self.assertEqual(home.call(drive.GET_FILE, args), telegram.call(drive.GET_FILE, args))
            del self.bindings[A, TELEGRAM]
            self.assertEqual(core_mcp.public_account_tools(telegram), [])
            self.assertEqual(core_mcp.public_account_tools(home), sorted(drive.OPERATIONS))
            with self.assertRaisesRegex(core_mcp.LinkError, "^core_tool_error$"):
                telegram.call(drive.GET_FILE, args)
        self.assertEqual(len(self.calls), 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
