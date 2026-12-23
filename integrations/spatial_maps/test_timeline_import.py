import copy
import unittest
from timeline_import import normalize

START="2025-01-02T09:00:00+07:00"
END="2025-01-02T10:00:00+07:00"
VISIT={"startTime":START,"endTime":END,"visit":{"topCandidate":{"placeId":"test-place","semanticType":"HOME","placeLocation":{"latLng":"51.5°, 85.9°"},"probability":0.91}}}
MOVE={"startTime":END,"endTime":"2025-01-02T10:20:00+07:00","activity":{"start":{"latLng":"geo:51.5,85.9"},"end":{"latLng":"geo:51.6,86.0"},"distanceMeters":"12000","topCandidate":{"type":"IN_PASSENGER_VEHICLE"}}}
PATH={"startTime":START,"endTime":END,"timelinePath":[{"point":"51.5°, 85.9°"}]}
class TimelineTest(unittest.TestCase):
    def test_android(self):
        bad=copy.deepcopy(VISIT);bad["startTime"]="2025-01-02T09:00:00"
        out=normalize({"semanticSegments":[VISIT,MOVE,VISIT,PATH,bad],"rawSignals":[{"secret":"not collected"}]})
        self.assertEqual(out["summary"],{"input_segments":5,"events":2,"ignored":1,"invalid":1,"duplicates":1,"visits":1,"movements":1})
        visit,move=out["events"]
        self.assertEqual(visit["start_at"],"2025-01-02T02:00:00+00:00")
        self.assertEqual(visit["point"],{"latitude":51.5,"longitude":85.9})
        self.assertEqual(visit["source_probability"],0.91)
        self.assertFalse(visit["user_confirmed"])
        self.assertEqual(move["distance_m"],12000)
        self.assertNotIn("rawSignals",out)
        self.assertFalse(out["persisted"])
        self.assertFalse(out["network_used"])
    def test_ios(self):
        v=copy.deepcopy(VISIT);v["visit"]["topCandidate"]["placeLocation"]="geo:51.5,85.9"
        out=normalize([v,MOVE])
        self.assertEqual(out["format"],"ios_segment_array")
        self.assertEqual(out["events"][0]["source_event_id"],normalize({"semanticSegments":[VISIT]})["events"][0]["source_event_id"])
    def test_legacy(self):
        visit={"placeVisit":{"duration":{"startTimestamp":START,"endTimestamp":END},"location":{"latitudeE7":515000000,"longitudeE7":859000000,"name":"Fixture place"}}}
        out=normalize({"timelineObjects":[visit]})
        self.assertEqual(out["events"][0]["source_name"],"Fixture place")
        self.assertEqual(out["events"][0]["point"]["longitude"],85.9)
    def test_unsupported(self):
        with self.assertRaises(ValueError):normalize({"locations":[]})
    def test_invalid_coordinates_and_dates(self):
        bad=copy.deepcopy(VISIT);bad["visit"]["topCandidate"]={"placeLocation":{"latLng":"91,0"}}
        bad2=copy.deepcopy(VISIT);bad2["endTime"]="2025-01-01T10:00:00+07:00"
        self.assertEqual(normalize([bad,bad2])["summary"]["invalid"],2)
if __name__=="__main__":unittest.main()
