"""Exercise the Calendar-to-Drive reference on the existing owner-scoped reads."""

from dataclasses import replace
from datetime import datetime, timezone
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl, quote, urlsplit

from home.app import core_inbox_bridge as bridge, google_calendar_read as calendar, google_drive_metadata as drive

from .test_google_calendar_read import A, B, HOME, TELEGRAM, EMAIL_A, EMAIL_B, PRIMARY_A, PRIMARY_B
from .test_core_native_read import Authority, req
from .test_google_calendar_read import CALENDAR_SCOPE, EVENT_SCOPE, HTTPResult, PRIMARY_PATH, entry
from .test_google_drive_metadata import PERMISSION_A, PERMISSION_B, FILE_ID, owned


START = "2026-12-06T03:00:00Z"
END = "2026-12-06T03:45:00Z"
FOREIGN_FILE = "fixture-owner-b"
FILE_LINK = f"https://drive.google.com/file/d/{FILE_ID}/view"
EVENT_LINK = "https://www.google.com/calendar/event?eid=Zml4dHVyZQ"
ATTACHMENT_URL = "https://other.example.test/attachment-with-private-query"
EVENT_FIELDS = "attachments(fileId)"


class MeetingMaterialsTest(unittest.TestCase):
    def setUp(self):
        scopes = frozenset((CALENDAR_SCOPE, EVENT_SCOPE))
        self.calendars = {
            A: calendar.Binding(A, HOME, "calendar-a", 1, EMAIL_A, PRIMARY_A, scopes, "cal-a"),
            B: calendar.Binding(B, HOME, "calendar-b", 1, EMAIL_B, PRIMARY_B, scopes, "cal-b"),
        }
        self.drives = {
            A: drive.Binding(A, HOME, "drive-a", 1, PERMISSION_A, frozenset((drive.METADATA_SCOPE,)), "drive-a"),
            B: drive.Binding(B, HOME, "drive-b", 1, PERMISSION_B, frozenset((drive.METADATA_SCOPE,)), "drive-b"),
        }
        self.attachments = [
            {"fileId": FILE_ID, "fileUrl": ATTACHMENT_URL, "title": "Untrusted title"},
            {"fileId": FOREIGN_FILE},
            {"fileId": FILE_ID},
            {"fileId": "https://other.example.test/file"},
            {"fileId": ".."},
            {"fileUrl": ATTACHMENT_URL},
            None,
        ]
        self.calls = []
        network = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(network.assert_not_called)

    def calendar_provider(self, path, query, token):
        self.calls.append(("calendar", path, token))
        if path == PRIMARY_PATH:
            return entry({"cal-a": PRIMARY_A, "cal-b": PRIMARY_B}[token], primary=True)
        if token == "cal-b":
            self.assertEqual(path, calendar.CALENDAR_LIST + "/" + quote(PRIMARY_A, safe=""))
            return entry(PRIMARY_A, owner=EMAIL_A, role="reader")
        self.assertEqual(token, "cal-a")
        self.assertEqual(path, f"/calendar/v3/calendars/{quote(PRIMARY_A, safe='')}/events")
        meeting = {"id": "meeting-one", "summary": "Встреча", "status": "confirmed", "htmlLink": EVENT_LINK,
                   "start": {"dateTime": START}, "end": {"dateTime": END}}
        if EVENT_FIELDS in query["fields"]:
            meeting["attachments"] = self.attachments
        return {"accessRole": "owner", "timeZone": "UTC", "items": [meeting,
                {"id": "cancelled", "status": "cancelled", "attachments": [{"fileId": "cancelled-doc"}]}]}

    def drive_provider(self, path, query, token):
        self.calls.append(("drive", path, token))
        owner = {"drive-a": PERMISSION_A, "drive-b": PERMISSION_B}[token]
        if path == drive.ABOUT_PATH:
            return {"user": {"permissionId": owner}}
        if path == drive.FILES_PATH + "/" + FILE_ID:
            return owned(webViewLink=FILE_LINK)
        if path == drive.FILES_PATH + "/" + FOREIGN_FILE:
            return owned(FOREIGN_FILE, owner=PERMISSION_B, name="Private material")
        self.fail(f"Unexpected provider path {path}")

    def calendar_read(self, operation, client=HOME, subject=A, resolve=None):
        def resolver(current_subject, current_client, current_operation):
            self.assertEqual((current_subject, current_client, current_operation), (subject, client, operation))
            binding = self.calendars.get(current_subject)
            return replace(binding, client=current_client) if binding else None

        args = {"calendar_id": PRIMARY_A}
        if operation == calendar.LIST_EVENTS_IN_RANGE:
            args.update(time_min="2026-12-06T02:30:00Z", time_max="2026-12-06T04:00:00Z")
        return calendar.execute(subject, client, operation, args, resolve=resolve or resolver,
                                get=self.calendar_provider, now=lambda: datetime(2026, 12, 6, tzinfo=timezone.utc))

    def drive_read(self, file_id, client=HOME, subject=A, resolve=None):
        def resolver(current_subject, current_client, operation):
            self.assertEqual((current_subject, current_client, operation), (subject, client, drive.GET_FILE))
            binding = self.drives.get(current_subject)
            return replace(binding, client=current_client) if binding else None

        return drive.execute(subject, client, drive.GET_FILE, {"file_id": file_id},
                             resolve=resolve or resolver, get=self.drive_provider)["file"]

    def test_exact_meeting_file_in_both_surfaces_with_existing_provider_checks(self):
        for operation, client in ((calendar.LIST_EVENTS, HOME), (calendar.LIST_EVENTS_IN_RANGE, TELEGRAM)):
            with self.subTest(operation=operation, client=client):
                self.calls.clear()
                meeting, = self.calendar_read(operation, client)["events"]
                self.assertEqual(meeting["event_id"], "meeting-one")
                self.assertEqual(meeting["event_url"], EVENT_LINK)
                self.assertEqual(meeting["drive_attachment_ids"], [FILE_ID, FOREIGN_FILE])
                self.assertNotIn(ATTACHMENT_URL, json.dumps(meeting))
                self.assertNotIn("Untrusted title", json.dumps(meeting))
                self.assertEqual([service for service, _, _ in self.calls], ["calendar", "calendar"])
                material = self.drive_read(meeting["drive_attachment_ids"][0], client)
                self.assertEqual((material["file_id"], material["file_url"]), (FILE_ID, FILE_LINK))
                self.assertEqual([service for service, _, _ in self.calls], ["calendar", "calendar", "drive", "drive"])

    def test_calendar_visibility_does_not_grant_drive_access(self):
        meeting, = self.calendar_read(calendar.LIST_EVENTS)["events"]
        file_id = meeting["drive_attachment_ids"][1]
        with self.assertRaisesRegex(drive.ProviderError, "^drive_file_unavailable$"):
            self.drive_read(file_id)
        with self.assertRaisesRegex(drive.ProviderError, "^drive_file_unavailable$"):
            self.drive_read(FILE_ID, subject=B)

    def test_revoked_drive_binding_denies_before_get(self):
        meeting, = self.calendar_read(calendar.LIST_EVENTS)["events"]
        previous = len(self.calls)
        with self.assertRaisesRegex(drive.ProviderError, "^drive_not_authorized$"):
            self.drive_read(meeting["drive_attachment_ids"][0], resolve=lambda *_: None)
        self.assertEqual(len(self.calls), previous)

    def test_calendar_revocation_after_events_drops_the_whole_result(self):
        def resolver(*_):
            return self.calendars[A] if len(self.calls) < 2 else None

        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_not_authorized$"):
            self.calendar_read(calendar.LIST_EVENTS, resolve=resolver)
        self.assertEqual([service for service, _, _ in self.calls], ["calendar", "calendar"])

    def test_owned_calendar_required_before_reading_any_attachments(self):
        with self.assertRaisesRegex(calendar.ProviderError, "^calendar_"):
            self.calendar_read(calendar.LIST_EVENTS, subject=B)
        self.assertTrue(all(not path.endswith("/events") for _, path, _ in self.calls))

    def test_missing_malformed_or_excessive_references_keep_the_meeting(self):
        for value in (None, {"fileId": FILE_ID}, [], [{"fileId": "root"}], [{"fileId": FILE_ID}] * 26):
            with self.subTest(value=type(value).__name__):
                self.attachments = value
                meeting, = self.calendar_read(calendar.LIST_EVENTS)["events"]
                self.assertEqual(meeting["event_id"], "meeting-one")
                self.assertNotIn("drive_attachment_ids", meeting)

    def test_drive_remap_after_get_keeps_reference_but_withholds_file(self):
        meeting, = self.calendar_read(calendar.LIST_EVENTS)["events"]
        start = len(self.calls)
        def resolver(*_):
            binding = self.drives[A]
            return binding if len(self.calls) - start < 2 else replace(binding, generation=2)

        with self.assertRaisesRegex(drive.ProviderError, "^drive_authority_changed$"):
            self.drive_read(meeting["drive_attachment_ids"][0], resolve=resolver)


    def test_existing_core_dispatch_uses_both_resource_envelopes_and_separate_grants(self):
        def opener(provider):
            def get(request, timeout):
                url = urlsplit(request.full_url)
                self.assertEqual((url.scheme, url.netloc), ("https", "www.googleapis.com"))
                self.assertEqual((request.get_method(), request.data), ("GET", None))
                token = request.get_header("Authorization").removeprefix("Bearer ")
                result = provider(url.path, dict(parse_qsl(url.query)), token)
                return HTTPResult(json.dumps(result).encode())
            return get

        for client, resource in ((HOME, "https://api.lenarsalimov.ru/luch/core/mcp"),
                                 (TELEGRAM, "https://api.lenarsalimov.ru/luch/mcp")):
            with self.subTest(client=client, resource=resource):
                authority = Authority()
                principal = {"subject": A, "client": client, "session": "fixture", "resource": resource}
                authority.grant(principal, calendar.LIST_EVENTS_IN_RANGE, replace(self.calendars[A], client=client))
                args = {"calendar_id": PRIMARY_A, "time_min": "2026-12-06T02:30:00Z", "time_max": "2026-12-06T04:00:00Z"}
                with patch.object(calendar._OPENER, "open", side_effect=opener(self.calendar_provider)), \
                        patch.object(drive._OPENER, "open", side_effect=opener(self.drive_provider)) as opened:
                    result = bridge.dispatch(req(calendar.LIST_EVENTS_IN_RANGE, args, p=principal), authority)
                    self.assertTrue(result["ok"])
                    meeting, = result["result"]["events"]
                    file_request = req(drive.GET_FILE, {"file_id": meeting["drive_attachment_ids"][0]}, p=principal)
                    self.assertEqual(bridge.dispatch(file_request, authority),
                                     {"ok": False, "error": "provider_not_authorized"})
                    opened.assert_not_called()
                    authority.grant(principal, drive.GET_FILE, replace(self.drives[A], client=client))
                    result = bridge.dispatch(file_request, authority)
                    self.assertTrue(result["ok"])
                    self.assertEqual(result["result"]["file"]["file_url"], FILE_LINK)
                    self.assertEqual(opened.call_count, 2)
