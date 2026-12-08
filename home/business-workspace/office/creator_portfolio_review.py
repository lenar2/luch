"""Compare explicitly supplied professional portfolios for one collaboration brief.

No account/contact discovery, scraping, lead enrichment, messaging or publication.
The operator supplies portfolio terms and aggregate media observations with sources.
"""
from __future__ import annotations

from collections import defaultdict

from business_records import _optional_day, _optional_text, _unique
from business_sale_review import _currency, _minor, _refs
from office_evidence import _object, _array, _text, _instant


def _quantity(value, field):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError(f"{field} must be a nonnegative integer or null")
    return value


def _example(raw):
    row = _object(raw, ("media_ref", "views", "engagements", "source_ref"))
    return {"media_ref": _text(row["media_ref"], "media_ref"),
            "views": _quantity(row["views"], "supplied views"),
            "engagements": _quantity(row["engagements"], "supplied engagements"),
            "source_ref": _text(row["source_ref"], "example source")}


def _portfolio(row):
    observed = _instant(row["observed_at"])
    start, end = _optional_day(row["period_start"]), _optional_day(row["period_end"])
    if start is None or end is None or start > end or end > observed.date().isoformat():
        raise ValueError("Supply an ordered portfolio observation period")
    fee = None if row["fee_minor"] is None else _minor(row["fee_minor"])
    currency = None if row["currency"] is None else _currency(row["currency"])
    if fee is not None and currency is None:
        raise ValueError("A supplied portfolio fee requires a currency")
    return {"portfolio_ref": _text(row["portfolio_ref"], "portfolio_ref"),
            "revision_ref": _text(row["revision_ref"], "revision_ref"),
            "display_label": _text(row["display_label"], "supplied portfolio label"),
            "topic_refs": sorted(_refs(row["topic_refs"], "portfolio topic reference")),
            "formats": sorted(_refs(row["formats"], "supplied media format")),
            "language": _optional_text(row["language"], "content language"),
            "fee_minor": fee, "currency": currency, "period_start": start, "period_end": end,
            "media_examples": sorted(_unique(row["media_examples"], "media_ref", _example), key=lambda x: x["media_ref"]),
            "observed_at": observed.isoformat(), "source_ref": _text(row["source_ref"], "portfolio source")}


def _metric_summary(examples):
    complete = [row for row in examples if row["views"] is not None and row["engagements"] is not None]
    denominator = sum(row["views"] for row in complete)
    numerator = sum(row["engagements"] for row in complete)
    # This is engagement events per reported view, not unique audience reach.
    return {"supplied_example_count": len(examples),
            "examples_with_both_metrics": len(complete),
            "reported_views_for_complete_examples": denominator,
            "reported_engagement_events_for_complete_examples": numerator,
            "engagement_events_per_view_bps": numerator * 10000 // denominator if denominator else None,
            "metric_source_refs": sorted({row["source_ref"] for row in complete}),
            "aggregate_coverage_complete": bool(examples) and len(complete) == len(examples)}


def supplied_creator_portfolio_match(request):
    """F300 — match supplied portfolios to content formats, topics and commercial terms."""
    data = _object(request, ("workspace_ref", "campaign_ref", "as_of", "criteria", "portfolios"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    campaign = _text(data["campaign_ref"], "campaign_ref")
    now = _instant(data["as_of"])
    criteria = _object(data["criteria"], ("topic_refs", "required_formats", "language", "fee_currency",
                                          "maximum_fee_minor", "minimum_examples"))
    topics = set(_refs(criteria["topic_refs"], "campaign topic reference"))
    formats = set(_refs(criteria["required_formats"], "campaign media format"))
    language = _optional_text(criteria["language"], "campaign content language")
    fee_currency = None if criteria["fee_currency"] is None else _currency(criteria["fee_currency"])
    budget = None if criteria["maximum_fee_minor"] is None else _minor(criteria["maximum_fee_minor"])
    minimum_examples = _quantity(criteria["minimum_examples"], "minimum_examples")
    if budget is not None and fee_currency is None:
        raise ValueError("A budget requires a currency")
    candidates, excluded = defaultdict(list), 0
    for raw in _array(data["portfolios"]):
        row = _object(raw, ("workspace_ref", "portfolio_ref", "revision_ref", "display_label", "topic_refs", "formats",
                            "language", "fee_minor", "currency", "period_start", "period_end", "media_examples",
                            "observed_at", "source_ref"))
        if _text(row["workspace_ref"], "workspace_ref") != workspace or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        portfolio = _portfolio(row)
        candidates[portfolio["portfolio_ref"]].append(portfolio)
    matches, review, conflicts = [], [], []
    for ref, versions in sorted(candidates.items()):
        latest = max(_instant(row["observed_at"]) for row in versions)
        selected = [row for row in versions if _instant(row["observed_at"]) == latest]
        observations = [{k: v for k, v in row.items() if k != "source_ref"} for row in selected]
        if any(version != observations[0] for version in observations):
            conflicts.append({"portfolio_ref": ref, "source_refs": sorted({row["source_ref"] for row in selected})})
            continue
        row = observations[0]
        missing_topics = sorted(topics - set(row["topic_refs"]))
        missing_formats = sorted(formats - set(row["formats"]))
        missing, mismatch = [], []
        if missing_topics:
            missing.append("required_topics_not_established")
        if missing_formats:
            missing.append("required_formats_not_established")
        if language is not None:
            if row["language"] is None:
                missing.append("language_not_reported")
            elif row["language"].casefold() != language.casefold():
                mismatch.append("different_content_language")
        if budget is not None:
            if row["fee_minor"] is None or row["currency"] != fee_currency:
                missing.append("comparable_fee_not_reported")
            elif row["fee_minor"] > budget:
                mismatch.append("fee_above_supplied_budget")
        if minimum_examples is not None and len(row["media_examples"]) < minimum_examples:
            missing.append("not_enough_supplied_examples")
        result = {**row, "source_refs": sorted({r["source_ref"] for r in selected}),
                  "missing_topic_refs": missing_topics, "missing_format_refs": missing_formats,
                  "unresolved_terms": missing, "unmatched_terms": mismatch,
                  "media_metrics": _metric_summary(row["media_examples"])}
        (matches if not missing and not mismatch else review).append(result)
    return {"ok": True, "workspace_ref": workspace, "campaign_ref": campaign, "as_of": now.isoformat(),
            "matching_supplied_portfolios": matches, "other_supplied_portfolios": review,
            "conflicting_portfolios": conflicts, "other_scope_or_future_records_excluded": excluded,
            "note": "A manual comparison of supplied professional portfolio terms and aggregate media evidence. No creator/contact search, personal profile inference, identity matching or outreach."}
