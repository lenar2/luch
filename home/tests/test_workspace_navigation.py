from datetime import datetime
import unittest

from home.app import google_calendar_read as calendar
from home.app import google_drive_metadata as drive


class WorkspaceNavigationTest(unittest.TestCase):
    def test_calendar_and_drive_project_verified_links_to_each_client(self):
        day_start = "2026-12-09T00:00:00+07:00"
        day_end = "2026-12-10T00:00:00+07:00"
        calendar_id = "fixture@example.test"
        file_id = "fixture_owned_file"
        event_url = "https://calendar.google.com/calendar/event?eid=ZXZlbnQ="
        file_url = f"https://drive.google.com/file/d/{file_id}/view?usp=drivesdk"
        calls = []

        def cal_get(path, query, token):
            calls.append((path, token))
            if path.endswith("/calendarList/primary"):
                return {"id": calendar_id, "primary": True, "accessRole": "owner"}
            self.assertIn("htmlLink", query["fields"])
            return {"accessRole": "owner", "timeZone": "Asia/Barnaul", "items": [
                {"id": "event", "start": {"dateTime": "2026-12-09T10:00:00+07:00"},
                 "end": {"dateTime": "2026-12-09T11:00:00+07:00"},
                 "htmlLink": event_url}
            ]}

        def drive_get(path, query, token):
            calls.append((path, token))
            if path == drive.ABOUT_PATH:
                return {"user": {"permissionId": "owner"}}
            self.assertIn("webViewLink", query["fields"])
            return {"files": [
                {"id": file_id, "name": "Agenda", "ownedByMe": True, "owners": [{"permissionId": "owner"}],
                 "shared": False, "trashed": False, "webViewLink": file_url}
            ]}

        snapshots = []
        for client in ("home", "telegram"):
            cal_binding = calendar.Binding(
                "account-a", client, "google-calendar", 1, calendar_id, calendar_id,
                frozenset({calendar.SCOPE + "calendar.readonly"}), "calendar-token",
            )
            drive_binding = drive.Binding(
                "account-a", client, "google-drive", 1, "owner",
                frozenset({drive.METADATA_SCOPE}), "drive-token",
            )
            events = calendar.execute(
                "account-a", client, calendar.LIST_EVENTS_IN_RANGE,
                {"calendar_id": calendar_id, "time_min": day_start, "time_max": day_end},
                resolve=lambda *_: cal_binding, get=cal_get,
                now=lambda: datetime.fromisoformat(day_start),
            )
            files = drive.execute(
                "account-a", client, drive.SEARCH_FILES, {"name_prefix": "Agenda"},
                resolve=lambda *_: drive_binding, get=drive_get,
            )
            snapshots.append((events["events"][0]["open_url"], files["files"][0]["open_url"]))
        self.assertEqual(snapshots, [(event_url, file_url)] * 2)
        self.assertEqual(len(calls), 8)

    def test_alternate_or_wrong_file_urls_are_omitted(self):
        start = {"date": "2026-12-09"}
        end = {"date": "2026-12-10"}
        for link in ("https://calendar.google.com.example.test/calendar/event?eid=x",
                     "https://calendar.google.com/calendar/event?eid=x&continue=y",
                     "javascript:alert(1)", None):
            item = calendar._event({"id": "event", "start": start, "end": end, "htmlLink": link})
            self.assertNotIn("open_url", item)
        for link in ("https://drive.google.com/file/d/other/view",
                     "https://drive.google.com/open?id=owned&id=other",
                     "https://drive.google.com/open?id=owned&redirect=x",
                     "https://drive.google.com@example.test/open?id=owned", None):
            self.assertNotIn("open_url", drive._file_metadata({"id": "owned", "webViewLink": link}))
