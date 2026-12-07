import unittest
from datetime import datetime, timezone
from app import google_calendar_read as cal
from app.google_calendar_availability import find_free_slots

BASE = {"calendar_ids": ["one", "two"], "time_min": "2026-03-29T00:00:00Z",
        "time_max": "2026-03-30T00:00:00Z", "time_zone": "Europe/Berlin",
        "working_windows": [{"start": "2026-03-29T09:00:00", "end": "2026-03-29T13:00:00"}],
        "duration_minutes": 45, "max_slots": 3}
BIND = cal.Binding("s", "c", "conn", 1, "x@example.com", "one",
                   frozenset([cal.SCOPE+"calendar.readonly"]), "token")

def event(id, start, end, **extra):
    def val(x):
        return {"dateTime": x} if "T" in x else {"date": x}
    return {"id": id, "start": val(start), "end": val(end), "status": "confirmed", **extra}

def run(rows, args=None, fail=None, revoke=False):
    state = {"binding": BIND, "calls": 0}
    def resolve(*_):
        return state["binding"]
    def get(path, query, token):
        if path.endswith("/calendarList/primary"):
            return {"id": "one", "primary": True, "accessRole": "owner"}
        if "/calendarList/" in path:
            return {"id": "two", "accessRole": "owner", "dataOwner": "x@example.com"}
        state["calls"] += 1
        assert "transparency" in query["fields"] and query["singleEvents"] == "true"
        cid = path.split("/")[-2]
        if fail == cid:
            raise cal.ProviderError("fixture_error")
        if revoke:
            state["binding"] = None
        return {"accessRole": "owner", "timeZone": "Europe/Berlin", **rows.get((cid, query.get("pageToken")), {})}
    return find_free_slots("s", "c", {**BASE, **(args or {})}, resolve=resolve, get=get,
                           now=lambda: datetime(2026, 3, 29, tzinfo=timezone.utc))

class AvailabilityTests(unittest.TestCase):
    def test_overlap_pagination_transparent_cancelled_dst(self):
        r = run({("one",None): {"items":[event("a","2026-03-29T09:00:00+02:00","2026-03-29T10:00:00+02:00")],"nextPageToken":"p"},
                 ("one","p"): {"items":[event("b","2026-03-29T10:00:00+02:00","2026-03-29T11:00:00+02:00",transparency="transparent"),
                                       {"id":"cancel","status":"cancelled"}]},
                 ("two",None): {"items":[event("c","2026-03-29T09:30:00+02:00","2026-03-29T10:15:00+02:00")]}})
        self.assertEqual(r["status"],"available")
        self.assertEqual([x["start"] for x in r["slots"]],["2026-03-29T10:15:00+02:00","2026-03-29T11:00:00+02:00","2026-03-29T11:45:00+02:00"])
        self.assertNotIn("summary",str(r))
    def test_all_day_exclusive(self):
        self.assertEqual(run({("one",None):{"items":[event("all","2026-03-29","2026-03-30")]}})["status"],"no_matching_slot")
        self.assertEqual(run({("one",None):{"items":[event("prev","2026-03-28","2026-03-29")]}})["status"],"available")
    def test_incomplete(self):
        r=run({("one",None):{"nextPageToken":"p"}},{"max_pages":1})
        self.assertEqual((r["status"],r["slots"]),("unknown",[]))
    def test_failed_calendar(self):
        self.assertEqual(run({},fail="two")["status"],"unknown")
    def test_unknown_busy(self):
        self.assertEqual(run({("one",None):{"items":[event("x","2026-03-29T10:00:00+02:00","2026-03-29T11:00:00+02:00",transparency="other")]}})["status"],"unknown")
    def test_revoked(self):
        r=run({},revoke=True)
        self.assertEqual((r["reason"],r["coverage"],r["slots"]),("calendar_authority_changed",[],[]))
    def test_ambiguous_window(self):
        with self.assertRaises(cal.ProviderError):
            run({},{"working_windows":[{"start":"2026-03-29T02:15:00","end":"2026-03-29T04:00:00"}]})
    def test_loop(self):
        r=run({("one",None):{"nextPageToken":"p"},("one","p"):{"nextPageToken":"p"}})
        self.assertEqual(r["coverage"][0]["reason"],"pagination_loop")
    def test_unspecified_end(self):
        self.assertEqual(run({("one",None):{"items":[event("x","2026-03-29T10:00:00+02:00","2026-03-29T11:00:00+02:00",endTimeUnspecified=True)]}})["status"],"unknown")
    def test_empty_calendars(self):
        r=run({})
        self.assertEqual(r["slots"][0]["start"],"2026-03-29T09:00:00+02:00")
        self.assertEqual(len(r["slots"]),3)

    def test_fractional_lower_bound_uncertain_end(self):
        args = {"calendar_ids":["one"], "time_min":"2026-03-29T08:00:00.500Z",
                "time_max":"2026-03-29T12:00:00Z", "time_zone":"UTC",
                "working_windows":[{"start":"2026-03-29T08:00:00.500Z","end":"2026-03-29T12:00:00Z"}],
                "duration_minutes":60,"max_slots":10}
        for extra, expected in (({"endTimeUnspecified":True},"unknown"),
                                ({"endTimeUnspecified":False},"available"),
                                ({"endTimeUnspecified":True,"transparency":"transparent"},"available"),
                                ({"endTimeUnspecified":None},"unknown")):
            with self.subTest(extra=extra):
                row=event("edge","2026-03-29T07:00:00Z","2026-03-29T08:00:00.250Z",**extra)
                r=run({("one",None):{"items":[row]}},args)
                self.assertEqual(r["status"],expected)
                self.assertEqual(len(r["slots"]),0 if expected=="unknown" else 3)
    def test_legacy_range_filter_unchanged(self):
        lo=cal._instant("2026-03-29T08:00:00.500Z","fixture")
        hi=cal._instant("2026-03-29T12:00:00Z","fixture")
        row=event("edge","2026-03-29T07:00:00Z","2026-03-29T08:00:00.250Z",endTimeUnspecified=True)
        page={"timeZone":"UTC","items":[row]}
        self.assertEqual(cal._events_in_range(page,"one",lo,hi,100)["events"],[])

if __name__ == "__main__":
    unittest.main()
