"""One explicitly known customer record and local course-access evidence records.

No customer discovery, name/contact searching, identity inference, enrichment,
provider read, real account/access changes, payment or learner communication.
"""
from __future__ import annotations

from collections import defaultdict
import json

from business_records import _revision, _unique, _edit_one, _optional_text
from business_sale_review import _state
from document_media import _artifact
from office_evidence import _object, _array, _text, _instant


def known_school_customer_record_view(request):
    """F184 — read supplied card and history for one explicitly identified customer reference."""
    data = _object(request, ("workspace_ref", "customer_ref", "as_of", "card_observations", "history_records"))
    workspace, customer = (_text(data[k], k) for k in ("workspace_ref", "customer_ref"))
    now = _instant(data["as_of"])
    scope = (workspace, customer)
    def matching(row):
        return tuple(_text(row[k], k) for k in ("workspace_ref", "customer_ref")) == scope
    by_revision, events, excluded = defaultdict(list), defaultdict(list), 0
    for raw in _array(data["card_observations"]):
        row = _object(raw, ("workspace_ref", "customer_ref", "revision_ref", "observed_at", "record_state", "display_label", "source_ref"))
        observed = _instant(row["observed_at"])
        if not matching(row) or observed > now:
            excluded += 1
            continue
        ref = _text(row["revision_ref"], "revision_ref")
        by_revision[ref].append({"revision_ref": ref, "observed_at": observed.isoformat(),
                                 "record_state": _state(row["record_state"], {"active", "inactive", "unknown"}),
                                 "display_label": _optional_text(row["display_label"], "explicit existing card label"),
                                 "source_ref": _text(row["source_ref"], "source_ref")})
    cards, card_conflicts = [], []
    for ref, rows in sorted(by_revision.items()):
        variants = {(row["record_state"], row["display_label"]) for row in rows}
        if len(variants) != 1:
            card_conflicts.append({"revision_ref": ref, "observations": rows})
            continue
        state, label = next(iter(variants))
        cards.append({"revision_ref": ref, "record_state": state, "display_label": label,
                      "latest_observation_at": max(row["observed_at"] for row in rows),
                      "source_refs": sorted({row["source_ref"] for row in rows})})
    cards.sort(key=lambda c: (c["latest_observation_at"], c["revision_ref"]))
    latest = None
    if cards and not card_conflicts:
        choices = [c for c in cards if c["latest_observation_at"] == cards[-1]["latest_observation_at"]]
        if len(choices) == 1:
            latest = choices[0]
        else:
            card_conflicts.append({"reason": "multiple_latest_card_revisions", "observations": choices})
    for raw in _array(data["history_records"]):
        row = _object(raw, ("workspace_ref", "customer_ref", "record_ref", "kind", "occurred_at", "summary", "source_ref"))
        occurred = _instant(row["occurred_at"])
        if not matching(row) or occurred > now:
            excluded += 1
            continue
        ref = _text(row["record_ref"], "record_ref")
        kind = _state(row["kind"], {"order_record", "payment_record", "learning_record", "access_record", "support_note"})
        events[(kind, ref)].append({"kind": kind, "record_ref": ref, "occurred_at": occurred.isoformat(),
                                   "summary": _text(row["summary"], "supplied record summary"), "source_ref": _text(row["source_ref"], "source_ref")})
    timeline, history_conflicts = [], []
    for (kind, ref), rows in sorted(events.items()):
        variants = {(r["occurred_at"], r["summary"]) for r in rows}
        if len(variants) != 1:
            history_conflicts.append({"kind": kind, "record_ref": ref, "observations": rows})
            continue
        when, summary = next(iter(variants))
        timeline.append({"kind": kind, "record_ref": ref, "occurred_at": when, "summary": summary,
                         "source_refs": sorted({r["source_ref"] for r in rows})})
    return {"ok": True, "workspace_ref": workspace, "customer_ref": customer, "as_of": now.isoformat(),
            "latest_supplied_card": latest, "known_card_revisions": cards, "card_conflicts": card_conflicts,
            "supplied_history": sorted(timeline, key=lambda row: (row["occurred_at"], row["kind"], row["record_ref"])),
            "history_conflicts": history_conflicts, "other_scope_or_future_records_excluded": excluded,
            "note": "An exact known supplied customer record. No discovery, contact data lookup, profile inference or provider-current verification."}


SCHEMA = "luch.local-school-access-notebook.v1"


def _window_fields(start, end):
    start = None if start is None else _instant(start)
    end = None if end is None else _instant(end)
    if start is not None and end is not None and start >= end:
        raise ValueError("Access evidence period must have increasing endpoints")
    return (None if start is None else start.isoformat(), None if end is None else end.isoformat())


