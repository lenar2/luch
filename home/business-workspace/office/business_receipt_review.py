"""Manual business receipt, citation, publication and school evidence reviews.

All inputs come from the operator. Nothing queries providers, publishes, sends,
retries, schedules, assigns, or changes records.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256

from office_evidence import _object, _array, _text, _instant


def message_quote_review(request):
    """F315 — exact quotation from one supplied message revision."""
    data = _object(request, ("message_ref", "revision_ref", "quote_start", "quote_end", "messages"))
    ref = _text(data["message_ref"], "message_ref")
    revision = _text(data["revision_ref"], "revision_ref")
    start, end = data["quote_start"], data["quote_end"]
    if type(start) is not int or type(end) is not int or start < 0 or end <= start:
        raise ValueError("Use a nonempty interval of Unicode code-point offsets")
    matches = []
    for value in _array(data["messages"]):
        row = _object(value, ("message_ref", "revision_ref", "text", "source_ref"))
        supplied_ref = _text(row["message_ref"], "message_ref")
        supplied_revision = _text(row["revision_ref"], "revision_ref")
        text = _text(row["text"], "message text", True)
        source = _text(row["source_ref"], "source_ref")
        if (supplied_ref, supplied_revision) == (ref, revision):
            matches.append((text, source))
    variants = {text for text, _ in matches}
    if not matches or len(variants) != 1:
        return {"ok": True, "message_ref": ref, "revision_ref": revision,
                "status": "missing_evidence" if not matches else "conflicting_revision",
                "quotation": None, "quote_source_refs": [],
                "note": "No quotation is invented or recovered from a provider."}
    original = matches[0][0]
    if end > len(original):
        raise ValueError("Quote interval exceeds the supplied revision")
    return {"ok": True, "message_ref": ref, "revision_ref": revision,
            "status": "exact_supplied_quotation", "quotation": original[start:end],
            "offsets": {"start": start, "end": end, "basis": "Unicode code points"},
            "supplied_original_sha256": sha256(original.encode("utf-8")).hexdigest(),
            "quote_source_refs": list(dict.fromkeys(source for _, source in matches)),
            "note": "The original provider message has not been opened or independently verified."}


_STAGES = {"accepted": 1, "sent": 2, "delivered": 3, "read": 4}


def message_receipt_history_review(request):
    """F318 — inspect provided send/receipt evidence without performing recovery or retry."""
    data = _object(request, ("action_ref", "as_of", "receipts"))
    action = _text(data["action_ref"], "action_ref")
    now = _instant(data["as_of"])
    by_receipt, other, future = defaultdict(list), [], []
    required = ("action_ref", "attempt_ref", "receipt_ref", "state", "observed_at", "source_ref")
    for value in _array(data["receipts"]):
        row = _object(value, required)
        normalized = {key: _text(row[key], key) for key in required if key != "observed_at"}
        normalized["observed_at"] = _instant(row["observed_at"]).isoformat()
        if normalized["state"] not in {*_STAGES, "failed", "unknown"}:
            raise ValueError("Unsupported supplied receipt state")
        if normalized["action_ref"] != action:
            other.append(normalized["receipt_ref"])
        elif _instant(normalized["observed_at"]) > now:
            future.append(normalized)
        else:
            by_receipt[normalized["receipt_ref"]].append(normalized)
    history, duplicates, conflicts = [], [], []
    for ref, group in by_receipt.items():
        first = group[0]
        if all(row == first for row in group):
            history.append(first)
            if len(group) > 1:
                duplicates.append({"receipt_ref": ref, "copies": len(group)})
        else:
            conflicts.append({"receipt_ref": ref, "records": group})
    by_attempt = defaultdict(list)
    for row in history:
        by_attempt[row["attempt_ref"]].append(row)
    bad = {row["attempt_ref"] for item in conflicts for row in item["records"]}
    attempts = []
    for attempt in sorted(set(by_attempt) | bad):
        rows = sorted(by_attempt[attempt], key=lambda row: (_instant(row["observed_at"]), row["receipt_ref"]))
        explicit = [row for row in rows if row["state"] in _STAGES]
        strongest = max(explicit, key=lambda row: _STAGES[row["state"]])["state"] if explicit else None
        failed = any(row["state"] == "failed" for row in rows)
        latest = [row for row in rows if row["observed_at"] == rows[-1]["observed_at"]] if rows else []
        latest_states = {row["state"] for row in latest}
        contradiction = attempt in bad or ("failed" in latest_states and len(latest_states) > 1) or (failed and strongest in {"delivered", "read"})
        if contradiction:
            status = "conflicting_evidence"
        elif not rows or len(latest_states) != 1 or "unknown" in latest_states:
            status = "unknown"
        else:
            status = "latest_supplied_state"
        attempts.append({"attempt_ref": attempt, "history": rows,
                         "strongest_explicit_positive_evidence": strongest,
                         "latest_supplied_states": sorted(latest_states),
                         "status": status, "supplied_failure_observed": failed})
    return {"ok": True, "action_ref": action, "as_of": now.isoformat(),
            "attempts": attempts, "conflicting_receipts": conflicts, "duplicates": duplicates,
            "future_evidence": future, "outside_requested_action_receipt_refs": other,
            "actual_provider_state": "not_verified", "retry_performed": False,
            "note": "Missing or late receipts do not establish non-delivery. No retry or send decision is made."}


def publication_queue_evidence_review(request):
    """F289 — organize explicitly supplied draft slots and observations for manual review."""
    data = _object(request, ("as_of", "entries"))
    now = _instant(data["as_of"])
    by_entry, outside = defaultdict(list), []
    for value in _array(data["entries"]):
        row = _object(value, ("account_ref", "entry_ref", "content_ref", "intended_at", "media_state",
                              "publication_state", "publication_receipt_ref", "observed_at", "source_ref"))
        normalized = {k: _text(row[k], k) for k in ("account_ref", "entry_ref", "content_ref", "source_ref")}
        normalized["intended_at"] = _instant(row["intended_at"]).isoformat()
        normalized["observed_at"] = _instant(row["observed_at"]).isoformat()
        normalized["media_state"] = row["media_state"]
        normalized["publication_state"] = row["publication_state"]
        if row["media_state"] not in {"ready", "pending", "failed", "unknown"} or row["publication_state"] not in {"draft", "published", "failed", "unknown"}:
            raise ValueError("Unsupported supplied media/publication state")
        normalized["publication_receipt_ref"] = None if row["publication_receipt_ref"] is None else _text(row["publication_receipt_ref"], "publication_receipt_ref")
        if _instant(normalized["observed_at"]) > now:
            outside.append(normalized)
        else:
            by_entry[(normalized["account_ref"], normalized["entry_ref"])].append(normalized)
    queues, conflicts, duplicates = defaultdict(list), [], []
    for key, group in by_entry.items():
        first = group[0]
        if not all(row == first for row in group):
            conflicts.append({"account_ref": key[0], "entry_ref": key[1], "records": group})
            continue
        if len(group) > 1:
            duplicates.append({"account_ref": key[0], "entry_ref": key[1], "copies": len(group)})
        row = dict(first)
        row["issues"] = []
        if row["publication_state"] == "published" and row["publication_receipt_ref"] is None:
            row["issues"].append("published_state_without_supplied_receipt")
        if row["publication_state"] == "published" and row["media_state"] in {"failed", "pending"}:
            row["issues"].append("supplied_media_publication_conflict")
        if row["media_state"] != "ready":
            row["issues"].append("supplied_media_readiness_not_established")
        queues[row["account_ref"]].append(row)
    results = []
    for account, entries in queues.items():
        slots = defaultdict(list)
        for row in entries:
            if row["publication_state"] == "draft":
                slots[row["intended_at"]].append(row["entry_ref"])
        results.append({"account_ref": account,
                        "entries": sorted(entries, key=lambda row: (_instant(row["intended_at"]), row["entry_ref"])),
                        "duplicate_intended_slots": [{"intended_at": slot, "entry_refs": refs} for slot, refs in slots.items() if len(refs) > 1]})
    return {"ok": True, "as_of": now.isoformat(), "manual_queue_review": results,
            "duplicates": duplicates, "conflicts": conflicts, "future_evidence": outside,
            "actual_provider_publication": "not_verified",
            "note": "Intended dates are supplied data, not scheduled jobs. No publication or readiness claim is executed."}


def _day(value):
    if not isinstance(value, str):
        raise ValueError("Expected YYYY-MM-DD")
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Expected YYYY-MM-DD")
    return parsed


def _count(value, key):
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ValueError(f"{key} must be a nonnegative integer or null")
    return value


def _money(value, key):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError(f"{key} must be a decimal amount or null")
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError(f"{key} must be a decimal amount") from error
    if not result.is_finite() or result < 0:
        raise ValueError(f"{key} must be a finite nonnegative amount")
    return result


def _ratio(n, d):
    if n is None or d is None or Decimal(d) == 0:
        return None
    return str(Decimal(n) / Decimal(d))


def school_period_summary(request):
    """F193 — combined supplied school commerce, learning and matched cohort indicators."""
    data = _object(request, ("period_start", "period_end", "currency", "programs_nonoverlapping", "programs"))
    lo, hi = _day(data["period_start"]), _day(data["period_end"])
    currency = _text(data["currency"], "currency")
    if lo > hi or len(currency) != 3 or not currency.isascii() or not currency.isalpha() or currency != currency.upper():
        raise ValueError("Use an explicit date interval and uppercase currency code")
    if type(data["programs_nonoverlapping"]) is not bool:
        raise ValueError("Explicit non-overlap declaration required")
    counts = ("orders", "paid_orders", "learners_in_completion_cohort", "completed_in_cohort",
              "visitors_in_conversion_cohort", "converted_in_cohort", "learners_in_retention_cohort", "retained_in_cohort")
    amounts = ("gross_received", "refunds")
    required = ("program_ref", "period_start", "period_end", "currency", "source_ref", "coverage_complete", *counts, *amounts)
    pairs = (("paid_orders", "orders", "paid_order_rate"),
             ("completed_in_cohort", "learners_in_completion_cohort", "completion_rate"),
             ("converted_in_cohort", "visitors_in_conversion_cohort", "conversion_rate"),
             ("retained_in_cohort", "learners_in_retention_cohort", "retention_rate"))
    rows = []
    for value in _array(data["programs"]):
        row = _object(value, required)
        if (_day(row["period_start"]), _day(row["period_end"])) != (lo, hi) or row["currency"] != currency:
            raise ValueError("All supplied program summaries must use the declared period and currency")
        if type(row["coverage_complete"]) is not bool:
            raise ValueError("Explicit coverage declaration required")
        item = {"program_ref": _text(row["program_ref"], "program_ref"), "source_ref": _text(row["source_ref"], "source_ref"),
                "coverage_complete": row["coverage_complete"]}
        item.update({key: _count(row[key], key) for key in counts})
        item.update({key: None if row[key] is None else str(_money(row[key], key)) for key in amounts})
        for numerator, denominator, _ in pairs:
            if item[numerator] is not None and item[denominator] is not None and item[numerator] > item[denominator]:
                raise ValueError("Nested supplied cohort counts are inconsistent")
        rows.append(item)
    by_program = defaultdict(list)
    for row in rows:
        by_program[row["program_ref"]].append(row)
    retained, duplicates, conflicts = [], [], []
    for ref, group in by_program.items():
        if all(row == group[0] for row in group):
            retained.append(group[0])
            if len(group) > 1:
                duplicates.append({"program_ref": ref, "copies": len(group)})
        else:
            conflicts.append({"program_ref": ref, "records": group})
    with localcontext() as ctx:
        ctx.prec = 48
        for row in retained:
            for n, d, name in pairs:
                row[name] = _ratio(row[n], row[d])
            row["received_less_supplied_refunds"] = None if row["gross_received"] is None or row["refunds"] is None else str(Decimal(row["gross_received"]) - Decimal(row["refunds"]))
        totals = {}
        complete_program_set = bool(retained) and data["programs_nonoverlapping"] and not conflicts and all(row["coverage_complete"] for row in retained)
        for key in (*counts, *amounts):
            known = [row[key] for row in retained if row[key] is not None]
            subtotal = sum((Decimal(value) for value in known), Decimal(0))
            totals[key] = {"known_sum": str(subtotal),
                           "sum_if_complete_disjoint": str(subtotal) if complete_program_set and len(known) == len(retained) else None}
        rates = {}
        for n, d, name in pairs:
            a, b = totals[n]["sum_if_complete_disjoint"], totals[d]["sum_if_complete_disjoint"]
            rates[name] = _ratio(a, b)
    return {"ok": True, "period_start": data["period_start"], "period_end": data["period_end"],
            "currency": currency, "programs": retained, "totals": totals, "aggregate_rates": rates,
            "duplicates": duplicates, "conflicts": conflicts,
            "note": "Only supplied matched cohort counts are used. Aggregate unique learners require the declared disjoint complete population; no provider data or cohort is inferred."}
