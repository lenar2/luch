"""Offline seller-provided marketplace catalog and demand evidence.

No scraping, internet research, provider calls, publication or listing changes.
Only explicit supplied observations, category rules and product facts are used.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, localcontext

from marketplace_evidence import (_object, _rows, _label, _number, _integer,
                                  _amount, _currency, _day, _dedup)
from marketplace_analytics import _optional_count, _boolean, _divide, _period


def niche_observation_review(request):
    """F382 — observed niche demand/competition and comparable historical periods."""
    data = _object(request, ("rows",))
    rows = []
    fields_required = ("platform", "niche_ref", "period_start", "period_end", "demand_basis",
                       "observed_demand", "active_offers", "coverage_complete", "source_ref")
    for value in _rows(data["rows"]):
        row = _object(value, fields_required)
        lo, hi = _period(row["period_start"], row["period_end"])
        demand = _optional_count(row["observed_demand"], "observed_demand")
        offers = _optional_count(row["active_offers"], "active_offers")
        rows.append({**{k: _label(row[k], k) for k in ("platform", "niche_ref", "period_start",
                        "period_end", "demand_basis", "source_ref")},
                     "observed_demand": demand, "active_offers": offers,
                     "days": (hi - lo).days + 1,
                     "coverage_complete": _boolean(row["coverage_complete"], "coverage_complete")})
    keys = ("platform", "niche_ref", "demand_basis", "period_start", "period_end")
    unique, duplicates, conflicts = _dedup(rows, keys)
    groups = defaultdict(list)
    for row in unique:
        groups[tuple(row[k] for k in keys[:3])].append(row)
    bad = {tuple(group["identity"][:3]) for group in conflicts}
    results = []
    with localcontext() as ctx:
        ctx.prec = 48
        for key in sorted(set(groups) | bad):
            periods = sorted(groups[key], key=lambda row: row["period_start"])
            for row in periods:
                row["observed_demand_per_day"] = _divide(row["observed_demand"], row["days"])
                row["observed_demand_per_active_offer"] = _divide(row["observed_demand"], row["active_offers"])
                row["relative_daily_demand_index"] = None
            nonoverlap = all(_day(a["period_end"]) < _day(b["period_start"]) for a, b in zip(periods, periods[1:]))
            complete = (len(periods) >= 2 and key not in bad and nonoverlap
                        and all(row["coverage_complete"] and row["observed_demand"] is not None for row in periods))
            if complete:
                mean = Decimal(sum(row["observed_demand"] for row in periods)) / sum(row["days"] for row in periods)
                if mean != 0:
                    for row in periods:
                        row["relative_daily_demand_index"] = _amount(Decimal(row["observed_demand"]) / row["days"] / mean)
            results.append({**dict(zip(keys[:3], key)), "periods": periods,
                            "nonoverlapping_complete_periods": complete})
    return {"ok": True, "niches": results, "duplicates": duplicates, "conflicts": conflicts,
            "note": "The provided observations do not establish total market size or a future seasonal forecast."}


def product_comparison_review(request):
    """F383 — compare supplied product metrics within explicit comparable groups."""
    data = _object(request, ("currency", "observed_on", "products"))
    currency, day = _currency(data["currency"]), _day(data["observed_on"])
    rows = []
    required = ("platform", "listing_ref", "product_ref", "comparison_group", "currency", "observed_on",
                "price", "visible_rank", "rating", "review_count", "variant_count", "source_ref")
    for value in _rows(data["products"]):
        row = _object(value, required)
        if _currency(row["currency"]) != currency or _day(row["observed_on"]) != day:
            raise ValueError("Product observations must use the declared date and currency")
        price = _number(row["price"], "price", optional=True)
        rating = _number(row["rating"], "rating", optional=True)
        if rating is not None and rating > 5:
            raise ValueError("Rating must use the declared 0–5 scale")
        rank = None if row["visible_rank"] is None else _integer(row["visible_rank"], "visible_rank", minimum=1)
        rows.append({**{k: _label(row[k], k) for k in ("platform", "listing_ref", "product_ref",
                         "comparison_group", "source_ref")},
                     "price": _amount(price), "visible_rank": rank, "rating": _amount(rating),
                     "review_count": _optional_count(row["review_count"], "review_count"),
                     "variant_count": _optional_count(row["variant_count"], "variant_count")})
    unique, duplicates, conflicts = _dedup(rows, ("platform", "listing_ref"))
    groups = defaultdict(list)
    for row in unique:
        groups[row["comparison_group"]].append(row)
    result = []
    for group, values in groups.items():
        prices = sorted((row for row in values if row["price"] is not None),
                        key=lambda row: (Decimal(row["price"]), row["platform"], row["listing_ref"]))
        result.append({"comparison_group": group, "observations": values,
                       "known_price_range": None if not prices else {"min": prices[0]["price"], "max": prices[-1]["price"]},
                       "known_price_order": [{"platform": row["platform"], "listing_ref": row["listing_ref"]}
                                             for row in prices]})
    return {"ok": True, "currency": currency, "observed_on": day.isoformat(), "groups": result,
            "duplicates": duplicates, "conflicts": conflicts,
            "note": "Comparability comes from the explicit supplied group; missing observations are not ranked or inferred."}


def keyword_cluster_review(request):
    """F384 — supplied marketplace keyword observations grouped by explicit cluster."""
    data = _object(request, ("period_start", "period_end", "queries_nonoverlapping", "rows"))
    period = _period(data["period_start"], data["period_end"])
    nonoverlap = _boolean(data["queries_nonoverlapping"], "queries_nonoverlapping")
    rows = []
    required = ("platform", "query", "cluster_ref", "period_start", "period_end", "search_volume",
                "competition_count", "coverage_complete", "source_ref")
    for value in _rows(data["rows"]):
        row = _object(value, required)
        if _period(row["period_start"], row["period_end"]) != period:
            raise ValueError("Keyword rows must use the same declared interval")
        rows.append({**{k: _label(row[k], k) for k in ("platform", "query", "cluster_ref", "source_ref")},
                     "search_volume": _optional_count(row["search_volume"], "search_volume"),
                     "competition_count": _optional_count(row["competition_count"], "competition_count"),
                     "coverage_complete": _boolean(row["coverage_complete"], "coverage_complete")})
    unique, duplicates, conflicts = _dedup(rows, ("platform", "query"))
    bad = {(row["platform"], row["cluster_ref"]) for conflict in conflicts for row in conflict["records"]}
    groups = defaultdict(list)
    for row in unique:
        groups[(row["platform"], row["cluster_ref"])].append(row)
    results = []
    for key in sorted(set(groups) | bad):
        group = groups[key]
        known = [row["search_volume"] for row in group if row["search_volume"] is not None]
        complete = (bool(group) and nonoverlap and key not in bad and len(known) == len(group)
                    and all(row["coverage_complete"] for row in group))
        results.append({"platform": key[0], "cluster_ref": key[1], "queries": group,
                        "known_volume_subtotal": sum(known), "volume_sum_if_nonoverlapping_complete": sum(known) if complete else None})
    return {"ok": True, "period_start": data["period_start"], "period_end": data["period_end"],
            "clusters": results, "duplicates": duplicates, "conflicts": conflicts,
            "note": "Cluster assignments and observations are supplied; no inferred clustering or market-volume extrapolation."}


def _attribute(kind, value):
    if kind == "text" or kind == "enum":
        return _label(value, "attribute")
    if kind == "number":
        return _amount(_number(value, "attribute", signed=True))
    if kind == "boolean":
        return _boolean(value, "attribute")
    raise ValueError("Unsupported supplied attribute rule type")


def listing_draft_review(request):
    """F387 — editable listing data and validation against explicit category facts/rules."""
    data = _object(request, ("platform", "category_ref", "rules_ref", "title_max", "description_max",
                             "rules", "facts", "listing"))
    platform = _label(data["platform"], "platform")
    category = _label(data["category_ref"], "category_ref")
    rules_ref = _label(data["rules_ref"], "rules_ref")
    title_max = None if data["title_max"] is None else _integer(data["title_max"], "title_max", minimum=1)
    description_max = None if data["description_max"] is None else _integer(data["description_max"], "description_max", minimum=1)
    rules = {}
    for value in _rows(data["rules"]):
        row = _object(value, ("attribute_key", "kind", "required"), ("allowed_values", "minimum", "maximum"))
        key = _label(row["attribute_key"], "attribute_key")
        kind = row["kind"]
        if key in rules or kind not in {"text", "number", "boolean", "enum"}:
            raise ValueError("Duplicate or unsupported attribute rule")
        allowed = None
        if kind == "enum":
            allowed = [_label(item, "allowed_value") for item in _rows(row.get("allowed_values"))]
            if not allowed:
                raise ValueError("Declare the allowed enumerated values")
        low = _number(row.get("minimum"), "minimum", optional=True, signed=True) if kind == "number" else None
        high = _number(row.get("maximum"), "maximum", optional=True, signed=True) if kind == "number" else None
        if low is not None and high is not None and low > high:
            raise ValueError("Invalid numeric attribute bounds")
        rules[key] = {"kind": kind, "required": _boolean(row["required"], "required"),
                      "allowed": allowed, "low": low, "high": high}
    evidence = defaultdict(list)
    for value in _rows(data["facts"]):
        row = _object(value, ("attribute_key", "value", "source_ref"))
        key = _label(row["attribute_key"], "attribute_key")
        if key not in rules:
            raise ValueError("Fact refers to an undeclared attribute")
        evidence[key].append({"value": _attribute(rules[key]["kind"], row["value"]),
                              "source_ref": _label(row["source_ref"], "source_ref")})
    listing = _object(data["listing"], ("seller_sku", "title", "description", "attributes"))
    sku = _label(listing["seller_sku"], "seller_sku")
    title = _label(listing["title"], "title")
    description = listing["description"]
    if not isinstance(description, str) or not isinstance(listing["attributes"], dict):
        raise ValueError("Description must be text; attributes must be an object")
    issues, clean, matched = [], {}, {}
    if title_max is None:
        issues.append({"field": "title", "reason": "length_rule_unknown"})
    elif len(title) > title_max:
        issues.append({"field": "title", "reason": "over_supplied_length"})
    if description_max is None:
        issues.append({"field": "description", "reason": "length_rule_unknown"})
    elif len(description) > description_max:
        issues.append({"field": "description", "reason": "over_supplied_length"})
    if not rules:
        issues.append({"field": "attributes", "reason": "no_supplied_category_rules"})
    for key, rule in rules.items():
        if key not in listing["attributes"]:
            if rule["required"]:
                issues.append({"field": key, "reason": "missing_required_attribute"})
            continue
        try:
            actual = _attribute(rule["kind"], listing["attributes"][key])
        except ValueError:
            issues.append({"field": key, "reason": "invalid_supplied_type"})
            continue
        if rule["kind"] == "enum" and actual not in rule["allowed"]:
            issues.append({"field": key, "reason": "value_outside_supplied_enum"})
        if rule["kind"] == "number":
            num = Decimal(actual)
            if (rule["low"] is not None and num < rule["low"]) or (rule["high"] is not None and num > rule["high"]):
                issues.append({"field": key, "reason": "value_outside_supplied_bounds"})
        clean[key] = actual
        alternatives = evidence[key]
        distinct = ({Decimal(item["value"]) for item in alternatives} if rule["kind"] == "number"
                    else {str(item["value"]) for item in alternatives})
        if len(distinct) > 1:
            issues.append({"field": key, "reason": "conflicting_supplied_facts", "evidence": alternatives})
        elif rule["kind"] == "number":
            matched[key] = [item["source_ref"] for item in alternatives if Decimal(item["value"]) == Decimal(actual)]
        else:
            matched[key] = [item["source_ref"] for item in alternatives if item["value"] == actual]
        if len(distinct) <= 1 and not matched.get(key):
            issues.append({"field": key, "reason": "source_fact_not_confirmed"})
    for key in listing["attributes"]:
        if key not in rules:
            issues.append({"field": key, "reason": "attribute_rule_not_supplied"})
    return {"ok": True, "platform": platform, "category_ref": category, "rules_ref": rules_ref,
            "draft": {"seller_sku": sku, "title": title, "description": description, "attributes": clean},
            "attribute_source_refs": matched, "issues": issues,
            "status": "supplied_rule_review_complete" if not issues else "needs_review",
            "note": "Not platform acceptance or factual validation of free-text claims. No listing is published or changed."}


def listing_rejection_review(request):
    """F390 — correlate supplied rejection receipts and exact seller SKU duplicates."""
    data = _object(request, ("listings", "rejections", "rule_notes"))
    listings, rejections = [], []
    for value in _rows(data["listings"]):
        row = _object(value, ("platform", "shop_ref", "listing_ref", "seller_sku", "source_ref"))
        listings.append({key: _label(row[key], key) for key in row})
    retained, duplicates, conflicts = _dedup(listings, ("platform", "shop_ref", "listing_ref"))
    index = {(row["platform"], row["shop_ref"], row["listing_ref"]): row for row in retained}
    by_sku = defaultdict(list)
    for row in retained:
        by_sku[(row["platform"], row["shop_ref"], row["seller_sku"])].append(row)
    rules = {}
    for value in _rows(data["rule_notes"]):
        row = _object(value, ("platform", "reason_code", "review_note", "rule_ref"))
        key = (_label(row["platform"], "platform"), _label(row["reason_code"], "reason_code"))
        if key in rules:
            raise ValueError("Duplicate supplied rejection rule")
        rules[key] = {"review_note": _label(row["review_note"], "review_note"), "rule_ref": _label(row["rule_ref"], "rule_ref")}
    for value in _rows(data["rejections"]):
        row = _object(value, ("platform", "shop_ref", "listing_ref", "receipt_ref", "reason_code", "attribute_key", "source_ref"))
        rejections.append({key: _label(row[key], key, key == "attribute_key") for key in row})
    rejects, reject_dups, reject_conflicts = _dedup(rejections, ("platform", "shop_ref", "receipt_ref"))
    results = []
    for row in rejects:
        listing = index.get((row["platform"], row["shop_ref"], row["listing_ref"]))
        rule = rules.get((row["platform"], row["reason_code"]))
        results.append({"receipt": row, "listing": listing, "supplied_guidance": rule,
                        "status": "linked_review" if listing is not None and rule is not None else "missing_listing_or_rule"})
    return {"ok": True, "rejections": results,
            "possible_duplicate_skus": [{"platform": key[0], "shop_ref": key[1], "seller_sku": key[2], "records": rows}
                                        for key, rows in by_sku.items() if len(rows) > 1],
            "duplicates": {"listings": duplicates, "receipts": reject_dups},
            "conflicts": {"listings": conflicts, "receipts": reject_conflicts},
            "note": "Exact seller identifiers and provided reason codes only. No deletion, merge or listing correction is executed."}


def listing_keyword_review(request):
    """F391 — literal relevance and editable text from approved supplied fragments."""
    data = _object(request, ("platform", "seller_sku", "title", "description", "title_max", "description_max",
                             "approved_title_fragments", "approved_description_fragments", "queries", "forbidden_claims"))
    title = _label(data["title"], "title")
    if not isinstance(data["description"], str):
        raise ValueError("Description must be text")
    description = data["description"]
    title_max = _integer(data["title_max"], "title_max", minimum=1)
    description_max = _integer(data["description_max"], "description_max", minimum=1)
    forbidden = []
    for value in _rows(data["forbidden_claims"]):
        row = _object(value, ("phrase", "source_ref"))
        forbidden.append({"phrase": _label(row["phrase"], "phrase"), "source_ref": _label(row["source_ref"], "source_ref")})

    def blocked(text):
        return [row for row in forbidden if row["phrase"].casefold() in text.casefold()]

    def draft(values, separator, limit):
        parts, used, omitted = [], [], []
        for value in _rows(values):
            row = _object(value, ("text", "source_ref"))
            text = _label(row["text"], "text")
            source = _label(row["source_ref"], "source_ref")
            candidate = separator.join([*parts, text])
            if blocked(candidate):
                omitted.append({"source_ref": source, "reason": "supplied_forbidden_phrase"})
            elif len(candidate) > limit:
                omitted.append({"source_ref": source, "reason": "over_supplied_length"})
            else:
                parts.append(text)
                used.append(source)
        return {"text": separator.join(parts), "source_refs": used, "omitted": omitted}

    queries, seen = [], set()
    for value in _rows(data["queries"]):
        row = _object(value, ("phrase", "search_volume", "supported_by_product_fact", "source_ref"))
        phrase = _label(row["phrase"], "phrase")
        if phrase.casefold() in seen:
            raise ValueError("Duplicate query in supplied evidence")
        seen.add(phrase.casefold())
        queries.append({"phrase": phrase, "search_volume": _optional_count(row["search_volume"], "search_volume"),
                        "supported_by_product_fact": _boolean(row["supported_by_product_fact"], "supported_by_product_fact"),
                        "source_ref": _label(row["source_ref"], "source_ref"),
                        "present_in_title": phrase.casefold() in title.casefold(),
                        "present_in_description": phrase.casefold() in description.casefold()})
    return {"ok": True, "platform": _label(data["platform"], "platform"),
            "seller_sku": _label(data["seller_sku"], "seller_sku"), "query_evidence": queries,
            "current_title_length": len(title), "current_description_length": len(description),
            "current_forbidden_phrase_findings": {"title": blocked(title), "description": blocked(description)},
            "title_draft": draft(data["approved_title_fragments"], " ", title_max),
            "description_draft": draft(data["approved_description_fragments"], "\n", description_max),
            "note": "Drafts contain only explicitly approved fragments. No inferred product claims, ranking promise or publication."}
