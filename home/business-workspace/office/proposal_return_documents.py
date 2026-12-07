"""Local proposal and retail return documents from explicitly supplied records."""
from __future__ import annotations

from collections import defaultdict

from business_records import _unique, _optional_day
from business_sale_review import _currency, _minor, _refs, _state, _flag
from document_docx import create_docx
from office_evidence import _object, _array, _text, _instant


def _money(minor, currency, exponent):
    sign = "-" if minor < 0 else ""
    amount = abs(minor)
    if exponent == 0:
        return f"{sign}{amount} {currency}"
    whole, fraction = divmod(amount, 10 ** exponent)
    return f"{sign}{whole}.{fraction:0{exponent}d} {currency}"


def _exponent(value):
    if type(value) is not int or value < 0 or value > 3:
        raise ValueError("Explicit currency minor-unit exponent must be 0–3")
    return value


def _locale(value):
    return _state(value, {"ru", "en"})


def business_opportunity_proposal_draft(request):
    """F203 — editable response to one supplied inbound opportunity, not submission or outreach."""
    data = _object(request, ("workspace_ref", "opportunity_ref", "brief_revision_ref", "opportunity_title", "locale",
                             "intro", "currency", "currency_minor_exponent", "requirements", "deliverables", "responses",
                             "delivery_terms", "payment_terms", "valid_through", "negotiation_history"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    ref = _text(data["opportunity_ref"], "opportunity_ref")
    revision = _text(data["brief_revision_ref"], "brief_revision_ref")
    title = _text(data["opportunity_title"], "opportunity title")
    ru = _locale(data["locale"]) == "ru"
    intro = _text(data["intro"], "supplied proposal introduction")
    currency, exponent = _currency(data["currency"]), _exponent(data["currency_minor_exponent"])

    def requirement(raw):
        row = _object(raw, ("requirement_ref", "text", "mandatory", "source_ref"))
        return {"requirement_ref": _text(row["requirement_ref"], "requirement_ref"), "text": _text(row["text"], "brief text"),
                "mandatory": _flag(row["mandatory"], "mandatory"), "source_ref": _text(row["source_ref"], "source_ref")}

    def deliverable(raw):
        row = _object(raw, ("deliverable_ref", "title", "scope", "quantity", "unit_price_minor"))
        quantity = row["quantity"]
        if type(quantity) is not int or not 1 <= quantity <= 1000000:
            raise ValueError("Deliverable quantity must be a positive integer")
        price = _minor(row["unit_price_minor"])
        return {"deliverable_ref": _text(row["deliverable_ref"], "deliverable_ref"), "title": _text(row["title"], "deliverable title"),
                "scope": _text(row["scope"], "supplied scope"), "quantity": quantity, "unit_price_minor": price, "line_total_minor": quantity * price}

    def response(raw):
        row = _object(raw, ("requirement_ref", "status", "response_text", "deliverable_refs"))
        status = _state(row["status"], {"included", "clarification", "not_offered"})
        refs = _refs(row["deliverable_refs"], "deliverable reference")
        if status == "included" and not refs:
            raise ValueError("An included requirement must link a stated deliverable")
        return {"requirement_ref": _text(row["requirement_ref"], "requirement_ref"), "status": status,
                "response_text": _text(row["response_text"], "explicit response text"), "deliverable_refs": refs}

    def history(raw):
        row = _object(raw, ("event_ref", "occurred_at", "kind", "summary", "source_ref"))
        return {"event_ref": _text(row["event_ref"], "event_ref"), "occurred_at": _instant(row["occurred_at"]).isoformat(),
                "kind": _state(row["kind"], {"brief_received", "question_received", "reply_recorded", "scope_changed", "decision_recorded"}),
                "summary": _text(row["summary"], "recorded negotiation event"), "source_ref": _text(row["source_ref"], "source_ref")}

    requirements = _unique(data["requirements"], "requirement_ref", requirement)
    deliverables = _unique(data["deliverables"], "deliverable_ref", deliverable)
    responses = _unique(data["responses"], "requirement_ref", response)
    if not requirements or not deliverables:
        raise ValueError("Supply the brief's requirements and the actually proposed deliverables")
    reqs = {r["requirement_ref"]: r for r in requirements}
    deliverable_refs = {d["deliverable_ref"] for d in deliverables}
    by_requirement = {r["requirement_ref"]: r for r in responses}
    for row in responses:
        if row["requirement_ref"] not in reqs or not set(row["deliverable_refs"]) <= deliverable_refs:
            raise ValueError("Every response must link exact supplied requirement and deliverable references")
    total = sum(d["line_total_minor"] for d in deliverables)
    if total > 10**15:
        raise ValueError("Proposal amount exceeds the local integer amount range")
    delivery = _text(data["delivery_terms"], "supplied delivery terms")
    payment = _text(data["payment_terms"], "supplied payment terms")
    valid_through = _optional_day(data["valid_through"])
    history_rows = sorted(_unique(data["negotiation_history"], "event_ref", history), key=lambda row: (row["occurred_at"], row["event_ref"]))
    unanswered, matrix = [], []
    for r in requirements:
        answer = by_requirement.get(r["requirement_ref"])
        status = answer["status"] if answer else "no_response_supplied"
        if r["mandatory"] and status != "included":
            unanswered.append(r["requirement_ref"])
        matrix.append({"requirement": r, "response": answer, "status": status})

    blocks = [{"kind": "paragraph", "text": intro},
              {"kind": "heading", "level": 1, "text": "Состав работ" if ru else "Proposed work"}]
    column_headers = ["Работа / объём", "Количество", "Стоимость"] if ru else ["Work / scope", "Quantity", "Amount"]
    # Split long tables to stay inside the existing local DOCX compiler's table-size contract.
    for start in range(0, len(deliverables), 199):
        rows = [column_headers] + [[d["title"] + "\n" + d["scope"], str(d["quantity"]), _money(d["line_total_minor"], currency, exponent)]
                                   for d in deliverables[start:start + 199]]
        blocks.append({"kind": "table", "rows": rows})
    blocks.append({"kind": "paragraph", "text": ("Общая стоимость: " if ru else "Total proposed price: ") + _money(total, currency, exponent)})
    blocks.append({"kind": "heading", "level": 1, "text": "Соответствие требованиям" if ru else "Response to the brief"})
    state_text = {"included": "Включено" if ru else "Included", "clarification": "Нужно уточнение" if ru else "Clarification required",
                  "not_offered": "Не включено" if ru else "Not offered", "no_response_supplied": "Ответ не задан" if ru else "No supplied response"}
    for start in range(0, len(matrix), 199):
        rows = [["Требование", "Ответ"] if ru else ["Requirement", "Response"]]
        for item in matrix[start:start + 199]:
            response_text = item["response"]["response_text"] if item["response"] else ""
            rows.append([item["requirement"]["text"], state_text[item["status"]] + "\n" + response_text])
        blocks.append({"kind": "table", "rows": rows})
    blocks.extend([{"kind": "heading", "level": 1, "text": "Условия" if ru else "Terms"},
                   {"kind": "paragraph", "text": delivery}, {"kind": "paragraph", "text": payment}])
    if valid_through is not None:
        blocks.append({"kind": "paragraph", "text": ("Предложение действительно до: " if ru else "Proposal valid through: ") + valid_through})
    summary = {"workspace_ref": workspace, "opportunity_ref": ref, "brief_revision_ref": revision,
               "currency": currency, "total_minor": total, "deliverables": deliverables, "requirement_responses": matrix,
               "uncleared_mandatory_requirements": unanswered, "all_mandatory_requirements_explicitly_included": not unanswered,
               "supplied_negotiation_history": history_rows,
               "note": "An editable proposal draft based on supplied scope and prices. No bid, message or submission was sent; negotiation notes remain separate from the proposal document."}
    artifact = create_docx({"title": title, "blocks": blocks})
    return summary, artifact, "docx"


def retail_return_credit_review(request):
    """F252 — separate a seller's supplied return decision from actual supplied posted credit records."""
    data = _object(request, ("workspace_ref", "case_ref", "order_ref", "as_of", "currency", "currency_minor_exponent",
                             "paid_minor", "payment_source_ref", "requested_refund_minor", "request_summary", "seller_decision",
                             "ledger_coverage_complete", "refund_observations", "locale"))
    workspace, case, order = (_text(data[k], k) for k in ("workspace_ref", "case_ref", "order_ref"))
    scope = (workspace, case, order)
    now = _instant(data["as_of"])
    currency = _currency(data["currency"])
    exponent = _exponent(data["currency_minor_exponent"])
    paid, requested = _minor(data["paid_minor"]), _minor(data["requested_refund_minor"])
    if paid <= 0 or requested <= 0 or requested > paid:
        raise ValueError("Supply a positive paid amount and a requested refund no greater than the paid amount")
    payment_ref = _text(data["payment_source_ref"], "payment_source_ref")
    request_summary = _text(data["request_summary"], "supplied return case summary")
    ledger_complete = _flag(data["ledger_coverage_complete"], "ledger_coverage_complete")
    ru = _locale(data["locale"]) == "ru"
    decision, decision_gap = None, None
    if data["seller_decision"] is None:
        decision_gap = "seller_decision_not_supplied"
    else:
        row = _object(data["seller_decision"], ("workspace_ref", "case_ref", "order_ref", "state", "accepted_minor", "currency", "observed_at", "source_ref"))
        if tuple(_text(row[k], k) for k in ("workspace_ref", "case_ref", "order_ref")) != scope or _instant(row["observed_at"]) > now:
            decision_gap = "seller_decision_scope_or_time_mismatch"
        else:
            state = _state(row["state"], {"accepted", "declined", "pending", "unknown"})
            amount = None if row["accepted_minor"] is None else _minor(row["accepted_minor"])
            ccy = _currency(row["currency"])
            if (ccy != currency or (state != "accepted" and amount is not None)
                    or (amount is not None and not 0 < amount <= paid)):
                decision_gap = "seller_decision_amount_or_currency_conflict"
            else:
                decision = {"state": state, "accepted_minor": amount, "currency": ccy, "observed_at": _instant(row["observed_at"]).isoformat(),
                            "source_ref": _text(row["source_ref"], "seller decision source")}
    groups, excluded = defaultdict(list), 0
    for raw in _array(data["refund_observations"]):
        row = _object(raw, ("workspace_ref", "case_ref", "order_ref", "refund_ref", "currency", "amount_minor", "state", "observed_at", "source_ref"))
        if tuple(_text(row[k], k) for k in ("workspace_ref", "case_ref", "order_ref")) != scope or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        ref = _text(row["refund_ref"], "refund_ref")
        item = {"state": _state(row["state"], {"posted", "pending", "failed", "unknown"}), "currency": _currency(row["currency"]),
                "amount_minor": _minor(row["amount_minor"]), "observed_at": _instant(row["observed_at"]).isoformat(),
                "source_ref": _text(row["source_ref"], "refund observation source")}
        groups[ref].append(item)
    retained, conflicts = [], []
    for ref, rows in sorted(groups.items()):
        variants = {(r["currency"], r["amount_minor"]) for r in rows}
        latest_time = max(r["observed_at"] for r in rows)
        latest_states = {r["state"] for r in rows if r["observed_at"] == latest_time}
        posted_times = [r["observed_at"] for r in rows if r["state"] == "posted"]
        regressions = bool(posted_times) and any(r["state"] != "posted" and r["observed_at"] >= min(posted_times) for r in rows)
        if len(variants) != 1 or len(latest_states) != 1 or regressions or next(iter(variants))[0] != currency:
            conflicts.append({"refund_ref": ref, "observations": rows, "reason": "amount_currency_or_state_conflict"})
            continue
        _, amount = next(iter(variants))
        retained.append({"refund_ref": ref, "state": next(iter(latest_states)), "amount_minor": amount,
                         "latest_observation_at": latest_time, "source_refs": sorted({r["source_ref"] for r in rows})})
    posted = sum(r["amount_minor"] for r in retained if r["state"] == "posted")
    unresolved = [r["refund_ref"] for r in retained if r["state"] in {"pending", "unknown"}]
    accepted = decision["accepted_minor"] if decision and decision["state"] == "accepted" else None
    basis = requested if accepted is None else accepted
    if (conflicts or (decision_gap is not None and decision_gap != "seller_decision_not_supplied")
            or posted > paid or (decision is not None and decision["state"] == "declined" and posted > 0)):
        status = "supplied_evidence_conflict"
    elif not ledger_complete or unresolved:
        status = "refund_ledger_incomplete_or_unresolved"
    elif posted == 0:
        status = "no_posted_credit_in_supplied_complete_ledger"
    elif posted < basis:
        status = "partial_posted_credit_in_supplied_ledger"
    elif posted > basis:
        status = "posted_credit_above_supplied_basis"
    elif accepted is None:
        status = "requested_amount_posted_seller_acceptance_not_established"
    else:
        status = "matching_accepted_and_posted_credit_in_supplied_ledger"
    gaps = []
    if decision_gap is not None:
        gaps.append(decision_gap)
    elif decision["state"] != "accepted" or accepted is None:
        gaps.append("accepted_refund_amount_not_established")
    if not ledger_complete:
        gaps.append("complete_credit_ledger_not_supplied")
    if unresolved:
        gaps.append("pending_or_unknown_refund_receipts")
    if conflicts:
        gaps.append("conflicting_refund_receipts")
    summary = {"workspace_ref": workspace, "case_ref": case, "order_ref": order, "as_of": now.isoformat(),
               "payment_source_ref": payment_ref, "currency": currency, "paid_minor": paid, "requested_refund_minor": requested,
               "seller_decision": decision, "accepted_refund_minor": accepted, "distinct_known_posted_credit_minor": posted,
               "comparison_basis": "accepted_amount" if accepted is not None else "requested_amount", "basis_minor": basis,
               "uncredited_against_basis_minor": max(0, basis - posted), "ledger_coverage_complete": ledger_complete,
               "retained_refund_observations": retained, "conflicting_refunds": conflicts, "unresolved_refund_refs": unresolved,
               "other_scope_or_future_records_excluded": excluded, "evidence_status": status, "evidence_gaps": gaps,
               "note": "A review of supplied refund evidence only; not a legal entitlement, provider verification, cancellation, refund, complaint filing or message."}
    wording = (["Уплачено", "Запрошено", "Принято продавцом", "Известные зачисления", "Остаток к указанной сумме"] if ru
               else ["Paid amount", "Requested refund", "Seller accepted amount", "Known posted credit", "Uncredited against basis"])
    values = [paid, requested, accepted, posted, max(0, basis - posted)]
    rows = [["Показатель", "Сумма"] if ru else ["Measure", "Amount"]]
    rows += [[label, ("Не установлено" if ru else "Not established") if value is None else _money(value, currency, exponent)] for label, value in zip(wording, values)]
    blocks = [{"kind": "paragraph", "text": request_summary}, {"kind": "table", "rows": rows},
              {"kind": "paragraph", "text": status}, {"kind": "paragraph", "text": "\n".join(gaps) or ("Пробелы не указаны" if ru else "No stated evidence gaps")},
              {"kind": "paragraph", "text": summary["note"]}]
    artifact = create_docx({"title": "Сверка возврата" if ru else "Return credit evidence", "blocks": blocks})
    return summary, artifact, "docx"
