"""Offline seller evidence calculations (F389, F403, F406, F407, F411, F412).

Only operator-supplied, business-specific records are read. No calls to
marketplaces, accounts, carrier APIs, bank accounts or task runners occur.
Observed records, modeled quantities, differences and unknowns stay separate.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext


def _object(value, required, optional=()):
    if type(value) is not dict:
        raise ValueError("Expected a JSON object")
    missing = set(required) - value.keys()
    unexpected = value.keys() - set(required) - set(optional)
    if missing or unexpected:
        raise ValueError(f"Missing fields: {sorted(missing)}; unexpected fields: {sorted(unexpected)}")
    return value


def _rows(value):
    if type(value) is not list:
        raise ValueError("Expected a JSON array")
    return value


def _label(value, name, optional=False):
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _number(value, name, *, optional=False, signed=False):
    if value is None and optional:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError(f"{name} must be a decimal amount")
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError(f"{name} must be a decimal amount") from error
    if not result.is_finite() or (not signed and result < 0):
        raise ValueError(f"{name} must be finite and in the declared sign range")
    return result


def _integer(value, name, *, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return value


def _amount(value):
    return None if value is None else str(value)


def _currency(value):
    if not isinstance(value, str) or len(value) != 3 or not value.isascii() or not value.isalpha() or value != value.upper():
        raise ValueError("Currency must be an explicit three-letter uppercase code")
    return value


def _day(value):
    if not isinstance(value, str):
        raise ValueError("Expected YYYY-MM-DD")
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Expected YYYY-MM-DD")
    return parsed


def _instant(value, optional=False):
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise ValueError("Expected an offset ISO timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone offset")
    return parsed.astimezone(timezone.utc)


def _dedup(rows, keys):
    """Deduplicate exactly equal supplied records; exclude conflicting identities."""
    by_key = defaultdict(list)
    for row in rows:
        by_key[tuple(row[k] for k in keys)].append(row)
    retained, duplicates, conflicts = [], [], []
    for identity, group in by_key.items():
        first = group[0]
        if all(row == first for row in group):
            retained.append(first)
            if len(group) > 1:
                duplicates.append({"identity": list(identity), "copies": len(group)})
        else:
            conflicts.append({"identity": list(identity), "records": group})
    return retained, duplicates, conflicts


def sku_mapping_review(request):
    """F389 — explicit seller SKU mapping and conflicting identifier evidence."""
    data = _object(request, ("records",))
    rows = []
    fields = ("platform", "shop_ref", "record_ref", "seller_sku", "barcode",
              "variant_ref", "canonical_sku_ref", "source_ref")
    for value in _rows(data["records"]):
        row = _object(value, fields)
        rows.append({key: _label(row[key], key, key in {"barcode", "variant_ref", "canonical_sku_ref"})
                     for key in fields})
    unique, duplicates, conflicts = _dedup(rows, ("platform", "shop_ref", "record_ref"))
    by_sku, by_barcode, groups = defaultdict(list), defaultdict(list), defaultdict(list)
    unmapped = []
    for row in unique:
        by_sku[(row["platform"], row["shop_ref"], row["seller_sku"])].append(row)
        if row["barcode"] is not None:
            by_barcode[(row["platform"], row["shop_ref"], row["barcode"])].append(row)
        if row["canonical_sku_ref"] is None:
            unmapped.append(row)
        else:
            groups[(row["canonical_sku_ref"], row["variant_ref"])].append(row)

    mismatches = []
    for kind, index in (("seller_sku", by_sku), ("barcode", by_barcode)):
        for identity, values in index.items():
            bindings = {(row["canonical_sku_ref"], row["variant_ref"]) for row in values
                        if row["canonical_sku_ref"] is not None}
            if len(bindings) > 1:
                mismatches.append({"kind": kind, "identity": list(identity), "records": values})
    return {"ok": True, "kind": "supplied_mapping_review",
            "explicit_groups": [{"canonical_sku_ref": key[0], "variant_ref": key[1],
                                  "records": values} for key, values in groups.items()],
            "unmapped": unmapped, "duplicate_source_records": duplicates,
            "conflicting_source_records": conflicts, "identifier_conflicts": mismatches,
            "note": "Groups reflect explicit supplied links, not inferred matches or catalog changes."}


def fulfillment_model_compare(request):
    """F403 — comparable modeled seller fulfillment costs, not a logistics quote."""
    data = _object(request, ("currency", "placed_orders", "scenarios"))
    currency = _currency(data["currency"])
    count = _integer(data["placed_orders"], "placed_orders", minimum=1)
    results, seen = [], set()
    fields = ("scenario_ref", "platform", "scheme", "outbound_per_order", "handling_per_order",
              "storage_total", "return_rate", "return_logistics_per_return", "other_total",
              "delivery_days", "source_ref")
    costs = ("outbound_per_order", "handling_per_order", "storage_total",
             "return_rate", "return_logistics_per_return", "other_total")
    with localcontext() as context:
        context.prec = 48
        for value in _rows(data["scenarios"]):
            row = _object(value, fields, ("risk_notes",))
            ref = _label(row["scenario_ref"], "scenario_ref")
            if ref in seen:
                raise ValueError("Duplicate scenario_ref")
            seen.add(ref)
            amounts = {key: _number(row[key], key, optional=True) for key in costs}
            rate = amounts["return_rate"]
            if rate is not None and rate > 1:
                raise ValueError("return_rate must be a fraction in [0, 1]")
            days = None if row["delivery_days"] is None else _number(row["delivery_days"], "delivery_days")
            missing = [key for key, amount in amounts.items() if amount is None]
            total = returns = None
            if not missing:
                returns = Decimal(count) * rate
                total = (Decimal(count) * (amounts["outbound_per_order"] + amounts["handling_per_order"])
                         + amounts["storage_total"] + returns * amounts["return_logistics_per_return"]
                         + amounts["other_total"])
            risk_notes = [_label(note, "risk_note") for note in _rows(row.get("risk_notes", []))]
            results.append({"scenario_ref": ref, "platform": _label(row["platform"], "platform"),
                            "scheme": _label(row["scheme"], "scheme"),
                            "source_ref": _label(row["source_ref"], "source_ref"),
                            "missing_cost_fields": missing, "modeled_returns": _amount(returns),
                            "modeled_total": _amount(total),
                            "modeled_cost_per_order": _amount(None if total is None else total / count),
                            "supplied_delivery_days": _amount(days), "supplied_risk_notes": risk_notes})
        complete = [row for row in results if row["modeled_total"] is not None]
        complete.sort(key=lambda row: (Decimal(row["modeled_total"]), row["scenario_ref"]))
    return {"ok": True, "currency": currency, "placed_orders": count, "scenarios": results,
            "cost_order_for_complete_scenarios": [row["scenario_ref"] for row in complete],
            "note": "Model only. Costs, delivery promises and risks must be supplied; no fulfillment change."}


def packing_list_draft(request):
    """F406 — editable seller packing-list data, no carrier order or purchased label."""
    data = _object(request, ("shipment_ref", "warehouse_ref", "document_date", "lines"))
    shipment = _label(data["shipment_ref"], "shipment_ref")
    warehouse = _label(data["warehouse_ref"], "warehouse_ref")
    doc_date = _day(data["document_date"]).isoformat()
    rows = []
    for value in _rows(data["lines"]):
        row = _object(value, ("line_ref", "order_ref", "seller_sku", "barcode", "quantity"))
        rows.append({"line_ref": _label(row["line_ref"], "line_ref"),
                     "order_ref": _label(row["order_ref"], "order_ref"),
                     "seller_sku": _label(row["seller_sku"], "seller_sku"),
                     "barcode": _label(row["barcode"], "barcode", True),
                     "quantity": _integer(row["quantity"], "quantity", minimum=1)})
    unique, duplicates, conflicts = _dedup(rows, ("order_ref", "line_ref"))
    totals = Counter()
    for row in unique:
        totals[(row["seller_sku"], row["barcode"])] += row["quantity"]
    return {"ok": True, "kind": "packing_list_draft", "shipment_ref": shipment,
            "warehouse_ref": warehouse, "document_date": doc_date,
            "lines": unique, "units_in_nonconflicting_lines": sum(totals.values()),
            "sku_totals": [{"seller_sku": key[0], "barcode": key[1], "quantity": qty}
                           for key, qty in totals.items()],
            "missing_barcodes": [row["line_ref"] for row in unique if row["barcode"] is None],
            "duplicates": duplicates, "conflicts": conflicts,
            "note": "Not a carrier label, certified shipping document or shipment booking."}


def shipment_deadline_review(request):
    """F407 — actual supplied seller shipment timestamps versus seller deadlines."""
    data = _object(request, ("as_of", "orders"))
    now = _instant(data["as_of"])
    rows = []
    fields = ("platform", "shop_ref", "order_ref", "ship_by", "status",
              "confirmed_shipped_at", "exception_reason", "source_ref")
    for value in _rows(data["orders"]):
        row = _object(value, fields)
        status = row["status"]
        if status not in {"open", "shipped", "cancelled", "returned", "not_collected", "unknown"}:
            raise ValueError("Unknown order status")
        for field in ("platform", "shop_ref", "order_ref", "source_ref"):
            _label(row[field], field)
        _instant(row["ship_by"], True)
        _instant(row["confirmed_shipped_at"], True)
        _label(row["exception_reason"], "exception_reason", True)
        rows.append(dict(row))
    retained, duplicates, conflicts = _dedup(rows, ("platform", "shop_ref", "order_ref"))
    cases, reasons = [], Counter()
    for row in retained:
        due = _instant(row["ship_by"], True)
        shipped = _instant(row["confirmed_shipped_at"], True)
        status = row["status"]
        if status in {"cancelled", "returned", "not_collected"}:
            outcome = "observed_" + status
        elif shipped is not None and shipped > now:
            outcome = "review_future_receipt"
        elif shipped is not None and status not in {"shipped", "unknown"}:
            outcome = "review_status_receipt_conflict"
        elif shipped is not None and due is not None:
            outcome = "confirmed_on_time" if shipped <= due else "confirmed_late"
        elif status == "shipped":
            outcome = "unknown_shipping_timestamp_or_deadline"
        elif status == "open" and due is not None:
            outcome = "open_overdue" if now > due else "open_before_deadline"
        else:
            outcome = "unknown"
        if row["exception_reason"] is not None and outcome not in {"confirmed_on_time", "open_before_deadline"}:
            reasons[row["exception_reason"]] += 1
        cases.append({"platform": row["platform"], "shop_ref": row["shop_ref"],
                      "order_ref": row["order_ref"], "source_ref": row["source_ref"],
                      "outcome": outcome, "ship_by": row["ship_by"],
                      "confirmed_shipped_at": row["confirmed_shipped_at"],
                      "supplied_exception_reason": row["exception_reason"]})
    return {"ok": True, "as_of": now.isoformat(),
            "counts": dict(Counter(case["outcome"] for case in cases)),
            "cases": cases, "reason_counts_from_supplied_records": dict(reasons),
            "duplicates": duplicates, "conflicts": conflicts,
            "note": "Unknown timestamps and causes are not invented. No order update."}


_CREDITS = {"sale", "adjustment_credit"}
_DEBITS = {"return", "commission", "logistics", "storage", "advertising", "tax", "adjustment_debit"}


def settlement_reconciliation(request):
    """F411 — exact seller payout components and supplied independent bank evidence."""
    data = _object(request, ("currency", "entries", "payouts"))
    currency = _currency(data["currency"])
    entries = []
    fields = ("entry_ref", "payout_ref", "kind", "currency", "amount", "source_ref")
    for value in _rows(data["entries"]):
        row = _object(value, fields)
        for key in ("entry_ref", "payout_ref", "source_ref"):
            _label(row[key], key)
        if _currency(row["currency"]) != currency or row["kind"] not in _CREDITS | _DEBITS:
            raise ValueError("Entries must use the declared currency and a supported component kind")
        amount = _number(row["amount"], "amount", optional=True)
        entries.append({**row, "amount": _amount(amount)})
    unique, duplicates, conflicts = _dedup(entries, ("entry_ref",))
    incomplete = {row["payout_ref"] for group in conflicts for row in group["records"]}
    by_payout = defaultdict(list)
    for row in unique:
        by_payout[row["payout_ref"]].append(row)

    results, seen = [], set()
    with localcontext() as context:
        context.prec = 48
        for value in _rows(data["payouts"]):
            row = _object(value, ("payout_ref", "currency", "coverage_complete", "reported_net",
                                  "bank_received", "provider_receipt_ref", "bank_receipt_ref"))
            ref = _label(row["payout_ref"], "payout_ref")
            if ref in seen:
                raise ValueError("Duplicate payout_ref")
            seen.add(ref)
            if _currency(row["currency"]) != currency or type(row["coverage_complete"]) is not bool:
                raise ValueError("Payout currency and coverage declaration required")
            provider_ref = _label(row["provider_receipt_ref"], "provider_receipt_ref", True)
            bank_ref = _label(row["bank_receipt_ref"], "bank_receipt_ref", True)
            reported = _number(row["reported_net"], "reported_net", optional=True, signed=True)
            bank = _number(row["bank_received"], "bank_received", optional=True, signed=True)
            components = by_payout[ref]
            unknown = [x["entry_ref"] for x in components if x["amount"] is None]
            known_total = sum((Decimal(x["amount"]) if x["kind"] in _CREDITS else -Decimal(x["amount"])
                               for x in components if x["amount"] is not None), Decimal(0))
            complete = row["coverage_complete"] and not unknown and ref not in incomplete
            expected = known_total if complete else None
            provider_difference = None if expected is None or reported is None or provider_ref is None else reported - expected
            bank_difference = None if bank is None or reported is None or bank_ref is None or provider_ref is None else bank - reported
            if any(value is not None and value != 0 for value in (provider_difference, bank_difference)):
                status = "difference_requires_review"
            elif provider_difference is None or bank_difference is None:
                status = "incomplete_evidence"
            else:
                status = "consistent_under_supplied_coverage"
            results.append({"payout_ref": ref, "known_component_total": _amount(known_total),
                            "expected_net_if_complete": _amount(expected), "reported_net": _amount(reported),
                            "bank_received": _amount(bank), "provider_receipt_ref": provider_ref,
                            "bank_receipt_ref": bank_ref, "reported_minus_components": _amount(provider_difference),
                            "bank_minus_reported": _amount(bank_difference), "unknown_entries": unknown,
                            "status": status, "components": components})
    return {"ok": True, "currency": currency, "payouts": results, "duplicates": duplicates,
            "conflicts": conflicts, "unlinked_entries": [row for row in unique if row["payout_ref"] not in seen],
            "note": "Amounts and receipt references are supplied evidence, not a bank or marketplace verification."}


def charge_discrepancy_review(request):
    """F412 — compare specific supplied charge receipts against explicit dated fee rules."""
    data = _object(request, ("currency", "tolerance", "rules", "charges"))
    currency = _currency(data["currency"])
    tolerance = _number(data["tolerance"], "tolerance")
    rules = {}
    for value in _rows(data["rules"]):
        row = _object(value, ("rule_ref", "kind", "currency", "method", "rate", "valid_from", "valid_through", "source_ref"))
        ref = _label(row["rule_ref"], "rule_ref")
        if ref in rules or _currency(row["currency"]) != currency or row["method"] not in {"fixed", "fraction", "per_unit"}:
            raise ValueError("Duplicate or incompatible fee rule")
        _label(row["kind"], "kind")
        rate = _number(row["rate"], "rate")
        if row["method"] == "fraction" and rate > 1:
            raise ValueError("Fractional rate must be in [0, 1]")
        start = _day(row["valid_from"])
        end = None if row["valid_through"] is None else _day(row["valid_through"])
        if end is not None and end < start:
            raise ValueError("Invalid rule validity window")
        rules[ref] = (row["kind"], row["method"], rate, start, end, _label(row["source_ref"], "source_ref"))

    results, seen = [], set()
    with localcontext() as context:
        context.prec = 48
        for value in _rows(data["charges"]):
            row = _object(value, ("charge_ref", "kind", "currency", "charged_amount", "observed_on",
                                  "rule_ref", "basis_amount", "basis_units", "source_ref"))
            ref = _label(row["charge_ref"], "charge_ref")
            if ref in seen or _currency(row["currency"]) != currency:
                raise ValueError("Duplicate charge or incompatible currency")
            seen.add(ref)
            _label(row["kind"], "kind")
            source = _label(row["source_ref"], "source_ref")
            rule_ref = _label(row["rule_ref"], "rule_ref", True)
            charged = _number(row["charged_amount"], "charged_amount", optional=True)
            basis = _number(row["basis_amount"], "basis_amount", optional=True)
            units = _number(row["basis_units"], "basis_units", optional=True)
            day = _day(row["observed_on"])
            rule = rules.get(rule_ref)
            expected = difference = rule_source = None
            status = "missing_or_inapplicable_rule"
            if rule is not None:
                kind, method, rate, start, end, rule_source = rule
                if kind == row["kind"] and start <= day and (end is None or day <= end):
                    if method == "fixed":
                        expected = rate
                    elif method == "fraction" and basis is not None:
                        expected = basis * rate
                    elif method == "per_unit" and units is not None:
                        expected = units * rate
                    status = "missing_amount_or_basis"
                    if expected is not None and charged is not None:
                        difference = charged - expected
                        status = "difference_requires_review" if abs(difference) > tolerance else "within_supplied_tolerance"
            results.append({"charge_ref": ref, "kind": row["kind"], "rule_ref": rule_ref, "rule_source_ref": rule_source,
                            "source_ref": source, "charged_amount": _amount(charged),
                            "calculated_from_supplied_rule": _amount(expected), "difference": _amount(difference),
                            "status": status})
    return {"ok": True, "currency": currency, "tolerance": _amount(tolerance),
            "charges": results, "counts": dict(Counter(row["status"] for row in results)),
            "note": "Potential arithmetic discrepancies require review of contractual rounding and actual records; no claim or refund action."}
