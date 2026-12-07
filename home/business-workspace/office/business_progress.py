"""One-off local reviews of supplied business goals and already linked cases.

No account lookup, contact matching, personal profiling, polling, notification,
workflow execution or persistent state is provided here.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext

from office_evidence import _object, _array, _text, _instant


def _day(value, name):
    value = _text(value, name)
    try:
        result = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{name} must be an ISO calendar date") from error
    if result.isoformat() != value:
        raise ValueError(f"{name} must use YYYY-MM-DD")
    return result


def _metric(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)) or len(str(value)) > 40:
        raise ValueError("Use a concise decimal metric value")
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("Invalid decimal metric value") from error
    if (not result.is_finite() or len(result.as_tuple().digits) > 24
            or not -12 <= result.as_tuple().exponent <= 12):
        raise ValueError("Metric value exceeds the supported decimal precision")
    return result


def _decimal(value):
    return format(value, "f")


def goal_progress_review(request):
    """F228 — compare observed goal progress with a supplied baseline, target and dated milestones."""
    data = _object(request, ("goal_ref", "title", "unit", "as_of", "baseline", "target", "milestones", "observations"))
    goal = _text(data["goal_ref"], "goal_ref")
    title = _text(data["title"], "title")
    unit = _text(data["unit"], "unit")
    today = _day(data["as_of"], "as_of")
    baseline = _object(data["baseline"], ("on", "value", "source_ref"))
    start = _day(baseline["on"], "baseline date")
    base = _metric(baseline["value"])
    base_source = _text(baseline["source_ref"], "baseline source_ref")
    target = _object(data["target"], ("on", "value"))
    deadline = _day(target["on"], "target date")
    destination = _metric(target["value"])
    if start > today or deadline <= start or base == destination:
        raise ValueError("Supply a past/current baseline, a later target date and a different target value")
    direction = Decimal(1) if destination > base else Decimal(-1)

    plan = {}
    seen = set()
    low, high = min(base, destination), max(base, destination)
    for value in _array(data["milestones"]):
        row = _object(value, ("milestone_ref", "on", "value"))
        ref = _text(row["milestone_ref"], "milestone_ref")
        day = _day(row["on"], "milestone date")
        metric = _metric(row["value"])
        if ref in seen or day in plan or not start < day < deadline or not low <= metric <= high:
            raise ValueError("Milestones must be unique intermediate dates and values within the goal range")
        seen.add(ref)
        plan[day] = (ref, metric, "milestone")
    plan[deadline] = (None, destination, "target")
    previous = base
    for day, (_, metric, _) in sorted(plan.items()):
        if direction * (metric - previous) < 0:
            raise ValueError("Milestone values must progress in the declared baseline-to-target direction")
        previous = metric

    evidence = defaultdict(list)
    evidence[start].append((base, base_source))
    future = 0
    for value in _array(data["observations"]):
        row = _object(value, ("on", "value", "source_ref"))
        day = _day(row["on"], "observation date")
        metric = _metric(row["value"])
        source = _text(row["source_ref"], "observation source_ref")
        if day < start:
            raise ValueError("Observation predates the goal's supplied baseline")
        if day > today:
            future += 1
        else:
            evidence[day].append((metric, source))

    normalized, conflicts = {}, []
    for day, rows in sorted(evidence.items()):
        alternatives = defaultdict(set)
        for value, source in rows:
            alternatives[value].add(source)
        choices = [{"value": _decimal(metric), "source_refs": sorted(sources)}
                   for metric, sources in sorted(alternatives.items())]
        normalized[day] = choices
        if len(choices) > 1:
            conflicts.append({"on": day.isoformat(), "alternatives": choices})

    def unique(day):
        rows = normalized.get(day, [])
        return Decimal(rows[0]["value"]) if len(rows) == 1 else None

    milestones, problems = [], []
    with localcontext() as context:
        context.prec = 60
        base_consistent = unique(start) == base
        for day, (ref, expected, kind) in sorted(plan.items()):
            value = unique(day)
            if day > today:
                status = "upcoming"
            elif day not in normalized:
                status = "missing_exact_date_observation"
            elif value is None:
                status = "conflicting_observations"
            elif direction * (value - expected) >= 0:
                status = "met_on_date"
            else:
                status = "below_planned_progress_on_date"
            summary = {"kind": kind, "milestone_ref": ref, "on": day.isoformat(),
                       "target_value": _decimal(expected), "observed_on_date": None if value is None else _decimal(value),
                       "evidence": normalized.get(day, []), "status": status,
                       "directional_gap": None if value is None else _decimal(max(Decimal(0), direction * (expected - value)))}
            milestones.append(summary)
            if status not in {"upcoming", "met_on_date"}:
                problems.append({"on": day.isoformat(), "milestone_ref": ref, "status": status})
        latest = max(normalized)
        actual = unique(latest)
        progress = None if actual is None or not base_consistent else {
            "observed_on": latest.isoformat(), "observed_value": _decimal(actual),
            "percent_of_change": _decimal(((actual - base) / (destination - base) * 100).quantize(Decimal("0.01"))),
            "remaining_change": _decimal(max(Decimal(0), direction * (destination - actual))),
            "target_met_at_observation": direction * (actual - destination) >= 0,
            "evidence": normalized[latest],
        }

    if not base_consistent:
        current_state = "baseline_conflict"
    elif actual is None:
        current_state = "latest_observation_conflict"
    elif latest != today:
        current_state = "current_observation_missing"
    elif progress["target_met_at_observation"]:
        current_state = "target_met_in_supplied_current_observation"
    else:
        current_state = "target_not_met_in_supplied_current_observation"

    return {"ok": True, "goal_ref": goal, "title": title, "unit": unit, "as_of": today.isoformat(),
            "baseline": {"on": start.isoformat(), "value": _decimal(base), "source_ref": base_source},
            "target": {"on": deadline.isoformat(), "value": _decimal(destination)},
            "days_until_target": (deadline - today).days,
            "current_state": current_state, "last_observation_age_days": (today - latest).days,
            "last_observed_progress": progress, "milestones": milestones,
            "milestones_needing_attention": problems, "conflicting_dates": conflicts,
            "future_observations_excluded": future,
            "note": "Results describe supplied observations only. No interpolation, forecast, monitoring, notification or task is performed."}


_CASE_KINDS = {"conversation_note", "call_receipt", "meeting", "order", "invoice",
               "payment_receipt", "delivery_receipt", "support_case", "refund_receipt"}


def business_case_timeline_review(request):
    """F302 — chronological view of explicitly provided, already linked business-case records."""
    data = _object(request, ("workspace_ref", "case_ref", "as_of", "events"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    case = _text(data["case_ref"], "case_ref")
    as_of = _instant(data["as_of"])
    grouped = defaultdict(list)
    excluded, future = 0, 0
    for value in _array(data["events"]):
        row = _object(value, ("workspace_ref", "case_ref", "kind", "record_ref", "occurred_at", "summary", "source_ref"))
        if (_text(row["workspace_ref"], "workspace_ref"), _text(row["case_ref"], "case_ref")) != (workspace, case):
            excluded += 1
            continue
        kind = _text(row["kind"], "business event kind")
        if kind not in _CASE_KINDS:
            raise ValueError("Unsupported supplied business case event type")
        ref = _text(row["record_ref"], "record_ref")
        occurred = _instant(row["occurred_at"])
        summary = _text(row["summary"], "supplied event summary")
        source = _text(row["source_ref"], "source_ref")
        if occurred > as_of:
            future += 1
        else:
            grouped[(kind, ref)].append((occurred, summary, source))

    timeline, conflicts, duplicates = [], [], []
    for (kind, ref), group in grouped.items():
        alternatives = defaultdict(set)
        for occurred, summary, source in group:
            alternatives[(occurred, summary)].add(source)
        choices = [{"occurred_at": occurred.isoformat(), "summary": summary, "source_refs": sorted(sources)}
                   for (occurred, summary), sources in sorted(alternatives.items())]
        if len(choices) != 1:
            conflicts.append({"kind": kind, "record_ref": ref, "alternatives": choices})
            continue
        timeline.append({"kind": kind, "record_ref": ref, **choices[0]})
        if len(group) > 1:
            duplicates.append({"kind": kind, "record_ref": ref, "observations": len(group)})
    timeline.sort(key=lambda item: (_instant(item["occurred_at"]), item["kind"], item["record_ref"]))
    return {"ok": True, "workspace_ref": workspace, "case_ref": case, "as_of": as_of.isoformat(),
            "events": timeline, "counts_by_kind": dict(sorted(Counter(row["kind"] for row in timeline).items())),
            "duplicate_observations": duplicates, "conflicting_records": conflicts,
            "out_of_scope_records_excluded": excluded, "future_records_excluded": future,
            "note": "Only explicitly supplied records already bearing the exact same workspace and case references are included. No identities are inferred, no provider coverage is claimed, and no contact or case is changed."}
