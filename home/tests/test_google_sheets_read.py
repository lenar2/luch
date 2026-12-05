from dataclasses import replace
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, urlsplit

from home.app import core_mcp, google_drive_metadata as drive, google_sheets_read as sheets


A, B = "account-a", "account-b"
HOME, TELEGRAM = "home", "telegram"
PERMISSION_A, PERMISSION_B = "test-drive-owner-a", "test-drive-owner-b"
TOKEN_A, TOKEN_B = "synthetic-google-token-a", "synthetic-google-token-b"
SPREADSHEET = "synthetic_Spreadsheet-1"
TAB = "Работа! O'Brien"
A1 = "'Работа! O''Brien'!A1:B2"
PRIVATE = "fixture-provider-hidden-field"
METADATA_PATH = "/v4/spreadsheets/" + SPREADSHEET
VALUES_PATH = METADATA_PATH + "/values/" + quote(A1, safe="")
DRIVE_PATH = drive.FILES_PATH + "/" + SPREADSHEET
META_ARGS = {"spreadsheet_id": SPREADSHEET}
VALUE_ARGS = {**META_ARGS, "sheet": TAB, "range": "A1:B2"}


def file_metadata(owner=PERMISSION_A, **overrides):
    return {"id": SPREADSHEET, "name": "Таблица", "mimeType": sheets.SPREADSHEET_MIME, "ownedByMe": True,
            "shared": False, "trashed": False, "owners": [{"permissionId": owner}], **overrides}


def spreadsheet_metadata():
    return {"spreadsheetId": SPREADSHEET, "properties": {"title": "Отчёт", "locale": "ru_RU", "timeZone": "Asia/Barnaul",
             "autoRecalc": PRIVATE}, "developerMetadata": [PRIVATE], "sheets": [
        {"properties": {"sheetId": 0, "title": TAB, "sheetType": "GRID", "gridProperties": {"rowCount": 100, "columnCount": 20}},
         "data": [{"rowData": [PRIVATE]}]},
        {"properties": {"sheetId": 1, "title": "Диаграмма", "sheetType": "OBJECT"}},
    ]}


class HTTPResult(BytesIO):
    headers = {"Content-Type": "application/json"}


