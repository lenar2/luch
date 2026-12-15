from dataclasses import replace
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, quote, urlsplit

from home.app import core_inbox_bridge as bridge, google_calendar_read as calendar
from .test_core_batch_catalog import Batch
from .test_core_native_read import req
from .test_google_calendar_read import (
    A, B, CALENDAR_SCOPE, DETAIL_PATH, EMAIL_A, EMAIL_B, EVENT_PATH, EVENT_SCOPE, HOME, HTTPResult,
    PRIMARY_A, PRIMARY_B, PRIMARY_PATH, SECONDARY, SECRET, TELEGRAM, TOKEN_A, TOKEN_B, entry,
)


OPERATION = calendar.LIST_EVENTS_IN_RANGE
ARGS = {
    "calendar_id": SECONDARY,
    "time_min": "2026-12-06T09:00:00+07:00",
    "time_max": "2026-12-06T12:00:00+07:00",
}
PRIMARY_EVENTS = f"/calendar/v3/calendars/{quote(PRIMARY_A, safe='')}/events"
CURSOR = "opaque+range/2=="
START, END = "2026-12-06T02:00:00Z", "2026-12-06T05:00:00Z"
FIELDS = ("accessRole,nextPageToken,items(id,summary,status,start,end,htmlLink,hangoutLink,"
          "conferenceData(conferenceSolution(key(type)),entryPoints(entryPointType,uri)),"
          "attachments(fileId,fileUrl)),timeZone")
MEET_A = "https://meet.google.com/abc-defg-hij"
MEET_B = "https://meet.google.com/xyz-abcd-efg"


def conference(*video_uris, kind="hangoutsMeet"):
    return {"conferenceSolution": {"key": {"type": kind}}, "entryPoints": [
        *({"entryPointType": "video", "uri": uri} for uri in video_uris),
        {"entryPointType": "phone", "uri": "tel:+15550000000", "pin": "synthetic-private-pin"},
    ]}


def timed(event_id="timed", start="2026-12-06T03:00:00Z", end="2026-12-06T04:00:00Z", *, zone=None, **extra):
    fields = {"timeZone": zone} if zone is not None else {}
    return {"id": event_id, "status": "confirmed", "summary": "Встреча", "description": SECRET,
            "start": {"dateTime": start, **fields}, "end": {"dateTime": end, **fields}, **extra}


def all_day(event_id, start, end):
    return {"id": event_id, "status": "confirmed", "start": {"date": start}, "end": {"date": end}}


def page(*items, zone="Asia/Barnaul", **extra):
    return {"accessRole": "owner", "timeZone": zone, "items": list(items), **extra}


