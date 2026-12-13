from dataclasses import replace
from datetime import datetime
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, urlsplit

from home.app import core_mcp, google_calendar_read as calendar


A, B = "account-a", "account-b"
HOME, TELEGRAM = "home", "telegram"
EMAIL_A, EMAIL_B = "a@example.test", "b@example.test"
PRIMARY_A, PRIMARY_B = "calendar-a@example.test", "calendar-b@example.test"
SECONDARY = "owned+1@group.calendar.google.com"
MANAGED = "managed@group.calendar.google.com"
TOKEN_A, TOKEN_B = "fixture-provider-a", "fixture-provider-b"
SECRET = "fixture-private-description"
CALENDAR_SCOPE = calendar.SCOPE + "calendar.calendarlist.readonly"
EVENT_SCOPE = calendar.SCOPE + "calendar.events.owned.readonly"
PRIMARY_PATH = calendar.CALENDAR_LIST + "/primary"
DETAIL_PATH = calendar.CALENDAR_LIST + "/" + quote(SECONDARY, safe="")
EVENT_PATH = "/calendar/v3/calendars/" + quote(SECONDARY, safe="") + "/events"
TIME = datetime.fromisoformat("2026-12-05T15:00:00+07:00")
EVENT_URL = "https://www.google.com/calendar/event?eid=bWVldGluZy0x"


def entry(calendar_id, *, owner=None, primary=False, role="owner", **details):
    return {"id": calendar_id, "primary": primary, "dataOwner": owner, "accessRole": role, **details}


def events(role="owner"):
    return {"accessRole": role, "nextPageToken": "provider-page-not-returned", "items": [
        {"id": "timed", "summary": "Встреча", "status": "confirmed", "description": SECRET,
         "attendees": [{"email": SECRET}], "start": {"dateTime": "2026-12-05T16:00:00+07:00", "timeZone": "Asia/Barnaul"},
         "end": {"dateTime": "2026-12-05T16:30:00+07:00", "timeZone": "Asia/Barnaul"}},
        {"id": "all-day", "status": "tentative", "start": {"date": "2026-12-06"}, "end": {"date": "2026-12-07"}},
        {"id": "cancelled", "status": "cancelled"},
    ]}


class HTTPResult(BytesIO):
    headers = {"Content-Type": "application/json"}


