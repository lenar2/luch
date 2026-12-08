"""Local business-inquiry and organization facts, never contact discovery.

All records are explicitly supplied by the operator. Qualification only
examines business requirements, stated budget and dates; no individual
profile, scraped contacts, outreach, automated lead action or provider write.
"""
from __future__ import annotations

from collections import defaultdict
from fractions import Fraction
import json

from business_records import _revision, _optional_day, _optional_text, _unique
from business_sale_review import _currency, _minor, _refs, _state
from document_media import _artifact
from office_evidence import _object, _array, _text, _instant


_INQUIRY_SCHEMA = "luch.local-inbound-business-inquiry.v1"


def _nullable_money(value):
    return None if value is None else _minor(value)


def _budget(low, high, currency):
    low, high = _nullable_money(low), _nullable_money(high)
    ccy = None if currency is None else _currency(currency)
    if (low is not None or high is not None) and ccy is None:
        raise ValueError("An explicitly supplied amount requires its currency")
    if low is not None and high is not None and low > high:
        raise ValueError("Reversed supplied budget range")
    return low, high, ccy


def _inquiry(raw):
    row = _object(raw, ("schema", "workspace_ref", "inquiry_ref", "revision", "company_ref", "received_at",
                        "scope_summary", "requested_service_refs", "budget_min_minor", "budget_max_minor", "currency",
                        "required_by", "source_ref"))
    if row["schema"] != _INQUIRY_SCHEMA:
        raise ValueError("Expected an explicitly supplied inbound business inquiry")
    low, high, currency = _budget(row["budget_min_minor"], row["budget_max_minor"], row["currency"])
    return {"schema": _INQUIRY_SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"),
            "inquiry_ref": _text(row["inquiry_ref"], "inquiry_ref"), "revision": _revision(row["revision"]),
            "company_ref": _optional_text(row["company_ref"], "already known company_ref"),
            "received_at": _instant(row["received_at"]).isoformat(), "scope_summary": _text(row["scope_summary"], "supplied inquiry scope"),
            "requested_service_refs": _refs(row["requested_service_refs"], "requested service reference"),
            "budget_min_minor": low, "budget_max_minor": high, "currency": currency,
            "required_by": _optional_day(row["required_by"]), "source_ref": _text(row["source_ref"], "supplied inquiry source")}


