"""Local human reminder, supplied document manifest and project notebook artifacts."""
from __future__ import annotations

from datetime import timedelta
from hashlib import sha256
import json
from pathlib import PurePosixPath
import re

from business_records import _revision, _optional_text, _unique
from business_sale_review import _state, _flag
from document_media import _artifact
from office_evidence import _object, _array, _text, _instant, _ics_text, _fold


def local_human_reminder_series_export(request):
    """F204 — an importable recurring calendar reminder for a human, never an agent schedule."""
    data = _object(request, ("reminder_ref", "revision", "title", "description", "first_start", "duration_minutes",
                             "frequency", "interval", "occurrence_count", "display_alert_minutes", "as_of"))
    ref = _text(data["reminder_ref"], "reminder_ref")
    revision = _revision(data["revision"])
    title = _text(data["title"], "title")
    description = _text(data["description"], "human reminder description", True)
    first, now = _instant(data["first_start"]), _instant(data["as_of"])
    minutes, every, count = data["duration_minutes"], data["interval"], data["occurrence_count"]
    if any(type(n) is not int or n < 1 for n in (minutes, every, count)):
        raise ValueError("Duration, interval and finite occurrence count must be positive integers")
    frequency = _state(data["frequency"], {"daily", "weekly"})
    step = timedelta(days=every * (1 if frequency == "daily" else 7))
    duration = timedelta(minutes=minutes)
    alert = data["display_alert_minutes"]
    if alert is not None and (type(alert) is not int or alert < 0):
        raise ValueError("Display alert minutes must be a nonnegative integer or null")
    # Ensure the finite series stays within the representable calendar range.
    last = first + step * (count - 1)
    _ = last + duration
    index = 0
    if now > first:
        quotient, remainder = divmod(now - first, step)
        index = quotient + int(bool(remainder))
    upcoming = [{"start": (first + step * i).isoformat(), "end": (first + step * i + duration).isoformat()}
                for i in range(index, min(count, index + 5))]
    uid = sha256(ref.encode("utf-8")).hexdigest() + "@luch-local-human-reminder"
    fmt = lambda instant: instant.strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//LUCH//Local human reminder series//EN", "CALSCALE:GREGORIAN",
             "BEGIN:VEVENT", "UID:" + uid, "SEQUENCE:" + str(revision), "DTSTAMP:" + fmt(now), "DTSTART:" + fmt(first),
             "DTEND:" + fmt(first + duration), "SUMMARY:" + _ics_text(title), "DESCRIPTION:" + _ics_text(description),
             f"RRULE:FREQ={frequency.upper()};INTERVAL={every};COUNT={count}"]
    if alert is not None:
        trigger = "PT0M" if alert == 0 else f"-PT{alert}M"
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:" + trigger, "DESCRIPTION:" + _ics_text(title), "END:VALARM"]
    lines += ["END:VEVENT", "END:VCALENDAR"]
    payload = ("\r\n".join(_fold(line) for line in lines) + "\r\n").encode("utf-8")
    return _artifact({"reminder_ref": ref, "revision": revision, "series_uid": uid, "last_start": last.isoformat(),
                      "upcoming_occurrences": upcoming, "occurrence_count": count,
                      "note": "An optional local calendar file for a human. Recurrence uses the supplied starting instant in UTC (no DST wall-clock adjustment). No task is scheduled, executed or notified by LUCH."}, payload, "ics")


