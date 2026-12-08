"""Offline-only derivative of A75 F221–223 for explicit operator-supplied business observations.

External search/read adapters and provider/file route handoffs are deliberately absent.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, localcontext
from typing import Literal, NotRequired, TypedDict
from urllib.parse import urlsplit


F_IDS = ("F220", "F221", "F222", "F223")
VERSION = "luch.research.evidence.v1"
MAX_SOURCES = 32
MAX_ROWS = 256
MAX_OBJECTS = 32
MAX_COMPARISONS = 32
ID = re.compile(r"[A-Za-z0-9._:-]{1,128}")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
NUMBER = re.compile(r"-?[0-9]{1,18}(?:\.[0-9]{1,8})?")


class SourceRecord(TypedDict):
    id: str
    url: str
    published_on: NotRequired[str | None]
    retrieved_on: NotRequired[str | None]


class ExtractedRow(TypedDict):
    source_id: str
    object_id: str
    metric: str
    kind: Literal["number", "text"]
    value: str
    unit: NotRequired[str | None]
    observed_on: NotRequired[str | None]
    quote: NotRequired[str]


class EvidenceBatch(TypedDict):
    sources: list[SourceRecord]
    rows: list[ExtractedRow]


class Comparison(TypedDict):
    baseline: str
    target: str
    metric: str
    unit: str
    observed_on: str


class Request(TypedDict):
    records: EvidenceBatch
    object_ids: NotRequired[list[str]]
    comparisons: NotRequired[list[Comparison]]


Status = Literal["ok", "no_evidence"]


class Report(TypedDict):
    schema_version: str
    status: Status
    source_mode: Literal["supplied"]
    sources: list[SourceRecord]
    rows: list[ExtractedRow]
    objects: list[dict]
    conflicts: list[dict]
    gaps: list[dict]
    comparisons: list[dict]


def _record(value, required, optional=()):
    required = set(required)
    if not isinstance(value, dict) or not required <= value.keys() <= required.union(optional):
        raise ValueError("invalid research record")
    return value


def _list(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError("invalid research collection size")
    return value


def _text(value, limit):
    if (not isinstance(value, str) or not 1 <= len(value) <= limit or not value.strip()
            or any(ord(char) < 32 and char not in "\t\r\n" or 0xD800 <= ord(char) <= 0xDFFF for char in value)):
        raise ValueError("invalid research text")
    return value


def _id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("invalid research identifier")
    return value


def _date(value):
    if value is None:
        return None
    if not isinstance(value, str) or not DATE.fullmatch(value):
        raise ValueError("invalid research date")
    date.fromisoformat(value)
    return value


def _url(value):
    value = _text(value, 2048)
    if any(char.isspace() or ord(char) == 127 for char in value):
        raise ValueError("invalid citation URL")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        raise ValueError("invalid citation URL")
    return value


def _numeric(value):
    if not NUMBER.fullmatch(value):
        raise ValueError("invalid exact decimal")
    number = Decimal(value)
    return _decimal_text(number)


def _decimal_text(number):
    if number.is_zero():
        return "0"
    text = format(number, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _normalize(batch):
    _record(batch, ("sources", "rows"))
    sources = {}
    for entry in _list(batch["sources"], MAX_SOURCES):
        _record(entry, ("id", "url"), ("published_on", "retrieved_on"))
        source_id = _id(entry["id"])
        source = SourceRecord(id=source_id, url=_url(entry["url"]),
                              published_on=_date(entry.get("published_on")),
                              retrieved_on=_date(entry.get("retrieved_on")))
        if source_id in sources and source != sources[source_id]:
            raise ValueError("source ID has conflicting metadata")
        sources[source_id] = source

    rows = []
    seen = set()
    for entry in _list(batch["rows"], MAX_ROWS):
        _record(entry, ("source_id", "object_id", "metric", "kind", "value"),
                ("unit", "observed_on", "quote"))
        source_id = _id(entry["source_id"])
        if source_id not in sources:
            raise ValueError("observation references an unknown source")
        kind = entry["kind"]
        if kind not in ("number", "text"):
            raise ValueError("invalid observation kind")
        value = _text(entry["value"], 512)
        unit = entry.get("unit")
        if kind == "number" or unit is not None:
            unit = _text(unit, 64)
        row = ExtractedRow(source_id=source_id, object_id=_id(entry["object_id"]),
                           metric=_id(entry["metric"]), kind=kind,
                           value=_numeric(value) if kind == "number" else value,
                           unit=unit, observed_on=_date(entry.get("observed_on")))
        if "quote" in entry:
            row["quote"] = _text(entry["quote"], 512)
        key = tuple(row.items())
        if key not in seen:
            seen.add(key)
            rows.append(row)
    return list(sources.values()), rows


def _comparisons(entries):
    out = []
    for entry in _list(entries, MAX_COMPARISONS):
        _record(entry, ("baseline", "target", "metric", "unit", "observed_on"))
        baseline, target = _id(entry["baseline"]), _id(entry["target"])
        observed_on = _date(entry["observed_on"])
        if baseline == target or observed_on is None:
            raise ValueError("comparison requires distinct objects and an observation date")
        out.append(Comparison(baseline=baseline, target=target, metric=_id(entry["metric"]),
                              unit=_text(entry["unit"], 64), observed_on=observed_on))
    return out


def _source_ids(rows, indexes):
    return list(dict.fromkeys(rows[index]["source_id"] for index in indexes))


def _compare(spec, groups, rows):
    baseline, target = spec["baseline"], spec["target"]
    metric_key = (spec["metric"], "number", spec["unit"], spec["observed_on"])
    values = {object_id: groups.get((object_id, *metric_key), {})
              for object_id in (baseline, target)}
    missing = [object_id for object_id, evidence in values.items() if not evidence]
    conflicting = [object_id for object_id, evidence in values.items() if len(evidence) > 1]
    if missing or conflicting:
        return {**spec, "status": "not_comparable", "missing_objects": missing,
                "conflicting_objects": conflicting}
    (base_value, base_rows), = values[baseline].items()
    (target_value, target_rows), = values[target].items()
    with localcontext() as context:
        context.prec = 28
        difference = Decimal(target_value) - Decimal(base_value)
    return {**spec, "status": "ok", "baseline_value": base_value, "target_value": target_value,
            "target_minus_baseline": _decimal_text(difference),
            "baseline_row_indexes": base_rows, "target_row_indexes": target_rows,
            "source_ids": _source_ids(rows, base_rows + target_rows)}


def _synthesize_supplied(request: Request) -> Report:
    _record(request, ("records",), ("object_ids", "comparisons"))
    object_ids = list(dict.fromkeys(_id(x) for x in _list(request.get("object_ids", []), MAX_OBJECTS)))
    comparisons = _comparisons(request.get("comparisons", []))
    source_mode, batch = "supplied", request["records"]

    sources, rows = _normalize(batch)
    by_object = {object_id: [] for object_id in object_ids}
    groups = {}
    gaps = [{"kind": "missing_publication_date", "source_id": source["id"]}
            for source in sources if source["published_on"] is None]
    for index, row in enumerate(rows):
        by_object.setdefault(row["object_id"], []).append(index)
        if row["observed_on"] is None:
            gaps.append({"kind": "missing_observation_date", "row_index": index,
                         "source_id": row["source_id"]})
            continue
        key = (row["object_id"], row["metric"], row["kind"], row["unit"], row["observed_on"])
        groups.setdefault(key, {}).setdefault(row["value"], []).append(index)
    if len(by_object) > MAX_OBJECTS:
        raise ValueError("too many research objects")
    for object_id, indexes in by_object.items():
        if not indexes:
            gaps.append({"kind": "missing_object_evidence", "object_id": object_id})
    conflicts = []
    for (object_id, metric, kind, unit, observed_on), versions in groups.items():
        if len(versions) > 1:
            conflicts.append({"object_id": object_id, "metric": metric, "kind": kind, "unit": unit,
                              "observed_on": observed_on, "alternatives": [
                                  {"value": value, "row_indexes": indexes,
                                   "source_ids": _source_ids(rows, indexes)}
                                  for value, indexes in versions.items()
                              ]})
    objects = [{"object_id": object_id, "row_indexes": indexes,
                "source_ids": _source_ids(rows, indexes)}
               for object_id, indexes in by_object.items()]
    return Report(schema_version=VERSION, status="ok" if rows else "no_evidence",
                  source_mode=source_mode, sources=sources, rows=rows, objects=objects,
                  conflicts=conflicts, gaps=gaps,
                  comparisons=[_compare(spec, groups, rows) for spec in comparisons])

def business_source_evidence_normalize(request):
    """F221 — normalize already supplied source-tagged records, with no extraction or fetch."""
    _record(request, ("records",))
    sources, rows = _normalize(request["records"])
    return {"status": "ok" if rows else "no_evidence", "sources": sources, "rows": rows,
            "note": "The observations are supplied, not extracted or independently verified."}


def business_object_evidence_review(request):
    """F222 — combine explicit supplied observations by object; no parallel research."""
    _record(request, ("records",), ("object_ids",))
    return _synthesize_supplied(request)


def business_metric_comparison(request):
    """F223 — compare explicit same-metric/date/unit pairs and preserve conflicts."""
    _record(request, ("records", "comparisons"), ("object_ids",))
    return _synthesize_supplied(request)
