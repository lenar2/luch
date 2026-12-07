"""Editable operator-owned CRM snapshots, not a provider CRM or contact directory.

Each fixed operation modifies one explicitly supplied snapshot and returns a
new local JSON artifact. No search, contact identification, enrichment, merge,
automatic assignment, reminders, provider access, or external record mutation.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import json

from business_sale_review import _currency, _minor, _state
from document_media import _artifact
from office_evidence import _object, _array, _text, _instant


SCHEMA = "luch.local-crm.snapshot.v1"


def _revision(value):
    if type(value) is not int or value < 0:
        raise ValueError("Snapshot revision must be a nonnegative integer")
    return value


def _optional_text(value, name):
    return None if value is None else _text(value, name)


def _optional_day(value):
    if value is None:
        return None
    text = _text(value, "calendar date")
    try:
        day = date.fromisoformat(text)
    except ValueError as error:
        raise ValueError("Use YYYY-MM-DD or null") from error
    if day.isoformat() != text:
        raise ValueError("Use YYYY-MM-DD or null")
    return text


def _company(raw):
    row = _object(raw, ("company_ref", "name", "source_ref", "note"))
    return {"company_ref": _text(row["company_ref"], "company_ref"), "name": _text(row["name"], "company name"),
            "source_ref": _text(row["source_ref"], "source_ref"), "note": _optional_text(row["note"], "company note")}


def _stage(raw):
    row = _object(raw, ("stage_ref", "label", "position", "kind"))
    pos = row["position"]
    if type(pos) is not int or pos < 1:
        raise ValueError("Stage position must be a positive integer")
    return {"stage_ref": _text(row["stage_ref"], "stage_ref"), "label": _text(row["label"], "stage label"),
            "position": pos, "kind": _state(row["kind"], {"open", "won", "lost"})}


def _deal(raw):
    row = _object(raw, ("deal_ref", "company_ref", "stage_ref", "title", "currency", "amount_minor", "expected_close_on", "source_ref"))
    return {"deal_ref": _text(row["deal_ref"], "deal_ref"), "company_ref": _text(row["company_ref"], "company_ref"),
            "stage_ref": _text(row["stage_ref"], "stage_ref"), "title": _text(row["title"], "deal title"),
            "currency": _currency(row["currency"]), "amount_minor": _minor(row["amount_minor"]),
            "expected_close_on": _optional_day(row["expected_close_on"]), "source_ref": _text(row["source_ref"], "source_ref")}


def _task(raw):
    row = _object(raw, ("task_ref", "deal_ref", "title", "due_on", "assignee_ref", "state", "note"))
    return {"task_ref": _text(row["task_ref"], "task_ref"), "deal_ref": _text(row["deal_ref"], "deal_ref"),
            "title": _text(row["title"], "task title"), "due_on": _optional_day(row["due_on"]),
            "assignee_ref": _optional_text(row["assignee_ref"], "explicit assignee_ref"),
            "state": _state(row["state"], {"open", "done", "cancelled"}), "note": _optional_text(row["note"], "task note")}


def _interaction(raw):
    row = _object(raw, ("interaction_ref", "deal_ref", "kind", "occurred_at", "summary", "source_ref"))
    return {"interaction_ref": _text(row["interaction_ref"], "interaction_ref"),
            "deal_ref": _text(row["deal_ref"], "deal_ref"),
            "kind": _state(row["kind"], {"meeting_note", "call_note", "document_received", "order_note", "support_note", "other_note"}),
            "occurred_at": _instant(row["occurred_at"]).isoformat(), "summary": _text(row["summary"], "observed interaction summary"),
            "source_ref": _text(row["source_ref"], "source_ref")}


def _case_link(raw):
    row = _object(raw, ("case_ref", "company_ref", "deal_ref", "known_contact_ref", "confirmation_source_ref"))
    return {"case_ref": _text(row["case_ref"], "case_ref"), "company_ref": _text(row["company_ref"], "company_ref"),
            "deal_ref": _text(row["deal_ref"], "deal_ref"),
            "known_contact_ref": _text(row["known_contact_ref"], "already known contact reference"),
            "confirmation_source_ref": _text(row["confirmation_source_ref"], "supplied link confirmation source")}


_LISTS = (
    ("companies", "company_ref", _company), ("stages", "stage_ref", _stage),
    ("deals", "deal_ref", _deal), ("tasks", "task_ref", _task),
    ("interactions", "interaction_ref", _interaction), ("case_links", "case_ref", _case_link),
)


def _unique(values, key, normalize):
    rows = [normalize(row) for row in _array(values)]
    if len({row[key] for row in rows}) != len(rows):
        raise ValueError(f"Duplicate {key} in supplied snapshot")
    return rows


def _snapshot(raw):
    row = _object(raw, ("schema", "workspace_ref", "revision") + tuple(name for name, _, _ in _LISTS))
    if row["schema"] != SCHEMA:
        raise ValueError("Expected a local CRM snapshot")
    result = {"schema": SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"),
              "revision": _revision(row["revision"])}
    for name, key, normalize in _LISTS:
        result[name] = _unique(row[name], key, normalize)
    companies = {c["company_ref"] for c in result["companies"]}
    stages = {s["stage_ref"] for s in result["stages"]}
    if len({s["position"] for s in result["stages"]}) != len(result["stages"]):
        raise ValueError("Stage positions must be unique")
    deals = {d["deal_ref"]: d for d in result["deals"]}
    for deal in deals.values():
        if deal["company_ref"] not in companies or deal["stage_ref"] not in stages:
            raise ValueError("Deal must reference a company and stage in this snapshot")
    for task in result["tasks"]:
        if task["deal_ref"] not in deals:
            raise ValueError("Task must reference an existing deal in this snapshot")
    for interaction in result["interactions"]:
        if interaction["deal_ref"] not in deals:
            raise ValueError("Interaction must reference an existing deal in this snapshot")
    for link in result["case_links"]:
        deal = deals.get(link["deal_ref"])
        if deal is None or deal["company_ref"] != link["company_ref"]:
            raise ValueError("Known case link must reference the exact deal's company")
    return result


def _revision_bound(request, fields):
    data = _object(request, ("snapshot", "expected_revision") + tuple(fields))
    snapshot = _snapshot(data["snapshot"])
    if _revision(data["expected_revision"]) != snapshot["revision"]:
        raise ValueError("Expected revision does not match the supplied snapshot")
    return data, snapshot


def _edit_one(snapshot, collection, key, row, mode):
    mode = _state(mode, {"create", "replace"})
    index = next((i for i, old in enumerate(snapshot[collection]) if old[key] == row[key]), None)
    if mode == "create":
        if index is not None:
            raise ValueError(f"{key} already exists in this snapshot")
        snapshot[collection].append(row)
    else:
        if index is None:
            raise ValueError(f"Cannot replace absent {key}")
        snapshot[collection][index] = row


def _complete(snapshot, operation, changed_ref, details=None):
    old_revision = snapshot["revision"]
    snapshot["revision"] += 1
    clean = _snapshot(snapshot)
    payload = (json.dumps(clean, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    summary = {"workspace_ref": clean["workspace_ref"], "operation": operation,
               "previous_revision": old_revision, "revision": clean["revision"], "changed_ref": changed_ref,
               "snapshot": clean, "details": details or {},
               "note": "An edited local snapshot. No provider record was created, updated, matched or verified."}
    return _artifact(summary, payload, "json")


def company_record_edit(request):
    """F194 — create or replace one explicit company card, without contact search."""
    data, snapshot = _revision_bound(request, ("mode", "company"))
    row = _company(data["company"])
    _edit_one(snapshot, "companies", "company_ref", row, data["mode"])
    return _complete(snapshot, "company_record_edit", row["company_ref"])


def deal_record_edit(request):
    """F195 — create or replace a local deal with exact company and stage references."""
    data, snapshot = _revision_bound(request, ("mode", "deal"))
    row = _deal(data["deal"])
    _edit_one(snapshot, "deals", "deal_ref", row, data["mode"])
    return _complete(snapshot, "deal_record_edit", row["deal_ref"])


def customer_task_record_edit(request):
    """F196 — edit one dated local deal task, without notifying or scheduling."""
    data, snapshot = _revision_bound(request, ("mode", "task"))
    row = _task(data["task"])
    _edit_one(snapshot, "tasks", "task_ref", row, data["mode"])
    return _complete(snapshot, "customer_task_record_edit", row["task_ref"])


def pipeline_stage_definition_replace(request):
    """F197 — edit explicitly supplied stages and return an exact stage/currency rollup."""
    data, snapshot = _revision_bound(request, ("stages",))
    snapshot["stages"] = sorted(_unique(data["stages"], "stage_ref", _stage), key=lambda s: s["position"])
    per_stage = defaultdict(lambda: {"deals": 0, "amounts_minor": defaultdict(int)})
    for deal in snapshot["deals"]:
        row = per_stage[deal["stage_ref"]]
        row["deals"] += 1
        row["amounts_minor"][deal["currency"]] += deal["amount_minor"]
    counts = []
    for stage in snapshot["stages"]:
        values = per_stage[stage["stage_ref"]]
        counts.append({"stage_ref": stage["stage_ref"], "deals": values["deals"],
                       "amounts_minor_by_currency": dict(sorted(values["amounts_minor"].items()))})
    return _complete(snapshot, "pipeline_stage_definition_replace", None, {"stage_totals": counts})


def customer_interaction_append(request):
    """F198 — append a supplied note to a known deal's local interaction history."""
    data, snapshot = _revision_bound(request, ("interaction",))
    row = _interaction(data["interaction"])
    _edit_one(snapshot, "interactions", "interaction_ref", row, "create")
    history = sorted((i for i in snapshot["interactions"] if i["deal_ref"] == row["deal_ref"]),
                     key=lambda i: (i["occurred_at"], i["interaction_ref"]))
    return _complete(snapshot, "customer_interaction_append", row["interaction_ref"], {"deal_history": history})


def conversation_deal_link_record(request):
    """F199 — record a supplied, already-confirmed case/contact/deal linkage.

    The user provides the known contact reference and evidence; identities are
    never searched, merged, inferred or independently verified here.
    """
    data, snapshot = _revision_bound(request, ("mode", "link"))
    row = _case_link(data["link"])
    _edit_one(snapshot, "case_links", "case_ref", row, data["mode"])
    return _complete(snapshot, "conversation_deal_link_record", row["case_ref"])