class CalendarEventRangeTest(unittest.TestCase):
    def setUp(self):
        scopes = frozenset({CALENDAR_SCOPE, EVENT_SCOPE})
        self.binding = calendar.Binding(A, HOME, "google-a", 1, EMAIL_A, PRIMARY_A, scopes, TOKEN_A)
        self.bindings = {
            (A, HOME): self.binding,
            (B, HOME): calendar.Binding(B, HOME, "google-b", 1, EMAIL_B, PRIMARY_B, scopes, TOKEN_B),
            (A, TELEGRAM): replace(self.binding, client=TELEGRAM),
        }
        self.primary = entry(PRIMARY_A, primary=True)
        self.secondary = entry(SECONDARY, owner=EMAIL_A.upper())
        self.after_secondary = None
        self.pages = {None: page(timed())}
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
            return self.primary if token == TOKEN_A else entry(PRIMARY_B, primary=True)
        if path == DETAIL_PATH:
            if token == TOKEN_B:
                raise calendar.ProviderError("calendar_http_404")
            return self.after_secondary if self.after_secondary is not None and EVENT_PATH in self.paths() else self.secondary
        self.assertIn(path, (EVENT_PATH, PRIMARY_EVENTS))
        self.assertEqual(token, TOKEN_A)
        self.assertIn("timeMin", query)
        self.assertIn("timeMax", query)
        return self.pages[query.get("pageToken")]

    def read(self, args=ARGS, *, subject=A, client=HOME, get=None, resolve=None):
        return calendar.execute(subject, client, OPERATION, args, resolve=resolve or self.resolve,
                                get=get or self.provider, now=lambda: self.fail("explicit range does not use now"))

    def paths(self):
        return [call[0] for call in self.calls]

    def test_explicit_interval_uses_exclusive_overlap_and_projects_metadata_only(self):
        self.pages[None] = page(
            timed("ends-at-min", "2026-12-06T08:00:00+07:00", "2026-12-06T09:00:00+07:00"),
            timed("already-started", "2026-12-06T01:00:00Z", "2026-12-06T02:30:00Z"),
            timed("inside"),
            timed("ends-later", "2026-12-06T04:30:00Z", "2026-12-06T06:00:00Z"),
            timed("starts-at-max", "2026-12-06T12:00:00+07:00", "2026-12-06T12:15:00+07:00"),
            {"id": "cancelled", "status": "cancelled"},
        )
        result = self.read()
        self.assertEqual((result["calendar_id"], result["time_min"], result["time_max"], result["time_zone"]),
                         (SECONDARY, START, END, "Asia/Barnaul"))
        self.assertEqual([row["event_id"] for row in result["events"]], ["already-started", "inside", "ends-later"])
        self.assertEqual(result["events"][1], {
            "event_id": "inside", "summary": "Встреча", "status": "confirmed",
            "start": {"dateTime": "2026-12-06T03:00:00Z"}, "end": {"dateTime": "2026-12-06T04:00:00Z"},
        })
        self.assertIsNone(result["next_page_token"])
        self.assertNotIn(SECRET, json.dumps(result))
        self.assertEqual(self.paths(), [PRIMARY_PATH, DETAIL_PATH, EVENT_PATH, DETAIL_PATH])
        self.assertEqual(self.calls[2], (EVENT_PATH, {
            "timeMin": START, "timeMax": END, "singleEvents": "true", "orderBy": "startTime",
            "maxResults": 20, "showDeleted": "false", "fields": FIELDS,
        }, TOKEN_A))
        self.assertEqual(self.resolved, [(A, HOME, OPERATION)] * 8)

    def test_range_returns_only_matching_drive_attachment_ids_by_occurrence(self):
        doc = {"fileId": "document_1", "fileUrl": "https://docs.google.com/document/d/document_1/edit?resourcekey=secret",
               "title": SECRET}
        pdf = {"fileId": "pdf-2", "fileUrl": "https://drive.google.com/open?id=pdf-2&usp=drive"}
        self.pages[None] = page(
            timed("original", attachments=[doc, doc, pdf]),
            timed("rescheduled", attachments=[
                {"fileId": "wrong-id", "fileUrl": doc["fileUrl"]},
                {"fileId": "external-id", "fileUrl": "https://drive.google.com.example.test/file/d/external-id/view"},
                {"fileId": "duplicate-id", "fileUrl": "https://drive.google.com/open?id=duplicate-id&id=another"},
                {"fileId": "root", "fileUrl": "https://drive.google.com/open?id=root"},
                {"fileUrl": "https://drive.google.com/file/d/no-provider-id/view"},
                None,
            ]),
            timed("out-of-range", start="2026-12-06T05:00:00Z", end="2026-12-06T06:00:00Z", attachments=[pdf]),
            {"id": "canceled", "status": "cancelled", "attachments": [doc]},
        )

        original, rescheduled = self.read()["events"]
        self.assertEqual((original["event_id"], original["drive_attachment_file_ids"]),
                         ("original", ["document_1", "pdf-2"]))
        self.assertNotIn("drive_attachments_incomplete", original)
        self.assertEqual(rescheduled["event_id"], "rescheduled")
        self.assertNotIn("drive_attachment_file_ids", rescheduled)
        self.assertNotIn("drive_attachment_ids", rescheduled)
        self.assertTrue(rescheduled["drive_attachments_incomplete"])
        self.assertNotIn("resourcekey", json.dumps(original))
        self.assertNotIn(SECRET, json.dumps(original))
        self.assertEqual(self.paths(), [PRIMARY_PATH, DETAIL_PATH, EVENT_PATH, DETAIL_PATH])

    def test_range_marks_malformed_or_over_limit_attachment_metadata(self):
        attachments = [
            {"fileId": f"doc_{i}", "fileUrl": f"https://drive.google.com/file/d/doc_{i}/view"}
            for i in range(26)
        ]
        self.pages[None] = page(timed("large", attachments=attachments),
                                timed("malformed", attachments={"fileId": "foreign"}),
                                timed("empty", attachments=[]))
        large, malformed, empty = self.read()["events"]
        self.assertEqual(large["drive_attachment_file_ids"], [f"doc_{i}" for i in range(25)])
        self.assertEqual(large["drive_attachment_ids"], large["drive_attachment_file_ids"])
        self.assertTrue(large["drive_attachments_incomplete"])
        self.assertNotIn("drive_attachment_file_ids", malformed)
        self.assertTrue(malformed["drive_attachments_incomplete"])
        self.assertNotIn("drive_attachment_file_ids", empty)
        self.assertNotIn("drive_attachments_incomplete", empty)

    def test_range_preserves_only_video_entry_of_the_actual_occurrence(self):
        cancelled = {"id": "cancelled", "status": "cancelled", "hangoutLink": MEET_A}
        self.pages[None] = page(
            timed("parent-occurrence", hangoutLink=MEET_A, recurringEventId="series"),
            timed("moved-occurrence", conferenceData=conference(MEET_B), recurringEventId="series"),
            cancelled,
        )
        result = self.read()
        self.assertEqual([(row["event_id"], row["meeting_url"]) for row in result["events"]],
                         [("parent-occurrence", MEET_A), ("moved-occurrence", MEET_B)])
        self.assertNotIn("synthetic-private-pin", json.dumps(result))
        self.assertNotIn("tel:", json.dumps(result))
        self.assertNotIn("conferenceData", json.dumps(result))
        self.assertEqual(self.paths(), [PRIMARY_PATH, DETAIL_PATH, EVENT_PATH, DETAIL_PATH])

    def test_unsafe_or_ambiguous_conferences_do_not_become_meeting_links(self):
        self.pages[None] = page(
            timed("blocked-domain", hangoutLink="https://meet.google.com.example.test/abc-defg-hij"),
            timed("blocked-userinfo", hangoutLink="https://foreign@meet.google.com/abc-defg-hij"),
            timed("blocked-path", hangoutLink="https://meet.google.com/lookup/example"),
            timed("blocked-http", hangoutLink="http://meet.google.com/abc-defg-hij"),
            timed("third-party", conferenceData=conference(MEET_A, kind="addOn")),
            timed("conflict", hangoutLink=MEET_A, conferenceData=conference(MEET_B)),
            timed("ambiguous-video", conferenceData=conference(MEET_A, MEET_B)),
            timed("provider-pending", conferenceData={"createRequest": {"status": {"statusCode": "pending"}}}),
            timed("text-only", description=MEET_A, location=MEET_A),
            timed("same-room", hangoutLink=MEET_A + "/", conferenceData=conference(MEET_A + "?hs=42")),
        )
        result = self.read()
        self.assertEqual([(row["event_id"], row["meeting_url"]) for row in result["events"] if "meeting_url" in row],
                         [("same-room", MEET_A)])
        self.assertNotIn("synthetic-private-pin", json.dumps(result))

    def test_revoke_after_receiving_the_meeting_discards_the_url(self):
        self.pages[None] = page(timed(hangoutLink=MEET_A))

        def revoke(path, query, token):
            result = self.provider(path, query, token)
            if path == EVENT_PATH:
                del self.bindings[A, HOME]
            return result

        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_authorized$"):
            self.read(get=revoke)
        self.assertEqual(self.paths(), [PRIMARY_PATH, DETAIL_PATH, EVENT_PATH])

    def test_fractions_are_rounded_outward_only_on_the_wire(self):
        args = {**ARGS, "time_min": "2026-12-06T09:00:00.250+07:00", "time_max": "2026-12-06T09:00:00.500+07:00"}
        self.pages[None] = page(
            timed("ends-at-min", "2026-12-06T02:00:00.100Z", "2026-12-06T02:00:00.250Z"),
            timed("overlaps", "2026-12-06T02:00:00.200Z", "2026-12-06T02:00:00.300Z"),
            timed("starts-at-max", "2026-12-06T02:00:00.500Z", "2026-12-06T02:00:01.100Z"),
        )
        result = self.read(args)
        self.assertEqual((result["time_min"], result["time_max"]),
                         ("2026-12-06T02:00:00.250000Z", "2026-12-06T02:00:00.500000Z"))
        self.assertEqual([row["event_id"] for row in result["events"]], ["overlaps"])
        self.assertEqual((self.calls[2][1]["timeMin"], self.calls[2][1]["timeMax"]),
                         (START, "2026-12-06T02:00:01Z"))

    def test_all_day_uses_calendar_midnight_on_each_side_of_dst(self):
        self.pages[None] = page(
            all_day("spring-forward", "2026-03-08", "2026-03-09"),
            all_day("next-day", "2026-03-09", "2026-03-10"),
            zone="America/New_York",
        )
        # March 8 is 23 hours long in this calendar: 05:00Z to 04:00Z on March 9.
        for start, end, ids in (
            ("2026-03-08T04:00:00Z", "2026-03-08T05:00:00Z", []),
            ("2026-03-09T03:59:59Z", "2026-03-09T04:00:00Z", ["spring-forward"]),
            ("2026-03-09T04:00:00Z", "2026-03-09T04:00:01Z", ["next-day"]),
        ):
            with self.subTest(start=start, end=end):
                result = self.read({**ARGS, "calendar_id": PRIMARY_A, "time_min": start, "time_max": end})
                self.assertEqual(result["time_zone"], "America/New_York")
                self.assertEqual([row["event_id"] for row in result["events"]], ids)
                if ids == ["spring-forward"]:
                    self.assertEqual(result["events"][0]["end"], {"date": "2026-03-09"})
        self.assertEqual(self.paths(), [PRIMARY_PATH, PRIMARY_EVENTS] * 3)

    def test_repeated_hour_timed_events_use_their_explicit_offsets(self):
        self.pages[None] = page(
            timed("first-hour", "2026-11-01T01:15:00-04:00", "2026-11-01T01:45:00-04:00", zone="America/New_York"),
            timed("second-hour", "2026-11-01T01:15:00-05:00", "2026-11-01T01:45:00-05:00", zone="America/New_York"),
            zone="America/New_York",
        )
        result = self.read({**ARGS, "time_min": "2026-11-01T06:00:00Z", "time_max": "2026-11-01T07:00:00Z"})
        self.assertEqual([row["event_id"] for row in result["events"]], ["second-hour"])

    def test_uses_actual_expanded_occurrence_and_accepts_explicit_iana_zone_for_local_time(self):
        self.pages[None] = page(
            timed("normal-instance", "2026-12-06T09:30:00", "2026-12-06T10:00:00", zone="Asia/Barnaul",
                  recurringEventId="series"),
            timed("moved-instance", "2026-12-06T11:00:00+07:00", "2026-12-06T11:30:00+07:00",
                  recurringEventId="series", originalStartTime={"dateTime": "2026-12-07T09:30:00+07:00"}),
            {"id": "cancelled-instance", "status": "cancelled", "recurringEventId": "series"},
        )
        result = self.read()
        self.assertEqual([row["event_id"] for row in result["events"]], ["normal-instance", "moved-instance"])
        self.assertEqual(result["events"][0]["start"], {"dateTime": "2026-12-06T09:30:00", "timeZone": "Asia/Barnaul"})
        self.assertNotIn("originalStartTime", json.dumps(result))
        self.assertEqual((self.calls[2][1]["singleEvents"], self.calls[2][1]["showDeleted"]), ("true", "false"))

    def test_pagination_reuses_identical_wire_filters_even_after_an_empty_page(self):
        self.pages = {
            None: page(timed("out-of-range", "2026-12-06T00:00:00Z", START), nextPageToken=CURSOR),
            CURSOR: page(timed(), nextSyncToken="not-a-page-token"),
        }
        requests = []

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.fragment, timeout), ("https", "www.googleapis.com", "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            query = parse_qs(url.query, strict_parsing=True)
            self.assertTrue(all(len(values) == 1 for values in query.values()))
            params = {key: values[0] for key, values in query.items()}
            requests.append((url.path, params))
            return HTTPResult(json.dumps(self.provider(url.path, params, TOKEN_A)).encode())

        args = {**ARGS, "calendar_id": PRIMARY_A, "limit": 1}
        with patch.object(calendar._OPENER, "open", side_effect=open_get) as opened:
            first = self.read(args, get=calendar._get)
            self.assertEqual((first["events"], first["next_page_token"]), ([], CURSOR))
            self.assertEqual(opened.call_count, 2)
            second = self.read({**args, "page_token": first["next_page_token"]}, get=calendar._get)
            self.assertEqual([row["event_id"] for row in second["events"]], ["timed"])
            self.assertIsNone(second["next_page_token"])
            self.assertEqual(opened.call_count, 4)
        self.assertEqual([path for path, _ in requests], [PRIMARY_PATH, PRIMARY_EVENTS] * 2)
        self.assertEqual(requests[3][1], {**requests[1][1], "pageToken": CURSOR})

    def test_invalid_or_unbounded_intervals_fail_before_any_binding_resolution(self):
        invalid = (
            {"time_min": None}, {"time_max": None}, {"time_min": "2026-12-06"},
            {"time_min": "2026-12-06T09:00:00"}, {"time_min": "2026-12-06 09:00:00+07:00"},
            {"time_min": "2026-12-06T09:00:00+24:00"}, {"time_min": "2026-12-06T09:00:00+07:60"},
            {"time_min": "2026-12-06T09:00:00+0700"}, {"time_min": "2026-12-06T09:00:00.1234567+07:00"},
            {"time_min": "2026-02-29T09:00:00+07:00"}, {"time_max": "2026-12-06T10:00:00+08:00"},
            {"time_min": "2026-12-06T10:00:00+06:00", "time_max": "2026-12-06T10:00:00+07:00"},
            {"time_max": "2027-01-06T09:00:00.000001+07:00"}, {"time_min": "0001-01-01T00:00:00+07:00"},
            {"time_min": "9999-12-31T23:59:58Z", "time_max": "9999-12-31T23:59:59.999999Z"},
        )
        for fields in invalid:
            with self.subTest(fields=fields), self.assertRaisesRegex(calendar.ProviderError, "^calendar_invalid_interval$"):
                self.read({**ARGS, **fields})
        for args, code in (({**ARGS, "calendar_id": "primary"}, "calendar_invalid_id"),
                           ({**ARGS, "limit": 101}, "calendar_invalid_limit"),
                           ({**ARGS, "limit": True}, "calendar_invalid_limit"),
                           ({**ARGS, "page_token": "x" * 4097}, "calendar_invalid_page_token"),
                           ({**ARGS, "page_token": "url\n"}, "calendar_invalid_page_token"),
                           ({**ARGS, "sync_token": CURSOR}, "calendar_invalid_arguments"),
                           ({**ARGS, "time_zone": "UTC"}, "calendar_invalid_arguments")):
            with self.subTest(args=args), self.assertRaisesRegex(calendar.ProviderError, f"^{code}$"):
                self.read(args)
        self.assertEqual((self.calls, self.resolved), ([], []))

    def test_31_day_boundary_and_projection_limits(self):
        self.pages[None] = page(*(timed(f"event-{i}", summary="Я" * 1200) for i in range(100)))
        args = {**ARGS, "time_max": "2027-01-06T09:00:00+07:00", "limit": 100}
        result = self.read(args)
        self.assertEqual((result["time_max"], len(result["events"]), result["events"][0]["summary"]),
                         ("2027-01-06T02:00:00Z", 100, "Я" * 1024))
        self.assertEqual(self.calls[2][1]["maxResults"], 100)
        self.pages[None]["items"].append(timed("over-limit"))
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_invalid_page$"):
            self.read(args)
        self.pages[None] = page(timed(), nextPageToken="x" * 4097)
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_invalid_page_token$"):
            self.read(args)

    def test_invalid_event_times_fail_closed_instead_of_guessing(self):
        bad = (
            (timed(start="2026-12-06T03:00:00"), "Asia/Barnaul", "calendar_invalid_event_time"),
            (timed(start="2026-11-01T01:30:00", end="2026-11-01T02:30:00", zone="America/New_York"),
             "America/New_York", "calendar_invalid_event_time"),
            (timed(start="2026-03-08T02:30:00", end="2026-03-08T03:30:00", zone="America/New_York"),
             "America/New_York", "calendar_invalid_event_time"),
            (timed(start="2026-12-06T05:00:00Z"), "UTC", "calendar_invalid_event_time"),
            ({**timed(), "end": {"date": "2026-12-07"}}, "UTC", "calendar_invalid_event_time"),
            (all_day("invalid-date", "20261206", "2026-12-07"), "UTC", "calendar_invalid_event_time"),
            (all_day("zero-day", "2026-12-06", "2026-12-06"), "UTC", "calendar_invalid_event_time"),
            (all_day("unknown-zone", "2026-12-06", "2026-12-07"), None, "calendar_invalid_time_zone"),
            (all_day("invalid-zone", "2026-12-06", "2026-12-07"), "../UTC", "calendar_invalid_time_zone"),
        )
        for event, zone, code in bad:
            self.pages[None] = page(event, zone=zone)
            with self.subTest(event=event, zone=zone), self.assertRaisesRegex(calendar.ProviderError, f"^{code}$"):
                self.read()

    def test_needs_both_scope_families_exact_subject_and_verified_account(self):
        for binding in (replace(self.binding, subject=B), replace(self.binding, client=TELEGRAM),
                        replace(self.binding, scopes=frozenset({CALENDAR_SCOPE})),
                        replace(self.binding, scopes=frozenset({EVENT_SCOPE}))):
            with self.subTest(binding=binding), self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_authorized$"):
                self.read(resolve=lambda *_: binding)
        self.assertEqual(self.calls, [])
        self.bindings[A, HOME] = replace(self.binding, token=TOKEN_B)
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_account_mismatch$"):
            self.read()
        self.assertEqual(self.paths(), [PRIMARY_PATH])
        self.calls.clear()
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_http_404$"):
            self.read(subject=B)
        self.assertEqual(self.paths(), [PRIMARY_PATH, DETAIL_PATH])

    def test_checks_secondary_id_and_data_owner_before_and_after_events(self):
        for mismatched in (entry(SECONDARY, owner=EMAIL_B), entry("another@example.test", owner=EMAIL_A),
                           entry(SECONDARY, owner=EMAIL_A, role="reader"), entry(SECONDARY, owner=EMAIL_A, deleted=True)):
            self.secondary = mismatched
            self.calls.clear()
            with self.subTest(entry=mismatched), self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_owned$"):
                self.read()
            self.assertEqual(self.paths(), [PRIMARY_PATH, DETAIL_PATH])
        self.secondary = entry(SECONDARY, owner=EMAIL_A)
        self.after_secondary = entry(SECONDARY, owner=EMAIL_B)
        self.calls.clear()
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_owned$"):
            self.read()
        self.assertEqual(self.paths(), [PRIMARY_PATH, DETAIL_PATH, EVENT_PATH, DETAIL_PATH])
        self.calls.clear()
        self.pages[None]["accessRole"] = "reader"
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_owned$"):
            self.read()
        self.assertEqual(self.paths(), [PRIMARY_PATH, DETAIL_PATH, EVENT_PATH])

    def test_revalidates_around_all_gets_and_discards_data_after_revoke_or_remap(self):
        for stop in range(1, 9):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_authorized$"):
                self.read(resolve=revoke)
            self.assertEqual(len(self.calls), stop // 2)
        self.calls.clear()

        def remap(path, query, token):
            result = self.provider(path, query, token)
            if path == EVENT_PATH:
                self.bindings[A, HOME] = replace(self.binding, generation=2)
            return result

        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_authority_changed$"):
            self.read(get=remap)
        self.assertEqual(self.paths(), [PRIMARY_PATH, DETAIL_PATH, EVENT_PATH])

    def test_r5_batch_and_dispatch_use_exact_operation_scope_and_resource(self):
        principal = {"subject": A, "client": HOME, "session": "fixture",
                     "resource": "https://api.lenarsalimov.ru/luch/core/mcp"}
        resource_b = {**principal, "resource": "https://api.lenarsalimov.ru/luch/mcp"}
        authority = Batch([calendar.LIST_EVENTS, OPERATION])
        authority.grant(principal, calendar.LIST_EVENTS, self.binding)
        args = {**ARGS, "calendar_id": PRIMARY_A}
        self.pages[None] = page(timed(hangoutLink=MEET_A))
        command = req(OPERATION, args, p=principal)
        catalog = req("__catalog", p=principal)
        replies = [HTTPResult(json.dumps(record).encode()) for record in (self.primary, self.pages[None])]
        with patch.object(calendar._OPENER, "open", side_effect=replies) as opened:
            self.assertEqual(bridge.dispatch(command, authority), {"ok": False, "error": "provider_not_authorized"})
            no_events = replace(self.binding, scopes=frozenset({CALENDAR_SCOPE}))
            authority.grant(principal, OPERATION, no_events)
            self.assertEqual(bridge.dispatch(command, authority), {"ok": False, "error": "calendar_not_authorized"})
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [calendar.LIST_EVENTS])
            authority.grant(principal, OPERATION, self.binding)
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"],
                             sorted((calendar.LIST_EVENTS, OPERATION)))
            self.assertEqual(bridge.dispatch(req(OPERATION, args, p=resource_b), authority),
                             {"ok": False, "error": "provider_not_authorized"})
            opened.assert_not_called()
            authority.calls.clear()
            result = bridge.dispatch(command, authority)
            self.assertTrue(result["ok"])
            self.assertEqual(result["result"]["events"][0]["event_id"], "timed")
            self.assertEqual(result["result"]["events"][0]["meeting_url"], MEET_A)
            self.assertEqual(opened.call_count, 2)
        self.assertEqual(authority.calls, [(principal, OPERATION)] * 6)

        telegram = {**resource_b, "client": TELEGRAM, "session": "fixture-telegram"}
        authority.grant(telegram, OPERATION, self.bindings[A, TELEGRAM])
        replies = [HTTPResult(json.dumps(record).encode()) for record in (self.primary, self.pages[None])]
        with patch.object(calendar._OPENER, "open", side_effect=replies) as opened:
            self.assertEqual(bridge.dispatch(req(OPERATION, args, p=telegram), authority), result)
            self.assertEqual(opened.call_count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
