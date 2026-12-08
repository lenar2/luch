"""Editable local educational order book and supplied payment ledger export."""
from __future__ import annotations

from collections import defaultdict
import json

from business_records import _revision, _optional_day, _unique, _edit_one
from business_sale_review import _currency, _minor, _refs, _state
from document_media import _artifact
from office_evidence import _object, _array, _text, _instant
from workbook_xlsx import create_xlsx


SCHEMA = "luch.local-order-book.v1"


def _line(raw):
    row = _object(raw, ("line_ref", "offer_ref", "description", "quantity", "unit_price_minor", "discount_minor"))
    quantity = row["quantity"]
    if type(quantity) is not int or quantity < 1:
        raise ValueError("Order line quantity must be a positive integer")
    price, discount = _minor(row["unit_price_minor"]), _minor(row["discount_minor"])
    if discount > quantity * price:
        raise ValueError("Line discount exceeds its exact line amount")
    return {"line_ref": _text(row["line_ref"], "line_ref"), "offer_ref": _text(row["offer_ref"], "known offer_ref"),
            "description": _text(row["description"], "order line description"), "quantity": quantity,
            "unit_price_minor": price, "discount_minor": discount}


def _total(lines, fees):
    return fees + sum(line["quantity"] * line["unit_price_minor"] - line["discount_minor"] for line in lines)


def _order(raw):
    row = _object(raw, ("order_ref", "currency", "created_on", "record_state", "lines", "additional_fee_minor", "declared_total_minor", "source_ref"))
    lines = _unique(row["lines"], "line_ref", _line)
    if not lines:
        raise ValueError("An order record must include an explicit line")
    fees, declared = _minor(row["additional_fee_minor"]), _minor(row["declared_total_minor"])
    if _total(lines, fees) != declared:
        raise ValueError("Declared order total differs from the exact supplied lines and fees")
    created = _optional_day(row["created_on"])
    if created is None:
        raise ValueError("Supply the order record's date")
    return {"order_ref": _text(row["order_ref"], "order_ref"), "currency": _currency(row["currency"]), "created_on": created,
            "record_state": _state(row["record_state"], {"draft", "confirmed_in_supplied_record", "cancelled_in_supplied_record", "unknown"}),
            "lines": lines, "additional_fee_minor": fees, "declared_total_minor": declared, "source_ref": _text(row["source_ref"], "source_ref")}


def _book(raw):
    row = _object(raw, ("schema", "workspace_ref", "revision", "orders"))
    if row["schema"] != SCHEMA:
        raise ValueError("Expected a local order book")
    return {"schema": SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"),
            "revision": _revision(row["revision"]), "orders": _unique(row["orders"], "order_ref", _order)}


def school_order_record_workbench(request):
    """F185 — view or edit one exact local school order record; never create a live order."""
    data = _object(request, ("book", "expected_revision", "mode", "order_ref", "order"))
    book = _book(data["book"])
    if _revision(data["expected_revision"]) != book["revision"]:
        raise ValueError("Expected revision does not match local order book")
    mode, ref = _state(data["mode"], {"view", "create", "replace"}), _text(data["order_ref"], "order_ref")
    if mode == "view":
        if data["order"] is not None:
            raise ValueError("Viewing an order does not accept replacement data")
        record = next((order for order in book["orders"] if order["order_ref"] == ref), None)
        return {"ok": record is not None, "workspace_ref": book["workspace_ref"], "record": record,
                "note": "An exact supplied local order record, not a provider search or order verification."}
    record = _order(data["order"])
    if record["order_ref"] != ref:
        raise ValueError("Explicit order_ref must match the record being edited")
    _edit_one(book, "orders", "order_ref", record, mode)
    book["revision"] += 1
    clean = _book(book)
    doc = {"book": clean, "changed_order_ref": ref, "operation": mode,
           "note": "A local order book revision only; no provider order, customer contact, payment or access is created or changed."}
    return _artifact(doc, (json.dumps(clean, ensure_ascii=True, indent=2) + "\n").encode("utf-8"), "json")


