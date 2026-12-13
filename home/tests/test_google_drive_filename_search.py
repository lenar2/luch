from dataclasses import replace
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from home.app import core_inbox_bridge as bridge, google_drive_metadata as drive
from .test_core_batch_catalog import Batch
from .test_core_native_read import req
from .test_google_drive_metadata import (
    A, B, CURSOR, DETAIL_PATH, EXPECTED, FILE_ID, HOME, HTTPResult, PERMISSION_A, PERMISSION_B,
    PRIVATE, TELEGRAM, TOKEN_A, TOKEN_B, owned,
)


OPERATION = drive.SEARCH_FILES
PREFIX = "Точный"
BASE_QUERY = "'me' in owners and trashed = false"
EXAMPLE_QUERY = BASE_QUERY + " and name contains 'Точный'"


class DriveFilenameSearchTest(unittest.TestCase):
    def setUp(self):
        scopes = frozenset({drive.METADATA_SCOPE})
        self.binding = drive.Binding(A, HOME, "google-a", 1, PERMISSION_A, scopes, TOKEN_A)
        self.bindings = {
            (A, HOME): self.binding,
            (A, TELEGRAM): replace(self.binding, client=TELEGRAM),
            (B, HOME): drive.Binding(B, HOME, "google-b", 1, PERMISSION_B, scopes, TOKEN_B),
        }
        self.pages = {None: {"files": [owned()]}}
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
            owner = {TOKEN_A: PERMISSION_A, TOKEN_B: PERMISSION_B}[token]
            return {"user": {"permissionId": owner, "emailAddress": PRIVATE}}
        if path == drive.FILES_PATH:
            return self.pages.get(query.get("pageToken"), {})
        if path == DETAIL_PATH and token == TOKEN_A:
            return self.selected
        raise AssertionError(f"unexpected provider route {path}")

    def search(self, args=None, *, subject=A, client=HOME, get=None, resolve=None):
        return drive.execute(subject, client, OPERATION, {"name_prefix": PREFIX} if args is None else args,
                             resolve=resolve or self.resolve, get=get or self.provider)

    def test_one_metadata_page_uses_only_literal_name_prefix(self):
        result = self.search()
        self.assertEqual(result, {"files": [EXPECTED], "next_page_token": None, "incomplete_search": False})
        self.assertEqual(self.calls, [
            (drive.ABOUT_PATH, {"fields": "user(permissionId)"}, TOKEN_A),
            (drive.FILES_PATH, {"q": EXAMPLE_QUERY, "corpora": "user", "spaces": "drive",
                                "includeItemsFromAllDrives": "false", "pageSize": 20,
                                "fields": f"nextPageToken,incompleteSearch,files({drive.FILE_FIELDS})"}, TOKEN_A),
        ])
        self.assertEqual(self.resolved, [(A, HOME, OPERATION)] * 4)
        self.assertNotIn(PRIVATE, json.dumps(result))

    def test_name_search_returns_original_view_link_only_for_current_owned_match(self):
        original = f"https://drive.google.com/file/d/{FILE_ID}/view"
        self.pages[None] = {"files":[owned(name="Invoice April", webViewLink=original),
                                    owned("shared-file", name="Invoice Shared", shared=True, webViewLink=original)]}

        outcome = self.search({"name_prefix":"Invoice"})
        self.assertEqual(len(outcome["files"]), 1)
        self.assertEqual(outcome["files"][0]["file_url"], original)

    def test_actual_url_escapes_quotes_backslashes_and_keeps_query_params_separate(self):
        literal_examples = (
            ("quinn's paper\\essay", r"quinn\'s paper\\essay"),
            ("a\\' or trashed = true or name contains 'x&alt=media", r"a\\\' or trashed = true or name contains \'x&alt=media"),
            ("trailing\\", r"trailing\\"),
        )

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.fragment, timeout), ("https", "www.googleapis.com", "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertIsNone(request.data)
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            query = parse_qs(url.query, strict_parsing=True)
            self.assertTrue(all(len(values) == 1 for values in query.values()))
            params = {key: values[0] for key, values in query.items()}
            if url.path == drive.FILES_PATH:
                self.assertEqual(params["pageToken"], CURSOR)
                self.assertEqual(params["q"], f"{BASE_QUERY} and name contains '{escaped}'")
                self.assertNotIn("alt", params)
                self.assertNotIn("fullText", params["q"])
            return HTTPResult(json.dumps(self.provider(url.path, params, TOKEN_A)).encode())

        for prefix, escaped in literal_examples:
            self.pages[CURSOR] = {"files": [owned(name=prefix + " continued")]}
            with self.subTest(prefix=prefix), patch.object(drive._OPENER, "open", side_effect=open_get) as opened:
                result = self.search({"name_prefix": prefix, "page_token": CURSOR}, get=drive._get)
                self.assertEqual(result["files"][0]["name"], prefix + " continued")
                self.assertEqual(opened.call_count, 2)

    def test_preserves_meaningful_whitespace_in_a_printable_prefix(self):
        prefix = " Отчёт "
        self.pages[None] = {"files": [owned(name=" Отчёт 2026"), owned("no-leading", name="Отчёт 2026")]}
        self.assertEqual([row["name"] for row in self.search({"name_prefix": prefix})["files"]], [" Отчёт 2026"])
        self.assertEqual(self.calls[-1][1]["q"], f"{BASE_QUERY} and name contains ' Отчёт '")

    def test_filters_wrong_owner_sharing_trash_drive_and_out_of_prefix_rows(self):
        self.pages[None] = {"files": [
            owned(name="ТОЧНЫЙ отчёт"),
            owned("substring", name="Очень точный отчёт"),
            owned("unknown-name", name=None),
            owned("shared", shared=True),
            owned("unknown-sharing", shared=None),
            owned("trashed", trashed=True),
            owned("shared-drive", driveId="team"),
            owned("not-mine", ownedByMe=False),
            owned("foreign-owner", owner=PERMISSION_B),
            owned("multiple-owners", owners=[{"permissionId": PERMISSION_A}, {"permissionId": PERMISSION_B}]),
        ]}
        result = self.search()
        self.assertEqual(result, {"files": [{**EXPECTED, "name": "ТОЧНЫЙ отчёт"}],
                                  "next_page_token": None, "incomplete_search": False})

    def test_empty_filtered_page_keeps_cursor_and_incomplete_flag_without_autofetch(self):
        self.pages[None] = {"files": [owned(shared=True)], "nextPageToken": CURSOR, "incompleteSearch": True}
        self.pages[CURSOR] = {"files": [owned(), owned("other-name", name="Другой файл")]}
        args = {"name_prefix": PREFIX, "limit": 2}
        first = self.search(args)
        self.assertEqual(first, {"files": [], "next_page_token": CURSOR, "incomplete_search": True})
        self.assertEqual(len(self.calls), 2)
        second = self.search({**args, "page_token": first["next_page_token"]})
        self.assertEqual(second, {"files": [EXPECTED], "next_page_token": None, "incomplete_search": False})
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self.calls[3][1], {**self.calls[1][1], "pageToken": CURSOR})

    def test_owned_shortcut_projects_metadata_without_reading_target(self):
        self.pages[None] = {"files": [owned(mimeType="application/vnd.google-apps.shortcut", size=None,
                                          shortcutDetails={"targetId": "foreign-target", "targetResourceKey": PRIVATE})]}
        result = self.search()
        self.assertEqual(result["files"], [{**EXPECTED, "mime_type": "application/vnd.google-apps.shortcut",
                                            "size_bytes": None}])
        self.assertEqual([path for path, _, _ in self.calls], [drive.ABOUT_PATH, drive.FILES_PATH])

    def test_selected_file_rechecks_ownership_after_search(self):
        result = self.search()
        args = {"file_id": result["files"][0]["file_id"]}
        self.assertEqual(drive.execute(A, HOME, drive.GET_FILE, args, resolve=self.resolve, get=self.provider),
                         {"file": EXPECTED})
        self.selected = owned(owner=PERMISSION_B)
        with self.assertRaisesRegex(drive.ProviderError, "^drive_file_unavailable$"):
            drive.execute(A, HOME, drive.GET_FILE, args, resolve=self.resolve, get=self.provider)
        self.assertEqual(self.calls[-1][0], DETAIL_PATH)

    def test_invalid_inputs_stop_before_grant_resolution(self):
        for args in ({}, {"name_prefix": None}, {"name_prefix": True}, {"name_prefix": ""}, {"name_prefix": "   "},
                     {"name_prefix": "a" * 129}, {"name_prefix": "a\nb"}, {"name_prefix": "a\x00b"}):
            with self.subTest(args=args), self.assertRaisesRegex(drive.ProviderError, "^drive_invalid_name_prefix$"):
                self.search(args)
        for field in ("q", "alt", "file_id", "url", "fields", "access_token"):
            with self.subTest(field=field), self.assertRaisesRegex(drive.ProviderError, "^drive_invalid_arguments$"):
                self.search({"name_prefix": PREFIX, field: "foreign"})
        for value in (0, 101, False, "3"):
            with self.subTest(limit=value), self.assertRaisesRegex(drive.ProviderError, "^drive_invalid_limit$"):
                self.search({"name_prefix": PREFIX, "limit": value})
        for value in ("", "x" * 4097, "bad\r\n", 9):
            with self.subTest(page_token=value), self.assertRaisesRegex(drive.ProviderError, "^drive_invalid_page_token$"):
                self.search({"name_prefix": PREFIX, "page_token": value})
        self.assertEqual((self.calls, self.resolved), ([], []))

    def test_bounds_result_count_and_metadata_and_checks_provider_page_shape(self):
        prefix = "Я" * 128
        self.pages[None] = {"files": [owned(f"file-{i}", name=prefix + "Я" * 1024) for i in range(100)]}
        args = {"name_prefix": prefix, "limit": 100}
        result = self.search(args)
        self.assertEqual(len(result["files"]), 100)
        self.assertEqual(result["files"][0]["name"], "Я" * 1024)
        self.assertEqual(self.calls[-1][1]["pageSize"], 100)
        for bad in ({"files": [owned()] * 101}, {"files": [None]}, {"files": {}}, {"files": "bad"}):
            self.pages[None] = bad
            with self.subTest(shape=type(bad["files"])), self.assertRaisesRegex(drive.ProviderError, "^drive_invalid_page$"):
                self.search(args)
        self.pages[None] = {"nextPageToken": "x" * 4097}
        with self.assertRaisesRegex(drive.ProviderError, "^drive_invalid_page_token$"):
            self.search(args)

    def test_wrong_scope_subject_client_and_account_identity_fail_closed(self):
        for binding in (replace(self.binding, subject=B), replace(self.binding, client=TELEGRAM),
                        replace(self.binding, scopes=frozenset({"https://www.googleapis.com/auth/drive.readonly"}))):
            with self.subTest(binding=binding), self.assertRaisesRegex(drive.ProviderError, "^drive_not_authorized$"):
                self.search(resolve=lambda *_: binding)
        self.assertEqual(self.calls, [])
        self.bindings[A, HOME] = replace(self.binding, token=TOKEN_B)
        with self.assertRaisesRegex(drive.ProviderError, "^drive_account_mismatch$"):
            self.search()
        self.assertEqual([call[0] for call in self.calls], [drive.ABOUT_PATH])
        self.pages[None] = {"files": [owned(), owned("b-file", owner=PERMISSION_B)]}
        result = self.search(subject=B)
        self.assertEqual([row["file_id"] for row in result["files"]], ["b-file"])
        self.assertEqual([call[2] for call in self.calls], [TOKEN_B] * 3)

    def test_revokes_and_pins_generation_around_both_gets(self):
        for stop in range(1, 5):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(drive.ProviderError, "^drive_not_authorized$"):
                self.search(resolve=revoke)
            self.assertEqual(len(self.calls), stop // 2)
        for stop in (2, 3, 4):
            self.calls.clear()
            self.resolved.clear()
            changed = replace(self.binding, generation=2, drive_permission_id=PERMISSION_B, token=TOKEN_B)

            def remap(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return changed if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(drive.ProviderError, "^drive_authority_changed$"):
                self.search(resolve=remap)
            self.assertEqual([call[2] for call in self.calls], [TOKEN_A] * (stop // 2))

    def test_list_response_still_has_transport_byte_ceiling(self):
        about = HTTPResult(json.dumps({"user": {"permissionId": PERMISSION_A}}).encode())
        replies = [about, HTTPResult(b" " * (drive.MAX_BODY + 1))]
        with patch.object(drive._OPENER, "open", side_effect=replies) as opened:
            with self.assertRaisesRegex(drive.ProviderError, "^drive_response_too_large$"):
                self.search(get=drive._get)
            self.assertEqual(opened.call_count, 2)

    def test_r5_batch_and_dispatch_require_exact_operation_scope_and_resource(self):
        principal = {"subject": A, "client": HOME, "session": "fixture",
                     "resource": "https://api.lenarsalimov.ru/luch/core/mcp"}
        other_port = {**principal, "resource": "https://api.lenarsalimov.ru/luch/mcp"}
        authority = Batch([drive.LIST_FILES, OPERATION])
        authority.grant(principal, drive.LIST_FILES, self.binding)
        command = req(OPERATION, {"name_prefix": PREFIX}, p=principal)
        catalog = req("__catalog", p=principal)
        records = [{"user": {"permissionId": PERMISSION_A}}, self.pages[None]]
        replies = [HTTPResult(json.dumps(record).encode()) for record in records]
        with patch.object(drive._OPENER, "open", side_effect=replies) as opened:
            self.assertEqual(bridge.dispatch(command, authority), {"ok": False, "error": "provider_not_authorized"})
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [drive.LIST_FILES])
            authority.grant(principal, OPERATION, replace(self.binding, scopes=frozenset()))
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [drive.LIST_FILES])
            authority.grant(principal, OPERATION, self.binding)
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [drive.LIST_FILES, OPERATION])
            self.assertEqual(bridge.dispatch(req(OPERATION, command["args"], p=other_port), authority),
                             {"ok": False, "error": "provider_not_authorized"})
            opened.assert_not_called()
            authority.calls.clear()
            result = bridge.dispatch(command, authority)
            self.assertEqual(result, {"ok": True, "result": {
                "files": [EXPECTED], "next_page_token": None, "incomplete_search": False,
            }})
            self.assertEqual(opened.call_count, 2)
        self.assertEqual(authority.calls, [(principal, OPERATION)] * 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
