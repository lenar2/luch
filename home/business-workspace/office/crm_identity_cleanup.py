"""Local CRM correction with exact supplied organization and association evidence.

These operations edit one revision of an operator-supplied snapshot. Company
deduplication never identifies or merges people. Case unlink removes one already
known erroneous reference, without searching for or assigning another contact.
"""
from __future__ import annotations

from collections import defaultdict
import json

from business_records import _snapshot, _revision_bound, _optional_text
from business_sale_review import _state
from document_media import _artifact
from office_evidence import _array, _object, _text


def _organization_groups(snapshot, observations):
    companies = {row["company_ref"] for row in snapshot["companies"]}
    by_company = defaultdict(lambda: defaultdict(set))
    for raw in _array(observations):
        row = _object(raw, ("company_ref", "registry_ref", "registration_ref", "source_ref"))
        company = _text(row["company_ref"], "company_ref")
        if company not in companies:
            raise ValueError("Organization evidence must reference a company in the supplied snapshot")
        # Exact, explicitly supplied organization identifiers only: no fuzzy
        # company name comparison, personal identifier comparison or lookup.
        identity = (_text(row["registry_ref"], "organization registry reference"),
                    _text(row["registration_ref"], "organization registration reference"))
        by_company[company][identity].add(_text(row["source_ref"], "organization evidence source"))
    groups, conflicts = defaultdict(list), []
    for company, identities in sorted(by_company.items()):
        evidence = [{"registry_ref": registry, "registration_ref": registration, "source_refs": sorted(sources)}
                    for (registry, registration), sources in sorted(identities.items())]
        if len(identities) != 1:
            conflicts.append({"company_ref": company, "conflicting_supplied_organization_identifiers": evidence})
            continue
        identity = next(iter(identities))
        groups[identity].append({"company_ref": company, **evidence[0]})
    return [rows for _, rows in sorted(groups.items()) if len(rows) > 1], conflicts, sorted(companies - set(by_company))


def _correction_artifact(snapshot, receipt):
    snapshot["revision"] += 1
    clean = _snapshot(snapshot)
    receipt = {**receipt, "workspace_ref": clean["workspace_ref"], "previous_revision": clean["revision"] - 1,
               "revision": clean["revision"]}
    # Keep before/after evidence together rather than silently deleting data.
    payload = {"snapshot": clean, "correction_receipt": receipt}
    result = {**payload, "note": "New editable local snapshot only; no provider CRM was queried or changed."}
    return _artifact(result, (json.dumps(payload, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8"), "json")


def local_company_duplicate_review_merge(request):
    """F330 — review duplicate company records and consolidate one explicitly chosen pair."""
    data, snapshot = _revision_bound(request, ("mode", "identity_observations", "keep_company_ref", "duplicate_company_ref"))
    mode = _state(data["mode"], {"review", "merge"})
    groups, conflicts, unresolved = _organization_groups(snapshot, data["identity_observations"])
    keep = _optional_text(data["keep_company_ref"], "keep_company_ref")
    duplicate = _optional_text(data["duplicate_company_ref"], "duplicate_company_ref")
    if mode == "review":
        if keep is not None or duplicate is not None:
            raise ValueError("Review does not select or consolidate a company pair")
        return {"ok": True, "workspace_ref": snapshot["workspace_ref"], "revision": snapshot["revision"],
                "exact_supplied_organization_duplicate_groups": groups, "conflicting_organization_observations": conflicts,
                "companies_without_registry_evidence": unresolved,
                "note": "Review only. Duplicate company candidates require an explicit operator choice; personal identities are not compared."}
    if keep is None or duplicate is None or keep == duplicate:
        raise ValueError("Select two different existing company references")
    selected = next((rows for rows in groups if {keep, duplicate} <= {row["company_ref"] for row in rows}), None)
    if selected is None:
        raise ValueError("Both selected companies need the same unambiguous supplied organization identifier")
    company_by_ref = {row["company_ref"]: row for row in snapshot["companies"]}
    before = [company_by_ref[keep].copy(), company_by_ref[duplicate].copy()]
    changed_deals, changed_cases = [], []
    for deal in snapshot["deals"]:
        if deal["company_ref"] == duplicate:
            changed_deals.append(deal["deal_ref"])
            deal["company_ref"] = keep
    for link in snapshot["case_links"]:
        if link["company_ref"] == duplicate:
            changed_cases.append(link["case_ref"])
            link["company_ref"] = keep
    snapshot["companies"] = [row for row in snapshot["companies"] if row["company_ref"] != duplicate]
    return _correction_artifact(snapshot, {"operation": "local_company_duplicate_review_merge", "organization_records_before": before,
        "kept_company_ref": keep, "removed_company_ref": duplicate,
        "exact_supplied_organization_evidence": [row for row in selected if row["company_ref"] in {keep, duplicate}],
        "reassigned_deal_company_refs": changed_deals, "reassigned_case_company_refs": changed_cases,
        "contact_references_unchanged": True, "tasks_and_interactions_unchanged": True})


def local_case_contact_link_remove(request):
    """F301 — remove one explicitly identified erroneous existing case/contact association."""
    data, snapshot = _revision_bound(request, ("case_ref", "expected_known_contact_ref", "reason_source_ref"))
    case = _text(data["case_ref"], "case_ref")
    contact = _text(data["expected_known_contact_ref"], "already recorded contact reference")
    source = _text(data["reason_source_ref"], "supplied correction evidence")
    link = next((row for row in snapshot["case_links"] if row["case_ref"] == case), None)
    if link is None or link["known_contact_ref"] != contact:
        raise ValueError("The supplied case/contact reference must match the existing known association")
    snapshot["case_links"] = [row for row in snapshot["case_links"] if row["case_ref"] != case]
    return _correction_artifact(snapshot, {"operation": "local_case_contact_link_remove",
        "removed_known_association": link, "correction_source_ref": source,
        "replacement_contact_ref": None, "business_deal_unchanged": True,
        "note": "Only the exact recorded association was removed. No person/contact matching or identity merge."})