def school_payment_ledger_document(request):
    """F186 — exact supplied cross-order charge/refund ledger and editable XLSX."""
    data = _object(request, ("book", "as_of", "coverage_complete_order_refs", "observations"))
    book = _book(data["book"])
    now = _instant(data["as_of"])
    orders = {o["order_ref"]: o for o in book["orders"]}
    coverage = set(_refs(data["coverage_complete_order_refs"], "complete ledger order reference"))
    if not coverage <= orders.keys():
        raise ValueError("Ledger coverage must identify known orders")
    groups, excluded = defaultdict(list), 0
    for raw in _array(data["observations"]):
        row = _object(raw, ("workspace_ref", "order_ref", "entry_ref", "kind", "currency", "amount_minor", "state", "observed_at", "source_ref"))
        if _text(row["workspace_ref"], "workspace_ref") != book["workspace_ref"] or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        ref = _text(row["entry_ref"], "entry_ref")
        groups[ref].append({"order_ref": _text(row["order_ref"], "order_ref"), "kind": _state(row["kind"], {"charge", "refund"}),
                            "currency": _currency(row["currency"]), "amount_minor": _minor(row["amount_minor"]),
                            "state": _state(row["state"], {"pending", "posted", "failed", "unknown"}),
                            "observed_at": _instant(row["observed_at"]).isoformat(), "source_ref": _text(row["source_ref"], "source_ref")})
    retained, conflicts, unknown, conflicted_orders = defaultdict(list), [], [], set()
    for ref, rows in sorted(groups.items()):
        identity = {(r["order_ref"], r["kind"], r["currency"], r["amount_minor"]) for r in rows}
        latest = max(r["observed_at"] for r in rows)
        states = {r["state"] for r in rows if r["observed_at"] == latest}
        posted_times = [r["observed_at"] for r in rows if r["state"] == "posted"]
        regression = bool(posted_times) and any(r["state"] != "posted" and r["observed_at"] >= min(posted_times) for r in rows)
        if len(identity) != 1 or len(states) != 1 or regression:
            conflicts.append({"entry_ref": ref, "observations": rows, "reason": "conflicting_identity_or_state"})
            conflicted_orders.update(r["order_ref"] for r in rows if r["order_ref"] in orders)
            continue
        order, kind, currency, amount = next(iter(identity))
        if order not in orders:
            unknown.append({"entry_ref": ref, "order_ref": order, "reason": "order_not_supplied"})
            continue
        if orders[order]["currency"] != currency:
            conflicted_orders.add(order)
            conflicts.append({"entry_ref": ref, "observations": rows, "reason": "order_currency_mismatch"})
            continue
        retained[order].append({"entry_ref": ref, "kind": kind, "amount_minor": amount, "state": next(iter(states)),
                                "latest_observation_at": latest, "source_refs": sorted({r["source_ref"] for r in rows})})
    result, totals = [], defaultdict(lambda: {"known_posted_charge_minor": 0, "known_posted_refund_minor": 0, "complete_order_count": 0, "supplied_order_count": 0})
    for ref, order in orders.items():
        entries = retained[ref]
        charge = sum(r["amount_minor"] for r in entries if r["state"] == "posted" and r["kind"] == "charge")
        refund = sum(r["amount_minor"] for r in entries if r["state"] == "posted" and r["kind"] == "refund")
        net, expected = charge - refund, order["declared_total_minor"]
        unresolved = [r["entry_ref"] for r in entries if r["state"] in {"pending", "unknown"}]
        complete = ref in coverage and ref not in conflicted_orders and not unresolved and net >= 0
        status = ("conflicting_or_incomplete_supplied_ledger" if not complete else "net_below_recorded_order_total" if net < expected
                  else "net_above_recorded_order_total" if net > expected else "matching_recorded_total")
        result.append({"order_ref": ref, "currency": order["currency"], "record_state": order["record_state"], "recorded_total_minor": expected,
                       "known_posted_charge_minor": charge, "known_posted_refund_minor": refund, "known_net_minor": net,
                       "difference_from_recorded_total_minor": expected - net if complete else None, "supplied_ledger_complete": complete,
                       "status": status, "unresolved_receipt_refs": unresolved, "supplied_entries": entries})
        aggregate = totals[order["currency"]]
        aggregate["known_posted_charge_minor"] += charge
        aggregate["known_posted_refund_minor"] += refund
        aggregate["complete_order_count"] += int(complete)
        aggregate["supplied_order_count"] += 1
    def textcell(value):
        return {"type": "text", "value": "" if value is None else str(value)}
    columns = ["order_ref", "currency", "record_state", "recorded_total_minor", "known_posted_charge_minor", "known_posted_refund_minor",
               "known_net_minor", "difference_from_recorded_total_minor", "supplied_ledger_complete", "status"]
    sheets = [{"name": "Order ledger", "rows": [[textcell(c) for c in columns]] + [[textcell(r[c]) for c in columns] for r in result]}]
    total_columns = ["currency", "known_posted_charge_minor", "known_posted_refund_minor", "complete_order_count", "supplied_order_count"]
    total_rows = [{"currency": currency, **values} for currency, values in sorted(totals.items())]
    sheets.append({"name": "Known totals", "rows": [[textcell(c) for c in total_columns]] + [[textcell(r[c]) for c in total_columns] for r in total_rows]})
    summary = {"workspace_ref": book["workspace_ref"], "as_of": now.isoformat(), "orders": result, "known_totals_by_currency": total_rows,
               "conflicting_receipts": conflicts, "unknown_order_receipts": unknown, "other_scope_or_future_records_excluded": excluded,
               "note": "Supplied payment records only. XLSX amounts are text in exact minor units; no provider read, payment/refund, reminder, entitlement or financial verification."}
    return summary, create_xlsx({"sheets": sheets}), "xlsx"


