"""Explicit supplied-data appointment choices and product-fact answer artifacts."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from business_sale_review import _refs, _flag
from document_docx import create_docx
from office_evidence import _object, _array, _text, _instant, _window, availability_review, meeting_draft


def _calendar(raw):
    row = _object(raw, ("calendar_ref", "coverage_complete", "source_ref"))
    return {"calendar_ref": _text(row["calendar_ref"], "calendar_ref"),
            "coverage_complete": _flag(row["coverage_complete"], "coverage_complete"),
            "source_ref": _text(row["source_ref"], "calendar source_ref")}


def manager_appointment_choice(request):
    """F338 — exact business-service match and supplied-calendar availability.

    The human selects an eligible manager and time. A local ICS draft is
    produced only for that explicit selection; no booking or invitation.
    """
    data = _object(request, ("window_start", "window_end", "duration_minutes", "required_service_refs",
                             "requester_calendar", "managers", "events", "selection", "as_of"))
    start, end = _window(data["window_start"], data["window_end"])
    now = _instant(data["as_of"])
    minutes = data["duration_minutes"]
    if type(minutes) is not int or minutes < 1:
        raise ValueError("duration_minutes must be a positive integer")
    duration = timedelta(minutes=minutes)
    required = set(_refs(data["required_service_refs"], "required service reference"))
    if not required:
        raise ValueError("Specify the needed business services explicitly")
    requester = None if data["requester_calendar"] is None else _calendar(data["requester_calendar"])
    managers, identifiers = [], set()
    for raw in _array(data["managers"]):
        row = _object(raw, ("manager_ref", "service_refs", "calendar", "qualification_source_ref"))
        ref = _text(row["manager_ref"], "manager_ref")
        if ref in identifiers:
            raise ValueError("Duplicate manager reference")
        identifiers.add(ref)
        managers.append({"manager_ref": ref, "service_refs": _refs(row["service_refs"], "supplied service reference"),
                         "calendar": _calendar(row["calendar"]),
                         "qualification_source_ref": _text(row["qualification_source_ref"], "qualification_source_ref")})
    calendar_refs = {m["calendar"]["calendar_ref"] for m in managers}
    if len(calendar_refs) != len(managers):
        raise ValueError("Each supplied manager must have a distinct explicit calendar reference")
    if requester is not None and requester["calendar_ref"] in calendar_refs:
        raise ValueError("Requester and manager calendar references must be distinct")
    declared = calendar_refs | ({requester["calendar_ref"]} if requester else set())
    events = _array(data["events"])
    excluded = [row for row in events if type(row) is not dict or row.get("calendar_ref") not in declared]
    if excluded:
        raise ValueError("All supplied events must reference one of the explicitly declared calendars")

    choices, not_eligible, reviews = [], [], []
    effective_start = max(start, now)
    for manager in managers:
        missing = sorted(required - set(manager["service_refs"]))
        if missing:
            not_eligible.append({"manager_ref": manager["manager_ref"], "missing_service_refs": missing})
            continue
        calendars = [manager["calendar"]] + ([requester] if requester else [])
        ids = {c["calendar_ref"] for c in calendars}
        relevant = [row for row in events if row["calendar_ref"] in ids]
        if effective_start >= end or end - effective_start < duration:
            free, complete = [], None
            details = {"note": "The requested future window cannot fit the meeting duration."}
        else:
            details = availability_review({"window_start": effective_start.isoformat(), "window_end": end.isoformat(),
                                           "duration_minutes": minutes, "calendars": calendars, "events": relevant})
            free, complete = details["common_free_intervals_if_complete"], details["coverage_complete"]
        reviews.append({"manager_ref": manager["manager_ref"], "qualification_source_ref": manager["qualification_source_ref"],
                        "coverage_complete": complete, "availability_evidence": details})
        if complete:
            for interval in free:
                choices.append({"manager_ref": manager["manager_ref"], "from": interval["from"], "through": interval["through"],
                                "latest_start": (_instant(interval["through"]) - duration).isoformat()})
    choices.sort(key=lambda row: (_instant(row["from"]), row["manager_ref"]))
    summary = {"ok": True, "required_service_refs": sorted(required), "duration_minutes": minutes,
               "as_of": now.isoformat(), "supplied_available_choices": choices,
               "unmatched_service_candidates": not_eligible, "calendar_reviews": reviews,
               "note": "Availability and business qualification are supplied records only; no actual appointment or external notification."}
    if data["selection"] is None:
        return summary
    choice = _object(data["selection"], ("manager_ref", "start", "event_ref", "title", "description", "location"))
    ref = _text(choice["manager_ref"], "selected manager_ref")
    chosen = _instant(choice["start"])
    finish = chosen + duration
    if not any(row["manager_ref"] == ref and _instant(row["from"]) <= chosen and finish <= _instant(row["through"])
               for row in choices):
        raise ValueError("Selected manager and time are not supported by a complete supplied free interval")
    _, artifact, extension = meeting_draft({"event_ref": choice["event_ref"], "title": choice["title"],
        "description": choice["description"], "location": choice["location"], "start": chosen.isoformat(),
        "end": finish.isoformat(), "as_of": now.isoformat()})
    summary["explicit_selection"] = {"manager_ref": ref, "start": chosen.isoformat(), "end": finish.isoformat()}
    return summary, artifact, extension


def product_question_answer_document(request):
    """F409 — editable answer for one supplied product question using exact catalog facts."""
    data = _object(request, ("workspace_ref", "case_ref", "sku_ref", "revision_ref", "product_title", "question",
                             "requested_attributes", "facts", "locale"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    case = _text(data["case_ref"], "case_ref")
    sku = _text(data["sku_ref"], "sku_ref")
    revision = _text(data["revision_ref"], "revision_ref")
    title = _text(data["product_title"], "product_title")
    question = _text(data["question"], "supplied product question")
    attrs = _refs(data["requested_attributes"], "requested attribute")
    if not attrs:
        raise ValueError("Explicitly select the requested product attributes")
    locale = data["locale"]
    if locale not in {"ru", "en"}:
        raise ValueError("Use ru or en locale")
    observed, excluded, records = defaultdict(list), 0, {}
    for raw in _array(data["facts"]):
        row = _object(raw, ("workspace_ref", "sku_ref", "revision_ref", "fact_ref", "attribute", "label", "value", "source_ref"))
        scope = tuple(_text(row[k], k) for k in ("workspace_ref", "sku_ref", "revision_ref"))
        if scope != (workspace, sku, revision):
            excluded += 1
            continue
        ref = _text(row["fact_ref"], "fact_ref")
        clean = {k: _text(row[k], k) for k in ("fact_ref", "attribute", "label", "value", "source_ref")}
        records.setdefault(ref, []).append(clean)
    conflicting_refs = []
    for ref, rows in records.items():
        if any(row != rows[0] for row in rows):
            conflicting_refs.append(ref)
            # A conflicting identity invalidates every attribute asserted by that identity.
            for row in rows:
                observed[row["attribute"]].append({**row, "conflicting_fact_ref": True})
        else:
            observed[rows[0]["attribute"]].append(rows[0])
    answered, missing = [], []
    for attribute in attrs:
        rows = observed.get(attribute, [])
        variants = {(row["label"], row["value"]) for row in rows}
        if not rows or len(variants) != 1 or any(row.get("conflicting_fact_ref") for row in rows):
            missing.append({"attribute": attribute, "reason": "missing" if not rows else "conflicting_facts", "supplied_facts": rows})
            continue
        label, value = next(iter(variants))
        answered.append({"attribute": attribute, "label": label, "value": value,
                         "fact_refs": sorted({row["fact_ref"] for row in rows}), "source_refs": sorted({row["source_ref"] for row in rows})})
    ru = locale == "ru"
    intro = ("Здравствуйте! По вашему вопросу о товаре «" + title + "»:" if ru else "Hello! Regarding your question about " + title + ":")
    lines = [intro] + [f"{row['label']}: {row['value']}" for row in answered]
    if missing:
        lines.append("По остальным параметрам нужны уточнённые сведения." if ru else "The remaining details need clarification.")
    answer = "\n".join(lines)
    blocks = [{"kind": "paragraph", "text": question},
              {"kind": "heading", "level": 1, "text": "Черновик ответа" if ru else "Answer draft"},
              {"kind": "paragraph", "text": answer},
              {"kind": "heading", "level": 2, "text": "Основания" if ru else "Supplied evidence"}]
    for row in answered:
        blocks.append({"kind": "paragraph", "text": f"{row['attribute']}: {', '.join(row['source_refs'])}"})
    for row in missing:
        blocks.append({"kind": "paragraph", "text": f"{row['attribute']}: {row['reason']}"})
    artifact = create_docx({"title": "Ответ о товаре" if ru else "Product question draft", "blocks": blocks})
    summary = {"case_ref": case, "sku_ref": sku, "revision_ref": revision, "answer_draft": answer,
               "answered_attributes": answered, "unresolved_attributes": missing, "conflicting_fact_refs": sorted(conflicting_refs),
               "different_scope_records_excluded": excluded,
               "note": "A draft using supplied product catalog facts, not an actual Inbox read, sent answer or verified product claim."}
    return summary, artifact, "docx"
