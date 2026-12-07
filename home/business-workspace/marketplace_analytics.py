"""Additional offline marketplace analytics on explicitly supplied seller records.

No external search, account access, campaign or inventory changes, attribution
tracking, automated experiments or provider actions. Results are human reviews.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import fields
from decimal import Decimal, localcontext

from marketplace_calculations import OrderEconomics, unit_economics
from marketplace_evidence import (_object, _rows, _label, _number, _integer,
                                  _amount, _currency, _day, _instant, _dedup)


def _optional_count(value, name):
    return None if value is None else _integer(value, name)


def _boolean(value, name, optional=False):
    if value is None and optional:
        return None
    if type(value) is not bool:
        raise ValueError(f"{name} must be a boolean")
    return value


def _divide(numerator, denominator):
    if numerator is None or denominator is None or denominator == 0:
        return None
    with localcontext() as ctx:
        ctx.prec = 48
        return _amount(Decimal(numerator) / Decimal(denominator))


def _period(start, end):
    lo, hi = _day(start), _day(end)
    if lo > hi:
        raise ValueError("Invalid date interval")
    return lo, hi


def seller_summary_review(request):
    """F381 — same-period/currency supplied seller summary, no account connection."""
    data = _object(request, ("period_start", "period_end", "currency", "shops"))
    window = _period(data["period_start"], data["period_end"])
    currency = _currency(data["currency"])
    amounts = ("gross_sales", "refunds", "goods_cost", "commission", "logistics", "ads", "other_cost")
    fields_required = ("platform", "shop_ref", "period_start", "period_end", "currency", "orders",
                       "units", "coverage_complete", "source_ref", *amounts)
    rows = []
    for value in _rows(data["shops"]):
        row = _object(value, fields_required)
        if _currency(row["currency"]) != currency or _period(row["period_start"], row["period_end"]) != window:
            raise ValueError("Shop summaries must use the exact declared period and currency")
        item = {key: _label(row[key], key) for key in ("platform", "shop_ref", "source_ref")}
        item["coverage_complete"] = _boolean(row["coverage_complete"], "coverage_complete")
        item["orders"] = _optional_count(row["orders"], "orders")
        item["units"] = _optional_count(row["units"], "units")
        for key in amounts:
            item[key] = _amount(_number(row[key], key, optional=True))
        rows.append(item)
    unique, duplicates, conflicts = _dedup(rows, ("platform", "shop_ref"))
    with localcontext() as ctx:
        ctx.prec = 48
        for row in unique:
            complete = row["coverage_complete"] and all(row[x] is not None for x in amounts)
            row["contribution_after_listed_costs"] = (
                _amount(Decimal(row["gross_sales"]) - sum((Decimal(row[x]) for x in amounts[1:]), Decimal(0)))
                if complete else None)
        totals = {}
        for key in ("orders", "units", *amounts, "contribution_after_listed_costs"):
            known = [row[key] for row in unique if row[key] is not None]
            subtotal = sum((Decimal(value) for value in known), Decimal(0))
            complete = (bool(unique) and not conflicts and len(known) == len(unique)
                        and all(row["coverage_complete"] for row in unique))
            totals[key] = {"known_subtotal": _amount(subtotal), "total_if_complete": _amount(subtotal) if complete else None,
                           "missing_shops": [row["shop_ref"] for row in unique if row[key] is None]}
    return {"ok": True, "currency": currency, "period_start": data["period_start"],
            "period_end": data["period_end"], "shops": unique, "totals": totals,
            "duplicates": duplicates, "conflicts": conflicts,
            "note": "Listed-cost contribution is not certified net profit; only the supplied shops are represented."}


def visibility_snapshot_review(request):
    """F392 — compare explicitly supplied ranks/index observations, with no monitor."""
    data = _object(request, ("baseline_on", "current_on", "rows"))
    baseline, current = _period(data["baseline_on"], data["current_on"])
    if baseline == current:
        raise ValueError("Use two distinct observation dates")
    fields_required = ("platform", "shop_ref", "seller_sku", "query", "observed_on", "rank", "indexed", "source_ref")
    rows = []
    for value in _rows(data["rows"]):
        row = _object(value, fields_required)
        observed = _day(row["observed_on"])
        if observed not in {baseline, current}:
            raise ValueError("Observation outside the two declared dates")
        rank = None if row["rank"] is None else _integer(row["rank"], "rank", minimum=1)
        indexed = _boolean(row["indexed"], "indexed", True)
        if indexed is False and rank is not None:
            raise ValueError("A ranked item cannot be explicitly not indexed in the same record")
        rows.append({**{k: _label(row[k], k) for k in ("platform", "shop_ref", "seller_sku", "query", "source_ref")},
                     "observed_on": observed.isoformat(), "rank": rank, "indexed": indexed})
    group_fields = ("platform", "shop_ref", "seller_sku", "query")
    unique, duplicates, conflicts = _dedup(rows, (*group_fields, "observed_on"))
    pairs = defaultdict(dict)
    for row in unique:
        pairs[tuple(row[k] for k in group_fields)][row["observed_on"]] = row
    conflict_keys = {tuple(group["identity"][:4]) for group in conflicts}
    results = []
    for key in sorted(set(pairs) | conflict_keys):
        pair = pairs[key]
        old, new = pair.get(baseline.isoformat()), pair.get(current.isoformat())
        delta = None if not old or not new or old["rank"] is None or new["rank"] is None else old["rank"] - new["rank"]
        if key in conflict_keys:
            status = "conflicting_evidence"
            delta = None
        elif not old or not new:
            status = "missing_observation"
        elif new["indexed"] is False:
            status = "not_indexed_observed"
        elif delta is None:
            status = "rank_unknown"
        else:
            status = "compared"
        results.append({**dict(zip(group_fields, key)), "baseline": old, "current": new,
                        "rank_improvement": delta, "status": status})
    return {"ok": True, "comparisons": results, "duplicates": duplicates, "conflicts": conflicts,
            "note": "A missing result is not proof of falling rank or de-indexing. No ongoing monitoring."}


def listing_experiment_review(request):
    """F393 — descriptive analysis of supplied listing experiment observations."""
    data = _object(request, ("experiments",))
    results, seen = [], set()
    for value in _rows(data["experiments"]):
        row = _object(value, ("experiment_ref", "platform", "seller_sku", "period_start", "period_end",
                              "comparable", "randomized", "variants"))
        ref = _label(row["experiment_ref"], "experiment_ref")
        if ref in seen:
            raise ValueError("Duplicate experiment_ref")
        seen.add(ref)
        _period(row["period_start"], row["period_end"])
        comparable = _boolean(row["comparable"], "comparable")
        randomized = _boolean(row["randomized"], "randomized", True)
        variants, variant_ids = [], set()
        for v in _rows(row["variants"]):
            item = _object(v, ("variant_ref", "role", "impressions", "clicks", "click_attributed_orders", "source_ref"))
            vr = _label(item["variant_ref"], "variant_ref")
            if vr in variant_ids or item["role"] not in {"control", "candidate"}:
                raise ValueError("Duplicate variant or unsupported role")
            variant_ids.add(vr)
            imp = _optional_count(item["impressions"], "impressions")
            clicks = _optional_count(item["clicks"], "clicks")
            orders = _optional_count(item["click_attributed_orders"], "click_attributed_orders")
            if imp is not None and clicks is not None and clicks > imp:
                raise ValueError("Clicks exceed impressions under the declared measurement")
            if clicks is not None and orders is not None and orders > clicks:
                raise ValueError("Click-attributed orders exceed clicks")
            variants.append({"variant_ref": vr, "role": item["role"], "source_ref": _label(item["source_ref"], "source_ref"),
                             "impressions": imp, "clicks": clicks, "click_attributed_orders": orders,
                             "ctr": _divide(clicks, imp), "click_conversion": _divide(orders, clicks)})
        controls = [v for v in variants if v["role"] == "control"]
        if len(controls) != 1:
            raise ValueError("Supply exactly one control variant")
        control = controls[0]
        with localcontext() as ctx:
            ctx.prec = 48
            for v in variants:
                if v["role"] == "candidate" and comparable:
                    v["ctr_difference_vs_control"] = None if v["ctr"] is None or control["ctr"] is None else _amount(Decimal(v["ctr"]) - Decimal(control["ctr"]))
                    v["conversion_difference_vs_control"] = None if v["click_conversion"] is None or control["click_conversion"] is None else _amount(Decimal(v["click_conversion"]) - Decimal(control["click_conversion"]))
        results.append({"experiment_ref": ref, "platform": _label(row["platform"], "platform"),
                        "seller_sku": _label(row["seller_sku"], "seller_sku"), "period_start": row["period_start"],
                        "period_end": row["period_end"], "supplied_comparable": comparable,
                        "supplied_randomized": randomized, "variants": variants})
    return {"ok": True, "experiments": results,
            "note": "Observed descriptive differences only: no causality, significance, winning variant or experiment execution claimed."}


def promotion_margin_review(request):
    """F396 — use the existing F385 model for two supplied price/cost scenarios."""
    data = _object(request, ("baseline", "promotion", "planned_placed_orders"))
    keys = [field.name for field in fields(OrderEconomics)]
    baseline = OrderEconomics(**_object(data["baseline"], keys))
    promotion = OrderEconomics(**_object(data["promotion"], keys))
    if baseline.sku != promotion.sku or baseline.currency != promotion.currency:
        raise ValueError("Compare the same SKU and currency")
    count = _optional_count(data["planned_placed_orders"], "planned_placed_orders")
    before, during = unit_economics(baseline), unit_economics(promotion)
    before_profit, during_profit = before.get("profit"), during.get("profit")
    with localcontext() as ctx:
        ctx.prec = 48
        delta = None if before_profit is None or during_profit is None else Decimal(during_profit) - Decimal(before_profit)
        price_before = _number(baseline.sale_price, "sale_price", optional=True)
        price_after = _number(promotion.sale_price, "sale_price", optional=True)
        price_difference = None if price_before is None or price_after is None else price_before - price_after
        return {"ok": True, "baseline": before, "promotion": during,
                "modeled_unit_profit_difference": _amount(delta),
                "supplied_price_reduction": _amount(price_difference),
                "planned_placed_orders": count,
                "modeled_total_profit_difference_for_same_count": _amount(None if delta is None or count is None else delta * count),
                "note": "Model only, not realized margin or a price change; volume is an explicit scenario assumption."}


def advertising_metrics_review(request):
    """F397 — seller advertising ratios from exact supplied campaign windows."""
    data = _object(request, ("currency", "rows"))
    currency = _currency(data["currency"])
    rows = []
    fields_required = ("platform", "shop_ref", "campaign_ref", "period_start", "period_end", "currency",
                       "impressions", "clicks", "click_attributed_orders", "spend", "attributed_sales",
                       "attribution_basis", "source_ref")
    for value in _rows(data["rows"]):
        row = _object(value, fields_required, ("query",))
        if _currency(row["currency"]) != currency:
            raise ValueError("Compare one declared currency")
        _period(row["period_start"], row["period_end"])
        imp, clicks, orders = (_optional_count(row[x], x) for x in ("impressions", "clicks", "click_attributed_orders"))
        if imp is not None and clicks is not None and clicks > imp:
            raise ValueError("Clicks exceed impressions in the supplied definition")
        if clicks is not None and orders is not None and orders > clicks:
            raise ValueError("Click-attributed orders exceed clicks")
        spend = _number(row["spend"], "spend", optional=True)
        attributed = _number(row["attributed_sales"], "attributed_sales", optional=True)
        rows.append({**{x: _label(row[x], x) for x in ("platform", "shop_ref", "campaign_ref", "period_start",
                         "period_end", "attribution_basis", "source_ref")},
                     "impressions": imp, "clicks": clicks, "click_attributed_orders": orders,
                     "spend": _amount(spend), "attributed_sales": _amount(attributed),
                     "query": _label(row.get("query"), "query", True)})
    unique, duplicates, conflicts = _dedup(rows, ("platform", "shop_ref", "campaign_ref", "period_start", "period_end", "query"))
    for row in unique:
        spend = None if row["spend"] is None else Decimal(row["spend"])
        sales = None if row["attributed_sales"] is None else Decimal(row["attributed_sales"])
        row["ctr"] = _divide(row["clicks"], row["impressions"])
        row["cpc"] = _divide(spend, row["clicks"])
        row["click_conversion"] = _divide(row["click_attributed_orders"], row["clicks"])
        row["acos"] = _divide(spend, sales)
        row["roas"] = _divide(sales, spend)
    return {"ok": True, "currency": currency, "campaign_windows": unique, "duplicates": duplicates,
            "conflicts": conflicts,
            "note": "Ratios are fractions with null for missing or zero denominator. No summation across potentially overlapping windows or attribution bases; no ad action."}


def product_issue_review(request):
    """F410 — aggregate exact seller-supplied review/return reason codes."""
    data = _object(request, ("records", "correction_catalog"))
    rules = {}
    for value in _rows(data["correction_catalog"]):
        row = _object(value, ("reason_code", "area", "review_note", "source_ref"))
        code = _label(row["reason_code"], "reason_code")
        if code in rules or row["area"] not in {"listing", "product", "packaging"}:
            raise ValueError("Duplicate reason or unsupported correction area")
        rules[code] = {"area": row["area"], "review_note": _label(row["review_note"], "review_note"),
                       "source_ref": _label(row["source_ref"], "source_ref")}
    rows = []
    for value in _rows(data["records"]):
        row = _object(value, ("platform", "shop_ref", "record_ref", "seller_sku", "kind", "reason_code", "observed_on", "source_ref"))
        if row["kind"] not in {"review", "return"}:
            raise ValueError("Unsupported evidence type")
        rows.append({**{k: _label(row[k], k) for k in ("platform", "shop_ref", "record_ref", "seller_sku", "source_ref")},
                     "kind": row["kind"], "reason_code": _label(row["reason_code"], "reason_code", True),
                     "observed_on": _day(row["observed_on"]).isoformat()})
    unique, duplicates, conflicts = _dedup(rows, ("platform", "shop_ref", "kind", "record_ref"))
    groups = defaultdict(list)
    for row in unique:
        groups[(row["platform"], row["shop_ref"], row["seller_sku"], row["kind"], row["reason_code"])].append(row)
    result = []
    for (platform, shop, sku, kind, reason), group in groups.items():
        result.append({"platform": platform, "shop_ref": shop, "seller_sku": sku, "kind": kind,
                       "reason_code": reason, "records": len(group),
                       "evidence_refs": [row["source_ref"] for row in group], "supplied_review_guidance": rules.get(reason)})
    return {"ok": True, "groups": result, "duplicates": duplicates, "conflicts": conflicts,
            "note": "Counts existing labels, not inferred reasons or causal findings. Guidance comes only from the supplied correction catalog."}


def shared_stock_review(request):
    """F415 — compare one supplied inventory pool to channel declarations and open orders."""
    data = _object(request, ("as_of", "allocations_complete", "open_orders_complete", "stock", "allocations", "open_orders"))
    as_of = _instant(data["as_of"]).isoformat()
    alloc_complete = _boolean(data["allocations_complete"], "allocations_complete")
    orders_complete = _boolean(data["open_orders_complete"], "open_orders_complete")
    stock_rows, allocations, orders = [], [], []
    for value in _rows(data["stock"]):
        row = _object(value, ("pool_ref", "canonical_sku_ref", "on_hand", "reserved", "coverage_complete", "source_ref"))
        stock_rows.append({**{k: _label(row[k], k) for k in ("pool_ref", "canonical_sku_ref", "source_ref")},
                           "on_hand": _optional_count(row["on_hand"], "on_hand"),
                           "reserved": _optional_count(row["reserved"], "reserved"),
                           "coverage_complete": _boolean(row["coverage_complete"], "coverage_complete")})
    for value in _rows(data["allocations"]):
        row = _object(value, ("platform", "shop_ref", "record_ref", "pool_ref", "canonical_sku_ref", "published_available", "source_ref"))
        allocations.append({**{k: _label(row[k], k) for k in ("platform", "shop_ref", "record_ref", "pool_ref", "canonical_sku_ref", "source_ref")},
                            "published_available": _optional_count(row["published_available"], "published_available")})
    for value in _rows(data["open_orders"]):
        row = _object(value, ("platform", "shop_ref", "order_ref", "line_ref", "pool_ref", "canonical_sku_ref", "quantity", "already_reserved", "source_ref"))
        orders.append({**{k: _label(row[k], k) for k in ("platform", "shop_ref", "order_ref", "line_ref", "pool_ref", "canonical_sku_ref", "source_ref")},
                       "quantity": _integer(row["quantity"], "quantity", minimum=1),
                       "already_reserved": _boolean(row["already_reserved"], "already_reserved", True)})
    stocks, stock_dups, stock_conflicts = _dedup(stock_rows, ("pool_ref", "canonical_sku_ref"))
    alloc, alloc_dups, alloc_conflicts = _dedup(allocations, ("platform", "shop_ref", "record_ref"))
    opened, order_dups, order_conflicts = _dedup(orders, ("platform", "shop_ref", "order_ref", "line_ref"))
    def pool(row):
        return (row["pool_ref"], row["canonical_sku_ref"])
    bad = {pool(row) for group in (*stock_conflicts, *alloc_conflicts, *order_conflicts) for row in group["records"]}
    stock = {pool(row): row for row in stocks}
    per_alloc, per_order = defaultdict(list), defaultdict(list)
    for row in alloc:
        per_alloc[pool(row)].append(row)
    for row in opened:
        per_order[pool(row)].append(row)
    results = []
    for key in sorted(set(stock) | set(per_alloc) | set(per_order) | bad):
        s, aa, oo = stock.get(key), per_alloc[key], per_order[key]
        known_advertised = sum(row["published_available"] for row in aa if row["published_available"] is not None)
        known_unreserved = sum(row["quantity"] for row in oo if row["already_reserved"] is False)
        complete = (key not in bad and s is not None and s["coverage_complete"] and s["on_hand"] is not None
                    and s["reserved"] is not None and alloc_complete and orders_complete
                    and all(row["published_available"] is not None for row in aa)
                    and all(row["already_reserved"] is not None for row in oo))
        headroom = s["on_hand"] - s["reserved"] - known_unreserved if complete else None
        excess = max(0, known_advertised - max(0, headroom)) if complete else None
        status = "incomplete_evidence" if not complete else ("potential_oversell" if excess > 0 or headroom < 0 else "within_supplied_capacity")
        results.append({"pool_ref": key[0], "canonical_sku_ref": key[1], "stock_record": s,
                        "channel_allocations": aa, "open_orders": oo,
                        "known_advertised_subtotal": known_advertised,
                        "known_unreserved_order_subtotal": known_unreserved,
                        "headroom_if_complete": headroom, "possible_excess_advertised": excess, "status": status})
    return {"ok": True, "as_of": as_of, "pools": results,
            "duplicates": {"stock": stock_dups, "allocations": alloc_dups, "orders": order_dups},
            "conflicts": {"stock": stock_conflicts, "allocations": alloc_conflicts, "orders": order_conflicts},
            "note": "A potential oversell is a supplied-data inconsistency, not a confirmed live order failure. No reservation, priority or inventory update."}