def local_order_total_discrepancy_repair(request):
    """F426 — diagnose and repair one stale local order total using exact supplied terms.

    The operation can only change a named record's declared total when its
    original lines/fees/currency agree with a separately supplied authoritative
    record. It never writes a provider order, changes a price, or runs a workflow.
    """
    data = _object(request, ("book", "expected_revision", "order_ref", "confirmed_terms"))
    raw = _object(data["book"], ("schema", "workspace_ref", "revision", "orders"))
    if raw["schema"] != SCHEMA or _revision(raw["revision"]) != _revision(data["expected_revision"]):
        raise ValueError("Expected revision does not match local order book")
    workspace = _text(raw["workspace_ref"], "workspace_ref")
    ref = _text(data["order_ref"], "order_ref")
    candidates = _array(raw["orders"])
    ids = [_text(_object(row, ("order_ref", "currency", "created_on", "record_state", "lines", "additional_fee_minor",
                                "declared_total_minor", "source_ref"))["order_ref"], "order_ref") for row in candidates]
    if len(set(ids)) != len(ids) or ref not in ids:
        raise ValueError("Select one exact, unique local order record")
    index = ids.index(ref)
    target = candidates[index]
    lines = _unique(target["lines"], "line_ref", _line)
    fees = _minor(target["additional_fee_minor"])
    prior_total = _minor(target["declared_total_minor"])
    calculated = _minor(_total(lines, fees))
    # Validate every other field in the target without hiding its original discrepancy.
    normalized = _order({**target, "declared_total_minor": calculated})
    others = [_order(row) for i, row in enumerate(candidates) if i != index]
    terms = _object(data["confirmed_terms"], ("workspace_ref", "order_ref", "currency", "lines", "additional_fee_minor", "declared_total_minor", "source_ref"))
    if (_text(terms["workspace_ref"], "confirmed workspace_ref"), _text(terms["order_ref"], "confirmed order_ref")) != (workspace, ref):
        raise ValueError("Confirmed terms must identify the exact same workspace and order")
    witness_lines = _unique(terms["lines"], "line_ref", _line)
    witness_fees, witness_total = _minor(terms["additional_fee_minor"]), _minor(terms["declared_total_minor"])
    witness_source = _text(terms["source_ref"], "confirmed terms source_ref")
    witness_currency = _currency(terms["currency"])
    witness_valid = bool(witness_lines) and _total(witness_lines, witness_fees) == witness_total
    same_terms = (witness_currency == normalized["currency"] and witness_fees == fees
                  and {row["line_ref"]: row for row in lines} == {row["line_ref"]: row for row in witness_lines})
    diagnosis = {"order_ref": ref, "workspace_ref": workspace, "original_declared_total_minor": prior_total,
                 "calculated_total_minor": calculated, "confirmed_terms_total_minor": witness_total,
                 "confirmed_terms_source_ref": witness_source, "confirmed_terms_arithmetic_consistent": witness_valid,
                 "same_lines_fees_and_currency": same_terms, "original_difference_minor": prior_total - calculated}
    if not witness_valid or not same_terms or witness_total != calculated:
        return {"ok": False, "diagnosis": diagnosis, "status": "supplied_terms_do_not_establish_a_stale_total_only",
                "note": "The conflicting terms remain for manual review; no local or external correction occurred."}
    if prior_total == calculated:
        return {"ok": True, "diagnosis": diagnosis, "status": "no_local_total_discrepancy",
                "note": "The supplied local total already matches the confirmed terms. No edit occurred."}
    repaired = {**normalized, "source_ref": witness_source}
    repaired_rows = list(others)
    repaired_rows.insert(index, repaired)
    updated = _book({"schema": SCHEMA, "workspace_ref": workspace, "revision": raw["revision"] + 1, "orders": repaired_rows})
    final = next(row for row in updated["orders"] if row["order_ref"] == ref)
    after = _total(final["lines"], final["additional_fee_minor"])
    if after != final["declared_total_minor"] or after != witness_total:
        raise ValueError("Local corrected record does not reconcile")
    summary = {"ok": True, "status": "local_stale_declared_total_corrected", "diagnosis": diagnosis,
               "previous_source_ref": normalized["source_ref"], "book": updated,
               "after_declared_total_minor": final["declared_total_minor"], "after_calculated_total_minor": after,
               "after_difference_minor": 0,
               "note": "The returned local record reconciles to explicitly supplied terms. No provider, payment, entitlement, task or external workflow is touched."}
    return _artifact(summary, (json.dumps(updated, ensure_ascii=True, indent=2) + "\n").encode("utf-8"), "json")
