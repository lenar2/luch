"""Revision-bound local case queue artifacts, never a shared live Inbox or scheduler."""
from __future__ import annotations

import json

from business_records import _revision, _optional_text, _unique
from business_sale_review import _state
from document_media import _artifact
from office_evidence import _object, _array, _text, _instant


SCHEMA = "luch.local-case-queue.v1"


def _optional_instant(value):
    return None if value is None else _instant(value).isoformat()


def _case(raw):
    row = _object(raw, ("case_ref", "channel_ref", "thread_ref", "title", "state", "owner_ref", "snoozed_until", "source_ref"))
    clean = {"case_ref": _text(row["case_ref"], "case_ref"), "channel_ref": _text(row["channel_ref"], "channel_ref"),
             "thread_ref": _text(row["thread_ref"], "thread_ref"), "title": _text(row["title"], "case title"),
             "state": _state(row["state"], {"open", "waiting", "resolved"}),
             "owner_ref": _optional_text(row["owner_ref"], "supplied owner_ref"),
             "snoozed_until": _optional_instant(row["snoozed_until"]), "source_ref": _text(row["source_ref"], "source_ref")}
    if clean["state"] == "resolved" and clean["snoozed_until"] is not None:
        raise ValueError("A resolved case cannot also be snoozed in this local queue")
    return clean


def _handoff(raw):
    row = _object(raw, ("event_ref", "case_ref", "from_owner_ref", "to_owner_ref", "recorded_at", "reason"))
    return {"event_ref": _text(row["event_ref"], "event_ref"), "case_ref": _text(row["case_ref"], "case_ref"),
            "from_owner_ref": _optional_text(row["from_owner_ref"], "from_owner_ref"),
            "to_owner_ref": _optional_text(row["to_owner_ref"], "to_owner_ref"),
            "recorded_at": _instant(row["recorded_at"]).isoformat(), "reason": _text(row["reason"], "handoff reason")}


def _snooze(raw):
    row = _object(raw, ("event_ref", "case_ref", "previous_until", "next_until", "recorded_at", "reason"))
    return {"event_ref": _text(row["event_ref"], "event_ref"), "case_ref": _text(row["case_ref"], "case_ref"),
            "previous_until": _optional_instant(row["previous_until"]), "next_until": _optional_instant(row["next_until"]),
            "recorded_at": _instant(row["recorded_at"]).isoformat(), "reason": _text(row["reason"], "snooze reason")}


def _queue(raw):
    row = _object(raw, ("schema", "workspace_ref", "workspace_kind", "revision", "cases", "handoff_history", "snooze_history"))
    if row["schema"] != SCHEMA:
        raise ValueError("Expected a local case queue snapshot")
    result = {"schema": SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"),
              "workspace_kind": _state(row["workspace_kind"], {"business", "personal"}), "revision": _revision(row["revision"]),
              "cases": _unique(row["cases"], "case_ref", _case),
              "handoff_history": _unique(row["handoff_history"], "event_ref", _handoff),
              "snooze_history": _unique(row["snooze_history"], "event_ref", _snooze)}
    cases = {c["case_ref"]: c for c in result["cases"]}
    if len({(c["channel_ref"], c["thread_ref"]) for c in result["cases"]}) != len(cases):
        raise ValueError("A channel/thread reference must identify one explicit case in this snapshot")
    for history, before, after, field in ((result["handoff_history"], "from_owner_ref", "to_owner_ref", "owner_ref"),
                                          (result["snooze_history"], "previous_until", "next_until", "snoozed_until")):
        latest = {}
        for event in history:
            ref = event["case_ref"]
            if ref not in cases:
                raise ValueError("Queue history references an absent case")
            prior = latest.get(ref)
            if prior and (_instant(event["recorded_at"]) < _instant(prior["recorded_at"]) or event[before] != prior[after]):
                raise ValueError("Local case history is not a continuous chronological record")
            latest[ref] = event
        for ref, event in latest.items():
            if cases[ref][field] != event[after]:
                raise ValueError("Local case state conflicts with the last recorded history event")
    return result


def _bound(request, fields):
    data = _object(request, ("snapshot", "expected_revision") + tuple(fields))
    queue = _queue(data["snapshot"])
    if _revision(data["expected_revision"]) != queue["revision"]:
        raise ValueError("Expected revision does not match the supplied local queue")
    return data, queue