def _expected(raw):
    row = _object(raw, ("entitlement_ref", "customer_ref", "program_ref", "order_ref", "expected_state", "valid_from", "valid_until", "terms_source_ref"))
    start, end = _window_fields(row["valid_from"], row["valid_until"])
    return {"entitlement_ref": _text(row["entitlement_ref"], "entitlement_ref"), "customer_ref": _text(row["customer_ref"], "known customer_ref"),
            "program_ref": _text(row["program_ref"], "program_ref"), "order_ref": _text(row["order_ref"], "order_ref"),
            "expected_state": _state(row["expected_state"], {"active", "revoked", "expired", "unknown"}),
            "valid_from": start, "valid_until": end, "terms_source_ref": _text(row["terms_source_ref"], "terms_source_ref")}


def _notebook(raw):
    row = _object(raw, ("schema", "workspace_ref", "revision", "records"))
    if row["schema"] != SCHEMA:
        raise ValueError("Expected a local school access notebook")
    return {"schema": SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"),
            "revision": _revision(row["revision"]), "records": _unique(row["records"], "entitlement_ref", _expected)}


def school_local_access_record_edit(request):
    """F187 — save an expected local entitlement record and compare supplied access observations.

    This is accounting of expectations/evidence, not a grant or revoke operation.
    The existing live provider verifier is neither called nor replaced.
    """
    data = _object(request, ("notebook", "expected_revision", "mode", "record", "as_of", "access_observations"))
    notebook = _notebook(data["notebook"])
    if _revision(data["expected_revision"]) != notebook["revision"]:
        raise ValueError("Expected revision does not match local access notebook")
    record = _expected(data["record"])
    _edit_one(notebook, "records", "entitlement_ref", record, data["mode"])
    now = _instant(data["as_of"])
    workspace = notebook["workspace_ref"]
    refs = ("workspace_ref", "entitlement_ref", "customer_ref", "program_ref", "order_ref")
    target = (workspace, record["entitlement_ref"], record["customer_ref"], record["program_ref"], record["order_ref"])
    receipts, anomalies, excluded = defaultdict(list), [], 0
    for raw in _array(data["access_observations"]):
        row = _object(raw, refs + ("receipt_ref", "state", "valid_from", "valid_until", "observed_at", "source_ref"))
        scope = tuple(_text(row[k], k) for k in refs)
        if scope[:2] != target[:2]:
            excluded += 1
            continue
        receipt = _text(row["receipt_ref"], "receipt_ref")
        observed = _instant(row["observed_at"])
        if scope != target or observed > now:
            anomalies.append({"receipt_ref": receipt, "reason": "entitlement_identity_or_time_mismatch"})
            continue
        start, end = _window_fields(row["valid_from"], row["valid_until"])
        receipts[receipt].append({"receipt_ref": receipt, "state": _state(row["state"], {"active", "revoked", "expired", "pending", "unknown"}),
                                  "valid_from": start, "valid_until": end, "observed_at": observed.isoformat(),
                                  "source_ref": _text(row["source_ref"], "source_ref")})
    retained = []
    for ref, group in receipts.items():
        if any(row != group[0] for row in group):
            anomalies.append({"receipt_ref": ref, "reason": "conflicting_receipt_identity", "observations": group})
        else:
            retained.append(group[0])
    retained.sort(key=lambda row: (row["observed_at"], row["receipt_ref"]))
    latest, comparison = [], "current_supplied_access_evidence_missing"
    if retained:
        latest = [row for row in retained if row["observed_at"] == retained[-1]["observed_at"]]
        variants = {(row["state"], row["valid_from"], row["valid_until"]) for row in latest}
        if len(variants) != 1:
            anomalies.append({"reason": "conflicting_latest_access_observations", "observations": latest})
        elif record["expected_state"] == "unknown" or latest[0]["state"] in {"pending", "unknown"}:
            comparison = "expected_or_observed_state_unresolved"
        elif next(iter(variants)) == (record["expected_state"], record["valid_from"], record["valid_until"]):
            comparison = "supplied_observation_matches_local_expectation"
        else:
            comparison = "supplied_observation_differs_from_local_expectation"
    if anomalies:
        comparison = "supplied_access_evidence_conflict"
    notebook["revision"] += 1
    clean = _notebook(notebook)
    report = {"notebook": clean, "changed_entitlement_ref": record["entitlement_ref"], "as_of": now.isoformat(),
              "latest_supplied_access_observations": latest, "all_retained_access_observations": retained,
              "comparison_status": comparison, "conflicts": anomalies, "other_records_excluded": excluded,
              "note": "A local access accounting record only. No account grant, revoke, entitlement change or actual provider check occurred."}
    return _artifact(report, (json.dumps(clean, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8"), "json")