class SheetsTest(unittest.TestCase):
    def setUp(self):
        scopes = frozenset((drive.METADATA_SCOPE, sheets.SHEETS_SCOPE))
        self.bindings = {
            (A, HOME): drive.Binding(A, HOME, "google-a", 1, PERMISSION_A, scopes, TOKEN_A),
            (B, HOME): drive.Binding(B, HOME, "google-b", 1, PERMISSION_B, scopes, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.file = file_metadata()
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
            return self.file if token == TOKEN_A else file_metadata(ownedByMe=False, shared=True)
        raise AssertionError("unexpected Drive path")

    def sheets_get(self, path, query, token):
        self.calls.append((path, query, token))
        self.assertEqual(token, TOKEN_A)
        if path == METADATA_PATH:
            return spreadsheet_metadata()
        if path == VALUES_PATH:
            return {"range": A1, "majorDimension": "ROWS", "values": [["Название", 1.0], [True]], "ignored": PRIVATE}
        raise AssertionError("unexpected Sheets path")

    def call(self, operation, args, *, subject=A, client=HOME, get=None, drive_get=None, resolve=None):
        return sheets.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                              get=get or self.sheets_get, drive_get=drive_get or self.drive_get)

    def test_metadata_uses_existing_owned_drive_proof_before_and_after_get(self):
        metadata = self.call(sheets.GET_METADATA, META_ARGS)
        self.assertEqual(metadata, {"spreadsheet_id": SPREADSHEET, "title": "Отчёт", "locale": "ru_RU", "time_zone": "Asia/Barnaul",
            "sheets": [{"sheet_id": 0, "title": TAB, "sheet_type": "GRID", "row_count": 100, "column_count": 20},
                       {"sheet_id": 1, "title": "Диаграмма", "sheet_type": "OBJECT", "row_count": None, "column_count": None}]})
        self.assertNotIn(PRIVATE, json.dumps(metadata))
        self.assertEqual([path for path, _, _ in self.calls], [drive.ABOUT_PATH, DRIVE_PATH, METADATA_PATH, drive.ABOUT_PATH, DRIVE_PATH])
        self.assertEqual(self.calls[2][1], {"includeGridData": "false", "fields": sheets.METADATA_FIELDS})
        self.assertEqual([token for _, _, token in self.calls], [TOKEN_A] * 5)
        self.assertEqual(self.resolved, [(A, HOME, sheets.GET_METADATA)] * 11)

    def test_values_normalize_a1_and_quote_sheet_name_with_bang_and_apostrophe(self):
        result = self.call(sheets.GET_VALUES, {**VALUE_ARGS, "range": "$a$1:b2"})
        self.assertEqual(result, {"spreadsheet_id": SPREADSHEET, "sheet": TAB, "range": "A1:B2",
                                  "values": [["Название", 1.0], [True]]})
        self.assertEqual(self.calls[2], (VALUES_PATH, {"majorDimension": "ROWS", "valueRenderOption": "FORMATTED_VALUE",
                                                         "fields": "range,majorDimension,values"}, TOKEN_A))
        self.assertEqual(self.resolved, [(A, HOME, sheets.GET_VALUES)] * 11)

    def test_empty_values_and_equivalent_single_cell_response(self):
        result = self.call(sheets.GET_VALUES, {**META_ARGS, "sheet": "Sheet1", "range": "A1"},
                           get=lambda *_: {"range": "Sheet1!A1:A1", "majorDimension": "ROWS"})
        self.assertEqual(result, {"spreadsheet_id": SPREADSHEET, "sheet": "Sheet1", "range": "A1", "values": []})

    def test_exact_400_cell_boundary_accepts_a_full_rectangle(self):
        rows = [["1"] * 20 for _ in range(20)]
        result = self.call(sheets.GET_VALUES, {**META_ARGS, "sheet": "Sheet1", "range": "A1:T20"},
                           get=lambda *_: {"range": "Sheet1!A1:T20", "majorDimension": "ROWS", "values": rows})
        self.assertEqual(result["values"], rows)

    def test_foreign_account_and_wrong_google_token_never_reach_sheets(self):
        with self.assertRaisesRegex(sheets.ProviderError, "^sheets_ownership_unavailable$"):
            self.call(sheets.GET_VALUES, VALUE_ARGS, subject=B)
        self.assertEqual([(path, token) for path, _, token in self.calls], [(drive.ABOUT_PATH, TOKEN_B), (DRIVE_PATH, TOKEN_B)])
        self.calls.clear()
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], token=TOKEN_B)
        with self.assertRaisesRegex(sheets.ProviderError, "^sheets_ownership_unavailable$"):
            self.call(sheets.GET_METADATA, META_ARGS)
        self.assertEqual(len(self.calls), 1)

    def test_existing_owned_drive_scope_is_rechecked_before_network(self):
        original = self.bindings[A, HOME]
        for bad in (None, replace(original, subject=B), replace(original, client=TELEGRAM),
                    replace(original, scopes=frozenset((drive.METADATA_SCOPE,))),
                    replace(original, scopes=frozenset((sheets.SHEETS_SCOPE,)))):
            with self.subTest(binding=bad), self.assertRaisesRegex(sheets.ProviderError, "^sheets_not_authorized$"):
                self.call(sheets.GET_METADATA, META_ARGS, resolve=lambda *_: bad)
        self.assertEqual(self.calls, [])

    def test_revocation_during_each_get_discards_metadata_and_cells(self):
        original = self.bindings[A, HOME]
        for operation, args in ((sheets.GET_METADATA, META_ARGS), (sheets.GET_VALUES, VALUE_ARGS)):
            for stop in range(1, 6):
                self.calls.clear()
                self.bindings[A, HOME] = original

                def revoke(get):
                    def request(*parameters):
                        reply = get(*parameters)
                        if len(self.calls) == stop:
                            del self.bindings[A, HOME]
                        return reply
                    return request

                with self.subTest(operation=operation, stop=stop), self.assertRaisesRegex(
                        sheets.ProviderError, "^sheets_(?:not_authorized|ownership_unavailable)$"):
                    self.call(operation, args, get=revoke(self.sheets_get), drive_get=revoke(self.drive_get))
                self.assertEqual(len(self.calls), stop)
        self.assertIn((A, TELEGRAM), self.bindings)

    def test_ownership_change_during_sheets_get_discards_captured_result(self):
        for operation, args in ((sheets.GET_METADATA, META_ARGS), (sheets.GET_VALUES, VALUE_ARGS)):
            self.calls.clear()
            self.file = file_metadata()

            def transfer(*parameters):
                response = self.sheets_get(*parameters)
                self.file = file_metadata(PERMISSION_B, ownedByMe=False, shared=True)
                return response

            with self.subTest(operation=operation), self.assertRaisesRegex(sheets.ProviderError, "^sheets_ownership_unavailable$"):
                self.call(operation, args, get=transfer)
            self.assertEqual([path for path, _, _ in self.calls[-2:]], [drive.ABOUT_PATH, DRIVE_PATH])
            self.assertEqual(len(self.calls), 5)

    def test_new_provider_binding_after_sheets_get_stops_before_postcheck(self):
        original = self.bindings[A, HOME]

        def rebind(*parameters):
            response = self.sheets_get(*parameters)
            self.bindings[A, HOME] = replace(original, generation=2, drive_permission_id=PERMISSION_B, token=TOKEN_B)
            return response

        with self.assertRaisesRegex(sheets.ProviderError, "^sheets_authority_changed$"):
            self.call(sheets.GET_VALUES, VALUE_ARGS, get=rebind)
        self.assertEqual(len(self.calls), 3)

    def test_non_spreadsheet_and_unowned_or_shared_drive_file_stops_before_sheets(self):
        for file, error in ((file_metadata(mimeType="application/vnd.google-apps.shortcut"), "sheets_not_native_spreadsheet"),
                            (file_metadata(shared=True), "sheets_ownership_unavailable"),
                            (file_metadata(trashed=True), "sheets_ownership_unavailable")):
            self.file = file
            self.calls.clear()
            with self.subTest(error=error), self.assertRaisesRegex(sheets.ProviderError, f"^{error}$"):
                self.call(sheets.GET_METADATA, META_ARGS)
            self.assertEqual([path for path, _, _ in self.calls], [drive.ABOUT_PATH, DRIVE_PATH])

    def test_args_reject_unbounded_named_reversed_or_injected_ranges_before_resolve(self):
        for bad in ("A:B", "2:5", "A1:", "B2:A1", "A1:A401", "A1:U20", "Sheet1!A1", "NamedRange", "A10000001", "R[1]C[1]"):
            with self.subTest(value=bad), self.assertRaisesRegex(sheets.ProviderError, "^sheets_invalid_range$"):
                self.call(sheets.GET_VALUES, {**VALUE_ARGS, "range": bad})
        for operation, args in ((sheets.GET_METADATA, {**META_ARGS, "includeGridData": True}),
                                (sheets.GET_VALUES, {**VALUE_ARGS, "get": "https://bad.example"}),
                                (sheets.GET_METADATA, {"spreadsheet_id": "../other"}),
                                (sheets.GET_VALUES, {**VALUE_ARGS, "sheet": "bad\nname"})):
            with self.subTest(args=args), self.assertRaises(sheets.ProviderError):
                self.call(operation, args)
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_server_cannot_return_a_different_sheet_range_or_extra_cells(self):
        cases = (({"range": "Other!A1:B2", "majorDimension": "ROWS"}, "sheets_range_mismatch"),
                 ({"range": "'Работа! O''Brien'!A2:B3", "majorDimension": "ROWS"}, "sheets_range_mismatch"),
                 ({"range": A1, "majorDimension": "COLUMNS"}, "sheets_range_mismatch"),
                 ({"range": A1, "majorDimension": "ROWS", "values": [[1, 2, 3]]}, "sheets_invalid_values"),
                 ({"range": A1, "majorDimension": "ROWS", "values": [[1], [2], [3]]}, "sheets_invalid_values"),
                 ({"range": A1, "majorDimension": "ROWS", "values": [[float("inf")]]}, "sheets_invalid_values"),
                 ({"range": A1, "majorDimension": "ROWS", "values": [[{"text": PRIVATE}]]}, "sheets_invalid_values"))
        for payload, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(sheets.ProviderError, f"^{error}$"):
                self.call(sheets.GET_VALUES, VALUE_ARGS, get=lambda *_: payload)
        with self.assertRaisesRegex(sheets.ProviderError, "^sheets_invalid_metadata$"):
            self.call(sheets.GET_METADATA, META_ARGS, get=lambda *_: {"spreadsheetId": "foreign", "properties": {}})

    def test_real_request_builders_call_only_fixed_get_routes_and_masks(self):
        calls = []

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc), ("https", "sheets.googleapis.com"))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            self.assertEqual(timeout, 8)
            params = parse_qs(url.query)
            calls.append((url.path, params))
            return HTTPResult(json.dumps(self.sheets_get(url.path, params, TOKEN_A)).encode())

        def open_drive(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc), ("https", "www.googleapis.com"))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            return HTTPResult(json.dumps(self.drive_get(url.path, parse_qs(url.query), TOKEN_A)).encode())

        with patch.object(sheets._OPENER, "open", side_effect=open_get), patch.object(drive._OPENER, "open", side_effect=open_drive):
            sheets.execute(A, HOME, sheets.GET_METADATA, META_ARGS, resolve=self.resolve)
            sheets.execute(A, HOME, sheets.GET_VALUES, VALUE_ARGS, resolve=self.resolve)
        self.assertEqual(calls, [(METADATA_PATH, {"includeGridData": ["false"], "fields": [sheets.METADATA_FIELDS]}),
                                 (VALUES_PATH, {"majorDimension": ["ROWS"], "valueRenderOption": ["FORMATTED_VALUE"],
                                                "fields": ["range,majorDimension,values"]})])
        self.assertEqual([path for path, _, _ in self.calls],
                         [drive.ABOUT_PATH, DRIVE_PATH, METADATA_PATH, drive.ABOUT_PATH, DRIVE_PATH,
                          drive.ABOUT_PATH, DRIVE_PATH, VALUES_PATH, drive.ABOUT_PATH, DRIVE_PATH])
        self.assertTrue(any(isinstance(handler, core_mcp.NoRedirect) for handler in sheets._OPENER.handlers))

    def test_oversized_and_http_error_responses_are_safe_and_not_retried(self):
        with patch.object(sheets._OPENER, "open", return_value=HTTPResult(b" " * (sheets.MAX_BODY + 1))) as opened:
            with self.assertRaisesRegex(sheets.ProviderError, "^sheets_response_too_large$"):
                self.call(sheets.GET_METADATA, META_ARGS, get=sheets._get)
            opened.assert_called_once()
        for code in (302, 401, 403, 429):
            body = HTTPResult(PRIVATE.encode())
            error = HTTPError("https://invalid.test", code, PRIVATE, {"Location": "https://invalid.test/"}, body)
            with self.subTest(code=code), patch.object(sheets._OPENER, "open", side_effect=error) as opened:
                with self.assertRaisesRegex(sheets.ProviderError, f"^sheets_http_{code}$"):
                    self.call(sheets.GET_VALUES, VALUE_ARGS, get=sheets._get)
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
                result = {"tools": [{"name": name, "_meta": {"luch/enabled": available,
                    "luch/availability": "AVAILABLE" if available else "UNAVAILABLE"}} for name in sorted(sheets.OPERATIONS)]}
            else:
                self.assertEqual(rpc["method"], "tools/call")
                tool = rpc["params"]
                try:
                    result = {"structuredContent": self.call(tool["name"], tool["arguments"], client=client)}
                except sheets.ProviderError:
                    result = {"isError": True}
            return HTTPResult(json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": result}).encode())

        with patch.object(core_mcp.OPENER, "open", side_effect=core_open):
            self.assertEqual(core_mcp.public_account_tools(home), sorted(sheets.OPERATIONS))
            self.assertEqual(core_mcp.public_account_tools(telegram), sorted(sheets.OPERATIONS))
            choice = home.call(sheets.GET_METADATA, META_ARGS)["sheets"][0]["title"]
            args = {**VALUE_ARGS, "sheet": choice}
            self.assertEqual(home.call(sheets.GET_VALUES, args), telegram.call(sheets.GET_VALUES, args))
            del self.bindings[A, TELEGRAM]
            self.assertEqual(core_mcp.public_account_tools(telegram), [])
            self.assertEqual(core_mcp.public_account_tools(home), sorted(sheets.OPERATIONS))
            with self.assertRaisesRegex(core_mcp.LinkError, "^core_tool_error$"):
                telegram.call(sheets.GET_VALUES, args)
        self.assertEqual(len(self.calls), 15)


if __name__ == "__main__":
    unittest.main(verbosity=2)
