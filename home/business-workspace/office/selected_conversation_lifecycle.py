"""Local review of one explicitly selected existing conversation or owned account.

No discovery of recipients/followers, automatic messages, network access,
polling, schedule registration, provider permission assertion or contact linking.
All timestamps and observations are operator-supplied evidence. Queue entries
are internal human review records, not an outbound communication workflow.
"""
from __future__ import annotations

from datetime import timedelta
from hashlib import sha256

from business_records import _revision, _unique
from business_sale_review import _flag, _state
from document_media import _safe_text
from office_evidence import _object, _array, _text, _instant
from ordinary_skill_jobs import _json_artifact, value_digest


_SCOPE = ("workspace_ref", "case_ref", "channel_ref", "thread_ref")
_KINDS = {"inbound_question", "customer_reply", "human_response_recorded", "customer_requested_check_in",
          "check_in_review_completed", "customer_declined", "purchase_confirmed", "consent_withdrawn", "case_resolved"}
_TERMINAL = {"customer_declined", "purchase_confirmed", "consent_withdrawn", "case_resolved"}
_INBOUND = {"inbound_question", "customer_reply"}


def _scope(row):
    return {key: _text(row[key], key) for key in _SCOPE}


def _time(value):
    return _instant(value).isoformat()


def _event(raw):
    row = _object(raw, _SCOPE + ("event_ref", "kind", "occurred_at", "source_ref"))
    return {**_scope(row), "event_ref": _text(row["event_ref"], "event_ref"), "kind": _state(row["kind"], _KINDS),
            "occurred_at": _time(row["occurred_at"]), "source_ref": _text(row["source_ref"], "supplied event source")}


def _history(data, scope, now):
    rows = _unique(data["events"], "event_ref", _event)
    if any(_scope(row) != scope or _instant(row["occurred_at"]) > now for row in rows):
        raise ValueError("Every supplied event must belong to this exact selected case and precede as_of")
    return sorted(rows, key=lambda row: (_instant(row["occurred_at"]), row["event_ref"]))


def _minutes(value):
    if type(value) is not int or value < 0:
        raise ValueError("Specify nonnegative integer review minutes")
    return value


def _last(rows, kinds):
    matches = [row for row in rows if row["kind"] in kinds]
    return max((_instant(row["occurred_at"]) for row in matches), default=None)


def selected_inbound_case_branch_review(request):
    """F270 — evaluate fixed service branches for one supplied inbound case."""
    data = _object(request, _SCOPE + ("as_of", "history_complete", "events", "review_policy"))
    scope, now = _scope(data), _instant(data["as_of"])
    complete = _flag(data["history_complete"], "history_complete")
    rows = _history(data, scope, now)
    policy = _object(data["review_policy"], ("response_review_delay_minutes", "requested_check_in_review_delay_minutes"))
    response_delay = _minutes(policy["response_review_delay_minutes"])
    checkin_delay = _minutes(policy["requested_check_in_review_delay_minutes"])
    terminal = [row for row in rows if row["kind"] in _TERMINAL]
    last_inbound = _last(rows, _INBOUND)
    last_response = _last(rows, {"human_response_recorded"})
    check_in = _last(rows, {"customer_requested_check_in"})
    check_complete = _last(rows, {"check_in_review_completed"})
    due = None
    if terminal:
        branch, priority = "stop_case_followthrough", None
    elif not complete or not rows:
        branch, priority = "history_evidence_incomplete", 1
    elif last_inbound is not None and (last_response is None or last_inbound >= last_response):
        # Ties are intentionally reviewed, not interpreted as a known response.
        branch, priority = "review_unanswered_inbound_question", 2
        due = last_inbound + timedelta(minutes=response_delay)
    elif check_in is not None and (check_complete is None or check_in > check_complete) and (last_inbound is None or last_inbound <= check_in):
        branch, priority = "review_customer_requested_check_in", 3
        due = check_in + timedelta(minutes=checkin_delay)
    elif last_inbound is not None and last_response is not None and last_response > last_inbound:
        branch, priority = "await_customer_initiated_update", None
    else:
        branch, priority = "review_case_state", 1
    queue = None
    if priority is not None:
        queue = {"review_ref": "case-review:" + scope["case_ref"], "branch": branch, "priority": priority,
                 "review_at": due.isoformat() if due else None, "due_for_human_review": due is None or due <= now,
                 "state": "local_human_review_only"}
    return {**scope, "as_of": now.isoformat(), "branch": branch, "supplied_history_complete": complete,
            "terminal_event_refs": [row["event_ref"] for row in terminal], "local_review_entry": queue,
            "source_event_refs": [row["event_ref"] for row in rows], "event_digest": value_digest(rows),
            "note": "Fixed case-state branches. No personal segmentation, outreach, notification or schedule is created. A later supplied event can change the next local review."}


