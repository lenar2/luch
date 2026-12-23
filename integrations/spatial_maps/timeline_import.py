"""Normalize user-exported Google Timeline locally (no network, storage or account access).

This is an import candidate, not an installed personal-memory service.
Source-inferred visits are not proof of actual presence, and saved places are not visits.
Raw GPS signals/path points are intentionally not copied into semantic-memory events.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re

def utc(v):
    if not isinstance(v, str):
        raise ValueError("Missing or invalid timestamp")
    if v.isdigit() and len(v) == 13:
        return datetime.fromtimestamp(int(v)/1000, tz=timezone.utc).isoformat()
    value = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Timestamp must have a timezone")
    return value.astimezone(timezone.utc).isoformat()

def coords(value):
    if isinstance(value, dict):
        if "latLng" in value:
            return coords(value["latLng"])
        if "latitudeE7" in value and "longitudeE7" in value:
            a, b = value["latitudeE7"], value["longitudeE7"]
            if any(isinstance(v,bool) or not isinstance(v,(int,float)) for v in (a,b)):
                return None
            value = f"{a/1e7},{b/1e7}"
        else:
            return None
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"(?:geo:)?\s*(-?\d+(?:\.\d+)?)\s*°?\s*,\s*(-?\d+(?:\.\d+)?)\s*°?\s*", value)
    if not match:
        return None
    lat,lon=map(float, match.groups())
    if not -90<=lat<=90 or not -180<=lon<=180:
        return None
    return {"latitude":lat,"longitude":lon}

def text(v):
    return v[:400] if isinstance(v,str) and v else None

def probability(v):
    try:
        if isinstance(v,bool):return None
        x=float(v)
        return x if math.isfinite(x) and 0<=x<=1 else None
    except (ValueError,TypeError):
        return None

def number(v):
    try:
        if isinstance(v,bool):return None
        x=float(v)
        return x if math.isfinite(x) and x>=0 else None
    except (ValueError,TypeError):
        return None

def event(start,end,kind,fields):
    start,end=utc(start),utc(end)
    if end<start:
        raise ValueError("End before start")
    row={"source":"google_timeline_export","kind":kind,
         "start_at":start,"end_at":end,"evidence":"source_reported",
         "user_confirmed":False}
    row.update({k:v for k,v in fields.items() if v is not None})
    key=json.dumps(row,sort_keys=True,ensure_ascii=False,separators=(",",":"))
    row["source_event_id"]=hashlib.sha256(key.encode()).hexdigest()
    return row

def modern(item):
    start,end=item.get("startTime"),item.get("endTime")
    visit=item.get("visit")
    if isinstance(visit,dict):
        top=visit.get("topCandidate") or {}
        if not isinstance(top,dict):raise ValueError("Invalid candidate")
        place=coords(top.get("placeLocation")) or coords(top.get("placeLocationLatLng"))
        if place is None and not text(top.get("placeId")):raise ValueError("Missing location")
        return event(start,end,"visit",{
            "place_id":text(top.get("placeId")),"point":place,
            "source_label":text(top.get("semanticType")),
            "source_probability":probability(top.get("probability")),
        })
    activity=item.get("activity")
    if isinstance(activity,dict):
        top=activity.get("topCandidate") or {}
        if not isinstance(top,dict):raise ValueError("Invalid activity")
        return event(start,end,"movement",{
            "origin":coords(activity.get("start")),"destination":coords(activity.get("end")),
            "source_mode":text(top.get("type")),"distance_m":number(activity.get("distanceMeters")),
            "source_probability":probability(top.get("probability")),
        })
    return None

def legacy(item):
    for key,kind in (("placeVisit","visit"),("activitySegment","movement")):
        v=item.get(key)
        if not isinstance(v,dict):continue
        duration=v.get("duration") or {}
        start=duration.get("startTimestamp") or duration.get("startTimestampMs")
        end=duration.get("endTimestamp") or duration.get("endTimestampMs")
        if kind=="visit":
            place=v.get("location") or {}
            point=coords(place)
            if point is None and not text(place.get("placeId")):raise ValueError("Missing location")
            fields={"point":point,"place_id":text(place.get("placeId")),"source_name":text(place.get("name"))}
        else:
            fields={"origin":coords(v.get("startLocation")),"destination":coords(v.get("endLocation")),
                    "source_mode":text(v.get("activityType")),"distance_m":number(v.get("distance"))}
        return event(start,end,kind,fields)
    return None

def normalize(data):
    if isinstance(data,list):
        items,convert,fmt=data,modern,"ios_segment_array"
    elif isinstance(data,dict) and isinstance(data.get("semanticSegments"),list):
        items,convert,fmt=data["semanticSegments"],modern,"semantic_segments"
    elif isinstance(data,dict) and isinstance(data.get("timelineObjects"),list):
        items,convert,fmt=data["timelineObjects"],legacy,"legacy_semantic"
    else:
        raise ValueError("Unsupported export format; raw Records.json and saved places require separate importers")
    events={}
    ignored=invalid=duplicates=0
    for item in items:
        try:
            if not isinstance(item,dict):raise ValueError("Invalid item")
            e=convert(item)
            if e is None:
                ignored+=1
                continue
            if e["source_event_id"] in events:duplicates+=1
            events[e["source_event_id"]]=e
        except (ValueError,TypeError,AttributeError,OverflowError,OSError):
            invalid+=1
    result=sorted(events.values(),key=lambda e:(e["start_at"],e["source_event_id"]))
    return {"format":fmt,"events":result,"summary":{
        "input_segments":len(items),"events":len(result),"ignored":ignored,
        "invalid":invalid,"duplicates":duplicates,
        "visits":sum(x["kind"]=="visit" for x in result),
        "movements":sum(x["kind"]=="movement" for x in result)},
        "persisted":False,"network_used":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export",type=Path)
    parser.add_argument("--events",action="store_true",help="Include personal normalized events in local stdout; default summary only")
    args=parser.parse_args()
    with args.export.open(encoding="utf-8-sig") as file:
        result=normalize(json.load(file))
    if not args.events:
        result.pop("events")
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
