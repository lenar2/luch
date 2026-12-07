"""F205: locally apply a fixed inventory-review workflow to supplied business events.

This is executable, deterministic record processing, with explicit branch
thresholds, revision-bound event receipts and a derived editable review queue.
It has no timer, listener, arbitrary expressions or external action dispatcher.
"""
from __future__ import annotations

from collections import defaultdict
import json

from business_records import _revision, _unique
from document_media import _artifact
from office_evidence import _object, _array, _text, _instant


_SCHEMA = "luch.local-inventory-event-workflow.v1"


def _units(value):
    if type(value) is not int or value < 0:
        raise ValueError("Inventory units must be nonnegative integers")
    return value


def _item_policy(raw):
    row = _object(raw, ("item_ref", "label", "reorder_at_available_units", "excess_at_available_units", "source_ref"))
    low, high = _units(row["reorder_at_available_units"]), row["excess_at_available_units"]
    high = None if high is None else _units(high)
    if high is not None and high <= low:
        raise ValueError("Excess-stock threshold must exceed the reorder threshold")
    return {"item_ref": _text(row["item_ref"], "item_ref"), "label": _text(row["label"], "supplied item label"),
            "reorder_at_available_units": low, "excess_at_available_units": high,
            "source_ref": _text(row["source_ref"], "supplied threshold source")}


def _event(raw):
    row = _object(raw, ("workspace_ref", "event_ref", "item_ref", "kind", "observed_at", "physical_units", "committed_units", "source_ref"))
    if row["kind"] != "supplied_inventory_count_observed":
        raise ValueError("Expected a supplied inventory-count event")
    return {"workspace_ref": _text(row["workspace_ref"], "workspace_ref"), "event_ref": _text(row["event_ref"], "event_ref"),
            "item_ref": _text(row["item_ref"], "item_ref"), "kind": row["kind"],
            "observed_at": _instant(row["observed_at"]).isoformat(), "physical_units": _units(row["physical_units"]),
            "committed_units": _units(row["committed_units"]), "source_ref": _text(row["source_ref"], "observation source")}


def _snapshot(raw):
    row = _object(raw, ("schema", "workspace_ref", "workflow_ref", "revision", "item_policies", "event_history"))
    if row["schema"] != _SCHEMA:
        raise ValueError("Expected the local inventory workflow snapshot")
    workspace = _text(row["workspace_ref"], "workspace_ref")
    policies = _unique(row["item_policies"], "item_ref", _item_policy)
    if not policies:
        raise ValueError("Specify the inventory items and their thresholds")
    known_items = {policy["item_ref"] for policy in policies}
    events = _unique(row["event_history"], "event_ref", _event)
    if any(event["workspace_ref"] != workspace or event["item_ref"] not in known_items for event in events):
        raise ValueError("An event must belong to this workspace and an explicitly configured item")
    return {"schema": _SCHEMA, "workspace_ref": workspace, "workflow_ref": _text(row["workflow_ref"], "workflow_ref"),
            "revision": _revision(row["revision"]), "item_policies": policies, "event_history": events}


def local_inventory_event_workflow_apply(request):
    """Apply or replay received local inventory observations; produce a local review queue."""
    data = _object(request, ("snapshot", "expected_revision", "as_of", "received_events"))
    snapshot = _snapshot(data["snapshot"])
    if snapshot["revision"] != _revision(data["expected_revision"]):
        raise ValueError("Expected revision must match the supplied workflow snapshot")
    previous_revision = snapshot["revision"]
    now = _instant(data["as_of"])
    if any(_instant(event["observed_at"]) > now for event in snapshot["event_history"]):
        raise ValueError("The supplied history contains an event later than as_of")
    items = {policy["item_ref"] for policy in snapshot["item_policies"]}
    history = {event["event_ref"]: event for event in snapshot["event_history"]}
    receipts, added = [], 0
    for raw in _array(data["received_events"]):
        event = _event(raw)
        if event["workspace_ref"] != snapshot["workspace_ref"] or event["item_ref"] not in items:
            raise ValueError("Event must belong to this workflow's configured workspace and item")
        if _instant(event["observed_at"]) > now:
            raise ValueError("Observation cannot postdate as_of")
        existing = history.get(event["event_ref"])
        if existing is not None:
            if existing != event:
                raise ValueError("An existing event reference is immutable; conflicting content needs a distinct source event")
            disposition = "already_recorded"
        else:
            history[event["event_ref"]] = event
            added += 1
            disposition = "recorded_in_new_local_snapshot"
        receipts.append({"event_ref": event["event_ref"], "item_ref": event["item_ref"], "source_ref": event["source_ref"],
                         "disposition": disposition})
    if added:
        snapshot["revision"] += 1
    snapshot["event_history"] = sorted(history.values(), key=lambda event: (_instant(event["observed_at"]), event["event_ref"]))
    clean = _snapshot(snapshot)
    observations = defaultdict(list)
    for event in clean["event_history"]:
        observations[event["item_ref"]].append(event)
    states, queue = [], []
    for policy in clean["item_policies"]:
        ref = policy["item_ref"]
        events = observations[ref]
        latest = []
        if events:
            instant = max(_instant(event["observed_at"]) for event in events)
            latest = [event for event in events if _instant(event["observed_at"]) == instant]
        counts = {(event["physical_units"], event["committed_units"]) for event in latest}
        available = None
        if not latest:
            branch = "inventory_observation_missing"
        elif len(counts) != 1:
            branch = "inventory_observation_conflict"
        else:
            physical, committed = next(iter(counts))
            available = physical - committed
            if available <= policy["reorder_at_available_units"]:
                branch = "review_replenishment"
            elif policy["excess_at_available_units"] is not None and available >= policy["excess_at_available_units"]:
                branch = "review_excess_stock"
            else:
                branch = "no_action_required"
        state = {"item_ref": ref, "label": policy["label"], "branch": branch, "available_units": available,
                 "latest_event_refs": sorted(event["event_ref"] for event in latest),
                 "latest_observation_source_refs": sorted({event["source_ref"] for event in latest}),
                 "latest_observed_at": latest[0]["observed_at"] if latest else None,
                 "threshold_source_ref": policy["source_ref"], "reorder_at_available_units": policy["reorder_at_available_units"],
                 "excess_at_available_units": policy["excess_at_available_units"]}
        states.append(state)
        if branch != "no_action_required":
            queue.append({"review_ref": "inventory-review:" + ref, **state, "state": "open_for_human_review"})
    result = {"snapshot": clean, "previous_revision": previous_revision, "revision": clean["revision"], "as_of": now.isoformat(),
              "new_event_count": added, "received_event_receipts": receipts, "current_item_states": states, "local_review_queue": queue,
              "workflow": "inventory_observation -> conflict/missing data -> available quantity -> configured low/excess/normal branch -> local review record",
              "note": "The fixed workflow applied to supplied observations only. Replayed events do not produce a new effect; later observations recalculate one queue entry per item. No purchase, stock mutation, notification or external workflow is invoked."}
    payload = (json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    return _artifact(result, payload, "json")
