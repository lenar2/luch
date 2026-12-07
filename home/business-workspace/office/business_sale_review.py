"""Read-only evidence reconciliation for one explicitly identified digital sale."""
from __future__ import annotations

from collections import defaultdict
import re

from office_evidence import _object, _array, _text, _instant


def _currency(value):
    value = _text(value, "currency")
    if not re.fullmatch(r"[A-Z]{3}", value):
        raise ValueError("Use a three-letter currency code")
    return value


def _minor(value):
    if type(value) is not int or not 0 <= value <= 10**15:
        raise ValueError("Financial amounts must be nonnegative integer minor units")
    return value


def _refs(value, name):
    refs = [_text(ref, name) for ref in _array(value)]
    if len(set(refs)) != len(refs):
        raise ValueError(f"Duplicate {name}")
    return refs


def _flag(value, name):
    if type(value) is not bool:
        raise ValueError(f"{name} must be a boolean")
    return value


def _state(value, options):
    if not isinstance(value, str) or value not in options:
        raise ValueError("Unsupported supplied business state")
    return value


def digital_sale_completion_review(request):
    """F420 — join already supplied order, payment, entitlement and CRM evidence.

    Payment totals come from an explicit supplied reconciled ledger summary.
    No sale creation, payment, access grant, CRM update or contact is performed.
    """
    data = _object(request, ("workspace_ref", "sale_ref", "as_of", "question", "offer", "order",
                             "payment_evidence", "access_observations", "crm"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    sale = _text(data["sale_ref"], "sale_ref")
    now = _instant(data["as_of"])
    basic = ("workspace_ref", "sale_ref", "observed_at", "source_ref")

    def scoped(value, fields):
        if value is None:
            return None, "no_supplied_evidence"
        row = _object(value, basic + tuple(fields))
        key = (_text(row["workspace_ref"], "workspace_ref"), _text(row["sale_ref"], "sale_ref"))
        if key != (workspace, sale):
            return None, "different_supplied_sale_or_workspace"
        observed = _instant(row["observed_at"])
        if observed > now:
            return None, "observation_after_as_of"
        return {**row, "observed_at": observed.isoformat(), "source_ref": _text(row["source_ref"], "source_ref")}, None

    stages = {}
    confirmed = "confirmed_in_supplied_evidence"

    def stage(name, status, row=None, details=None):
        stages[name] = {"status": status, "source_ref": None if row is None else row["source_ref"],
                        "observed_at": None if row is None else row["observed_at"],
                        "details": details or {}}

    question, error = scoped(data["question"], ("question_ref", "state"))
    if question is None:
        stage("question", error)
    else:
        qref = _text(question["question_ref"], "question_ref")
        state = _state(question["state"], {"received", "unknown"})
        stage("question", confirmed if state == "received" else "state_unresolved",
              question, {"question_ref": qref, "state": state})

    offer, error = scoped(data["offer"], ("offer_ref", "question_ref", "state", "currency", "amount_minor"))
    offer_amount, offer_ccy = None, None
    if offer is None:
        stage("offer", error)
    else:
        offer_ref = _text(offer["offer_ref"], "offer_ref")
        question_ref = _text(offer["question_ref"], "question_ref")
        offer_amount, offer_ccy = _minor(offer["amount_minor"]), _currency(offer["currency"])
        offer_state = _state(offer["state"], {"issued", "accepted", "declined", "unknown"})
        connected = question is not None and question_ref == question["question_ref"]
        status = ("question_link_unresolved" if not connected else "offer_not_accepted" if offer_state != "accepted"
                  else confirmed)
        stage("offer", status, offer, {"offer_ref": offer_ref, "question_ref": question_ref,
              "state": offer_state, "currency": offer_ccy, "amount_minor": offer_amount})

    order, error = scoped(data["order"], ("order_ref", "offer_ref", "state", "currency", "amount_minor", "required_access_refs"))
    order_ref, order_ccy, order_amount, required_access = None, None, None, []
    if order is None:
        stage("order", error)
    else:
        order_ref = _text(order["order_ref"], "order_ref")
        linked_offer = _text(order["offer_ref"], "order offer_ref")
        order_state = _state(order["state"], {"confirmed", "cancelled", "draft", "unknown"})
        order_ccy, order_amount = _currency(order["currency"]), _minor(order["amount_minor"])
        required_access = _refs(order["required_access_refs"], "required access reference")
        if order_amount <= 0 or not required_access:
            raise ValueError("This digital sale review requires a positive order and explicit required entitlements")
        connected = offer is not None and linked_offer == offer["offer_ref"]
        status = ("offer_link_unresolved" if not connected
                  else "order_terms_conflict" if (order_ccy, order_amount) != (offer_ccy, offer_amount)
                  else "order_not_confirmed" if order_state != "confirmed" else confirmed)
        stage("order", status, order, {"order_ref": order_ref, "offer_ref": linked_offer,
              "state": order_state, "currency": order_ccy, "amount_minor": order_amount,
              "required_access_refs": required_access})

    payment, error = scoped(data["payment_evidence"], ("order_ref", "currency", "posted_charge_minor",
                          "posted_refund_minor", "coverage_complete", "unresolved_receipts", "posted_receipt_refs"))
    posted_refs = []
    if payment is None:
        stage("payment", error)
    else:
        payment_order = _text(payment["order_ref"], "payment order_ref")
        currency = _currency(payment["currency"])
        charge, refund = _minor(payment["posted_charge_minor"]), _minor(payment["posted_refund_minor"])
        complete = _flag(payment["coverage_complete"], "payment coverage_complete")
        unresolved = _flag(payment["unresolved_receipts"], "unresolved_receipts")
        posted_refs = _refs(payment["posted_receipt_refs"], "posted receipt reference")
        net = charge - refund
        if order_ref is None or order_ref != payment_order or order_ccy != currency:
            status = "payment_order_or_currency_unresolved"
        elif not complete or unresolved or (charge > 0 and not posted_refs) or net < 0:
            status = "payment_ledger_requires_reconciliation"
        elif net < order_amount:
            status = "net_posted_payment_below_order"
        elif net > order_amount:
            status = "net_posted_payment_above_order"
        else:
            status = confirmed
        stage("payment", status, payment, {"order_ref": payment_order, "currency": currency,
              "posted_charge_minor": charge, "posted_refund_minor": refund, "net_posted_minor": net,
              "coverage_complete": complete, "unresolved_receipts": unresolved, "posted_receipt_refs": posted_refs})

    access_groups = defaultdict(list)
    excluded = 0
    for value in _array(data["access_observations"]):
        row, _ = scoped(value, ("order_ref", "access_ref", "state"))
        if row is None or _text(row["order_ref"], "access order_ref") != order_ref:
            excluded += 1
            continue
        ref = _text(row["access_ref"], "access_ref")
        state = _state(row["state"], {"active", "revoked", "pending", "unknown"})
        if ref not in required_access:
            excluded += 1
            continue
        access_groups[ref].append((_instant(row["observed_at"]), state, row["source_ref"]))
    access_results = []
    for ref in required_access:
        observations = access_groups.get(ref, [])
        if not observations:
            access_results.append({"access_ref": ref, "state": "no_supplied_evidence", "source_refs": []})
            continue
        current = max(t for t, _, _ in observations)
        latest = [(state, source) for t, state, source in observations if t == current]
        alternatives = sorted({state for state, _ in latest})
        access_results.append({"access_ref": ref, "observed_at": current.isoformat(),
                               "state": alternatives[0] if len(alternatives) == 1 else "conflicting_observations",
                               "supplied_states": alternatives, "source_refs": sorted({s for _, s in latest})})
    access_complete = bool(required_access) and all(row["state"] == "active" for row in access_results)
    stage("access", confirmed if access_complete else "required_access_not_fully_evidenced",
          details={"required_entitlements": access_results, "other_observations_excluded": excluded})

    crm, error = scoped(data["crm"], ("order_ref", "deal_ref", "state", "recorded_payment_refs", "recorded_access_refs"))
    if crm is None:
        stage("crm", error)
    else:
        crm_order = _text(crm["order_ref"], "CRM order_ref")
        deal = _text(crm["deal_ref"], "deal_ref")
        crm_state = _state(crm["state"], {"won", "open", "lost", "unknown"})
        payment_links = _refs(crm["recorded_payment_refs"], "CRM payment reference")
        access_links = _refs(crm["recorded_access_refs"], "CRM access reference")
        status = ("crm_order_link_unresolved" if order_ref is None or crm_order != order_ref
                  else "crm_not_won" if crm_state != "won"
                  else "crm_payment_or_access_not_aligned" if stages["payment"]["status"] != confirmed
                  or not access_complete or set(payment_links) != set(posted_refs) or set(access_links) != set(required_access)
                  else confirmed)
        stage("crm", status, crm, {"deal_ref": deal, "order_ref": crm_order, "state": crm_state,
              "recorded_payment_refs": payment_links, "recorded_access_refs": access_links})
    gaps = [{"stage": name, "status": result["status"]} for name, result in stages.items() if result["status"] != confirmed]
    return {"ok": True, "workspace_ref": workspace, "sale_ref": sale, "as_of": now.isoformat(),
            "complete_in_supplied_evidence": not gaps, "stages": stages, "evidence_gaps": gaps,
            "note": "Evidence-chain review, not a verified live sale. No provider, payment, entitlement, CRM or message action occurred."}