def supplied_document_manifest_lookup(request):
    """F215 — locate a named document within an explicitly supplied local bundle manifest."""
    data = _object(request, ("manifest", "query", "match_mode", "case_sensitive", "format"))
    manifest = _object(data["manifest"], ("schema", "workspace_ref", "title", "entries", "total_supplied_bytes", "note"))
    if manifest["schema"] != "luch.local-document-bundle.v1":
        raise ValueError("Expected the local document-bundle manifest")
    query = _text(data["query"], "literal filename query")
    mode = _state(data["match_mode"], {"exact_name", "name_contains"})
    sensitive = _flag(data["case_sensitive"], "case_sensitive")
    requested_format = _optional_text(data["format"], "requested file format")
    matches, seen = [], set()
    for raw in _array(manifest["entries"]):
        row = _object(raw, ("path_in_bundle", "source_ref", "format", "bytes", "sha256", "recognized_format"), ("container_entries",))
        name = _text(row["path_in_bundle"], "supplied archive entry")
        path = PurePosixPath(name)
        canonical = str(path)
        duplicate_key = canonical.casefold()
        if (path.is_absolute() or ".." in path.parts or "\\" in name or canonical != name
                or not path.name or duplicate_key in seen):
            raise ValueError("Invalid or duplicated supplied manifest entry")
        seen.add(duplicate_key)
        digest = _text(row["sha256"], "content SHA-256")
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or type(row["bytes"]) is not int or row["bytes"] < 0:
            raise ValueError("Invalid supplied manifest byte/hash metadata")
        fmt = _text(row["format"], "supplied file format")
        if requested_format is not None and fmt != requested_format:
            continue
        candidate, needle = (path.name, query) if sensitive else (path.name.casefold(), query.casefold())
        if (candidate == needle if mode == "exact_name" else needle in candidate):
            matches.append({"path_in_bundle": name, "format": fmt, "bytes": row["bytes"], "sha256": digest,
                            "source_ref": _text(row["source_ref"], "source_ref")})
    return {"ok": True, "workspace_ref": _text(manifest["workspace_ref"], "workspace_ref"),
            "matches": sorted(matches, key=lambda row: row["path_in_bundle"]), "supplied_document_count": len(seen),
            "note": "Literal lookup in supplied bundle metadata only; no file opened, cloud query, content indexing or provider access."}


_PROJECT_SCHEMA = "luch.local-project-notebook.v1"


def _file_reference(raw):
    row = _object(raw, ("file_ref", "title", "source_ref"))
    return {"file_ref": _text(row["file_ref"], "provided file_ref"), "title": _text(row["title"], "file title"),
            "source_ref": _text(row["source_ref"], "file source_ref")}


def _note(raw):
    row = _object(raw, ("entry_ref", "kind", "text", "recorded_at", "source_ref"))
    return {"entry_ref": _text(row["entry_ref"], "entry_ref"),
            "kind": _state(row["kind"], {"observation", "decision", "task_note", "status_note"}),
            "text": _text(row["text"], "inert project notebook text"), "recorded_at": _instant(row["recorded_at"]).isoformat(),
            "source_ref": _text(row["source_ref"], "source_ref")}


def _notebook(raw):
    row = _object(raw, ("schema", "workspace_ref", "project_ref", "revision", "title", "summary", "instructions_note", "state", "file_refs", "notes"))
    if row["schema"] != _PROJECT_SCHEMA:
        raise ValueError("Expected a local project notebook")
    return {"schema": _PROJECT_SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"),
            "project_ref": _text(row["project_ref"], "project_ref"), "revision": _revision(row["revision"]),
            "title": _text(row["title"], "project title"), "summary": _optional_text(row["summary"], "project summary"),
            "instructions_note": _optional_text(row["instructions_note"], "inert instructions note"),
            "state": _state(row["state"], {"active", "paused", "completed", "archived"}),
            "file_refs": _unique(row["file_refs"], "file_ref", _file_reference), "notes": _unique(row["notes"], "entry_ref", _note)}


def project_notebook_snapshot_edit(request):
    """F229 — create or revise a human-owned project notebook file, not agent context activation."""
    data = _object(request, ("previous", "expected_revision", "workspace_ref", "project_ref", "title", "summary", "instructions_note", "state", "file_refs", "append_notes"))
    workspace, project = _text(data["workspace_ref"], "workspace_ref"), _text(data["project_ref"], "project_ref")
    expected = _revision(data["expected_revision"])
    previous = None if data["previous"] is None else _notebook(data["previous"])
    if previous is not None and (previous["workspace_ref"], previous["project_ref"], previous["revision"]) != (workspace, project, expected):
        raise ValueError("Existing notebook reference or revision differs from the intended local edit")
    if previous is None and expected != 0:
        raise ValueError("New notebook starts at revision zero")
    notes = ([] if previous is None else previous["notes"]) + _unique(data["append_notes"], "entry_ref", _note)
    notebook = _notebook({"schema": _PROJECT_SCHEMA, "workspace_ref": workspace, "project_ref": project, "revision": expected + 1,
                          **{k: data[k] for k in ("title", "summary", "instructions_note", "state", "file_refs")}, "notes": notes})
    payload = (json.dumps(notebook, ensure_ascii=True, indent=2) + "\n").encode("utf-8")
    return _artifact({"notebook": notebook, "previous_revision": expected,
                      "note": "A manually saved/reopened project notebook file with inert notes and supplied references. No project-aware agent, instructions execution, file retrieval, account store or cross-surface task continuation."}, payload, "json")