class CalendarTest(unittest.TestCase):
    def setUp(self):
        scopes = frozenset((CALENDAR_SCOPE, EVENT_SCOPE))
        self.bindings = {
            (A, HOME): calendar.Binding(A, HOME, "google-a", 1, EMAIL_A, PRIMARY_A, scopes, TOKEN_A),
            (B, HOME): calendar.Binding(B, HOME, "google-b", 1, EMAIL_B, PRIMARY_B, scopes, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.calls = []
        self.resolved = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def provider(self, path, query, token):
        self.calls.append((path, query, token))
        if path == PRIMARY_PATH:
            return entry({TOKEN_A: PRIMARY_A, TOKEN_B: PRIMARY_B}[token], primary=True)
        if token == TOKEN_A and path == calendar.CALENDAR_LIST:
            return {"items": [entry(PRIMARY_A, primary=True, summary="Личный"),
                    entry(SECONDARY, owner=EMAIL_A.upper(), summary="Team", summaryOverride="Мой", timeZone="Asia/Barnaul"),
                    entry(MANAGED, owner=EMAIL_B, summary=SECRET), entry("unknown@example.test", summary=SECRET),
                    entry("shared@example.test", owner=EMAIL_B, role="writer"),
                    entry("deleted@example.test", owner=EMAIL_A, deleted=True)], "nextPageToken": "page+/=="}
        if token == TOKEN_A and path == DETAIL_PATH:
            return entry(SECONDARY, owner=EMAIL_A)
        if token == TOKEN_A and path == calendar.CALENDAR_LIST + "/" + quote(MANAGED, safe=""):
            return entry(MANAGED, owner=EMAIL_B)
        if token == TOKEN_A and (path == EVENT_PATH or path == f"/calendar/v3/calendars/{quote(PRIMARY_A, safe='')}/events"):
            return events()
        if token == TOKEN_B and path == DETAIL_PATH:
            raise calendar.ProviderError("calendar_http_404")
        raise AssertionError("unexpected provider route")

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None):
        return calendar.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                                get=get or self.provider, now=lambda: TIME)

    def test_calendar_list_checks_data_ownership_and_preserves_provider_page(self):
        result = self.call(calendar.LIST_CALENDARS, {"limit": 6, "page_token": "page+/=="})
        self.assertEqual(result, {"calendars": [
            {"calendar_id": PRIMARY_A, "summary": "Личный", "time_zone": None, "primary": True},
            {"calendar_id": SECONDARY, "summary": "Мой", "time_zone": "Asia/Barnaul", "primary": False},
        ], "next_page_token": "page+/=="})
        self.assertEqual([path for path, _, _ in self.calls], [PRIMARY_PATH, calendar.CALENDAR_LIST])
        self.assertEqual(self.calls[1][1]["minAccessRole"], "owner")
        self.assertEqual(self.calls[1][1]["pageToken"], "page+/==")
        self.assertEqual(self.resolved, [(A, HOME, calendar.LIST_CALENDARS)] * 4)

    def test_selected_secondary_returns_time_metadata_and_rechecks_data_owner(self):
        result = self.call(calendar.LIST_EVENTS, {"calendar_id": SECONDARY, "limit": 6})
        self.assertEqual(result, {"calendar_id": SECONDARY, "time_min": "2026-12-05T08:00:00Z", "has_more": True, "events": [
            {"event_id": "timed", "summary": "Встреча", "status": "confirmed",
             "start": {"dateTime": "2026-12-05T16:00:00+07:00", "timeZone": "Asia/Barnaul"},
             "end": {"dateTime": "2026-12-05T16:30:00+07:00", "timeZone": "Asia/Barnaul"}},
            {"event_id": "all-day", "summary": None, "status": "tentative",
             "start": {"date": "2026-12-06"}, "end": {"date": "2026-12-07"}},
        ]})
        self.assertNotIn(SECRET, json.dumps(result))
        self.assertNotIn(TOKEN_A, repr(self.bindings[A, HOME]))
        self.assertEqual([path for path, _, _ in self.calls], [PRIMARY_PATH, DETAIL_PATH, EVENT_PATH, DETAIL_PATH])
        self.assertEqual(self.resolved, [(A, HOME, calendar.LIST_EVENTS)] * 8)

    def test_primary_uses_verified_id_and_one_events_request(self):
        result = self.call(calendar.LIST_EVENTS, {"calendar_id": PRIMARY_A})
        self.assertEqual(result["calendar_id"], PRIMARY_A)
        self.assertEqual([path for path, _, _ in self.calls], [PRIMARY_PATH,
                         f"/calendar/v3/calendars/{quote(PRIMARY_A, safe='')}/events"])

    def test_empty_provider_pages_are_valid(self):
        def empty(path, query, token):
            if path == PRIMARY_PATH:
                return self.provider(path, query, token)
            return {"accessRole": "owner"} if path.endswith("/events") else {}

        self.assertEqual(self.call(calendar.LIST_CALENDARS, {}, get=empty),
                         {"calendars": [], "next_page_token": None})
        self.assertEqual(self.call(calendar.LIST_EVENTS, {"calendar_id": PRIMARY_A}, get=empty),
                         {"calendar_id": PRIMARY_A, "time_min": "2026-12-05T08:00:00Z", "has_more": False, "events": []})

    def test_manager_on_another_accounts_calendar_cannot_read_events(self):
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_owned$"):
            self.call(calendar.LIST_EVENTS, {"calendar_id": MANAGED})
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn("/events", self.calls[-1][0])

    def test_cross_account_denial_and_wrong_token_primary_proof(self):
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_http_404$"):
            self.call(calendar.LIST_EVENTS, {"calendar_id": SECONDARY}, subject=B)
        self.assertEqual([(path, token) for path, _, token in self.calls], [(PRIMARY_PATH, TOKEN_B), (DETAIL_PATH, TOKEN_B)])
        self.calls.clear()
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], token=TOKEN_B)
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_account_mismatch$"):
            self.call(calendar.LIST_CALENDARS, {})
        self.assertEqual(len(self.calls), 1)

    def test_revocation_during_any_selected_calendar_get_discards_output(self):
        saved = self.bindings[A, HOME]
        for stop_at in range(1, 5):
            self.calls.clear()
            self.bindings[A, HOME] = saved

            def revoke(path, query, token):
                result = self.provider(path, query, token)
                if len(self.calls) == stop_at:
                    del self.bindings[A, HOME]
                return result

            with self.subTest(step=stop_at), self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_authorized$"):
                self.call(calendar.LIST_EVENTS, {"calendar_id": SECONDARY}, get=revoke)
            self.assertEqual(len(self.calls), stop_at)
        self.assertIn((A, TELEGRAM), self.bindings)

    def test_new_generation_before_events_stops_next_get(self):
        first = self.bindings[A, HOME]

        def rebind(subject, client, operation):
            current = self.resolve(subject, client, operation)
            return replace(first, generation=2) if len(self.resolved) == 5 else current

        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_authority_changed$"):
            self.call(calendar.LIST_EVENTS, {"calendar_id": SECONDARY}, resolve=rebind)
        self.assertEqual([path for path, _, _ in self.calls], [PRIMARY_PATH, DETAIL_PATH])

    def test_rebinding_during_listing_discards_already_returned_page(self):
        original = self.bindings[A, HOME]

        def remap(path, query, token):
            result = self.provider(path, query, token)
            if path == calendar.CALENDAR_LIST:
                self.bindings[A, HOME] = replace(original, google_email=EMAIL_B, primary_calendar_id=PRIMARY_B,
                                                  connection_id="google-b", token=TOKEN_B)
            return result

        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_authority_changed$"):
            self.call(calendar.LIST_CALENDARS, {}, get=remap)
        self.assertEqual([token for _, _, token in self.calls], [TOKEN_A, TOKEN_A])

    def test_provider_ownership_transfer_with_manager_role_discards_events(self):
        def transferred(path, query, token):
            result = self.provider(path, query, token)
            if path == DETAIL_PATH and len(self.calls) == 4:
                result["dataOwner"] = EMAIL_B
            return result

        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_owned$"):
            self.call(calendar.LIST_EVENTS, {"calendar_id": SECONDARY}, get=transferred)
        self.assertEqual([path for path, _, _ in self.calls], [PRIMARY_PATH, DETAIL_PATH, EVENT_PATH, DETAIL_PATH])

    def test_events_response_with_downgraded_role_fails_closed(self):
        def downgraded(path, query, token):
            result = self.provider(path, query, token)
            if path == EVENT_PATH:
                result["accessRole"] = "reader"
            return result

        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_owned$"):
            self.call(calendar.LIST_EVENTS, {"calendar_id": SECONDARY}, get=downgraded)
        self.assertEqual(len(self.calls), 3)

    def test_binding_and_operation_specific_scope_checked_before_provider(self):
        saved = self.bindings[A, HOME]
        for invalid in (None, replace(saved, subject=B), replace(saved, client=TELEGRAM), replace(saved, token="token\n"),
                        replace(saved, generation=True), replace(saved, scopes=frozenset((CALENDAR_SCOPE,))),
                        replace(saved, scopes=frozenset((EVENT_SCOPE,)))):
            with self.subTest(binding=invalid), self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_authorized$"):
                self.call(calendar.LIST_EVENTS, {"calendar_id": PRIMARY_A}, resolve=lambda *_: invalid)
        self.assertEqual(self.calls, [])
        self.bindings[A, HOME] = replace(saved, scopes=frozenset((CALENDAR_SCOPE,)))
        self.call(calendar.LIST_CALENDARS, {})
        self.bindings[A, HOME] = replace(saved, scopes=frozenset((calendar.SCOPE + "calendar.readonly",)))
        self.call(calendar.LIST_EVENTS, {"calendar_id": PRIMARY_A})

    def test_only_bounded_calendar_id_page_token_and_limit_are_accepted(self):
        for operation, args in (("google_calendar_insert", {}), (calendar.LIST_CALENDARS, {"subject": B}),
                                (calendar.LIST_CALENDARS, {"page_token": "bad\n"}),
                                (calendar.LIST_CALENDARS, {"limit": 251}),
                                (calendar.LIST_EVENTS, {"calendar_id": "../other"}),
                                (calendar.LIST_EVENTS, {"calendar_id": "primary"}),
                                (calendar.LIST_EVENTS, {"calendar_id": PRIMARY_A, "token": TOKEN_B}),
                                (calendar.LIST_EVENTS, {"calendar_id": PRIMARY_A, "time_min": "yesterday"})):
            with self.subTest(operation=operation, args=args), self.assertRaises(calendar.ProviderError):
                self.call(operation, args)
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_exact_official_urllib_get_requests(self):
        requests = []

        def open_get(request, timeout):
            self.assertEqual(request.get_method(), "GET")
            self.assertIsNone(request.data)
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertEqual(timeout, 10)
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc), ("https", "www.googleapis.com"))
            requests.append((url.path, parse_qs(url.query)))
            return HTTPResult(json.dumps(self.provider(url.path, {}, TOKEN_A)).encode())

        with patch.object(calendar._OPENER, "open", side_effect=open_get):
            self.call(calendar.LIST_CALENDARS, {"page_token": "page+/=="}, get=calendar._get)
            self.call(calendar.LIST_EVENTS, {"calendar_id": SECONDARY}, get=calendar._get)
        self.assertEqual([path for path, _ in requests], [PRIMARY_PATH, calendar.CALENDAR_LIST,
                         PRIMARY_PATH, DETAIL_PATH, EVENT_PATH, DETAIL_PATH])
        self.assertEqual(requests[1][1]["pageToken"], ["page+/=="])
        self.assertEqual(requests[4][1], {"timeMin": ["2026-12-05T08:00:00Z"], "singleEvents": ["true"],
                         "orderBy": ["startTime"], "maxResults": ["20"], "showDeleted": ["false"],
                         "fields": ["accessRole,nextPageToken,items(id,summary,status,start,end,htmlLink,attachments(fileId))"]})
        self.assertTrue(any(isinstance(handler, core_mcp.NoRedirect) for handler in calendar._OPENER.handlers))

    def test_http_errors_and_provider_bodies_do_not_leak_or_retry(self):
        for status in (302, 401, 403, 429):
            body = HTTPResult(SECRET.encode())
            error = HTTPError("https://invalid.test", status, SECRET, {"Location": "https://invalid.test/"}, body)
            with self.subTest(status=status), patch.object(calendar._OPENER, "open", side_effect=error) as opened:
                with self.assertRaisesRegex(calendar.ProviderError, f"^calendar_http_{status}$"):
                    self.call(calendar.LIST_CALENDARS, {}, get=calendar._get)
                opened.assert_called_once()
                self.assertTrue(body.closed)

    def test_calendar_event_links_exclude_unknown_and_unsafe_targets(self):
        accepted = "https://calendar.google.com/calendar/event?eid=YWJj%3D"
        invalid = [
            "https://calendar.google.com.evil.test/calendar/event?eid=YWJj",
            "https://calendar.google.com@evil.test/calendar/event?eid=YWJj",
            "http://calendar.google.com/calendar/event?eid=YWJj",
            "https://www.google.com/url?eid=YWJj",
            "https://www.google.com/calendar/event?eid=YWJj&eid=ZGVm",
            "https://www.google.com/calendar/event?eid=YWJj%0A",
            "https://www.google.com/calendar/event?eid=YWJj#fragment",
            "https://www.google.com/calendar/event?eid=" + "a" * 4096,
            "javascript:open('calendar.google.com')",
            None,
        ]
        for url in [accepted, *invalid]:
            def provider(path, query, token):
                response = self.provider(path, query, token)
                if path != PRIMARY_PATH:
                    response["items"][0]["htmlLink"] = url
                return response

            with self.subTest(url=str(url)[:80]):
                events = self.call(calendar.LIST_EVENTS, {"calendar_id": PRIMARY_A}, get=provider)["events"]
                self.assertEqual(events[0].get("event_url"), url if url == accepted else None)
                self.assertNotIn("event_url", events[1])

    def test_existing_core_client_contract_shares_reads_and_isolates_revocation(self):
        endpoint = core_mcp.ENDPOINTS["public"]
        home, telegram = (core_mcp.MCP(endpoint, bearer) for bearer in ("fixture-home", "fixture-tg"))

        def provider(path, query, token):
            response = self.provider(path, query, token)
            if path == EVENT_PATH:
                response["items"][0]["htmlLink"] = EVENT_URL
            return response

        def core_open(request, timeout):
            self.assertEqual(request.full_url, endpoint)
            client = {"Bearer fixture-home": HOME, "Bearer fixture-tg": TELEGRAM}[request.get_header("Authorization")]
            rpc = json.loads(request.data)
            available = (A, client) in self.bindings
            if rpc["method"] == "tools/list":
                result = {"tools": [{"name": name, "_meta": {"luch/enabled": available,
                    "luch/availability": "AVAILABLE" if available else "UNAVAILABLE"}} for name in sorted(calendar.OPERATIONS)]}
            else:
                self.assertEqual(rpc["method"], "tools/call")
                params = rpc["params"]
                try:
                    result = {"structuredContent": self.call(params["name"], params["arguments"], client=client, get=provider)}
                except calendar.ProviderError:
                    result = {"isError": True}
            return HTTPResult(json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": result}).encode())

        with patch.object(core_mcp.OPENER, "open", side_effect=core_open):
            self.assertEqual(core_mcp.public_account_tools(home), sorted(calendar.OPERATIONS))
            selected = home.call(calendar.LIST_CALENDARS, {})["calendars"][1]["calendar_id"]
            args = {"calendar_id": selected}
            home_result = home.call(calendar.LIST_EVENTS, args)
            self.assertEqual(home_result, telegram.call(calendar.LIST_EVENTS, args))
            self.assertEqual(home_result["events"][0]["event_url"], EVENT_URL)
            del self.bindings[A, TELEGRAM]
            self.assertEqual(core_mcp.public_account_tools(telegram), [])
            self.assertEqual(core_mcp.public_account_tools(home), sorted(calendar.OPERATIONS))
            with self.assertRaisesRegex(core_mcp.LinkError, "^core_tool_error$"):
                telegram.call(calendar.LIST_EVENTS, args)
        self.assertEqual(len(self.calls), 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
