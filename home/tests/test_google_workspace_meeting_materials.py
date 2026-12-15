"""The shared dispatch returns the chosen meeting and material under separate grants."""

from dataclasses import replace
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from home.app import core_inbox_bridge as bridge
from home.app import google_calendar_read as calendar
from home.app import google_drive_metadata as drive

from .test_core_native_read import Authority, req
from .test_google_calendar_event_range import ARGS, PRIMARY_EVENTS, page, timed
from .test_google_calendar_read import (
    A, B, HOME, TELEGRAM, CALENDAR_SCOPE, EVENT_SCOPE, EMAIL_A, PRIMARY_A, PRIMARY_PATH, entry,
)
from .test_google_drive_metadata import FILE_ID, DETAIL_PATH, PERMISSION_A, HTTPResult, owned

EVENT = "https://www.google.com/calendar/event?eid=Zml4dHVyZQ"
MEET = "https://meet.google.com/abc-defg-hij"
MATERIAL = f"https://drive.google.com/file/d/{FILE_ID}/view"
HOME_PRINCIPAL = {"subject": A, "client": HOME, "session": "fixture-home",
                  "resource": "https://api.lenarsalimov.ru/luch/core/mcp"}
TELEGRAM_PRINCIPAL = {"subject": A, "client": TELEGRAM, "session": "fixture-telegram",
                      "resource": "https://api.lenarsalimov.ru/luch/mcp"}