def selected_requested_check_in_sequence_review(request):
    """F337 — track explicitly requested check-ins as internal review records only."""
    data = _object(request, _SCOPE + ("as_of", "history_complete", "events", "request_event_ref", "requested_review_steps", "completed_reviews"))
    scope, now = _scope(data), _instant(data["as_of"])
    history = _history(data, scope, now)
    complete = _flag(data["history_complete"], "history_complete")
    request_ref = _text(data["request_event_ref"], "request_event_ref")
    anchor = next((row for row in history if row["event_ref"] == request_ref and row["kind"] == "customer_requested_check_in"), None)
    if anchor is None:
        raise ValueError("A supplied exact customer request for a check-in is required")
    requested_at = _instant(anchor["occurred_at"])

    def step(raw):
        row = _object(raw, ("step_ref", "requested_review_at", "purpose", "request_source_ref"))
        when = _instant(row["requested_review_at"])
        if when < requested_at:
            raise ValueError("A requested review cannot precede its source request")
        return {"step_ref": _text(row["step_ref"], "step_ref"), "requested_review_at": when.isoformat(),
                "purpose": _state(row["purpose"], {"check_service_status", "review_requested_answer", "review_delivery_evidence"}),
                "request_source_ref": _text(row["request_source_ref"], "customer request evidence")}

    steps = sorted(_unique(data["requested_review_steps"], "step_ref", step), key=lambda row: (_instant(row["requested_review_at"]), row["step_ref"]))
    step_by_ref = {row["step_ref"]: row for row in steps}
    if not steps:
        raise ValueError("Supply the existing explicitly requested review times")

    def done(raw):
        row = _object(raw, ("step_ref", "completed_at", "source_ref"))
        ref = _text(row["step_ref"], "step_ref")
        finished = _instant(row["completed_at"])
        if ref not in step_by_ref or not requested_at <= finished <= now:
            raise ValueError("Completed review evidence must match a supplied step and time")
        return {"step_ref": ref, "completed_at": finished.isoformat(), "source_ref": _text(row["source_ref"], "review completion source")}

    completed = _unique(data["completed_reviews"], "step_ref", done)
    completed_refs = {row["step_ref"] for row in completed}
    stopped = [row for row in history if row["kind"] in _TERMINAL or
               (row["kind"] in _INBOUND and _instant(row["occurred_at"]) >= requested_at)]
    pending = [row for row in steps if row["step_ref"] not in completed_refs]
    next_review = None
    if stopped:
        state = "stopped_by_reply_or_terminal_event"
    elif not complete:
        state = "incomplete_history_requires_review"
    elif not pending:
        state = "all_requested_reviews_recorded"
    else:
        first = pending[0]
        due = _instant(first["requested_review_at"]) <= now
        state = "due_for_internal_review" if due else "waiting_for_requested_review_time"
        next_review = {**first, "case_ref": scope["case_ref"], "state": state}
    result = {**scope, "as_of": now.isoformat(), "request_event_ref": request_ref, "request_source_ref": anchor["source_ref"],
              "state": state, "requested_review_steps": steps, "completed_reviews": completed,
              "stop_events": stopped, "next_local_review": next_review, "outbound_actions": 0,
              "note": "The operator records actual completion separately; no customer message, lead cadence, timer or automatic follow-up is invoked."}
    return _json_artifact(result, result)


