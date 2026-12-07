"""F213: bounded availability over the existing authorized owned-calendar reader.

No new provider operation, scope, token storage, mutation or cross-request cache.
Host must pass its current resolve and revalidate authorization at response emission.
Results describe observed calendar coverage, not an atomic reservation or freeBusy API.
"""
from datetime import datetime, timedelta, timezone

from . import google_calendar_read as cal


def find_free_slots(subject, client, args, *, resolve, get=cal._get, now=cal._utc_now):
    """Explicit local working windows (ISO local date/time or offset timestamp).
    Returns chronological non-overlapping candidate slots of the requested duration.
    """
    if not isinstance(args, dict) or args.keys() - {
        "calendar_ids", "time_min", "time_max", "time_zone", "working_windows",
        "duration_minutes", "max_slots", "max_pages"
    }:
        raise cal.ProviderError("availability_invalid_arguments")
    start, end, _ = cal._event_range(args)
    zone = cal._time_zone(args.get("time_zone"))
    ids = args.get("calendar_ids")
    duration, count, pages = (args.get("duration_minutes"), args.get("max_slots", 3),
                              args.get("max_pages", 10))
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 20
            or not all(cal._valid_calendar_id(x) for x in ids) or len(set(ids)) != len(ids)
            or type(duration) is not int or not 1 <= duration <= 1440
            or type(count) is not int or not 1 <= count <= 20
            or type(pages) is not int or not 1 <= pages <= 50):
        raise cal.ProviderError("availability_invalid_arguments")
    raw_windows = args.get("working_windows")
    if not isinstance(raw_windows, list) or not 1 <= len(raw_windows) <= 62:
        raise cal.ProviderError("availability_invalid_windows")

    def union(intervals):
        out = []
        for lo, hi in sorted(intervals):
            if lo >= hi:
                continue
            if out and lo <= out[-1][1]:
                out[-1] = (out[-1][0], max(hi, out[-1][1]))
            else:
                out.append((lo, hi))
        return out

    windows = []
    for row in raw_windows:
        if not isinstance(row, dict) or set(row) != {"start", "end"}:
            raise cal.ProviderError("availability_invalid_windows")
        lo = cal._instant(row["start"], "availability_invalid_window_time", local_zone=zone)
        hi = cal._instant(row["end"], "availability_invalid_window_time", local_zone=zone)
        if lo >= hi:
            raise cal.ProviderError("availability_invalid_windows")
        windows.append((max(start, lo), min(end, hi)))
    windows = union(windows)
    coverage, busy = [], []
    op = cal.LIST_EVENTS_IN_RANGE

    def result(status, reason=None, slots=None):
        return {"status": status, "reason": reason, "slots": slots or [],
                "time_zone": args["time_zone"], "time_min": cal._utc_timestamp(start),
                "time_max": cal._utc_timestamp(end), "as_of": cal._utc_timestamp(now()),
                "coverage": coverage.copy(), "semantics": "observed_owned_calendar_events"}

    try:
        binding = cal._binding(subject, client, op, resolve)
    except cal.ProviderError:
        return result("not_configured", "calendar_authority_unavailable")

    def check():
        try:
            return cal._binding(subject, client, op, resolve) == binding
        except cal.ProviderError:
            return False

    def revoked():
        coverage.clear()
        return result("unknown", "calendar_authority_changed")

    for cid in ids:
        token, seen, complete, reason = None, set(), False, None
        observed_zone = None
        for _ in range(pages):
            if not check():
                return revoked()
            query = {"calendar_id": cid, "limit": 100, "time_min": cal._utc_timestamp(start),
                     "time_max": cal._utc_timestamp(end)}
            if token is not None:
                query["page_token"] = token
            try:
                page = cal.execute(subject, client, op, query, resolve=resolve, get=get, now=now,
                                   include_uncertain_end=True)
                if not check():
                    return revoked()
                if page["calendar_id"] != cid or page["time_min"] != query["time_min"] or page["time_max"] != query["time_max"]:
                    raise cal.ProviderError("availability_page_mismatch")
                page_zone = page["time_zone"]
                if observed_zone is not None and page_zone != observed_zone:
                    raise cal.ProviderError("availability_calendar_zone_changed")
                observed_zone = page_zone
                for event in page["events"]:
                    if event["status"] == "cancelled" or event["transparency"] == "transparent":
                        continue
                    if event["transparency"] != "opaque" or event["end_time_unspecified"] is not False:
                        raise cal.ProviderError("availability_unknown_busy_interval")
                    ez = cal._time_zone(page_zone) if page_zone else None
                    lo = cal._event_instant(event["start"], ez)
                    hi = cal._event_instant(event["end"], ez)
                    busy.append((max(start, lo), min(end, hi)))
                token = page["next_page_token"]
                if token is None:
                    complete = True
                    break
                if token in seen:
                    reason = "pagination_loop"
                    break
                seen.add(token)
            except (cal.ProviderError, KeyError, TypeError, ValueError):
                if not check():
                    return revoked()
                reason = "calendar_page_unavailable"
                break
        coverage.append({"calendar_id": cid, "complete": complete,
                         "reason": None if complete else reason or "page_limit"})
    if not check():
        return revoked()
    if not all(row["complete"] for row in coverage):
        return result("unknown", "incomplete_calendar_coverage")
    merged = union(busy)
    slots = []
    delta = timedelta(minutes=duration)
    for lo, hi in windows:
        cursor = lo
        for bstart, bend in merged + [(hi, hi)]:
            if bend <= cursor and bstart < hi:
                continue
            gap_end = min(bstart, hi)
            while cursor + delta <= gap_end and len(slots) < count:
                stop = cursor + delta
                slots.append({"start": cursor.astimezone(zone).isoformat(),
                              "end": stop.astimezone(zone).isoformat()})
                cursor = stop
            if len(slots) == count or bstart >= hi:
                break
            cursor = max(cursor, bend)
        if len(slots) == count:
            break
    if not check():
        return revoked()
    return result("available" if slots else "no_matching_slot", slots=slots)
