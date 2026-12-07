"""Versioned, reusable local calculation skills and resumable quote-data batches.

Only two fixed ordinary-business computations are implemented here. A card is
typed configuration, never executable code, a prompt, or an agent registry.
The batch has one fixed calculation per quote and no provider/tool dispatcher.
"""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json

from business_quote_apps import _spec
from business_records import _revision, _unique
from business_sale_review import _currency, _state
from document_media import _artifact, _safe_text
from office_evidence import _object, _array, _text


def canonical_bytes(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def value_digest(value):
    return sha256(canonical_bytes(value)).hexdigest()


def _json_artifact(result, payload):
    return _artifact(result, (json.dumps(payload, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8"), "json")


def _units(value):
    if type(value) is not int or value < 0:
        raise ValueError("Supply a nonnegative integer unit count")
    return value


def _digits(value):
    if type(value) is not int or not 0 <= value <= 6:
        raise ValueError("Supply decimal minor-unit digits")
    return value


def quote_calculation(specification):
    """The existing ordinary quote specification, exact local arithmetic only."""
    spec = _spec(specification)
    lines = [{"item_ref": row["item_ref"], "subtotal_minor": row["quantity"] * row["unit_price_minor"]} for row in spec["items"]]
    return {"currency": spec["currency"], "minor_unit_digits": spec["minor_unit_digits"], "line_totals": lines,
            "total_minor": sum(row["subtotal_minor"] for row in lines)}


_SKILL_SCHEMA = "luch.local-ordinary-calculation-skill.v1"


def _definition(raw):
    row = _object(raw, ("kind", "label", "settings"))
    kind = _state(row["kind"], {"quote_totals", "inventory_availability"})
    if kind == "quote_totals":
        settings = _object(row["settings"], ("currency", "minor_unit_digits"))
        clean = {"currency": _currency(settings["currency"]), "minor_unit_digits": _digits(settings["minor_unit_digits"])}
    else:
        settings = _object(row["settings"], ("reorder_at", "excess_at"))
        low = _units(settings["reorder_at"])
        high = None if settings["excess_at"] is None else _units(settings["excess_at"])
        if high is not None and high <= low:
            raise ValueError("Excess threshold must exceed reorder threshold")
        clean = {"reorder_at": low, "excess_at": high}
    return {"kind": kind, "label": _safe_text(row["label"]), "settings": clean}


def _sha(value):
    if not isinstance(value, str) or len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
        raise ValueError("Expected an exact SHA-256 reference")
    return value


def _card(raw):
    row = _object(raw, ("schema", "workspace_ref", "skill_ref", "revision", "definition", "previous_card_sha256"))
    if row["schema"] != _SKILL_SCHEMA:
        raise ValueError("Expected an ordinary local calculation skill")
    revision = _revision(row["revision"])
    previous = None if row["previous_card_sha256"] is None else _sha(row["previous_card_sha256"])
    if revision < 1 or (revision == 1) != (previous is None):
        raise ValueError("Invalid revision lineage")
    return {"schema": _SKILL_SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"),
            "skill_ref": _text(row["skill_ref"], "skill_ref"), "revision": revision,
            "previous_card_sha256": previous, "definition": _definition(row["definition"])}


def _apply_card(card, data):
    definition, settings = card["definition"], card["definition"]["settings"]
    if definition["kind"] == "quote_totals":
        result = quote_calculation(data)
        if (result["currency"], result["minor_unit_digits"]) != (settings["currency"], settings["minor_unit_digits"]):
            raise ValueError("Quote currency does not match the fixed skill configuration")
        return result
    row = _object(data, ("physical_units", "committed_units"))
    available = _units(row["physical_units"]) - _units(row["committed_units"])
    if available <= settings["reorder_at"]:
        status = "review_replenishment"
    elif settings["excess_at"] is not None and available >= settings["excess_at"]:
        status = "review_excess_stock"
    else:
        status = "balanced"
    return {"available_units": available, "status": status}


def ordinary_business_calculation_skill(request):
    """F230 — create/revise, check supplied examples, or apply a typed business skill."""
    common = _object(request, ("mode", "workspace_ref"), ("skill_ref", "expected_revision", "previous_card", "definition",
                                                         "card", "expected_card_sha256", "examples", "input"))
    mode = _state(common["mode"], {"save", "check_examples", "apply"})
    workspace = _text(common["workspace_ref"], "workspace_ref")
    if mode == "save":
        data = _object(request, ("mode", "workspace_ref", "skill_ref", "expected_revision", "previous_card", "definition"))
        ref = _text(data["skill_ref"], "skill_ref")
        expected = _revision(data["expected_revision"])
        old = None if data["previous_card"] is None else _card(data["previous_card"])
        if (old is None and expected != 0) or (old is not None and (old["workspace_ref"], old["skill_ref"], old["revision"]) != (workspace, ref, expected)):
            raise ValueError("The supplied previous skill and revision do not match")
        card = _card({"schema": _SKILL_SCHEMA, "workspace_ref": workspace, "skill_ref": ref, "revision": expected + 1,
                      "definition": data["definition"], "previous_card_sha256": value_digest(old) if old else None})
        result = {"card": card, "card_sha256": value_digest(card), "example_checks_performed": False,
                  "note": "Reusable local calculation configuration. No runtime skill or agent registration."}
        return _json_artifact(result, card)
    required = ("mode", "workspace_ref", "card", "expected_card_sha256", "examples" if mode == "check_examples" else "input")
    data = _object(request, required)
    card = _card(data["card"])
    digest = value_digest(card)
    if card["workspace_ref"] != workspace or digest != _sha(data["expected_card_sha256"]):
        raise ValueError("Skill digest or workspace mismatch")
    if mode == "apply":
        result = _apply_card(card, data["input"])
        return {"ok": True, "workspace_ref": workspace, "skill_ref": card["skill_ref"], "revision": card["revision"],
                "card_sha256": digest, "result": result, "result_sha256": value_digest(result), "external_actions": 0}
    rows = _unique(data["examples"], "example_ref", lambda raw: _object(raw, ("example_ref", "input", "expected_output")))
    if not rows:
        raise ValueError("Provide at least one input and its expected calculation")
    checked = []
    for row in rows:
        ref = _text(row["example_ref"], "example_ref")
        try:
            actual = _apply_card(card, row["input"])
            match = canonical_bytes(actual) == canonical_bytes(row["expected_output"])
            checked.append({"example_ref": ref, "matches_expected": match, "actual_output": actual,
                            "expected_output_sha256": value_digest(row["expected_output"])})
        except (ValueError, TypeError, ArithmeticError, KeyError) as error:
            checked.append({"example_ref": ref, "matches_expected": False, "input_or_expected_error": str(error)})
    return {"ok": True, "skill_ref": card["skill_ref"], "revision": card["revision"], "card_sha256": digest,
            "checked_examples": checked, "all_supplied_examples_match": all(row["matches_expected"] for row in checked),
            "note": "Only the provided fixed calculation examples were evaluated; this is not a provider or deployment test."}


_BATCH_SCHEMA = "luch.local-quote-calculation-batch.v1"


def _quote(raw):
    row = _object(raw, ("quote_ref", "revision_ref", "spec"))
    return {"quote_ref": _text(row["quote_ref"], "quote_ref"), "revision_ref": _text(row["revision_ref"], "revision_ref"),
            "spec": _spec(row["spec"])}


def _quote_result(row):
    result = quote_calculation(row["spec"])
    return {"quote_ref": row["quote_ref"], "revision_ref": row["revision_ref"], "input_sha256": value_digest(row["spec"]),
            "calculation": result, "calculation_sha256": value_digest(result)}


def local_quote_batch_advance(request):
    """F231 — decompose, process in parallel, resume and combine independent quote rows."""
    data = _object(request, ("workspace_ref", "job_ref", "quotes", "checkpoint", "expected_revision", "items_this_call"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    job = _text(data["job_ref"], "job_ref")
    expected = _revision(data["expected_revision"])
    quotes = _unique(data["quotes"], "quote_ref", _quote)
    if not quotes:
        raise ValueError("Supply at least one ordinary quote")
    by_ref = {row["quote_ref"]: row for row in quotes}
    plan = value_digest({"workspace_ref": workspace, "job_ref": job, "quotes": quotes})
    completed = {}
    if data["checkpoint"] is None:
        if expected != 0:
            raise ValueError("The first batch revision is zero")
    else:
        previous = _object(data["checkpoint"], ("schema", "workspace_ref", "job_ref", "revision", "plan_sha256", "completed"))
        if (previous["schema"], previous["workspace_ref"], previous["job_ref"], _revision(previous["revision"]), previous["plan_sha256"]) != (_BATCH_SCHEMA, workspace, job, expected, plan):
            raise ValueError("The checkpoint does not match the exact supplied batch plan")
        for result in _unique(previous["completed"], "quote_ref", lambda r: _object(r, ("quote_ref", "revision_ref", "input_sha256", "calculation", "calculation_sha256"))):
            ref = _text(result["quote_ref"], "quote_ref")
            if ref not in by_ref or canonical_bytes(result) != canonical_bytes(_quote_result(by_ref[ref])):
                raise ValueError("Checkpoint calculation does not match the specified quote revision")
            completed[ref] = result
    pending = [row for row in quotes if row["quote_ref"] not in completed]
    count = data["items_this_call"]
    if count is not None and (type(count) is not int or count < 1):
        raise ValueError("items_this_call must be a positive integer or null (all remaining)")
    selected = pending if count is None else pending[:count]
    if selected:
        # Fixed pure arithmetic only. No user-supplied function or I/O action.
        with ThreadPoolExecutor(max_workers=min(4, len(selected))) as workers:
            for result in workers.map(_quote_result, selected):
                completed[result["quote_ref"]] = result
    ordered = [completed[row["quote_ref"]] for row in quotes if row["quote_ref"] in completed]
    checkpoint = {"schema": _BATCH_SCHEMA, "workspace_ref": workspace, "job_ref": job,
                  "revision": expected + int(bool(selected)), "plan_sha256": plan, "completed": ordered}
    totals = defaultdict(int)
    for row in ordered:
        value = row["calculation"]
        totals[(value["currency"], value["minor_unit_digits"])] += value["total_minor"]
    remaining = [row["quote_ref"] for row in quotes if row["quote_ref"] not in completed]
    result = {"checkpoint": checkpoint, "complete": not remaining, "newly_calculated_quote_refs": [row["quote_ref"] for row in selected],
              "pending_quote_refs": remaining, "completed_quote_count": len(ordered), "total_quote_count": len(quotes),
              "completed_totals_by_currency_and_scale": [{"currency": currency, "minor_unit_digits": scale, "total_minor": total}
                    for (currency, scale), total in sorted(totals.items())], "external_actions": 0,
              "note": "Only fixed local calculations are parallelized. A partial batch total contains completed quote revisions only."}
    return _json_artifact(result, checkpoint)