def inbound_business_inquiry_record(request):
    """F233 — retain the exact supplied inbound business request and open qualification fields."""
    data = _object(request, ("previous", "expected_revision", "workspace_ref", "inquiry_ref", "company_ref", "received_at",
                             "scope_summary", "requested_service_refs", "budget_min_minor", "budget_max_minor", "currency",
                             "required_by", "source_ref"))
    expected = _revision(data["expected_revision"])
    workspace, inquiry = _text(data["workspace_ref"], "workspace_ref"), _text(data["inquiry_ref"], "inquiry_ref")
    prior = None if data["previous"] is None else _inquiry(data["previous"])
    if (prior is None and expected != 0) or (prior is not None and (prior["workspace_ref"], prior["inquiry_ref"], prior["revision"]) != (workspace, inquiry, expected)):
        raise ValueError("Inquiry revision or exact reference does not match")
    fields = ("company_ref", "received_at", "scope_summary", "requested_service_refs", "budget_min_minor", "budget_max_minor",
              "currency", "required_by", "source_ref")
    record = _inquiry({"schema": _INQUIRY_SCHEMA, "workspace_ref": workspace, "inquiry_ref": inquiry, "revision": expected + 1,
                       **{k: data[k] for k in fields}})
    if prior and record["received_at"] != prior["received_at"]:
        raise ValueError("The original inquiry receipt time is immutable")
    missing = []
    if record["company_ref"] is None:
        missing.append("existing_company_reference_not_supplied")
    if not record["requested_service_refs"]:
        missing.append("requested_services_not_identified")
    if record["budget_min_minor"] is None and record["budget_max_minor"] is None:
        missing.append("budget_not_supplied")
    if record["required_by"] is None:
        missing.append("requested_date_not_supplied")
    result = {"inquiry": record, "open_qualification_fields": missing,
              "note": "An editable record of an explicitly supplied inbound business inquiry. No customer/contact discovery, personal data enrichment or outreach."}
    return _artifact(result, (json.dumps(record, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8"), "json")


def inbound_business_inquiry_fit_score(request):
    """F327 — transparent comparison of supplied inbound business terms, not person scoring."""
    data = _object(request, ("workspace_ref", "as_of", "inquiries", "supported_service_refs", "minimum_fee_minor", "currency",
                             "earliest_feasible_date", "weights"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    now = _instant(data["as_of"])
    supported = set(_refs(data["supported_service_refs"], "supported service reference"))
    fee, currency = _minor(data["minimum_fee_minor"]), _currency(data["currency"])
    earliest = _optional_day(data["earliest_feasible_date"])
    weights = _object(data["weights"], ("services", "budget", "delivery_date", "terms_completeness"))
    if any(type(w) is not int or w < 0 for w in weights.values()) or not sum(weights.values()):
        raise ValueError("Specify nonnegative integer business-criterion weights")
    inquiries = _unique(data["inquiries"], "inquiry_ref", _inquiry)
    results, excluded = [], 0
    for row in inquiries:
        if row["workspace_ref"] != workspace or _instant(row["received_at"]) > now:
            excluded += 1
            continue
        asked = set(row["requested_service_refs"])
        service_score = Fraction(len(asked & supported), len(asked)) if asked else None
        if row["currency"] != currency:
            budget_score = None
            budget_reason = "different_or_unknown_currency"
        elif row["budget_max_minor"] is not None and row["budget_max_minor"] < fee:
            budget_score, budget_reason = Fraction(0), "supplied_budget_below_fee"
        elif row["budget_min_minor"] is not None and row["budget_min_minor"] >= fee:
            budget_score, budget_reason = Fraction(1), "supplied_range_meets_fee"
        elif row["budget_max_minor"] is not None and row["budget_max_minor"] >= fee:
            budget_score, budget_reason = Fraction(1, 2), "possible_within_supplied_range"
        else:
            budget_score, budget_reason = None, "budget_unresolved"
        timing = None if earliest is None or row["required_by"] is None else Fraction(int(row["required_by"] >= earliest))
        known_terms = (bool(asked), row["company_ref"] is not None,
                       row["budget_min_minor"] is not None or row["budget_max_minor"] is not None, row["required_by"] is not None)
        terms = Fraction(sum(known_terms), len(known_terms))
        scores = {"services": service_score, "budget": budget_score, "delivery_date": timing, "terms_completeness": terms}
        total_weight = sum(weights.values())
        known_weight = sum(weights[k] for k in weights if scores[k] is not None)
        points = sum((weights[k] * scores[k] for k in weights if scores[k] is not None), Fraction(0))
        known_score = None if not known_weight else int(points * 10000 / known_weight)
        complete = known_weight == total_weight
        results.append({"inquiry_ref": row["inquiry_ref"], "revision": row["revision"], "source_ref": row["source_ref"],
                        "business_term_fit_bps_if_complete": known_score if complete else None,
                        "known_component_fit_bps": known_score, "criterion_coverage_bps": known_weight * 10000 // total_weight,
                        "criteria": {k: None if value is None else {"numerator": value.numerator, "denominator": value.denominator} for k, value in scores.items()},
                        "unmatched_service_refs": sorted(asked - supported), "budget_reason": budget_reason,
                        "complete": complete})
    results.sort(key=lambda row: (not row["complete"], -(row["business_term_fit_bps_if_complete"] or 0), row["inquiry_ref"]))
    return {"ok": True, "workspace_ref": workspace, "as_of": now.isoformat(), "business_inquiry_fit": results,
            "other_scope_or_future_records_excluded": excluded,
            "note": "A deterministic fit comparison of supplied inbound business terms, not a customer's worth, personal trait, behavior prediction, outreach or automatic CRM action."}


def supplied_company_criteria_match(request):
    """F328 — find matching organizations inside an explicit supplied company inventory."""
    data = _object(request, ("workspace_ref", "as_of", "criteria", "companies"))
    workspace, now = _text(data["workspace_ref"], "workspace_ref"), _instant(data["as_of"])
    criteria = _object(data["criteria"], ("industry_refs", "market_refs", "size_bands", "required_business_need_refs"))
    groups = {k: set(_refs(criteria[k], k)) for k in criteria}
    rows_by_ref, excluded = defaultdict(list), 0
    allowed_sizes = {"micro", "small", "medium", "large", "unknown"}
    if not groups["size_bands"] <= allowed_sizes:
        raise ValueError("Unknown supplied company size band")
    for raw in _array(data["companies"]):
        row = _object(raw, ("workspace_ref", "company_ref", "revision_ref", "name", "industry_ref", "market_ref", "size_band",
                            "business_need_refs", "observed_at", "source_ref"))
        if _text(row["workspace_ref"], "workspace_ref") != workspace or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        ref = _text(row["company_ref"], "company_ref")
        rows_by_ref[ref].append({"company_ref": ref, "revision_ref": _text(row["revision_ref"], "revision_ref"),
                                 "name": _text(row["name"], "company name"), "industry_ref": _optional_text(row["industry_ref"], "industry_ref"),
                                 "market_ref": _optional_text(row["market_ref"], "market_ref"), "size_band": _state(row["size_band"], allowed_sizes),
                                 "business_need_refs": sorted(_refs(row["business_need_refs"], "supplied business need reference")),
                                 "observed_at": _instant(row["observed_at"]).isoformat(), "source_ref": _text(row["source_ref"], "source_ref")})
    matched, review, conflicts = [], [], []
    for ref, rows in sorted(rows_by_ref.items()):
        latest_time = max(_instant(row["observed_at"]) for row in rows)
        latest = [row for row in rows if _instant(row["observed_at"]) == latest_time]
        signatures = [{k: v for k, v in row.items() if k != "source_ref"} for row in latest]
        if any(row != signatures[0] for row in signatures):
            conflicts.append({"company_ref": ref, "source_refs": sorted({row["source_ref"] for row in latest})})
            continue
        company = {**signatures[0], "source_refs": sorted({row["source_ref"] for row in latest})}
        missing, mismatch = [], []
        for field, criteria_field in (("industry_ref", "industry_refs"), ("market_ref", "market_refs"), ("size_band", "size_bands")):
            permitted = groups[criteria_field]
            if not permitted:
                continue
            if company[field] is None or company[field] == "unknown":
                missing.append(field)
            elif company[field] not in permitted:
                mismatch.append(field)
        required = groups["required_business_need_refs"]
        if required and not required <= set(company["business_need_refs"]):
            missing.append("required_business_needs_not_established")
        result = {**company, "unknown_criteria": missing, "unmatched_criteria": mismatch}
        (matched if not missing and not mismatch else review).append(result)
    return {"ok": True, "workspace_ref": workspace, "as_of": now.isoformat(), "matching_supplied_companies": matched,
            "other_supplied_companies": review, "conflicting_companies": conflicts, "other_scope_or_future_records_excluded": excluded,
            "note": "Business organization matching within an explicitly supplied inventory only; no internet lookup, individual/contact search, enrichment or targeting."}


_FACT_FIELDS = {"industry", "business_market", "company_size_band", "public_company_website", "offered_service", "registered_business_name"}
_FACT_SCHEMA = "luch.local-company-facts.v1"


def _fact(raw):
    row = _object(raw, ("fact_ref", "field", "value", "observed_at", "source_ref"))
    return {"fact_ref": _text(row["fact_ref"], "fact_ref"), "field": _state(row["field"], _FACT_FIELDS),
            "value": _text(row["value"], "supplied organization fact"), "observed_at": _instant(row["observed_at"]).isoformat(),
            "source_ref": _text(row["source_ref"], "fact source_ref")}


def _facts_book(raw):
    row = _object(raw, ("schema", "workspace_ref", "company_ref", "revision", "facts"))
    if row["schema"] != _FACT_SCHEMA:
        raise ValueError("Expected a local organization-only fact notebook")
    return {"schema": _FACT_SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"),
            "company_ref": _text(row["company_ref"], "company_ref"), "revision": _revision(row["revision"]),
            "facts": _unique(row["facts"], "fact_ref", _fact)}


def supplied_company_fact_evidence_merge(request):
    """F329 — preserve supplied organization facts, sources, dates and contradictions."""
    data = _object(request, ("notebook", "expected_revision", "as_of", "append_facts"))
    notebook = _facts_book(data["notebook"])
    if notebook["revision"] != _revision(data["expected_revision"]):
        raise ValueError("Expected revision mismatches company facts")
    now = _instant(data["as_of"])
    additional = _unique(data["append_facts"], "fact_ref", _fact)
    if any(_instant(row["observed_at"]) > now for row in additional):
        raise ValueError("Supplied evidence cannot postdate as_of")
    existing = {row["fact_ref"] for row in notebook["facts"]}
    if any(row["fact_ref"] in existing for row in additional):
        raise ValueError("Existing fact references remain immutable")
    notebook["facts"].extend(additional)
    notebook["revision"] += 1
    clean = _facts_book(notebook)
    grouped = defaultdict(list)
    for fact in clean["facts"]:
        if _instant(fact["observed_at"]) <= now:
            grouped[fact["field"]].append(fact)
    fields = []
    for field, facts in sorted(grouped.items()):
        groups = defaultdict(list)
        for fact in facts:
            groups[fact["value"]].append(fact)
        fields.append({"field": field, "supplied_value_if_unambiguous": next(iter(groups)) if len(groups) == 1 else None,
                       "conflicting_values": len(groups) > 1, "observations": facts})
    report = {"notebook": clean, "as_of": now.isoformat(), "reconciled_organization_fields": fields,
              "note": "Only supplied non-person organization facts, including sources and contradictions. No contact data search, external enrichment, identity matching or provider mutation."}
    return _artifact(report, (json.dumps(clean, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8"), "json")
