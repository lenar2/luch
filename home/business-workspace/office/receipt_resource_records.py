"""Exact supplied-message and resource-delivery evidence; no delivery or retry."""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
import re

from business_receipt_review import message_receipt_history_review
from business_records import _optional_text
from business_sale_review import _state
from document_media import _artifact
from local_business_drafts import consent_history_review
from office_evidence import _object, _array, _text, _instant
from supplied_binary_review import _bytes, _metadata


def _digest(value):
    value = _text(value, "SHA-256")
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Expected an exact lowercase SHA-256 digest")
    return value


def _json_artifact(document):
    payload = (json.dumps(document, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    return _artifact(document, payload, "json")


def exact_message_delivery_evidence(request):
    """F173 — correlate a supplied send receipt to an independently supplied exact outbound message.

    No provider is queried, no text is sent and no retry is suggested or made.
    """
    data = _object(request, ("workspace_ref", "channel_ref", "thread_ref", "action_ref", "requested_at", "as_of",
                             "expected_text", "receipts", "message_observations"))
    fields = ("workspace_ref", "channel_ref", "thread_ref")
    workspace, channel, thread = scope = tuple(_text(data[k], k) for k in fields)
    action = _text(data["action_ref"], "action_ref")
    requested, now = _instant(data["requested_at"]), _instant(data["as_of"])
    if requested > now:
        raise ValueError("Action time must not follow the supplied review time")
    expected_hash = sha256(_text(data["expected_text"], "explicit expected outbound text").encode("utf-8")).hexdigest()
    receives, by_receipt, anomalies, excluded = [], defaultdict(list), [], 0
    keys = fields + ("action_ref", "attempt_ref", "receipt_ref", "state", "native_message_ref", "reported_text_sha256", "observed_at", "source_ref")
    for raw in _array(data["receipts"]):
        row = _object(raw, keys)
        if _text(row["action_ref"], "action_ref") != action:
            excluded += 1
            continue
        ref = _text(row["receipt_ref"], "receipt_ref")
        when = _instant(row["observed_at"])
        if tuple(_text(row[k], k) for k in fields) != scope or not requested <= when <= now:
            anomalies.append({"receipt_ref": ref, "reason": "scope_or_time_mismatch"})
            continue
        normalized = {"action_ref": action, "attempt_ref": _text(row["attempt_ref"], "attempt_ref"), "receipt_ref": ref,
                      "state": _state(row["state"], {"accepted", "sent", "delivered", "read", "failed", "unknown"}),
                      "observed_at": when.isoformat(), "source_ref": _text(row["source_ref"], "source_ref"),
                      "native_message_ref": _optional_text(row["native_message_ref"], "native_message_ref"),
                      "reported_text_sha256": None if row["reported_text_sha256"] is None else _digest(row["reported_text_sha256"])}
        by_receipt[ref].append(normalized)
    for ref, rows in by_receipt.items():
        if any(row != rows[0] for row in rows):
            anomalies.append({"receipt_ref": ref, "reason": "conflicting_receipt_identity", "observations": rows})
        else:
            receives.append(rows[0])
    history = message_receipt_history_review({"action_ref": action, "as_of": now.isoformat(),
        "receipts": [{k: row[k] for k in ("action_ref", "attempt_ref", "receipt_ref", "state", "observed_at", "source_ref")} for row in receives]})
    bad_attempts = {row["attempt_ref"] for row in history["attempts"] if row["status"] == "conflicting_evidence"
                    or (row["supplied_failure_observed"] and row["strongest_explicit_positive_evidence"] is not None)}
    receipt_messages = defaultdict(list)
    for row in receives:
        if row["reported_text_sha256"] is not None and row["reported_text_sha256"] != expected_hash:
            anomalies.append({"receipt_ref": row["receipt_ref"], "reason": "reported_text_digest_differs"})
            continue
        if row["attempt_ref"] in bad_attempts:
            anomalies.append({"receipt_ref": row["receipt_ref"], "reason": "attempt_evidence_conflict"})
            continue
        if row["native_message_ref"] is not None and row["state"] in {"accepted", "sent", "delivered", "read"}:
            receipt_messages[row["native_message_ref"]].append(row)
    by_message = defaultdict(list)
    observation_keys = fields + ("native_message_ref", "revision_ref", "direction", "sent_at", "observed_at", "text", "source_ref")
    for raw in _array(data["message_observations"]):
        row = _object(raw, observation_keys)
        native = _text(row["native_message_ref"], "native_message_ref")
        if native not in receipt_messages:
            excluded += 1
            continue
        sent, observed = _instant(row["sent_at"]), _instant(row["observed_at"])
        matching_scope = tuple(_text(row[k], k) for k in fields) == scope
        if not matching_scope or not requested <= sent <= observed <= now:
            anomalies.append({"native_message_ref": native, "reason": "message_observation_scope_or_time_mismatch"})
            continue
        by_message[native].append({"native_message_ref": native, "revision_ref": _text(row["revision_ref"], "revision_ref"),
            "direction": _state(row["direction"], {"inbound", "outbound", "system"}), "sent_at": sent.isoformat(),
            "observed_at": observed.isoformat(), "text_sha256": sha256(_text(row["text"], "supplied message text", True).encode("utf-8")).hexdigest(),
            "source_ref": _text(row["source_ref"], "message source_ref")})
    confirmed, unobserved = [], []
    for ref, receipts in sorted(receipt_messages.items()):
        rows = by_message[ref]
        if not rows:
            unobserved.append(ref)
            continue
        if any(row["direction"] != "outbound" or row["text_sha256"] != expected_hash for row in rows):
            anomalies.append({"native_message_ref": ref, "reason": "message_content_or_direction_differs", "observations": rows})
            continue
        sources = {row["source_ref"] for row in receipts}
        independent = [row for row in rows if row["source_ref"] not in sources]
        if not independent:
            unobserved.append(ref)
            continue
        confirmed.append({"native_message_ref": ref, "receipt_refs": sorted({row["receipt_ref"] for row in receipts}),
                          "matching_outbound_observations": independent})
    if anomalies:
        status = "supplied_delivery_evidence_conflict"
    elif len(confirmed) > 1:
        status = "multiple_distinct_matching_outbound_messages"
    elif len(confirmed) == 1 and not unobserved:
        status = "exact_outbound_message_corroborated_in_supplied_evidence"
    else:
        status = "delivery_not_fully_corroborated"
    document = {"schema": "luch.local-message-delivery-evidence.v1", "workspace_ref": workspace, "channel_ref": channel,
                "thread_ref": thread, "action_ref": action, "as_of": now.isoformat(), "expected_text_sha256": expected_hash,
                "status": status, "corroborated_messages": confirmed, "receipt_message_refs_not_corroborated": unobserved,
                "receipt_history": history, "conflicting_or_invalid_evidence": anomalies, "other_records_excluded": excluded,
                "note": "Only supplied receipt and message records. External source independence/current delivery are not verified; no retry or send."}
    return _json_artifact(document)


def resource_delivery_consent_record(request):
    """F268 — bind a known resource revision to supplied delivery and consent evidence."""
    data = _object(request, ("workspace_ref", "case_ref", "resource_ref", "revision_ref", "title", "resource",
                             "consent_scope_ref", "consent_records", "deliveries", "as_of"))
    keys = ("workspace_ref", "case_ref", "resource_ref", "revision_ref")
    scope = tuple(_text(data[k], k) for k in keys)
    workspace, case, resource_ref, revision = scope
    now = _instant(data["as_of"])
    title = _text(data["title"], "resource title")
    resource = _object(data["resource"], ("kind", "file", "link"))
    kind = _state(resource["kind"], {"supplied_document", "supplied_link"})
    if kind == "supplied_document":
        if resource["link"] is not None:
            raise ValueError("Select one supplied resource type")
        fmt, payload = _bytes(resource["file"])
        metadata = _metadata(fmt, payload)
    else:
        if resource["file"] is not None:
            raise ValueError("Select one supplied resource type")
        link = _text(resource["link"], "explicit resource link text")
        # A link is data only. Do not resolve, open, rewrite or publish it.
        metadata = {"format": "link_text", "sha256": sha256(link.encode("utf-8")).hexdigest(), "bytes": len(link.encode("utf-8"))}
    expected_hash = metadata["sha256"]
    consent_scope = _text(data["consent_scope_ref"], "consent_scope_ref")
    consent = consent_history_review({"scope_ref": consent_scope, "as_of": now.isoformat(), "records": data["consent_records"]})
    by_ref, conflicts, excluded = defaultdict(list), [], 0
    for raw in _array(data["deliveries"]):
        row = _object(raw, keys + ("receipt_ref", "resource_sha256", "state", "observed_at", "source_ref"))
        ref = _text(row["receipt_ref"], "receipt_ref")
        if tuple(_text(row[k], k) for k in keys) != scope or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        reported = _digest(row["resource_sha256"])
        clean = {"receipt_ref": ref, "resource_sha256": reported, "state": _state(row["state"], {"prepared", "accepted", "delivered", "failed", "unknown"}),
                 "observed_at": _instant(row["observed_at"]).isoformat(), "source_ref": _text(row["source_ref"], "source_ref")}
        by_ref[ref].append(clean)
    retained = []
    for ref, rows in by_ref.items():
        if any(row != rows[0] for row in rows) or rows[0]["resource_sha256"] != expected_hash:
            conflicts.append({"receipt_ref": ref, "observations": rows, "reason": "receipt_or_resource_digest_conflict"})
        else:
            retained.append(rows[0])
    retained.sort(key=lambda row: (row["observed_at"], row["receipt_ref"]))
    statuses = {row["state"] for row in retained}
    if conflicts:
        status = "conflicting_supplied_delivery_receipts"
    elif "delivered" in statuses and "failed" in statuses:
        status = "different_supplied_delivery_outcomes"
    elif "delivered" in statuses:
        status = "matching_resource_delivery_receipt_supplied"
    else:
        status = "delivery_not_established_by_supplied_receipts"
    document = {"schema": "luch.local-resource-delivery-record.v1", "workspace_ref": workspace, "case_ref": case,
                "resource_ref": resource_ref, "revision_ref": revision, "title": title, "resource_metadata": metadata, "as_of": now.isoformat(),
                "supplied_delivery_status": status, "delivery_receipts": retained, "conflicting_receipts": conflicts,
                "other_scope_or_future_receipts_excluded": excluded, "separate_supplied_consent_evidence": consent,
                "note": "A resource and supplied delivery/consent evidence record. No link retrieval, delivery, consent inference, subsequent outreach or provider verification."}
    return _json_artifact(document)