def _target(queue, ref):
    ref = _text(ref, "case_ref")
    case = next((row for row in queue["cases"] if row["case_ref"] == ref), None)
    if case is None:
        raise ValueError("Case not present in the supplied workspace")
    return case


def _append(history, event):
    if any(row["event_ref"] == event["event_ref"] for row in history):
        raise ValueError("Duplicate local history event_ref")
    history.append(event)


def _view(queue, as_of):
    buckets = {"ready": [], "deferred": [], "due_for_manual_resume": [], "resolved": []}
    for row in queue["cases"]:
        when = row["snoozed_until"]
        if row["state"] == "resolved":
            category = "resolved"
        elif when is None:
            category = "ready"
        elif _instant(when) > as_of:
            category = "deferred"
        else:
            category = "due_for_manual_resume"
        buckets[category].append(row)
    return buckets


def _export(queue, as_of, operation, *, changed=False):
    if changed:
        queue["revision"] += 1
    clean = _queue(queue)
    payload = (json.dumps(clean, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    return _artifact({"operation": operation, "snapshot": clean, "as_of": as_of.isoformat(),
                      "queue_view": _view(clean, as_of),
                      "note": "An operator-owned local snapshot; no shared lock, provider mutation, automatic return or message is performed."},
                     payload, "json")


def case_queue_handoff_record(request):
    """F303 — explicitly transfer one named case in a local revision and preserve history."""
    data, queue = _bound(request, ("case_ref", "event_ref", "expected_owner_ref", "new_owner_ref", "recorded_at", "reason"))
    case = _target(queue, data["case_ref"])
    expected = _optional_text(data["expected_owner_ref"], "expected_owner_ref")
    new = _optional_text(data["new_owner_ref"], "new_owner_ref")
    if case["owner_ref"] != expected or new == expected or case["state"] == "resolved":
        raise ValueError("Handoff requires the exact current owner and a different explicit owner for an unresolved case")
    now = _instant(data["recorded_at"])
    event = _handoff({"event_ref": data["event_ref"], "case_ref": case["case_ref"], "from_owner_ref": expected,
                      "to_owner_ref": new, "recorded_at": now.isoformat(), "reason": data["reason"]})
    _append(queue["handoff_history"], event)
    case["owner_ref"] = new
    return _export(queue, now, "case_queue_handoff_record", changed=True)


def case_queue_snooze_record(request):
    """F308 — manually set a future review time or explicitly clear a snooze."""
    data, queue = _bound(request, ("case_ref", "event_ref", "until", "as_of", "reason"))
    case = _target(queue, data["case_ref"])
    if case["state"] == "resolved":
        raise ValueError("Select an unresolved case")
    now = _instant(data["as_of"])
    until = _optional_instant(data["until"])
    if until is not None and _instant(until) <= now:
        raise ValueError("A new snooze time must be after the supplied review time")
    if until == case["snoozed_until"]:
        raise ValueError("The supplied snooze state is unchanged")
    event = _snooze({"event_ref": data["event_ref"], "case_ref": case["case_ref"], "previous_until": case["snoozed_until"],
                     "next_until": until, "recorded_at": now.isoformat(), "reason": data["reason"]})
    _append(queue["snooze_history"], event)
    case["snoozed_until"] = until
    return _export(queue, now, "case_queue_snooze_record", changed=True)


def case_workspace_view_export(request):
    """F325 — choose one explicitly supplied workspace, with no cross-workspace record merge."""
    data = _object(request, ("workspaces", "selected_workspace_ref", "as_of"))
    selected = _text(data["selected_workspace_ref"], "selected_workspace_ref")
    now = _instant(data["as_of"])
    workspaces = _unique(data["workspaces"], "workspace_ref", _queue)
    queue = next((w for w in workspaces if w["workspace_ref"] == selected), None)
    if queue is None:
        raise ValueError("Selected workspace was not supplied")
    summary, artifact, extension = _export(queue, now, "case_workspace_view_export")
    summary["supplied_workspace_index"] = [{"workspace_ref": w["workspace_ref"], "workspace_kind": w["workspace_kind"],
                                           "case_count": len(w["cases"])} for w in workspaces]
    summary["note"] = "Only the selected explicit workspace is exported. This is local data separation, not provider or multi-user access control."
    return summary, artifact, extension
