"""Versioned local educational catalog drafts, not provider CRUD or checkout."""
from __future__ import annotations

import json
import re

from business_records import _revision, _optional_text, _optional_day, _unique, _edit_one
from business_sale_review import _currency, _minor, _refs, _state
from document_media import _artifact
from office_evidence import _object, _text


SCHEMA = "luch.local-school-catalog.v1"
_DRAFT_STATES = {"draft", "ready_for_review", "archived"}


def _program(raw):
    row = _object(raw, ("program_ref", "title", "summary", "state"))
    return {"program_ref": _text(row["program_ref"], "program_ref"), "title": _text(row["title"], "program title"),
            "summary": _optional_text(row["summary"], "program summary"), "state": _state(row["state"], _DRAFT_STATES)}


def _lesson(raw):
    row = _object(raw, ("lesson_ref", "program_ref", "title", "position", "content_ref", "state"))
    if type(row["position"]) is not int or row["position"] < 1:
        raise ValueError("Lesson position must be a positive integer")
    return {"lesson_ref": _text(row["lesson_ref"], "lesson_ref"), "program_ref": _text(row["program_ref"], "program_ref"),
            "title": _text(row["title"], "lesson title"), "position": row["position"],
            "content_ref": _optional_text(row["content_ref"], "known content_ref"), "state": _state(row["state"], _DRAFT_STATES)}


def _product(raw):
    row = _object(raw, ("product_ref", "title", "summary", "program_refs", "state"))
    refs = _refs(row["program_refs"], "program reference")
    if not refs:
        raise ValueError("A course product draft must identify at least one local program")
    return {"product_ref": _text(row["product_ref"], "product_ref"), "title": _text(row["title"], "product title"),
            "summary": _optional_text(row["summary"], "product summary"), "program_refs": refs,
            "state": _state(row["state"], _DRAFT_STATES)}


def _offer(raw):
    row = _object(raw, ("offer_ref", "product_ref", "title", "currency", "price_minor", "access_days", "state"))
    days = row["access_days"]
    if days is not None and (type(days) is not int or days < 1):
        raise ValueError("access_days must be a positive integer or null for unspecified")
    return {"offer_ref": _text(row["offer_ref"], "offer_ref"), "product_ref": _text(row["product_ref"], "product_ref"),
            "title": _text(row["title"], "offer title"), "currency": _currency(row["currency"]),
            "price_minor": _minor(row["price_minor"]), "access_days": days, "state": _state(row["state"], _DRAFT_STATES)}


def _promotion(raw):
    row = _object(raw, ("promotion_ref", "title", "code", "offer_refs", "discount_mode", "discount_value", "currency",
                        "valid_from", "valid_through", "state"))
    offers = _refs(row["offer_refs"], "offer reference")
    if not offers:
        raise ValueError("Specify the offers this draft promotion concerns")
    mode = _state(row["discount_mode"], {"fixed_minor", "percent_bps"})
    value = _minor(row["discount_value"])
    if value <= 0 or mode == "percent_bps" and value > 10000:
        raise ValueError("Specify a positive fixed discount or percentage in basis points up to 10000")
    if mode == "fixed_minor":
        currency = _currency(row["currency"])
    elif row["currency"] is not None:
        raise ValueError("Percentage discount currency must be null")
    else:
        currency = None
    code = _optional_text(row["code"], "explicit draft promotion code")
    if code is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", code):
        raise ValueError("Use a simple operator-supplied promotion code")
    start, finish = _optional_day(row["valid_from"]), _optional_day(row["valid_through"])
    if start is not None and finish is not None and start > finish:
        raise ValueError("Promotion date range is reversed")
    return {"promotion_ref": _text(row["promotion_ref"], "promotion_ref"), "title": _text(row["title"], "promotion title"),
            "code": code, "offer_refs": offers, "discount_mode": mode, "discount_value": value, "currency": currency,
            "valid_from": start, "valid_through": finish, "state": _state(row["state"], _DRAFT_STATES)}


_LISTS = (("programs", "program_ref", _program), ("lessons", "lesson_ref", _lesson),
          ("products", "product_ref", _product), ("offers", "offer_ref", _offer),
          ("promotions", "promotion_ref", _promotion))