def selected_deferred_reply_readiness(request):
    """F319 — compute due time, draft freshness and the existing standard-window evidence.

    This is a review of supplied data, not a send permission or a scheduled action.
    The human-operated provider route must obtain fresh exact-thread evidence.
    """
    data = _object(request, _SCOPE + ("as_of", "draft", "thread_observation"))
    scope, now = _scope(data), _instant(data["as_of"])
    draft = _object(data["draft"], _SCOPE + ("draft_ref", "revision", "message", "created_at", "not_before",
                                           "expected_latest_message_ref", "anchor_inbound_ref", "source_ref"))
    observed = _object(data["thread_observation"], _SCOPE + ("provider", "observed_at", "coverage_complete", "state",
        "latest_message_ref", "latest_inbound_ref", "latest_inbound_at", "source_ref"))
    if _scope(draft) != scope or _scope(observed) != scope or observed["provider"] != "instagram":
        raise ValueError("Select one exact owned Instagram thread")
    created, not_before, seen = _instant(draft["created_at"]), _instant(draft["not_before"]), _instant(observed["observed_at"])
    if not created <= not_before or created > now or seen > now:
        raise ValueError("Inconsistent supplied draft or observation timestamps")
    revision = _revision(draft["revision"])
    if revision < 1:
        raise ValueError("An editable reply draft needs a positive revision")
    anchor = _text(draft["anchor_inbound_ref"], "anchor_inbound_ref")
    expected_latest = _text(draft["expected_latest_message_ref"], "expected_latest_message_ref")
    latest = _text(observed["latest_message_ref"], "latest_message_ref") if observed["latest_message_ref"] is not None else None
    latest_inbound = _text(observed["latest_inbound_ref"], "latest_inbound_ref") if observed["latest_inbound_ref"] is not None else None
    inbound_at = _instant(observed["latest_inbound_at"]) if observed["latest_inbound_at"] is not None else None
    if (latest_inbound is None) != (inbound_at is None) or (inbound_at is not None and inbound_at > seen):
        raise ValueError("Inconsistent supplied inbound anchor evidence")
    text = _safe_text(draft["message"])
    complete = _flag(observed["coverage_complete"], "coverage_complete")
    conversation_state = _state(observed["state"], {"open", "closed", "opted_out", "unknown"})
    expiry = None if inbound_at is None else inbound_at + timedelta(hours=24)
    if conversation_state != "open":
        status = "thread_not_confirmed_open"
    elif not complete or inbound_at is None or latest is None:
        status = "incomplete_thread_evidence"
    elif seen < created or latest != expected_latest or anchor != latest_inbound:
        status = "draft_needs_revision_after_thread_change"
    elif expiry is not None and (now >= expiry or not_before >= expiry):
        status = "outside_standard_window"
    elif now < not_before:
        status = "not_yet_due"
    elif seen < not_before:
        status = "new_observation_needed_at_review_time"
    else:
        status = "reviewable_from_supplied_observation_only"
    return {**scope, "draft_ref": _text(draft["draft_ref"], "draft_ref"), "revision": revision,
            "message_sha256": sha256(text.encode("utf-8")).hexdigest(), "not_before": not_before.isoformat(),
            "supplied_thread_observed_at": seen.isoformat(), "standard_window_closes_at": expiry.isoformat() if expiry else None,
            "as_of": now.isoformat(), "state": status, "thread_source_ref": _text(observed["source_ref"], "thread evidence source"),
            "draft_source_ref": _text(draft["source_ref"], "draft source"), "send_authorized": False,
            "note": "Re-read the exact live thread and its authority in the existing human-operated reply route before any send. No timer, scheduler, provider write or permission is created."}


def instagram_follow_beta_availability_draft(request):
    """F265 — preserve account-specific beta evidence and an opening-message draft.

    No public Follow-to-DM endpoint or follower discovery is assumed. The actual
    beta partner account must separately establish enrollment and authority.
    """
    data = _object(request, ("workspace_ref", "account_ref", "connection_ref", "as_of", "availability_observations", "welcome_draft"))
    keys = ("workspace_ref", "account_ref", "connection_ref")
    scope = {key: _text(data[key], key) for key in keys}
    now = _instant(data["as_of"])
    observations = []
    for raw in _array(data["availability_observations"]):
        row = _object(raw, keys + ("feature", "state", "observed_at", "valid_until", "source_ref"))
        if {key: _text(row[key], key) for key in keys} != scope or row["feature"] != "instagram_follow_to_dm_beta":
            raise ValueError("Availability observation belongs to another account, connection or feature")
        when = _instant(row["observed_at"])
        until = None if row["valid_until"] is None else _instant(row["valid_until"])
        if when > now or (until is not None and until < when):
            raise ValueError("Inconsistent beta observation timestamps")
        observations.append({"state": _state(row["state"], {"eligible_in_provider_record", "ineligible_in_provider_record", "unknown"}),
                             "observed_at": when.isoformat(), "valid_until": until.isoformat() if until else None,
                             "source_ref": _text(row["source_ref"], "provider availability evidence")})
    latest = []
    if observations:
        when = max(_instant(row["observed_at"]) for row in observations)
        latest = [row for row in observations if _instant(row["observed_at"]) == when]
    signatures = {(row["state"], row["valid_until"]) for row in latest}
    if not latest:
        state = "no_account_beta_evidence"
    elif len(signatures) != 1:
        state = "conflicting_provider_observations"
    elif latest[0]["valid_until"] is None or _instant(latest[0]["valid_until"]) <= now:
        state = "current_eligibility_not_established"
    elif latest[0]["state"] == "eligible_in_provider_record":
        state = "eligibility_reported_in_supplied_record_only"
    else:
        state = latest[0]["state"]
    draft = _object(data["welcome_draft"], ("revision_ref", "text", "source_ref"))
    editable = {"revision_ref": _text(draft["revision_ref"], "revision_ref"), "text": _safe_text(draft["text"]),
                "source_ref": _text(draft["source_ref"], "draft source")}
    result = {**scope, "as_of": now.isoformat(), "state": state, "latest_supplied_provider_observations": latest,
              "welcome_draft": editable, "draft_sha256": value_digest(editable), "send_supported_by_this_operation": False,
              "note": "Follow-to-DM is account-specific beta. This is a draft and explicit observation record; no follower event retrieval, activation, outreach, permission or send API is implemented."}
    return _json_artifact(result, result)
