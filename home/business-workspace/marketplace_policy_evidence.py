"""Manual marketplace proposal and receipt review on supplied seller data only.

These functions do not alter prices, bids, budgets, shipments, orders, claims,
accounts, tracking or attribution. They never schedule or dispatch work.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import fields, replace
from decimal import Decimal, localcontext

from marketplace_calculations import OrderEconomics, unit_economics
from marketplace_evidence import (_object, _rows, _label, _number, _integer,
                                  _amount, _currency, _day, _instant, _dedup)
from marketplace_analytics import _optional_count, _boolean, _divide, _period


def _fraction(value, name, optional=False, signed=False):
    result = _number(value, name, optional=optional, signed=signed)
    if result is not None and result > 1:
        raise ValueError(f"{name} must be a fraction, not a percent")
    return result


def _state(checks):
    values = tuple(checks.values())
    if any(value is False for value in values):
        return "outside_supplied_conditions"
    return "incomplete_evidence" if any(value is None for value in values) else "within_supplied_conditions"


def price_proposal_review(request):
    """F395 — compare one supplied seller proposal with stated price/stock/margin rules."""
    data = _object(request, ("economics", "proposed_price", "minimum_price", "maximum_price",
                             "minimum_margin", "available_stock", "minimum_stock", "policy_source_ref"))
    keys = [field.name for field in fields(OrderEconomics)]
    baseline = OrderEconomics(**_object(data["economics"], keys))
    proposed = _number(data["proposed_price"], "proposed_price")
    low = _number(data["minimum_price"], "minimum_price", optional=True)
    high = _number(data["maximum_price"], "maximum_price", optional=True)
    margin_floor = _fraction(data["minimum_margin"], "minimum_margin", optional=True)
    stock = _optional_count(data["available_stock"], "available_stock")
    stock_floor = _optional_count(data["minimum_stock"], "minimum_stock")
    if low is not None and high is not None and low > high:
        raise ValueError("Invalid supplied price interval")
    model = unit_economics(replace(baseline, sale_price=proposed))
    margin = None if model.get("margin") is None else Decimal(model["margin"])
    checks = {
        "minimum_price_met": None if low is None else proposed >= low,
        "maximum_price_met": None if high is None else proposed <= high,
        "minimum_margin_met": None if margin is None or margin_floor is None else margin >= margin_floor,
        "minimum_stock_met": None if stock is None or stock_floor is None else stock >= stock_floor,
    }
    return {"ok": True, "proposed_price": _amount(proposed), "modeled_economics": model,
            "supplied_stock": stock, "policy_source_ref": _label(data["policy_source_ref"], "policy_source_ref"),
            "checks": checks, "status": _state(checks),
            "note": "Condition review only, not authority to change price or a provider action."}


def ad_budget_proposal_review(request):
    """F398 — review supplied proposed amounts against explicit seller limits."""
    data = _object(request, ("currency", "campaigns"))
    currency = _currency(data["currency"])
    seen, results = set(), []
    with localcontext() as ctx:
        ctx.prec = 48
        for value in _rows(data["campaigns"]):
            row = _object(value, ("campaign_ref", "current_spend", "proposed_incremental_budget", "total_budget_limit",
                                  "proposed_bid", "bid_limit", "expected_net_margin", "minimum_margin",
                                  "policy_source_ref", "source_ref"))
            ref = _label(row["campaign_ref"], "campaign_ref")
            if ref in seen:
                raise ValueError("Duplicate campaign_ref")
            seen.add(ref)
            spend = _number(row["current_spend"], "current_spend", optional=True)
            addition = _number(row["proposed_incremental_budget"], "proposed_incremental_budget")
            limit = _number(row["total_budget_limit"], "total_budget_limit", optional=True)
            bid = _number(row["proposed_bid"], "proposed_bid", optional=True)
            bid_limit = _number(row["bid_limit"], "bid_limit", optional=True)
            margin = _fraction(row["expected_net_margin"], "expected_net_margin", optional=True, signed=True)
            minimum = _fraction(row["minimum_margin"], "minimum_margin", optional=True)
            total = None if spend is None else spend + addition
            checks = {"total_budget_within_limit": None if total is None or limit is None else total <= limit,
                      "expected_margin_at_least_minimum": None if margin is None or minimum is None else margin >= minimum}
            if bid is not None:
                checks["bid_within_limit"] = None if bid_limit is None else bid <= bid_limit
            results.append({"campaign_ref": ref, "supplied_current_spend": _amount(spend),
                            "proposed_incremental_budget": _amount(addition), "projected_total": _amount(total),
                            "proposed_bid": _amount(bid), "checks": checks, "status": _state(checks),
                            "policy_source_ref": _label(row["policy_source_ref"], "policy_source_ref"),
                            "source_ref": _label(row["source_ref"], "source_ref")})
    return {"ok": True, "currency": currency, "campaigns": results,
            "note": "No bid or budget is chosen, changed or submitted. The margin is supplied, not predicted."}


def ad_spend_exception_review(request):
    """F399 — identify observed spend above an explicitly supplied window limit."""
    data = _object(request, ("currency", "rows"))
    currency = _currency(data["currency"])
    rows = []
    for value in _rows(data["rows"]):
        row = _object(value, ("campaign_ref", "period_start", "period_end", "observed_spend", "window_limit",
                              "source_ref", "policy_source_ref", "stop_receipt_ref"))
        _period(row["period_start"], row["period_end"])
        rows.append({**{k: _label(row[k], k) for k in ("campaign_ref", "period_start", "period_end", "source_ref", "policy_source_ref")},
                     "observed_spend": _amount(_number(row["observed_spend"], "observed_spend", optional=True)),
                     "window_limit": _amount(_number(row["window_limit"], "window_limit", optional=True)),
                     "stop_receipt_ref": _label(row["stop_receipt_ref"], "stop_receipt_ref", True)})
    unique, duplicates, conflicts = _dedup(rows, ("campaign_ref", "period_start", "period_end"))
    with localcontext() as ctx:
        ctx.prec = 48
        for row in unique:
            observed = None if row["observed_spend"] is None else Decimal(row["observed_spend"])
            limit = None if row["window_limit"] is None else Decimal(row["window_limit"])
            excess = None if observed is None or limit is None else max(Decimal(0), observed - limit)
            row["over_supplied_limit_amount"] = _amount(excess)
            row["status"] = "incomplete_evidence" if excess is None else ("threshold_exceeded" if excess > 0 else "within_supplied_limit")
    return {"ok": True, "currency": currency, "reviews": unique, "duplicates": duplicates, "conflicts": conflicts,
            "note": "This is a manual review of supplied amounts. A stop reference is only supplied evidence; no campaign is stopped or corrected."}


def supply_slot_preview(request):
    """F404 — draft seller supply quantities and compare supplied warehouse-slot evidence."""
    data = _object(request, ("supply_ref", "planned_date", "lines", "warehouse_options"))
    supply = _label(data["supply_ref"], "supply_ref")
    planned = _day(data["planned_date"])
    lines, options, option_keys = [], [], set()
    for value in _rows(data["lines"]):
        row = _object(value, ("line_ref", "seller_sku", "quantity"))
        lines.append({"line_ref": _label(row["line_ref"], "line_ref"), "seller_sku": _label(row["seller_sku"], "seller_sku"),
                      "quantity": _integer(row["quantity"], "quantity", minimum=1)})
    unique, duplicates, conflicts = _dedup(lines, ("line_ref",))
    total = sum(row["quantity"] for row in unique)
    for value in _rows(data["warehouse_options"]):
        row = _object(value, ("warehouse_ref", "slot_ref", "slot_date", "capacity_units", "available", "source_ref"))
        warehouse = _label(row["warehouse_ref"], "warehouse_ref")
        slot = _label(row["slot_ref"], "slot_ref")
        if (warehouse, slot) in option_keys:
            raise ValueError("Duplicate warehouse slot")
        option_keys.add((warehouse, slot))
        slot_date = _day(row["slot_date"])
        capacity = _optional_count(row["capacity_units"], "capacity_units")
        available = _boolean(row["available"], "available", True)
        if slot_date != planned or available is False or (capacity is not None and capacity < total):
            status = "outside_supplied_conditions"
        elif not unique or conflicts or available is None or capacity is None:
            status = "incomplete_evidence"
        else:
            status = "within_supplied_conditions"
        options.append({"warehouse_ref": warehouse, "slot_ref": slot, "slot_date": slot_date.isoformat(),
                        "supplied_capacity_units": capacity, "supplied_available": available, "status": status,
                        "source_ref": _label(row["source_ref"], "source_ref")})
    return {"ok": True, "supply_ref": supply, "planned_date": planned.isoformat(), "lines": unique,
            "units_in_nonconflicting_lines": total, "duplicates": duplicates, "conflicts": conflicts,
            "warehouse_option_review": options,
            "note": "A slot observation is not a reservation. No warehouse, supply or booking is changed."}


def seller_order_status_review(request):
    """F405 — latest coherent supplied order-line/status evidence as of an explicit clock."""
    data = _object(request, ("as_of", "orders", "events"))
    now = _instant(data["as_of"])
    orders, events = [], []
    identity = ("platform", "shop_ref", "order_ref")
    for value in _rows(data["orders"]):
        row = _object(value, (*identity, "expected_quantity", "source_ref"))
        orders.append({**{k: _label(row[k], k) for k in (*identity, "source_ref")},
                       "expected_quantity": _optional_count(row["expected_quantity"], "expected_quantity")})
    for value in _rows(data["events"]):
        row = _object(value, (*identity, "event_ref", "observed_at", "status", "quantity", "source_ref"))
        if row["status"] not in {"created", "preparing", "packed", "shipped", "delivered", "cancelled", "returned", "unknown"}:
            raise ValueError("Unsupported supplied order status")
        events.append({**{k: _label(row[k], k) for k in (*identity, "event_ref", "source_ref")},
                       "observed_at": _instant(row["observed_at"]).isoformat(), "status": row["status"],
                       "quantity": _optional_count(row["quantity"], "quantity")})
    known, order_dups, order_conflicts = _dedup(orders, identity)
    observed, event_dups, event_conflicts = _dedup(events, ("platform", "shop_ref", "event_ref"))
    def key(row):
        return tuple(row[k] for k in identity)
    bad = {key(row) for group in (*order_conflicts, *event_conflicts) for row in group["records"]}
    order_map = {key(row): row for row in known}
    by_order = defaultdict(list)
    for row in observed:
        by_order[key(row)].append(row)
    result = []
    for k in sorted(set(order_map) | set(by_order) | bad):
        order = order_map.get(k)
        past = sorted((row for row in by_order[k] if _instant(row["observed_at"]) <= now), key=lambda row: row["observed_at"])
        future = [row for row in by_order[k] if _instant(row["observed_at"]) > now]
        last = [row for row in past if row["observed_at"] == past[-1]["observed_at"]] if past else []
        states = {(row["status"], row["quantity"]) for row in last}
        if k in bad or len(states) > 1:
            status, state = "conflicting_evidence", None
        elif not last or not order:
            status, state = "incomplete_evidence", None
        else:
            status, state = "latest_supplied_state", last[0]
        expected = None if order is None else order["expected_quantity"]
        observed_quantity = None if state is None else state["quantity"]
        result.append({**dict(zip(identity, k)), "status": status, "latest_state": state,
                       "expected_quantity": expected, "quantity_difference": None if expected is None or observed_quantity is None else observed_quantity - expected,
                       "latest_evidence": last, "future_evidence": future})
    return {"ok": True, "as_of": now.isoformat(), "orders": result,
            "duplicates": {"orders": order_dups, "events": event_dups},
            "conflicts": {"orders": order_conflicts, "events": event_conflicts},
            "note": "Latest supplied evidence only; no order is prepared, cancelled or changed."}


def seller_return_case_review(request):
    """F408 — local seller return document and explicit refund-evidence review."""
    data = _object(request, ("as_of", "cases"))
    as_of = _day(data["as_of"])
    cases, seen = [], set()
    for value in _rows(data["cases"]):
        row = _object(value, ("case_ref", "order_ref", "seller_sku", "opened_on", "status", "deadline",
                              "currency", "refund_amount", "refund_receipt_ref", "source_ref", "required_documents"))
        ref = _label(row["case_ref"], "case_ref")
        if ref in seen or row["status"] not in {"open", "approved", "denied", "completed", "unknown"}:
            raise ValueError("Duplicate case or unsupported supplied status")
        seen.add(ref)
        opened = _day(row["opened_on"])
        deadline = None if row["deadline"] is None else _day(row["deadline"])
        if opened > as_of or (deadline is not None and deadline < opened):
            raise ValueError("Invalid supplied case dates")
        currency = _currency(row["currency"])
        amount = _number(row["refund_amount"], "refund_amount", optional=True)
        receipt = _label(row["refund_receipt_ref"], "refund_receipt_ref", True)
        documents, kinds = [], set()
        for v in _rows(row["required_documents"]):
            item = _object(v, ("kind", "provided_ref"))
            kind = _label(item["kind"], "kind")
            if kind in kinds:
                raise ValueError("Duplicate required document kind")
            kinds.add(kind)
            documents.append({"kind": kind, "provided_ref": _label(item["provided_ref"], "provided_ref", True)})
        overdue = None if deadline is None or row["status"] == "unknown" else row["status"] in {"open", "approved"} and deadline < as_of
        evidence = "supplied_receipt_with_amount" if receipt is not None and amount is not None else "refund_evidence_incomplete"
        cases.append({"case_ref": ref, "order_ref": _label(row["order_ref"], "order_ref"),
                      "seller_sku": _label(row["seller_sku"], "seller_sku"), "source_ref": _label(row["source_ref"], "source_ref"),
                      "supplied_status": row["status"], "deadline": row["deadline"], "open_overdue": overdue,
                      "currency": currency, "supplied_refund_amount": _amount(amount), "refund_receipt_ref": receipt,
                      "refund_evidence_status": evidence, "missing_documents": [item["kind"] for item in documents if item["provided_ref"] is None],
                      "documents": documents})
    return {"ok": True, "as_of": as_of.isoformat(), "cases": cases,
            "note": "A status or supplied receipt reference is not a verified reimbursement. No claim, contact or refund action."}


def seller_health_snapshot_review(request):
    """F413 — compare supplied account quality metrics against explicit policy thresholds."""
    data = _object(request, ("as_of", "shops"))
    as_of = _day(data["as_of"])
    results, seen = [], set()
    for value in _rows(data["shops"]):
        row = _object(value, ("platform", "shop_ref", "observed_on", "metrics", "notices"))
        key = (_label(row["platform"], "platform"), _label(row["shop_ref"], "shop_ref"))
        if key in seen or _day(row["observed_on"]) > as_of:
            raise ValueError("Duplicate shop or future observation")
        seen.add(key)
        metrics, notices, metric_ids, notice_ids = [], [], set(), set()
        for v in _rows(row["metrics"]):
            item = _object(v, ("metric_ref", "value", "threshold", "direction", "unit", "source_ref", "policy_source_ref"))
            ref = _label(item["metric_ref"], "metric_ref")
            if ref in metric_ids or item["direction"] not in {"at_least", "at_most"}:
                raise ValueError("Duplicate metric or unsupported comparison")
            metric_ids.add(ref)
            value = _number(item["value"], "value", optional=True, signed=True)
            threshold = _number(item["threshold"], "threshold", optional=True, signed=True)
            passed = None if value is None or threshold is None else (value >= threshold if item["direction"] == "at_least" else value <= threshold)
            metrics.append({"metric_ref": ref, "value": _amount(value), "supplied_threshold": _amount(threshold),
                            "unit": _label(item["unit"], "unit"), "within_supplied_threshold": passed,
                            "source_ref": _label(item["source_ref"], "source_ref"),
                            "policy_source_ref": _label(item["policy_source_ref"], "policy_source_ref")})
        for v in _rows(row["notices"]):
            item = _object(v, ("notice_ref", "status", "due_on", "source_ref"))
            ref = _label(item["notice_ref"], "notice_ref")
            if ref in notice_ids or item["status"] not in {"open", "resolved", "unknown"}:
                raise ValueError("Duplicate notice or unsupported supplied status")
            notice_ids.add(ref)
            due = None if item["due_on"] is None else _day(item["due_on"])
            overdue = None if due is None or item["status"] == "unknown" else item["status"] == "open" and due < as_of
            notices.append({"notice_ref": ref, "supplied_status": item["status"], "due_on": item["due_on"],
                            "open_overdue": overdue, "source_ref": _label(item["source_ref"], "source_ref")})
        results.append({"platform": key[0], "shop_ref": key[1], "observed_on": row["observed_on"],
                        "metrics": metrics, "notices": notices})
    return {"ok": True, "as_of": as_of.isoformat(), "shops": results,
            "note": "Snapshot review only; no current account access, ongoing monitoring or action on notifications."}


def traffic_sales_evidence_review(request):
    """F414 — aggregate exact explicitly attributed seller sale receipts without tracking."""
    data = _object(request, ("currency", "period_start", "period_end", "sales_coverage_complete", "channels", "sales"))
    currency = _currency(data["currency"])
    period = _period(data["period_start"], data["period_end"])
    complete = _boolean(data["sales_coverage_complete"], "sales_coverage_complete")
    channels, sales = {}, []
    for value in _rows(data["channels"]):
        row = _object(value, ("channel_ref", "period_start", "period_end", "clicks", "spend", "source_ref"))
        ref = _label(row["channel_ref"], "channel_ref")
        if ref in channels or _period(row["period_start"], row["period_end"]) != period:
            raise ValueError("Duplicate channel or mismatching declared period")
        channels[ref] = {"channel_ref": ref, "supplied_clicks": _optional_count(row["clicks"], "clicks"),
                         "supplied_spend": _amount(_number(row["spend"], "spend", optional=True)),
                         "source_ref": _label(row["source_ref"], "source_ref")}
    for value in _rows(data["sales"]):
        row = _object(value, ("sale_receipt_ref", "order_ref", "currency", "observed_on", "net_sales",
                              "explicit_channel_ref", "attribution_evidence_ref", "source_ref"))
        if _currency(row["currency"]) != currency or not period[0] <= _day(row["observed_on"]) <= period[1]:
            raise ValueError("Sale outside declared currency or interval")
        sales.append({"sale_receipt_ref": _label(row["sale_receipt_ref"], "sale_receipt_ref"),
                      "order_ref": _label(row["order_ref"], "order_ref"), "observed_on": row["observed_on"],
                      "net_sales": _amount(_number(row["net_sales"], "net_sales", optional=True)),
                      "explicit_channel_ref": _label(row["explicit_channel_ref"], "explicit_channel_ref", True),
                      "attribution_evidence_ref": _label(row["attribution_evidence_ref"], "attribution_evidence_ref", True),
                      "source_ref": _label(row["source_ref"], "source_ref")})
    unique, duplicates, conflicts = _dedup(sales, ("sale_receipt_ref",))
    # Repeated order-level receipts might represent duplicates rather than disjoint sales.
    by_order = defaultdict(list)
    for row in unique:
        by_order[row["order_ref"]].append(row)
    repeated_orders = {key for key, rows in by_order.items() if len(rows) > 1}
    linked, unresolved = defaultdict(list), []
    for row in unique:
        channel = row["explicit_channel_ref"]
        if row["order_ref"] in repeated_orders or channel not in channels or row["attribution_evidence_ref"] is None:
            unresolved.append(row)
        else:
            linked[channel].append(row)
    results = []
    with localcontext() as ctx:
        ctx.prec = 48
        full = complete and not conflicts and not unresolved and all(row["net_sales"] is not None for row in unique)
        for ref, row in channels.items():
            receipts = linked[ref]
            known = sum((Decimal(item["net_sales"]) for item in receipts if item["net_sales"] is not None), Decimal(0))
            spend = None if row["supplied_spend"] is None else Decimal(row["supplied_spend"])
            results.append({**row, "explicitly_linked_receipts": receipts, "known_associated_sales": _amount(known),
                            "associated_sales_if_complete": _amount(known) if full else None,
                            "associated_sales_to_spend_if_complete": _divide(known, spend) if full else None})
    return {"ok": True, "currency": currency, "channels": results,
            "unresolved": unresolved, "duplicate_order_refs": sorted(repeated_orders), "duplicates": duplicates, "conflicts": conflicts,
            "note": "Exact source-supplied associations are not inferred identity matches or causal attribution. No tracking or provider action."}