class MeetingMaterialsTest(unittest.TestCase):
    def setUp(self):
        self.authority = Authority()
        self.requests = []
        self.event_link = EVENT
        self.room = MEET
        for principal in (HOME_PRINCIPAL, TELEGRAM_PRINCIPAL):
            client = principal["client"]
            self.authority.grant(principal, calendar.LIST_EVENTS_IN_RANGE, calendar.Binding(
                A, client, "calendar-a", 1, EMAIL_A, PRIMARY_A,
                frozenset((CALENDAR_SCOPE, EVENT_SCOPE)), "calendar-fixture-" + client,
            ))
            self.authority.grant(principal, drive.GET_FILE, drive.Binding(
                A, client, "drive-a", 1, PERMISSION_A,
                frozenset((drive.METADATA_SCOPE,)), "drive-fixture-" + client,
            ))
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)
        self.enterContext(patch.object(calendar._OPENER, "open", side_effect=self.provider))
        self.enterContext(patch.object(drive._OPENER, "open", side_effect=self.provider))

    def provider(self, request, *, timeout):
        url = urlsplit(request.full_url)
        self.assertEqual((request.method, request.data, url.scheme, url.netloc, timeout),
                         ("GET", None, "https", "www.googleapis.com", 10))
        path = url.path
        token = request.get_header("Authorization")
        self.requests.append((path, token))
        if path == PRIMARY_PATH:
            body = entry(PRIMARY_A, primary=True)
        elif path == PRIMARY_EVENTS:
            mask = parse_qs(url.query)["fields"][0]
            attachments = [{"fileId": FILE_ID, "fileUrl": MATERIAL + "?resourcekey=private-fixture"}]
            extras = {"attachments": attachments} if "attachments(fileId,fileUrl)" in mask else {}
            if "htmlLink" in mask.split(","):
                extras["htmlLink"] = self.event_link
            body = page(timed("selected-meeting", hangoutLink=self.room, **extras))
        elif path == drive.ABOUT_PATH:
            body = {"user": {"permissionId": PERMISSION_A}}
        else:
            self.assertEqual(path, DETAIL_PATH)
            fields = parse_qs(url.query)["fields"][0].split(",")
            body = owned(webViewLink=MATERIAL + "?usp=drivesdk") if "webViewLink" in fields else owned()
        return HTTPResult(json.dumps(body).encode())

    def meeting(self, principal):
        return bridge.dispatch(req(calendar.LIST_EVENTS_IN_RANGE, {**ARGS, "calendar_id": PRIMARY_A},
                                   p=principal), self.authority)

    def material(self, principal, file_id=FILE_ID):
        return bridge.dispatch(req(drive.GET_FILE, {"file_id": file_id}, p=principal), self.authority)

    def test_both_clients_keep_the_same_meeting_and_explicit_material(self):
        for principal in (HOME_PRINCIPAL, TELEGRAM_PRINCIPAL):
            client = principal["client"]
            with self.subTest(client=client):
                self.requests.clear()
                event, file = self.meeting(principal), self.material(principal)
                self.assertTrue(event["ok"] and file["ok"])
                self.assertEqual(event["result"]["events"][0]["event_id"], "selected-meeting")
                self.assertEqual(event["result"]["events"][0]["meeting_url"], MEET)
                self.assertEqual(file["result"]["file"]["file_id"], FILE_ID)
                self.assertEqual(file["result"]["file"]["web_view_url"], MATERIAL)
                self.assertEqual(self.requests, [
                    (PRIMARY_PATH, "Bearer calendar-fixture-" + client),
                    (PRIMARY_EVENTS, "Bearer calendar-fixture-" + client),
                    (drive.ABOUT_PATH, "Bearer drive-fixture-" + client),
                    (DETAIL_PATH, "Bearer drive-fixture-" + client),
                ])

    def test_both_clients_can_resolve_the_attachment_from_the_event(self):
        for principal in (HOME_PRINCIPAL, TELEGRAM_PRINCIPAL):
            with self.subTest(client=principal["client"]):
                self.requests.clear()
                event = self.meeting(principal)["result"]["events"][0]
                self.assertEqual((event["event_id"], event["meeting_url"]), ("selected-meeting", MEET))
                file_id, = event["drive_attachment_file_ids"]
                self.assertNotIn(MATERIAL, json.dumps(event))
                self.assertNotIn("private-fixture", json.dumps(event))
                self.assertEqual([path for path, _ in self.requests], [PRIMARY_PATH, PRIMARY_EVENTS])
                file = self.material(principal, file_id)["result"]["file"]
                self.assertEqual((file["file_id"], file["web_view_url"]), (FILE_ID, MATERIAL))
                self.assertEqual([path for path, _ in self.requests],
                                 [PRIMARY_PATH, PRIMARY_EVENTS, drive.ABOUT_PATH, DETAIL_PATH])

    def test_calendar_success_does_not_authorize_material_read(self):
        event = self.meeting(TELEGRAM_PRINCIPAL)["result"]["events"][0]
        self.assertEqual(event["meeting_url"], MEET)
        file_id, = event["drive_attachment_file_ids"]
        self.authority.grants.pop((tuple(TELEGRAM_PRINCIPAL.values()), drive.GET_FILE))
        denied = {"ok": False, "error": "provider_not_authorized"}
        self.assertEqual(self.material(TELEGRAM_PRINCIPAL, file_id), denied)
        self.assertEqual(self.material({**HOME_PRINCIPAL, "subject": B}, file_id), denied)
        self.assertEqual([path for path, _ in self.requests], [PRIMARY_PATH, PRIMARY_EVENTS])
        self.assertEqual(self.material(HOME_PRINCIPAL)["result"]["file"]["web_view_url"], MATERIAL)

    def test_calendar_card_is_independent_of_meet_and_never_opens_drive(self):
        self.room = None
        for principal in (HOME_PRINCIPAL, TELEGRAM_PRINCIPAL):
            with self.subTest(client=principal["client"]):
                self.requests.clear()
                event, = self.meeting(principal)["result"]["events"]
                self.assertEqual(event.get("event_url"), EVENT)
                self.assertNotIn("meeting_url", event)
                self.assertEqual([path for path, _ in self.requests], [PRIMARY_PATH, PRIMARY_EVENTS])

    def test_material_keys_refer_to_one_checked_file_on_both_clients(self):
        for principal in (HOME_PRINCIPAL, TELEGRAM_PRINCIPAL):
            with self.subTest(client=principal["client"]):
                self.requests.clear()
                event, = self.meeting(principal)["result"]["events"]
                file_id, = event["drive_attachment_file_ids"]
                file = self.material(principal, file_id)["result"]["file"]
                self.assertEqual(
                    (event.get("event_url"), event["meeting_url"], event.get("drive_attachment_ids"),
                     file["file_id"], file.get("file_url"), file["web_view_url"]),
                    (EVENT, MEET, [FILE_ID], FILE_ID, MATERIAL, MATERIAL),
                )
                self.assertNotIn("private-fixture", json.dumps(event))
                self.assertNotIn("usp=", json.dumps(file))
                self.assertEqual([path for path, _ in self.requests],
                                 [PRIMARY_PATH, PRIMARY_EVENTS, drive.ABOUT_PATH, DETAIL_PATH])

    def test_invalid_calendar_link_never_becomes_a_meeting_link(self):
        for value in (None, {}, "", "https://www.google.com/calendar/event?eid=", EVENT + "&eid=other",
                      EVENT + "&authuser=1", EVENT + "#other", EVENT + "%0a", EVENT + " x", MEET,
                      EVENT.replace("www.google.com", "calendar.google.com@invalid.example"),
                      EVENT.replace("https:", "http:"), EVENT.replace("event?", "event/other?")):
            with self.subTest(link=value):
                self.event_link = value
                event, = self.meeting(HOME_PRINCIPAL)["result"]["events"]
                self.assertNotIn("event_url", event)
                self.assertEqual(event["meeting_url"], MEET)
