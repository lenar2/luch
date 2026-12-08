import unittest

from office_evidence import availability_review, calendar_snapshot_view


def event(start_hour, end_hour, source="export-a", **overrides):
    return {"calendar_ref": "work", "event_ref": "event-1", "title": "Meeting",
            "start": f"2026-12-08T{start_hour:02}:00:00Z", "end": f"2026-12-08T{end_hour:02}:00:00Z",
            "status": "confirmed", "blocking": True, "source_ref": source, **overrides}


def review(*events):
    return availability_review({
        "window_start": "2026-12-08T09:00:00Z", "window_end": "2026-12-08T14:00:00Z",
        "duration_minutes": 60, "calendars": [{"calendar_ref": "work", "coverage_complete": True, "source_ref": "export-a"}],
        "events": list(events),
    })


class CalendarAvailabilityTest(unittest.TestCase):
    def test_corroborating_sources_preserve_occupied_interval_and_both_refs(self):
        events = (event(10, 11), event(10, 11, "export-b"))
        result = review(*events)
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(len(result["known_busy_intervals"]), 1)
        self.assertEqual(result["common_free_intervals_if_complete"], [
            {"from": "2026-12-08T09:00:00+00:00", "through": "2026-12-08T10:00:00+00:00"},
            {"from": "2026-12-08T11:00:00+00:00", "through": "2026-12-08T14:00:00+00:00"}])
        snapshot = calendar_snapshot_view({"window_start": "2026-12-08T09:00:00Z", "window_end": "2026-12-08T14:00:00Z", "events": list(reversed(events))})
        self.assertEqual(len(snapshot["events"]), 1)
        self.assertEqual(snapshot["duplicates"][0]["source_refs"], ["export-a", "export-b"])

    def test_conflict_entirely_before_or_at_window(self):
        result = review(event(7, 8), event(7, 9, "export-b"))
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(len(result["common_free_intervals_if_complete"]), 1)

    def test_conflicting_variant_overlaps_window(self):
        result = review(event(7, 8), event(8, 10, "export-b"))
        self.assertFalse(result["coverage_complete"])
        self.assertIsNone(result["common_free_intervals_if_complete"])

    def test_undeclared_calendar_outside_window(self):
        self.assertTrue(review(event(7, 9, calendar_ref="another"))["coverage_complete"])
        self.assertFalse(review(event(8, 10, calendar_ref="another"))["coverage_complete"])

    def test_real_in_window_conflict_and_unknown_still_block(self):
        self.assertFalse(review(event(10, 11), event(10, 11, blocking=False))["coverage_complete"])
        self.assertFalse(review(event(10, 11, status="unknown"))["coverage_complete"])

if __name__ == "__main__":
    unittest.main()