def _catalog(raw):
    row = _object(raw, ("schema", "workspace_ref", "revision") + tuple(name for name, _, _ in _LISTS))
    if row["schema"] != SCHEMA:
        raise ValueError("Expected a local educational catalog draft")
    result = {"schema": SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"), "revision": _revision(row["revision"])}
    for name, key, normalize in _LISTS:
        result[name] = _unique(row[name], key, normalize)
    programs = {p["program_ref"] for p in result["programs"]}
    positions = set()
    for lesson in result["lessons"]:
        key = (lesson["program_ref"], lesson["position"])
        if lesson["program_ref"] not in programs or key in positions:
            raise ValueError("Lesson must belong to a known program with a unique position")
        positions.add(key)
    products = {p["product_ref"] for p in result["products"]}
    for product in result["products"]:
        if not set(product["program_refs"]) <= programs:
            raise ValueError("Product references an absent local program")
    offers = {o["offer_ref"]: o for o in result["offers"]}
    for offer in offers.values():
        if offer["product_ref"] not in products:
            raise ValueError("Offer must reference a local product")
    codes = set()
    for promotion in result["promotions"]:
        code = promotion["code"]
        if code is not None and promotion["state"] != "archived":
            if code.casefold() in codes:
                raise ValueError("Duplicate nonarchived local promotion code")
            codes.add(code.casefold())
        for ref in promotion["offer_refs"]:
            offer = offers.get(ref)
            if offer is None:
                raise ValueError("Promotion references an absent local offer")
            if promotion["discount_mode"] == "fixed_minor" and (offer["currency"] != promotion["currency"]
                        or promotion["discount_value"] > offer["price_minor"]):
                raise ValueError("Fixed promotion must match offer currency and not exceed its local price")
    return result


def _bound(request, fields):
    data = _object(request, ("catalog", "expected_revision") + tuple(fields))
    catalog = _catalog(data["catalog"])
    if _revision(data["expected_revision"]) != catalog["revision"]:
        raise ValueError("Expected revision does not match local catalog")
    return data, catalog


def _export(catalog, operation, changed_ref, details=None):
    before = catalog["revision"]
    catalog["revision"] += 1
    clean = _catalog(catalog)
    payload = (json.dumps(clean, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    return _artifact({"operation": operation, "changed_ref": changed_ref, "previous_revision": before,
                      "revision": clean["revision"], "catalog": clean, "details": details or {},
                      "note": "An edited local catalog draft. No provider product, offer, coupon, price, publication, checkout or access is changed."}, payload, "json")


def school_catalog_structure_edit(request):
    """F188 — edit a fixed product, program or lesson structure in the supplied local catalog."""
    data, catalog = _bound(request, ("kind", "mode", "record"))
    kind = _state(data["kind"], {"program", "lesson", "product"})
    collection, key, normalize = {"program": _LISTS[0], "lesson": _LISTS[1], "product": _LISTS[2]}[kind]
    row = normalize(data["record"])
    _edit_one(catalog, collection, key, row, data["mode"])
    return _export(catalog, "school_catalog_structure_edit", row[key], {"record_kind": kind})


def school_offer_definition_edit(request):
    """F189 — edit a local offer definition with exact currency, price and access term."""
    data, catalog = _bound(request, ("mode", "offer"))
    row = _offer(data["offer"])
    _edit_one(catalog, "offers", "offer_ref", row, data["mode"])
    return _export(catalog, "school_offer_definition_edit", row["offer_ref"])


def school_promotion_definition_edit(request):
    """F190 — edit one local coupon/promotion draft and calculate nonstacked example prices."""
    data, catalog = _bound(request, ("mode", "promotion"))
    row = _promotion(data["promotion"])
    _edit_one(catalog, "promotions", "promotion_ref", row, data["mode"])
    # Validate relationships before computing example values.
    clean = _catalog(catalog)
    offers = {offer["offer_ref"]: offer for offer in clean["offers"]}
    examples = []
    for ref in row["offer_refs"]:
        offer = offers[ref]
        discount = row["discount_value"] if row["discount_mode"] == "fixed_minor" else offer["price_minor"] * row["discount_value"] // 10000
        examples.append({"offer_ref": ref, "currency": offer["currency"], "base_price_minor": offer["price_minor"],
                         "illustrative_discount_minor": discount, "illustrative_price_minor": offer["price_minor"] - discount})
    return _export(catalog, "school_promotion_definition_edit", row["promotion_ref"],
                   {"nonstacked_price_examples": examples, "rounding": "percentage discount rounded down to integer minor units",
                    "note": "Illustrative local prices only, not a coupon validation or live checkout quote."})
