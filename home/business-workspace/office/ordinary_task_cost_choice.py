"""Human comparison of supplied ordinary business service cost/time measurements."""
from __future__ import annotations

from collections import defaultdict
from fractions import Fraction

from business_records import _unique, _optional_text
from business_sale_review import _currency, _minor, _state, _flag
from office_evidence import _object, _array, _text, _instant


_ORDINARY_TASKS = {"document_edit", "spreadsheet_summary", "translation", "course_outline",
                   "retail_catalog_formatting", "business_report"}


def _integer(value, name, minimum=0, maximum=None, optional=False):
    if optional and value is None:
        return None
    if type(value) is not int or value < minimum or maximum is not None and value > maximum:
        raise ValueError(f"Invalid integer for {name}")
    return value


def _optional_minor(value):
    return None if value is None else _minor(value)


def _ratio(value):
    return None if value is None else {"numerator": value.numerator, "denominator": value.denominator}


def ordinary_task_total_cost_choice(request):
    """F427 — compare measured total cost and elapsed effort for one ordinary business task.

    The user supplies comparable results, support labels and all cost components.
    This is not model/executor routing, trial launch, tool selection or dispatch.
    """
    data = _object(request, ("workspace_ref", "task_ref", "measurement_ref", "task_kind", "currency", "as_of",
                             "human_hourly_cost_minor", "policy", "candidates", "trials"))
    scope_keys = ("workspace_ref", "task_ref", "measurement_ref")
    workspace, task, measurement = scope = tuple(_text(data[k], k) for k in scope_keys)
    kind = _state(data["task_kind"], _ORDINARY_TASKS)
    currency = _currency(data["currency"])
    now = _instant(data["as_of"])
    hourly = _minor(data["human_hourly_cost_minor"])
    raw_policy = _object(data["policy"], ("minimum_trials", "minimum_verified_success_rate_bps", "minimum_quality_bps",
                                         "maximum_cost_per_success_minor", "maximum_elapsed_per_success_ms", "preference"))
    minimum = _integer(raw_policy["minimum_trials"], "minimum_trials", 1)
    success_bps = _integer(raw_policy["minimum_verified_success_rate_bps"], "minimum success rate", 0, 10000)
    quality_bps = _integer(raw_policy["minimum_quality_bps"], "minimum quality", 0, 10000)
    max_cost = _optional_minor(raw_policy["maximum_cost_per_success_minor"])
    max_time = _integer(raw_policy["maximum_elapsed_per_success_ms"], "maximum elapsed effort", optional=True)
    preference = _state(raw_policy["preference"], {"cost_first", "time_first"})

    def candidate(raw):
        row = _object(raw, ("candidate_ref", "service_label", "model_label", "supported_in_supplied_record", "support_source_ref"))
        return {"candidate_ref": _text(row["candidate_ref"], "candidate_ref"), "service_label": _text(row["service_label"], "inert service label"),
                "model_label": _optional_text(row["model_label"], "inert model label"),
                "supported_in_supplied_record": _flag(row["supported_in_supplied_record"], "supported"),
                "support_source_ref": _text(row["support_source_ref"], "support_source_ref")}

    candidates = _unique(data["candidates"], "candidate_ref", candidate)
    if len(candidates) < 2:
        raise ValueError("Supply at least two comparable service candidates")
    by_ref = {row["candidate_ref"]: row for row in candidates}
    groups, excluded = defaultdict(list), 0
    times = ("machine_elapsed_ms", "queue_wait_ms", "human_review_ms", "human_rework_ms")
    costs = ("provider_charge_minor", "other_charge_minor")
    trial_fields = scope_keys + ("candidate_ref", "trial_ref", "observed_at", "outcome", "result_verified", "quality_bps", "currency", "source_ref") + times + costs
    for raw in _array(data["trials"]):
        row = _object(raw, trial_fields)
        candidate_ref = _text(row["candidate_ref"], "candidate_ref")
        observed = _instant(row["observed_at"])
        if tuple(_text(row[k], k) for k in scope_keys) != scope or candidate_ref not in by_ref or observed > now:
            excluded += 1
            continue
        ref = _text(row["trial_ref"], "trial_ref")
        outcome = _state(row["outcome"], {"completed", "partial", "failed", "unknown"})
        verified = _flag(row["result_verified"], "result_verified")
        if verified and outcome != "completed":
            raise ValueError("A supplied verified result must be a completed trial")
        groups[ref].append({"trial_ref": ref, "candidate_ref": candidate_ref, "observed_at": observed.isoformat(),
                            "outcome": outcome, "result_verified": verified, "quality_bps": _integer(row["quality_bps"], "quality", 0, 10000, True),
                            "currency": _currency(row["currency"]), "source_ref": _text(row["source_ref"], "source_ref"),
                            **{field: _integer(row[field], field, optional=True) for field in times},
                            **{field: _optional_minor(row[field]) for field in costs}})
    rows_by_candidate, conflicts, conflicted_candidates = defaultdict(list), [], set()
    for ref, rows in groups.items():
        if any(row != rows[0] for row in rows):
            conflicts.append({"trial_ref": ref, "observations": rows})
            conflicted_candidates.update(row["candidate_ref"] for row in rows)
            continue
        rows_by_candidate[rows[0]["candidate_ref"]].append(rows[0])
    results, measures = [], {}
    for candidate in candidates:
        ref = candidate["candidate_ref"]
        records = rows_by_candidate[ref]
        successes = [r for r in records if r["result_verified"] and r["quality_bps"] is not None and r["quality_bps"] >= quality_bps]
        n = len(records)
        s = len(successes)
        cost_complete = bool(records) and all(r["currency"] == currency and all(r[k] is not None for k in costs + times[2:]) for r in records)
        time_complete = bool(records) and all(all(r[k] is not None for k in times) for r in records)
        full_cost, labor, elapsed = None, None, None
        if cost_complete:
            labor = sum((Fraction(hourly * (r["human_review_ms"] + r["human_rework_ms"]), 3600000) for r in records), Fraction(0))
            full_cost = Fraction(sum(r["provider_charge_minor"] + r["other_charge_minor"] for r in records)) + labor
        if time_complete:
            elapsed = sum(sum(r[k] for k in times) for r in records)
        cost_per = full_cost / s if full_cost is not None and s else None
        time_per = Fraction(elapsed, s) if elapsed is not None and s else None
        reasons = []
        if not candidate["supported_in_supplied_record"]:
            reasons.append("support_not_established_in_supplied_record")
        if ref in conflicted_candidates:
            reasons.append("conflicting_trial_records")
        if n < minimum:
            reasons.append("insufficient_trial_count")
        if not s or s * 10000 < n * success_bps:
            reasons.append("insufficient_verified_quality_success")
        if cost_per is None or time_per is None:
            reasons.append("incomplete_full_cost_or_time_components")
        if max_cost is not None and cost_per is not None and cost_per > max_cost:
            reasons.append("cost_ceiling_exceeded")
        if max_time is not None and time_per is not None and time_per > max_time:
            reasons.append("elapsed_ceiling_exceeded")
        eligible = not reasons
        if eligible:
            measures[ref] = (cost_per, time_per)
        results.append({**candidate, "trial_count": n, "verified_quality_success_count": s,
                        "verified_quality_success_rate": _ratio(Fraction(s, n) if n else None),
                        "total_cost_including_human_review_rework_minor": _ratio(full_cost), "human_labor_cost_minor": _ratio(labor),
                        "sequential_elapsed_effort_ms": elapsed, "cost_per_verified_quality_success_minor": _ratio(cost_per),
                        "elapsed_effort_per_verified_quality_success_ms": _ratio(time_per),
                        "eligible": eligible, "eligibility_reasons": reasons,
                        "trial_source_refs": [{"trial_ref": row["trial_ref"], "source_ref": row["source_ref"]} for row in records]})
    pareto = []
    for ref, values in measures.items():
        if not any(other != ref and candidate_values[0] <= values[0] and candidate_values[1] <= values[1]
                   and candidate_values != values for other, candidate_values in measures.items()):
            pareto.append(ref)
    def ranking(ref):
        cost, elapsed = measures[ref]
        return (cost, elapsed, ref) if preference == "cost_first" else (elapsed, cost, ref)
    ranked = sorted(measures, key=ranking)
    equal_best = [ref for ref in ranked if measures[ref] == measures[ranked[0]]] if ranked else []
    return {"ok": True, "workspace_ref": workspace, "task_ref": task, "task_kind": kind, "measurement_ref": measurement,
            "as_of": now.isoformat(), "currency": currency, "human_hourly_cost_minor": hourly,
            "candidates": results, "pareto_candidate_refs": sorted(pareto), "ranked_candidate_refs": ranked,
            "equal_best_candidate_refs": equal_best, "suggested_for_human_review": equal_best[0] if len(equal_best) == 1 and len(ranked) >= 2 else None,
            "preference": preference, "conflicting_trials": conflicts, "other_scope_or_future_trials_excluded": excluded,
            "note": "A manual supplied-data economic comparison. Costs include all supplied attempts and human review/rework; elapsed components are explicitly sequential, not a concurrency model. No execution route, actual support check, trial, model call or dispatch."}
