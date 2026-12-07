"""Typed, offline calendar and workbook evidence for the business workspace.

The operator supplies all records. No calendars/files are fetched, no invitation,
reservation, reminder or scheduled task is dispatched. Spreadsheet formulas are not evaluated.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from hashlib import sha256
from typing import NamedTuple

from workbook_xlsx import normalize


class LocalArtifact(NamedTuple):
    data: bytes
    sha256: str


def _object(value, required, optional=()):
    if type(value) is not dict:
        raise ValueError("Expected a JSON object")
    missing = set(required) - value.keys()
    unexpected = value.keys() - set(required) - set(optional)
    if missing or unexpected:
        raise ValueError(f"Missing fields: {sorted(missing)}; unexpected fields: {sorted(unexpected)}")
    return value


def _array(value):
    if type(value) is not list:
        raise ValueError("Expected a JSON array")
    return value


def _text(value, label, blank=False):
    if not isinstance(value, str) or (not blank and not value.strip()):
        raise ValueError(f"{label} must be text")
    return value


def _instant(value):
    if not isinstance(value, str):
        raise ValueError("Time must be an offset ISO timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("Explicit timezone offset required")
    return parsed.astimezone(timezone.utc)


def _window(start, end):
    lo, hi = _instant(start), _instant(end)
    if lo >= hi:
        raise ValueError("Interval must have positive duration")
    return lo, hi


def _event_rows(values):
    rows = []
    required = ("calendar_ref", "event_ref", "title", "start", "end", "status", "blocking", "source_ref")
    for value in _array(values):
        row = _object(value, required)
        lo, hi = _window(row["start"], row["end"])
        if row["status"] not in {"confirmed", "tentative", "cancelled", "unknown"}:
            raise ValueError("Unsupported supplied calendar status")
        if row["blocking"] is not None and type(row["blocking"]) is not bool:
            raise ValueError("blocking must be true, false or null")
        rows.append({"calendar_ref": _text(row["calendar_ref"], "calendar_ref"),
                     "event_ref": _text(row["event_ref"], "event_ref"), "title": _text(row["title"], "title", True),
                     "start": lo.isoformat(), "end": hi.isoformat(), "status": row["status"],
                     "blocking": row["blocking"], "source_ref": _text(row["source_ref"], "source_ref")})
    by_ref = defaultdict(list)
    for row in rows:
        by_ref[(row["calendar_ref"], row["event_ref"])].append(row)
    retained, duplicates, conflicts = [], [], []
    for key, group in by_ref.items():
        signatures = {(row["title"], row["start"], row["end"], row["status"], row["blocking"]) for row in group}
        if len(signatures) == 1:
            retained.append(min(group, key=lambda row: row["source_ref"]))
            if len(group) > 1:
                duplicates.append({"calendar_ref": key[0], "event_ref": key[1], "copies": len(group),
                                   "source_refs": sorted({row["source_ref"] for row in group})})
        else:
            conflicts.append({"calendar_ref": key[0], "event_ref": key[1], "records": group})
    return retained, duplicates, conflicts


def calendar_snapshot_view(request):
    """F212 — view explicit supplied calendar records in a declared window."""
    data = _object(request, ("window_start", "window_end", "events"))
    start, end = _window(data["window_start"], data["window_end"])
    rows, duplicates, conflicts = _event_rows(data["events"])
    candidates = [row for row in rows if _instant(row["start"]) < end and _instant(row["end"]) > start]
    candidates.sort(key=lambda row: (row["start"], row["calendar_ref"], row["event_ref"]))
    return {"ok": True, "window_start": start.isoformat(), "window_end": end.isoformat(),
            "events": candidates, "duplicates": duplicates, "conflicts": conflicts,
            "note": "The events are the supplied snapshot, not an actual calendar read or proof of coverage."}


def availability_review(request):
    """F213 — common free intervals only when supplied coverage is complete."""
    data = _object(request, ("window_start", "window_end", "duration_minutes", "calendars", "events"))
    start, end = _window(data["window_start"], data["window_end"])
    minutes = data["duration_minutes"]
    if type(minutes) is not int or minutes < 1:
        raise ValueError("duration_minutes must be a positive integer")
    duration = timedelta(minutes=minutes)
    coverage = {}
    for value in _array(data["calendars"]):
        row = _object(value, ("calendar_ref", "coverage_complete", "source_ref"))
        ref = _text(row["calendar_ref"], "calendar_ref")
        if ref in coverage or type(row["coverage_complete"]) is not bool:
            raise ValueError("Duplicate calendar or missing coverage declaration")
        coverage[ref] = {"coverage_complete": row["coverage_complete"], "source_ref": _text(row["source_ref"], "source_ref")}
    rows, duplicates, conflicts = _event_rows(data["events"])

    def overlaps_window(row):
        return _instant(row["start"]) < end and _instant(row["end"]) > start

    conflicts = [group for group in conflicts if any(overlaps_window(row) for row in group["records"])]
    unknown = [ref for ref, row in coverage.items() if not row["coverage_complete"]]
    undeclared = [row for row in rows if row["calendar_ref"] not in coverage and overlaps_window(row)]
    unknown_events, intervals = [], []
    for row in rows:
        if row["calendar_ref"] not in coverage or row["status"] == "cancelled":
            continue
        lo, hi = max(start, _instant(row["start"])), min(end, _instant(row["end"]))
        if lo >= hi:
            continue
        if row["blocking"] is None or row["status"] == "unknown":
            unknown_events.append(row)
        elif row["blocking"]:
            intervals.append((lo, hi))
    complete = bool(coverage) and not unknown and not undeclared and not unknown_events and not conflicts
    merged = []
    for left, right in sorted(intervals):
        if not merged or left > merged[-1][1]:
            merged.append([left, right])
        else:
            merged[-1][1] = max(merged[-1][1], right)
    free = []
    if complete:
        cursor = start
        for left, right in merged:
            if left - cursor >= duration:
                free.append({"from": cursor.isoformat(), "through": left.isoformat()})
            cursor = max(cursor, right)
        if end - cursor >= duration:
            free.append({"from": cursor.isoformat(), "through": end.isoformat()})
    return {"ok": True, "window_start": start.isoformat(), "window_end": end.isoformat(),
            "requested_duration_minutes": minutes, "supplied_calendar_count": len(coverage),
            "coverage_complete": complete,
            "common_free_intervals_if_complete": free if complete else None,
            "known_busy_intervals": [{"from": lo.isoformat(), "through": hi.isoformat()} for lo, hi in merged],
            "unknown_calendar_refs": unknown, "undeclared_events": undeclared, "unknown_events": unknown_events,
            "duplicates": duplicates, "conflicts": conflicts,
            "note": "Free intervals are based on supplied complete evidence only. No reservation or calendar access."}


def _ics_text(value):
    value = _text(value, "calendar text", True)
    if any(ord(ch) < 32 and ch not in "\r\n\t" for ch in value):
        raise ValueError("Invalid calendar text")
    return (value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
                 .replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,"))


def _fold(line):
    parts, current, size = [], "", 0
    for ch in line:
        width = len(ch.encode("utf-8"))
        if size + width > 75:
            parts.append(current)
            current, size = " ", 1
        current += ch
        size += width
    parts.append(current)
    return "\r\n".join(parts)


def meeting_draft(request):
    """F214 — local editable VEVENT file; never an invitation or calendar write."""
    data = _object(request, ("event_ref", "title", "description", "location", "start", "end", "as_of"))
    ref = _text(data["event_ref"], "event_ref")
    title = _text(data["title"], "title")
    start, end = _window(data["start"], data["end"])
    stamp = _instant(data["as_of"])
    uid = sha256(ref.encode("utf-8")).hexdigest() + "@luch-offline"
    fmt = lambda value: value.strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//LUCH//Local business draft//EN",
             "CALSCALE:GREGORIAN", "BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + fmt(stamp),
             "DTSTART:" + fmt(start), "DTEND:" + fmt(end), "SUMMARY:" + _ics_text(title),
             "DESCRIPTION:" + _ics_text(data["description"]), "LOCATION:" + _ics_text(data["location"]),
             "END:VEVENT", "END:VCALENDAR"]
    payload = ("\r\n".join(_fold(line) for line in lines) + "\r\n").encode("utf-8")
    return data, LocalArtifact(payload, sha256(payload).hexdigest()), "ics"


def _column_name(position):
    value = position + 1
    result = ""
    while value:
        value, mod = divmod(value - 1, 26)
        result = chr(65 + mod) + result
    return result


def workbook_summary(request):
    """F218 — summarize a retained typed workbook without file reads or formula execution."""
    clean = normalize(request)
    sheets = []
    for sheet in clean["sheets"]:
        width = max((len(row) for row in sheet["rows"]), default=0)
        columns = []
        for i in range(width):
            counts, numeric = Counter(), defaultdict(list)
            for row in sheet["rows"]:
                cell = row[i] if i < len(row) else None
                if cell is None:
                    counts["blank"] += 1
                    continue
                counts[cell["type"]] += 1
                if cell["type"] == "number":
                    numeric[cell["format"]].append(Decimal(str(cell["value"])))
            stats = []
            with localcontext() as context:
                context.prec = 48
                for fmt, values in numeric.items():
                    total = sum(values, Decimal(0))
                    stats.append({"format": fmt, "count": len(values), "sum": str(total),
                                  "minimum": str(min(values)), "maximum": str(max(values)),
                                  "mean": str(total / len(values))})
            columns.append({"column": _column_name(i), "cell_type_counts": dict(counts),
                            "numeric_stats_by_supplied_format": stats,
                            "formula_results_unknown": counts["formula"]})
        sheets.append({"name": sheet["name"], "rows": len(sheet["rows"]), "columns": columns})
    return {"ok": True, "sheets": sheets,
            "note": "Numeric aggregates are separated by supplied format/currency. Formula results are not evaluated or guessed."}
