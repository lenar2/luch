"""Manual corroboration and provenance of explicitly supplied business records.

No provider lookup, operation execution, replay, agent log access or network call.
"""
from __future__ import annotations

from collections import defaultdict

from business_sale_review import _currency, _minor, _refs, _state
from document_docx import create_docx
from office_evidence import _object, _array, _text, _instant


_SUBJECT_STATES = {
    "invoice_payment": {"posted", "failed", "pending", "unknown"},
    "digital_access": {"active", "revoked", "pending", "unknown"},
    "physical_delivery": {"delivered", "returned", "in_transit", "unknown"},
}
_UNRESOLVED = {"unknown", "pending", "in_transit"}


def cross_source_business_state_review(request):
    """F425 — compare a known business receipt with supplied independent observations."""
    data = _object(request, ("workspace_ref", "subject_kind", "subject_ref", "revision_ref", "as_of",
                             "receipts", "independent_observations"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    kind = _text(data["subject_kind"], "subject_kind")
    if kind not in _SUBJECT_STATES:
        raise ValueError("Select invoice payment, digital access or physical delivery")
    subject = _text(data["subject_ref"], "subject_ref")
    revision = _text(data["revision_ref"], "revision_ref")
    as_of = _instant(data["as_of"])
    scope = (workspace, kind, subject, revision)
    required = ("workspace_ref", "subject_kind", "subject_ref", "revision_ref", "source_system_ref",
                "source_ref", "observed_at", "state")
    if kind == "invoice_payment":
        required += ("reported_amount_minor", "currency")

    def collect(values):
        groups, excluded = defaultdict(list), 0
        for raw in _array(values):
            row = _object(raw, required)
            if tuple(_text(row[k], k) for k in required[:4]) != scope:
                excluded += 1
                continue
            observed = _instant(row["observed_at"])
            if observed > as_of:
                excluded += 1
                continue
            system = _text(row["source_system_ref"], "source_system_ref")
            source = _text(row["source_ref"], "source_ref")
            state = _state(row["state"], _SUBJECT_STATES[kind])
            signature = (state, _minor(row["reported_amount_minor"]), _currency(row["currency"])) if kind == "invoice_payment" else (state,)
            groups[system].append((observed, signature, source))
        return groups, excluded

    receipts, receipt_excluded = collect(data["receipts"])
    independent, independent_excluded = collect(data["independent_observations"])
    reused_systems = sorted(set(receipts) & set(independent))
    same_system_count = sum(len(independent.pop(ref)) for ref in reused_systems)
    actual_receipt_sources = {source for rows in receipts.values() for _, _, source in rows}
    same_source_count = 0
    distinct_independent = {}
    for ref, rows in independent.items():
        remaining = [row for row in rows if row[2] not in actual_receipt_sources]
        same_source_count += len(rows) - len(remaining)
        if remaining:
            distinct_independent[ref] = remaining

    def latest(groups):
        result, signatures, conflicts = [], set(), False
        for system, rows in sorted(groups.items()):
            time = max(row[0] for row in rows)
            variants = defaultdict(set)
            for observed, signature, source in rows:
                if observed == time:
                    variants[signature].add(source)
            alternatives = []
            for signature, sources in sorted(variants.items()):
                item = {"state": signature[0], "source_refs": sorted(sources)}
                if kind == "invoice_payment":
                    item.update({"reported_amount_minor": signature[1], "currency": signature[2]})
                alternatives.append(item)
                signatures.add(signature)
            conflicts = conflicts or len(variants) != 1
            result.append({"source_system_ref": system, "observed_at": time.isoformat(), "alternatives": alternatives})
        return result, signatures, conflicts

    receipt_view, receipt_signatures, receipt_conflicts = latest(receipts)
    threshold = max((t for rows in receipts.values() for t, _, _ in rows), default=None)
    early_count, later = 0, {}
    for system, rows in distinct_independent.items():
        relevant = [row for row in rows if threshold is None or row[0] >= threshold]
        early_count += len(rows) - len(relevant)
        if relevant:
            later[system] = relevant
    independent_view, independent_signatures, independent_conflicts = latest(later)
    if not receipt_view:
        status = "supplied_receipt_missing"
    elif receipt_conflicts or len(receipt_signatures) > 1:
        status = "conflicting_supplied_receipts"
    elif not independent_view:
        status = "independent_current_observation_missing"
    elif independent_conflicts or len(independent_signatures) > 1:
        status = "conflicting_independent_observations"
    else:
        original, corroboration = next(iter(receipt_signatures)), next(iter(independent_signatures))
        if corroboration[0] in _UNRESOLVED:
            status = "independent_outcome_unresolved"
        elif original[0] in _UNRESOLVED:
            status = "independent_outcome_present_receipt_unresolved"
        elif original == corroboration:
            status = "matching_supplied_terminal_observations"
        else:
            status = "different_supplied_outcomes_or_amounts"
    return {"ok": True, "workspace_ref": workspace, "subject_kind": kind, "subject_ref": subject,
            "revision_ref": revision, "as_of": as_of.isoformat(), "status": status,
            "receipt_observations": receipt_view, "independent_observations": independent_view,
            "excluded_different_subject_or_future": receipt_excluded + independent_excluded,
            "excluded_same_system": same_system_count, "excluded_same_source": same_source_count,
            "excluded_before_latest_receipt": early_count,
            "note": "The independence and state of external sources are not independently verified. These are supplied comparisons only; no external check, repeat, retry or other action is performed."}


_BUSINESS_RECORD_TYPES = {"offer", "order", "invoice", "payment", "access", "delivery", "crm", "support", "document"}
_BUSINESS_EVENT_TYPES = {"offer_recorded", "order_recorded", "invoice_recorded", "payment_observed", "access_observed",
                         "delivery_observed", "crm_recorded", "support_resolution_recorded", "document_delivered"}


def business_provenance_journal_export(request):
    """F432 — source/event/receipt trace for supplied recorded business outcomes, with editable document."""
    data = _object(request, ("workspace_ref", "title", "as_of", "sources", "events", "receipts"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    title = _text(data["title"], "title")
    now = _instant(data["as_of"])
    excluded = {"sources": 0, "events": 0, "receipts": 0}

    def unique_rows(values, category, ref_key, time_key, fields, normalize):
        groups = defaultdict(list)
        for raw in _array(values):
            row = _object(raw, ("workspace_ref", ref_key, "subject_ref", time_key) + tuple(fields))
            if _text(row["workspace_ref"], "workspace_ref") != workspace:
                excluded[category] += 1
                continue
            moment = _instant(row[time_key])
            if moment > now:
                excluded[category] += 1
                continue
            ref = _text(row[ref_key], ref_key)
            item = {ref_key: ref, "subject_ref": _text(row["subject_ref"], "subject_ref"), time_key: moment.isoformat(),
                    **normalize(row)}
            groups[ref].append(item)
        retained, conflicts = {}, []
        for ref, rows in groups.items():
            if all(row == rows[0] for row in rows):
                retained[ref] = rows[0]
            else:
                conflicts.append(ref)
        return retained, sorted(conflicts)

    sources, source_conflicts = unique_rows(data["sources"], "sources", "source_ref", "captured_at", ("kind", "description"),
        lambda r: {"kind": _state(r["kind"], _BUSINESS_RECORD_TYPES), "description": _text(r["description"], "source description")})
    events, event_conflicts = unique_rows(data["events"], "events", "event_ref", "occurred_at", ("kind", "summary", "input_source_refs"),
        lambda r: {"kind": _state(r["kind"], _BUSINESS_EVENT_TYPES), "summary": _text(r["summary"], "recorded business event"),
                   "input_source_refs": sorted(_refs(r["input_source_refs"], "event input source reference"))})
    receipts, receipt_conflicts = unique_rows(data["receipts"], "receipts", "receipt_ref", "observed_at", ("event_ref", "outcome", "summary", "source_ref"),
        lambda r: {"event_ref": _text(r["event_ref"], "receipt event_ref"),
                   "outcome": _state(r["outcome"], {"confirmed", "failed", "unresolved"}),
                   "summary": _text(r["summary"], "receipt result summary"), "source_ref": _text(r["source_ref"], "receipt source_ref")})
    by_event, unlinked_receipts = defaultdict(list), []
    for receipt in receipts.values():
        event = events.get(receipt["event_ref"])
        source = sources.get(receipt["source_ref"])
        if (event is None or source is None or event["subject_ref"] != receipt["subject_ref"]
                or source["subject_ref"] != receipt["subject_ref"]
                or _instant(receipt["observed_at"]) < _instant(event["occurred_at"])):
            unlinked_receipts.append(receipt["receipt_ref"])
        else:
            by_event[event["event_ref"]].append(receipt)

    trace = []
    for event in sorted(events.values(), key=lambda row: (row["occurred_at"], row["event_ref"])):
        used, missing = [], []
        for ref in event["input_source_refs"]:
            source = sources.get(ref)
            if (source is None or source["subject_ref"] != event["subject_ref"]
                    or _instant(source["captured_at"]) > _instant(event["occurred_at"])):
                missing.append(ref)
            else:
                used.append(source)
        attached = sorted(by_event[event["event_ref"]], key=lambda row: (row["observed_at"], row["receipt_ref"]))
        outcomes = {r["outcome"] for r in attached}
        if not attached:
            result_state = "receipt_missing"
        elif {"confirmed", "failed"} <= outcomes:
            result_state = "conflicting_terminal_receipts"
        else:
            latest = max(row["observed_at"] for row in attached)
            final = {r["outcome"] for r in attached if r["observed_at"] == latest}
            result_state = next(iter(final)) if len(final) == 1 else "conflicting_latest_receipts"
        trace.append({"event": event, "input_sources": used, "unresolved_input_refs": missing,
                      "result_receipts": attached, "result_state": result_state})

    report = {"workspace_ref": workspace, "title": title, "as_of": now.isoformat(), "trace": trace,
              "conflicting_source_refs": source_conflicts, "conflicting_event_refs": event_conflicts,
              "conflicting_receipt_refs": receipt_conflicts, "unlinked_receipt_refs": sorted(unlinked_receipts),
              "excluded_by_scope_or_time": excluded,
              "note": "All event and outcome claims are supplied by the operator. This is not a live execution log or independent provider verification."}
    blocks = [{"kind": "paragraph", "text": f"Workspace: {workspace}\nAs of: {now.isoformat()}\n{report['note']}"}]
    headings = ["Time / recorded event", "Input evidence", "Recorded outcome / receipts"]
    for offset in range(0, len(trace), 199):
        rows = [headings]
        for item in trace[offset:offset + 199]:
            event = item["event"]
            inputs = "\n".join(f"{s['source_ref']}: {s['description']}" for s in item["input_sources"])
            if item["unresolved_input_refs"]:
                inputs += "\nUnresolved: " + ", ".join(item["unresolved_input_refs"])
            result_text = "\n".join(f"{r['receipt_ref']} [{r['source_ref']}]: {r['summary']}" for r in item["result_receipts"])
            rows.append([f"{event['occurred_at']}\n{event['event_ref']} / {event['kind']}\n{event['summary']}",
                         inputs, item["result_state"] + "\n" + result_text])
        blocks.append({"kind": "table", "rows": rows})
    gaps = [f"Conflicting source references: {', '.join(source_conflicts) or 'none'}",
            f"Conflicting event references: {', '.join(event_conflicts) or 'none'}",
            f"Conflicting receipt references: {', '.join(receipt_conflicts) or 'none'}",
            f"Unlinked receipt references: {', '.join(sorted(unlinked_receipts)) or 'none'}"]
    blocks.append({"kind": "heading", "level": 2, "text": "Evidence gaps"})
    blocks.append({"kind": "paragraph", "text": "\n".join(gaps)})
    artifact = create_docx({"title": title, "blocks": blocks})
    return report, artifact, "docx"
