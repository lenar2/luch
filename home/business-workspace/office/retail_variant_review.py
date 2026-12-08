"""Compare explicitly supplied ordinary retail variant records, not merchant search or buying."""
from __future__ import annotations

from collections import defaultdict

from business_sale_review import _currency, _minor
from office_evidence import _object, _array, _text, _instant


def _attributes(value):
    if type(value) is not dict:
        raise ValueError("Supply explicit ordinary retail variant attributes")
    return {_text(k, "attribute name"): _text(v, "attribute value") for k, v in value.items()}


def supplied_product_variant_comparison(request):
    """F207 — select matching supplied variants, stock and unit discounts for an exact retail product.

    Does not search merchants, inspect live pickup slots, open checkout, infer
    equivalence of products, purchase goods or use external sources.
    """
    data = _object(request, ("workspace_ref", "product_ref", "required_attributes", "quantity", "as_of", "offers"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    product = _text(data["product_ref"], "exact product_ref")
    required = _attributes(data["required_attributes"])
    quantity = data["quantity"]
    if type(quantity) is not int or quantity < 1:
        raise ValueError("Quantity must be a positive integer")
    now = _instant(data["as_of"])
    groups, excluded = defaultdict(list), 0
    for raw in _array(data["offers"]):
        row = _object(raw, ("workspace_ref", "product_ref", "merchant_ref", "offer_ref", "variant_ref", "title", "attributes",
                            "currency", "unit_price_minor", "unit_discount_minor", "available_quantity", "observed_at", "valid_until", "source_ref"))
        if _text(row["workspace_ref"], "workspace_ref") != workspace or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        merchant, offer = _text(row["merchant_ref"], "merchant_ref"), _text(row["offer_ref"], "offer_ref")
        base, discount = _minor(row["unit_price_minor"]), _minor(row["unit_discount_minor"])
        if discount > base:
            raise ValueError("Supplied unit discount exceeds unit price")
        stock = row["available_quantity"]
        if stock is not None and (type(stock) is not int or stock < 0):
            raise ValueError("Available quantity must be nonnegative integer or null")
        time = _instant(row["observed_at"])
        validity = None if row["valid_until"] is None else _instant(row["valid_until"])
        if validity is not None and validity < time:
            raise ValueError("Supplied quote validity predates its observation")
        groups[(merchant, offer)].append({"product_ref": _text(row["product_ref"], "product_ref"),
            "variant_ref": _text(row["variant_ref"], "variant_ref"), "title": _text(row["title"], "variant title"),
            "attributes": _attributes(row["attributes"]), "currency": _currency(row["currency"]), "unit_price_minor": base,
            "unit_discount_minor": discount, "available_quantity": stock, "observed_at": time.isoformat(),
            "valid_until": None if validity is None else validity.isoformat(), "source_ref": _text(row["source_ref"], "source_ref")})
    eligible, unavailable, conflicts = defaultdict(list), [], []
    for (merchant, offer), rows in sorted(groups.items()):
        if not any(row["product_ref"] == product for row in rows):
            excluded += len(rows)
            continue
        identity = {(row["product_ref"], row["variant_ref"]) for row in rows}
        current_time = max(row["observed_at"] for row in rows)
        observations = [row for row in rows if row["observed_at"] == current_time]
        signatures = [{k: v for k, v in row.items() if k != "source_ref"} for row in observations]
        if len(identity) != 1 or any(row != signatures[0] for row in signatures):
            conflicts.append({"merchant_ref": merchant, "offer_ref": offer, "observations": rows})
            continue
        record = {"merchant_ref": merchant, "offer_ref": offer, **signatures[0],
                  "source_refs": sorted({row["source_ref"] for row in observations})}
        missing = {attribute: value for attribute, value in required.items() if record["attributes"].get(attribute) != value}
        reasons = []
        if missing:
            reasons.append("required_variant_attributes_not_matched")
        if record["available_quantity"] is None:
            reasons.append("supplied_availability_unknown")
        elif record["available_quantity"] < quantity:
            reasons.append("insufficient_supplied_quantity")
        if record["valid_until"] is None:
            reasons.append("quote_validity_not_supplied")
        elif _instant(record["valid_until"]) < now:
            reasons.append("supplied_quote_expired")
        effective = record["unit_price_minor"] - record["unit_discount_minor"]
        record.update({"quantity": quantity, "effective_unit_price_minor": effective, "effective_item_subtotal_minor": effective * quantity,
                       "unmatched_attributes": missing, "ineligibility_reasons": reasons})
        if reasons:
            unavailable.append(record)
        else:
            eligible[record["currency"]].append(record)
    ranked = {currency: sorted(rows, key=lambda row: (row["effective_item_subtotal_minor"], row["merchant_ref"], row["offer_ref"]))
              for currency, rows in sorted(eligible.items())}
    return {"ok": True, "workspace_ref": workspace, "product_ref": product, "as_of": now.isoformat(), "quantity": quantity,
            "matching_supplied_variants_by_currency": ranked, "other_target_product_observations": unavailable,
            "conflicting_offers": conflicts, "out_of_scope_or_future_records_excluded": excluded,
            "note": "An ordinary retail variant comparison from supplied item records only. Subtotals exclude delivery, tax and other checkout charges; no search, reservation or purchase."}
